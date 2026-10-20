# import json
# import random
# import re
# from collections import defaultdict

# import frappe
# from frappe import _
# from frappe.utils import cint, flt

# PROJECT_ROUTE_TABLE_FIELD = "custom_fleeto_project_routes"
# CUSTOMER_ROUTE_TABLE_FIELD = "custom_fleeto_customer_routes"
# TRANSPORT_ROUTE_DOCTYPE = "Transport Route"


# def on_submit_sales_invoice(doc, method=None):
# 	"""Link Sales Invoice and set invoicing_status to 'Invoiced' on submitted Project Waybills."""
# 	waybill_names = get_linked_waybills(doc)
# 	if not waybill_names:
# 		return

# 	for wb_name in waybill_names:
# 		wb_data = frappe.db.get_value(
# 			"Project Waybill",
# 			wb_name,
# 			["docstatus", "status"],
# 			as_dict=True,
# 		)

# 		if not wb_data:
# 			continue

# 		if wb_data.docstatus == 1:
# 			frappe.db.set_value(
# 				"Project Waybill",
# 				wb_name,
# 				{
# 					"invoicing_status": "Invoiced",
# 					"sales_invoice": doc.name,
# 				},
# 				update_modified=True,
# 			)


# def on_cancel_sales_invoice(doc, method=None):
# 	"""Clear Sales Invoice link and reset invoicing_status upon cancellation."""
# 	waybill_names = get_linked_waybills(doc)
# 	if not waybill_names:
# 		return

# 	for wb_name in waybill_names:
# 		wb_data = frappe.db.get_value(
# 			"Project Waybill",
# 			wb_name,
# 			["invoicing_status", "sales_invoice"],
# 			as_dict=True,
# 		)

# 		if not wb_data:
# 			continue

# 		if wb_data.sales_invoice == doc.name:
# 			frappe.db.set_value(
# 				"Project Waybill",
# 				wb_name,
# 				{
# 					"invoicing_status": "Uninvoiced",
# 					"sales_invoice": None,
# 				},
# 				update_modified=True,
# 			)


# def get_linked_waybills(doc):
# 	"""
# 	Collect and extract bare waybill names from child table items.
# 	Handles values like 'WB-0001 (BK-1234), WB-0002' by stripping parentheses.
# 	"""
# 	waybills = set()
# 	for row in doc.get("items", []):
# 		raw_wb = getattr(row, "custom_waybills", None)
# 		if raw_wb:
# 			wb_list = [wb.strip() for wb in raw_wb.split(",") if wb.strip()]
# 			for item in wb_list:
# 				clean_wb = re.sub(r"\s*\(.*?\)", "", item).strip()
# 				if clean_wb:
# 					waybills.add(clean_wb)
# 	return list(waybills)


# def generate_trip_name(leg, project):
# 	rand_num = random.randint(1000, 9999)
# 	l_str = (leg or "TRIP").strip()
# 	p_str = (project or "PROJECT").strip()
# 	return f"{l_str} - {p_str} - {rand_num}"


# def _get_project_transport_route_names(project):
# 	"""
# 	Fetches routes directly from Project's custom_fleeto_project_routes child table.
# 	Falls back to Route Details from submitted waybills if empty.
# 	"""
# 	project_doc = frappe.get_cached_doc("Project", project)
# 	routes = []

# 	rows = project_doc.get(PROJECT_ROUTE_TABLE_FIELD) or []
# 	for row in rows:
# 		r = (
# 			getattr(row, "route", None)
# 			or getattr(row, "transport_route", None)
# 			or getattr(row, "route_master", None)
# 			or getattr(row, "route_name", None)
# 		)
# 		if r:
# 			routes.append(r.strip())

# 	if routes:
# 		return list(set(routes))

# 	wb_routes = frappe.db.sql(
# 		"""
# 		SELECT DISTINCT rd.route_master
# 		FROM `tabRoute Details` rd
# 		INNER JOIN `tabProject Waybill` pw ON pw.name = rd.parent
# 		WHERE pw.project = %s
# 		  AND pw.docstatus = 1
# 		  AND IFNULL(rd.route_master, '') != ''
# 		""",
# 		(project,),
# 		as_list=True,
# 	)
# 	return [r[0] for r in wb_routes if r[0]]


