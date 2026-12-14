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


_STRICT_OPERATION_TYPES = {"FULL CONTAINER", "EMPTY CONTAINER"}


def _normalize_operation_type(value) -> str:
	return (value or "").strip().upper()


def _is_strict_operation_type(operation_type: str | None = None) -> bool:
	return _normalize_operation_type(operation_type) in _STRICT_OPERATION_TYPES


def _row_operation_type(row) -> str:
	return _normalize_operation_type(getattr(row, "custom_operation_type", None))


def _row_operation_subtype(row) -> str:
	return (getattr(row, "operation_subtype", None) or getattr(row, "activity", None) or "").strip()


def _pick_by_operation_type_only(rows, operation_type: str | None = None):
	rows = list(rows or [])
	if not rows:
		return None

	wanted = _normalize_operation_type(operation_type)
	if not wanted or not _is_strict_operation_type(wanted):
		return rows[0]

	exact = [row for row in rows if _row_operation_type(row) == wanted]
	if exact:
		return exact[0]

	blank = [row for row in rows if not _row_operation_type(row)]
	if blank:
		return blank[0]

	return None


def _pick_route_row_by_operation_type(
	rows, operation_type: str | None = None, operation_subtype: str | None = None
):
	rows = list(rows or [])
	if not rows:
		return None

	if operation_subtype is not None:
		wanted_subtype = operation_subtype.strip()
		subtype_rows = [row for row in rows if _row_operation_subtype(row) == wanted_subtype]
		if subtype_rows:
			picked = _pick_by_operation_type_only(subtype_rows, operation_type)
			if picked:
				return picked

	return _pick_by_operation_type_only(rows, operation_type)



def _route_row_matches_operation_type(row, operation_type: str | None = None) -> bool:
	wanted = _normalize_operation_type(operation_type)
	if not wanted or not _is_strict_operation_type(wanted):
		return True
	row_op = _row_operation_type(row)
	return (not row_op) or row_op == wanted


def _get_project_route_row(
	project_doc,
	transport_route: str,
	operation_type: str | None = None,
	operation_subtype: str | None = None,
):
	transport_route = (transport_route or "").strip()
	rows = [
		row
		for row in (project_doc.get(PROJECT_ROUTE_TABLE_FIELD) or [])
		if (row.transport_route or "").strip() == transport_route
	]
	return _pick_route_row_by_operation_type(rows, operation_type, operation_subtype)


def _get_project_route_row_for_project(
	project: str,
	transport_route: str,
	operation_type: str | None = None,
	operation_subtype: str | None = None,
):
	project = (project or "").strip()
	transport_route = (transport_route or "").strip()
	if not project or not transport_route:
		return None

	if not frappe.db.exists("Project", project):
		return None

	if _project_has_route_table_field():
		project_doc = frappe.get_doc("Project", project)
		row = _get_project_route_row(
			project_doc, transport_route, operation_type, operation_subtype
		)
		if row:
			return row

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
			"revenue",
			"lolo",
		]
		if frappe.db.has_column("Fleet Route", "custom_operation_type"):
			fields.append("custom_operation_type")
		if frappe.db.has_column("Fleet Route", "operation_subtype"):
			fields.append("operation_subtype")
		available = [field for field in fields if frappe.db.has_column("Fleet Route", field)]
		filters = {
			"parent": project,
			"transport_route": transport_route,
		}
		if frappe.db.has_column("Fleet Route", "parenttype"):
			filters["parenttype"] = "Project"
		if frappe.db.has_column("Fleet Route", "parentfield"):
			filters["parentfield"] = PROJECT_ROUTE_TABLE_FIELD
		rows = frappe.get_all("Fleet Route", filters=filters, fields=available)
		row = _pick_route_row_by_operation_type(rows, operation_type, operation_subtype)
		return frappe._dict(row) if row else None

	return None

