import frappe
from frappe.utils import cstr, date_diff, getdate


def execute(filters=None):
	columns = get_columns()
	data = get_data(filters)
	return columns, data


def get_columns():
	return [
		{"fieldname": "date", "label": "Date", "fieldtype": "Date", "width": 110},
		{"fieldname": "waybill", "label": "Waybill Number", "fieldtype": "Link", "options": "Project Waybill", "width": 150},
		{"fieldname": "container_number", "label": "Container Number", "fieldtype": "Data", "width": 140},
		{"fieldname": "truck_no", "label": "Truck Number", "fieldtype": "Link", "options": "Vehicle", "width": 120},
		{"fieldname": "container_qty", "label": "Container Qty", "fieldtype": "Int", "width": 110},
		{"fieldname": "status", "label": "Status", "fieldtype": "Data", "width": 100},
		{"fieldname": "customer", "label": "Customer", "fieldtype": "Link", "options": "Customer", "width": 140},
		{"fieldname": "size", "label": "Size", "fieldtype": "Data", "width": 80},
		{"fieldname": "operation_type", "label": "Operation Type", "fieldtype": "Data", "width": 130},
		{"fieldname": "is_empty", "label": "F/E", "fieldtype": "Data", "width": 60},
		{"fieldname": "order_no", "label": "Order No", "fieldtype": "Data", "width": 120},
		{"fieldname": "gate_in_date", "label": "Gate In Date", "fieldtype": "Date", "width": 110},
		{"fieldname": "gate_in_time", "label": "Gate In Time", "fieldtype": "Time", "width": 100},
		{"fieldname": "gate_out_date", "label": "Gate Out Date", "fieldtype": "Date", "width": 110},
		{"fieldname": "gate_out_time", "label": "Gate Out Time", "fieldtype": "Time", "width": 100},
		{"fieldname": "no_days", "label": "No Days", "fieldtype": "Int", "width": 80},
		{"fieldname": "transporter", "label": "Transporter", "fieldtype": "Link", "options": "Supplier", "width": 120},
		{"fieldname": "driver_name", "label": "Driver Name", "fieldtype": "Data", "width": 140},
		{"fieldname": "load_place", "label": "Load Place", "fieldtype": "Data", "width": 120},
		{"fieldname": "unload_place", "label": "Unload Place", "fieldtype": "Data", "width": 120},
	]


def get_data(filters):
	conditions = ""
	if filters:
		if filters.get("customer"):
			conditions += f" AND w.customer = {frappe.db.escape(filters.get('customer'))}"
		if filters.get("project_waybill"):
			conditions += f" AND w.name = {frappe.db.escape(filters.get('project_waybill'))}"
		if filters.get("project"):
			conditions += f" AND w.project = {frappe.db.escape(filters.get('project'))}"

	waybills_sql = f"""
		SELECT
			w.posting_date as date,
			w.name as waybill,
			w.vehicle as truck_no,
			w.container_qty,
			w.status,
			w.customer,
			w.customer_po as order_no,
			w.transporter,
			w.driver_name,
			w.loading_location as load_place,
			w.delivery_location as unload_place,
			w.operation_type,
			c.container_number,
			c.container_type as size
		FROM
			`tabProject Waybill` w
		INNER JOIN
			`tabWaybill Container` c ON c.parent = w.name
		WHERE
			w.docstatus = 1 {conditions}
		ORDER BY w.posting_date DESC, w.name DESC, c.idx
	"""
	data = frappe.db.sql(waybills_sql, as_dict=True)

	eir_filters = {"docstatus": 1}
	if filters and filters.get("yard"):
		eir_filters["yard"] = filters.get("yard")

	eirs = frappe.db.get_all(
		"EIR",
		filters=eir_filters,
		fields=[
			"project_waybill",
			"container_number",
			"gate_pass_type",
			"gate_in_time",
			"gate_out_time",
			"days_in_yard",
		],
	)

	eir_map = {}
	for eir in eirs:
		wb_key = cstr(eir.project_waybill).strip().upper()
		cnt_key = cstr(eir.container_number).strip().upper()
		key = (wb_key, cnt_key)

		if key not in eir_map:
			eir_map[key] = {"IN": None, "OUT": None, "days": 0}

		if eir.gate_pass_type == "IN" and eir.gate_in_time:
			eir_map[key]["IN"] = eir.gate_in_time
		elif eir.gate_pass_type == "OUT":
			if eir.gate_out_time:
				eir_map[key]["OUT"] = eir.gate_out_time
			if eir.gate_in_time and not eir_map[key]["IN"]:
				eir_map[key]["IN"] = eir.gate_in_time
			if eir.days_in_yard:
				eir_map[key]["days"] = eir.days_in_yard

	final_data = []
	for row in data:
		if row.operation_type == "EMPTY CONTAINER":
			row.is_empty = "E"
		elif row.operation_type == "FULL CONTAINER":
			row.is_empty = "F"
		else:
			row.is_empty = "-"

		wb_row = cstr(row.waybill).strip().upper()
		cnt_row = cstr(row.container_number).strip().upper()
		key = (wb_row, cnt_row)
		movement = eir_map.get(key, {})

		if filters and filters.get("yard") and not movement:
			continue

		gate_in = movement.get("IN")
		gate_out = movement.get("OUT")

		if gate_in:
			row.gate_in_date = gate_in.date()
			row.gate_in_time = gate_in.time()

		if gate_out:
			row.gate_out_date = gate_out.date()
			row.gate_out_time = gate_out.time()

		if movement.get("days"):
			row.no_days = movement["days"]
		elif gate_in and gate_out:
			row.no_days = date_diff(gate_out.date(), gate_in.date())
		elif gate_in:
			row.no_days = date_diff(getdate(), gate_in.date())
		else:
			row.no_days = 0

		final_data.append(row)

	return final_data