# def _extract_route_rows(doc, child_table_field):
# 	rows = doc.get(child_table_field) or []
# 	extracted = []
# 	for row in rows:
# 		r = (
# 			getattr(row, "route", None)
# 			or getattr(row, "transport_route", None)
# 			or getattr(row, "route_master", None)
# 			or getattr(row, "route_name", None)
# 			or ""
# 		).strip()
# 		if r:
# 			extracted.append(r)
# 	return extracted


# @frappe.whitelist()
# def get_project_routes(project: str):
# 	project = (project or "").strip()
# 	if not project:
# 		return []

# 	route_names = []

# 	if frappe.db.exists("Project", project):
# 		project_doc = frappe.get_cached_doc("Project", project)
# 		route_names = _extract_route_rows(project_doc, PROJECT_ROUTE_TABLE_FIELD)

# 		if not route_names:
# 			route_names = _get_project_transport_route_names(project)

# 		customer = getattr(project_doc, "customer", None)
# 		if not route_names and customer and frappe.db.exists("Customer", customer):
# 			customer_doc = frappe.get_cached_doc("Customer", customer)
# 			route_names = _extract_route_rows(customer_doc, CUSTOMER_ROUTE_TABLE_FIELD)
# 	elif frappe.db.exists("Customer", project):
# 		customer_doc = frappe.get_cached_doc("Customer", project)
# 		route_names = _extract_route_rows(customer_doc, CUSTOMER_ROUTE_TABLE_FIELD)

# 	routes = []
# 	seen = set()

# 	for transport_route in route_names:
# 		if not transport_route or transport_route in seen:
# 			continue

# 		seen.add(transport_route)

# 		route_master_data = frappe.db.get_value(
# 			TRANSPORT_ROUTE_DOCTYPE,
# 			transport_route,
# 			["route_name", "loading", "off_loading"],
# 			as_dict=True,
# 		) or {}

# 		routes.append({
# 			"name": transport_route,
# 			"transport_route": transport_route,
# 			"route_name": route_master_data.get("route_name") or transport_route,
# 			"loading": route_master_data.get("loading") or "",
# 			"off_loading": route_master_data.get("off_loading") or "",
# 		})

# 	return routes


# @frappe.whitelist()
# @frappe.validate_and_sanitize_search_inputs
# def waybill_route_query(doctype, txt, searchfield, start, page_len, filters):
# 	project = (filters.get("project") if filters else "") or ""
# 	project = project.strip()
# 	if not project:
# 		return []

# 	transport_routes = _get_project_transport_route_names(project)
# 	if not transport_routes:
# 		return []

# 	return frappe.db.sql(
# 		"""
# 		SELECT name, route_name, loading, off_loading
# 		FROM `tabTransport Route`
# 		WHERE name IN %(transport_routes)s
# 		    AND (route_name LIKE %(txt)s OR name LIKE %(txt)s)
# 		ORDER BY route_name
# 		LIMIT %(start)s, %(page_len)s
# 		""",
# 		{
# 			"transport_routes": transport_routes,
# 			"txt": f"%{txt}%",
# 			"start": cint(start),
# 			"page_len": cint(page_len),
# 		},
# 		as_dict=True,
# 	)


# @frappe.whitelist()
# def get_project_trip_rules(project: str):
# 	if not project or not frappe.db.exists("Project", project):
# 		return {"round_trips": [], "per_legs": []}

# 	raw_data = frappe.db.get_value("Project", project, "custom_trip_pricing_rules")
# 	if not raw_data:
# 		return {"round_trips": [], "per_legs": []}

# 	try:
# 		if isinstance(raw_data, str):
# 			return json.loads(raw_data)
# 		return raw_data
# 	except Exception:
# 		return {"round_trips": [], "per_legs": []}


# @frappe.whitelist()
# def save_project_trip_rules(project: str, rules: str):
# 	if not project:
# 		frappe.throw(_("Project is required."))

# 	if isinstance(rules, dict):
# 		rules = json.dumps(rules)

# 	frappe.db.set_value("Project", project, "custom_trip_pricing_rules", rules)
# 	frappe.db.commit()
# 	return {"status": "success"}


