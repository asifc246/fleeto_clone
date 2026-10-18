# # Copyright (c) 2026, 2030ERP and contributors
# # For license information, please see license.txt

# import json
# import re
# import frappe
# from frappe import _

# TRUCK_OWNER_ID_ON_ESTIMARA = "7011038994"


# def execute(filters=None):
# 	filters = filters or {}
# 	if isinstance(filters, str):
# 		try:
# 			filters = json.loads(filters)
# 		except Exception:
# 			filters = {}
# 	columns = get_columns(filters)
# 	data = get_data(filters)
# 	return columns, data


# def parse_bulk_vehicles(val):
# 	"""
# 	Parses raw pasted text containing vehicle license plates or IDs.
# 	Supports commas, newlines, semicolons, and spaces between plates.
# 	e.g. '7875 XSA,5003 XSA\n9972 RSA 9228 RSA' -> ['7875 XSA', '5003 XSA', '9972 RSA', '9228 RSA']
# 	"""
# 	if not val:
# 		return []

# 	raw_str = str(val).strip()
# 	if not raw_str:
# 		return []

# 	parts = re.split(r"[\n\r,;]+", raw_str)
# 	extracted = []

# 	for part in parts:
# 		cleaned = part.strip()
# 		if not cleaned:
# 			continue

# 		space_split_plates = re.findall(r"\d{3,4}\s+[A-Za-z]{2,3}", cleaned)
# 		if space_split_plates and len(space_split_plates) > 1:
# 			extracted.extend([p.strip() for p in space_split_plates if p.strip()])
# 		else:
# 			extracted.append(cleaned)

# 	seen = set()
# 	return [x for x in extracted if not (x in seen or seen.add(x))]


# def parse_multiselect_values(val):
# 	if not val:
# 		return []
# 	if isinstance(val, (list, tuple, set)):
# 		return [str(x).strip() for x in val if str(x).strip()]
# 	if isinstance(val, str):
# 		val = val.strip()
# 		if not val:
# 			return []
# 		try:
# 			parsed = frappe.parse_json(val)
# 			if isinstance(parsed, list):
# 				return [str(x).strip() for x in parsed if str(x).strip()]
# 		except Exception:
# 			pass
# 		return [s.strip() for s in val.split(",") if s.strip()]
# 	return [str(val).strip()]


# def get_columns(filters=None):
# 	return [
# 		{"label": _("Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 95},
# 		{"label": _("Waybill Number"), "fieldname": "waybill_number", "fieldtype": "Link", "options": "Project Waybill", "width": 130},
# 		{"label": _("Project"), "fieldname": "project", "fieldtype": "Link", "options": "Project", "width": 120},
# 		{"label": _("Customer"), "fieldname": "customer", "fieldtype": "Link", "options": "Customer", "width": 130},
# 		{"label": _("Order Number"), "fieldname": "customer_po", "fieldtype": "Data", "width": 110},
# 		{"label": _("Booking Number"), "fieldname": "booking_number", "fieldtype": "Link", "options": "Sales Order", "width": 130},
# 		{"label": _("Order Number / CR Number"), "fieldname": "order_cr_number", "fieldtype": "Data", "width": 150},
# 		{"label": _("Activity"), "fieldname": "activity", "fieldtype": "Data", "width": 160},
# 		{"label": _("Operation Type"), "fieldname": "operation_type", "fieldtype": "Data", "width": 110},
# 		{"label": _("Material Movement"), "fieldname": "material_movement", "fieldtype": "Data", "width": 130},
# 		{"label": _("Delivery Number"), "fieldname": "delivery_number", "fieldtype": "Data", "width": 120},
# 		{"label": _("Shipment Number"), "fieldname": "shipment_number", "fieldtype": "Data", "width": 120},
# 		# --- Goods & Material ---
# 		{"label": _("Material"), "fieldname": "material", "fieldtype": "Data", "width": 150},
# 		{"label": _("Material Weight / Qty"), "fieldname": "weight", "fieldtype": "Float", "width": 110, "precision": 2},
# 		{"label": _("Pallet Qty"), "fieldname": "pallet_qty", "fieldtype": "Int", "width": 95},
# 		{"label": _("Truck Qty"), "fieldname": "truck_qty", "fieldtype": "Int", "width": 90},
# 		{"label": _("Material Details Breakdown"), "fieldname": "material_breakdown", "fieldtype": "Data", "width": 200},
# 		# --- Shipping & Port Details ---
# 		{"label": _("To Type"), "fieldname": "to_type", "fieldtype": "Data", "width": 95},
# 		{"label": _("Shipping Line"), "fieldname": "shipping_line", "fieldtype": "Data", "width": 115},
# 		{"label": _("Vessel"), "fieldname": "vessel", "fieldtype": "Data", "width": 120},
# 		{"label": _("Voyage (VOY)"), "fieldname": "voy", "fieldtype": "Data", "width": 105},
# 		{"label": _("Port of Loading (POL)"), "fieldname": "pol", "fieldtype": "Data", "width": 135},
# 		{"label": _("Plant"), "fieldname": "plant", "fieldtype": "Data", "width": 120},
# 		{"label": _("Vessel Departure Date"), "fieldname": "vessel_departure_date", "fieldtype": "Date", "width": 135},
# 		# --- Container Details ---
# 		{"label": _("Container Qty"), "fieldname": "container_qty", "fieldtype": "Int", "width": 95},
# 		{"label": _("Container Number"), "fieldname": "container_number", "fieldtype": "Data", "width": 150},
# 		{"label": _("Container Types"), "fieldname": "container_types", "fieldtype": "Data", "width": 120},
# 		{"label": _("Total Container Weight"), "fieldname": "container_weights", "fieldtype": "Float", "width": 120, "precision": 2},
# 		# --- Route & Location ---
# 		{"label": _("Project Route"), "fieldname": "route", "fieldtype": "Data", "width": 160},
# 		{"label": _("Loading"), "fieldname": "loading_location", "fieldtype": "Data", "width": 130},
# 		{"label": _("Off Loading"), "fieldname": "off_loading_location", "fieldtype": "Data", "width": 130},
# 		{"label": _("Driver Name"), "fieldname": "driver_name", "fieldtype": "Data", "width": 140},
# 		{"label": _("Contact Number"), "fieldname": "contact_number", "fieldtype": "Data", "width": 120},
# 		{"label": _("Driver Iqama"), "fieldname": "driver_iqama_number", "fieldtype": "Data", "width": 120},
# 		{"label": _("Truck Owner ID on Estimara"), "fieldname": "truck_owner_id", "fieldtype": "Data", "width": 130},
# 		{"label": _("Truck Number"), "fieldname": "truck_number", "fieldtype": "Data", "width": 110},
# 		{"label": _("Transporter"), "fieldname": "transporter_name", "fieldtype": "Data", "width": 140},
# 		{"label": _("Trailer Type"), "fieldname": "trailer_type", "fieldtype": "Data", "width": 110},
# 		{"label": _("Assignment Type"), "fieldname": "assignment_type", "fieldtype": "Data", "width": 130},
# 		{"label": _("Bayan Number"), "fieldname": "bayan_number", "fieldtype": "Data", "width": 110},
# 		{"label": _("Fasah Number"), "fieldname": "fasah_number", "fieldtype": "Data", "width": 110},
# 		{"label": _("Provided By"), "fieldname": "provided_by", "fieldtype": "Data", "width": 110},
# 		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 90},
# 		{"label": _("Created By"), "fieldname": "created_by", "fieldtype": "Data", "width": 130},
# 		{"label": _("Loading Arrival Time"), "fieldname": "loading_arrival_time", "fieldtype": "Datetime", "width": 150},
# 		{"label": _("Loading Departure Time"), "fieldname": "loading_departure_time", "fieldtype": "Datetime", "width": 160},
# 		{"label": _("Loading Duration"), "fieldname": "loading_duration", "fieldtype": "Float", "width": 100, "precision": 2},
# 		{"label": _("Delivery Arrival Time"), "fieldname": "delivery_arrival_time", "fieldtype": "Datetime", "width": 155},
# 		{"label": _("Delivery Departure Time"), "fieldname": "delivery_departure_time", "fieldtype": "Datetime", "width": 165},
# 		{"label": _("Delivery Duration"), "fieldname": "delivery_duration", "fieldtype": "Float", "width": 100, "precision": 2},
# 		{"label": _("Total Billable Hours"), "fieldname": "total_billable_hours", "fieldtype": "Float", "width": 110, "precision": 2},
# 		{"label": _("Total Trip KM"), "fieldname": "total_trip_km", "fieldtype": "Float", "width": 100, "precision": 2},
# 		{"label": _("Total Trip Amount"), "fieldname": "total_trip_amount", "fieldtype": "Currency", "width": 110},
# 		{"label": _("Total Diesel Cost"), "fieldname": "total_diesel_cost", "fieldtype": "Currency", "width": 110},
# 	]


