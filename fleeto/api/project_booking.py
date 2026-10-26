import frappe
from frappe import _
from frappe.utils import cint, flt

PROJECT_ROUTE_TABLE_FIELD = "custom_fleeto_project_routes"
TRANSPORT_ROUTE_DOCTYPE = "Transport Route"
TARGET_PROJECTS = ["PROJ-0007", "PROJ-0006"]
EXCLUDED_PROJECTS_FOR_DUPLICATE = []
# Weight limits mapped by operation type and container type (in metric tons)
CONTAINER_WEIGHT_LIMITS_TONS = {
    "Full Container": {
        "40DC": 29,
        "40HC": 29,
        "20DC": 15,
        "20HC": 15,
    },
    "Empty Container": {
        "40DC": 6,
        "40HC": 6,
        "20DC": 3,
        "20HC": 3,
    },
}


# def validate_sales_order_routes(doc, method=None):
#     # --- 1. Route Validation & Status Update ---
#     routes = doc.get("custom_route_details") or []
#     doc.custom_total_routes = len(routes)

#     completed_routes = doc.custom_completed_routes or 0
#     doc.custom_completed_routes = completed_routes

#     if completed_routes == 0:
#         doc.custom_document_status = "Pending"
#     elif completed_routes < doc.custom_total_routes:
#         doc.custom_document_status = "Work In Progress"
#     else:
#         doc.custom_document_status = "Delivered"

#     # --- 2. Populate unique_name in custom_material_details ---
#     materials = doc.get("custom_material_details") or []
#     parent_prefix = doc.name or "NEW"

#     for row in materials:
#         customer = (row.customer_name or "NA").strip().replace(" ", "-")
#         material = (row.material or "NA").strip().replace(" ", "-")
#         row.unique_name = f"{parent_prefix}-{customer}-{material}-{row.idx}"

#     # --- 3. Container Weight Validation (DC & HC for Full and Empty) ---
#     current_project = doc.get("custom_booking_project")
#     operation_type = doc.get("custom_operation_type")

#     if current_project in TARGET_PROJECTS and operation_type in CONTAINER_WEIGHT_LIMITS_TONS:
#         type_limits = CONTAINER_WEIGHT_LIMITS_TONS[operation_type]

#         for row in doc.get("custom_containers") or []:
#             ctype = row.get("container_type")
#             weight = row.get("container_weight") or 0

#             if ctype in type_limits:
#                 max_tons = type_limits[ctype]
#                 print(max_tons)
#                 max_kg = max_tons * 1000
#                 row.container_weight = max_kg
#                 print("set")

#     if current_project in EXCLUDED_PROJECTS_FOR_DUPLICATE:
#         return

#     # Check required fields
#     if not doc.custom_order_number_or_cro_number or not doc.custom_operation_type or not current_project:
#         return

#     duplicate_filters = {
#         "name": ["!=", doc.name],
#         "docstatus": ["!=", 2],
#         "custom_booking_project": current_project,
#         "custom_order_number_or_cro_number": doc.custom_order_number_or_cro_number,
#         "custom_operation_type": doc.custom_operation_type,
#     }

#     duplicate_order = frappe.db.exists("Sales Order", duplicate_filters)

#     if duplicate_order:
#         frappe.throw(
#             _(
#                 "A Project Booking ({0}) already exists for Project <b>{1}</b> with CRO/Order Number <b>{2}</b> and Operation Type <b>{3}</b>."
#             ).format(
#                 duplicate_order,
#                 current_project,
#                 doc.custom_order_number_or_cro_number,
#                 doc.custom_operation_type,
#             ),
#             title=_("Duplicate Booking Entry"),
#         )


# def validate_sales_order_routes(doc, method=None):
#     # --- 1. Route Validation & Status Update ---
#     routes = doc.get("custom_route_details") or []
#     doc.custom_total_routes = len(routes)

