# import io
# import re
# import openpyxl
# from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
# from openpyxl.utils import get_column_letter

# import frappe
# from frappe import _
# from frappe.utils import cint, flt, nowdate


# def execute(filters=None):
#     filters = filters or {}
#     columns = get_columns()
#     data = get_data(filters)
#     return columns, data

# def get_columns():
#     return [
#         {"label": _("Sales Order"), "fieldname": "sales_order_display", "fieldtype": "Data", "width": 240},
#         {"label": _("Booking Date"), "fieldname": "booking_date", "fieldtype": "Datetime", "width": 140},
#         {"label": _("Project Name"), "fieldname": "project_name", "fieldtype": "Data", "width": 140},
#         {"label": _("Yard"), "fieldname": "yard", "fieldtype": "Data", "width": 130},
#         {"label": _("Operation Type"), "fieldname": "operation_type", "fieldtype": "Data", "width": 130},
#         {"label": _("Order / CRO No"), "fieldname": "cro_or_order_no", "fieldtype": "Data", "width": 120},
#         {"label": _("CRO No"), "fieldname": "cro_number", "fieldtype": "Data", "width": 110},
#         {"label": _("Shipment No"), "fieldname": "shipment_number", "fieldtype": "Data", "width": 120},
#         {"label": _("Sales Order No"), "fieldname": "delivery_number", "fieldtype": "Data", "width": 120},
#         {"label": _("Shipment Type"), "fieldname": "shipment_type", "fieldtype": "Data", "width": 120},
#         {"label": _("Plant"), "fieldname": "plant", "fieldtype": "Data", "width": 110},

#         # Permanent Non-Duplicated Counters for Material In
#         {"label": _("Material In Est"), "fieldname": "in_est_qty", "fieldtype": "Int", "width": 150},
#         {"label": _("Material In Completed"), "fieldname": "in_completed_qty", "fieldtype": "Int", "width": 150},
#         {"label": _("Material In Balance"), "fieldname": "in_balance_qty", "fieldtype": "Int", "width": 150},
#         {"label": _("Material In Status"), "fieldname": "in_status", "fieldtype": "Data", "width": 150},

#         # Permanent Non-Duplicated Counters for Material Out
#         {"label": _("Material Out Est"), "fieldname": "out_est_qty", "fieldtype": "Int", "width": 150},
#         {"label": _("Material Out Completed"), "fieldname": "out_completed_qty", "fieldtype": "Int", "width": 150},
#         {"label": _("Material Out Balance"), "fieldname": "out_balance_qty", "fieldtype": "Int", "width": 150},
#         {"label": _("Material Out Status"), "fieldname": "out_status", "fieldtype": "Data", "width": 150},

#         # Action column
#         {"label": _("Action"), "fieldname": "action_btns", "fieldtype": "Data", "width": 200},

#         # Material Details
#         {"label": _("Material"), "fieldname": "material", "fieldtype": "Data", "width": 110},
#         {"label": _("Customer Name"), "fieldname": "material_customer_name", "fieldtype": "Data", "width": 130},
#         {"label": _("Qty"), "fieldname": "qty", "fieldtype": "Float", "width": 90},
#         {"label": _("Pallet Qty"), "fieldname": "pallet_qty", "fieldtype": "Float", "width": 90},

#         {"label": _("Truck Qty"), "fieldname": "custom_truck_qty", "fieldtype": "Float", "width": 90},

#         # ================= MATERIAL IN DETAILS =================
#         {"label": _("Operation Activity (In)"), "fieldname": "operation_activity_in", "fieldtype": "Data", "width": 135},
#         {"label": _("Route Activity (In)"), "fieldname": "route_activity_in", "fieldtype": "Data", "width": 125},
#         {"label": _("Waybill (In)"), "fieldname": "waybill_in", "fieldtype": "Data", "width": 180},
#         {"label": _("Posting Date (In)"), "fieldname": "posting_date_in", "fieldtype": "Date", "width": 115},
#         {"label": _("Posting Time (In)"), "fieldname": "posting_time_in", "fieldtype": "Time", "width": 105},
#         {"label": _("Loading (In)"), "fieldname": "loading_in", "fieldtype": "Data", "width": 120},
#         {"label": _("Offloading (In)"), "fieldname": "offloading_in", "fieldtype": "Data", "width": 120},
#         {"label": _("Vehicle (In)"), "fieldname": "vehicle_in", "fieldtype": "Data", "width": 110},
#         {"label": _("Driver (In)"), "fieldname": "driver_in", "fieldtype": "Data", "width": 180},
#         {"label": _("Driver Iqama (In)"), "fieldname": "driver_iqama_in", "fieldtype": "Data", "width": 140},
#         {"label": _("Driver Phone (In)"), "fieldname": "driver_phone_in", "fieldtype": "Data", "width": 140},
#         {"label": _("Transporter (In)"), "fieldname": "transporter_in", "fieldtype": "Data", "width": 140},
        
#         # ================= MATERIAL OUT DETAILS =================
#         {"label": _("Operation Activity (Out)"), "fieldname": "operation_activity_out", "fieldtype": "Data", "width": 135},
#         {"label": _("Route Activity (Out)"), "fieldname": "route_activity_out", "fieldtype": "Data", "width": 125},
#         {"label": _("Waybill (Out)"), "fieldname": "waybill_out", "fieldtype": "Data", "width": 180},
#         {"label": _("Posting Date (Out)"), "fieldname": "posting_date_out", "fieldtype": "Date", "width": 115},
#         {"label": _("Posting Time (Out)"), "fieldname": "posting_time_out", "fieldtype": "Time", "width": 105},
#         {"label": _("Loading (Out)"), "fieldname": "loading_out", "fieldtype": "Data", "width": 120},
#         {"label": _("Offloading (Out)"), "fieldname": "offloading_out", "fieldtype": "Data", "width": 120},
#         {"label": _("Vehicle (Out)"), "fieldname": "vehicle_out", "fieldtype": "Data", "width": 110},
#         {"label": _("Driver (Out)"), "fieldname": "driver_out", "fieldtype": "Data", "width": 180},
#         {"label": _("Driver Iqama (Out)"), "fieldname": "driver_iqama_out", "fieldtype": "Data", "width": 140},
#         {"label": _("Driver Phone (Out)"), "fieldname": "driver_phone_out", "fieldtype": "Data", "width": 140},
#         {"label": _("Transporter (Out)"), "fieldname": "transporter_out", "fieldtype": "Data", "width": 140}, 
#     ]


# def get_data(filters):
#     conditions = ["so.docstatus = 1"]
#     values = {}

#     if filters.get("project"):
#         conditions.append("so.custom_booking_project = %(project)s")
#         values["project"] = filters.get("project")

#     if filters.get("sales_order"):
#         conditions.append("so.name LIKE %(sales_order)s")
#         values["sales_order"] = f"%{filters.get('sales_order')}%"
#     if filters.get("project_name"):
#         conditions.append("so.custom_project_name LIKE %(project_name)s")
#         values["project_name"] = f"%{filters.get('project_name')}%"
#     if filters.get("customer"):
#         conditions.append("so.customer = %(customer)s")
#         values["customer"] = filters.get("customer")
#     if filters.get("from_date"):
#         conditions.append("DATE(so.custom_booking_date) >= %(from_date)s")
#         values["from_date"] = filters.get("from_date")
#     if filters.get("to_date"):
#         conditions.append("DATE(so.custom_booking_date) <= %(to_date)s")
#         values["to_date"] = filters.get("to_date")

#     if filters.get("custom_order_number_or_cro_number"):
#         conditions.append("so.custom_order_number_or_cro_number LIKE %(custom_order_number_or_cro_number)s")
#         values["custom_order_number_or_cro_number"] = f"%{filters.get('custom_order_number_or_cro_number')}%"