CUSTOMER_ROUTE_TABLE_FIELD = "custom_fleeto_customer_routes"  # Adjust if your Customer child table fieldname is different (e.g., custom_route_details)


def _customer_has_route_table_field() -> bool:
    meta = frappe.get_meta("Customer")
    return meta.has_field(CUSTOMER_ROUTE_TABLE_FIELD)


def _get_customer_route_row(customer_doc, transport_route: str):
    routes = customer_doc.get(CUSTOMER_ROUTE_TABLE_FIELD) or []
    for row in routes:
        if (getattr(row, "transport_route", None) or "").strip() == transport_route:
            return row
    return None


def _get_customer_route_row_for_customer(customer: str, transport_route: str):
    customer = (customer or "").strip()
    transport_route = (transport_route or "").strip()
    if not customer or not transport_route:
        return None

    if not frappe.db.exists("Customer", customer):
        return None

    # 1. In-memory check if child table field exists on Customer meta
    if _customer_has_route_table_field():
        customer_doc = frappe.get_doc("Customer", customer)
        row = _get_customer_route_row(customer_doc, transport_route)
        if row:
            return row

    # 2. Database query fallback against the child table (Fleet Route)
    child_doctype = "Fleet Route"
    if frappe.db.has_column(child_doctype, "parent") and frappe.db.has_column(
        child_doctype, "transport_route"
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
            "revenue",
            "lolo",
        ]
        available = [field for field in fields if frappe.db.has_column(child_doctype, field)]
        filters = {
            "parent": customer,
            "transport_route": transport_route,
        }
        if frappe.db.has_column(child_doctype, "parenttype"):
            filters["parenttype"] = "Customer"
        if frappe.db.has_column(child_doctype, "parentfield"):
            filters["parentfield"] = CUSTOMER_ROUTE_TABLE_FIELD

        row = frappe.db.get_value(child_doctype, filters, available, as_dict=True)
        return frappe._dict(row) if row else None

    return None


def get_project_route_billing_amounts(
	project: str,
	transport_route: str,
	operation_type: str | None = None,
	operation_subtype: str | None = None,
) -> dict:
	row = _get_project_route_row_for_project(
		project, transport_route, operation_type, operation_subtype
	)
	if not row:
		return {"revenue": 0, "lolo": 0}

	return {
		"revenue": flt(getattr(row, "revenue", None)),
		"lolo": flt(getattr(row, "lolo", None)),
	}


def _project_route_payload(row, transport_route: str, custom_calculation: bool = False) -> dict:
	amounts = _calculate_route_amounts(row.km, row.fuel_average, row.diesel_price)
	if custom_calculation:
		diesel_liters = flt(getattr(row, "diesel_liters", None))
		diesel_amount = flt(getattr(row, "diesel_amount", None))
	else:
		diesel_liters = amounts["diesel_liters"]
		diesel_amount = amounts["diesel_amount"]

	route_name = getattr(row, "route_name", None)
	loading = getattr(row, "loading", None)
	off_loading = getattr(row, "off_loading", None)
	route_type = getattr(row, "route_type", None)
	if not custom_calculation:
		route_name = route_name or frappe.db.get_value(
			TRANSPORT_ROUTE_DOCTYPE, transport_route, "route_name"
		)
		loading = loading or frappe.db.get_value(TRANSPORT_ROUTE_DOCTYPE, transport_route, "loading")
		off_loading = off_loading or frappe.db.get_value(
			TRANSPORT_ROUTE_DOCTYPE, transport_route, "off_loading"
		)
		route_type = route_type or frappe.db.get_value(
			TRANSPORT_ROUTE_DOCTYPE, transport_route, "route_type"
		)

	operation_subtype = _row_operation_subtype(row)

	return {
		"transport_route": transport_route,
		"route_name": route_name or "",
		"loading": loading or "",
		"off_loading": off_loading or "",
		"route_type": route_type or "",
		"required_time": flt(getattr(row, "required_time", None)),
		"km": flt(row.km),
		"fuel_average": flt(row.fuel_average),
		"diesel_price": flt(row.diesel_price),
		"trip_amount": flt(row.trip_amount),
		"revenue": flt(getattr(row, "revenue", None)),
		"lolo": flt(getattr(row, "lolo", None)),
		"diesel_liters": diesel_liters,
		"diesel_amount": diesel_amount,
		"custom_calculation": cint(custom_calculation),
		"operation_subtype": operation_subtype,
		"activity": operation_subtype,
	}


