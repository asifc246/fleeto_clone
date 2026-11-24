# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import frappe
from frappe import _

def execute(filters=None):
    columns = get_columns()
    data = get_data(filters)
    return columns, data

def get_columns():
    return [
        {
            "label": _("Container / Entity"),
            "fieldname": "entity_name",
            "fieldtype": "Data",
            "width": 260
        },
        {
            "label": _("Reference Doc"),
            "fieldname": "reference_doc",
            "fieldtype": "Dynamic Link",
            "options": "reference_doctype",
            "width": 150
        },
        {
            "label": _("Waybill Type"),
            "fieldname": "waybill_type",
            "fieldtype": "Data",
            "width": 110
        },
        {
            "label": _("Status / Activity"),
            "fieldname": "status",
            "fieldtype": "Data",
            "width": 120
        },
        {
            "label": _("Posting Date"),
            "fieldname": "posting_date",
            "fieldtype": "Date",
            "width": 100
        },
        {
            "label": _("Vehicle / Driver"),
            "fieldname": "vehicle_driver",
            "fieldtype": "Data",
            "width": 160
        },
        {
            "label": _("Route (From -> To)"),
            "fieldname": "route",
            "fieldtype": "Data",
            "width": 230
        },
        {
            "label": _("Distance (KM)"),
            "fieldname": "distance_km",
            "fieldtype": "Float",
            "width": 95
        },
        {
            "label": _("Trip Rate (Revenue)"),
            "fieldname": "revenue",
            "fieldtype": "Currency",
            "width": 130
        },
        {
            "label": _("Diesel Expense"),
            "fieldname": "total_diesel",
            "fieldtype": "Currency",
            "width": 115
        },
        {
            "label": _("Trip Money"),
            "fieldname": "total_trip_money",
            "fieldtype": "Currency",
            "width": 115
        },
        {
            "label": _("Total Expenses"),
            "fieldname": "total_expenses",
            "fieldtype": "Currency",
            "width": 120
        },
        {
            "label": _("Net Profit"),
            "fieldname": "net_profit",
            "fieldtype": "Currency",
            "width": 130
        }
    ]