#     if filters.get("custom_shipment_number"):
#         conditions.append("so.custom_shipment_number LIKE %(custom_shipment_number)s")
#         values["custom_shipment_number"] = f"%{filters.get('custom_shipment_number')}%"

#     if filters.get("custom_delivery_number"):
#         conditions.append("so.custom_delivery_number LIKE %(custom_delivery_number)s")
#         values["custom_delivery_number"] = f"%{filters.get('custom_delivery_number')}%"

#     where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

#     sales_orders = frappe.db.sql(f"""
#         SELECT
#             so.name,
#             so.customer,
#             so.customer_name,
#             so.custom_booking_project,
#             so.custom_project_name,
#             so.transaction_date,
#             so.delivery_date,
#             so.custom_booking_date,
#             so.status,
#             so.custom_order_number_or_cro_number,
#             so.custom_cro_number,
#             so.custom_container_qty,
#             so.custom_container_type,
#             so.custom_weight,
#             so.custom_truck_qty,
#             so.custom_pallet_qty,
#             so.custom_material,
#             so.custom_trailer_type,
#             so.custom_remarks,
#             so.custom_shipping_line,
#             so.custom_pol,
#             so.custom_plant,
#             so.custom_yard,
#             so.custom_operation_type,
#             so.custom_shipment_number,
#             so.custom_delivery_number,
#             so.custom_shipment_type,
#             so.custom_truck_qty
#         FROM `tabSales Order` so
#         {where_clause}
#         ORDER BY so.custom_booking_date DESC, so.creation DESC
#     """, values, as_dict=True)

#     if not sales_orders:
#         return []

#     so_names = [so.name for so in sales_orders]

#     materials = frappe.get_all(
#         "Booking Material Details",
#         filters={"parent": ["in", so_names], "parenttype": "Sales Order"},
#         fields=["name", "parent", "material", "customer_name", "qty", "pallet_qty", "unique_name", "idx"],
#         order_by="idx asc"
#     )

#     mat_map = {}
#     for mat in materials:
#         mat_map.setdefault(mat.parent, []).append(mat)

#     waybills = frappe.db.sql("""
#         SELECT 
#             pwb.name,
#             pwb.booking_number,
#             pwb.material_movement,
#             pwb.posting_date,
#             pwb.posting_time,
#             pwb.driver,
#             pwb.driver_name,
#             pwb.vehicle,
#             pwb.transporter,
#             pwb.trailer_type,
#             pwb.weight,
#             pwb.status,
#             pwb.operation_type,
#             pwb.driver_iqama_number,
#             pwb.driver_phone_number
#         FROM `tabProject Waybill` pwb
#         WHERE pwb.booking_number IN %(orders)s AND pwb.docstatus < 2
#         ORDER BY pwb.posting_date ASC, pwb.posting_time ASC
#     """, {"orders": so_names}, as_dict=True)

#     pwb_names = [w.name for w in waybills]
#     wb_dict = {w.name: w for w in waybills}

#     driver_ids = list({w.driver for w in waybills if w.driver})
#     driver_meta_map = {}
#     if driver_ids:
#         driver_records = frappe.get_all(
#             "Driver",
#             filters={"name": ["in", driver_ids]},
#             fields=["name", "custom_iqama_number", "custom_primary_phone_number", "cell_number"]
#         )
#         for d in driver_records:
#             driver_meta_map[d.name] = {
#                 "iqama": d.get("custom_iqama_number") or "",
#                 "phone": d.get("custom_primary_phone_number") or d.get("cell_number") or ""
#             }

#     in_wb_item_map = {}
#     out_wb_item_map = {}
#     direct_wb_item_map = {}

#     if pwb_names:
#         waybill_mats = frappe.get_all(
#             "Waybill Material Details",
#             filters={"parent": ["in", pwb_names], "parenttype": "Project Waybill"},
#             fields=["parent", "material", "customer_name", "unique_name", "material_in", "material_out", "idx"]
#         )

#         for wm in waybill_mats:
#             wb = wb_dict.get(wm.parent)
#             if not wb:
#                 continue

#             b_no = wb.booking_number
#             u_key = (wm.unique_name or "").strip()
#             wb_movement = (wb.material_movement or "").strip().lower()

#             is_direct = (
#                 wb_movement == "direct" or 
#                 (cint(wm.material_in) == 1 and cint(wm.material_out) == 1)
#             )
#             is_in = is_direct or (cint(wm.material_in) == 1 and cint(wm.material_out) == 0) or ("in" in wb_movement and "out" not in wb_movement)
#             is_out = is_direct or (cint(wm.material_out) == 1 and cint(wm.material_in) == 0) or ("out" in wb_movement and "in" not in wb_movement)

#             if u_key:
#                 if is_direct:
#                     direct_wb_item_map[(b_no, u_key)] = wb
#                 elif is_in:
#                     in_wb_item_map[(b_no, u_key)] = wb
#                 elif is_out:
#                     out_wb_item_map[(b_no, u_key)] = wb
#             else:
#                 fallback_idx_key = f"ROW-{cint(wm.idx)}"
#                 if is_direct:
#                     direct_wb_item_map[(b_no, fallback_idx_key)] = wb
#                 elif is_in:
#                     in_wb_item_map[(b_no, fallback_idx_key)] = wb
#                 elif is_out:
#                     out_wb_item_map[(b_no, fallback_idx_key)] = wb

#     routes_map = {}
#     if pwb_names:
#         routes = frappe.get_all(
#             "Route Details",
#             filters={"parent": ["in", pwb_names], "parenttype": "Project Waybill"},
#             fields=["parent", "loading", "off_loading", "activity", "idx"],
#             order_by="idx asc"
#         )
#         for r in routes:
#             routes_map.setdefault(r.parent, []).append(r)

#     def resolve_driver_info(wb_obj):
#         if not wb_obj:
#             return "", ""
#         iqama = wb_obj.get("driver_iqama_number")
#         phone = wb_obj.get("driver_phone_number")
#         drv_id = wb_obj.get("driver")
        
#         fallback = driver_meta_map.get(drv_id, {})
#         if not iqama:
#             iqama = fallback.get("iqama", "")
#         if not phone:
#             phone = fallback.get("phone", "")
#         return iqama or "-", phone or "-"

#     data = []

#     for so in sales_orders:
#         so_mat_list = mat_map.get(so.name, [])
#         total_materials = len(so_mat_list) if so_mat_list else cint(so.custom_truck_qty or 1)

#         completed_in = 0
#         completed_out = 0

#         for idx, m in enumerate(so_mat_list):
#             u_k = (m.unique_name or "").strip()
#             row_k = u_k if u_k else f"ROW-{idx + 1}"

#             is_dir = direct_wb_item_map.get((so.name, row_k))
#             has_in = is_dir or in_wb_item_map.get((so.name, row_k))
#             has_out = is_dir or out_wb_item_map.get((so.name, row_k))

#             if has_in: completed_in += 1
#             if has_out: completed_out += 1

#         balance_in = max(total_materials - completed_in, 0)
#         balance_out = max(total_materials - completed_out, 0)

#         status_in = "Completed" if balance_in == 0 else "Pending"
#         status_out = "Completed" if balance_out == 0 else "Pending"

#         items = so_mat_list if so_mat_list else [{
#             "material": so.custom_material or "",
#             "customer_name": so.customer_name or so.customer or "",
#             "qty": flt(so.custom_weight or 0),
#             "pallet_qty": flt(so.custom_pallet_qty or 0),
#             "unique_name": ""
#         }]

#         for idx, mat in enumerate(items):
#             u_key = (mat.get("unique_name") or "").strip()
#             row_key = u_key if u_key else f"ROW-{idx + 1}"

