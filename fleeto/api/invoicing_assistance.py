import frappe
from frappe.utils import flt, getdate

PROJECT_CHARGEABLE_FIELD = "custom_is_chargeable"


def get_chargeable_project_names():
	if not frappe.get_meta("Project").has_field(PROJECT_CHARGEABLE_FIELD):
		return None
	return set(frappe.get_all("Project", filters={PROJECT_CHARGEABLE_FIELD: 1}, pluck="name"))


def apply_chargeable_project_filters(filters, project=None):
	chargeable_projects = get_chargeable_project_names()
	if chargeable_projects is None:
		return filters

	if project:
		if project not in chargeable_projects:
			return None
		filters["project"] = project
		return filters

	if not chargeable_projects:
		return None

	filters["project"] = ["in", list(chargeable_projects)]
	return filters


def get_waybill_financials(route_rows):
	revenue = 0
	lolo = 0

	for route in route_rows or []:
		revenue += flt(route.get("revenue"))
		lolo += flt(route.get("lolo"))

	return {
		"revenue": revenue,
		"lolo": lolo,
	}


def build_invoicing_assistance_rows(
	customer=None,
	project=None,
	company=None,
	from_date=None,
	to_date=None,
	invoicing_status=None,
	status=None,
):
	filters = {"docstatus": ["<", 2]}
	if customer:
		filters["customer"] = customer
	if company:
		filters["company"] = company
	if invoicing_status:
		filters["invoicing_status"] = invoicing_status
	if status:
		filters["status"] = status
	if from_date and to_date:
		filters["posting_date"] = ["between", [getdate(from_date), getdate(to_date)]]
	elif from_date:
		filters["posting_date"] = [">=", getdate(from_date)]
	elif to_date:
		filters["posting_date"] = ["<=", getdate(to_date)]

	filters = apply_chargeable_project_filters(filters, project=project)
	if filters is None:
		return []

	waybills = frappe.get_all(
		"Project Waybill",
		filters=filters,
		fields=[
			"name",
			"project",
			"vehicle",
			"driver",
			"driver_name",
			"transporter",
			"invoicing_status",
			"sales_invoice",
			"status",
			"posting_date",
		],
		order_by="posting_date desc, creation desc",
	)
	if not waybills:
		return []

	waybill_names = [row.name for row in waybills]
	route_rows = frappe.get_all(
		"Route Details",
		filters={"parent": ["in", waybill_names], "parenttype": "Project Waybill"},
		fields=["parent", "route_master", "revenue", "lolo"],
		order_by="idx asc",
	)

	routes_by_waybill = {}
	for route in route_rows:
		routes_by_waybill.setdefault(route.parent, []).append(route)

	rows = []
	for waybill in waybills:
		waybill_routes = routes_by_waybill.get(waybill.name) or []
		financials = get_waybill_financials(waybill_routes)
		driver_label = (waybill.driver_name or "").strip() or waybill.driver or ""
		rows.append(
			{
				"project": waybill.project or "",
				"vehicle": waybill.vehicle or "",
				"driver": driver_label,
				"transporter": waybill.transporter or "",
				"lolo": financials["lolo"],
				"revenue": financials["revenue"],
				"waybill": waybill.name,
				"invoicing_status": waybill.invoicing_status or "Uninvoiced",
				"sales_invoice": waybill.sales_invoice or "",
				"status": waybill.status or "",
				"posting_date": waybill.posting_date,
			}
		)

	return rows