# def get_data(filters):
# 	conditions, values = get_conditions(filters)

# 	pw_meta = frappe.get_meta("Project Waybill")
# 	has_custom_driver_name = pw_meta.has_field("custom_driver_name")
# 	driver_name_fallback = "pw.custom_driver_name" if has_custom_driver_name else "NULL"

# 	has_booking_number = pw_meta.has_field("booking_number")
# 	booking_number_expr = "pw.booking_number" if has_booking_number else "NULL"

# 	has_order_cr_number = has_booking_number and frappe.get_meta("Sales Order").has_field(
# 		"custom_order_number_or_cro_number"
# 	)
# 	order_cr_number_expr = (
# 		"so.custom_order_number_or_cro_number" if has_order_cr_number else "NULL"
# 	)
# 	sales_order_join = (
# 		"LEFT JOIN `tabSales Order` so ON so.name = pw.booking_number" if has_booking_number else ""
# 	)

# 	has_activity = frappe.get_meta("Route Details").has_field("activity")
# 	activity_expr = (
# 		"""(
# 			SELECT GROUP_CONCAT(DISTINCT rd.activity SEPARATOR ', ')
# 			FROM `tabRoute Details` rd
# 			WHERE rd.parent = pw.name AND rd.activity IS NOT NULL AND rd.activity != ''
# 		)"""
# 		if has_activity
# 		else "NULL"
# 	)

# 	material_expr = "pw.material" if pw_meta.has_field("material") else "NULL"
# 	material_movement_expr = "pw.material_movement" if pw_meta.has_field("material_movement") else "NULL"
# 	weight_expr = "pw.weight" if pw_meta.has_field("weight") else "0"
# 	pallet_qty_expr = "pw.pallet_qty" if pw_meta.has_field("pallet_qty") else "0"
# 	truck_qty_expr = "pw.truck_qty" if pw_meta.has_field("truck_qty") else "0"
# 	delivery_number_expr = "pw.delivery_number" if pw_meta.has_field("delivery_number") else "NULL"
# 	shipment_number_expr = "pw.shipment_number" if pw_meta.has_field("shipment_number") else "NULL"

# 	to_type_expr = "pw.to_type" if pw_meta.has_field("to_type") else "NULL"
# 	shipping_line_expr = "pw.shipping_line" if pw_meta.has_field("shipping_line") else "NULL"
# 	vessel_expr = "pw.vessel" if pw_meta.has_field("vessel") else "NULL"
# 	voy_expr = "pw.voy" if pw_meta.has_field("voy") else "NULL"
# 	pol_expr = "pw.pol" if pw_meta.has_field("pol") else "NULL"
# 	plant_expr = "pw.plant" if pw_meta.has_field("plant") else "NULL"
# 	vessel_dep_expr = "pw.vessel_departure_date" if pw_meta.has_field("vessel_departure_date") else "NULL"

# 	driver_iqama_expr = (
# 		"pw.driver_iqama_number"
# 		if pw_meta.has_field("driver_iqama_number")
# 		else ("drv.custom_iqama_number" if frappe.get_meta("Driver").has_field("custom_iqama_number") else "NULL")
# 	)

# 	has_material_details_table = frappe.db.table_exists("Waybill Material Details")
# 	material_breakdown_expr = (
# 		"""(
# 			SELECT GROUP_CONCAT(CONCAT(wmd.material, ' (', wmd.qty, ' Qty, ', wmd.pallet_qty, ' Pallets)') SEPARATOR ' | ')
# 			FROM `tabWaybill Material Details` wmd
# 			WHERE wmd.parent = pw.name
# 		)"""
# 		if has_material_details_table
# 		else "NULL"
# 	)

# 	has_wc = frappe.db.table_exists("Waybill Container")
# 	wc_meta = frappe.get_meta("Waybill Container") if has_wc else None
# 	has_container_type = wc_meta.has_field("container_type") if wc_meta else False
# 	has_container_weight = wc_meta.has_field("container_weight") if wc_meta else False

# 	container_num_expr = (
# 		"""(
# 			SELECT GROUP_CONCAT(wc.container_number SEPARATOR ', ')
# 			FROM `tabWaybill Container` wc
# 			WHERE wc.parent = pw.name
# 		)"""
# 		if has_wc
# 		else "NULL"
# 	)
# 	container_type_expr = (
# 		"""(
# 			SELECT GROUP_CONCAT(DISTINCT wc.container_type SEPARATOR ', ')
# 			FROM `tabWaybill Container` wc
# 			WHERE wc.parent = pw.name AND wc.container_type IS NOT NULL AND wc.container_type != ''
# 		)"""
# 		if has_container_type
# 		else "NULL"
# 	)
# 	container_weight_expr = (
# 		"""(
# 			SELECT SUM(wc.container_weight)
# 			FROM `tabWaybill Container` wc
# 			WHERE wc.parent = pw.name
# 		)"""
# 		if has_container_weight
# 		else "0"
# 	)

# 	has_tda = frappe.db.table_exists("Fleet Truck Driver Assign")
# 	tda_meta = frappe.get_meta("Fleet Truck Driver Assign") if has_tda else None
# 	has_assignment_flags = (
# 		tda_meta.has_field("fully_assign") and tda_meta.has_field("temporary_assign")
# 		if tda_meta
# 		else False
# 	)
# 	assignment_type_expr = (
# 		"""CASE
# 			WHEN tda.fully_assign = 1 THEN 'Full Assignment'
# 			WHEN tda.temporary_assign = 1 THEN 'Temporary Assignment'
# 			ELSE ''
# 		END"""
# 		if has_assignment_flags
# 		else "NULL"
# 	)