#             is_first_material = (idx == 0)

#             wb_direct = direct_wb_item_map.get((so.name, row_key))
#             wb_in = in_wb_item_map.get((so.name, row_key))
#             wb_out = out_wb_item_map.get((so.name, row_key))

#             wb_in_active = wb_direct or wb_in
#             wb_out_active = wb_direct or wb_out

#             # ---------------- Inbound Details ----------------
#             waybill_in_link = None
#             waybill_in_clean = ""
#             transporter_in_val = None
#             vehicle_in_val = None
#             driver_in_val = None
#             driver_iqama_in_val = None
#             driver_phone_in_val = None
#             posting_date_in = None
#             posting_time_in = None
#             op_act_in = None
#             route_act_in = None
#             loading_in = None
#             offloading_in = None

#             if wb_in_active:
#                 waybill_in_clean = wb_in_active.name
#                 waybill_in_link = f"<a href='/app/project-waybill/{wb_in_active.name}' target='_blank'><b>{wb_in_active.name}</b></a>"
#                 transporter_in_val = wb_in_active.transporter or "-"
#                 vehicle_in_val = wb_in_active.vehicle
#                 driver_in_val = f"{wb_in_active.driver_name or wb_in_active.driver or '-'}"
#                 driver_iqama_in_val, driver_phone_in_val = resolve_driver_info(wb_in_active)
#                 posting_date_in = wb_in_active.posting_date
#                 posting_time_in = wb_in_active.posting_time
#                 op_act_in = "Direct" if wb_direct else (wb_in_active.material_movement or "Material-In")

#                 r_list_in = routes_map.get(wb_in_active.name, [])
#                 if r_list_in:
#                     loading_in = r_list_in[0].loading
#                     offloading_in = r_list_in[0].off_loading
#                     route_act_in = "Direct" if wb_direct else (r_list_in[0].activity or "Inbound")

#             # ---------------- Outbound Details ----------------
#             waybill_out_link = None
#             waybill_out_clean = ""
#             transporter_out_val = None
#             vehicle_out_val = None
#             driver_out_val = None
#             driver_iqama_out_val = None
#             driver_phone_out_val = None
#             posting_date_out = None
#             posting_time_out = None
#             op_act_out = None
#             route_act_out = None
#             loading_out = None
#             offloading_out = None

#             if wb_out_active:
#                 waybill_out_clean = wb_out_active.name
#                 waybill_out_link = f"<a href='/app/project-waybill/{wb_out_active.name}' target='_blank'><b>{wb_out_active.name}</b></a>"
#                 transporter_out_val = wb_out_active.transporter or "-"
#                 vehicle_out_val = wb_out_active.vehicle
#                 driver_out_val = f"{wb_out_active.driver_name or wb_out_active.driver or '-'}"
#                 driver_iqama_out_val, driver_phone_out_val = resolve_driver_info(wb_out_active)
#                 posting_date_out = wb_out_active.posting_date
#                 posting_time_out = wb_out_active.posting_time
#                 op_act_out = "Direct" if wb_direct else (wb_out_active.material_movement or "Material-Out")

#                 r_list_out = routes_map.get(wb_out_active.name, [])
#                 if r_list_out:
#                     loading_out = r_list_out[0].loading
#                     offloading_out = r_list_out[0].off_loading
#                     route_act_out = "Direct" if wb_direct else (r_list_out[0].activity or "Outbound")

#             has_in_done = (wb_in_active is not None and getattr(wb_in_active, "name", None) is not None)
#             has_out_done = (wb_out_active is not None and getattr(wb_out_active, "name", None) is not None)

#             ref_driver = (wb_in.driver if wb_in else "") or (wb_direct.driver if wb_direct else "")
#             ref_driver_name = (wb_in.driver_name if wb_in else "") or (wb_direct.driver_name if wb_direct else "")
#             ref_vehicle = (wb_in.vehicle if wb_in else "") or (wb_direct.vehicle if wb_direct else "")
#             ref_transporter = (wb_in.transporter if wb_in else "") or (wb_direct.transporter if wb_direct else "")

#             if has_in_done and has_out_done:
#                 if wb_direct:
#                     st = wb_direct.status or "Completed"
#                     dispatch_btn_html = f'<span class="badge badge-success" style="font-size:10.5px; padding:3px 7px;">Direct: {st}</span>'
#                 else:
#                     st_in = wb_in.status if wb_in else "Done"
#                     st_out = wb_out.status if wb_out else "Done"
#                     dispatch_btn_html = f'<span class="badge badge-success" style="font-size:10px; padding:3px 6px;">In: {st_in} | Out: {st_out}</span>'
#             elif has_in_done and not has_out_done:
#                 dispatch_btn_html = f"""
#                     <button class="btn btn-xs btn-primary dispatch-booking-btn" 
#                         data-order="{so.name}" 
#                         data-movement="Material-Out" 
#                         data-unique-name="{frappe.utils.escape_html(u_key)}"
#                         data-has-any-waybill="1"
#                         data-in-driver="{frappe.utils.escape_html(ref_driver)}"
#                         data-in-driver-name="{frappe.utils.escape_html(ref_driver_name)}"
#                         data-in-vehicle="{frappe.utils.escape_html(ref_vehicle)}"
#                         data-in-transporter="{frappe.utils.escape_html(ref_transporter)}"
#                         style="font-weight:600; font-size:11px; padding: 2px 8px;">
#                         <i class="fa fa-plus"></i> {_("Create Outbound")}
#                     </button>
#                 """
#             else:
#                 dispatch_btn_html = f"""
#                     <button class="btn btn-xs btn-default dispatch-booking-btn" 
#                         data-order="{so.name}" 
#                         data-movement="Material-In" 
#                         data-unique-name="{frappe.utils.escape_html(u_key)}"
#                         data-has-any-waybill="0"
#                         data-in-driver=""
#                         data-in-driver-name=""
#                         data-in-vehicle=""
#                         data-in-transporter=""
#                         style="font-weight:600; font-size:11px; padding: 2px 8px;">
#                         <i class="fa fa-plus text-primary"></i> {_("Create Waybill")}
#                     </button>
#                 """

#             sales_order_col_html = ""
#             if is_first_material:
#                 sales_order_col_html = f"""
#                     <div style="display: flex; align-items: center; gap: 5px;">
#                         <button class="btn btn-xs btn-info btn-view-dashboard-row" 
#                             data-order="{so.name}" 
#                             title="{_('View In Dashboard')}"
#                             style="padding: 1px 6px; font-size: 10px; font-weight: 700; border-radius: 3px;">
#                             <i class="fa fa-eye"></i> {_("View")}
#                         </button>
#                         <a href="/app/sales-order/{so.name}" target="_blank" style="font-weight: 700; color: #1e293b;">{so.name}</a>
#                     </div>
#                 """

#             row = {
#                 "_parent_so": so.name,
#                 "sales_order": so.name,
#                 "sales_order_display": sales_order_col_html,
#                 "booking_date": so.custom_booking_date,
#                 "project_name": so.custom_project_name or "-",
#                 "yard": so.custom_yard or "-",
#                 "operation_type": so.custom_operation_type or "-",
#                 "cro_or_order_no": so.custom_order_number_or_cro_number or "-",
#                 "cro_number": so.custom_cro_number or "-",
#                 "shipment_number": so.custom_shipment_number or "-",
#                 "delivery_number": so.custom_delivery_number or "-",
#                 "shipment_type": so.custom_shipment_type or "-",
#                 "plant": so.custom_plant or "-",

#                 "in_est_qty": total_materials if is_first_material else None,
#                 "in_completed_qty": completed_in if is_first_material else None,
#                 "in_balance_qty": balance_in if is_first_material else None,
#                 "in_status": status_in if is_first_material else "",

