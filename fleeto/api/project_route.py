import frappe
from frappe import _
from frappe.utils import flt

PROJECT_ROUTE_TABLE_FIELD = "custom_fleeto_project_routes"
TRANSPORT_ROUTE_DOCTYPE = "Transport Route"


def _calculate_route_amounts(km: float, fuel_average: float, diesel_price: float) -> dict:
	km = flt(km)
	fuel_average = flt(fuel_average)
	diesel_price = flt(diesel_price)
	diesel_liters = flt(km / fuel_average) if km and fuel_average else 0
	diesel_amount = flt(flt(diesel_liters) * diesel_price, 2) if diesel_liters and diesel_price else 0
	return {
		"diesel_liters": diesel_liters,
		"diesel_amount": diesel_amount,
	}


def _get_project_route_row(project_doc, transport_route: str):
	transport_route = (transport_route or "").strip()
	for row in project_doc.get(PROJECT_ROUTE_TABLE_FIELD) or []:
		if (row.transport_route or "").strip() == transport_route:
			return row
	return None


def validate_project_routes(doc, method=None):
	seen: set[str] = set()
	for row in doc.get(PROJECT_ROUTE_TABLE_FIELD) or []:
		transport_route = (row.transport_route or "").strip()
		if not transport_route:
			frappe.throw(_("Route is required for each Fleeto project route row."))
		if not frappe.db.exists(TRANSPORT_ROUTE_DOCTYPE, transport_route):
			frappe.throw(_("Transport Route {0} was not found.").format(transport_route))
		if transport_route in seen:
			frappe.throw(
				_("Route {0} is duplicated on this project.").format(
					frappe.db.get_value(TRANSPORT_ROUTE_DOCTYPE, transport_route, "route_name")
					or transport_route
				)
			)
		seen.add(transport_route)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def global_transport_route_query(doctype, txt, searchfield, start, page_len, filters):
	return frappe.db.sql(
		"""
		SELECT name, route_name, loading, off_loading
		FROM `tabTransport Route`
		WHERE route_name LIKE %(txt)s
		ORDER BY route_name
		LIMIT %(start)s, %(page_len)s
		""",
		{"txt": f"%{txt}%", "start": start, "page_len": page_len},
	)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def waybill_route_query(doctype, txt, searchfield, start, page_len, filters):
	project = (filters.get("project") if filters else "") or ""
	project = project.strip()
	if not project:
		return []

	return frappe.db.sql(
		"""
		SELECT tr.name, tr.route_name, tr.loading, tr.off_loading
		FROM `tabTransport Route` tr
		INNER JOIN `tabFleet Route` fr
			ON fr.transport_route = tr.name
			AND fr.parenttype = 'Project'
			AND fr.parent = %(project)s
		WHERE tr.route_name LIKE %(txt)s
		ORDER BY tr.route_name
		LIMIT %(start)s, %(page_len)s
		""",
		{"project": project, "txt": f"%{txt}%", "start": start, "page_len": page_len},
	)


@frappe.whitelist()
def get_global_transport_routes():
	return frappe.get_all(
		TRANSPORT_ROUTE_DOCTYPE,
		fields=["name", "route_name", "loading", "off_loading", "route_type"],
		order_by="route_name asc",
	)


@frappe.whitelist()
def get_project_routes(project: str):
	project = (project or "").strip()
	if not project or not frappe.db.exists("Project", project):
		return []

	project_doc = frappe.get_doc("Project", project)
	routes = []
	for row in project_doc.get(PROJECT_ROUTE_TABLE_FIELD) or []:
		transport_route = (row.transport_route or "").strip()
		if not transport_route:
			continue
		routes.append(
			{
				"name": transport_route,
				"transport_route": transport_route,
				"route_name": row.route_name
				or frappe.db.get_value(TRANSPORT_ROUTE_DOCTYPE, transport_route, "route_name"),
			}
		)
	return routes


@frappe.whitelist()
def get_project_route_rates(project: str, transport_route: str):
	project = (project or "").strip()
	transport_route = (transport_route or "").strip()
	if not project or not transport_route:
		frappe.throw(_("Project and Route are required."))

	if not frappe.db.exists("Project", project):
		frappe.throw(_("Project {0} not found.").format(project))
	if not frappe.db.exists(TRANSPORT_ROUTE_DOCTYPE, transport_route):
		frappe.throw(_("Transport Route {0} not found.").format(transport_route))

	project_doc = frappe.get_doc("Project", project)
	row = _get_project_route_row(project_doc, transport_route)
	if not row:
		frappe.throw(_("Route {0} is not configured on Project {1}.").format(transport_route, project))

	amounts = _calculate_route_amounts(row.km, row.fuel_average, row.diesel_price)
	return {
		"transport_route": transport_route,
		"route_name": row.route_name
		or frappe.db.get_value(TRANSPORT_ROUTE_DOCTYPE, transport_route, "route_name"),
		"km": flt(row.km),
		"fuel_average": flt(row.fuel_average),
		"diesel_price": flt(row.diesel_price),
		"trip_amount": flt(row.trip_amount),
		"diesel_liters": amounts["diesel_liters"],
		"diesel_amount": amounts["diesel_amount"],
	}
