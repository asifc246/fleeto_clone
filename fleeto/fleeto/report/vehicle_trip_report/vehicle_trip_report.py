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
			"label": _("Container No"),
			"fieldname": "containers",
			"fieldtype": "Data",
			"width": 140,
		},
		{
			"label": _("Loading Point"),
			"fieldname": "loading_point",
			"fieldtype": "Data",
			"width": 160,
		},
		{
			"label": _("Offloading Point"),
			"fieldname": "offloading_point",
			"fieldtype": "Data",
			"width": 160,
		},
		{
			"label": _("Routes"),
			"fieldname": "routes",
			"fieldtype": "Data",
			"width": 220,
		},
		{
			"label": _("KM"),
			"fieldname": "total_trip_km",
			"fieldtype": "Float",
			"precision": 0,
			"width": 70,
		},
		{
			"label": _("Revenue"),
			"fieldname": "revenue",
			"fieldtype": "Currency",
			"width": 110,
		},
		{
			"label": _("Trip Money"),
			"fieldname": "trip_amount",
			"fieldtype": "Currency",
			"width": 110,
		},
		{
			"label": _("Diesel Cost"),
			"fieldname": "diesel_cost",
			"fieldtype": "Currency",
			"width": 110,
		},
		{
			"label": _("Profit"),
			"fieldname": "profit",
			"fieldtype": "Currency",
			"width": 110,
		},
		{
			"label": _("Outstanding Trip Money"),
			"fieldname": "expense_outstanding",
			"fieldtype": "Currency",
			"width": 150,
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
	has_route_revenue = frappe.db.has_column("Route Details", "revenue")
	has_route_lolo = frappe.db.has_column("Route Details", "lolo")

	driver_name_select = (
		"IFNULL(NULLIF(d.full_name, ''), pw.driver) AS driver_name"
		if has_driver_name
		else "pw.driver AS driver_name"
	)
	driver_join = "LEFT JOIN `tabDriver` d ON d.name = pw.driver" if has_driver_name else ""

	revenue_expr = "0"
	if has_route_revenue and has_route_lolo:
		revenue_expr = "IFNULL(route_money.revenue, 0) + IFNULL(route_money.lolo, 0)"
	elif has_route_revenue:
		revenue_expr = "IFNULL(route_money.revenue, 0)"
	elif has_route_lolo:
		revenue_expr = "IFNULL(route_money.lolo, 0)"

	route_money_join = ""
	if has_route_revenue or has_route_lolo:
		select_parts = []
		if has_route_revenue:
			select_parts.append("SUM(IFNULL(rd.revenue, 0)) AS revenue")
		if has_route_lolo:
			select_parts.append("SUM(IFNULL(rd.lolo, 0)) AS lolo")
		route_money_join = f"""
		LEFT JOIN (
			SELECT
				rd.parent AS waybill,
				{", ".join(select_parts)}
			FROM `tabRoute Details` rd
			WHERE rd.parenttype = 'Project Waybill'
			GROUP BY rd.parent
		) route_money ON route_money.waybill = pw.name
		"""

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
			IFNULL(containers.containers, '') AS containers,
			IFNULL(routes.loading_point, '') AS loading_point,
			IFNULL(routes.offloading_point, '') AS offloading_point,
			IFNULL(routes.routes, '') AS routes,
			IFNULL(pw.total_trip_km, 0) AS total_trip_km,
			IFNULL(pw.total_trip_amount, 0) AS trip_amount,
			IFNULL(pw.total_diesel_cost, 0) AS diesel_cost,
			{revenue_expr} AS revenue,
			IFNULL(expenses.posted_diesel, 0) AS posted_diesel,
			IFNULL(expenses.posted_other_expenses, 0) AS posted_other_expenses,
			IFNULL(expenses.expense_outstanding, 0) AS expense_outstanding,
			pw.creation
		FROM `tabProject Waybill` pw
		{driver_join}
		LEFT JOIN (
			SELECT
				wc.parent AS waybill,
				GROUP_CONCAT(
					DISTINCT wc.container_number
					ORDER BY wc.idx
					SEPARATOR ', '
				) AS containers
			FROM `tabWaybill Container` wc
			WHERE wc.parenttype = 'Project Waybill'
				AND IFNULL(wc.container_number, '') != ''
			GROUP BY wc.parent
		) containers ON containers.waybill = pw.name
		LEFT JOIN (
			SELECT
				rd.parent AS waybill,
				GROUP_CONCAT(
					DISTINCT IFNULL(tr.route_name, rd.route_master)
					ORDER BY rd.idx
					SEPARATOR ' → '
				) AS routes,
				GROUP_CONCAT(
					DISTINCT NULLIF(rd.loading, '')
					ORDER BY rd.idx
					SEPARATOR ' → '
				) AS loading_point,
				GROUP_CONCAT(
					DISTINCT NULLIF(rd.off_loading, '')
					ORDER BY rd.idx
					SEPARATOR ' → '
				) AS offloading_point
			FROM `tabRoute Details` rd
			LEFT JOIN `tabTransport Route` tr ON tr.name = rd.route_master
			WHERE rd.parenttype = 'Project Waybill'
			GROUP BY rd.parent
		) routes ON routes.waybill = pw.name
		{route_money_join}
		LEFT JOIN (
			SELECT
				fte.way_bill AS waybill,
				SUM(
					CASE
						WHEN fte.expense_type = 'Diesel'
						THEN IFNULL(fte.amount, 0)
						ELSE 0
					END
				) AS posted_diesel,
				SUM(
					CASE
						WHEN fte.expense_type != 'Diesel'
						THEN IFNULL(fte.amount, 0)
						ELSE 0
					END
				) AS posted_other_expenses,
				SUM(
					CASE
						WHEN fte.expense_type != 'Diesel'
						THEN IFNULL(fte.outstanding_amount, 0)
						ELSE 0
					END
				) AS expense_outstanding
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
		if not row.containers:
			row.containers = "—"
		if not row.loading_point:
			row.loading_point = "—"
		if not row.offloading_point:
			row.offloading_point = "—"

	_apply_expense_claim_totals(rows)
	_apply_trip_money_and_profit(rows)
	return rows


def _apply_trip_money_and_profit(rows):
	for row in rows:
		planned_trip = flt(row.get("trip_amount"))
		other_as_trip = flt(row.get("posted_other_expenses"))
		row.trip_amount = max(planned_trip, other_as_trip)

		planned_diesel = flt(row.get("diesel_cost"))
		posted_diesel = flt(row.get("posted_diesel"))
		row.diesel_cost = max(planned_diesel, posted_diesel)

		row.posted_other_expenses = 0
		row.posted_diesel = 0
		row.profit = flt(
			flt(row.get("revenue")) - flt(row.get("diesel_cost")) - flt(row.get("trip_amount"))
		)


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
	revenue = sum(flt(row.get("revenue")) for row in data)
	trip_amount = sum(flt(row.get("trip_amount")) for row in data)
	diesel_cost = sum(flt(row.get("diesel_cost")) for row in data)
	profit = sum(flt(row.get("profit")) for row in data)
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
			{"value": revenue, "label": _("Revenue"), "datatype": "Currency", "indicator": "Blue"},
			{"value": trip_amount, "label": _("Trip Money"), "datatype": "Currency", "indicator": "Purple"},
			{"value": diesel_cost, "label": _("Diesel Cost"), "datatype": "Currency", "indicator": "Red"},
			{
				"value": profit,
				"label": _("Profit"),
				"datatype": "Currency",
				"indicator": "Green" if profit >= 0 else "Red",
			},
			{"value": outstanding, "label": _("Outstanding Trip Money"), "datatype": "Currency", "indicator": "Orange"},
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