# def get_or_create_service_item(item_name, uom="Nos", rate=0.0):
# 	clean_name = (item_name or "").strip()
# 	if not clean_name:
# 		clean_name = "Transport Service"

# 	existing_item = frappe.db.get_value("Item", {"item_code": clean_name}, "name")
# 	if existing_item:
# 		if rate:
# 			frappe.db.set_value("Item", existing_item, "standard_rate", flt(rate))
# 		return existing_item

# 	existing_by_name = frappe.db.get_value("Item", {"item_name": clean_name}, "name")
# 	if existing_by_name:
# 		if rate:
# 			frappe.db.set_value("Item", existing_by_name, "standard_rate", flt(rate))
# 		return existing_by_name

# 	default_item_group = frappe.db.get_single_value("Stock Settings", "item_group") or "Services"
# 	if not frappe.db.exists("Item Group", default_item_group):
# 		default_item_group = "All Item Groups"

# 	item_doc = frappe.get_doc({
# 		"doctype": "Item",
# 		"item_code": clean_name,
# 		"item_name": clean_name,
# 		"item_group": default_item_group,
# 		"stock_uom": uom or "Nos",
# 		"standard_rate": flt(rate),
# 		"is_stock_item": 0,
# 		"is_sales_item": 1,
# 		"is_purchase_item": 0,
# 		"description": clean_name,
# 	})
# 	item_doc.insert(ignore_permissions=True)
# 	return item_doc.name


# def does_leg_match_criteria(rule, executed_leg):
# 	target_leg = (rule.get("leg") or "").strip().lower()
# 	target_loading = (rule.get("loading") or "").strip().lower()
# 	target_off_loading = (rule.get("off_loading") or "").strip().lower()
# 	target_op = (rule.get("operation_type") or "").strip().lower()
# 	target_act = (rule.get("activity") or "").strip().lower()
# 	target_ctype = (rule.get("container_type") or "").strip().upper()

# 	ex_leg = (executed_leg.get("leg") or "").strip().lower()
# 	ex_ld = (executed_leg.get("loading") or "").strip().lower()
# 	ex_od = (executed_leg.get("off_loading") or "").strip().lower()
# 	ex_op = (executed_leg.get("operation_type") or "").strip().lower()
# 	ex_act = (executed_leg.get("activity") or "").strip().lower()
# 	ex_ctype = (executed_leg.get("container_type") or "").strip().upper()

# 	leg_match = False
# 	if target_leg and target_leg == ex_leg:
# 		leg_match = True
# 	elif target_loading and target_off_loading:
# 		leg_match = (target_loading == ex_ld and target_off_loading == ex_od)
# 	elif target_leg:
# 		combos = [f"{ex_ld}/{ex_od}", f"{ex_ld} - {ex_od}", f"{ex_ld} -> {ex_od}"]
# 		leg_match = target_leg in combos
# 	else:
# 		leg_match = True

# 	if not leg_match:
# 		return False

# 	if target_op and target_op != ex_op:
# 		return False

# 	if target_act and target_act != ex_act:
# 		return False

# 	if target_ctype and target_ctype != "ALL" and ex_ctype and target_ctype != ex_ctype:
# 		return False

# 	return True


# @frappe.whitelist()
# def get_waybills_for_invoice_dialog_ui(
# 	customer,
# 	project,
# 	from_date=None,
# 	to_date=None,
# 	vessel_departure_from_date=None,
# 	vessel_departure_to_date=None,
# 	include_non_delivered=0,
# 	pricing_mode=None,
# 	trip_config=None,
# ):
# 	if isinstance(trip_config, str):
# 		try:
# 			trip_config = json.loads(trip_config)
# 		except Exception:
# 			trip_config = {}

# 	base_filters = {
# 		"customer": customer,
# 		"project": project,
# 		"docstatus": 1,
# 	}

# 	if not cint(include_non_delivered):
# 		base_filters["status"] = "Delivered"

# 	meta = frappe.get_meta("Project Waybill")
# 	vessel_date_field = (
# 		"custom_vessel_departure_date"
# 		if meta.has_field("custom_vessel_departure_date")
# 		else "vessel_departure_date"
# 	)
# 	booking_no_field = (
# 		"custom_booking_number"
# 		if meta.has_field("custom_booking_number")
# 		else "booking_number"
# 	)

