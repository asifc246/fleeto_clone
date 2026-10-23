import json
import random
import re
from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import cint, flt

PROJECT_ROUTE_TABLE_FIELD = "custom_fleeto_project_routes"
CUSTOMER_ROUTE_TABLE_FIELD = "custom_fleeto_customer_routes"
TRANSPORT_ROUTE_DOCTYPE = "Transport Route"

# Size guards: these values are saved inside the Sales Invoice row, so keep them small
MAX_SCAN_DATA_BYTES = 1_500_000  # structured leg rows
MAX_BREAKDOWN_CHARS = 60_000  # text breakdown
MAX_REJECTION_CHARS = 300  # one rejection reason
MAX_REJECTIONS_PER_LEG = 5
MAX_NOTE_CHARS = 400  # one round trip check note
MAX_NOTES_PER_CONTAINER = 10
MAX_CANDIDATES_SHOWN = 8  # legs listed under a failed round trip step


def _pool_add(pool, index, text):
	"""Store each distinct text once; return its position."""
	if text not in index:
		index[text] = len(pool)
		pool.append(text)
	return index[text]


def _limit_scan_rows(rows, budget=MAX_SCAN_DATA_BYTES):
	"""Keep rows under the size budget. Not-billed rows are kept first, billed rows are dropped last."""
	sizes = [len(json.dumps(r)) for r in rows]
	if sum(sizes) <= budget:
		return rows, 0

	order = sorted(range(len(rows)), key=lambda i: (rows[i].get("status") == "Billed", i))
	keep, total = set(), 0
	for i in order:
		if total + sizes[i] > budget:
			continue
		keep.add(i)
		total += sizes[i]
	kept = [rows[i] for i in range(len(rows)) if i in keep]
	return kept, len(rows) - len(kept)


def on_submit_sales_invoice(doc, method=None):
	"""Link Sales Invoice and set invoicing_status to 'Invoiced' on submitted Project Waybills."""
	waybill_names = get_linked_waybills(doc)
	if not waybill_names:
		return

	for wb_name in waybill_names:
		wb_data = frappe.db.get_value(
			"Project Waybill",
			wb_name,
			["docstatus", "status"],
			as_dict=True,
		)

		if not wb_data:
			continue

		if wb_data.docstatus == 1:
			frappe.db.set_value(
				"Project Waybill",
				wb_name,
				{
					"invoicing_status": "Invoiced",
					"sales_invoice": doc.name,
				},
				update_modified=True,
			)


def on_cancel_sales_invoice(doc, method=None):
	"""Clear Sales Invoice link and reset invoicing_status upon cancellation."""
	waybill_names = get_linked_waybills(doc)
	if not waybill_names:
		return

	for wb_name in waybill_names:
		wb_data = frappe.db.get_value(
			"Project Waybill",
			wb_name,
			["invoicing_status", "sales_invoice"],
			as_dict=True,
		)

		if not wb_data:
			continue

		if wb_data.sales_invoice == doc.name:
			frappe.db.set_value(
				"Project Waybill",
				wb_name,
				{
					"invoicing_status": "Uninvoiced",
					"sales_invoice": None,
				},
				update_modified=True,
			)


def get_linked_waybills(doc):
	"""
	Collect and extract bare waybill names from child table items.
	Handles values like 'WB-0001 (BK-1234), WB-0002' by stripping parentheses.
	"""
	waybills = set()
	for row in doc.get("items", []):
		raw_wb = getattr(row, "custom_waybills", None)
		if raw_wb:
			wb_list = [wb.strip() for wb in raw_wb.split(",") if wb.strip()]
			for item in wb_list:
				clean_wb = re.sub(r"\s*\(.*?\)", "", item).strip()
				if clean_wb:
					waybills.add(clean_wb)
	return list(waybills)


def generate_trip_name(leg, project):
	rand_num = random.randint(1000, 9999)
	l_str = (leg or "TRIP").strip()
	p_str = (project or "PROJECT").strip()
	return f"{l_str} - {p_str} - {rand_num}"


def parse_order_numbers(raw_str):
	"""Splits string by comma, whitespace, or newline into cleaned unique values."""
	if not raw_str:
		return []
	tokens = re.split(r"[\s,\n\r]+", str(raw_str).strip())
	return [t.strip() for t in tokens if t.strip()]


def normalize_clean(val):
	if not val:
		return ""
	return re.sub(r"[\s\-_/]+", "", str(val)).lower()


def _get_project_transport_route_names(project):
	"""
	Fetches routes directly from Project's custom_fleeto_project_routes child table.
	Falls back to Route Details from submitted waybills if empty.
	"""
	project_doc = frappe.get_cached_doc("Project", project)
	routes = []

	rows = project_doc.get(PROJECT_ROUTE_TABLE_FIELD) or []
	for row in rows:
		r = (
			getattr(row, "route", None)
			or getattr(row, "transport_route", None)
			or getattr(row, "route_master", None)
			or getattr(row, "route_name", None)
		)
		if r:
			routes.append(r.strip())

	if routes:
		return list(set(routes))

	wb_routes = frappe.db.sql(
		"""
		SELECT DISTINCT rd.route_master
		FROM `tabRoute Details` rd
		INNER JOIN `tabProject Waybill` pw ON pw.name = rd.parent
		WHERE pw.project = %s
		  AND pw.docstatus = 1
		  AND IFNULL(rd.route_master, '') != ''
		""",
		(project,),
		as_list=True,
	)
	return [r[0] for r in wb_routes if r[0]]


def _extract_route_rows(doc, child_table_field):
	rows = doc.get(child_table_field) or []
	extracted = []
	for row in rows:
		r = (
			getattr(row, "route", None)
			or getattr(row, "transport_route", None)
			or getattr(row, "route_master", None)
			or getattr(row, "route_name", None)
			or ""
		).strip()
		if r:
			extracted.append(r)
	return extracted