def _project_has_route_table_field() -> bool:
	return frappe.get_meta("Project").has_field(PROJECT_ROUTE_TABLE_FIELD)


def _get_project_transport_route_names(
	project: str, operation_type: str | None = None
) -> list[str]:
	project = (project or "").strip()
	if not project or not frappe.db.exists("Project", project) or not _project_has_route_table_field():
		return []

	project_doc = frappe.get_doc("Project", project)
	names: list[str] = []
	seen: set[str] = set()
	for row in project_doc.get(PROJECT_ROUTE_TABLE_FIELD) or []:
		transport_route = (row.transport_route or "").strip()
		if not transport_route:
			continue
		if not _route_row_matches_operation_type(row, operation_type):
			continue
		if transport_route in seen:
			continue
		seen.add(transport_route)
		names.append(transport_route)
	if names:
		return names

	if frappe.db.has_column("Fleet Route", "parent") and frappe.db.has_column(
		"Fleet Route", "transport_route"
	):
		conditions = ["parent = %(project)s", "IFNULL(transport_route, '') != ''"]
		params = {"project": project}
		if frappe.db.has_column("Fleet Route", "parenttype"):
			conditions.append("parenttype = 'Project'")
		if frappe.db.has_column("Fleet Route", "parentfield"):
			conditions.append("parentfield = %(parentfield)s")
			params["parentfield"] = PROJECT_ROUTE_TABLE_FIELD
		wanted = _normalize_operation_type(operation_type)
		if (
			wanted
			and _is_strict_operation_type(wanted)
			and frappe.db.has_column("Fleet Route", "custom_operation_type")
		):
			conditions.append(
				"(IFNULL(custom_operation_type, '') = '' OR UPPER(TRIM(custom_operation_type)) = %(operation_type)s)"
			)
			params["operation_type"] = wanted
		return [
			name
			for name in frappe.db.sql_list(
				f"""
				SELECT DISTINCT transport_route
				FROM `tabFleet Route`
				WHERE {" AND ".join(conditions)}
				""",
				params,
			)
			if name
		]

	return []

def _get_customer_transport_route_names(customer: str) -> list[str]:
    customer = (customer or "").strip()
    if not customer or not frappe.db.exists("Customer", customer) or not _customer_has_route_table_field():
        return []

    customer_doc = frappe.get_doc("Customer", customer)
    names: list[str] = []
    for row in customer_doc.get(CUSTOMER_ROUTE_TABLE_FIELD) or []:
        transport_route = (row.transport_route or "").strip()
        if transport_route:
            names.append(transport_route)
    if names:
        return names

    if frappe.db.has_column("Fleet Route", "parent") and frappe.db.has_column(
        "Fleet Route", "transport_route"
    ):
        conditions = ["parent = %(customer)s", "IFNULL(transport_route, '') != ''"]
        params = {"customer": customer}
        if frappe.db.has_column("Fleet Route", "parenttype"):
            conditions.append("parenttype = 'Customer'")
        if frappe.db.has_column("Fleet Route", "parentfield"):
            conditions.append("parentfield = %(parentfield)s")
            params["parentfield"] = CUSTOMER_ROUTE_TABLE_FIELD
        return [
            name
            for name in frappe.db.sql_list(
                f"""
                SELECT DISTINCT transport_route
                FROM `tabFleet Route`
                WHERE {" AND ".join(conditions)}
                """,
                params,
            )
            if name
        ]

    return []