# 	fields = ["name", "posting_date", "status", "operation_type"]
# 	if meta.has_field(vessel_date_field):
# 		fields.append(vessel_date_field)
# 	if meta.has_field(booking_no_field):
# 		fields.append(f"{booking_no_field} as booking_number")

# 	posting_filters = dict(base_filters)
# 	if from_date and to_date:
# 		posting_filters["posting_date"] = ["between", [from_date, to_date]]
# 	elif from_date:
# 		posting_filters["posting_date"] = [">=", from_date]
# 	elif to_date:
# 		posting_filters["posting_date"] = ["<=", to_date]

# 	waybills_by_posting = frappe.get_all(
# 		"Project Waybill",
# 		filters=posting_filters,
# 		fields=fields,
# 		order_by="posting_date asc, creation asc",
# 	)

# 	waybills_by_vessel = []
# 	has_vessel_filter = bool(vessel_departure_from_date or vessel_departure_to_date)
# 	if has_vessel_filter and meta.has_field(vessel_date_field):
# 		vessel_filters = dict(base_filters)
# 		if vessel_departure_from_date and vessel_departure_to_date:
# 			vessel_filters[vessel_date_field] = [
# 				"between",
# 				[vessel_departure_from_date, vessel_departure_to_date],
# 			]
# 		elif vessel_departure_from_date:
# 			vessel_filters[vessel_date_field] = [">=", vessel_departure_from_date]
# 		elif vessel_departure_to_date:
# 			vessel_filters[vessel_date_field] = ["<=", vessel_departure_to_date]

# 		waybills_by_vessel = frappe.get_all(
# 			"Project Waybill",
# 			filters=vessel_filters,
# 			fields=fields,
# 			order_by="posting_date asc, creation asc",
# 		)

# 	combined_waybills = {}
# 	for w in waybills_by_posting + waybills_by_vessel:
# 		if w.name not in combined_waybills:
# 			combined_waybills[w.name] = w

# 	waybills = list(combined_waybills.values())

# 	if isinstance(trip_config, list):
# 		if pricing_mode == "Round Trip":
# 			trip_config = {"round_trips": trip_config, "per_legs": []}
# 		else:
# 			trip_config = {"round_trips": [], "per_legs": trip_config}

# 	round_trips = trip_config.get("round_trips", []) if isinstance(trip_config, dict) else []
# 	per_legs = trip_config.get("per_legs", []) if isinstance(trip_config, dict) else []

# 	if not waybills or (not round_trips and not per_legs):
# 		return waybills

# 	wb_names = list(combined_waybills.keys())
# 	wb_dict = combined_waybills

# 	routes = frappe.get_all(
# 		"Route Details",
# 		filters={"parent": ["in", wb_names]},
# 		fields=["parent", "route_master", "loading", "off_loading", "activity"],
# 	)

# 	containers = frappe.get_all(
# 		"Waybill Container",
# 		filters={"parent": ["in", wb_names]},
# 		fields=["parent", "container_type"],
# 	)
# 	wb_ctypes = defaultdict(list)
# 	for c in containers:
# 		wb_ctypes[c.parent].append(c.container_type or "")

# 	matching_wb_ids = set()
# 	for r in routes:
# 		wb = wb_dict.get(r.parent)
# 		c_types = wb_ctypes.get(r.parent, [""])

# 		for ct in c_types:
# 			executed_leg = {
# 				"leg": r.route_master,
# 				"loading": r.loading,
# 				"off_loading": r.off_loading,
# 				"operation_type": wb.operation_type if wb else "",
# 				"activity": r.activity,
# 				"container_type": ct,
# 			}

# 			matched = False
# 			for rt in round_trips:
# 				for seq_leg in rt.get("legs", []):
# 					if does_leg_match_criteria(seq_leg, executed_leg):
# 						matching_wb_ids.add(r.parent)
# 						matched = True
# 						break
# 				if matched:
# 					break

# 			if matched:
# 				break

# 			for pl in per_legs:
# 				if does_leg_match_criteria(pl, executed_leg):
# 					matching_wb_ids.add(r.parent)
# 					break