#                 "out_est_qty": total_materials if is_first_material else None,
#                 "out_completed_qty": completed_out if is_first_material else None,
#                 "out_balance_qty": balance_out if is_first_material else None,
#                 "out_status": status_out if is_first_material else "",

#                 "action_btns": dispatch_btn_html,

#                 "material": mat.get("material"),
#                 "material_customer_name": mat.get("customer_name"),
#                 "qty": mat.get("qty"),
#                 "pallet_qty": mat.get("pallet_qty"),
#                 "unique_name": u_key,
#                 "custom_truck_qty": so.custom_truck_qty if is_first_material else None,

#                 # Inbound Details
#                 "waybill_in": waybill_in_link,
#                 "waybill_in_clean": waybill_in_clean,
#                 "transporter_in": transporter_in_val,
#                 "vehicle_in": vehicle_in_val,
#                 "driver_in": driver_in_val,
#                 "driver_iqama_in": driver_iqama_in_val,
#                 "driver_phone_in": driver_phone_in_val,
#                 "posting_date_in": posting_date_in,
#                 "posting_time_in": posting_time_in,
#                 "operation_activity_in": op_act_in,
#                 "route_activity_in": route_act_in,
#                 "loading_in": loading_in,
#                 "offloading_in": offloading_in,

#                 # Outbound Details
#                 "waybill_out": waybill_out_link,
#                 "waybill_out_clean": waybill_out_clean,
#                 "transporter_out": transporter_out_val,
#                 "vehicle_out": vehicle_out_val,
#                 "driver_out": driver_out_val,
#                 "driver_iqama_out": driver_iqama_out_val,
#                 "driver_phone_out": driver_phone_out_val,
#                 "posting_date_out": posting_date_out,
#                 "posting_time_out": posting_time_out,
#                 "operation_activity_out": op_act_out,
#                 "route_activity_out": route_act_out,
#                 "loading_out": loading_out,
#                 "offloading_out": offloading_out
#             }

#             data.append(row)

#     return data


# from frappe.utils import format_date

# # =====================================================================
# # CUSTOM SERVER-SIDE EXPORT ENDPOINT WITH DD-MM-YYYY BANNER & DATES
# # =====================================================================
# @frappe.whitelist()
# def export_custom_excel(filters=None):
#     if isinstance(filters, str):
#         filters = frappe.parse_json(filters)
#     filters = filters or {}

#     _, data = execute(filters)

#     export_columns = [
#         ("sales_order", "Project Booking"),
#         ("booking_date", "Booking Date"),
#         ("project_name", "Project"),
#         ("yard", "Yard"),
#         ("operation_type", "Operation Type"),
#         ("cro_or_order_no", "Order / CRO No"),
#         ("shipment_number", "Shipment No"),
#         ("delivery_number", "Delivery No"),
#         ("plant", "Plant"),
#         ("material", "Material"),
#         ("material_customer_name", "Customer Name"),
#         ("qty", "Weight (KG)"),
#         ("pallet_qty", "Pallets"),

#         # Inbound
#         ("waybill_in_clean", "Waybill (In)"),
#         ("transporter_in", "Transporter (In)"),
#         ("vehicle_in", "Vehicle (In)"),
#         ("driver_in", "Driver (In)"),
#         ("driver_iqama_in", "Iqama (In)"),
#         ("driver_phone_in", "Phone (In)"),
#         ("route_activity_in", "Activity (In)"),
#         ("loading_in", "Loading (In)"),
#         ("offloading_in", "Offloading (In)"),

#         # Outbound
#         ("waybill_out_clean", "Waybill (Out)"),
#         ("transporter_out", "Transporter (Out)"),
#         ("vehicle_out", "Vehicle (Out)"),
#         ("driver_out", "Driver (Out)"),
#         ("driver_iqama_out", "Iqama (Out)"),
#         ("driver_phone_out", "Phone (Out)"),
#         ("route_activity_out", "Activity (Out)"),
#         ("loading_out", "Loading (Out)"),
#         ("offloading_out", "Offloading (Out)")
#     ]

#     wb = openpyxl.Workbook()
#     ws = wb.active
#     ws.title = "Material Bookings"

#     # Ensure grid lines are visible
#     ws.sheet_view.showGridLines = True

#     total_cols = len(export_columns)
#     last_col_letter = get_column_letter(total_cols)

#     # 1. Format Dates to DD-MM-YYYY for Banner
#     raw_from = filters.get("from_date")
#     raw_to = filters.get("to_date")

#     from_date_formatted = format_date(raw_from, "dd-mm-yyyy") if raw_from else "-"
#     to_date_formatted = format_date(raw_to, "dd-mm-yyyy") if raw_to else "-"
#     report_title = f"{from_date_formatted} - {to_date_formatted} Material Booking Summary"

#     # 2. Add Top Merged Title Banner (Row 1)
#     ws.merge_cells(f"A1:{last_col_letter}1")
#     title_cell = ws["A1"]
#     title_cell.value = report_title
#     title_cell.font = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
#     title_cell.fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid") # Slate Navy
#     title_cell.alignment = Alignment(horizontal="center", vertical="center")
#     ws.row_dimensions[1].height = 36

#     # Blank Row 2 for spacing
#     ws.row_dimensions[2].height = 10

#     # 3. Table Header Styling (Row 3)
#     header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
#     order_header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
#     in_header_fill = PatternFill(start_color="166534", end_color="166534", fill_type="solid")
#     out_header_fill = PatternFill(start_color="1E40AF", end_color="1E40AF", fill_type="solid")

#     thin_border = Border(
#         left=Side(style='thin', color='CBD5E1'),
#         right=Side(style='thin', color='CBD5E1'),
#         top=Side(style='thin', color='CBD5E1'),
#         bottom=Side(style='thin', color='CBD5E1')
#     )

#     clean_tag_regex = re.compile(r'<.*?>')

#     # Render Table Headers on Row 3
#     for col_idx, (key, label) in enumerate(export_columns, 1):
#         cell = ws.cell(row=3, column=col_idx, value=label)
#         cell.font = header_font
#         cell.border = thin_border
#         cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

#         if "_in" in key:
#             cell.fill = in_header_fill
#         elif "_out" in key:
#             cell.fill = out_header_fill
#         else:
#             cell.fill = order_header_fill

#     ws.row_dimensions[3].height = 28

#     # 4. Render Data Rows Starting at Row 4
#     row_num = 4
#     for r in data:
#         for col_idx, (key, _) in enumerate(export_columns, 1):
#             val = r.get(key)

#             # Convert date fields to DD-MM-YYYY format
#             if key == "booking_date" and val:
#                 try:
#                     val = format_date(str(val).split(" ")[0], "dd-mm-yyyy")
#                 except Exception:
#                     pass

#             # Strip any residual HTML
#             if isinstance(val, str) and "<" in val:
#                 val = re.sub(clean_tag_regex, '', val).strip()

#             if val is None or val == "":
#                 val = "-"

#             cell = ws.cell(row=row_num, column=col_idx)
#             cell.border = thin_border
#             cell.alignment = Alignment(vertical="center")

#             # Numeric formatting
#             if key in ["qty", "pallet_qty"] and val != "-":
#                 cell.value = flt(val)
#                 cell.number_format = "#,##0.00"
#                 cell.alignment = Alignment(horizontal="right", vertical="center")
#             elif key == "booking_date":
#                 cell.value = str(val)
#                 cell.alignment = Alignment(horizontal="center", vertical="center")
#             else:
#                 cell.value = str(val)

#         row_num += 1