#     # Populate loading from first route and offloading from last route
#     if routes:
#         first_route = routes[0]
#         last_route = routes[-1]
#         doc.custom_loading = (first_route.get("loading") or "").strip()
#         doc.custom_off_loading = (last_route.get("off_loading") or "").strip()
#     else:
#         doc.custom_loading = None
#         doc.custom_off_loading = None

#     completed_routes = doc.custom_completed_routes or 0
#     doc.custom_completed_routes = completed_routes

#     if completed_routes == 0:
#         doc.custom_document_status = "Pending"
#     elif completed_routes < doc.custom_total_routes:
#         doc.custom_document_status = "Work In Progress"
#     else:
#         doc.custom_document_status = "Delivered"

#     # --- 2. Populate unique_name in custom_material_details ---
#     materials = doc.get("custom_material_details") or []
#     parent_prefix = doc.name or "NEW"

#     for row in materials:
#         customer = (row.customer_name or "NA").strip().replace(" ", "-")
#         material = (row.material or "NA").strip().replace(" ", "-")
#         row.unique_name = f"{parent_prefix}-{customer}-{material}-{row.idx}"

#     # --- 3. Container Weight Validation (DC & HC for Full and Empty) ---
#     current_project = doc.get("custom_booking_project")
#     operation_type = doc.get("custom_operation_type")

#     if current_project in TARGET_PROJECTS and operation_type in CONTAINER_WEIGHT_LIMITS_TONS:
#         type_limits = CONTAINER_WEIGHT_LIMITS_TONS[operation_type]

#         for row in doc.get("custom_containers") or []:
#             ctype = row.get("container_type")
#             weight = row.get("container_weight") or 0

#             if ctype in type_limits:
#                 max_tons = type_limits[ctype]
#                 max_kg = max_tons * 1000
#                 row.container_weight = max_kg

#     # --- 4. Duplicate Booking Check ---
#     if current_project in EXCLUDED_PROJECTS_FOR_DUPLICATE:
#         return

#     # Check required fields
#     if not doc.custom_order_number_or_cro_number or not doc.custom_operation_type or not current_project:
#         return

#     duplicate_filters = {
#         "name": ["!=", doc.name],
#         "docstatus": ["!=", 2],
#         "custom_booking_project": current_project,
#         "custom_order_number_or_cro_number": doc.custom_order_number_or_cro_number,
#         "custom_operation_type": doc.custom_operation_type,
#     }

#     duplicate_order = frappe.db.exists("Sales Order", duplicate_filters)

#     if duplicate_order:
#         frappe.throw(
#             _(
#                 "A Project Booking ({0}) already exists for Project <b>{1}</b> with CRO/Order Number <b>{2}</b> and Operation Type <b>{3}</b>."
#             ).format(
#                 duplicate_order,
#                 current_project,
#                 doc.custom_order_number_or_cro_number,
#                 doc.custom_operation_type,
#             ),
#             title=_("Duplicate Booking Entry"),
#         )



# def validate_sales_order_routes(doc, method=None):
#     # --- 1. Route Validation & Status Update ---
#     routes = doc.get("custom_route_details") or []
#     doc.custom_total_routes = len(routes)

#     # Populate loading from first route and offloading from last route
#     if routes:
#         first_route = routes[0]
#         last_route = routes[-1]
#         doc.custom_loading = (first_route.get("loading") or "").strip()
#         doc.custom_off_loading = (last_route.get("off_loading") or "").strip()
#     else:
#         doc.custom_loading = None
#         doc.custom_off_loading = None

#     completed_routes = doc.custom_completed_routes or 0
#     doc.custom_completed_routes = completed_routes

#     if completed_routes == 0:
#         doc.custom_document_status = "Pending"
#     elif completed_routes < doc.custom_total_routes:
#         doc.custom_document_status = "Work In Progress"
#     else:
#         doc.custom_document_status = "Delivered"

#     # --- 2. Populate unique_name in custom_material_details ---
#     materials = doc.get("custom_material_details") or []
#     parent_prefix = doc.name or "NEW"