# 	return [w for w in waybills if w.name in matching_wb_ids]


# @frappe.whitelist()
# def get_items_from_waybills_ui(
# 	customer,
# 	project,
# 	from_date=None,
# 	to_date=None,
# 	vessel_departure_from_date=None,
# 	vessel_departure_to_date=None,
# 	waybills=None,
# 	fetch_automatically=0,
# 	include_non_delivered=0,
# 	pricing_mode=None,
# 	trip_config=None,
# ):
# 	if isinstance(waybills, str):
# 		try:
# 			waybills = json.loads(waybills)
# 		except Exception:
# 			waybills = [w.strip() for w in waybills.split(",") if w.strip()]
# 	waybills = waybills or []

# 	cleaned_waybills = []
# 	for wb in waybills:
# 		bare_id = re.sub(r"\s*\(.*?\)", "", str(wb)).strip()
# 		if bare_id:
# 			cleaned_waybills.append(bare_id)

# 	seen_wbs = set()
# 	deduped_waybills = []
# 	for wb in cleaned_waybills:
# 		if wb not in seen_wbs:
# 			seen_wbs.add(wb)
# 			deduped_waybills.append(wb)
# 	waybills = deduped_waybills

# 	if isinstance(trip_config, str):
# 		trip_config = json.loads(trip_config)
# 	trip_config = trip_config or {}

# 	if isinstance(trip_config, list):
# 		if pricing_mode == "Round Trip":
# 			trip_config = {"round_trips": trip_config, "per_legs": []}
# 		else:
# 			trip_config = {"round_trips": [], "per_legs": trip_config}

# 	# Sort by priority ascending (1 = highest priority)
# 	raw_rt_rules = list(trip_config.get("round_trips", []))
# 	raw_pl_rules = list(trip_config.get("per_legs", []))

# 	raw_rt_rules.sort(key=lambda r: cint(r.get("priority")) if cint(r.get("priority")) > 0 else 9999)
# 	raw_pl_rules.sort(key=lambda r: cint(r.get("priority")) if cint(r.get("priority")) > 0 else 9999)

# 	if cint(fetch_automatically) or not waybills:
# 		eligible_wbs = get_waybills_for_invoice_dialog_ui(
# 			customer=customer,
# 			project=project,
# 			from_date=from_date,
# 			to_date=to_date,
# 			vessel_departure_from_date=vessel_departure_from_date,
# 			vessel_departure_to_date=vessel_departure_to_date,
# 			include_non_delivered=include_non_delivered,
# 			trip_config=trip_config,
# 		)
# 		waybills = [w["name"] if isinstance(w, dict) else w.name for w in eligible_wbs]

# 	if not waybills:
# 		frappe.throw(_("No matching Project Waybills found."))

# 	meta = frappe.get_meta("Project Waybill")
# 	booking_field = (
# 		"custom_booking_number"
# 		if meta.has_field("custom_booking_number")
# 		else "booking_number"
# 	)

# 	fetch_fields = ["name", "operation_type", "posting_date", "status"]
# 	if meta.has_field(booking_field):
# 		fetch_fields.append(f"{booking_field} as booking_number")

# 	wb_records = frappe.get_all(
# 		"Project Waybill",
# 		filters={"name": ["in", waybills]},
# 		fields=fetch_fields,
# 	)

# 	wb_op_map = {}
# 	wb_booking_map = {}
# 	wb_meta_map = {}

# 	for w in wb_records:
# 		wb_op_map[w.name] = (w.operation_type or "").strip().lower()
# 		b_no = (getattr(w, "booking_number", None) or "").strip()
# 		wb_booking_map[w.name] = b_no
# 		wb_meta_map[w.name] = {
# 			"name": w.name,
# 			"booking_number": b_no,
# 			"posting_date": str(w.posting_date or ""),
# 			"status": w.status or "",
# 			"operation_type": w.operation_type or "",
# 		}

# 	containers = frappe.get_all(
# 		"Waybill Container",
# 		filters={"parent": ["in", waybills]},
# 		fields=["parent", "container_number", "container_type"],
# 		order_by="idx asc",
# 	)
# 	routes = frappe.get_all(
# 		"Route Details",
# 		filters={"parent": ["in", waybills]},
# 		fields=["parent", "route_master", "loading", "off_loading", "activity"],
# 		order_by="idx asc",
# 	)