def get_data(filters):
    if not filters:
        filters = {}

    conditions = [
        "pw.docstatus < 2",
        "pw.waybill_type = 'Chargeable'"
    ]
    values = {}

    # فلتر نظام النقل DocType (Transportation System)
    if filters.get("transportation_system"):
        conditions.append("proj.custom_transportation_system = %(transportation_system)s")
        values["transportation_system"] = filters.get("transportation_system")

    if filters.get("company"):
        conditions.append("pw.company = %(company)s")
        values["company"] = filters.get("company")
    if filters.get("from_date"):
        conditions.append("pw.posting_date >= %(from_date)s")
        values["from_date"] = filters.get("from_date")
    if filters.get("to_date"):
        conditions.append("pw.posting_date <= %(to_date)s")
        values["to_date"] = filters.get("to_date")
    if filters.get("customer"):
        conditions.append("pw.customer = %(customer)s")
        values["customer"] = filters.get("customer")
    if filters.get("project"):
        conditions.append("pw.project = %(project)s")
        values["project"] = filters.get("project")

    where_clause = " AND ".join(conditions)

    # 1. استعلام بوالص الشحن الـ Chargeable
    chargeable_waybills = frappe.db.sql(f"""
        SELECT 
            pw.name, pw.posting_date, pw.customer, pw.project, pw.status, 
            pw.vehicle, pw.driver_name, pw.loading_location, pw.delivery_location, 
            pw.waybill_type, pw.total_trip_km,
            IFNULL(pw.diesel_final, IFNULL(pw.total_diesel_cost, 0)) as diesel_amt,
            IFNULL(pw.trip_money_final, IFNULL(pw.total_trip_amount, 0)) as trip_money_amt,
            IFNULL((
                SELECT SUM(mi.rate) 
                FROM `tabWaybill Monthly Item` mi 
                WHERE mi.parent = pw.name
            ), 0) as total_revenue
        FROM `tabProject Waybill` pw
        INNER JOIN `tabProject` proj ON proj.name = pw.project
        WHERE {where_clause}
        ORDER BY pw.posting_date DESC, pw.creation DESC
    """, values, as_dict=True)

    data = []

    for cwb in chargeable_waybills:
        cwb_node_id = cwb.name
        cwb_diesel = flt(cwb.diesel_amt)
        cwb_trip_money = flt(cwb.trip_money_amt)
        cwb_revenue = flt(cwb.total_revenue)
        cwb_expenses = cwb_diesel + cwb_trip_money
        cwb_profit = cwb_revenue - cwb_expenses

        # سطر البوليصة المفوترة (Root - Level 0)
        data.append({
            "node_id": cwb_node_id,
            "parent_node": None,
            "entity_name": cwb.name,
            "reference_doc": cwb.name,
            "reference_doctype": "Project Waybill",
            "waybill_type": cwb.waybill_type,
            "status": cwb.status,
            "posting_date": cwb.posting_date,
            "vehicle_driver": f"{cwb.vehicle or ''} / {cwb.driver_name or ''}".strip(" /"),
            "route": f"{cwb.loading_location or ''} -> {cwb.delivery_location or ''}".strip(" ->"),
            "distance_km": flt(cwb.total_trip_km),
            "revenue": cwb_revenue,
            "total_diesel": cwb_diesel,
            "total_trip_money": cwb_trip_money,
            "total_expenses": cwb_expenses,
            "net_profit": cwb_profit,
            "indent": 0
        })

        # جلب الحاويات المسجلة في البوليصة
        container_cond = ""
        c_params = {"parent": cwb.name}
        if filters.get("container_number"):
            container_cond = " AND (container_number LIKE %(cno)s OR name LIKE %(cno)s)"
            c_params["cno"] = f"%{filters.get('container_number')}%"

        containers = frappe.db.sql(f"""
            SELECT name, container_number, container_type, container_seal
            FROM `tabWaybill Container`
            WHERE parent = %(parent)s {container_cond}
            ORDER BY idx ASC
        """, c_params, as_dict=True)

        cont_count = len(containers) or 1

        for cont in containers:
            cont_num = cont.container_number or cont.name
            cont_node_id = f"{cwb_node_id}__{cont_num}"

            # توزيع إيراد ومصروف البوليصة الرئيسية بالتساوي على الحاويات إن وجدت أكثر من حاوية
            cont_share_revenue = cwb_revenue / cont_count
            cont_share_diesel = cwb_diesel / cont_count
            cont_share_trip_money = cwb_trip_money / cont_count

            # جلب البوالص المرتبطة بنفس الحاوية (Non-chargeable أو التابعة للمشروع)
            related_wbs = []
            if cont.container_number:
                related_wbs = frappe.db.sql("""
                    SELECT DISTINCT
                        pw.name, pw.posting_date, pw.status, pw.vehicle, pw.driver_name,
                        pw.loading_location, pw.delivery_location, pw.waybill_type, pw.total_trip_km,
                        IFNULL(pw.diesel_final, IFNULL(pw.total_diesel_cost, 0)) as diesel_amt,
                        IFNULL(pw.trip_money_final, IFNULL(pw.total_trip_amount, 0)) as trip_money_amt
                    FROM `tabProject Waybill` pw
                    INNER JOIN `tabWaybill Container` wc ON wc.parent = pw.name
                    WHERE pw.docstatus < 2
                      AND (wc.container_number = %(cno)s OR pw.connected_waybill = %(cwb)s)
                      AND pw.name != %(cwb)s
                    ORDER BY pw.posting_date ASC, pw.creation ASC
                """, {"cno": cont.container_number, "cwb": cwb.name}, as_dict=True)

            extra_diesel = sum(flt(r.diesel_amt) for r in related_wbs)
            extra_trip_money = sum(flt(r.trip_money_amt) for r in related_wbs)

            total_cont_diesel = cont_share_diesel + extra_diesel
            total_cont_trip_money = cont_share_trip_money + extra_trip_money
            total_cont_expenses = total_cont_diesel + total_cont_trip_money
            total_cont_profit = cont_share_revenue - total_cont_expenses

            # سطر الحاوية (Level 1)
            data.append({
                "node_id": cont_node_id,
                "parent_node": cwb_node_id,
                "entity_name": cont_num,
                "reference_doc": cont.name,
                "reference_doctype": "Waybill Container",
                "waybill_type": None,
                "status": f"Type: {cont.container_type or '-'}",
                "posting_date": None,
                "vehicle_driver": f"Seal: {cont.container_seal or '-'}",
                "route": "",
                "distance_km": 0,
                "revenue": cont_share_revenue,
                "total_diesel": total_cont_diesel,
                "total_trip_money": total_cont_trip_money,
                "total_expenses": total_cont_expenses,
                "net_profit": total_cont_profit,
                "indent": 1
            })

            # أرجل ومسار البوليصة المفوترة للحاوية (Level 2)
            add_route_legs(cwb, cont_node_id, data, indent_level=2)

            # البوالص الأخرى المرتبطة بنفس الحاوية (Level 2 Sub-Waybills)
            for rwb in related_wbs:
                rwb_node_id = f"{cont_node_id}__{rwb.name}"
                r_diesel = flt(rwb.diesel_amt)
                r_trip = flt(rwb.trip_money_amt)
                r_exp = r_diesel + r_trip

                data.append({
                    "node_id": rwb_node_id,
                    "parent_node": cont_node_id,
                    "entity_name": rwb.name,
                    "reference_doc": rwb.name,
                    "reference_doctype": "Project Waybill",
                    "waybill_type": rwb.waybill_type,
                    "status": rwb.status,
                    "posting_date": rwb.posting_date,
                    "vehicle_driver": f"{rwb.vehicle or ''} / {rwb.driver_name or ''}".strip(" /"),
                    "route": f"{rwb.loading_location or '-'} -> {rwb.delivery_location or '-'}",
                    "distance_km": flt(rwb.total_trip_km),
                    "revenue": 0,
                    "total_diesel": r_diesel,
                    "total_trip_money": r_trip,
                    "total_expenses": r_exp,
                    "net_profit": -r_exp,
                    "indent": 2
                })

                # أرجل ومسار البوليصة التابعة (Level 3)
                add_route_legs(rwb, rwb_node_id, data, indent_level=3)

    return data