#     for row in materials:
#         customer = (row.customer_name or "NA").strip().replace(" ", "-")
#         material = (row.material or "NA").strip().replace(" ", "-")
#         row.unique_name = f"{parent_prefix}-{customer}-{material}-{row.idx}"

#     # --- 3. Container Weight Validation (DC & HC for Full and Empty) ---
#     current_project = doc.get("custom_booking_project")
#     operation_type = doc.get("custom_operation_type")

#     if current_project in TARGET_PROJECTS and operation_type in CONTAINER_WEIGHT_LIMITS_TONS:
#         type_limits = CONTAINER_WEIGHT_LIMITS_TONS[operation_type]

#         for row in doc.get("custom_containers") or []:
#             ctype = row.get("container_type")
#             weight = row.get("container_weight") or 0

#             if ctype in type_limits:
#                 max_tons = type_limits[ctype]
#                 max_kg = max_tons * 1000
#                 row.container_weight = max_kg

#     # --- 4. Duplicate Booking Check ---
#     # Read the checkbox from the Single DocType "Fleeto Settings"
#     if not frappe.db.get_single_value("Fleeto Settings", "project_booking_duplicate_entry"):
#         return

#     if current_project in EXCLUDED_PROJECTS_FOR_DUPLICATE:
#         return

#     # Check required fields
#     cro_number = (doc.custom_order_number_or_cro_number or "").strip()
#     if not cro_number or not doc.custom_operation_type or not current_project:
#         return

#     # Skip duplicate validation if CRO/Order number contains only alphabets
#     if cro_number.isalpha():
#         return

#     duplicate_filters = {
#         "name": ["!=", doc.name],
#         "docstatus": ["!=", 2],
#         "custom_booking_project": current_project,
#         "custom_order_number_or_cro_number": doc.custom_order_number_or_cro_number,
#         "custom_operation_type": doc.custom_operation_type,
#     }

#     duplicate_order = frappe.db.exists("Sales Order", duplicate_filters)

#     if duplicate_order:
#         frappe.throw(
#             _(
#                 "A Project Booking ({0}) already exists for Project <b>{1}</b> with CRO/Order Number <b>{2}</b> and Operation Type <b>{3}</b>."
#             ).format(
#                 duplicate_order,
#                 current_project,
#                 doc.custom_order_number_or_cro_number,
#                 doc.custom_operation_type,
#             ),
#             title=_("Duplicate Booking Entry"),
#         )

