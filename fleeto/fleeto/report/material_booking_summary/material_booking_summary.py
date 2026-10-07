import frappe
from frappe import _
from frappe.utils import cint, flt

def execute(filters=None):
    filters = filters or {}
    columns = get_columns()
    data = get_data(filters)
    return columns, data

def get_columns():
    return [
        {"label": _("Sales Order"), "fieldname": "sales_order_display", "fieldtype": "Data", "width": 240},
        {"label": _("Booking Date"), "fieldname": "booking_date", "fieldtype": "Datetime", "width": 140},
        {"label": _("Project Name"), "fieldname": "project_name", "fieldtype": "Data", "width": 140},
        {"label": _("Yard"), "fieldname": "yard", "fieldtype": "Data", "width": 130},
        {"label": _("Operation Type"), "fieldname": "operation_type", "fieldtype": "Data", "width": 130},
        {"label": _("Order / CRO No"), "fieldname": "cro_or_order_no", "fieldtype": "Data", "width": 120},
        {"label": _("CRO No"), "fieldname": "cro_number", "fieldtype": "Data", "width": 110},
        {"label": _("Shipment No"), "fieldname": "shipment_number", "fieldtype": "Data", "width": 120},
        {"label": _("Delivery No"), "fieldname": "delivery_number", "fieldtype": "Data", "width": 120},
        {"label": _("Shipment Type"), "fieldname": "shipment_type", "fieldtype": "Data", "width": 120},
        {"label": _("Plant"), "fieldname": "plant", "fieldtype": "Data", "width": 110},

        # Permanent Non-Duplicated Counters for Material In
        {"label": _("Material In Est"), "fieldname": "in_est_qty", "fieldtype": "Int", "width": 150},
        {"label": _("Material In Completed"), "fieldname": "in_completed_qty", "fieldtype": "Int", "width": 150},
        {"label": _("Material In Balance"), "fieldname": "in_balance_qty", "fieldtype": "Int", "width": 150},
        {"label": _("Material In Status"), "fieldname": "in_status", "fieldtype": "Data", "width": 150},

        # Permanent Non-Duplicated Counters for Material Out
        {"label": _("Material Out Est"), "fieldname": "out_est_qty", "fieldtype": "Int", "width": 150},
        {"label": _("Material Out Completed"), "fieldname": "out_completed_qty", "fieldtype": "Int", "width": 150},
        {"label": _("Material Out Balance"), "fieldname": "out_balance_qty", "fieldtype": "Int", "width": 150},
        {"label": _("Material Out Status"), "fieldname": "out_status", "fieldtype": "Data", "width": 150},

        # Action column
        {"label": _("Action"), "fieldname": "action_btns", "fieldtype": "Data", "width": 200},

        # Material Details (Per unique_name row)
        {"label": _("Material"), "fieldname": "material", "fieldtype": "Data", "width": 110},
        {"label": _("Customer Name"), "fieldname": "material_customer_name", "fieldtype": "Data", "width": 130},
        {"label": _("Qty"), "fieldname": "qty", "fieldtype": "Float", "width": 90},
        {"label": _("Pallet Qty"), "fieldname": "pallet_qty", "fieldtype": "Float", "width": 90},

        # ================= MATERIAL IN DETAILS =================
        {"label": _("Waybill (In)"), "fieldname": "waybill_in", "fieldtype": "Data", "width": 180},
        {"label": _("Vehicle (In)"), "fieldname": "vehicle_in", "fieldtype": "Data", "width": 110},
        {"label": _("Driver (In)"), "fieldname": "driver_in", "fieldtype": "Data", "width": 180},
        {"label": _("Posting Date (In)"), "fieldname": "posting_date_in", "fieldtype": "Date", "width": 115},
        {"label": _("Posting Time (In)"), "fieldname": "posting_time_in", "fieldtype": "Time", "width": 105},
        {"label": _("Operation Activity (In)"), "fieldname": "operation_activity_in", "fieldtype": "Data", "width": 135},
        {"label": _("Route Activity (In)"), "fieldname": "route_activity_in", "fieldtype": "Data", "width": 125},
        {"label": _("Loading (In)"), "fieldname": "loading_in", "fieldtype": "Data", "width": 120},
        {"label": _("Offloading (In)"), "fieldname": "offloading_in", "fieldtype": "Data", "width": 120},

        # ================= MATERIAL OUT DETAILS =================
        {"label": _("Waybill (Out)"), "fieldname": "waybill_out", "fieldtype": "Data", "width": 180},
        {"label": _("Vehicle (Out)"), "fieldname": "vehicle_out", "fieldtype": "Data", "width": 110},
        {"label": _("Driver (Out)"), "fieldname": "driver_out", "fieldtype": "Data", "width": 180},
        {"label": _("Posting Date (Out)"), "fieldname": "posting_date_out", "fieldtype": "Date", "width": 115},
        {"label": _("Posting Time (Out)"), "fieldname": "posting_time_out", "fieldtype": "Time", "width": 105},
        {"label": _("Operation Activity (Out)"), "fieldname": "operation_activity_out", "fieldtype": "Data", "width": 135},
        {"label": _("Route Activity (Out)"), "fieldname": "route_activity_out", "fieldtype": "Data", "width": 125},
        {"label": _("Loading (Out)"), "fieldname": "loading_out", "fieldtype": "Data", "width": 120},
        {"label": _("Offloading (Out)"), "fieldname": "offloading_out", "fieldtype": "Data", "width": 120},

        # Shared Info
        {"label": _("Transporter"), "fieldname": "transporter", "fieldtype": "Data", "width": 130}
    ]