# 	query = f"""
# 		SELECT
# 			pw.posting_date AS posting_date,
# 			pw.name AS waybill_number,
# 			COALESCE(proj.project_name, pw.project) AS project,
# 			pw.customer AS customer,
# 			pw.customer_po AS customer_po,
# 			{booking_number_expr} AS booking_number,
# 			{order_cr_number_expr} AS order_cr_number,
# 			{material_movement_expr} AS material_movement,
# 			{delivery_number_expr} AS delivery_number,
# 			{shipment_number_expr} AS shipment_number,
# 			{material_expr} AS material,
# 			{weight_expr} AS weight,
# 			{pallet_qty_expr} AS pallet_qty,
# 			{truck_qty_expr} AS truck_qty,
# 			{material_breakdown_expr} AS material_breakdown,
# 			{to_type_expr} AS to_type,
# 			{shipping_line_expr} AS shipping_line,
# 			{vessel_expr} AS vessel,
# 			{voy_expr} AS voy,
# 			{pol_expr} AS pol,
# 			{plant_expr} AS plant,
# 			{vessel_dep_expr} AS vessel_departure_date,
# 			pw.container_qty AS container_qty,
# 			{container_num_expr} AS container_number,
# 			{container_type_expr} AS container_types,
# 			{container_weight_expr} AS container_weights,
# 			pw.operation_type AS operation_type,
# 			(
# 				SELECT GROUP_CONCAT(COALESCE(NULLIF(rd.route_name, ''), rd.route_master) SEPARATOR ' / ')
# 				FROM `tabRoute Details` rd
# 				WHERE rd.parent = pw.name
# 			) AS route,
# 			(
# 				SELECT GROUP_CONCAT(NULLIF(rd.loading, '') SEPARATOR ' / ')
# 				FROM `tabRoute Details` rd
# 				WHERE rd.parent = pw.name
# 			) AS loading_location,
# 			(
# 				SELECT GROUP_CONCAT(NULLIF(rd.off_loading, '') SEPARATOR ' / ')
# 				FROM `tabRoute Details` rd
# 				WHERE rd.parent = pw.name
# 			) AS off_loading_location,
# 			{activity_expr} AS activity,
# 			COALESCE(drv.full_name, pw.driver_name, {driver_name_fallback}) AS driver_name,
# 			COALESCE(pw.driver_phone_number, drv.custom_primary_phone_number) AS contact_number,
# 			{driver_iqama_expr} AS driver_iqama_number,
# 			%(truck_owner_id)s AS truck_owner_id,
# 			COALESCE(veh.license_plate, pw.vehicle) AS truck_number,
# 			COALESCE(pw.transporter, veh.custom_transporter) AS transporter_name,
# 			pw.trailer_type AS trailer_type,
# 			{assignment_type_expr} AS assignment_type,
# 			pw.bayan_document_no AS bayan_number,
# 			pw.fash AS fasah_number,
# 			CASE WHEN pw.provided_by_customer = 1 THEN 'Customer' ELSE 'Company' END AS provided_by,
# 			pw.status AS status,
# 			COALESCE(NULLIF(TRIM(CONCAT(IFNULL(creator.first_name, ''), ' ', IFNULL(creator.last_name, ''))), ''), pw.owner) AS created_by,
# 			pw.loading_arrival_time AS loading_arrival_time,
# 			pw.loading_departure_time AS loading_departure_time,
# 			pw.actual_loading_duration AS loading_duration,
# 			pw.delivery_arrival_time AS delivery_arrival_time,
# 			pw.delivery_departure_time AS delivery_departure_time,
# 			pw.actual_delivery_duration AS delivery_duration,
# 			pw.total_billable_hours AS total_billable_hours,
# 			pw.total_trip_km AS total_trip_km,
# 			pw.total_trip_amount AS total_trip_amount,
# 			pw.total_diesel_cost AS total_diesel_cost
# 		FROM `tabProject Waybill` pw
# 		LEFT JOIN `tabDriver` drv ON drv.name = pw.driver
# 		LEFT JOIN `tabVehicle` veh ON veh.name = pw.vehicle
# 		LEFT JOIN `tabProject` proj ON proj.name = pw.project
# 		LEFT JOIN `tabFleet Truck Driver Assign` tda ON tda.name = pw.truck_driver_assign
# 		LEFT JOIN `tabUser` creator ON creator.name = pw.owner
# 		{sales_order_join}
# 		WHERE 1=1
# 			{conditions}
# 		ORDER BY pw.posting_date DESC, pw.name DESC
# 	"""

# 	values["truck_owner_id"] = TRUCK_OWNER_ID_ON_ESTIMARA

# 	return frappe.db.sql(query, values, as_dict=True)


# def get_conditions(filters):
# 	conditions = ""
# 	values = {}

# 	if filters.get("from_date"):
# 		conditions += " AND pw.posting_date >= %(from_date)s"
# 		values["from_date"] = filters["from_date"]

# 	if filters.get("to_date"):
# 		conditions += " AND pw.posting_date <= %(to_date)s"
# 		values["to_date"] = filters["to_date"]

# 	if filters.get("company"):
# 		conditions += " AND pw.company = %(company)s"
# 		values["company"] = filters["company"]

# 	customers = parse_multiselect_values(filters.get("customer"))
# 	if customers:
# 		conditions += " AND pw.customer IN %(filter_customers)s"
# 		values["filter_customers"] = tuple(customers)

# 	projects = parse_multiselect_values(filters.get("projects"))
# 	if projects:
# 		conditions += " AND pw.project IN %(filter_projects)s"
# 		values["filter_projects"] = tuple(projects)

# 	# Combine Picker Vehicles + Pasted / Bulk Vehicles
# 	picker_vehicles = parse_multiselect_values(filters.get("vehicle"))
# 	bulk_vehicles = parse_bulk_vehicles(filters.get("vehicle_bulk"))
# 	all_vehicles = list(dict.fromkeys(picker_vehicles + bulk_vehicles))

# 	if all_vehicles:
# 		conditions += " AND (pw.vehicle IN %(filter_vehicles)s OR veh.license_plate IN %(filter_vehicles)s)"
# 		values["filter_vehicles"] = tuple(all_vehicles)

# 	drivers = parse_multiselect_values(filters.get("driver"))
# 	if drivers:
# 		conditions += " AND pw.driver IN %(filter_drivers)s"
# 		values["filter_drivers"] = tuple(drivers)

# 	transporters = parse_multiselect_values(filters.get("transporter"))
# 	if transporters:
# 		conditions += " AND (COALESCE(pw.transporter, veh.custom_transporter) IN %(filter_transporters)s)"
# 		values["filter_transporters"] = tuple(transporters)

# 	booking_numbers = parse_multiselect_values(filters.get("booking_number"))
# 	if booking_numbers:
# 		conditions += " AND pw.booking_number IN %(filter_booking_numbers)s"
# 		values["filter_booking_numbers"] = tuple(booking_numbers)

# 	activities = parse_multiselect_values(filters.get("activity"))
# 	if activities:
# 		conditions += """ AND EXISTS (
# 			SELECT 1 FROM `tabRoute Details` rd
# 			WHERE rd.parent = pw.name AND rd.activity IN %(filter_activities)s
# 		)"""
# 		values["filter_activities"] = tuple(activities)

# 	pricing_rules = parse_multiselect_values(filters.get("pricing_rule"))
# 	if pricing_rules:
# 		conditions += """ AND EXISTS (
# 			SELECT 1 FROM `tabBlanket Order Item` boi
# 			WHERE CONCAT(',', REPLACE(boi.custom_waybills, ', ', ','), ',')
# 				LIKE CONCAT('%%,', pw.name, ',%%')
# 			AND boi.custom_operation_price_rule_template IN %(filter_pricing_rules)s
# 		)"""
# 		values["filter_pricing_rules"] = tuple(pricing_rules)

# 	if filters.get("created_by"):
# 		conditions += " AND pw.owner = %(created_by)s"
# 		values["created_by"] = filters["created_by"]

# 	if filters.get("order_cr_number"):
# 		conditions += " AND so.custom_order_number_or_cro_number LIKE %(order_cr_number)s"
# 		values["order_cr_number"] = f"%{filters['order_cr_number']}%"

# 	if filters.get("delivery_number"):
# 		conditions += " AND pw.delivery_number LIKE %(delivery_number)s"
# 		values["delivery_number"] = f"%{filters['delivery_number']}%"

# 	if filters.get("shipment_number"):
# 		conditions += " AND pw.shipment_number LIKE %(shipment_number)s"
# 		values["shipment_number"] = f"%{filters['shipment_number']}%"

# 	if filters.get("material"):
# 		conditions += " AND (pw.material LIKE %(material)s OR EXISTS (SELECT 1 FROM `tabWaybill Material Details` wmd WHERE wmd.parent = pw.name AND wmd.material LIKE %(material)s))"
# 		values["material"] = f"%{filters['material']}%"

# 	if filters.get("material_movement"):
# 		conditions += " AND pw.material_movement = %(material_movement)s"
# 		values["material_movement"] = filters["material_movement"]