@frappe.whitelist()
def get_project_routes(project: str):
	project = (project or "").strip()
	if not project:
		return []

	route_names = []

	if frappe.db.exists("Project", project):
		project_doc = frappe.get_cached_doc("Project", project)
		route_names = _extract_route_rows(project_doc, PROJECT_ROUTE_TABLE_FIELD)

		if not route_names:
			route_names = _get_project_transport_route_names(project)

		customer = getattr(project_doc, "customer", None)
		if not route_names and customer and frappe.db.exists("Customer", customer):
			customer_doc = frappe.get_cached_doc("Customer", customer)
			route_names = _extract_route_rows(customer_doc, CUSTOMER_ROUTE_TABLE_FIELD)
	elif frappe.db.exists("Customer", project):
		customer_doc = frappe.get_cached_doc("Customer", project)
		route_names = _extract_route_rows(customer_doc, CUSTOMER_ROUTE_TABLE_FIELD)

	routes = []
	seen = set()

	for transport_route in route_names:
		if not transport_route or transport_route in seen:
			continue

		seen.add(transport_route)

		route_master_data = frappe.db.get_value(
			TRANSPORT_ROUTE_DOCTYPE,
			transport_route,
			["route_name", "loading", "off_loading"],
			as_dict=True,
		) or {}

		routes.append({
			"name": transport_route,
			"transport_route": transport_route,
			"route_name": route_master_data.get("route_name") or transport_route,
			"loading": route_master_data.get("loading") or "",
			"off_loading": route_master_data.get("off_loading") or "",
		})

	return routes


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def waybill_route_query(doctype, txt, searchfield, start, page_len, filters):
	project = (filters.get("project") if filters else "") or ""
	project = project.strip()
	if not project:
		return []

	transport_routes = _get_project_transport_route_names(project)
	if not transport_routes:
		return []

	return frappe.db.sql(
		"""
		SELECT name, route_name, loading, off_loading
		FROM `tabTransport Route`
		WHERE name IN %(transport_routes)s
		    AND (route_name LIKE %(txt)s OR name LIKE %(txt)s)
		ORDER BY route_name
		LIMIT %(start)s, %(page_len)s
		""",
		{
			"transport_routes": transport_routes,
			"txt": f"%{txt}%",
			"start": cint(start),
			"page_len": cint(page_len),
		},
		as_dict=True,
	)


@frappe.whitelist()
def get_project_trip_rules(project: str):
	if not project or not frappe.db.exists("Project", project):
		return {"round_trips": [], "per_legs": []}

	raw_data = frappe.db.get_value("Project", project, "custom_trip_pricing_rules")
	if not raw_data:
		return {"round_trips": [], "per_legs": []}

	try:
		if isinstance(raw_data, str):
			return json.loads(raw_data)
		return raw_data
	except Exception:
		return {"round_trips": [], "per_legs": []}


@frappe.whitelist()
def save_project_trip_rules(project: str, rules: str):
	if not project:
		frappe.throw(_("Project is required."))

	if isinstance(rules, dict):
		rules = json.dumps(rules)

	frappe.db.set_value("Project", project, "custom_trip_pricing_rules", rules)
	frappe.db.commit()
	return {"status": "success"}


def get_or_create_service_item(item_name, uom="Nos", rate=0.0):
	clean_name = (item_name or "").strip()
	if not clean_name:
		clean_name = "Transport Service"

	existing_item = frappe.db.get_value("Item", {"item_code": clean_name}, "name")
	if existing_item:
		if rate:
			frappe.db.set_value("Item", existing_item, "standard_rate", flt(rate))
		return existing_item

	existing_by_name = frappe.db.get_value("Item", {"item_name": clean_name}, "name")
	if existing_by_name:
		if rate:
			frappe.db.set_value("Item", existing_by_name, "standard_rate", flt(rate))
		return existing_by_name

	default_item_group = frappe.db.get_single_value("Stock Settings", "item_group") or "Services"
	if not frappe.db.exists("Item Group", default_item_group):
		default_item_group = "All Item Groups"

	item_doc = frappe.get_doc({
		"doctype": "Item",
		"item_code": clean_name,
		"item_name": clean_name,
		"item_group": default_item_group,
		"stock_uom": uom or "Nos",
		"standard_rate": flt(rate),
		"is_stock_item": 0,
		"is_sales_item": 1,
		"is_purchase_item": 0,
		"description": clean_name,
	})
	item_doc.insert(ignore_permissions=True)
	return item_doc.name


