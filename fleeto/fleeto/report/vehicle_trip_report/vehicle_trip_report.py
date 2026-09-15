import frappe
from frappe import _
from frappe.utils import flt, getdate

STATUS_ORDER = ("Create", "Loading", "Leave", "Arrive", "Delivered", "Canceled")

STATUS_INDICATORS = {
	"Create": "Gray",
	"Loading": "Orange",
	"Leave": "Blue",
	"Arrive": "Purple",
	"Delivered": "Green",
	"Canceled": "Red",
}

STATUS_CHART_COLORS = {
	"Create": "#6b7280",
	"Loading": "#ea580c",
	"Leave": "#2563eb",
	"Arrive": "#7c3aed",
	"Delivered": "#15803d",
	"Canceled": "#b91c1c",
}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	columns = get_columns()
	data = get_data(filters)
	chart = get_chart_data(data)
	summary = get_report_summary(data, filters)
	return columns, data, None, chart, summary


def get_columns():
	return [
		{
			"label": _("Vehicle"),
			"fieldname": "vehicle",
			"fieldtype": "Link",
			"options": "Vehicle",
			"width": 110,
		},
		{
			"label": _("Status"),
			"fieldname": "status",
			"fieldtype": "Data",
			"width": 100,
		},
		{
			"label": _("Routes"),
			"fieldname": "routes",
			"fieldtype": "Data",
			"width": 260,
		},
		{
			"label": _("KM"),
			"fieldname": "total_trip_km",
			"fieldtype": "Float",
			"precision": 0,
			"width": 80,
		},
		{
			"label": _("Diesel"),
			"fieldname": "posted_diesel",
			"fieldtype": "Currency",
			"width": 110,
		},
		{
			"label": _("Other Expenses"),
			"fieldname": "posted_other_expenses",
			"fieldtype": "Currency",
			"width": 120,
		},
		{
			"label": _("Outstanding"),
			"fieldname": "expense_outstanding",
			"fieldtype": "Currency",
			"width": 110,
		},
		{
			"label": _("Driver"),
			"fieldname": "driver_name",
			"fieldtype": "Data",
			"width": 140,
		},
		{
			"label": _("Project"),
			"fieldname": "project",
			"fieldtype": "Link",
			"options": "Project",
			"width": 110,
		},
		{
			"label": _("Waybill"),
			"fieldname": "waybill",
			"fieldtype": "Link",
			"options": "Project Waybill",
			"width": 130,
		},
	]


def get_data(filters):
	conditions, values = get_conditions(filters)
	has_driver_name = frappe.db.has_column("Driver", "full_name")

	driver_name_select = (
		"IFNULL(NULLIF(d.full_name, ''), pw.driver) AS driver_name"
		if has_driver_name
		else "pw.driver AS driver_name"
	)
	driver_join = "LEFT JOIN `tabDriver` d ON d.name = pw.driver" if has_driver_name else ""

	rows = frappe.db.sql(
		f"""
		SELECT
			pw.name AS waybill,
			pw.status,
			pw.vehicle,
			pw.driver,
			{driver_name_select},
			pw.project,
			pw.customer,
			IFNULL(routes.routes, '') AS routes,
			IFNULL(pw.total_trip_km, 0) AS total_trip_km,
			IFNULL(expenses.posted_diesel, 0) AS posted_diesel,
			IFNULL(expenses.posted_other_expenses, 0) AS posted_other_expenses,
			IFNULL(expenses.expense_outstanding, 0) AS expense_outstanding,
			pw.creation
		FROM `tabProject Waybill` pw
		{driver_join}
		LEFT JOIN (
			SELECT
				rd.parent AS waybill,
				GROUP_CONCAT(
					DISTINCT IFNULL(tr.route_name, rd.route_master)
					ORDER BY rd.idx
					SEPARATOR ' → '
				) AS routes
			FROM `tabRoute Details` rd
			LEFT JOIN `tabTransport Route` tr ON tr.name = rd.route_master
			WHERE rd.parenttype = 'Project Waybill'
			GROUP BY rd.parent
		) routes ON routes.waybill = pw.name
		LEFT JOIN (
			SELECT
				fte.way_bill AS waybill,
				SUM(CASE WHEN fte.expense_type = 'Diesel' THEN IFNULL(fte.amount, 0) ELSE 0 END) AS posted_diesel,
				SUM(
					CASE
						WHEN fte.expense_type != 'Diesel'
						THEN IFNULL(fte.amount, 0)
						ELSE 0
					END
				) AS posted_other_expenses,
				SUM(IFNULL(fte.outstanding_amount, 0)) AS expense_outstanding
			FROM `tabFleet Trip Expense` fte
			WHERE fte.docstatus = 1
			GROUP BY fte.way_bill
		) expenses ON expenses.waybill = pw.name
		WHERE pw.docstatus < 2
			{conditions}
		ORDER BY pw.creation DESC, pw.name DESC
		""",
		values,
		as_dict=True,
	)

	for row in rows:
		if not row.routes:
			row.routes = "—"

	_apply_expense_claim_totals(rows)
	return rows