# 	status_list = parse_multiselect_values(filters.get("status"))
# 	if status_list:
# 		conditions += " AND pw.status IN %(filter_statuses)s"
# 		values["filter_statuses"] = tuple(status_list)
# 	else:
# 		conditions += " AND pw.status != 'Canceled'"

# 	if filters.get("project_type"):
# 		conditions += """ AND pw.project IN (
# 			SELECT name FROM `tabProject` WHERE project_type = %(project_type)s
# 		)"""
# 		values["project_type"] = filters["project_type"]

# 	return conditions, values


# @frappe.whitelist()
# def get_dashboard_summary(filters=None):
# 	filters = frappe.parse_json(filters) if isinstance(filters, str) else (filters or {})
# 	conditions, values = get_conditions(filters)

# 	status_rows = frappe.db.sql(
# 		f"""
# 		SELECT pw.status AS status, COUNT(*) AS count
# 		FROM `tabProject Waybill` pw
# 		LEFT JOIN `tabVehicle` veh ON veh.name = pw.vehicle
# 		LEFT JOIN `tabSales Order` so ON so.name = pw.booking_number
# 		WHERE 1=1
# 			{conditions}
# 		GROUP BY pw.status
# 		""",
# 		values,
# 		as_dict=True,
# 	)
# 	counts = {row.status: row.count for row in status_rows}

# 	total_trips = sum(counts.values())
# 	ready_to_dispatch = counts.get("Create", 0) + counts.get("Loading", 0)
# 	in_transit = counts.get("Leave", 0)
# 	at_site = counts.get("Arrive", 0)
# 	delivered = counts.get("Delivered", 0)
# 	pending_trips = total_trips - delivered

# 	active_row = frappe.db.sql(
# 		f"""
# 		SELECT COUNT(DISTINCT pw.vehicle) AS cnt
# 		FROM `tabProject Waybill` pw
# 		LEFT JOIN `tabVehicle` veh ON veh.name = pw.vehicle
# 		LEFT JOIN `tabSales Order` so ON so.name = pw.booking_number
# 		WHERE pw.vehicle IS NOT NULL
# 			AND pw.status NOT IN ('Delivered', 'Canceled')
# 			{conditions}
# 		""",
# 		values,
# 		as_dict=True,
# 	)
# 	active_trucks = active_row[0].cnt if active_row else 0

# 	truck_conditions, truck_values = get_truck_conditions(filters)
# 	total_row = frappe.db.sql(
# 		f"""
# 		SELECT COUNT(DISTINCT tda.vehicle) AS cnt
# 		FROM `tabFleet Truck Driver Assign` tda
# 		WHERE tda.status = 'Active'
# 			{truck_conditions}
# 		""",
# 		truck_values,
# 		as_dict=True,
# 	)
# 	total_trucks = total_row[0].cnt if total_row else 0
# 	available_trucks = max(total_trucks - active_trucks, 0)

# 	total_fleet = frappe.db.count("Vehicle", filters={"docstatus": ["<", 2]})

# 	assigned_row = frappe.db.sql(
# 		"""
# 		SELECT COUNT(DISTINCT tda.vehicle) AS cnt
# 		FROM `tabFleet Truck Driver Assign` tda
# 		WHERE tda.status = 'Active'
# 		""",
# 		as_dict=True,
# 	)
# 	assigned_trucks = assigned_row[0].cnt if assigned_row else 0
# 	unassigned_trucks = max(total_fleet - assigned_trucks, 0)

# 	has_fleet_status = frappe.get_meta("Vehicle").has_field("custom_fleet_status")
# 	fleet_status_condition = (
# 		"AND (veh.custom_fleet_status IS NULL OR veh.custom_fleet_status != 'Not Available')"
# 		if has_fleet_status
# 		else ""
# 	)
# 	available_now_row = frappe.db.sql(
# 		f"""
# 		SELECT COUNT(*) AS cnt
# 		FROM `tabVehicle` veh
# 		WHERE veh.docstatus < 2
# 			{fleet_status_condition}
# 			AND veh.name NOT IN (
# 				SELECT tda.vehicle FROM `tabFleet Truck Driver Assign` tda
# 				WHERE tda.status = 'Active' AND tda.vehicle IS NOT NULL
# 			)
# 		""",
# 		as_dict=True,
# 	)
# 	available_now = available_now_row[0].cnt if available_now_row else 0

# 	created_by_rows = frappe.db.sql(
# 		f"""
# 		SELECT
# 			pw.owner AS owner,
# 			COALESCE(NULLIF(TRIM(CONCAT(IFNULL(u.first_name, ''), ' ', IFNULL(u.last_name, ''))), ''), pw.owner) AS label,
# 			COUNT(*) AS count
# 		FROM `tabProject Waybill` pw
# 		LEFT JOIN `tabUser` u ON u.name = pw.owner
# 		LEFT JOIN `tabVehicle` veh ON veh.name = pw.vehicle
# 		LEFT JOIN `tabSales Order` so ON so.name = pw.booking_number
# 		WHERE 1=1
# 			{conditions}
# 		GROUP BY pw.owner
# 		ORDER BY count DESC
# 		""",
# 		values,
# 		as_dict=True,
# 	)
# 	created_by_breakdown = [
# 		{"owner": row.owner, "label": row.label, "value": row.count} for row in created_by_rows
# 	]

# 	return {
# 		"total_trips": total_trips,
# 		"ready_to_dispatch": ready_to_dispatch,
# 		"in_transit": in_transit,
# 		"at_site": at_site,
# 		"delivered": delivered,
# 		"pending_trips": pending_trips,
# 		"total_trucks": total_trucks,
# 		"active_trucks": active_trucks,
# 		"available_trucks": available_trucks,
# 		"pipeline": [
# 			{"label": "Create", "value": counts.get("Create", 0)},
# 			{"label": "Loading", "value": counts.get("Loading", 0)},
# 			{"label": "Leave", "value": counts.get("Leave", 0)},
# 			{"label": "Arrive", "value": counts.get("Arrive", 0)},
# 			{"label": "Delivered", "value": counts.get("Delivered", 0)},
# 		],
# 		"total_fleet": total_fleet,
# 		"assigned_trucks": assigned_trucks,
# 		"unassigned_trucks": unassigned_trucks,
# 		"available_now": available_now,
# 		"created_by_breakdown": created_by_breakdown,
# 	}


# def get_truck_conditions(filters):
# 	conditions = ""
# 	values = {}

# 	if filters.get("company"):
# 		conditions += " AND tda.company = %(truck_company)s"
# 		values["truck_company"] = filters["company"]

# 	customers = parse_multiselect_values(filters.get("customer"))
# 	if customers:
# 		conditions += " AND tda.customer IN %(truck_customers)s"
# 		values["truck_customers"] = tuple(customers)

# 	projects = parse_multiselect_values(filters.get("projects"))
# 	if projects:
# 		conditions += " AND tda.project IN %(truck_projects)s"
# 		values["truck_projects"] = tuple(projects)

# 	picker_vehicles = parse_multiselect_values(filters.get("vehicle"))
# 	bulk_vehicles = parse_bulk_vehicles(filters.get("vehicle_bulk"))
# 	all_vehicles = list(dict.fromkeys(picker_vehicles + bulk_vehicles))

# 	if all_vehicles:
# 		conditions += " AND tda.vehicle IN %(truck_vehicles)s"
# 		values["truck_vehicles"] = tuple(all_vehicles)

# 	drivers = parse_multiselect_values(filters.get("driver"))
# 	if drivers:
# 		conditions += " AND tda.driver IN %(truck_drivers)s"
# 		values["truck_drivers"] = tuple(drivers)

# 	if filters.get("project_type"):
# 		conditions += """ AND tda.project IN (
# 			SELECT name FROM `tabProject` WHERE project_type = %(truck_project_type)s
# 		)"""
# 		values["truck_project_type"] = filters["project_type"]

# 	return conditions, values