def validate_sales_order_routes(doc, method=None):
    # --- 1. Route Validation & Status Update ---
    routes = doc.get("custom_route_details") or []
    doc.custom_total_routes = len(routes)

    # Populate loading from first route and offloading from last route
    if routes:
        first_route = routes[0]
        last_route = routes[-1]
        doc.custom_loading = (first_route.get("loading") or "").strip()
        doc.custom_off_loading = (last_route.get("off_loading") or "").strip()
    else:
        doc.custom_loading = None
        doc.custom_off_loading = None

    completed_routes = doc.custom_completed_routes or 0
    doc.custom_completed_routes = completed_routes

    if completed_routes == 0:
        doc.custom_document_status = "Pending"
    elif completed_routes < doc.custom_total_routes:
        doc.custom_document_status = "Work In Progress"
    else:
        doc.custom_document_status = "Delivered"

    # --- 2. Populate unique_name in custom_material_details ---
    materials = doc.get("custom_material_details") or []
    parent_prefix = doc.name or "NEW"

    for row in materials:
        customer = (row.customer_name or "NA").strip().replace(" ", "-")
        material = (row.material or "NA").strip().replace(" ", "-")
        row.unique_name = f"{parent_prefix}-{customer}-{material}-{row.idx}"

    # --- 3. Container Weight Validation & Quantity Update ---
    containers = doc.get("custom_containers") or []
    doc.custom_container_qty = len(containers)

    current_project = doc.get("custom_booking_project")
    operation_type = doc.get("custom_operation_type")

    if current_project in TARGET_PROJECTS and operation_type in CONTAINER_WEIGHT_LIMITS_TONS:
        type_limits = CONTAINER_WEIGHT_LIMITS_TONS[operation_type]

        for row in containers:
            ctype = row.get("container_type")
            weight = row.get("container_weight") or 0

            if ctype in type_limits:
                max_tons = type_limits[ctype]
                max_kg = max_tons * 1000
                row.container_weight = max_kg

    # --- 4. Duplicate Booking Check ---
    # Read the checkbox from the Single DocType "Fleeto Settings"
    if not frappe.db.get_single_value("Fleeto Settings", "project_booking_duplicate_entry"):
        return

    if current_project in EXCLUDED_PROJECTS_FOR_DUPLICATE:
        return

    # Check required fields
    cro_number = (doc.custom_order_number_or_cro_number or "").strip()
    if not cro_number or not doc.custom_operation_type or not current_project:
        return

    # Skip duplicate validation if CRO/Order number contains only alphabets
    if cro_number.isalpha():
        return

    duplicate_filters = {
        "name": ["!=", doc.name],
        "docstatus": ["!=", 2],
        "custom_booking_project": current_project,
        "custom_order_number_or_cro_number": doc.custom_order_number_or_cro_number,
        "custom_operation_type": doc.custom_operation_type,
    }

    duplicate_order = frappe.db.exists("Sales Order", duplicate_filters)

    if duplicate_order:
        frappe.throw(
            _(
                "A Project Booking ({0}) already exists for Project <b>{1}</b> with CRO/Order Number <b>{2}</b> and Operation Type <b>{3}</b>."
            ).format(
                duplicate_order,
                current_project,
                doc.custom_order_number_or_cro_number,
                doc.custom_operation_type,
            ),
            title=_("Duplicate Booking Entry"),
        )

# def populate_empty_material_unique_names(doc,method):
#     """Fills unique_name for custom_material_details rows after submit

#     only if the field is currently unset, blank, or whitespace.
#     """
#     materials = doc.get("custom_material_details") or []
#     parent_prefix = doc.name or "NEW"

#     for row in materials:
#         current_val = (
#             getattr(row, "unique_name", None) or row.get("unique_name") or ""
#         ).strip()

#         # Target only empty/unset rows
#         if not current_val:
#             customer = (
#                 getattr(row, "customer_name", None)
#                 or row.get("customer_name")
#                 or "NA"
#             ).strip().replace(" ", "-")

#             material = (
#                 getattr(row, "material", None)
#                 or row.get("material")
#                 or "NA"
#             ).strip().replace(" ", "-")

#             idx = getattr(row, "idx", None) or row.get("idx") or 1
#             generated_name = f"{parent_prefix}-{customer}-{material}-{idx}"

#             # 1. Update in-memory row
#             row.unique_name = generated_name

#             # 2. Persist directly to DB (bypasses submit lock)
#             row_doctype = getattr(row, "doctype", None) or row.get("doctype")
#             row_name = getattr(row, "name", None) or row.get("name")

#             if row_doctype and row_name:
#                 frappe.db.set_value(
#                     row_doctype,
#                     row_name,
#                     "unique_name",
#                     generated_name,
#                     update_modified=False,
#                 )

# def populate_empty_material_unique_names(doc, method=None):
#     """Fills unique_name for custom_material_details rows after submit

#     only if unset, and synchronizes custom_loading, custom_off_loading,
#     and custom_total_routes from custom_route_details directly to DB.
#     """
#     # --- 1. Sync Route Endpoints and Route Count to Parent Doc ---
#     routes = doc.get("custom_route_details") or []
#     parent_updates = {}

#     if routes:
#         first_route = routes[0]
#         last_route = routes[-1]

#         target_loading = (
#             getattr(first_route, "loading", None)
#             or first_route.get("loading")
#             or ""
#         ).strip()
#         target_off_loading = (
#             getattr(last_route, "off_loading", None)
#             or last_route.get("off_loading")
#             or ""
#         ).strip()
#         target_total_routes = len(routes)