# def validate_project_routes(doc, method=None):
#     if doc.custom_cstatus:
#         doc.status = doc.custom_cstatus
# 	seen: set[str] = set()
# 	for row in doc.get(PROJECT_ROUTE_TABLE_FIELD) or []:
# 		transport_route = (row.transport_route or "").strip()
# 		if not transport_route:
# 			frappe.throw(_("Route is required for each Fleeto project route row."))
# 		if not frappe.db.exists(TRANSPORT_ROUTE_DOCTYPE, transport_route):
# 			frappe.throw(_("Transport Route {0} was not found.").format(transport_route))
# 		if transport_route in seen:
# 			frappe.throw(
# 				_("Route {0} is duplicated on this project.").format(
# 					frappe.db.get_value(TRANSPORT_ROUTE_DOCTYPE, transport_route, "route_name")
# 					or transport_route
# 				)
# 			)
# 		seen.add(transport_route)

def validate_project_routes(doc, method=None):
    if doc.custom_cstatus and doc.custom_cstatus != "Hold":
        doc.status = doc.custom_cstatus

    seen: set[tuple[str, str, str]] = set()

    for row in doc.get(PROJECT_ROUTE_TABLE_FIELD) or []:
        transport_route = (row.transport_route or "").strip()
        operation_type = (row.get("custom_operation_type") or "").strip()
        operation_subtype = (row.get("operation_subtype") or "").strip()

        if not transport_route:
            frappe.throw(_("Route is required for each Fleeto project route row."))

        if not frappe.db.exists(TRANSPORT_ROUTE_DOCTYPE, transport_route):
            frappe.throw(_("Transport Route {0} was not found.").format(transport_route))

        route_key = (transport_route, operation_type, operation_subtype)

        if route_key in seen:
            route_name = (
                frappe.db.get_value(TRANSPORT_ROUTE_DOCTYPE, transport_route, "route_name")
                or transport_route
            )
            frappe.throw(
                _(
                    "Route {0} is duplicated on this project for the same operation type and activity."
                ).format(route_name)
            )

        seen.add(route_key)


# @frappe.whitelist()
# @frappe.validate_and_sanitize_search_inputs
# def global_transport_route_query(doctype, txt, searchfield, start, page_len, filters):
# 	return frappe.db.sql(
# 		"""
# 		SELECT name, route_name, loading, off_loading
# 		FROM `tabTransport Route`
# 		WHERE route_name LIKE %(txt)s
# 		ORDER BY route_name
# 		LIMIT %(start)s, %(page_len)s
# 		""",
# 		{"txt": f"%{txt}%", "start": start, "page_len": page_len},
# 	)

@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def global_transport_route_query(doctype, txt, searchfield, start, page_len, filters):
    filters = filters or {}
    parent_doc = (filters.get("parent") or filters.get("project") or filters.get("customer") or "").strip()
    parenttype = (filters.get("parenttype") or "").strip()

    conditions = ["(name LIKE %(txt)s OR route_name LIKE %(txt)s)"]
    params = {
        "txt": f"%{txt}%",
        "start": cint(start),
        "page_len": cint(page_len),
    }

    # Customer routes stay unique by transport_route. Project allows the same
    # route again when operation type or subtype differs, so do not exclude there.
    skip_existing_exclude = parenttype == "Project" or bool((filters.get("project") or "").strip())
    if parent_doc and not skip_existing_exclude and frappe.db.has_column("Fleet Route", "parent"):
        exclude_query = {"parent": parent_doc}
        if parenttype and frappe.db.has_column("Fleet Route", "parenttype"):
            exclude_query["parenttype"] = parenttype

        existing_routes = frappe.get_all(
            "Fleet Route",
            filters=exclude_query,
            pluck="transport_route",
            distinct=True,
        )
        existing_routes = [r for r in existing_routes if r]
        if existing_routes:
            conditions.append("name NOT IN %(existing_routes)s")
            params["existing_routes"] = tuple(existing_routes)

    where_clause = " AND ".join(conditions)

    return frappe.db.sql(
        f"""
        SELECT name, route_name, loading, off_loading
        FROM `tabTransport Route`
        WHERE {where_clause}
        ORDER BY route_name
        LIMIT %(start)s, %(page_len)s
        """,
        params,
    )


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
# 			AND route_name LIKE %(txt)s
# 		ORDER BY route_name
# 		LIMIT %(start)s, %(page_len)s
# 		""",
# 		{
# 			"transport_routes": transport_routes,
# 			"txt": f"%{txt}%",
# 			"start": cint(start),
# 			"page_len": cint(page_len),
# 		},
# 	)