# Copyright (c) 2026, 2030ERP and contributors
# For license information, please see license.txt

import json
import re
import frappe
from frappe import _
from frappe.utils import flt

TRUCK_OWNER_ID_ON_ESTIMARA = "7011038994"


def execute(filters=None):
	filters = filters or {}
	if isinstance(filters, str):
		try:
			filters = json.loads(filters)
		except Exception:
			filters = {}
	columns = get_columns(filters)
	data = get_data(filters)
	return columns, data


def parse_bulk_vehicles(val):
	if not val:
		return []

	raw_str = str(val).strip()
	if not raw_str:
		return []

	parts = re.split(r"[\n\r,;]+", raw_str)
	extracted = []

	for part in parts:
		cleaned = part.strip()
		if not cleaned:
			continue

		space_split_plates = re.findall(r"\d{3,4}\s+[A-Za-z]{2,3}", cleaned)
		if space_split_plates and len(space_split_plates) > 1:
			extracted.extend([p.strip() for p in space_split_plates if p.strip()])
		else:
			extracted.append(cleaned)

	seen = set()
	return [x for x in extracted if not (x in seen or seen.add(x))]


def parse_multiselect_values(val):
	if not val:
		return []
	if isinstance(val, (list, tuple, set)):
		return [str(x).strip() for x in val if str(x).strip()]
	if isinstance(val, str):
		val = val.strip()
		if not val:
			return []
		try:
			parsed = frappe.parse_json(val)
			if isinstance(parsed, list):
				return [str(x).strip() for x in parsed if str(x).strip()]
		except Exception:
			pass
		return [s.strip() for s in val.split(",") if s.strip()]
	return [str(val).strip()]