def get_leg_checks(rule, executed_leg):
	"""
	Run every check of a rule against an executed leg.
	Returns a list of (check_name, passed, text). `text` explains the failure when passed is False.
	"""
	checks = []

	target_leg = (rule.get("leg") or "").strip().lower()
	target_loading = (rule.get("loading") or "").strip().lower()
	target_off_loading = (rule.get("off_loading") or "").strip().lower()
	target_op = (rule.get("operation_type") or "").strip().lower()
	target_act = (rule.get("activity") or "").strip().lower()
	target_ctype = normalize_clean(rule.get("container_type") or "ALL")

	ex_leg = (executed_leg.get("leg") or "").strip().lower()
	ex_ld = (executed_leg.get("loading") or "").strip().lower()
	ex_od = (executed_leg.get("off_loading") or "").strip().lower()
	ex_op = (executed_leg.get("operation_type") or "").strip().lower()
	ex_act = (executed_leg.get("activity") or "").strip().lower()
	ex_ctype = normalize_clean(executed_leg.get("container_type") or "")

	if target_leg and (target_leg == ex_leg or normalize_clean(target_leg) == normalize_clean(ex_leg)):
		leg_match = True
	elif target_loading and target_off_loading:
		leg_match = (
			normalize_clean(target_loading) == normalize_clean(ex_ld)
			and normalize_clean(target_off_loading) == normalize_clean(ex_od)
		)
	elif target_leg:
		combos = [
			normalize_clean(f"{ex_ld}/{ex_od}"),
			normalize_clean(f"{ex_ld}-{ex_od}"),
		]
		leg_match = normalize_clean(target_leg) in combos
	else:
		leg_match = True

	rule_route = rule.get("leg") or f"{rule.get('loading') or ''}/{rule.get('off_loading') or ''}"
	if leg_match:
		checks.append(("route", True, f"route: OK ('{rule_route or 'any'}')"))
	else:
		checks.append((
			"route",
			False,
			f"route: rule '{rule_route}' vs leg '{executed_leg.get('leg') or ''}' ({ex_ld}/{ex_od})",
		))

	# Operation Type: case/space-insensitive ('EMPTY CONTAINER' == 'Empty Container')
	if target_op and normalize_clean(target_op) != normalize_clean(ex_op):
		checks.append((
			"operation",
			False,
			f"operation: rule '{rule.get('operation_type')}' vs leg '{executed_leg.get('operation_type') or '-'}'",
		))
	else:
		checks.append(("operation", True, f"operation: OK ('{rule.get('operation_type') or 'any'}')"))

	# Activity: case/space-insensitive
	if target_act and normalize_clean(target_act) != normalize_clean(ex_act):
		checks.append((
			"activity",
			False,
			f"activity: rule '{rule.get('activity')}' vs leg '{executed_leg.get('activity') or '-'}'",
		))
	else:
		checks.append(("activity", True, f"activity: OK ('{rule.get('activity') or 'any'}')"))

	# Container Type: 'ALL' matches all sizes, otherwise exact normalized match
	if target_ctype not in ["all", ""] and ex_ctype and target_ctype != ex_ctype:
		checks.append((
			"container type",
			False,
			f"container type: rule '{rule.get('container_type')}' vs leg '{executed_leg.get('container_type')}'",
		))
	else:
		checks.append(("container type", True, f"container type: OK ('{rule.get('container_type') or 'ALL'}')"))

	return checks


def get_leg_mismatches(rule, executed_leg):
	"""Return reasons why executed_leg fails the rule. Empty list = match."""
	return [text for _name, ok, text in get_leg_checks(rule, executed_leg) if not ok]


def does_leg_match_criteria(rule, executed_leg):
	return not get_leg_mismatches(rule, executed_leg)


def _fmt_leg(l):
	return (
		f"{l.get('leg') or '-'} [{l.get('loading') or '-'} > {l.get('off_loading') or '-'}] | "
		f"{l.get('activity') or '-'} | {l.get('operation_type') or '-'} | {l.get('container_type') or 'no type'}"
	)


def _fmt_rule_leg(l):
	"""Readable description of what a rule (or one round trip step) requires."""
	route = l.get("leg") or "any route"
	loading = l.get("loading") or ""
	off_loading = l.get("off_loading") or ""
	where = f" [{loading} > {off_loading}]" if loading and off_loading else ""
	return (
		f"route '{route}'{where} | activity: {l.get('activity') or 'any'}"
		f" | operation: {l.get('operation_type') or 'any'}"
		f" | container: {l.get('container_type') or 'ALL'}"
	)


def _rule_leg_dict(l):
	return {
		"route": l.get("leg") or "",
		"loading": l.get("loading") or "",
		"off_loading": l.get("off_loading") or "",
		"activity": l.get("activity") or "",
		"operation_type": l.get("operation_type") or "",
		"container_type": l.get("container_type") or "ALL",
	}


def _closest_rejections(rt_defs, pl_defs, leg, limit=5):
	"""
	For an unbilled leg: the rules (Round Trip and Per Leg) that came closest to matching, with reasons.
	"""
	scored = []

	for d in pl_defs:
		rule = d.get("rule")
		if rule is None:
			continue
		reasons = get_leg_mismatches(rule, leg)
		if reasons:
			scored.append((len(reasons), f"PL P{d['priority']} '{d['label']}': " + "; ".join(reasons)))
		else:
			scored.append((0, f"PL P{d['priority']} '{d['label']}': leg fits this rule"))

	for d in rt_defs:
		seq = d.get("legs") or []
		if not seq:
			continue
		best_step, best_reasons = None, None
		for n, step_rule in enumerate(seq, 1):
			reasons = get_leg_mismatches(step_rule, leg)
			if best_reasons is None or len(reasons) < len(best_reasons):
				best_step, best_reasons = n, reasons
		if not best_reasons:
			scored.append((
				0,
				f"RT P{d['priority']} '{d['label']}': leg fits sequence step {best_step}/{len(seq)}, "
				"but it was not part of a completed sequence on this container (see round trip checks)",
			))
		else:
			scored.append((
				len(best_reasons),
				f"RT P{d['priority']} '{d['label']}': closest is step {best_step}/{len(seq)} - "
				+ "; ".join(best_reasons),
			))

	scored.sort(key=lambda x: x[0])
	return [s[1] for s in scored[:limit]]