#     # 5. Dynamic Auto-fit Column Widths (calculating from Row 3 down)
#     for col in ws.columns:
#         col_letter = get_column_letter(col[0].column)
#         max_len = 0
#         for cell in col[2:]:  # skip merged title rows 1 & 2
#             val_str = str(cell.value or '')
#             if len(val_str) > max_len:
#                 max_len = len(val_str)
#         ws.column_dimensions[col_letter].width = max(max_len + 4, 13)

#     # 6. Stream Excel File Response
#     output = io.BytesIO()
#     wb.save(output)
#     output.seek(0)

#     frappe.response['filename'] = f"Material_Booking_Summary_{from_date_formatted}_to_{to_date_formatted}.xlsx"
#     frappe.response['filecontent'] = output.getvalue()
#     frappe.response['type'] = 'binary'


# @frappe.whitelist()
# def export_template_excel(filters=None):
#     if isinstance(filters, str):
#         filters = frappe.parse_json(filters)
#     filters = filters or {}

#     _, data = execute(filters)

#     wb = openpyxl.Workbook()
#     ws = wb.active
#     ws.title = "Dispatch Report"
#     ws.sheet_view.showGridLines = True

#     # Exact columns from template image
#     template_columns = [
#         ("sr", "Sr:"),
#         ("delivery_number", "Delivery:"),
#         ("shipment_number", "Shipment:"),
#         ("cro_or_order_no", "S/O No:"),
#         ("material_customer_name", "Name of the Ship-to Party:"),
#         ("material", "Product Description:"),
#         ("custom_truck_qty", "No. of Trucks:"),
#         ("pallet_qty", "Pallet"),
#         ("qty", "Quantity:"),
#         ("destination_point", "Destination Point:"),
#         ("plant_description", "Plant Description:"),
#         ("loading_date", "Loading Date:"),
#         ("load_eta_etd", "Load ETA / ETD:"),
#         ("comments", "Comments"),
#         ("mt_status", "MT Status:"),
#         ("in_out_date", "IN/OUT Date:"),
#         ("bring_by", "Bring By:"),
#         ("deliver_by", "Deliver By:"),
#         ("driver_name", "Drivers Name:"),
#         ("driver_phone", "Mobile No:"),
#         ("remarks", "Remarks:")
#     ]

#     # Styling components matching screenshot: Yellow headers, solid thin borders
#     yellow_header_fill = PatternFill(start_color="FFF200", end_color="FFF200", fill_type="solid")
#     header_font = Font(name="Calibri", size=10, bold=True, color="000000")
#     data_font = Font(name="Calibri", size=10, color="000000")
    
#     thin_black = Side(style='thin', color='000000')
#     border_all = Border(left=thin_black, right=thin_black, top=thin_black, bottom=thin_black)
    
#     clean_tag_regex = re.compile(r'<.*?>')

#     def fmt_slash_date(val):
#         if not val or val == "-":
#             return ""
#         try:
#             d = str(val).split(" ")[0].split("-")
#             return f"{int(d[2])}/{int(d[1])}/{d[0]}"
#         except Exception:
#             return str(val)

#     # 1. Render Header Row (Row 2, Column B onward as displayed in layout)
#     header_row = 2
#     start_col = 2  # Column B

#     for col_idx, (_, label) in enumerate(template_columns, start_col):
#         cell = ws.cell(row=header_row, column=col_idx, value=label)
#         cell.font = header_font
#         cell.fill = yellow_header_fill
#         cell.border = border_all
#         cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

#     ws.row_dimensions[header_row].height = 24

#     # 2. Render Data Rows
#     current_row = 3
#     sr_counter = 1
    
#     # Track SO row spans for vertical merging of "No. of Trucks"
#     so_row_ranges = {}

#     for r in data:
#         so_name = r.get("sales_order") or r.get("_parent_so")
#         if so_name not in so_row_ranges:
#             so_row_ranges[so_name] = [current_row, current_row]
#         else:
#             so_row_ranges[so_name][1] = current_row

#         # Value resolutions
#         row_values = {
#             "sr": sr_counter,
#             "delivery_number": r.get("delivery_number") or "",
#             "shipment_number": r.get("shipment_number") or "",
#             "cro_or_order_no": r.get("cro_or_order_no") or "",
#             "material_customer_name": r.get("material_customer_name") or "",
#             "material": r.get("material") or "",
#             "custom_truck_qty": r.get("custom_truck_qty") or "",
#             "pallet_qty": int(flt(r.get("pallet_qty"))) if flt(r.get("pallet_qty")) else "",
#             "qty": flt(r.get("qty")),
#             "destination_point": r.get("offloading_out") or r.get("yard") or "",
#             "plant_description": r.get("plant") or r.get("loading_in") or "",
#             "loading_date": fmt_slash_date(r.get("posting_date_in") or r.get("booking_date")),
#             "load_eta_etd": fmt_slash_date(r.get("posting_date_out")),
#             "comments": "DISPATCHED" if r.get("out_status") == "Completed" else (r.get("out_status") or ""),
#             "mt_status": "GATE/OUT" if r.get("waybill_out_clean") else ("GATE/IN" if r.get("waybill_in_clean") else ""),
#             "in_out_date": fmt_slash_date(r.get("posting_date_out") or r.get("posting_date_in")),
#             "bring_by": r.get("vehicle_in") or "",
#             "deliver_by": r.get("vehicle_out") or "",
#             "driver_name": r.get("driver_out") or r.get("driver_in") or "",
#             "driver_phone": r.get("driver_phone_out") or r.get("driver_phone_in") or "",
#             "remarks": r.get("yard") or r.get("operation_type") or ""
#         }

#         for col_idx, (key, _) in enumerate(template_columns, start_col):
#             val = row_values.get(key, "")
            
#             if isinstance(val, str) and "<" in val:
#                 val = re.sub(clean_tag_regex, '', val).strip()

#             cell = ws.cell(row=current_row, column=col_idx)
#             cell.font = data_font
#             cell.border = border_all
#             cell.alignment = Alignment(horizontal="center", vertical="center")

#             # Numeric precision matching the screenshot
#             if key == "qty" and val != "":
#                 cell.value = flt(val)
#                 cell.number_format = "#,##0.000"
#             elif key in ["pallet_qty", "custom_truck_qty", "sr"] and val != "":
#                 cell.value = cint(val)
#                 cell.number_format = "0"
#             else:
#                 cell.value = str(val) if val != "-" else ""

#         ws.row_dimensions[current_row].height = 20
#         sr_counter += 1
#         current_row += 1

#     # 3. Merge "No. of Trucks:" vertically when multiple items share one Sales Order
#     truck_col_idx = start_col + [k for k, _ in template_columns].index("custom_truck_qty")
#     truck_col_letter = get_column_letter(truck_col_idx)

#     for so_name, (start_r, end_r) in so_row_ranges.items():
#         if end_r > start_r:
#             ws.merge_cells(f"{truck_col_letter}{start_r}:{truck_col_letter}{end_r}")
#             # Re-center merged cell
#             ws[f"{truck_col_letter}{start_r}"].alignment = Alignment(horizontal="center", vertical="center")

#     # 4. Column width auto-fit
#     for col in ws.columns:
#         col_letter = get_column_letter(col[0].column)
#         if col[0].column < start_col or col[0].column >= start_col + len(template_columns):
#             continue
#         max_len = max(len(str(cell.value or '')) for cell in col[1:])
#         ws.column_dimensions[col_letter].width = max(max_len + 3, 11)

#     output = io.BytesIO()
#     wb.save(output)
#     output.seek(0)

#     frappe.response['filename'] = f"Truck_Dispatch_Template_{nowdate()}.xlsx"
#     frappe.response['filecontent'] = output.getvalue()
#     frappe.response['type'] = 'binary'

import io
import re
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