def get_data(filters):
    conditions = ["so.docstatus = 1"]
    values = {}

    if filters.get("project"):
        conditions.append("so.custom_booking_project = %(project)s")
        values["project"] = filters.get("project")

    if filters.get("sales_order"):
        conditions.append("so.name LIKE %(sales_order)s")
        values["sales_order"] = f"%{filters.get('sales_order')}%"
    if filters.get("project_name"):
        conditions.append("so.custom_project_name LIKE %(project_name)s")
        values["project_name"] = f"%{filters.get('project_name')}%"
    if filters.get("customer"):
        conditions.append("so.customer = %(customer)s")
        values["customer"] = filters.get("customer")
    if filters.get("from_date"):
        conditions.append("DATE(so.custom_booking_date) >= %(from_date)s")
        values["from_date"] = filters.get("from_date")
    if filters.get("to_date"):
        conditions.append("DATE(so.custom_booking_date) <= %(to_date)s")
        values["to_date"] = filters.get("to_date")

    if filters.get("custom_order_number_or_cro_number"):
        conditions.append("so.custom_order_number_or_cro_number LIKE %(custom_order_number_or_cro_number)s")
        values["custom_order_number_or_cro_number"] = f"%{filters.get('custom_order_number_or_cro_number')}%"

    if filters.get("custom_shipment_number"):
        conditions.append("so.custom_shipment_number LIKE %(custom_shipment_number)s")
        values["custom_shipment_number"] = f"%{filters.get('custom_shipment_number')}%"

    if filters.get("custom_delivery_number"):
        conditions.append("so.custom_delivery_number LIKE %(custom_delivery_number)s")
        values["custom_delivery_number"] = f"%{filters.get('custom_delivery_number')}%"

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    sales_orders = frappe.db.sql(f"""
        SELECT
            so.name,
            so.customer,
            so.customer_name,
            so.custom_booking_project,
            so.custom_project_name,
            so.transaction_date,
            so.delivery_date,
            so.custom_booking_date,
            so.status,
            so.custom_order_number_or_cro_number,
            so.custom_cro_number,
            so.custom_container_qty,
            so.custom_container_type,
            so.custom_weight,
            so.custom_truck_qty,
            so.custom_pallet_qty,
            so.custom_material,
            so.custom_trailer_type,
            so.custom_remarks,
            so.custom_shipping_line,
            so.custom_pol,
            so.custom_plant,
            so.custom_yard,
            so.custom_operation_type,
            so.custom_shipment_number,
            so.custom_delivery_number,
            so.custom_shipment_type
        FROM `tabSales Order` so
        {where_clause}
        ORDER BY so.custom_booking_date DESC, so.creation DESC
    """, values, as_dict=True)

    if not sales_orders:
        return []

    so_names = [so.name for so in sales_orders]

    materials = frappe.get_all(
        "Booking Material Details",
        filters={"parent": ["in", so_names], "parenttype": "Sales Order"},
        fields=["name", "parent", "material", "customer_name", "qty", "pallet_qty", "unique_name", "idx"],
        order_by="idx asc"
    )

    mat_map = {}
    for mat in materials:
        mat_map.setdefault(mat.parent, []).append(mat)

    waybills = frappe.db.sql("""
        SELECT 
            pwb.name,
            pwb.booking_number,
            pwb.material_movement,
            pwb.posting_date,
            pwb.posting_time,
            pwb.driver,
            pwb.driver_name,
            pwb.vehicle,
            pwb.transporter,
            pwb.trailer_type,
            pwb.weight,
            pwb.status,
            pwb.operation_type
        FROM `tabProject Waybill` pwb
        WHERE pwb.booking_number IN %(orders)s AND pwb.docstatus < 2
        ORDER BY pwb.posting_date ASC, pwb.posting_time ASC
    """, {"orders": so_names}, as_dict=True)

    pwb_names = [w.name for w in waybills]
    wb_dict = {w.name: w for w in waybills}

    in_wb_item_map = {}
    out_wb_item_map = {}
    direct_wb_item_map = {}

    if pwb_names:
        waybill_mats = frappe.get_all(
            "Waybill Material Details",
            filters={"parent": ["in", pwb_names], "parenttype": "Project Waybill"},
            fields=["parent", "material", "customer_name", "unique_name", "material_in", "material_out", "idx"]
        )

        for wm in waybill_mats:
            wb = wb_dict.get(wm.parent)
            if not wb:
                continue

            b_no = wb.booking_number
            u_key = (wm.unique_name or "").strip()
            wb_movement = (wb.material_movement or "").strip().lower()

            is_direct = (
                wb_movement == "direct" or 
                (cint(wm.material_in) == 1 and cint(wm.material_out) == 1)
            )
            is_in = is_direct or (cint(wm.material_in) == 1 and cint(wm.material_out) == 0) or ("in" in wb_movement and "out" not in wb_movement)
            is_out = is_direct or (cint(wm.material_out) == 1 and cint(wm.material_in) == 0) or ("out" in wb_movement and "in" not in wb_movement)

            # Strict indexing by unique_name only, or by unique_name + idx
            if u_key:
                if is_direct:
                    direct_wb_item_map[(b_no, u_key)] = wb
                elif is_in:
                    in_wb_item_map[(b_no, u_key)] = wb
                elif is_out:
                    out_wb_item_map[(b_no, u_key)] = wb
            else:
                # If unique_name missing, key by child row position idx
                fallback_idx_key = f"ROW-{cint(wm.idx)}"
                if is_direct:
                    direct_wb_item_map[(b_no, fallback_idx_key)] = wb
                elif is_in:
                    in_wb_item_map[(b_no, fallback_idx_key)] = wb
                elif is_out:
                    out_wb_item_map[(b_no, fallback_idx_key)] = wb

    routes_map = {}
    if pwb_names:
        routes = frappe.get_all(
            "Route Details",
            filters={"parent": ["in", pwb_names], "parenttype": "Project Waybill"},
            fields=["parent", "loading", "off_loading", "activity", "idx"],
            order_by="idx asc"
        )
        for r in routes:
            routes_map.setdefault(r.parent, []).append(r)

    data = []

    for so in sales_orders:
        so_mat_list = mat_map.get(so.name, [])
        total_materials = len(so_mat_list) if so_mat_list else cint(so.custom_truck_qty or 1)

        completed_in = 0
        completed_out = 0

        for idx, m in enumerate(so_mat_list):
            u_k = (m.unique_name or "").strip()
            row_k = u_k if u_k else f"ROW-{idx + 1}"

            is_dir = direct_wb_item_map.get((so.name, row_k))
            has_in = is_dir or in_wb_item_map.get((so.name, row_k))
            has_out = is_dir or out_wb_item_map.get((so.name, row_k))

            if has_in: completed_in += 1
            if has_out: completed_out += 1

        balance_in = max(total_materials - completed_in, 0)
        balance_out = max(total_materials - completed_out, 0)

        status_in = "Completed" if balance_in == 0 else "Pending"
        status_out = "Completed" if balance_out == 0 else "Pending"

        items = so_mat_list if so_mat_list else [{
            "material": so.custom_material or "",
            "customer_name": so.customer_name or so.customer or "",
            "qty": flt(so.custom_weight or 0),
            "pallet_qty": flt(so.custom_pallet_qty or 0),
            "unique_name": ""
        }]

        for idx, mat in enumerate(items):
            u_key = (mat.get("unique_name") or "").strip()
            # Strict row identifier: guarantees Row 1 and Row 2 never overlap
            row_key = u_key if u_key else f"ROW-{idx + 1}"

            is_first_material = (idx == 0)

            wb_direct = direct_wb_item_map.get((so.name, row_key))
            wb_in = in_wb_item_map.get((so.name, row_key))
            wb_out = out_wb_item_map.get((so.name, row_key))

            wb_in_active = wb_direct or wb_in
            wb_out_active = wb_direct or wb_out

            # ---------------- Inbound Details ----------------
            waybill_in_link = None
            vehicle_in_val = None
            driver_in_val = None
            posting_date_in = None
            posting_time_in = None
            op_act_in = None
            route_act_in = None
            loading_in = None
            offloading_in = None

            if wb_in_active:
                waybill_in_link = f"<a href='/app/project-waybill/{wb_in_active.name}' target='_blank'><b>{wb_in_active.name}</b></a>"
                vehicle_in_val = wb_in_active.vehicle
                driver_in_val = f"{wb_in_active.driver_name or wb_in_active.driver or '-'}"
                posting_date_in = wb_in_active.posting_date
                posting_time_in = wb_in_active.posting_time
                op_act_in = "Direct" if wb_direct else (wb_in_active.material_movement or "Material-In")

                r_list_in = routes_map.get(wb_in_active.name, [])
                if r_list_in:
                    loading_in = r_list_in[0].loading
                    offloading_in = r_list_in[0].off_loading
                    route_act_in = "Direct" if wb_direct else (r_list_in[0].activity or "Inbound")

            # ---------------- Outbound Details ----------------
            waybill_out_link = None
            vehicle_out_val = None
            driver_out_val = None
            posting_date_out = None
            posting_time_out = None
            op_act_out = None
            route_act_out = None
            loading_out = None
            offloading_out = None

            if wb_out_active:
                waybill_out_link = f"<a href='/app/project-waybill/{wb_out_active.name}' target='_blank'><b>{wb_out_active.name}</b></a>"
                vehicle_out_val = wb_out_active.vehicle
                driver_out_val = f"{wb_out_active.driver_name or wb_out_active.driver or '-'}"
                posting_date_out = wb_out_active.posting_date
                posting_time_out = wb_out_active.posting_time
                op_act_out = "Direct" if wb_direct else (wb_out_active.material_movement or "Material-Out")

                r_list_out = routes_map.get(wb_out_active.name, [])
                if r_list_out:
                    loading_out = r_list_out[0].loading
                    offloading_out = r_list_out[0].off_loading
                    route_act_out = "Direct" if wb_direct else (r_list_out[0].activity or "Outbound")

            transporter_val = (wb_in_active.transporter if wb_in_active else (wb_out_active.transporter if wb_out_active else None))

            # STRICT ACTION LOGIC: Row is ONLY done if this specific row actually has a valid waybill!
            has_in_done = (wb_in_active is not None and getattr(wb_in_active, "name", None) is not None)
            has_out_done = (wb_out_active is not None and getattr(wb_out_active, "name", None) is not None)

            ref_driver = (wb_in.driver if wb_in else "") or (wb_direct.driver if wb_direct else "")
            ref_driver_name = (wb_in.driver_name if wb_in else "") or (wb_direct.driver_name if wb_direct else "")
            ref_vehicle = (wb_in.vehicle if wb_in else "") or (wb_direct.vehicle if wb_direct else "")
            ref_transporter = (wb_in.transporter if wb_in else "") or (wb_direct.transporter if wb_direct else "")

            # If both are completed, show done status badge
            if has_in_done and has_out_done:
                if wb_direct:
                    st = wb_direct.status or "Completed"
                    dispatch_btn_html = f'<span class="badge badge-success" style="font-size:10.5px; padding:3px 7px;">Direct: {st}</span>'
                else:
                    st_in = wb_in.status if wb_in else "Done"
                    st_out = wb_out.status if wb_out else "Done"
                    dispatch_btn_html = f'<span class="badge badge-success" style="font-size:10px; padding:3px 6px;">In: {st_in} | Out: {st_out}</span>'
            elif has_in_done and not has_out_done:
                # Inbound is done, Outbound is pending
                dispatch_btn_html = f"""
                    <button class="btn btn-xs btn-primary dispatch-booking-btn" 
                        data-order="{so.name}" 
                        data-movement="Material-Out" 
                        data-unique-name="{frappe.utils.escape_html(u_key)}"
                        data-has-any-waybill="1"
                        data-in-driver="{frappe.utils.escape_html(ref_driver)}"
                        data-in-driver-name="{frappe.utils.escape_html(ref_driver_name)}"
                        data-in-vehicle="{frappe.utils.escape_html(ref_vehicle)}"
                        data-in-transporter="{frappe.utils.escape_html(ref_transporter)}"
                        style="font-weight:600; font-size:11px; padding: 2px 8px;">
                        <i class="fa fa-plus"></i> {_("Create Outbound")}
                    </button>
                """
            else:
                # Inbound is pending (Neither is done): ALWAYS show Create Waybill
                dispatch_btn_html = f"""
                    <button class="btn btn-xs btn-default dispatch-booking-btn" 
                        data-order="{so.name}" 
                        data-movement="Material-In" 
                        data-unique-name="{frappe.utils.escape_html(u_key)}"
                        data-has-any-waybill="0"
                        data-in-driver=""
                        data-in-driver-name=""
                        data-in-vehicle=""
                        data-in-transporter=""
                        style="font-weight:600; font-size:11px; padding: 2px 8px;">
                        <i class="fa fa-plus text-primary"></i> {_("Create Waybill")}
                    </button>
                """

            # View Button placed strictly before Sales Order on first row
            sales_order_col_html = ""
            if is_first_material:
                sales_order_col_html = f"""
                    <div style="display: flex; align-items: center; gap: 5px;">
                        <button class="btn btn-xs btn-info btn-view-dashboard-row" 
                            data-order="{so.name}" 
                            title="{_('View In Dashboard')}"
                            style="padding: 1px 6px; font-size: 10px; font-weight: 700; border-radius: 3px;">
                            <i class="fa fa-eye"></i> {_("View")}
                        </button>
                        <a href="/app/sales-order/{so.name}" target="_blank" style="font-weight: 700; color: #1e293b;">{so.name}</a>
                    </div>
                """

            row = {
                "_parent_so": so.name,
                "sales_order": so.name if is_first_material else "",
                "sales_order_display": sales_order_col_html,
                "booking_date": so.custom_booking_date if is_first_material else None,
                "project_name": (so.custom_project_name or "-") if is_first_material else "",
                "yard": (so.custom_yard or "-") if is_first_material else "",
                "operation_type": (so.custom_operation_type or "-") if is_first_material else "",
                "cro_or_order_no": (so.custom_order_number_or_cro_number or "-") if is_first_material else "",
                "cro_number": (so.custom_cro_number or "-") if is_first_material else "",
                "shipment_number": (so.custom_shipment_number or "-") if is_first_material else "",
                "delivery_number": (so.custom_delivery_number or "-") if is_first_material else "",
                "shipment_type": (so.custom_shipment_type or "-") if is_first_material else "",
                "plant": (so.custom_plant or "-") if is_first_material else "",

                "in_est_qty": total_materials if is_first_material else None,
                "in_completed_qty": completed_in if is_first_material else None,
                "in_balance_qty": balance_in if is_first_material else None,
                "in_status": status_in if is_first_material else "",

                "out_est_qty": total_materials if is_first_material else None,
                "out_completed_qty": completed_out if is_first_material else None,
                "out_balance_qty": balance_out if is_first_material else None,
                "out_status": status_out if is_first_material else "",

                "action_btns": dispatch_btn_html,

                "material": mat.get("material"),
                "material_customer_name": mat.get("customer_name"),
                "qty": mat.get("qty"),
                "pallet_qty": mat.get("pallet_qty"),
                "unique_name": u_key,

                # Inbound Details
                "waybill_in": waybill_in_link,
                "vehicle_in": vehicle_in_val,
                "driver_in": driver_in_val,
                "posting_date_in": posting_date_in,
                "posting_time_in": posting_time_in,
                "operation_activity_in": op_act_in,
                "route_activity_in": route_act_in,
                "loading_in": loading_in,
                "offloading_in": offloading_in,

                # Outbound Details
                "waybill_out": waybill_out_link,
                "vehicle_out": vehicle_out_val,
                "driver_out": driver_out_val,
                "posting_date_out": posting_date_out,
                "posting_time_out": posting_time_out,
                "operation_activity_out": op_act_out,
                "route_activity_out": route_act_out,
                "loading_out": loading_out,
                "offloading_out": offloading_out,

                "transporter": transporter_val
            }

            data.append(row)

    return data