#         current_loading = (
#             getattr(doc, "custom_loading", None)
#             or doc.get("custom_loading")
#             or ""
#         ).strip()
#         current_off_loading = (
#             getattr(doc, "custom_off_loading", None)
#             or doc.get("custom_off_loading")
#             or ""
#         ).strip()
#         current_total_routes = (
#             getattr(doc, "custom_total_routes", None)
#             or doc.get("custom_total_routes")
#             or 0
#         )

#         # Update whenever values differ (fixes stale offloading like AJMAN -> AQABA)
#         if current_loading != target_loading:
#             doc.custom_loading = target_loading
#             parent_updates["custom_loading"] = target_loading

#         if current_off_loading != target_off_loading:
#             doc.custom_off_loading = target_off_loading
#             parent_updates["custom_off_loading"] = target_off_loading

#         if current_total_routes != target_total_routes:
#             doc.custom_total_routes = target_total_routes
#             parent_updates["custom_total_routes"] = target_total_routes

#     else:
#         # Clear endpoints if all routes are removed
#         if doc.get("custom_loading"):
#             doc.custom_loading = None
#             parent_updates["custom_loading"] = None

#         if doc.get("custom_off_loading"):
#             doc.custom_off_loading = None
#             parent_updates["custom_off_loading"] = None

#         if doc.get("custom_total_routes") != 0:
#             doc.custom_total_routes = 0
#             parent_updates["custom_total_routes"] = 0

#     # Persist parent changes to DB (bypasses docstatus lock)
#     if parent_updates and doc.name:
#         frappe.db.set_value(
#             doc.doctype,
#             doc.name,
#             parent_updates,
#             update_modified=False,
#         )

#     # --- 2. Populate unique_name in custom_material_details ---
#     materials = doc.get("custom_material_details") or []
#     parent_prefix = doc.name or "NEW"

#     for row in materials:
#         current_val = (
#             getattr(row, "unique_name", None) or row.get("unique_name") or ""
#         ).strip()

#         # Target only empty/unset rows
#         if not current_val:
#             customer = (
#                 getattr(row, "customer_name", None)
#                 or row.get("customer_name")
#                 or "NA"
#             ).strip().replace(" ", "-")

#             material = (
#                 getattr(row, "material", None)
#                 or row.get("material")
#                 or "NA"
#             ).strip().replace(" ", "-")

#             idx = getattr(row, "idx", None) or row.get("idx") or 1
#             generated_name = f"{parent_prefix}-{customer}-{material}-{idx}"

#             # 1. Update in-memory row
#             row.unique_name = generated_name

#             # 2. Persist directly to DB (bypasses submit lock)
#             row_doctype = getattr(row, "doctype", None) or row.get("doctype")
#             row_name = getattr(row, "name", None) or row.get("name")

#             if row_doctype and row_name:
#                 frappe.db.set_value(
#                     row_doctype,
#                     row_name,
#                     "unique_name",
#                     generated_name,
#                     update_modified=False,
#                 )

