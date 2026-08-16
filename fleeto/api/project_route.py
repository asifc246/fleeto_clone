import frappe
from frappe import _
from frappe.utils import cint, flt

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


def _get_project_route_row_for_project(project: str, transport_route: str):
	project = (project or "").strip()
	transport_route = (transport_route or "").strip()
	if not project or not transport_route:
		return None

	if frappe.db.has_column("Fleet Route", "parenttype"):
		return _get_project_route_row(frappe.get_doc("Project", project), transport_route)

	if frappe.db.has_column("Fleet Route", "parent") and frappe.db.has_column(
		"Fleet Route", "transport_route"
	):
		fields = [
			"transport_route",
			"route_name",
			"loading",
			"off_loading",
			"km",
			"fuel_average",
			"diesel_liters",
			"diesel_price",
			"diesel_amount",
			"trip_amount",
			"route_type",
			"required_time",
		]
		available = [field for field in fields if frappe.db.has_column("Fleet Route", field)]
		row = frappe.db.get_value(
			"Fleet Route",
			{"parent": project, "transport_route": transport_route},
			available,
			as_dict=True,
		)
		return frappe._dict(row) if row else None

	return None


def _project_route_payload(row, transport_route: str) -> dict:
	amounts = _calculate_route_amounts(row.km, row.fuel_average, row.diesel_price)
	diesel_liters = flt(getattr(row, "diesel_liters", None))
	diesel_amount = flt(getattr(row, "diesel_amount", None))
	if not diesel_liters:
		diesel_liters = amounts["diesel_liters"]
	if not diesel_amount:
		diesel_amount = amounts["diesel_amount"]

	return {
		"transport_route": transport_route,
		"route_name": getattr(row, "route_name", None)
		or frappe.db.get_value(TRANSPORT_ROUTE_DOCTYPE, transport_route, "route_name"),
		"loading": getattr(row, "loading", None)
		or frappe.db.get_value(TRANSPORT_ROUTE_DOCTYPE, transport_route, "loading"),
		"off_loading": getattr(row, "off_loading", None)
		or frappe.db.get_value(TRANSPORT_ROUTE_DOCTYPE, transport_route, "off_loading"),
		"route_type": getattr(row, "route_type", None)
		or frappe.db.get_value(TRANSPORT_ROUTE_DOCTYPE, transport_route, "route_type"),
		"required_time": flt(getattr(row, "required_time", None)),
		"km": flt(row.km),
		"fuel_average": flt(row.fuel_average),
		"diesel_price": flt(row.diesel_price),
		"trip_amount": flt(row.trip_amount),
		"diesel_liters": diesel_liters,
		"diesel_amount": diesel_amount,
	}


def _project_has_route_table_field() -> bool:
	return frappe.get_meta("Project").has_field(PROJECT_ROUTE_TABLE_FIELD)


def _get_project_transport_route_names(project: str) -> list[str]:
	project = (project or "").strip()
	if not project or not frappe.db.exists("Project", project) or not _project_has_route_table_field():
		return []

	if frappe.db.has_column("Fleet Route", "parenttype"):
		project_doc = frappe.get_doc("Project", project)
		names: list[str] = []
		for row in project_doc.get(PROJECT_ROUTE_TABLE_FIELD) or []:
			transport_route = (row.transport_route or "").strip()
			if transport_route:
				names.append(transport_route)
		return names

	if frappe.db.has_column("Fleet Route", "parent") and frappe.db.has_column(
		"Fleet Route", "transport_route"
	):
		return [
			name
			for name in frappe.db.sql_list(
				"""
				SELECT DISTINCT transport_route
				FROM `tabFleet Route`
				WHERE parent = %s AND IFNULL(transport_route, '') != ''
				""",
				project,
			)
			if name
		]

	return []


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

	transport_routes = _get_project_transport_route_names(project)
	if not transport_routes:
		return []

	return frappe.db.sql(
		"""
		SELECT name, route_name, loading, off_loading
		FROM `tabTransport Route`
		WHERE name IN %(transport_routes)s
			AND route_name LIKE %(txt)s
		ORDER BY route_name
		LIMIT %(start)s, %(page_len)s
		""",
		{
			"transport_routes": transport_routes,
			"txt": f"%{txt}%",
			"start": cint(start),
			"page_len": cint(page_len),
		},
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

	routes = []
	if frappe.db.has_column("Fleet Route", "parenttype"):
		project_doc = frappe.get_doc("Project", project)
		rows = project_doc.get(PROJECT_ROUTE_TABLE_FIELD) or []
	else:
		rows = [
			frappe._dict(transport_route=transport_route)
			for transport_route in _get_project_transport_route_names(project)
		]

	for row in rows:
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

	row = _get_project_route_row_for_project(project, transport_route)
	if not row:
		frappe.throw(_("Route {0} is not configured on Project {1}.").format(transport_route, project))

	return _project_route_payload(row, transport_route)