@frappe.whitelist()
def get_waybills_for_invoice_dialog_ui(
	customer,
	project,
	from_date=None,
	to_date=None,
	vessel_departure_from_date=None,
	vessel_departure_to_date=None,
	order_numbers=None,
	include_non_delivered=0,
	pricing_mode=None,
	trip_config=None,
):
	if isinstance(trip_config, str):
		try:
			trip_config = json.loads(trip_config)
		except Exception:
			trip_config = {}

	base_filters = {
		"customer": customer,
		"project": project,
		"docstatus": 1,
	}

	if not cint(include_non_delivered):
		base_filters["status"] = "Delivered"

	# Strict customer_po search
	parsed_pos = parse_order_numbers(order_numbers)
	if parsed_pos:
		base_filters["customer_po"] = ["in", parsed_pos]

	meta = frappe.get_meta("Project Waybill")
	vessel_date_field = (
		"custom_vessel_departure_date"
		if meta.has_field("custom_vessel_departure_date")
		else "vessel_departure_date"
	)

	fields = ["name", "posting_date", "status", "operation_type", "customer_po"]
	if meta.has_field(vessel_date_field):
		fields.append(vessel_date_field)
	if meta.has_field("booking_number"):
		fields.append("booking_number")
	elif meta.has_field("custom_booking_number"):
		fields.append("custom_booking_number as booking_number")

	# Date filters applied ONLY if provided
	posting_filters = dict(base_filters)
	has_posting_filter = bool(from_date or to_date)
	if from_date and to_date:
		posting_filters["posting_date"] = ["between", [from_date, to_date]]
	elif from_date:
		posting_filters["posting_date"] = [">=", from_date]
	elif to_date:
		posting_filters["posting_date"] = ["<=", to_date]

	has_vessel_filter = bool(vessel_departure_from_date or vessel_departure_to_date)

	def run_wb_query(flts):
		return frappe.get_all(
			"Project Waybill",
			filters=flts,
			fields=fields,
			order_by="posting_date asc, creation asc",
			limit=1000,
		)

	if not has_posting_filter and not has_vessel_filter:
		waybills = run_wb_query(base_filters)
		combined_waybills = {w.name: w for w in waybills}
	else:
		waybills_by_posting = run_wb_query(posting_filters) if has_posting_filter else []
		waybills_by_vessel = []
		if has_vessel_filter and meta.has_field(vessel_date_field):
			vessel_filters = dict(base_filters)
			if vessel_departure_from_date and vessel_departure_to_date:
				vessel_filters[vessel_date_field] = [
					"between",
					[vessel_departure_from_date, vessel_departure_to_date],
				]
			elif vessel_departure_from_date:
				vessel_filters[vessel_date_field] = [">=", vessel_departure_from_date]
			elif vessel_departure_to_date:
				vessel_filters[vessel_date_field] = ["<=", vessel_departure_to_date]

			waybills_by_vessel = run_wb_query(vessel_filters)

		combined_waybills = {}
		for w in waybills_by_posting + waybills_by_vessel:
			if w.name not in combined_waybills:
				combined_waybills[w.name] = w

	waybills = list(combined_waybills.values())

	if isinstance(trip_config, list):
		if pricing_mode == "Round Trip":
			trip_config = {"round_trips": trip_config, "per_legs": []}
		else:
			trip_config = {"round_trips": [], "per_legs": trip_config}

	round_trips = trip_config.get("round_trips", []) if isinstance(trip_config, dict) else []
	per_legs = trip_config.get("per_legs", []) if isinstance(trip_config, dict) else []

	if not waybills or (not round_trips and not per_legs):
		return waybills

	wb_names = list(combined_waybills.keys())
	wb_dict = combined_waybills

	routes = frappe.get_all(
		"Route Details",
		filters={"parent": ["in", wb_names]},
		fields=["parent", "route_master", "loading", "off_loading", "activity"],
	)

	containers = frappe.get_all(
		"Waybill Container",
		filters={"parent": ["in", wb_names]},
		fields=["parent", "container_type"],
	)
	wb_ctypes = defaultdict(list)
	for c in containers:
		wb_ctypes[c.parent].append(c.container_type or "")

	matching_wb_ids = set()
	for r in routes:
		wb = wb_dict.get(r.parent)
		c_types = wb_ctypes.get(r.parent, [""])

		for ct in c_types:
			executed_leg = {
				"leg": r.route_master,
				"loading": r.loading,
				"off_loading": r.off_loading,
				"operation_type": wb.operation_type if wb else "",
				"activity": r.activity,
				"container_type": ct,
			}

			matched = False
			for rt in round_trips:
				for seq_leg in rt.get("legs", []):
					if does_leg_match_criteria(seq_leg, executed_leg):
						matching_wb_ids.add(r.parent)
						matched = True
						break
				if matched:
					break

			if matched:
				break

			for pl in per_legs:
				if does_leg_match_criteria(pl, executed_leg):
					matching_wb_ids.add(r.parent)
					break

	return [w for w in waybills if w.name in matching_wb_ids]