def add_route_legs(wb, parent_node_id, data_list, indent_level):
    wb_name = wb.get("name") if isinstance(wb, dict) else wb.name
    wb_status = wb.get("status") if isinstance(wb, dict) else wb.status
    wb_posting_date = wb.get("posting_date") if isinstance(wb, dict) else wb.posting_date
    wb_vehicle = wb.get("vehicle") if isinstance(wb, dict) else getattr(wb, "vehicle", "-")
    wb_loading = wb.get("loading_location") if isinstance(wb, dict) else getattr(wb, "loading_location", "")
    wb_delivery = wb.get("delivery_location") if isinstance(wb, dict) else getattr(wb, "delivery_location", "")
    wb_km = flt(wb.get("total_trip_km") if isinstance(wb, dict) else getattr(wb, "total_trip_km", 0))
    wb_diesel = flt(wb.get("diesel_amt") if isinstance(wb, dict) else getattr(wb, "diesel_amt", 0))
    wb_trip = flt(wb.get("trip_money_amt") if isinstance(wb, dict) else getattr(wb, "trip_money_amt", 0))

    legs = frappe.db.sql("""
        SELECT 
            idx, route_name, loading, off_loading, km, 
            activity, IFNULL(diesel_amount, 0) as diesel_amount, 
            IFNULL(trip_amount, 0) as trip_amount
        FROM `tabRoute Details`
        WHERE parent = %s
        ORDER BY idx ASC
    """, (wb_name,), as_dict=True)

    if legs:
        for leg in legs:
            leg_label = f"Leg-{leg.idx}" if not leg.activity else f"Leg-{leg.idx} ({leg.activity})"
            leg_node_id = f"{parent_node_id}__leg_{leg.idx}"
            d_amt = flt(leg.diesel_amount)
            t_amt = flt(leg.trip_amount)

            data_list.append({
                "node_id": leg_node_id,
                "parent_node": parent_node_id,
                "entity_name": leg_label,
                "reference_doc": None,
                "reference_doctype": None,
                "waybill_type": None,
                "status": leg.activity or "Completed",
                "posting_date": None,
                "vehicle_driver": leg.route_name or "",
                "route": f"{leg.loading or '-'} -> {leg.off_loading or '-'}",
                "distance_km": flt(leg.km),
                "revenue": 0,
                "total_diesel": d_amt,
                "total_trip_money": t_amt,
                "total_expenses": d_amt + t_amt,
                "net_profit": -(d_amt + t_amt),
                "indent": indent_level
            })
    else:
        if wb_loading or wb_delivery:
            data_list.append({
                "node_id": f"{parent_node_id}__direct",
                "parent_node": parent_node_id,
                "entity_name": "Direct Leg",
                "reference_doc": None,
                "reference_doctype": None,
                "waybill_type": None,
                "status": wb_status,
                "posting_date": wb_posting_date,
                "vehicle_driver": wb_vehicle or "-",
                "route": f"{wb_loading or '-'} -> {wb_delivery or '-'}",
                "distance_km": wb_km,
                "revenue": 0,
                "total_diesel": wb_diesel,
                "total_trip_money": wb_trip,
                "total_expenses": wb_diesel + wb_trip,
                "net_profit": -(wb_diesel + wb_trip),
                "indent": indent_level
            })

def flt(val):
    try:
        return float(val or 0.0)
    except (ValueError, TypeError):
        return 0.0