def _apply_expense_claim_totals(rows):
	if not rows:
		return
	if not frappe.db.exists("DocType", "Expense Claim"):
		return
	if not frappe.db.has_column("Expense Claim", "custom_project_waybill"):
		return

	claim_rows = frappe.db.sql(
		"""
		SELECT
			custom_project_waybill AS waybill,
			SUM(IFNULL(grand_total, 0)) AS posted_other_expenses,
			SUM(
				IFNULL(total_sanctioned_amount, 0)
				+ IFNULL(total_taxes_and_charges, 0)
				- IFNULL(total_amount_reimbursed, 0)
				- IFNULL(total_advance_amount, 0)
			) AS expense_outstanding
		FROM `tabExpense Claim`
		WHERE docstatus = 1
			AND IFNULL(custom_project_waybill, '') != ''
		GROUP BY custom_project_waybill
		""",
		as_dict=True,
	)
	claims = {row.waybill: row for row in claim_rows}
	for row in rows:
		extra = claims.get(row.waybill)
		if not extra:
			continue
		row.posted_other_expenses = flt(row.posted_other_expenses) + flt(extra.posted_other_expenses)
		row.expense_outstanding = flt(row.expense_outstanding) + max(flt(extra.expense_outstanding), 0)


def get_chart_data(data):
	counts = {status: 0 for status in STATUS_ORDER}
	for row in data:
		status = (row.get("status") or "").strip()
		if status in counts:
			counts[status] += 1

	labels = [status for status in STATUS_ORDER if counts[status]]
	values = [counts[status] for status in labels]
	colors = [STATUS_CHART_COLORS.get(status, "#4F46E5") for status in labels]

	if not labels:
		return None

	return {
		"data": {
			"labels": labels,
			"datasets": [{"name": _("Trips"), "values": values}],
		},
		"type": "bar",
		"colors": colors,
		"barOptions": {"spaceRatio": 0.4},
		"height": 220,
	}


def get_report_summary(data, filters=None):
	filters = frappe._dict(filters or {})
	trips = len(data)
	active = sum(1 for row in data if (row.get("status") or "") in {"Loading", "Leave", "Arrive"})
	delivered = sum(1 for row in data if (row.get("status") or "") == "Delivered")
	diesel = sum(flt(row.get("posted_diesel")) for row in data)
	other = sum(flt(row.get("posted_other_expenses")) for row in data)
	outstanding = sum(flt(row.get("expense_outstanding")) for row in data)

	summary = []
	vehicle_availability = get_selected_vehicle_availability(filters.get("vehicle"))
	if vehicle_availability:
		summary.append(vehicle_availability)

	summary.extend(
		[
			{"value": trips, "label": _("Trips"), "datatype": "Int", "indicator": "Blue"},
			{"value": active, "label": _("On Road"), "datatype": "Int", "indicator": "Orange"},
			{"value": delivered, "label": _("Delivered"), "datatype": "Int", "indicator": "Green"},
			{"value": diesel, "label": _("Diesel"), "datatype": "Currency", "indicator": "Red"},
			{"value": other, "label": _("Other Expenses"), "datatype": "Currency", "indicator": "Purple"},
			{"value": outstanding, "label": _("Outstanding"), "datatype": "Currency", "indicator": "Orange"},
		]
	)
	return summary


def get_selected_vehicle_availability(vehicle):
	vehicle = (vehicle or "").strip()
	if not vehicle or not frappe.db.exists("Vehicle", vehicle):
		return None

	is_free = True
	if frappe.db.has_column("Vehicle", "custom_fleet_status"):
		fleet_status = (frappe.db.get_value("Vehicle", vehicle, "custom_fleet_status") or "Available").strip()
		is_free = fleet_status == "Available"
	elif frappe.db.has_column("Vehicle", "custom_allocation_status"):
		allocation_status = (
			frappe.db.get_value("Vehicle", vehicle, "custom_allocation_status") or "Available"
		).strip()
		is_free = allocation_status == "Available"

	if is_free:
		return {
			"value": _("Free"),
			"label": _("Vehicle Now"),
			"datatype": "Data",
			"indicator": "Green",
		}

	return {
		"value": _("Busy"),
		"label": _("Vehicle Now"),
		"datatype": "Data",
		"indicator": "Red",
	}


def get_conditions(filters):
	conditions = []
	values = {}

	if filters.get("from_date"):
		conditions.append("DATE(pw.creation) >= %(from_date)s")
		values["from_date"] = getdate(filters.from_date)

	if filters.get("to_date"):
		conditions.append("DATE(pw.creation) <= %(to_date)s")
		values["to_date"] = getdate(filters.to_date)

	if filters.get("company"):
		conditions.append("pw.company = %(company)s")
		values["company"] = filters.company

	if filters.get("vehicle"):
		conditions.append("pw.vehicle = %(vehicle)s")
		values["vehicle"] = filters.vehicle

	if filters.get("driver"):
		conditions.append("pw.driver = %(driver)s")
		values["driver"] = filters.driver

	if filters.get("project"):
		conditions.append("pw.project = %(project)s")
		values["project"] = filters.project

	if filters.get("status"):
		conditions.append("pw.status = %(status)s")
		values["status"] = filters.status

	sql = (" AND " + " AND ".join(conditions)) if conditions else ""
	return sql, values