def populate_empty_material_unique_names(doc, method=None):
    """Fills unique_name for custom_material_details rows after submit
    only if unset, and synchronizes custom_loading, custom_off_loading,
    custom_total_routes, and custom_container_qty directly to DB.
    """
    parent_updates = {}

    # --- 1. Sync Route Endpoints and Route Count to Parent Doc ---
    routes = doc.get("custom_route_details") or []

    if routes:
        first_route = routes[0]
        last_route = routes[-1]

        target_loading = (
            getattr(first_route, "loading", None)
            or first_route.get("loading")
            or ""
        ).strip()
        target_off_loading = (
            getattr(last_route, "off_loading", None)
            or last_route.get("off_loading")
            or ""
        ).strip()
        target_total_routes = len(routes)

        current_loading = (
            getattr(doc, "custom_loading", None)
            or doc.get("custom_loading")
            or ""
        ).strip()
        current_off_loading = (
            getattr(doc, "custom_off_loading", None)
            or doc.get("custom_off_loading")
            or ""
        ).strip()
        current_total_routes = (
            getattr(doc, "custom_total_routes", None)
            or doc.get("custom_total_routes")
            or 0
        )

        # Update whenever values differ (fixes stale offloading like AJMAN -> AQABA)
        if current_loading != target_loading:
            doc.custom_loading = target_loading
            parent_updates["custom_loading"] = target_loading

        if current_off_loading != target_off_loading:
            doc.custom_off_loading = target_off_loading
            parent_updates["custom_off_loading"] = target_off_loading

        if current_total_routes != target_total_routes:
            doc.custom_total_routes = target_total_routes
            parent_updates["custom_total_routes"] = target_total_routes

    else:
        # Clear endpoints if all routes are removed
        if doc.get("custom_loading"):
            doc.custom_loading = None
            parent_updates["custom_loading"] = None

        if doc.get("custom_off_loading"):
            doc.custom_off_loading = None
            parent_updates["custom_off_loading"] = None

        if doc.get("custom_total_routes") != 0:
            doc.custom_total_routes = 0
            parent_updates["custom_total_routes"] = 0

    # --- 2. Sync Container Quantity to Parent Doc ---
    containers = doc.get("custom_containers") or []
    target_container_qty = len(containers)
    current_container_qty = (
        getattr(doc, "custom_container_qty", None)
        or doc.get("custom_container_qty")
        or 0
    )

    if current_container_qty != target_container_qty:
        doc.custom_container_qty = target_container_qty
        parent_updates["custom_container_qty"] = target_container_qty

    # Persist parent changes to DB (bypasses docstatus lock)
    if parent_updates and doc.name:
        frappe.db.set_value(
            doc.doctype,
            doc.name,
            parent_updates,
            update_modified=False,
        )

    # --- 3. Populate unique_name in custom_material_details ---
    materials = doc.get("custom_material_details") or []
    parent_prefix = doc.name or "NEW"

    for row in materials:
        current_val = (
            getattr(row, "unique_name", None) or row.get("unique_name") or ""
        ).strip()

        # Target only empty/unset rows
        if not current_val:
            customer = (
                getattr(row, "customer_name", None)
                or row.get("customer_name")
                or "NA"
            ).strip().replace(" ", "-")

            material = (
                getattr(row, "material", None)
                or row.get("material")
                or "NA"
            ).strip().replace(" ", "-")

            idx = getattr(row, "idx", None) or row.get("idx") or 1
            generated_name = f"{parent_prefix}-{customer}-{material}-{idx}"

            # 1. Update in-memory row
            row.unique_name = generated_name

            # 2. Persist directly to DB (bypasses submit lock)
            row_doctype = getattr(row, "doctype", None) or row.get("doctype")
            row_name = getattr(row, "name", None) or row.get("name")

            if row_doctype and row_name:
                frappe.db.set_value(
                    row_doctype,
                    row_name,
                    "unique_name",
                    generated_name,
                    update_modified=False,
                )

    if doc.custom_plant:
    # Find all Project Waybills linked to this Sales Order (draft, submitted, etc.)
        waybills = frappe.get_all(
            "Project Waybill",
            filters={"booking_number": doc.name},
            pluck="name"
        )

        for waybill_name in waybills:
            # Directly updates the DB row without triggering document save validations
            frappe.db.set_value(
                "Project Waybill",
                waybill_name,
                "plant",
                doc.custom_plant,
                update_modified=True
            )
        

# def _calculate_route_amounts(km: float, fuel_average: float, diesel_price: float) -> dict:
#     km = flt(km)
#     fuel_average = flt(fuel_average)
#     diesel_price = flt(diesel_price)
#     diesel_liters = flt(km / fuel_average) if km and fuel_average else 0
#     diesel_amount = flt(flt(diesel_liters) * diesel_price, 2) if diesel_liters and diesel_price else 0
#     return {
#         "diesel_liters": diesel_liters,
#         "diesel_amount": diesel_amount,
#     }