@frappe.whitelist()
def get_items_from_waybills_ui(
	customer,
	project,
	from_date=None,
	to_date=None,
	vessel_departure_from_date=None,
	vessel_departure_to_date=None,
	order_numbers=None,
	waybills=None,
	fetch_automatically=0,
	include_non_delivered=0,
	pricing_mode=None,
	trip_config=None,
):
	if isinstance(waybills, str):
		try:
			waybills = json.loads(waybills)
		except Exception:
			waybills = [w.strip() for w in waybills.split(",") if w.strip()]
	waybills = waybills or []

	cleaned_waybills = []
	for wb in waybills:
		bare_id = re.sub(r"\s*\(.*?\)", "", str(wb)).strip()
		if bare_id:
			cleaned_waybills.append(bare_id)

	seen_wbs = set()
	deduped_waybills = []
	for wb in cleaned_waybills:
		if wb not in seen_wbs:
			seen_wbs.add(wb)
			deduped_waybills.append(wb)
	waybills = deduped_waybills

	if isinstance(trip_config, str):
		trip_config = json.loads(trip_config)
	trip_config = trip_config or {}

	if isinstance(trip_config, list):
		if pricing_mode == "Round Trip":
			trip_config = {"round_trips": trip_config, "per_legs": []}
		else:
			trip_config = {"round_trips": [], "per_legs": trip_config}

	raw_rt_rules = list(trip_config.get("round_trips", []))
	raw_pl_rules = list(trip_config.get("per_legs", []))

	raw_rt_rules.sort(key=lambda r: cint(r.get("priority")) if cint(r.get("priority")) > 0 else 9999)
	raw_pl_rules.sort(key=lambda r: cint(r.get("priority")) if cint(r.get("priority")) > 0 else 9999)

	if cint(fetch_automatically) or not waybills:
		eligible_wbs = get_waybills_for_invoice_dialog_ui(
			customer=customer,
			project=project,
			from_date=from_date,
			to_date=to_date,
			vessel_departure_from_date=vessel_departure_from_date,
			vessel_departure_to_date=vessel_departure_to_date,
			order_numbers=order_numbers,
			include_non_delivered=include_non_delivered,
			trip_config=trip_config,
		)
		waybills = [w["name"] if isinstance(w, dict) else w.name for w in eligible_wbs]

	if not waybills:
		frappe.throw(_("No matching Project Waybills found."))

	meta = frappe.get_meta("Project Waybill")
	booking_field = (
		"custom_booking_number"
		if meta.has_field("custom_booking_number")
		else ("booking_number" if meta.has_field("booking_number") else None)
	)

	fetch_fields = ["name", "operation_type", "posting_date", "status", "customer_po"]
	if booking_field:
		fetch_fields.append(f"{booking_field} as booking_number")

	wb_records = frappe.get_all(
		"Project Waybill",
		filters={"name": ["in", waybills]},
		fields=fetch_fields,
	)

	wb_op_map = {}
	wb_booking_map = {}
	wb_meta_map = {}

	for w in wb_records:
		wb_op_map[w.name] = (w.operation_type or "").strip().lower()
		b_no = (getattr(w, "booking_number", None) or "").strip()
		wb_booking_map[w.name] = b_no
		wb_meta_map[w.name] = {
			"name": w.name,
			"booking_number": b_no,
			"customer_po": w.customer_po or "",
			"posting_date": str(w.posting_date or ""),
			"status": w.status or "",
			"operation_type": w.operation_type or "",
		}

	containers = frappe.get_all(
		"Waybill Container",
		filters={"parent": ["in", waybills]},
		fields=["parent", "container_number", "container_type"],
		order_by="idx asc",
	)
	routes = frappe.get_all(
		"Route Details",
		filters={"parent": ["in", waybills]},
		fields=["parent", "route_master", "loading", "off_loading", "activity"],
		order_by="idx asc",
	)

	wb_containers = defaultdict(list)
	container_types_map = {}
	for c in containers:
		c_no = (c.container_number or "").strip()
		c_type = (c.container_type or "").strip().upper()
		if c_no:
			wb_containers[c.parent].append(c_no)
			container_types_map[c_no] = c_type

	wb_routes = defaultdict(list)
	for r in routes:
		wb_routes[r.parent].append(r)

	container_legs = defaultdict(list)
	for wb_id in waybills:
		r_list = wb_routes.get(wb_id, [])
		if not r_list:
			continue
		c_list = wb_containers.get(wb_id, [])
		targets = c_list if c_list else [f"BULK_{wb_id}"]

		for r in r_list:
			for t in targets:
				c_type = container_types_map.get(t, "")
				leg_info = {
					"waybill": wb_id,
					"leg": (r.route_master or "").strip().lower(),
					"loading": (r.loading or "").strip().lower(),
					"off_loading": (r.off_loading or "").strip().lower(),
					"activity": (r.activity or "").strip().lower(),
					"operation_type": wb_op_map.get(wb_id, ""),
					"container_type": c_type,
				}
				container_legs[t].append(leg_info)

	# 1. PREPARE ROUND TRIP STRUCTURE
	rt_defs = []
	for r in raw_rt_rules:
		t_name = r.get("trip_name") or generate_trip_name("Round Trip", project)
		rt_defs.append({
			"trip_label": t_name,
			"label": t_name,
			"rule": r,
			"priority": cint(r.get("priority")),
			"rate": flt(r.get("rate") or 0),
			"uom": r.get("uom") or "TRIP",
			"legs": r.get("legs") or [],
			"qty": 0,
			"waybills": set(),
		})

	# 2. PREPARE PER LEG STRUCTURE
	pl_defs = []
	for r in raw_pl_rules:
		t_name = r.get("trip_name") or generate_trip_name(r.get("leg") or "Leg", project)
		pl_defs.append({
			"rule": r,
			"item_name": t_name,
			"label": t_name,
			"priority": cint(r.get("priority")),
			"rate": flt(r.get("rate") or 0),
			"uom": r.get("uom") or "Nos",
			"qty": 0,
			"waybills": set(),
		})

	# 3. PRIORITY EXECUTION (with scan trace)
	stats = {"containers": 0, "legs": 0, "billed": 0, "unbilled": 0}
	detail_blocks = []  # (has_unbilled, text) one per container
	unbilled_summary = []
	scan_rows = []  # structured rows for the Trip Scan Breakdown report
	container_notes = defaultdict(list)  # container label -> round trip check notes

	for c_no, legs in container_legs.items():
		used = {}  # leg idx -> description of what consumed it
		block = []
		container_unbilled = 0
		stats["containers"] += 1
		stats["legs"] += len(legs)

		c_type = legs[0].get("container_type") or "no type"
		c_label = "No container (bulk)" if c_no.startswith("BULK_") else c_no
		c_wbs = sorted({l["waybill"] for l in legs})
		block.append(
			f"\nCONTAINER {c_label} ({c_type}) | Waybills: {', '.join(c_wbs)} | Legs: {len(legs)}"
		)
		block.append("  Legs found on this container:")
		for i, l in enumerate(legs, 1):
			block.append(f"    Leg {i} [{l['waybill']}]: {_fmt_leg(l)}")

		# Step A: Match Round Trips
		if rt_defs:
			block.append("  STEP A - ROUND TRIPS (priority order, legs are consumed once matched)")
		else:
			block.append("  STEP A - ROUND TRIPS: none configured")

		for rt in rt_defs:
			target_sequence = rt["legs"]
			seq_len = len(target_sequence)
			tag = f"RT P{rt['priority']} '{rt['label']}'"
			if not seq_len:
				block.append(f"    {tag}: skipped - no legs defined in its sequence")
				continue

			block.append(f"    {tag} - sequence needs {seq_len} leg(s)")
			cycles = 0
			while True:
				available = [i for i in range(len(legs)) if i not in used]
				if len(available) < seq_len:
					status = "REJECTED" if not cycles else f"stopped after {cycles} cycle(s)"
					note = f"{tag}: {status} - only {len(available)} unused leg(s), sequence needs {seq_len}"
					block.append(
						f"      Cycle {cycles + 1}: {'REJECTED' if not cycles else 'no further cycle'}"
						f" - only {len(available)} unused leg(s) left, the sequence needs {seq_len}"
					)
					container_notes[c_label].append(note)
					break

				matched = []
				fail = None
				step_log = []
				for step, t_rule in enumerate(target_sequence, 1):
					hit = None
					for a_idx in available:
						if a_idx not in matched and does_leg_match_criteria(t_rule, legs[a_idx]):
							hit = a_idx
							break
					if hit is None:
						fail = (step, t_rule)
						break
					matched.append(hit)
					step_log.append(
						f"        Step {step}/{seq_len} OK -> Leg {hit + 1} [{legs[hit]['waybill']}]"
					)

				if fail is None:
					cycles += 1
					rt["qty"] += 1
					block.append(f"      Cycle {cycles}: MATCHED - all {seq_len} step(s) found, legs consumed")
					block.extend(step_log)
					for step, idx in enumerate(matched, 1):
						used[idx] = f"{tag} (cycle {cycles}, step {step}/{seq_len})"
						rt["waybills"].add(legs[idx]["waybill"])
				else:
					step, t_rule = fail
					cands = [i for i in available if i not in matched]
					best = None
					for i in cands:
						rs = get_leg_mismatches(t_rule, legs[i])
						if best is None or len(rs) < len(best):
							best = rs
					why = "; ".join(best) if best else "no unused legs left"
					status = "REJECTED" if not cycles else f"stopped after {cycles} cycle(s)"
					note = (
						f"{tag}: {status} - sequence step {step}/{seq_len} ({_fmt_rule_leg(t_rule)}) "
						f"has no matching unused leg (closest: {why})"
					)
					container_notes[c_label].append(note)

					block.append(
						f"      Cycle {cycles + 1}: {'REJECTED' if not cycles else 'no further cycle'}"
						f" at step {step}/{seq_len}"
					)
					block.extend(step_log)
					block.append(f"        Step {step}/{seq_len} FAILED - needs: {_fmt_rule_leg(t_rule)}")
					if cands:
						block.append("        Unused legs checked against this step:")
						for i in cands[:MAX_CANDIDATES_SHOWN]:
							rs = get_leg_mismatches(t_rule, legs[i])
							block.append(f"          Leg {i + 1}: x " + "; ".join(rs))
						if len(cands) > MAX_CANDIDATES_SHOWN:
							block.append(f"          ... and {len(cands) - MAX_CANDIDATES_SHOWN} more leg(s)")
					else:
						block.append("        No unused legs left to try.")
					break

			if cycles:
				block.append(f"      => {tag} applied {cycles} time(s) on this container")

		# Step B: Match Per Leg for remaining unconsumed legs
		if pl_defs:
			block.append("  STEP B - PER LEG (only legs not used by a round trip, priority order)")
		else:
			block.append("  STEP B - PER LEG: none configured")
		for pl in pl_defs:
			tag = f"PL P{pl['priority']} '{pl['label']}'"
			took = []
			for idx, leg in enumerate(legs):
				if idx not in used and does_leg_match_criteria(pl["rule"], leg):
					used[idx] = tag
					pl["qty"] += 1
					pl["waybills"].add(leg["waybill"])
					took.append(idx + 1)
			if took:
				block.append(f"    {tag}: took Leg {', '.join(str(t) for t in took)}")

		# Per-leg verdicts
		block.append("  LEG VERDICTS")
		for idx, leg in enumerate(legs):
			head = f"    Leg {idx + 1} [{leg['waybill']}]: {_fmt_leg(leg)}"
			rej = []
			if idx in used:
				stats["billed"] += 1
				block.append(f"{head}\n        BILLED by {used[idx]}")
			else:
				stats["unbilled"] += 1
				container_unbilled += 1
				if pl_defs or rt_defs:
					rej = _closest_rejections(rt_defs, pl_defs, leg, limit=MAX_REJECTIONS_PER_LEG)
					rej_txt = "\n".join(f"           x {x}" for x in rej)
				else:
					rej_txt = "           x no Round Trip or Per Leg rules configured"
				block.append(
					f"{head}\n        NOT BILLED - no rule took this leg. Closest rejections:\n{rej_txt}"
				)
				unbilled_summary.append(f"  {leg['waybill']} | {c_label} | {_fmt_leg(leg)}")

			scan_rows.append({
				"waybill": leg["waybill"],
				"booking_number": wb_booking_map.get(leg["waybill"], ""),
				"container": c_label,
				"container_type": c_type,
				"route": leg["leg"],
				"loading": leg["loading"],
				"off_loading": leg["off_loading"],
				"activity": leg["activity"],
				"operation_type": leg["operation_type"],
				"status": "Billed" if idx in used else "Not Billed",
				"applied_rule": used.get(idx, ""),
				"closest_rejections": (
					" | ".join(x[:MAX_REJECTION_CHARS] for x in rej[:MAX_REJECTIONS_PER_LEG])
					if rej
					else ("" if idx in used else "No rules configured")
				),
			})

		detail_blocks.append((container_unbilled > 0, "\n".join(block)))

	def format_wb_display(wb_id):
		b_no = wb_booking_map.get(wb_id)
		return f"{wb_id} ({b_no})" if b_no else wb_id

	# 4. ASSEMBLE OUTPUT INVOICE ITEMS
	output_items = []

	for rt in rt_defs:
		if rt["qty"] > 0:
			item_code = get_or_create_service_item(rt["trip_label"], uom=rt["uom"], rate=rt["rate"])
			wb_sorted = sorted(rt["waybills"])
			wb_formatted = [format_wb_display(w) for w in wb_sorted]

			output_items.append({
				"item_code": item_code,
				"item_name": rt["trip_label"],
				"qty": rt["qty"],
				"rate": rt["rate"],
				"uom": rt["uom"],
				"custom_waybills": ", ".join(wb_formatted),
				"waybill_ids": wb_sorted,
			})

	for pl in pl_defs:
		if pl["qty"] > 0:
			item_code = get_or_create_service_item(pl["item_name"], uom=pl["uom"], rate=pl["rate"])
			wb_sorted = sorted(pl["waybills"])
			wb_formatted = [format_wb_display(w) for w in wb_sorted]

			output_items.append({
				"item_code": item_code,
				"item_name": pl["item_name"],
				"qty": pl["qty"],
				"rate": pl["rate"],
				"uom": pl["uom"],
				"custom_waybills": ", ".join(wb_formatted),
				"waybill_ids": wb_sorted,
			})

	# 5. ASSEMBLE METADATA FOR HTML SUMMARY
	detailed_wb_info = {}
	for wb_id, meta_info in wb_meta_map.items():
		detailed_wb_info[wb_id] = {
			**meta_info,
			"containers": wb_containers.get(wb_id, []),
			"routes": [
				{
					"route": r.route_master,
					"loading": r.loading,
					"off_loading": r.off_loading,
					"activity": r.activity,
				}
				for r in wb_routes.get(wb_id, [])
			],
		}

	# 6. SCAN BREAKDOWN TEXT
	wb_found = set(wb_meta_map.keys())
	wb_missing = [w for w in waybills if w not in wb_found]
	wb_no_routes = [w for w in waybills if w in wb_found and not wb_routes.get(w)]

	out = []
	out.append(f"TRIP SCAN BREAKDOWN | Project: {project} | Customer: {customer}")
	out.append(
		f"Mode: {'Fetch automatically' if cint(fetch_automatically) else 'Selected waybills'}"
		f" | Include non-delivered: {'Yes' if cint(include_non_delivered) else 'No'}"
	)
	out.append(
		f"Filters: posting {from_date or '-'} to {to_date or '-'}"
		f" | vessel {vessel_departure_from_date or '-'} to {vessel_departure_to_date or '-'}"
		f" | POs: {', '.join(parse_order_numbers(order_numbers)) or '-'}"
	)
	out.append("")
	out.append("== HOW THE SCAN WORKS ==")
	out.append("1. Every Route Details row of a waybill becomes a LEG, one leg per container")
	out.append("   (2 containers x 3 route rows = 6 legs). Waybills without containers are scanned as one bulk target.")
	out.append("2. Each container is scanned separately, with all of its legs together.")
	out.append("3. STEP A - Round Trip rules run first, in priority order. A round trip is complete only when")
	out.append("   EVERY step of its sequence is matched by a different unused leg. Matched legs are consumed,")
	out.append("   then the same rule tries again (another cycle) until it can no longer complete.")
	out.append("4. STEP B - Per Leg rules run next, in priority order, on the legs still unused.")
	out.append("   Each leg is billed by the first rule that matches it.")
	out.append("5. A leg matches a rule/step only if ALL checks pass: route, operation type, activity, container type")
	out.append("   (container type 'ALL' accepts any size). Comparison ignores case, spaces, '-', '_' and '/'.")
	out.append("6. A leg that no rule takes is NOT BILLED. 'x' lines show which check failed and the compared values.")
	out.append("")
	out.append("== COUNTS ==")
	out.append(
		f"Waybills scanned: {len(waybills)} | found: {len(wb_found)} | missing: {len(wb_missing)}"
		f" | without route details (skipped): {len(wb_no_routes)}"
	)
	out.append(
		f"Containers/targets: {stats['containers']} | Legs scanned: {stats['legs']}"
		f" | Billed: {stats['billed']} | Not billed: {stats['unbilled']}"
	)
	out.append(
		f"Rules: {len(rt_defs)} Round Trip, {len(pl_defs)} Per Leg"
		f" | Invoice lines produced: {len(output_items)}"
	)

	if wb_missing:
		out.append(f"Waybills not found: {', '.join(wb_missing)}")
	if wb_no_routes:
		out.append(f"Waybills skipped (no Route Details): {', '.join(wb_no_routes)}")

	out.append("")
	out.append("== RESULT BY RULE (priority order, with the legs each rule requires) ==")
	for kind, defs in (("RT", rt_defs), ("PL", pl_defs)):
		for d in defs:
			if kind == "RT" and not d["legs"]:
				out.append(f"[{kind} P{d['priority']}] {d['label']}: IGNORED - no legs defined in sequence")
				continue
			if d["qty"] > 0:
				out.append(
					f"[{kind} P{d['priority']}] {d['label']}: APPLIED qty {d['qty']} x {d['rate']} {d['uom']}"
					f" = {flt(d['qty']) * flt(d['rate'])} | Waybills: {', '.join(sorted(d['waybills']))}"
				)
			else:
				out.append(
					f"[{kind} P{d['priority']}] {d['label']}: NOT APPLIED - 0 matches"
					f" (see NOT BILLED LEGS and the container detail for the reasons)"
				)

			if kind == "RT":
				out.append(f"      Sequence - {len(d['legs'])} leg(s), all must be matched in this order:")
				for n, s_leg in enumerate(d["legs"], 1):
					out.append(f"        {n}. {_fmt_rule_leg(s_leg)}")
			else:
				out.append(f"      Matches a single leg where: {_fmt_rule_leg(d['rule'])}")

	if unbilled_summary:
		out.append("")
		out.append(f"== NOT BILLED LEGS ({len(unbilled_summary)}) ==")
		out.extend(unbilled_summary)

	head_text = "\n".join(out)
	detail_header = ["", "== DETAIL PER CONTAINER (how each container was scanned and why legs were rejected) =="]
	scan_breakdown = head_text + "\n" + "\n".join(detail_header + [b for _flag, b in detail_blocks])

	if len(scan_breakdown) > MAX_BREAKDOWN_CHARS:
		# Keep the summary; fill the rest with container detail, containers with not-billed legs first.
		if len(head_text) >= MAX_BREAKDOWN_CHARS:
			scan_breakdown = (
				head_text[:MAX_BREAKDOWN_CHARS]
				+ "\n... (truncated: see Trip Scan Summary / Report)"
			)
		else:
			budget = MAX_BREAKDOWN_CHARS - len(head_text) - 400
			kept, used_chars, omitted = [], 0, 0
			for _flag, text in sorted(detail_blocks, key=lambda x: not x[0]):
				if used_chars + len(text) + 1 > budget:
					omitted += 1
					continue
				kept.append(text)
				used_chars += len(text) + 1
			scan_breakdown = (
				head_text
				+ "\n"
				+ "\n".join(detail_header + kept)
				+ f"\n\n... ({omitted} container(s) not shown to keep the invoice light; "
				"containers with not-billed legs are listed first. Full detail: Trip Scan Summary / Report)"
			)

	# 7. STRUCTURED SUMMARY (drives the HTML breakdown on the invoice)
	rules_summary = []
	for kind, defs in (("Round Trip", rt_defs), ("Per Leg", pl_defs)):
		for d in defs:
			if kind == "Round Trip" and not d["legs"]:
				rule_status = "Ignored"
			elif d["qty"] > 0:
				rule_status = "Applied"
			else:
				rule_status = "Not Applied"

			if kind == "Round Trip":
				rule_legs = [_rule_leg_dict(x) for x in d["legs"]]
			else:
				rule_legs = [_rule_leg_dict(d["rule"])]

			rules_summary.append({
				"kind": kind,
				"priority": d["priority"],
				"label": d["label"],
				"status": rule_status,
				"qty": d["qty"],
				"rate": d["rate"],
				"uom": d["uom"],
				"amount": flt(d["qty"]) * flt(d["rate"]),
				"waybills": sorted(d["waybills"]),
				"legs": rule_legs,
			})

	# Compact: store every distinct reason text once and point to it by position
	rej_pool, rej_index = [], {}
	for row in scan_rows:
		text = row.pop("closest_rejections", "")
		if text:
			row["rej_id"] = _pool_add(rej_pool, rej_index, text)
	compact_notes = {
		k: [_pool_add(rej_pool, rej_index, n[:MAX_NOTE_CHARS]) for n in v[:MAX_NOTES_PER_CONTAINER]]
		for k, v in container_notes.items()
	}
	scan_rows, rows_dropped = _limit_scan_rows(scan_rows)

	scan_summary = {
		"project": project,
		"customer": customer,
		"mode": "Fetch automatically" if cint(fetch_automatically) else "Selected waybills",
		"include_non_delivered": bool(cint(include_non_delivered)),
		"filters": {
			"posting_from": str(from_date or ""),
			"posting_to": str(to_date or ""),
			"vessel_from": str(vessel_departure_from_date or ""),
			"vessel_to": str(vessel_departure_to_date or ""),
			"customer_pos": parse_order_numbers(order_numbers),
		},
		"counts": {
			"waybills_scanned": len(waybills),
			"waybills_found": len(wb_found),
			"waybills_missing": len(wb_missing),
			"waybills_no_routes": len(wb_no_routes),
			"containers": stats["containers"],
			"legs": stats["legs"],
			"billed": stats["billed"],
			"unbilled": stats["unbilled"],
			"rt_rules": len(rt_defs),
			"pl_rules": len(pl_defs),
			"invoice_lines": len(output_items),
		},
		"missing_waybills": wb_missing,
		"no_route_waybills": wb_no_routes,
		"rules": rules_summary,
		"container_notes": compact_notes,
		"rejections": rej_pool,
		"rows_dropped": rows_dropped,
		"invoice_total": sum(flt(i["qty"]) * flt(i["rate"]) for i in output_items),
	}

	return {
		"status": "success",
		"items": output_items,
		"waybill_details": detailed_wb_info,
		"scan_breakdown": scan_breakdown,
		"scan_rows": scan_rows,
		"scan_summary": scan_summary,
	}