@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def waybill_route_query(doctype, txt, searchfield, start, page_len, filters):
	filters = filters or {}
	project = (filters.get("project") or "").strip()
	customer = (filters.get("customer") or "").strip()
	operation_type = (filters.get("operation_type") or "").strip()

	if not project and not customer:
		return []

	if project:
		transport_routes = _get_project_transport_route_names(project, operation_type)
	else:
		transport_routes = _get_customer_transport_route_names(customer)

	if not transport_routes:
		return []

	return frappe.db.sql(
		"""
		SELECT name, route_name, loading, off_loading
		FROM `tabTransport Route`
		WHERE name IN %(transport_routes)s
			AND (name LIKE %(txt)s OR route_name LIKE %(txt)s)
		ORDER BY route_name
		LIMIT %(start)s, %(page_len)s
		""",
		{
			"transport_routes": tuple(transport_routes),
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
	if _project_has_route_table_field():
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
				"route_name": getattr(row, "route_name", None)
				or frappe.db.get_value(TRANSPORT_ROUTE_DOCTYPE, transport_route, "route_name"),
			}
		)
	return routes


@frappe.whitelist()
def get_project_route_rates(
	project: str,
	transport_route: str,
	operation_type: str | None = None,
	operation_subtype: str | None = None,
):
	project = (project or "").strip()
	transport_route = (transport_route or "").strip()
	operation_type = (operation_type or "").strip() or None
	if operation_subtype is not None:
		operation_subtype = (operation_subtype or "").strip()
	if not project or not transport_route:
		frappe.throw(_("Project and Route are required."))

	if not frappe.db.exists("Project", project):
		frappe.throw(_("Project {0} not found.").format(project))
	if not frappe.db.exists(TRANSPORT_ROUTE_DOCTYPE, transport_route):
		frappe.throw(_("Transport Route {0} not found.").format(transport_route))

	row = _get_project_route_row_for_project(
		project, transport_route, operation_type, operation_subtype
	)
	if not row:
		if _is_strict_operation_type(operation_type):
			frappe.throw(
				_("Route {0} with operation type {1} is not configured on Project {2}.").format(
					transport_route, operation_type, project
				)
			)
		frappe.throw(_("Route {0} is not configured on Project {1}.").format(transport_route, project))

	custom_calculation = False
	if frappe.get_meta("Project").has_field("custom_custom_calculation"):
		custom_calculation = bool(cint(frappe.db.get_value("Project", project, "custom_custom_calculation")))

	return _project_route_payload(row, transport_route, custom_calculation=custom_calculation)

@frappe.whitelist()
def get_customer_route_rates(customer: str, transport_route: str):
    customer = (customer or "").strip()
    transport_route = (transport_route or "").strip()
    if not customer or not transport_route:
        frappe.throw(_("Customer and Route are required."))

    if not frappe.db.exists("Customer", customer):
        frappe.throw(_("Customer {0} not found.").format(customer))
    if not frappe.db.exists(TRANSPORT_ROUTE_DOCTYPE, transport_route):
        frappe.throw(_("Transport Route {0} not found.").format(transport_route))

    row = _get_customer_route_row_for_customer(customer, transport_route)
    if not row:
        frappe.throw(_("Route {0} is not configured on Customer {1}.").format(transport_route, customer))

    custom_calculation = False
    customer_meta = frappe.get_meta("Customer")
    if customer_meta.has_field("custom_custom_calculation"):
        custom_calculation = bool(cint(frappe.db.get_value("Customer", customer, "custom_custom_calculation")))
    elif customer_meta.has_field("custom_calculation"):
        custom_calculation = bool(cint(frappe.db.get_value("Customer", customer, "custom_calculation")))

    return _project_route_payload(row, transport_route, custom_calculation=custom_calculation)