def _calculate_route_amounts(km: float, fuel_average: float, diesel_price: float) -> dict:
    km = flt(km)
    fuel_average = flt(fuel_average)
    diesel_price = flt(diesel_price)

    diesel_liters = round(km / fuel_average, 2) if fuel_average > 0 else 0.0
    diesel_amount = round(diesel_liters * diesel_price, 2) if diesel_liters and diesel_price else 0.0

    return {
        "diesel_liters": flt(diesel_liters),
        "diesel_amount": flt(diesel_amount),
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

    tables = ['custom_containers', 'custom_route_details','custom_material_details']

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

    tables = ['custom_containers', 'custom_route_details','custom_material_details']

    for table_name in tables:
        child_rows = doc.get(table_name) or []
        for row in child_rows:
            if row.is_submitted_record:
                frappe.db.set_value(row.doctype, row.name, "is_submitted_record", 0, update_modified=False)

    # Touch parent modified timestamp so frm.reload_doc() detects the change
    frappe.db.set_value(doctype, docname, "modified", frappe.utils.now())
    frappe.db.commit()
    return True

import json

@frappe.whitelist()
def get_or_create_reverse_route(project_name, row_data):
    if isinstance(row_data, str):
        row_data = json.loads(row_data)

    raw_loading = (row_data.get("loading") or "").strip()
    raw_off_loading = (row_data.get("off_loading") or "").strip()

    if not raw_loading or not raw_off_loading:
        frappe.throw(_("Loading and Off Loading are required to process a RoundTrip."))

    reverse_loading = raw_off_loading
    reverse_off_loading = raw_loading

    # 1. Pull metrics from Project master if current row has 0 values
    km = flt(row_data.get("km"))
    fuel_average = flt(row_data.get("fuel_average")) or 2.7
    diesel_price = flt(row_data.get("diesel_price")) or 1.79
    trip_amount = flt(row_data.get("trip_amount"))
    required_time = flt(row_data.get("required_time"))
    revenue = flt(row_data.get("revenue"))
    lolo = flt(row_data.get("lolo"))

    if (not km or not trip_amount) and project_name:
        proj_leg = frappe.db.get_value(
            "Fleet Route",
            {
                "parent": project_name,
                "parentfield": "custom_fleeto_project_routes",
                "loading": raw_loading,
                "off_loading": raw_off_loading,
            },
            ["km", "fuel_average", "diesel_price", "trip_amount", "required_time", "revenue", "lolo"],
            as_dict=True,
        )
        if proj_leg:
            km = flt(proj_leg.km) or km
            fuel_average = flt(proj_leg.fuel_average) or fuel_average
            diesel_price = flt(proj_leg.diesel_price) or diesel_price
            trip_amount = flt(proj_leg.trip_amount) or trip_amount
            required_time = flt(proj_leg.required_time) or required_time
            revenue = flt(proj_leg.revenue) or revenue
            lolo = flt(proj_leg.lolo) or lolo

    diesel_liters = round(km / fuel_average, 2) if fuel_average else 0
    diesel_amount = round(diesel_liters * diesel_price, 2)

    # 2. Check or create Transport Route master
    suggested_route_name = f"{reverse_loading.upper()} / {reverse_off_loading.upper()}"
    existing_route = frappe.db.get_value(
        "Transport Route",
        {"loading": reverse_loading.upper(), "off_loading": reverse_off_loading.upper()},
        "name",
    )

    if not existing_route:
        if frappe.db.exists("Transport Route", suggested_route_name):
            existing_route = suggested_route_name
        else:
            new_tr = frappe.get_doc({
                "doctype": "Transport Route",
                "route_name": suggested_route_name,
                "loading": reverse_loading.upper(),
                "off_loading": reverse_off_loading.upper(),
                "route_type": "OneWay",
                "route_region": "Local",
                "activity": row_data.get("activity") or "Empty Collection",
            })
            new_tr.insert(ignore_permissions=True)
            existing_route = new_tr.name

    # 3. Sync to Project (custom_fleeto_project_routes) so waybill_route_query validates it
    if project_name and frappe.db.exists("Project", project_name):
        try:
            project = frappe.get_doc("Project", project_name)
            already_in_project = any(
                (r.loading or "").strip().upper() == reverse_loading.upper()
                and (r.off_loading or "").strip().upper() == reverse_off_loading.upper()
                for r in project.custom_fleeto_project_routes
            )
            if not already_in_project:
                project.append("custom_fleeto_project_routes", {
                    "transport_route": existing_route,
                    "route_name": existing_route,
                    "loading": reverse_loading,
                    "off_loading": reverse_off_loading,
                    "route_type": "OneWay",
                    "km": km,
                    "fuel_average": fuel_average,
                    "diesel_liters": diesel_liters,
                    "diesel_price": diesel_price,
                    "diesel_amount": diesel_amount,
                    "trip_amount": trip_amount,
                    "required_time": required_time,
                    "revenue": revenue,
                    "lolo": lolo,
                })
                project.save(ignore_permissions=True)
        except Exception as e:
            frappe.log_error(f"Error syncing to Project: {str(e)}")

    # Return with 'project_route' populated
    return {
        "status": "success",
        "row": {
            "project_route": existing_route,
            "transport_route": existing_route,
            "route_name": existing_route,
            "loading": reverse_loading,
            "off_loading": reverse_off_loading,
            "route_type": "OneWay",
            "km": km,
            "fuel_average": fuel_average,
            "diesel_liters": diesel_liters,
            "diesel_price": diesel_price,
            "diesel_amount": diesel_amount,
            "trip_amount": trip_amount,
            "required_time": required_time,
            "revenue": revenue,
            "lolo": lolo,
        },
    }


def flt(val):
    try:
        return float(val) if val is not None else 0.0
    except (ValueError, TypeError):
        return 0.0

@frappe.whitelist()
def search_sales_orders_for_cro(search_text="", exclude_name=None):
    conditions = ["so.docstatus != 2"]
    values = {}

    if exclude_name and not exclude_name.startswith("new-"):
        conditions.append("so.name != %(exclude_name)s")
        values["exclude_name"] = exclude_name

    if search_text:
        values["term"] = f"%{search_text.strip()}%"
        conditions.append("""(
            so.name LIKE %(term)s
            OR IFNULL(so.custom_order_number_or_cro_number, '') LIKE %(term)s
            OR IFNULL(so.custom_cro_number, '') LIKE %(term)s
            OR IFNULL(so.customer, '') LIKE %(term)s
            OR IFNULL(so.custom_operation_type, '') LIKE %(term)s
            OR IFNULL(bc.container_number, '') LIKE %(term)s
        )""")

    where_clause = " AND ".join(conditions)

    return frappe.db.sql(f"""
        SELECT 
            so.name,
            so.customer,
            so.custom_order_number_or_cro_number,
            so.custom_cro_number,
            so.custom_operation_type,
            GROUP_CONCAT(DISTINCT bc.container_number SEPARATOR ', ') AS container_numbers
        FROM `tabSales Order` so
        LEFT JOIN `tabBooking Container` bc 
            ON bc.parent = so.name 
            AND bc.parentfield = 'custom_containers'
            AND IFNULL(bc.container_number, '') != ''
        WHERE {where_clause}
        GROUP BY so.name
        ORDER BY so.creation DESC
        LIMIT 25
    """, values, as_dict=True)

@frappe.whitelist()
def get_previous_material_customer_names(doctype="Sales Order", txt=""):
    """
    Returns unique values from custom_material_customer_name matching search text.
    """
    filters = [
        ["custom_material_customer_name", "is", "set"],
        ["docstatus", "<", 2]
    ]
    if txt:
        filters.append(["custom_material_customer_name", "like", f"%{txt}%"])

    values = frappe.get_all(
        "Sales Order",
        filters=filters,
        fields=["distinct custom_material_customer_name as value"],
        order_by="creation desc",
        limit_page_length=20
    )

    return [row.value for row in values if row.value]