# 	wb_containers = defaultdict(list)
# 	container_types_map = {}
# 	for c in containers:
# 		c_no = (c.container_number or "").strip()
# 		c_type = (c.container_type or "").strip().upper()
# 		if c_no:
# 			wb_containers[c.parent].append(c_no)
# 			container_types_map[c_no] = c_type

# 	wb_routes = defaultdict(list)
# 	for r in routes:
# 		wb_routes[r.parent].append(r)

# 	container_legs = defaultdict(list)
# 	for wb_id in waybills:
# 		r_list = wb_routes.get(wb_id, [])
# 		if not r_list:
# 			continue
# 		c_list = wb_containers.get(wb_id, [])
# 		targets = c_list if c_list else [f"BULK_{wb_id}"]

# 		for r in r_list:
# 			for t in targets:
# 				c_type = container_types_map.get(t, "")
# 				leg_info = {
# 					"waybill": wb_id,
# 					"leg": (r.route_master or "").strip().lower(),
# 					"loading": (r.loading or "").strip().lower(),
# 					"off_loading": (r.off_loading or "").strip().lower(),
# 					"activity": (r.activity or "").strip().lower(),
# 					"operation_type": wb_op_map.get(wb_id, ""),
# 					"container_type": c_type,
# 				}
# 				container_legs[t].append(leg_info)

# 	# 1. PREPARE ROUND TRIP STRUCTURE
# 	rt_defs = []
# 	for r in raw_rt_rules:
# 		t_name = r.get("trip_name") or generate_trip_name("Round Trip", project)
# 		rt_defs.append({
# 			"trip_label": t_name,
# 			"priority": cint(r.get("priority")),
# 			"rate": flt(r.get("rate") or 0),
# 			"uom": r.get("uom") or "TRIP",
# 			"legs": r.get("legs") or [],
# 			"qty": 0,
# 			"waybills": set(),
# 		})

# 	# 2. PREPARE PER LEG STRUCTURE
# 	pl_defs = []
# 	for r in raw_pl_rules:
# 		t_name = r.get("trip_name") or generate_trip_name(r.get("leg") or "Leg", project)
# 		pl_defs.append({
# 			"rule": r,
# 			"item_name": t_name,
# 			"priority": cint(r.get("priority")),
# 			"rate": flt(r.get("rate") or 0),
# 			"uom": r.get("uom") or "Nos",
# 			"qty": 0,
# 			"waybills": set(),
# 		})

# 	# 3. PRIORITY EXECUTION: ROUND TRIP FIRST (IN PRIORITY ORDER), PER LEG SECOND
# 	for c_no, legs in container_legs.items():
# 		used_indices = set()

# 		# Step A: Match Round Trips
# 		for rt in rt_defs:
# 			target_sequence = rt["legs"]
# 			seq_len = len(target_sequence)
# 			if not seq_len:
# 				continue

# 			while True:
# 				available = [i for i in range(len(legs)) if i not in used_indices]
# 				if len(available) < seq_len:
# 					break

# 				matched = []
# 				for t_rule in target_sequence:
# 					for a_idx in available:
# 						if a_idx not in matched and does_leg_match_criteria(t_rule, legs[a_idx]):
# 							matched.append(a_idx)
# 							break

# 				if len(matched) == seq_len:
# 					used_indices.update(matched)
# 					rt["qty"] += 1
# 					for idx in matched:
# 						rt["waybills"].add(legs[idx]["waybill"])
# 				else:
# 					break

# 		# Step B: Match Per Leg for remaining unconsumed legs
# 		for pl in pl_defs:
# 			rule_config = pl["rule"]
# 			for idx, leg in enumerate(legs):
# 				if idx not in used_indices and does_leg_match_criteria(rule_config, leg):
# 					used_indices.add(idx)
# 					pl["qty"] += 1
# 					pl["waybills"].add(leg["waybill"])

# 	def format_wb_display(wb_id):
# 		b_no = wb_booking_map.get(wb_id)
# 		return f"{wb_id} ({b_no})" if b_no else wb_id

