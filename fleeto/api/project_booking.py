import frappe
from frappe import _
from frappe.utils import cint, flt

PROJECT_ROUTE_TABLE_FIELD = "custom_fleeto_project_routes"
TRANSPORT_ROUTE_DOCTYPE = "Transport Route"

# def validate_sales_order_routes(doc, method=None):
#     routes = doc.get("custom_route_details") or []
#     doc.custom_total_routes = len(routes)
    
#     if not doc.custom_completed_routes:
#         doc.custom_completed_routes = 0
        
#     if doc.custom_completed_routes == 0:
#         doc.custom_document_status = "Pending"
#     elif doc.custom_completed_routes < doc.total_routes:
#         doc.custom_document_status = "Work In Progress"
#     else:
#         doc.custom_document_status = "Delivered"

def validate_sales_order_routes(doc, method=None):
    # --- Route Validation & Status Update ---
    routes = doc.get("custom_route_details") or []
    doc.custom_total_routes = len(routes)
    
    completed_routes = doc.custom_completed_routes or 0
    doc.custom_completed_routes = completed_routes
    
    if completed_routes == 0:
        doc.custom_document_status = "Pending"
    elif completed_routes < doc.custom_total_routes:
        doc.custom_document_status = "Work In Progress"
    else:
        doc.custom_document_status = "Delivered"

    # --- Populate unique_name in custom_material_details ---
    materials = doc.get("custom_material_details") or []
    parent_prefix = doc.name or "NEW"

    for row in materials:
        # Option A: Deterministic naming using parent name and child row index
        # Result: SO-2026-0001-MAT-1
        # row.unique_name = f"{parent_prefix}-MAT-{row.idx}"

        # Option B: Content-based naming (Uncomment if preferred)
        customer = (row.customer_name or "NA").strip().replace(" ", "-")
        material = (row.material or "NA").strip().replace(" ", "-")
        row.unique_name = f"{parent_prefix}-{customer}-{material}-{row.idx}"

        # Option C: Cryptographic / Hash UUID (Uncomment if preferred)
        # if not row.unique_name:
        #     row.unique_name = frappe.generate_hash(length=10)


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

    if not frappe.db.exists("Project", project):
        return None

    if _project_has_route_table_field():
        project_doc = frappe.get_doc("Project", project)
        row = _get_project_route_row(project_doc, transport_route)
        if row:
            return row

    if frappe.db.has_column("Fleet Route", "parent") and frappe.db.has_column(
        "Fleet Route", "transport_route"
    ):
        fields = [
            "transport_route",
            "route_name",
            "activity",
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
        filters = {
            "parent": project,
            "transport_route": transport_route,
        }
        if frappe.db.has_column("Fleet Route", "parenttype"):
            filters["parenttype"] = "Project"
        if frappe.db.has_column("Fleet Route", "parentfield"):
            filters["parentfield"] = PROJECT_ROUTE_TABLE_FIELD
        row = frappe.db.get_value("Fleet Route", filters, available, as_dict=True)
        return frappe._dict(row) if row else None

    return None


def _project_route_payload(row, transport_route: str, custom_calculation: bool = False) -> dict:
    amounts = _calculate_route_amounts(
        getattr(row, "km", 0.0),
        getattr(row, "fuel_average", 0.0),
        getattr(row, "diesel_price", 0.0)
    )
    if custom_calculation:
        diesel_liters = flt(getattr(row, "diesel_liters", None))
        diesel_amount = flt(getattr(row, "diesel_amount", None))
    else:
        diesel_liters = amounts["diesel_liters"]
        diesel_amount = amounts["diesel_amount"]

    route_name = getattr(row, "route_name", None)
    activity = getattr(row, "activity", None)
    loading = getattr(row, "loading", None)
    off_loading = getattr(row, "off_loading", None)
    route_type = getattr(row, "route_type", None)

    if not custom_calculation:
        route_name = route_name or frappe.db.get_value(
            TRANSPORT_ROUTE_DOCTYPE, transport_route, "route_name"
        )
        activity = activity or frappe.db.get_value(
            TRANSPORT_ROUTE_DOCTYPE, transport_route, "activity"
        )
        loading = loading or frappe.db.get_value(TRANSPORT_ROUTE_DOCTYPE, transport_route, "loading")
        off_loading = off_loading or frappe.db.get_value(
            TRANSPORT_ROUTE_DOCTYPE, transport_route, "off_loading"
        )
        route_type = route_type or frappe.db.get_value(
            TRANSPORT_ROUTE_DOCTYPE, transport_route, "route_type"
        )

    return {
        "transport_route": transport_route,
        "route_name": route_name or "",
        "activity": activity or "",
        "loading": loading or "",
        "off_loading": off_loading or "",
        "route_type": route_type or "",
        "required_time": flt(getattr(row, "required_time", None)),
        "km": flt(getattr(row, "km", 0.0)),
        "fuel_average": flt(getattr(row, "fuel_average", 0.0)),
        "diesel_price": flt(getattr(row, "diesel_price", 0.0)),
        "trip_amount": flt(getattr(row, "trip_amount", 0.0)),
        "diesel_liters": diesel_liters,
        "diesel_amount": diesel_amount,
        "custom_calculation": cint(custom_calculation),
    }


def _project_has_route_table_field() -> bool:
    return frappe.get_meta("Project").has_field(PROJECT_ROUTE_TABLE_FIELD)


def _get_project_transport_route_names(project: str) -> list[str]:
    project = (project or "").strip()
    if not project or not frappe.db.exists("Project", project) or not _project_has_route_table_field():
        return []

    project_doc = frappe.get_doc("Project", project)
    names: list[str] = []
    for row in project_doc.get(PROJECT_ROUTE_TABLE_FIELD) or []:
        transport_route = (row.transport_route or "").strip()
        if transport_route:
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
        fields=["name", "route_name", "activity", "loading", "off_loading", "route_type"],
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

    custom_calculation = False
    if frappe.get_meta("Project").has_field("custom_custom_calculation"):
        custom_calculation = bool(cint(frappe.db.get_value("Project", project, "custom_custom_calculation")))

    return _project_route_payload(row, transport_route, custom_calculation=custom_calculation)


@frappe.whitelist()
def get_operation_template_route_details(
    operation_template: str,
    project: str = "",
    custom_booking_project: str = ""
):
    operation_template = (operation_template or "").strip()
    selected_project = (custom_booking_project or project or "").strip()

    if not operation_template:
        return []

    if not frappe.db.exists("Operation Template", operation_template):
        frappe.throw(_("Operation Template {0} was not found.").format(operation_template))

    template_doc = frappe.get_doc("Operation Template", operation_template)
    routes_data = []

    # Check project-level custom calculation flag
    custom_calculation = False
    if selected_project and frappe.get_meta("Project").has_field("custom_custom_calculation"):
        custom_calculation = bool(cint(frappe.db.get_value("Project", selected_project, "custom_custom_calculation")))

    for row in template_doc.get("routes") or []:
        route_master = (row.route_name or "").strip()
        if not route_master:
            continue

        route_payload = None

        # Priority 1: Fetch rates from Project's custom_fleeto_project_routes child table
        if selected_project:
            proj_row = _get_project_route_row_for_project(selected_project, route_master)
            if proj_row:
                route_payload = _project_route_payload(
                    proj_row, route_master, custom_calculation=custom_calculation
                )

        # Priority 2: Fallback to Transport Route Master if not mapped in Project
        if not route_payload and frappe.db.exists(TRANSPORT_ROUTE_DOCTYPE, route_master):
            master_doc = frappe.get_doc(TRANSPORT_ROUTE_DOCTYPE, route_master)

            km = flt(getattr(master_doc, "km", 0.0))
            fuel_average = flt(getattr(master_doc, "fuel_average", 0.0))
            diesel_price = flt(getattr(master_doc, "diesel_price", 0.0))
            amounts = _calculate_route_amounts(km, fuel_average, diesel_price)

            route_payload = {
                "transport_route": route_master,
                "route_name": getattr(master_doc, "route_name", "") or route_master,
                "activity": getattr(master_doc, "activity", "") or "",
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

        # Map to custom_route_details (Booking Route Details)
        routes_data.append({
            "project_route": route_master,
            "route_name": route_payload.get("route_name") or route_master,
            "activity": getattr(row, "activity", "") or route_payload.get("activity") or "",
            "loading": getattr(row, "loading", "") or route_payload.get("loading") or "",
            "off_loading": getattr(row, "off_loading", "") or route_payload.get("off_loading") or "",
            "route_type": getattr(row, "route_type", "") or route_payload.get("route_type") or "",
            "required_time": flt(route_payload.get("required_time")),
            "km": flt(route_payload.get("km")),
            "fuel_average": flt(route_payload.get("fuel_average")),
            "diesel_liters": flt(route_payload.get("diesel_liters")),
            "diesel_price": flt(route_payload.get("diesel_price")),
            "diesel_amount": flt(route_payload.get("diesel_amount")),
            "trip_amount": flt(route_payload.get("trip_amount")),
            "custom_calculation": route_payload.get("custom_calculation", 0),
        })

    return routes_data


@frappe.whitelist()
def get_booking_items(customer=None):
    items = frappe.get_all(
        "Item",
        filters={
            "custom_is_invoice_and_booking_item": 1,
            "disabled": 0
        },
        fields=["name", "item_name", "description", "stock_uom"]
    )
    return items

import frappe

@frappe.whitelist()
def get_waybill_progress_details(booking_number):
    if not booking_number:
        return []

    # 1. Fetch active Project Waybills with invoicing_status
    waybills = frappe.get_all(
        "Project Waybill",
        filters={
            "booking_number": booking_number,
            "docstatus": ["!=", 2]
        },
        fields=[
            "name",
            "status",
            "invoicing_status",
            "docstatus",
            "creation",
            "driver_name",
            "vehicle",
            "transporter",
            "container_qty"
        ],
        order_by="creation desc",
        ignore_permissions=True
    )

    if not waybills:
        return []

    waybill_names = [wb["name"] for wb in waybills]

    # 2. Fetch Route Details child table records
    route_details = frappe.get_all(
        "Route Details",
        filters={
            "parent": ["in", waybill_names],
            "parenttype": "Project Waybill"
        },
        fields=[
            "parent",
            "route_master",
            "route_name",
            "loading",
            "off_loading",
            "activity",
            "shipment_number",
            "km"
        ],
        order_by="idx asc",
        ignore_permissions=True
    )

    # 3. Fetch Waybill Container child table records
    containers = frappe.get_all(
        "Waybill Container",
        filters={
            "parent": ["in", waybill_names],
            "parenttype": "Project Waybill"
        },
        fields=["parent", "container_number", "container_type"],
        order_by="idx asc",
        ignore_permissions=True
    )

    # 4. Map children to Parent Waybills
    route_map = {}
    for r in route_details:
        parent = r.get("parent")
        if parent not in route_map:
            route_map[parent] = []
        route_map[parent].append(r)

    container_map = {}
    for c in containers:
        parent = c.get("parent")
        if parent not in container_map:
            container_map[parent] = []
        container_map[parent].append({
            "number": c.get("container_number") or "-",
            "type": c.get("container_type") or ""
        })

    for wb in waybills:
        wb["routes"] = route_map.get(wb["name"], [])
        wb["containers"] = container_map.get(wb["name"], [])

    return waybills

@frappe.whitelist()
def flag_submitted_child_records(docname, doctype):
    """
    Standalone function without 'self'.
    Fetches the doc, flags existing child rows, and saves the flag in the database.
    """
    if not docname or not doctype:
        frappe.throw(_("Missing required parameters: docname and doctype"))

    doc = frappe.get_doc(doctype, docname)

    if doc.docstatus != 1:
        frappe.throw(_("This action is only allowed on submitted documents."))

    tables = ['custom_containers', 'custom_route_details']

    for table_name in tables:
        child_rows = doc.get(table_name) or []
        for row in child_rows:
            if not row.is_submitted_record:
                # Update DB directly for submitted child records
                frappe.db.set_value(row.doctype, row.name, "is_submitted_record", 1)

    frappe.db.commit()
    return True

@frappe.whitelist()
def unflag_submitted_child_records(docname, doctype):
    if not docname or not doctype:
        frappe.throw(_("Missing required parameters: docname and doctype"))

    doc = frappe.get_doc(doctype, docname)

    if doc.docstatus != 1:
        frappe.throw(_("This action is only allowed on submitted documents."))

    tables = ['custom_containers', 'custom_route_details']

    for table_name in tables:
        child_rows = doc.get(table_name) or []
        for row in child_rows:
            if row.is_submitted_record:
                frappe.db.set_value(row.doctype, row.name, "is_submitted_record", 0, update_modified=False)

    # Touch parent modified timestamp so frm.reload_doc() detects the change
    frappe.db.set_value(doctype, docname, "modified", frappe.utils.now())
    frappe.db.commit()
    return True