@frappe.whitelist()
def get_operation_template_route_details(
	operation_template: str, project: str = "", operation_type: str | None = None
):
	operation_template = (operation_template or "").strip()
	project = (project or "").strip()
	operation_type = (operation_type or "").strip() or None

	if not operation_template:
		return []

	if not frappe.db.exists("Operation Template", operation_template):
		frappe.throw(_("Operation Template {0} was not found.").format(operation_template))

	template_doc = frappe.get_doc("Operation Template", operation_template)
	routes_data = []

	custom_calculation = False
	if project and frappe.get_meta("Project").has_field("custom_custom_calculation"):
		custom_calculation = bool(cint(frappe.db.get_value("Project", project, "custom_custom_calculation")))

	for row in template_doc.get("routes") or []:
		route_master = (row.route_name or "").strip()
		if not route_master:
			continue

		route_payload = None

		if project:
			proj_row = _get_project_route_row_for_project(project, route_master, operation_type)
			if proj_row:
				route_payload = _project_route_payload(
					proj_row, route_master, custom_calculation=custom_calculation
				)

		if not route_payload and frappe.db.exists(TRANSPORT_ROUTE_DOCTYPE, route_master):
			master_doc = frappe.get_doc(TRANSPORT_ROUTE_DOCTYPE, route_master)

			km = flt(getattr(master_doc, "km", 0.0))
			fuel_average = flt(getattr(master_doc, "fuel_average", 0.0))
			diesel_price = flt(getattr(master_doc, "diesel_price", 0.0))
			amounts = _calculate_route_amounts(km, fuel_average, diesel_price)

			route_payload = {
				"transport_route": route_master,
				"route_name": getattr(master_doc, "route_name", "") or route_master,
				"loading": getattr(master_doc, "loading", "") or "",
				"off_loading": getattr(master_doc, "off_loading", "") or "",
				"route_type": getattr(master_doc, "route_type", "") or "",
				"required_time": flt(getattr(master_doc, "required_time", 0.0)),
				"km": km,
				"fuel_average": fuel_average,
				"diesel_price": diesel_price,
				"trip_amount": flt(getattr(master_doc, "trip_amount", 0.0)),
				"diesel_liters": amounts["diesel_liters"],
				"diesel_amount": amounts["diesel_amount"],
				"custom_calculation": 0,
			}

		if not route_payload:
			continue

		routes_data.append(
			{
				"project_route": route_master,
				"route_name": route_payload.get("route_name") or route_master,
				"loading": row.loading or route_payload.get("loading") or "",
				"off_loading": row.off_loading or route_payload.get("off_loading") or "",
				"route_type": row.route_type or route_payload.get("route_type") or "",
				"required_time": flt(route_payload.get("required_time")),
				"km": flt(route_payload.get("km")),
				"fuel_average": flt(route_payload.get("fuel_average")),
				"diesel_liters": flt(route_payload.get("diesel_liters")),
				"diesel_price": flt(route_payload.get("diesel_price")),
				"diesel_amount": flt(route_payload.get("diesel_amount")),
				"trip_amount": flt(route_payload.get("trip_amount")),
				"revenue": flt(route_payload.get("revenue")),
				"lolo": flt(route_payload.get("lolo")),
				"custom_calculation": route_payload.get("custom_calculation", 0),
			}
		)

	return routes_data