def get_columns(filters=None):
	return [
		{"label": _("Select"), "fieldname": "_select", "fieldtype": "Data", "width": 45, "sortable": False},
		{"label": _("Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 95},
		{"label": _("Waybill Number"), "fieldname": "waybill_number", "fieldtype": "Link", "options": "Project Waybill", "width": 130},
		{"label": _("Created By"), "fieldname": "created_by", "fieldtype": "Data", "width": 130},
		{"label": _("Project"), "fieldname": "project", "fieldtype": "Link", "options": "Project", "width": 120},
		{"label": _("Customer"), "fieldname": "customer", "fieldtype": "Link", "options": "Customer", "width": 130},
		{"label": _("Order Number"), "fieldname": "customer_po", "fieldtype": "Data", "width": 110},
		{"label": _("Booking Number"), "fieldname": "booking_number", "fieldtype": "Link", "options": "Sales Order", "width": 130},
		{"label": _("Order Number / CR Number"), "fieldname": "order_cr_number", "fieldtype": "Data", "width": 150},
		{"label": _("Activity"), "fieldname": "activity", "fieldtype": "Data", "width": 160},
		{"label": _("Operation Type"), "fieldname": "operation_type", "fieldtype": "Data", "width": 110},
		{"label": _("Material Movement"), "fieldname": "material_movement", "fieldtype": "Data", "width": 130},
		{"label": _("Delivery Number"), "fieldname": "delivery_number", "fieldtype": "Data", "width": 120},
		{"label": _("Shipment Number"), "fieldname": "shipment_number", "fieldtype": "Data", "width": 120},
		# --- Goods & Material ---
		{"label": _("Material"), "fieldname": "material", "fieldtype": "Data", "width": 150},
		{"label": _("Material Weight / Qty"), "fieldname": "weight", "fieldtype": "Float", "width": 110, "precision": 2},
		{"label": _("Pallet Qty"), "fieldname": "pallet_qty", "fieldtype": "Int", "width": 95},
		{"label": _("Truck Qty"), "fieldname": "truck_qty", "fieldtype": "Int", "width": 90},
		{"label": _("Material Details Breakdown"), "fieldname": "material_breakdown", "fieldtype": "Data", "width": 200},
		# --- Shipping & Port Details ---
		{"label": _("To Type"), "fieldname": "to_type", "fieldtype": "Data", "width": 95},
		{"label": _("Shipping Line"), "fieldname": "shipping_line", "fieldtype": "Data", "width": 115},
		{"label": _("Vessel"), "fieldname": "vessel", "fieldtype": "Data", "width": 120},
		{"label": _("Voyage (VOY)"), "fieldname": "voy", "fieldtype": "Data", "width": 105},
		{"label": _("Port of Loading (POL)"), "fieldname": "pol", "fieldtype": "Data", "width": 135},
		{"label": _("Plant"), "fieldname": "plant", "fieldtype": "Data", "width": 120},
		{"label": _("Vessel Departure Date"), "fieldname": "vessel_departure_date", "fieldtype": "Date", "width": 135},
		# --- Container Details ---
		{"label": _("Container Qty"), "fieldname": "container_qty", "fieldtype": "Int", "width": 95},
		{"label": _("Container Number"), "fieldname": "container_number", "fieldtype": "Data", "width": 150},
		{"label": _("Container Types"), "fieldname": "container_types", "fieldtype": "Data", "width": 120},
		{"label": _("Total Container Weight"), "fieldname": "container_weights", "fieldtype": "Float", "width": 120, "precision": 2},
		# --- Route & Location ---
		{"label": _("Project Route"), "fieldname": "route", "fieldtype": "Data", "width": 160},
		{"label": _("Loading"), "fieldname": "loading_location", "fieldtype": "Data", "width": 130},
		{"label": _("Off Loading"), "fieldname": "off_loading_location", "fieldtype": "Data", "width": 130},
		{"label": _("Driver Name"), "fieldname": "driver_name", "fieldtype": "Data", "width": 140},
		{"label": _("Contact Number"), "fieldname": "contact_number", "fieldtype": "Data", "width": 120},
		{"label": _("Driver Iqama"), "fieldname": "driver_iqama_number", "fieldtype": "Data", "width": 120},
		{"label": _("Truck Owner ID on Estimara"), "fieldname": "truck_owner_id", "fieldtype": "Data", "width": 130},
		{"label": _("Truck Number"), "fieldname": "truck_number", "fieldtype": "Data", "width": 110},
		{"label": _("Transporter"), "fieldname": "transporter_name", "fieldtype": "Data", "width": 140},
		{"label": _("Trailer Type"), "fieldname": "trailer_type", "fieldtype": "Data", "width": 110},
		{"label": _("Assignment Type"), "fieldname": "assignment_type", "fieldtype": "Data", "width": 130},
		{"label": _("Bayan Number"), "fieldname": "bayan_number", "fieldtype": "Data", "width": 110},
		{"label": _("Fasah Number"), "fieldname": "fasah_number", "fieldtype": "Data", "width": 110},
		{"label": _("Provided By"), "fieldname": "provided_by", "fieldtype": "Data", "width": 110},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 90},
		
		{"label": _("Loading Arrival Time"), "fieldname": "loading_arrival_time", "fieldtype": "Datetime", "width": 150},
		{"label": _("Loading Departure Time"), "fieldname": "loading_departure_time", "fieldtype": "Datetime", "width": 160},
		{"label": _("Loading Duration"), "fieldname": "loading_duration", "fieldtype": "Float", "width": 100, "precision": 2},
		{"label": _("Delivery Arrival Time"), "fieldname": "delivery_arrival_time", "fieldtype": "Datetime", "width": 155},
		{"label": _("Delivery Departure Time"), "fieldname": "delivery_departure_time", "fieldtype": "Datetime", "width": 165},
		{"label": _("Delivery Duration"), "fieldname": "delivery_duration", "fieldtype": "Float", "width": 100, "precision": 2},
		{"label": _("Total Billable Hours"), "fieldname": "total_billable_hours", "fieldtype": "Float", "width": 110, "precision": 2},
		{"label": _("Total Trip KM"), "fieldname": "total_trip_km", "fieldtype": "Float", "width": 100, "precision": 2},
		{"label": _("Total Trip Amount"), "fieldname": "total_trip_amount", "fieldtype": "Currency", "width": 110},
		{"label": _("Total Diesel Cost"), "fieldname": "total_diesel_cost", "fieldtype": "Currency", "width": 110},
	]


def get_data(filters):
	conditions, values = get_conditions(filters)

	pw_meta = frappe.get_meta("Project Waybill")
	has_custom_driver_name = pw_meta.has_field("custom_driver_name")
	driver_name_fallback = "pw.custom_driver_name" if has_custom_driver_name else "NULL"

	has_booking_number = pw_meta.has_field("booking_number")
	booking_number_expr = "pw.booking_number" if has_booking_number else "NULL"

	has_order_cr_number = has_booking_number and frappe.get_meta("Sales Order").has_field(
		"custom_order_number_or_cro_number"
	)
	order_cr_number_expr = (
		"so.custom_order_number_or_cro_number" if has_order_cr_number else "NULL"
	)
	sales_order_join = (
		"LEFT JOIN `tabSales Order` so ON so.name = pw.booking_number" if has_booking_number else ""
	)

	has_activity = frappe.get_meta("Route Details").has_field("activity")
	activity_expr = (
		"""(
			SELECT GROUP_CONCAT(DISTINCT rd.activity SEPARATOR ', ')
			FROM `tabRoute Details` rd
			WHERE rd.parent = pw.name AND rd.activity IS NOT NULL AND rd.activity != ''
		)"""
		if has_activity
		else "NULL"
	)

	material_expr = "pw.material" if pw_meta.has_field("material") else "NULL"
	material_movement_expr = "pw.material_movement" if pw_meta.has_field("material_movement") else "NULL"
	weight_expr = "pw.weight" if pw_meta.has_field("weight") else "0"
	pallet_qty_expr = "pw.pallet_qty" if pw_meta.has_field("pallet_qty") else "0"
	truck_qty_expr = "pw.truck_qty" if pw_meta.has_field("truck_qty") else "0"
	delivery_number_expr = "pw.delivery_number" if pw_meta.has_field("delivery_number") else "NULL"
	shipment_number_expr = "pw.shipment_number" if pw_meta.has_field("shipment_number") else "NULL"

	to_type_expr = "pw.to_type" if pw_meta.has_field("to_type") else "NULL"
	shipping_line_expr = "pw.shipping_line" if pw_meta.has_field("shipping_line") else "NULL"
	vessel_expr = "pw.vessel" if pw_meta.has_field("vessel") else "NULL"
	voy_expr = "pw.voy" if pw_meta.has_field("voy") else "NULL"
	pol_expr = "pw.pol" if pw_meta.has_field("pol") else "NULL"
	plant_expr = "pw.plant" if pw_meta.has_field("plant") else "NULL"
	vessel_dep_expr = "pw.vessel_departure_date" if pw_meta.has_field("vessel_departure_date") else "NULL"

	driver_iqama_expr = (
		"pw.driver_iqama_number"
		if pw_meta.has_field("driver_iqama_number")
		else ("drv.custom_iqama_number" if frappe.get_meta("Driver").has_field("custom_iqama_number") else "NULL")
	)

	has_material_details_table = frappe.db.table_exists("Waybill Material Details")
	material_breakdown_expr = (
		"""(
			SELECT GROUP_CONCAT(CONCAT(wmd.material, ' (', wmd.qty, ' Qty, ', wmd.pallet_qty, ' Pallets)') SEPARATOR ' | ')
			FROM `tabWaybill Material Details` wmd
			WHERE wmd.parent = pw.name
		)"""
		if has_material_details_table
		else "NULL"
	)

	has_wc = frappe.db.table_exists("Waybill Container")
	wc_meta = frappe.get_meta("Waybill Container") if has_wc else None
	has_container_type = wc_meta.has_field("container_type") if wc_meta else False
	has_container_weight = wc_meta.has_field("container_weight") if wc_meta else False

	container_num_expr = (
		"""(
			SELECT GROUP_CONCAT(wc.container_number SEPARATOR ', ')
			FROM `tabWaybill Container` wc
			WHERE wc.parent = pw.name
		)"""
		if has_wc
		else "NULL"
	)
	container_type_expr = (
		"""(
			SELECT GROUP_CONCAT(DISTINCT wc.container_type SEPARATOR ', ')
			FROM `tabWaybill Container` wc
			WHERE wc.parent = pw.name AND wc.container_type IS NOT NULL AND wc.container_type != ''
		)"""
		if has_container_type
		else "NULL"
	)
	container_weight_expr = (
		"""(
			SELECT SUM(wc.container_weight)
			FROM `tabWaybill Container` wc
			WHERE wc.parent = pw.name
		)"""
		if has_container_weight
		else "0"
	)

	has_tda = frappe.db.table_exists("Fleet Truck Driver Assign")
	tda_meta = frappe.get_meta("Fleet Truck Driver Assign") if has_tda else None
	has_assignment_flags = (
		tda_meta.has_field("fully_assign") and tda_meta.has_field("temporary_assign")
		if tda_meta
		else False
	)
	assignment_type_expr = (
		"""CASE
			WHEN tda.fully_assign = 1 THEN 'Full Assignment'
			WHEN tda.temporary_assign = 1 THEN 'Temporary Assignment'
			ELSE ''
		END"""
		if has_assignment_flags
		else "NULL"
	)

	query = f"""
		SELECT
			'' AS _select,
			pw.posting_date AS posting_date,
			pw.name AS waybill_number,
			pw.project AS project_name_raw,
			COALESCE(proj.project_name, pw.project) AS project,
			pw.customer AS customer,
			pw.customer_po AS customer_po,
			{booking_number_expr} AS booking_number,
			{order_cr_number_expr} AS order_cr_number,
			{material_movement_expr} AS material_movement,
			{delivery_number_expr} AS delivery_number,
			{shipment_number_expr} AS shipment_number,
			{material_expr} AS material,
			{weight_expr} AS weight,
			{pallet_qty_expr} AS pallet_qty,
			{truck_qty_expr} AS truck_qty,
			{material_breakdown_expr} AS material_breakdown,
			{to_type_expr} AS to_type,
			{shipping_line_expr} AS shipping_line,
			{vessel_expr} AS vessel,
			{voy_expr} AS voy,
			{pol_expr} AS pol,
			{plant_expr} AS plant,
			{vessel_dep_expr} AS vessel_departure_date,
			pw.container_qty AS container_qty,
			{container_num_expr} AS container_number,
			{container_type_expr} AS container_types,
			{container_weight_expr} AS container_weights,
			pw.operation_type AS operation_type,
			(
				SELECT GROUP_CONCAT(COALESCE(NULLIF(rd.route_name, ''), rd.route_master) SEPARATOR ' / ')
				FROM `tabRoute Details` rd
				WHERE rd.parent = pw.name
			) AS route,
			(
				SELECT GROUP_CONCAT(NULLIF(rd.loading, '') SEPARATOR ' / ')
				FROM `tabRoute Details` rd
				WHERE rd.parent = pw.name
			) AS loading_location,
			(
				SELECT GROUP_CONCAT(NULLIF(rd.off_loading, '') SEPARATOR ' / ')
				FROM `tabRoute Details` rd
				WHERE rd.parent = pw.name
			) AS off_loading_location,
			{activity_expr} AS activity,
			COALESCE(drv.full_name, pw.driver_name, {driver_name_fallback}) AS driver_name,
			COALESCE(pw.driver_phone_number, drv.custom_primary_phone_number) AS contact_number,
			{driver_iqama_expr} AS driver_iqama_number,
			%(truck_owner_id)s AS truck_owner_id,
			COALESCE(veh.license_plate, pw.vehicle) AS truck_number,
			COALESCE(pw.transporter, veh.custom_transporter) AS transporter_name,
			pw.trailer_type AS trailer_type,
			{assignment_type_expr} AS assignment_type,
			pw.bayan_document_no AS bayan_number,
			pw.fash AS fasah_number,
			CASE WHEN pw.provided_by_customer = 1 THEN 'Customer' ELSE 'Company' END AS provided_by,
			pw.status AS status,
			COALESCE(NULLIF(TRIM(CONCAT(IFNULL(creator.first_name, ''), ' ', IFNULL(creator.last_name, ''))), ''), pw.owner) AS created_by,
			pw.loading_arrival_time AS loading_arrival_time,
			pw.loading_departure_time AS loading_departure_time,
			pw.actual_loading_duration AS loading_duration,
			pw.delivery_arrival_time AS delivery_arrival_time,
			pw.delivery_departure_time AS delivery_departure_time,
			pw.actual_delivery_duration AS delivery_duration,
			pw.total_billable_hours AS total_billable_hours,
			pw.total_trip_km AS total_trip_km,
			pw.total_trip_amount AS total_trip_amount,
			pw.total_diesel_cost AS total_diesel_cost
		FROM `tabProject Waybill` pw
		LEFT JOIN `tabDriver` drv ON drv.name = pw.driver
		LEFT JOIN `tabVehicle` veh ON veh.name = pw.vehicle
		LEFT JOIN `tabProject` proj ON proj.name = pw.project
		LEFT JOIN `tabFleet Truck Driver Assign` tda ON tda.name = pw.truck_driver_assign
		LEFT JOIN `tabUser` creator ON creator.name = pw.owner
		{sales_order_join}
		WHERE 1=1
			{conditions}
		ORDER BY pw.posting_date DESC, pw.name DESC
	"""

	values["truck_owner_id"] = TRUCK_OWNER_ID_ON_ESTIMARA

	return frappe.db.sql(query, values, as_dict=True)


def get_conditions(filters):
	conditions = ""
	values = {}

	if filters.get("from_date"):
		conditions += " AND pw.posting_date >= %(from_date)s"
		values["from_date"] = filters["from_date"]

	if filters.get("to_date"):
		conditions += " AND pw.posting_date <= %(to_date)s"
		values["to_date"] = filters["to_date"]

	if filters.get("company"):
		conditions += " AND pw.company = %(company)s"
		values["company"] = filters["company"]

	customers = parse_multiselect_values(filters.get("customer"))
	if customers:
		conditions += " AND pw.customer IN %(filter_customers)s"
		values["filter_customers"] = tuple(customers)

	projects = parse_multiselect_values(filters.get("projects"))
	if projects:
		conditions += " AND pw.project IN %(filter_projects)s"
		values["filter_projects"] = tuple(projects)

	picker_vehicles = parse_multiselect_values(filters.get("vehicle"))
	bulk_vehicles = parse_bulk_vehicles(filters.get("vehicle_bulk"))
	all_vehicles = list(dict.fromkeys(picker_vehicles + bulk_vehicles))

	if all_vehicles:
		conditions += " AND (pw.vehicle IN %(filter_vehicles)s OR veh.license_plate IN %(filter_vehicles)s)"
		values["filter_vehicles"] = tuple(all_vehicles)

	drivers = parse_multiselect_values(filters.get("driver"))
	if drivers:
		conditions += " AND pw.driver IN %(filter_drivers)s"
		values["filter_drivers"] = tuple(drivers)

	transporters = parse_multiselect_values(filters.get("transporter"))
	if transporters:
		conditions += " AND (COALESCE(pw.transporter, veh.custom_transporter) IN %(filter_transporters)s)"
		values["filter_transporters"] = tuple(transporters)

	booking_numbers = parse_multiselect_values(filters.get("booking_number"))
	if booking_numbers:
		conditions += " AND pw.booking_number IN %(filter_booking_numbers)s"
		values["filter_booking_numbers"] = tuple(booking_numbers)

	activities = parse_multiselect_values(filters.get("activity"))
	if activities:
		conditions += """ AND EXISTS (
			SELECT 1 FROM `tabRoute Details` rd
			WHERE rd.parent = pw.name AND rd.activity IN %(filter_activities)s
		)"""
		values["filter_activities"] = tuple(activities)

	pricing_rules = parse_multiselect_values(filters.get("pricing_rule"))
	if pricing_rules:
		conditions += """ AND EXISTS (
			SELECT 1 FROM `tabBlanket Order Item` boi
			WHERE CONCAT(',', REPLACE(boi.custom_waybills, ', ', ','), ',')
				LIKE CONCAT('%%,', pw.name, ',%%')
			AND boi.custom_operation_price_rule_template IN %(filter_pricing_rules)s
		)"""
		values["filter_pricing_rules"] = tuple(pricing_rules)

	if filters.get("created_by"):
		conditions += " AND pw.owner = %(created_by)s"
		values["created_by"] = filters["created_by"]

	if filters.get("order_cr_number"):
		conditions += " AND so.custom_order_number_or_cro_number LIKE %(order_cr_number)s"
		values["order_cr_number"] = f"%{filters['order_cr_number']}%"

	if filters.get("delivery_number"):
		conditions += " AND pw.delivery_number LIKE %(delivery_number)s"
		values["delivery_number"] = f"%{filters['delivery_number']}%"

	if filters.get("shipment_number"):
		conditions += " AND pw.shipment_number LIKE %(shipment_number)s"
		values["shipment_number"] = f"%{filters['shipment_number']}%"

	if filters.get("material"):
		conditions += " AND (pw.material LIKE %(material)s OR EXISTS (SELECT 1 FROM `tabWaybill Material Details` wmd WHERE wmd.parent = pw.name AND wmd.material LIKE %(material)s))"
		values["material"] = f"%{filters['material']}%"

	if filters.get("material_movement"):
		conditions += " AND pw.material_movement = %(material_movement)s"
		values["material_movement"] = filters["material_movement"]

	status_list = parse_multiselect_values(filters.get("status"))
	if status_list:
		conditions += " AND pw.status IN %(filter_statuses)s"
		values["filter_statuses"] = tuple(status_list)
	else:
		conditions += " AND pw.status != 'Canceled'"

	if filters.get("project_type"):
		conditions += """ AND pw.project IN (
			SELECT name FROM `tabProject` WHERE project_type = %(project_type)s
		)"""
		values["project_type"] = filters["project_type"]

	return conditions, values


@frappe.whitelist()
def get_dashboard_summary(filters=None):
	filters = frappe.parse_json(filters) if isinstance(filters, str) else (filters or {})
	conditions, values = get_conditions(filters)

	status_rows = frappe.db.sql(
		f"""
		SELECT pw.status AS status, COUNT(*) AS count
		FROM `tabProject Waybill` pw
		LEFT JOIN `tabVehicle` veh ON veh.name = pw.vehicle
		LEFT JOIN `tabSales Order` so ON so.name = pw.booking_number
		WHERE 1=1
			{conditions}
		GROUP BY pw.status
		""",
		values,
		as_dict=True,
	)
	counts = {row.status: row.count for row in status_rows}

	total_trips = sum(counts.values())
	ready_to_dispatch = counts.get("Create", 0) + counts.get("Loading", 0)
	in_transit = counts.get("Leave", 0)
	at_site = counts.get("Arrive", 0)
	delivered = counts.get("Delivered", 0)
	pending_trips = total_trips - delivered

	active_row = frappe.db.sql(
		f"""
		SELECT COUNT(DISTINCT pw.vehicle) AS cnt
		FROM `tabProject Waybill` pw
		LEFT JOIN `tabVehicle` veh ON veh.name = pw.vehicle
		LEFT JOIN `tabSales Order` so ON so.name = pw.booking_number
		WHERE pw.vehicle IS NOT NULL
			AND pw.status NOT IN ('Delivered', 'Canceled')
			{conditions}
		""",
		values,
		as_dict=True,
	)
	active_trucks = active_row[0].cnt if active_row else 0

	truck_conditions, truck_values = get_truck_conditions(filters)
	total_row = frappe.db.sql(
		f"""
		SELECT COUNT(DISTINCT tda.vehicle) AS cnt
		FROM `tabFleet Truck Driver Assign` tda
		WHERE tda.status = 'Active'
			{truck_conditions}
		""",
		truck_values,
		as_dict=True,
	)
	total_trucks = total_row[0].cnt if total_row else 0
	available_trucks = max(total_trucks - active_trucks, 0)

	total_fleet = frappe.db.count("Vehicle", filters={"docstatus": ["<", 2]})

	assigned_row = frappe.db.sql(
		"""
		SELECT COUNT(DISTINCT tda.vehicle) AS cnt
		FROM `tabFleet Truck Driver Assign` tda
		WHERE tda.status = 'Active'
		""",
		as_dict=True,
	)
	assigned_trucks = assigned_row[0].cnt if assigned_row else 0
	unassigned_trucks = max(total_fleet - assigned_trucks, 0)

	has_fleet_status = frappe.get_meta("Vehicle").has_field("custom_fleet_status")
	fleet_status_condition = (
		"AND (veh.custom_fleet_status IS NULL OR veh.custom_fleet_status != 'Not Available')"
		if has_fleet_status
		else ""
	)
	available_now_row = frappe.db.sql(
		f"""
		SELECT COUNT(*) AS cnt
		FROM `tabVehicle` veh
		WHERE veh.docstatus < 2
			{fleet_status_condition}
			AND veh.name NOT IN (
				SELECT tda.vehicle FROM `tabFleet Truck Driver Assign` tda
				WHERE tda.status = 'Active' AND tda.vehicle IS NOT NULL
			)
		""",
		as_dict=True,
	)
	available_now = available_now_row[0].cnt if available_now_row else 0

	created_by_rows = frappe.db.sql(
		f"""
		SELECT
			pw.owner AS owner,
			COALESCE(NULLIF(TRIM(CONCAT(IFNULL(u.first_name, ''), ' ', IFNULL(u.last_name, ''))), ''), pw.owner) AS label,
			COUNT(*) AS count
		FROM `tabProject Waybill` pw
		LEFT JOIN `tabUser` u ON u.name = pw.owner
		LEFT JOIN `tabVehicle` veh ON veh.name = pw.vehicle
		LEFT JOIN `tabSales Order` so ON so.name = pw.booking_number
		WHERE 1=1
			{conditions}
		GROUP BY pw.owner
		ORDER BY count DESC
		""",
		values,
		as_dict=True,
	)
	created_by_breakdown = [
		{"owner": row.owner, "label": row.label, "value": row.count} for row in created_by_rows
	]

	return {
		"total_trips": total_trips,
		"ready_to_dispatch": ready_to_dispatch,
		"in_transit": in_transit,
		"at_site": at_site,
		"delivered": delivered,
		"pending_trips": pending_trips,
		"total_trucks": total_trucks,
		"active_trucks": active_trucks,
		"available_trucks": available_trucks,
		"pipeline": [
			{"label": "Create", "value": counts.get("Create", 0)},
			{"label": "Loading", "value": counts.get("Loading", 0)},
			{"label": "Leave", "value": counts.get("Leave", 0)},
			{"label": "Arrive", "value": counts.get("Arrive", 0)},
			{"label": "Delivered", "value": counts.get("Delivered", 0)},
		],
		"total_fleet": total_fleet,
		"assigned_trucks": assigned_trucks,
		"unassigned_trucks": unassigned_trucks,
		"available_now": available_now,
		"created_by_breakdown": created_by_breakdown,
	}


def get_truck_conditions(filters):
	conditions = ""
	values = {}

	if filters.get("company"):
		conditions += " AND tda.company = %(truck_company)s"
		values["truck_company"] = filters["company"]

	customers = parse_multiselect_values(filters.get("customer"))
	if customers:
		conditions += " AND tda.customer IN %(truck_customers)s"
		values["truck_customers"] = tuple(customers)

	projects = parse_multiselect_values(filters.get("projects"))
	if projects:
		conditions += " AND tda.project IN %(truck_projects)s"
		values["truck_projects"] = tuple(projects)

	picker_vehicles = parse_multiselect_values(filters.get("vehicle"))
	bulk_vehicles = parse_bulk_vehicles(filters.get("vehicle_bulk"))
	all_vehicles = list(dict.fromkeys(picker_vehicles + bulk_vehicles))

	if all_vehicles:
		conditions += " AND tda.vehicle IN %(truck_vehicles)s"
		values["truck_vehicles"] = tuple(all_vehicles)

	drivers = parse_multiselect_values(filters.get("driver"))
	if drivers:
		conditions += " AND tda.driver IN %(truck_drivers)s"
		values["truck_drivers"] = tuple(drivers)

	if filters.get("project_type"):
		conditions += """ AND tda.project IN (
			SELECT name FROM `tabProject` WHERE project_type = %(truck_project_type)s
		)"""
		values["truck_project_type"] = filters["project_type"]

	return conditions, values


@frappe.whitelist()
def create_sales_invoice_from_report(customer, project, waybills, from_date=None, to_date=None):
	"""
	Directly builds and creates a draft Sales Invoice using the Project's
	custom pricing rules (Round Trips and Per Legs) and the selected Project Waybills.
	"""
	if not customer:
		frappe.throw(_("Customer is required to generate a Sales Invoice."))
	if not project:
		frappe.throw(_("Project is required to generate a Sales Invoice."))

	if isinstance(waybills, str):
		try:
			waybills = json.loads(waybills)
		except Exception:
			waybills = [w.strip() for w in waybills.split(",") if w.strip()]

	if not waybills:
		frappe.throw(_("No Project Waybills selected."))

	get_items_from_waybills_ui = None
	get_project_trip_rules = None

	possible_modules = [
		"fleeto.api.sales_invoice",
		"fleeto.sales_invoice",
		"fleeto.fleeto.api.sales_invoice",
		"fleeto.fleeto.doctype.sales_invoice.sales_invoice",
	]

	for mod_path in possible_modules:
		try:
			mod = frappe.get_module(mod_path)
			if hasattr(mod, "get_items_from_waybills_ui") and hasattr(mod, "get_project_trip_rules"):
				get_items_from_waybills_ui = getattr(mod, "get_items_from_waybills_ui")
				get_project_trip_rules = getattr(mod, "get_project_trip_rules")
				break
		except Exception:
			continue

	if not get_items_from_waybills_ui or not get_project_trip_rules:
		frappe.throw(_("Could not locate sales_invoice API in fleeto app. Please verify the module path."))

	trip_config = get_project_trip_rules(project)

	result = get_items_from_waybills_ui(
		customer=customer,
		project=project,
		from_date=from_date,
		to_date=to_date,
		waybills=waybills,
		include_non_delivered=1,
		trip_config=trip_config,
	)

	items = result.get("items") or []
	if not items:
		frappe.throw(
			_("No invoice items could be matched for the selected waybills with the Project's pricing rules.")
		)

	si_doc = frappe.new_doc("Sales Invoice")
	si_doc.customer = customer
	si_doc.project = project
	si_doc.posting_date = frappe.utils.today()
	si_doc.custom_trip_rules_json = json.dumps(trip_config) if trip_config else ""

	for item in items:
		qty = flt(item.get("qty", 1))
		rate = flt(item.get("rate", 0))
		si_doc.append("items", {
			"item_code": item.get("item_code"),
			"item_name": item.get("item_name"),
			"qty": qty,
			"rate": rate,
			"price_list_rate": rate,
			"amount": qty * rate,
			"uom": item.get("uom") or "Nos",
			"custom_waybills": item.get("custom_waybills"),
		})

	si_doc.set_missing_values()
	si_doc.calculate_taxes_and_totals()
	si_doc.insert(ignore_permissions=True)

	return {
		"status": "success",
		"sales_invoice": si_doc.name,
	}