import frappe
from frappe import _
from frappe.utils import cint, flt, nowdate, format_date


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
        {"label": _("Sales Order No"), "fieldname": "delivery_number", "fieldtype": "Data", "width": 120},
        {"label": _("Shipment Type"), "fieldname": "shipment_type", "fieldtype": "Data", "width": 120},
        {"label": _("Plant"), "fieldname": "plant", "fieldtype": "Data", "width": 110},

        # Newly Added Columns After Plant
        {"label": _("Loading"), "fieldname": "so_loading", "fieldtype": "Data", "width": 130},
        {"label": _("Off-loading"), "fieldname": "so_off_loading", "fieldtype": "Data", "width": 130},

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

        # Material Details
        {"label": _("Material"), "fieldname": "material", "fieldtype": "Data", "width": 110},
        {"label": _("Customer Name"), "fieldname": "material_customer_name", "fieldtype": "Data", "width": 130},
        {"label": _("Qty"), "fieldname": "qty", "fieldtype": "Float", "width": 90},
        {"label": _("Pallet Qty"), "fieldname": "pallet_qty", "fieldtype": "Float", "width": 90},
        {"label": _("Truck Qty"), "fieldname": "custom_truck_qty", "fieldtype": "Float", "width": 90},

        # ================= MATERIAL IN DETAILS =================
        {"label": _("Operation Activity (In)"), "fieldname": "operation_activity_in", "fieldtype": "Data", "width": 135},
        {"label": _("Route Activity (In)"), "fieldname": "route_activity_in", "fieldtype": "Data", "width": 125},
        {"label": _("Waybill (In)"), "fieldname": "waybill_in", "fieldtype": "Data", "width": 180},
        {"label": _("Posting Date (In)"), "fieldname": "posting_date_in", "fieldtype": "Date", "width": 115},
        {"label": _("Posting Time (In)"), "fieldname": "posting_time_in", "fieldtype": "Time", "width": 105},
        {"label": _("Loading (In)"), "fieldname": "loading_in", "fieldtype": "Data", "width": 120},
        {"label": _("Offloading (In)"), "fieldname": "offloading_in", "fieldtype": "Data", "width": 120},
        {"label": _("Vehicle (In)"), "fieldname": "vehicle_in", "fieldtype": "Data", "width": 110},
        {"label": _("Driver (In)"), "fieldname": "driver_in", "fieldtype": "Data", "width": 180},
        {"label": _("Driver Iqama (In)"), "fieldname": "driver_iqama_in", "fieldtype": "Data", "width": 140},
        {"label": _("Driver Phone (In)"), "fieldname": "driver_phone_in", "fieldtype": "Data", "width": 140},
        {"label": _("Transporter (In)"), "fieldname": "transporter_in", "fieldtype": "Data", "width": 140},
        
        # ================= MATERIAL OUT DETAILS =================
        {"label": _("Operation Activity (Out)"), "fieldname": "operation_activity_out", "fieldtype": "Data", "width": 135},
        {"label": _("Route Activity (Out)"), "fieldname": "route_activity_out", "fieldtype": "Data", "width": 125},
        {"label": _("Waybill (Out)"), "fieldname": "waybill_out", "fieldtype": "Data", "width": 180},
        {"label": _("Posting Date (Out)"), "fieldname": "posting_date_out", "fieldtype": "Date", "width": 115},
        {"label": _("Posting Time (Out)"), "fieldname": "posting_time_out", "fieldtype": "Time", "width": 105},
        {"label": _("Loading (Out)"), "fieldname": "loading_out", "fieldtype": "Data", "width": 120},
        {"label": _("Offloading (Out)"), "fieldname": "offloading_out", "fieldtype": "Data", "width": 120},
        {"label": _("Vehicle (Out)"), "fieldname": "vehicle_out", "fieldtype": "Data", "width": 110},
        {"label": _("Driver (Out)"), "fieldname": "driver_out", "fieldtype": "Data", "width": 180},
        {"label": _("Driver Iqama (Out)"), "fieldname": "driver_iqama_out", "fieldtype": "Data", "width": 140},
        {"label": _("Driver Phone (Out)"), "fieldname": "driver_phone_out", "fieldtype": "Data", "width": 140},
        {"label": _("Transporter (Out)"), "fieldname": "transporter_out", "fieldtype": "Data", "width": 140}, 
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
            so.custom_loading,
            so.custom_off_loading,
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
            pwb.operation_type,
            pwb.driver_iqama_number,
            pwb.driver_phone_number
        FROM `tabProject Waybill` pwb
        WHERE pwb.booking_number IN %(orders)s AND pwb.docstatus < 2
        ORDER BY pwb.posting_date ASC, pwb.posting_time ASC
    """, {"orders": so_names}, as_dict=True)

    pwb_names = [w.name for w in waybills]
    wb_dict = {w.name: w for w in waybills}

    driver_ids = list({w.driver for w in waybills if w.driver})
    driver_meta_map = {}
    if driver_ids:
        driver_records = frappe.get_all(
            "Driver",
            filters={"name": ["in", driver_ids]},
            fields=["name", "custom_iqama_number", "custom_primary_phone_number", "cell_number"]
        )
        for d in driver_records:
            driver_meta_map[d.name] = {
                "iqama": d.get("custom_iqama_number") or "",
                "phone": d.get("custom_primary_phone_number") or d.get("cell_number") or ""
            }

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

            if u_key:
                if is_direct:
                    direct_wb_item_map[(b_no, u_key)] = wb
                elif is_in:
                    in_wb_item_map[(b_no, u_key)] = wb
                elif is_out:
                    out_wb_item_map[(b_no, u_key)] = wb
            else:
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

    def resolve_driver_info(wb_obj):
        if not wb_obj:
            return "", ""
        iqama = wb_obj.get("driver_iqama_number")
        phone = wb_obj.get("driver_phone_number")
        drv_id = wb_obj.get("driver")
        
        fallback = driver_meta_map.get(drv_id, {})
        if not iqama:
            iqama = fallback.get("iqama", "")
        if not phone:
            phone = fallback.get("phone", "")
        return iqama or "-", phone or "-"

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
            row_key = u_key if u_key else f"ROW-{idx + 1}"

            is_first_material = (idx == 0)

            wb_direct = direct_wb_item_map.get((so.name, row_key))
            wb_in = in_wb_item_map.get((so.name, row_key))
            wb_out = out_wb_item_map.get((so.name, row_key))

            wb_in_active = wb_direct or wb_in
            wb_out_active = wb_direct or wb_out

            # ---------------- Inbound Details ----------------
            waybill_in_link = None
            waybill_in_clean = ""
            transporter_in_val = None
            vehicle_in_val = None
            driver_in_val = None
            driver_iqama_in_val = None
            driver_phone_in_val = None
            posting_date_in = None
            posting_time_in = None
            op_act_in = None
            route_act_in = None
            loading_in = None
            offloading_in = None

            if wb_in_active:
                waybill_in_clean = wb_in_active.name
                waybill_in_link = f"<a href='/app/project-waybill/{wb_in_active.name}' target='_blank'><b>{wb_in_active.name}</b></a>"
                transporter_in_val = wb_in_active.transporter or "-"
                vehicle_in_val = wb_in_active.vehicle
                driver_in_val = f"{wb_in_active.driver_name or wb_in_active.driver or '-'}"
                driver_iqama_in_val, driver_phone_in_val = resolve_driver_info(wb_in_active)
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
            waybill_out_clean = ""
            transporter_out_val = None
            vehicle_out_val = None
            driver_out_val = None
            driver_iqama_out_val = None
            driver_phone_out_val = None
            posting_date_out = None
            posting_time_out = None
            op_act_out = None
            route_act_out = None
            loading_out = None
            offloading_out = None

            if wb_out_active:
                waybill_out_clean = wb_out_active.name
                waybill_out_link = f"<a href='/app/project-waybill/{wb_out_active.name}' target='_blank'><b>{wb_out_active.name}</b></a>"
                transporter_out_val = wb_out_active.transporter or "-"
                vehicle_out_val = wb_out_active.vehicle
                driver_out_val = f"{wb_out_active.driver_name or wb_out_active.driver or '-'}"
                driver_iqama_out_val, driver_phone_out_val = resolve_driver_info(wb_out_active)
                posting_date_out = wb_out_active.posting_date
                posting_time_out = wb_out_active.posting_time
                op_act_out = "Direct" if wb_direct else (wb_out_active.material_movement or "Material-Out")

                r_list_out = routes_map.get(wb_out_active.name, [])
                if r_list_out:
                    loading_out = r_list_out[0].loading
                    offloading_out = r_list_out[0].off_loading
                    route_act_out = "Direct" if wb_direct else (r_list_out[0].activity or "Outbound")

            has_in_done = (wb_in_active is not None and getattr(wb_in_active, "name", None) is not None)
            has_out_done = (wb_out_active is not None and getattr(wb_out_active, "name", None) is not None)

            ref_driver = (wb_in.driver if wb_in else "") or (wb_direct.driver if wb_direct else "")
            ref_driver_name = (wb_in.driver_name if wb_in else "") or (wb_direct.driver_name if wb_direct else "")
            ref_vehicle = (wb_in.vehicle if wb_in else "") or (wb_direct.vehicle if wb_direct else "")
            ref_transporter = (wb_in.transporter if wb_in else "") or (wb_direct.transporter if wb_direct else "")

            if has_in_done and has_out_done:
                if wb_direct:
                    st = wb_direct.status or "Completed"
                    dispatch_btn_html = f'<span class="badge badge-success" style="font-size:10.5px; padding:3px 7px;">Direct: {st}</span>'
                else:
                    st_in = wb_in.status if wb_in else "Done"
                    st_out = wb_out.status if wb_out else "Done"
                    dispatch_btn_html = f'<span class="badge badge-success" style="font-size:10px; padding:3px 6px;">In: {st_in} | Out: {st_out}</span>'
            elif has_in_done and not has_out_done:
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
                "sales_order": so.name,
                "sales_order_display": sales_order_col_html,
                "booking_date": so.custom_booking_date,
                "project_name": so.custom_project_name or "-",
                "yard": so.custom_yard or "-",
                "operation_type": so.custom_operation_type or "-",
                "cro_or_order_no": so.custom_order_number_or_cro_number or "-",
                "cro_number": so.custom_cro_number or "-",
                "shipment_number": so.custom_shipment_number or "-",
                "delivery_number": so.custom_delivery_number or "-",
                "shipment_type": so.custom_shipment_type or "-",
                "plant": so.custom_plant or "-",

                # New Values Placed After Plant
                "so_loading": so.custom_loading or "-",
                "so_off_loading": so.custom_off_loading or "-",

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
                "custom_truck_qty": so.custom_truck_qty if is_first_material else None,

                # Inbound Details
                "waybill_in": waybill_in_link,
                "waybill_in_clean": waybill_in_clean,
                "transporter_in": transporter_in_val,
                "vehicle_in": vehicle_in_val,
                "driver_in": driver_in_val,
                "driver_iqama_in": driver_iqama_in_val,
                "driver_phone_in": driver_phone_in_val,
                "posting_date_in": posting_date_in,
                "posting_time_in": posting_time_in,
                "operation_activity_in": op_act_in,
                "route_activity_in": route_act_in,
                "loading_in": loading_in,
                "offloading_in": offloading_in,

                # Outbound Details
                "waybill_out": waybill_out_link,
                "waybill_out_clean": waybill_out_clean,
                "transporter_out": transporter_out_val,
                "vehicle_out": vehicle_out_val,
                "driver_out": driver_out_val,
                "driver_iqama_out": driver_iqama_out_val,
                "driver_phone_out": driver_phone_out_val,
                "posting_date_out": posting_date_out,
                "posting_time_out": posting_time_out,
                "operation_activity_out": op_act_out,
                "route_activity_out": route_act_out,
                "loading_out": loading_out,
                "offloading_out": offloading_out
            }

            data.append(row)

    return data


# =====================================================================
# CUSTOM SERVER-SIDE EXPORT ENDPOINT WITH DD-MM-YYYY BANNER & DATES
# =====================================================================
@frappe.whitelist()
def export_custom_excel(filters=None):
    if isinstance(filters, str):
        filters = frappe.parse_json(filters)
    filters = filters or {}

    _, data = execute(filters)

    export_columns = [
        ("sales_order", "Project Booking"),
        ("booking_date", "Booking Date"),
        ("project_name", "Project"),
        ("yard", "Yard"),
        ("operation_type", "Operation Type"),
        ("cro_or_order_no", "Order / CRO No"),
        ("shipment_number", "Shipment No"),
        ("delivery_number", "Delivery No"),
        ("plant", "Plant"),
        ("so_loading", "Loading Location"),
        ("so_off_loading", "Off-loading Location"),
        ("material", "Material"),
        ("material_customer_name", "Customer Name"),
        ("qty", "Weight (KG)"),
        ("pallet_qty", "Pallets"),

        # Inbound
        ("waybill_in_clean", "Waybill (In)"),
        ("transporter_in", "Transporter (In)"),
        ("vehicle_in", "Vehicle (In)"),
        ("driver_in", "Driver (In)"),
        ("driver_iqama_in", "Iqama (In)"),
        ("driver_phone_in", "Phone (In)"),
        ("route_activity_in", "Activity (In)"),
        ("loading_in", "Loading (In)"),
        ("offloading_in", "Offloading (In)"),

        # Outbound
        ("waybill_out_clean", "Waybill (Out)"),
        ("transporter_out", "Transporter (Out)"),
        ("vehicle_out", "Vehicle (Out)"),
        ("driver_out", "Driver (Out)"),
        ("driver_iqama_out", "Iqama (Out)"),
        ("driver_phone_out", "Phone (Out)"),
        ("route_activity_out", "Activity (Out)"),
        ("loading_out", "Loading (Out)"),
        ("offloading_out", "Offloading (Out)")
    ]

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Material Bookings"
    ws.sheet_view.showGridLines = True

    total_cols = len(export_columns)
    last_col_letter = get_column_letter(total_cols)

    # 1. Format Dates to DD-MM-YYYY for Banner
    raw_from = filters.get("from_date")
    raw_to = filters.get("to_date")

    from_date_formatted = format_date(raw_from, "dd-mm-yyyy") if raw_from else "-"
    to_date_formatted = format_date(raw_to, "dd-mm-yyyy") if raw_to else "-"
    report_title = f"{from_date_formatted} - {to_date_formatted} Material Booking Summary"

    # 2. Add Top Merged Title Banner (Row 1)
    ws.merge_cells(f"A1:{last_col_letter}1")
    title_cell = ws["A1"]
    title_cell.value = report_title
    title_cell.font = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
    title_cell.fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 36

    ws.row_dimensions[2].height = 10

    # 3. Table Header Styling (Row 3)
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    order_header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    in_header_fill = PatternFill(start_color="166534", end_color="166534", fill_type="solid")
    out_header_fill = PatternFill(start_color="1E40AF", end_color="1E40AF", fill_type="solid")

    thin_border = Border(
        left=Side(style='thin', color='CBD5E1'),
        right=Side(style='thin', color='CBD5E1'),
        top=Side(style='thin', color='CBD5E1'),
        bottom=Side(style='thin', color='CBD5E1')
    )

    clean_tag_regex = re.compile(r'<.*?>')

    for col_idx, (key, label) in enumerate(export_columns, 1):
        cell = ws.cell(row=3, column=col_idx, value=label)
        cell.font = header_font
        cell.border = thin_border
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

        if "_in" in key:
            cell.fill = in_header_fill
        elif "_out" in key:
            cell.fill = out_header_fill
        else:
            cell.fill = order_header_fill

    ws.row_dimensions[3].height = 28

    # 4. Render Data Rows Starting at Row 4
    row_num = 4
    for r in data:
        for col_idx, (key, _) in enumerate(export_columns, 1):
            val = r.get(key)

            if key == "booking_date" and val:
                try:
                    val = format_date(str(val).split(" ")[0], "dd-mm-yyyy")
                except Exception:
                    pass

            if isinstance(val, str) and "<" in val:
                val = re.sub(clean_tag_regex, '', val).strip()

            if val is None or val == "":
                val = "-"

            cell = ws.cell(row=row_num, column=col_idx)
            cell.border = thin_border
            cell.alignment = Alignment(vertical="center")

            if key in ["qty", "pallet_qty"] and val != "-":
                cell.value = flt(val)
                cell.number_format = "#,##0.00"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif key == "booking_date":
                cell.value = str(val)
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.value = str(val)

        row_num += 1

    # 5. Dynamic Auto-fit Column Widths
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = 0
        for cell in col[2:]:
            val_str = str(cell.value or '')
            if len(val_str) > max_len:
                max_len = len(val_str)
        ws.column_dimensions[col_letter].width = max(max_len + 4, 13)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    frappe.response['filename'] = f"Material_Booking_Summary_{from_date_formatted}_to_{to_date_formatted}.xlsx"
    frappe.response['filecontent'] = output.getvalue()
    frappe.response['type'] = 'binary'


@frappe.whitelist()
def export_template_excel(filters=None):
    if isinstance(filters, str):
        filters = frappe.parse_json(filters)
    filters = filters or {}

    _, data = execute(filters)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Dispatch Report"
    ws.sheet_view.showGridLines = True

    template_columns = [
        ("sr", "Sr:"),
        ("delivery_number", "Delivery:"),
        ("shipment_number", "Shipment:"),
        ("cro_or_order_no", "S/O No:"),
        ("material_customer_name", "Name of the Ship-to Party:"),
        ("material", "Product Description:"),
        ("custom_truck_qty", "No. of Trucks:"),
        ("pallet_qty", "Pallet"),
        ("qty", "Quantity:"),
        ("destination_point", "Destination Point:"),
        ("plant_description", "Plant Description:"),
        ("loading_date", "Loading Date:"),
        ("load_eta_etd", "Load ETA / ETD:"),
        ("comments", "Comments"),
        ("mt_status", "MT Status:"),
        ("in_out_date", "IN/OUT Date:"),
        ("bring_by", "Bring By:"),
        ("deliver_by", "Deliver By:"),
        ("driver_name", "Drivers Name:"),
        ("driver_phone", "Mobile No:"),
        ("remarks", "Remarks:")
    ]

    yellow_header_fill = PatternFill(start_color="FFF200", end_color="FFF200", fill_type="solid")
    header_font = Font(name="Calibri", size=10, bold=True, color="000000")
    data_font = Font(name="Calibri", size=10, color="000000")
    
    thin_black = Side(style='thin', color='000000')
    border_all = Border(left=thin_black, right=thin_black, top=thin_black, bottom=thin_black)
    
    clean_tag_regex = re.compile(r'<.*?>')

    def fmt_slash_date(val):
        if not val or val == "-":
            return ""
        try:
            d = str(val).split(" ")[0].split("-")
            return f"{int(d[2])}/{int(d[1])}/{d[0]}"
        except Exception:
            return str(val)

    header_row = 2
    start_col = 2

    for col_idx, (_, label) in enumerate(template_columns, start_col):
        cell = ws.cell(row=header_row, column=col_idx, value=label)
        cell.font = header_font
        cell.fill = yellow_header_fill
        cell.border = border_all
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    ws.row_dimensions[header_row].height = 24

    current_row = 3
    sr_counter = 1
    so_row_ranges = {}

    for r in data:
        so_name = r.get("sales_order") or r.get("_parent_so")
        if so_name not in so_row_ranges:
            so_row_ranges[so_name] = [current_row, current_row]
        else:
            so_row_ranges[so_name][1] = current_row

        row_values = {
            "sr": sr_counter,
            "delivery_number": r.get("delivery_number") or "",
            "shipment_number": r.get("shipment_number") or "",
            "cro_or_order_no": r.get("cro_or_order_no") or "",
            "material_customer_name": r.get("material_customer_name") or "",
            "material": r.get("material") or "",
            "custom_truck_qty": r.get("custom_truck_qty") or "",
            "pallet_qty": int(flt(r.get("pallet_qty"))) if flt(r.get("pallet_qty")) else "",
            "qty": flt(r.get("qty")),
            "destination_point": r.get("so_off_loading") or r.get("offloading_out") or r.get("yard") or "",
            "plant_description": r.get("so_loading") or r.get("plant") or r.get("loading_in") or "",
            "loading_date": fmt_slash_date(r.get("posting_date_in") or r.get("booking_date")),
            "load_eta_etd": fmt_slash_date(r.get("posting_date_out")),
            "comments": "DISPATCHED" if r.get("out_status") == "Completed" else (r.get("out_status") or ""),
            "mt_status": "GATE/OUT" if r.get("waybill_out_clean") else ("GATE/IN" if r.get("waybill_in_clean") else ""),
            "in_out_date": fmt_slash_date(r.get("posting_date_out") or r.get("posting_date_in")),
            "bring_by": r.get("vehicle_in") or "",
            "deliver_by": r.get("vehicle_out") or "",
            "driver_name": r.get("driver_out") or r.get("driver_in") or "",
            "driver_phone": r.get("driver_phone_out") or r.get("driver_phone_in") or "",
            "remarks": r.get("yard") or r.get("operation_type") or ""
        }

        for col_idx, (key, _) in enumerate(template_columns, start_col):
            val = row_values.get(key, "")
            
            if isinstance(val, str) and "<" in val:
                val = re.sub(clean_tag_regex, '', val).strip()

            cell = ws.cell(row=current_row, column=col_idx)
            cell.font = data_font
            cell.border = border_all
            cell.alignment = Alignment(horizontal="center", vertical="center")

            if key == "qty" and val != "":
                cell.value = flt(val)
                cell.number_format = "#,##0.000"
            elif key in ["pallet_qty", "custom_truck_qty", "sr"] and val != "":
                cell.value = cint(val)
                cell.number_format = "0"
            else:
                cell.value = str(val) if val != "-" else ""

        ws.row_dimensions[current_row].height = 20
        sr_counter += 1
        current_row += 1

    truck_col_idx = start_col + [k for k, _ in template_columns].index("custom_truck_qty")
    truck_col_letter = get_column_letter(truck_col_idx)

    for so_name, (start_r, end_r) in so_row_ranges.items():
        if end_r > start_r:
            ws.merge_cells(f"{truck_col_letter}{start_r}:{truck_col_letter}{end_r}")
            ws[f"{truck_col_letter}{start_r}"].alignment = Alignment(horizontal="center", vertical="center")

    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        if col[0].column < start_col or col[0].column >= start_col + len(template_columns):
            continue
        max_len = max(len(str(cell.value or '')) for cell in col[1:])
        ws.column_dimensions[col_letter].width = max(max_len + 3, 11)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    frappe.response['filename'] = f"Truck_Dispatch_Template_{nowdate()}.xlsx"
    frappe.response['filecontent'] = output.getvalue()
    frappe.response['type'] = 'binary'