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


def get_leg_mismatches(rule, executed_leg):
	"""Return reasons why executed_leg fails the rule. Empty list = match."""
	reasons = []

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

	if not leg_match:
		rule_route = rule.get("leg") or f"{rule.get('loading') or ''}/{rule.get('off_loading') or ''}"
		reasons.append(
			f"route: rule '{rule_route}' vs leg '{executed_leg.get('leg') or ''}' ({ex_ld}/{ex_od})"
		)

	# Operation Type: case/space-insensitive ('EMPTY CONTAINER' == 'Empty Container')
	if target_op and normalize_clean(target_op) != normalize_clean(ex_op):
		reasons.append(
			f"operation: rule '{rule.get('operation_type')}' vs leg '{executed_leg.get('operation_type') or '-'}'"
		)

	# Activity: case/space-insensitive
	if target_act and normalize_clean(target_act) != normalize_clean(ex_act):
		reasons.append(
			f"activity: rule '{rule.get('activity')}' vs leg '{executed_leg.get('activity') or '-'}'"
		)

	# Container Type: 'ALL' matches all sizes, otherwise exact normalized match
	if target_ctype not in ["all", ""] and ex_ctype and target_ctype != ex_ctype:
		reasons.append(
			f"container type: rule '{rule.get('container_type')}' vs leg '{executed_leg.get('container_type')}'"
		)

	return reasons


def does_leg_match_criteria(rule, executed_leg):
	return not get_leg_mismatches(rule, executed_leg)


def _fmt_leg(l):
	return (
		f"{l.get('leg') or '-'} [{l.get('loading') or '-'} > {l.get('off_loading') or '-'}] | "
		f"{l.get('activity') or '-'} | {l.get('operation_type') or '-'} | {l.get('container_type') or 'no type'}"
	)


def _closest_rejections(rule_defs, kind, leg, limit=5):
	"""For an unbilled leg: the rules that came closest to matching, with reasons."""
	scored = []
	for d in rule_defs:
		rule = d.get("rule")
		if rule is None:
			continue
		reasons = get_leg_mismatches(rule, leg)
		scored.append((len(reasons), f"{kind} P{d['priority']} '{d['label']}': " + "; ".join(reasons)))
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
	detail = []
	unbilled_summary = []
	scan_rows = []  # structured rows for the Trip Scan Breakdown report
	container_notes = defaultdict(list)  # container label -> round trip check notes

	for c_no, legs in container_legs.items():
		used = {}  # leg idx -> description of what consumed it
		stats["containers"] += 1
		stats["legs"] += len(legs)

		c_type = legs[0].get("container_type") or "no type"
		c_label = "No container (bulk)" if c_no.startswith("BULK_") else c_no
		c_wbs = sorted({l["waybill"] for l in legs})
		detail.append(
			f"\nCONTAINER {c_label} ({c_type}) | Waybills: {', '.join(c_wbs)} | Legs: {len(legs)}"
		)

		# Step A: Match Round Trips
		for rt in rt_defs:
			target_sequence = rt["legs"]
			seq_len = len(target_sequence)
			tag = f"RT P{rt['priority']} '{rt['label']}'"
			if not seq_len:
				continue

			cycles = 0
			while True:
				available = [i for i in range(len(legs)) if i not in used]
				if len(available) < seq_len:
					status = "REJECTED" if not cycles else f"stopped after {cycles} cycle(s)"
					note = f"{tag}: {status} - only {len(available)} unused leg(s), sequence needs {seq_len}"
					detail.append(f"  - {note}")
					container_notes[c_label].append(note)
					break

				matched = []
				fail = None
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

				if fail is None:
					cycles += 1
					rt["qty"] += 1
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
					note = f"{tag}: {status} - sequence step {step}/{seq_len} has no matching unused leg (closest: {why})"
					detail.append(f"  - {note}")
					container_notes[c_label].append(note)
					break

		# Step B: Match Per Leg for remaining unconsumed legs
		for pl in pl_defs:
			tag = f"PL P{pl['priority']} '{pl['label']}'"
			for idx, leg in enumerate(legs):
				if idx not in used and does_leg_match_criteria(pl["rule"], leg):
					used[idx] = tag
					pl["qty"] += 1
					pl["waybills"].add(leg["waybill"])

		# Per-leg verdicts
		for idx, leg in enumerate(legs):
			head = f"  Leg {idx + 1} [{leg['waybill']}]: {_fmt_leg(leg)}"
			rej = []
			if idx in used:
				stats["billed"] += 1
				detail.append(f"{head}\n      BILLED by {used[idx]}")
			else:
				stats["unbilled"] += 1
				if pl_defs:
					rej = _closest_rejections(pl_defs, "PL", leg)
					rej_txt = "\n".join(f"         x {x}" for x in rej)
				else:
					rej_txt = "         x no Per Leg rules configured"
				detail.append(
					f"{head}\n      NOT BILLED - no rule took this leg. Closest per-leg rejections:\n{rej_txt}"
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
				"closest_rejections": " | ".join(rej) if rej else ("" if idx in used else "No Per Leg rules configured"),
			})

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
	out.append("== RESULT BY RULE (priority order) ==")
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
				out.append(f"[{kind} P{d['priority']}] {d['label']}: NOT APPLIED - 0 matches")

	if unbilled_summary:
		out.append("")
		out.append(f"== NOT BILLED LEGS ({len(unbilled_summary)}) ==")
		out.extend(unbilled_summary)

	out.append("")
	out.append("== DETAIL PER CONTAINER ==")
	out.extend(detail)

	scan_breakdown = "\n".join(out)
	if len(scan_breakdown) > 200000:
		scan_breakdown = scan_breakdown[:200000] + "\n... (truncated)"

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
			})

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
		"container_notes": dict(container_notes),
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