# 	# 4. ASSEMBLE OUTPUT INVOICE ITEMS
# 	output_items = []

# 	for rt in rt_defs:
# 		if rt["qty"] > 0:
# 			item_code = get_or_create_service_item(rt["trip_label"], uom=rt["uom"], rate=rt["rate"])
# 			wb_sorted = sorted(rt["waybills"])
# 			wb_formatted = [format_wb_display(w) for w in wb_sorted]

# 			output_items.append({
# 				"item_code": item_code,
# 				"item_name": rt["trip_label"],
# 				"qty": rt["qty"],
# 				"rate": rt["rate"],
# 				"uom": rt["uom"],
# 				"custom_waybills": ", ".join(wb_formatted),
# 				"waybill_ids": wb_sorted,
# 			})

# 	for pl in pl_defs:
# 		if pl["qty"] > 0:
# 			item_code = get_or_create_service_item(pl["item_name"], uom=pl["uom"], rate=pl["rate"])
# 			wb_sorted = sorted(pl["waybills"])
# 			wb_formatted = [format_wb_display(w) for w in wb_sorted]

# 			output_items.append({
# 				"item_code": item_code,
# 				"item_name": pl["item_name"],
# 				"qty": pl["qty"],
# 				"rate": pl["rate"],
# 				"uom": pl["uom"],
# 				"custom_waybills": ", ".join(wb_formatted),
# 				"waybill_ids": wb_sorted,
# 			})

# 	# 5. ASSEMBLE METADATA FOR HTML SUMMARY
# 	detailed_wb_info = {}
# 	for wb_id, meta_info in wb_meta_map.items():
# 		detailed_wb_info[wb_id] = {
# 			**meta_info,
# 			"containers": wb_containers.get(wb_id, []),
# 			"routes": [
# 				{
# 					"route": r.route_master,
# 					"loading": r.loading,
# 					"off_loading": r.off_loading,
# 					"activity": r.activity,
# 				}
# 				for r in wb_routes.get(wb_id, [])
# 			],
# 		}

# 	return {
# 		"status": "success",
# 		"items": output_items,
# 		"waybill_details": detailed_wb_info,
# 	}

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


def does_leg_match_criteria(rule, executed_leg):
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

	leg_match = False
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
		return False

	# Operation Type: Case/space-insensitive match ('EMPTY CONTAINER' == 'Empty Container')
	if target_op and normalize_clean(target_op) != normalize_clean(ex_op):
		return False

	# Activity: Case/space-insensitive match
	if target_act and normalize_clean(target_act) != normalize_clean(ex_act):
		return False

	# Container Type: 'ALL' matches all container sizes, otherwise exact normalized match
	if target_ctype not in ["all", ""] and ex_ctype and target_ctype != ex_ctype:
		return False

	return True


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
			"priority": cint(r.get("priority")),
			"rate": flt(r.get("rate") or 0),
			"uom": r.get("uom") or "Nos",
			"qty": 0,
			"waybills": set(),
		})

	# 3. PRIORITY EXECUTION
	for c_no, legs in container_legs.items():
		used_indices = set()

		# Step A: Match Round Trips
		for rt in rt_defs:
			target_sequence = rt["legs"]
			seq_len = len(target_sequence)
			if not seq_len:
				continue

			while True:
				available = [i for i in range(len(legs)) if i not in used_indices]
				if len(available) < seq_len:
					break

				matched = []
				for t_rule in target_sequence:
					for a_idx in available:
						if a_idx not in matched and does_leg_match_criteria(t_rule, legs[a_idx]):
							matched.append(a_idx)
							break

				if len(matched) == seq_len:
					used_indices.update(matched)
					rt["qty"] += 1
					for idx in matched:
						rt["waybills"].add(legs[idx]["waybill"])
				else:
					break

		# Step B: Match Per Leg for remaining unconsumed legs
		for pl in pl_defs:
			rule_config = pl["rule"]
			for idx, leg in enumerate(legs):
				if idx not in used_indices and does_leg_match_criteria(rule_config, leg):
					used_indices.add(idx)
					pl["qty"] += 1
					pl["waybills"].add(leg["waybill"])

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

	return {
		"status": "success",
		"items": output_items,
		"waybill_details": detailed_wb_info,
	}