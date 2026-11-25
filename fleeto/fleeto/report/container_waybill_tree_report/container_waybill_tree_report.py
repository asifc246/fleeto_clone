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
            "label": _("Container / Route / Trip"),
            "fieldname": "entity_name",
            "fieldtype": "Data",
            "width": 290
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
            "width": 120
        },
        {
            "label": _("Waybill Status"),
            "fieldname": "waybill_status",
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
            "label": _("Vehicle"),
            "fieldname": "vehicle",
            "fieldtype": "Link",
            "options": "Vehicle",
            "width": 130
        },
        {
            "label": _("Route (From -> To)"),
            "fieldname": "route",
            "fieldtype": "Data",
            "width": 260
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

    conditions = ["pw.docstatus < 2"]
    values = {}

    if filters.get("waybill_type"):
        conditions.append("pw.waybill_type = %(waybill_type)s")
        values["waybill_type"] = filters.get("waybill_type")

    # فلتر Customer PO / Order Number
    if filters.get("customer_po"):
        conditions.append("pw.customer_po LIKE %(customer_po)s")
        values["customer_po"] = f"%{filters.get('customer_po').strip()}%"

    has_container_filter = bool(filters.get("container_number") and filters.get("container_number").strip())
    if has_container_filter:
        conditions.append("""
            (
                EXISTS (
                    SELECT 1 FROM `tabWaybill Container` wc 
                    WHERE wc.parent = pw.name 
                      AND (wc.container_number LIKE %(cno)s OR wc.name LIKE %(cno)s)
                )
                OR
                EXISTS (
                    SELECT 1 FROM `tabWaybill Monthly Item` mi 
                    WHERE mi.parent = pw.name 
                      AND (mi.container_number LIKE %(cno)s OR mi.name LIKE %(cno)s)
                )
            )
        """)
        values["cno"] = f"%{filters.get('container_number').strip()}%"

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

    primary_waybills = frappe.db.sql(f"""
        SELECT 
            pw.name, pw.posting_date, pw.customer, pw.project, pw.status, 
            pw.vehicle, pw.driver_name, pw.loading_location, pw.delivery_location, 
            pw.waybill_type, pw.total_trip_km, pw.customer_po,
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

    for cwb in primary_waybills:
        cwb_node_id = cwb.name
        cwb_diesel = flt(cwb.diesel_amt)
        cwb_trip_money = flt(cwb.trip_money_amt)
        cwb_revenue = flt(cwb.total_revenue)

        # استعلام دمج الحاويات من الجداول التابعة
        c_filter_sql = ""
        c_params = {"parent": cwb.name}
        if has_container_filter:
            c_filter_sql = " AND container_number LIKE %(cno)s"
            c_params["cno"] = f"%{filters.get('container_number').strip()}%"

        containers = frappe.db.sql(f"""
            SELECT 
                container_number,
                MAX(container_type) as container_type,
                MAX(container_seal) as container_seal,
                SUM(item_rate) as item_rate
            FROM (
                SELECT 
                    container_number, 
                    container_type, 
                    container_seal,
                    0 as item_rate
                FROM `tabWaybill Container`
                WHERE parent = %(parent)s AND IFNULL(container_number, '') != ''

                UNION ALL

                SELECT 
                    container_number, 
                    container_type, 
                    '' as container_seal,
                    IFNULL(rate, 0) as item_rate
                FROM `tabWaybill Monthly Item`
                WHERE parent = %(parent)s AND IFNULL(container_number, '') != ''
            ) unified_containers
            WHERE 1=1 {c_filter_sql}
            GROUP BY container_number
        """, c_params, as_dict=True)

        if has_container_filter and not containers:
            continue

        # جمع مصاريف البوالص غير المفوترة المرتبطة بكافة حاويات هذه البوليصة لحساب ربح الرأس
        all_related_expenses = 0
        container_data_cache = {}

        for cont in containers:
            c_num = cont.container_number
            related_wbs = frappe.db.sql("""
                SELECT DISTINCT
                    pw.name, pw.posting_date, pw.status, pw.vehicle,
                    pw.loading_location, pw.delivery_location, pw.waybill_type, pw.total_trip_km,
                    IFNULL(pw.diesel_final, IFNULL(pw.total_diesel_cost, 0)) as diesel_amt,
                    IFNULL(pw.trip_money_final, IFNULL(pw.total_trip_amount, 0)) as trip_money_amt
                FROM `tabProject Waybill` pw
                LEFT JOIN `tabWaybill Container` wc ON wc.parent = pw.name
                LEFT JOIN `tabWaybill Monthly Item` mi ON mi.parent = pw.name
                WHERE pw.docstatus < 2
                  AND pw.waybill_type = 'Non-chargeable'
                  AND (wc.container_number = %(cno)s OR mi.container_number = %(cno)s OR pw.connected_waybill = %(cwb)s)
                  AND pw.name != %(cwb)s
                ORDER BY pw.posting_date ASC, pw.creation ASC
            """, {"cno": c_num, "cwb": cwb.name}, as_dict=True)

            container_data_cache[c_num] = related_wbs
            for r in related_wbs:
                all_related_expenses += flt(r.diesel_amt) + flt(r.trip_money_amt)

        # صافي الربح يحسب فقط للبوليصة الـ Chargeable
        cwb_total_expenses = cwb_diesel + cwb_trip_money + all_related_expenses
        cwb_profit = (cwb_revenue - cwb_total_expenses) if cwb.waybill_type == "Chargeable" else None

        # المستوى 0: البوليصة الأساسية (يظهر فيها Net Profit فقط إذا كانت Chargeable)
        data.append({
            "node_id": cwb_node_id,
            "parent_node": None,
            "entity_name": cwb.name,
            "reference_doc": cwb.name,
            "reference_doctype": "Project Waybill",
            "waybill_type": cwb.waybill_type,
            "waybill_status": cwb.status,
            "posting_date": cwb.posting_date,
            "vehicle": None,
            "route": f"{cwb.loading_location or ''} -> {cwb.delivery_location or ''}".strip(" ->"),
            "distance_km": flt(cwb.total_trip_km),
            "revenue": cwb_revenue,
            "total_diesel": cwb_diesel,
            "total_trip_money": cwb_trip_money,
            "total_expenses": cwb_diesel + cwb_trip_money,
            "net_profit": cwb_profit,  # يظهر هنا فقط
            "indent": 0
        })

        cont_count = len(containers) or 1

        if not containers:
            legs = frappe.db.sql("""
                SELECT 
                    idx, route_name, loading, off_loading, km, 
                    activity, IFNULL(diesel_amount, 0) as diesel_amount, 
                    IFNULL(trip_amount, 0) as trip_amount
                FROM `tabRoute Details`
                WHERE parent = %s
                ORDER BY idx ASC
            """, (cwb.name,), as_dict=True)

            for leg in legs:
                leg_label = f"Leg-{leg.idx}: {leg.activity}" if leg.activity else f"Leg-{leg.idx}"
                d_amt = flt(leg.diesel_amount)
                t_amt = flt(leg.trip_amount)
                data.append({
                    "node_id": f"{cwb_node_id}__direct_leg_{leg.idx}",
                    "parent_node": cwb_node_id,
                    "entity_name": leg_label,
                    "reference_doc": None,
                    "reference_doctype": None,
                    "waybill_type": None,
                    "waybill_status": None,
                    "posting_date": None,
                    "vehicle": None,
                    "route": f"{leg.loading or '-'} -> {leg.off_loading or '-'}",
                    "distance_km": flt(leg.km),
                    "revenue": 0,
                    "total_diesel": d_amt,
                    "total_trip_money": t_amt,
                    "total_expenses": d_amt + t_amt,
                    "net_profit": None,  # بدون صافي ربح
                    "indent": 1
                })
            continue

        for cont in containers:
            cont_num = cont.container_number
            cont_node_id = f"{cwb_node_id}__{cont_num}"

            cont_share_diesel = cwb_diesel / cont_count
            cont_share_trip_money = cwb_trip_money / cont_count

            related_wbs = container_data_cache.get(cont_num, [])
            extra_diesel = sum(flt(r.diesel_amt) for r in related_wbs)
            extra_trip_money = sum(flt(r.trip_money_amt) for r in related_wbs)

            total_cont_diesel = cont_share_diesel + extra_diesel
            total_cont_trip_money = cont_share_trip_money + extra_trip_money
            total_cont_expenses = total_cont_diesel + total_cont_trip_money

            cont_label = f"{cont_num} ({cont.container_type})" if cont.container_type else cont_num
            
            # المستوى 1: الحاوية (عبارة عن مصاريف فقط - لا ربح)
            data.append({
                "node_id": cont_node_id,
                "parent_node": cwb_node_id,
                "entity_name": cont_label,
                "reference_doc": None,
                "reference_doctype": None,
                "waybill_type": None,
                "waybill_status": None,
                "posting_date": None,
                "vehicle": None,
                "route": "",
                "distance_km": 0,
                "revenue": 0,  # تفريغ الإيراد ليكون فقط في الرأس
                "total_diesel": total_cont_diesel,
                "total_trip_money": total_cont_trip_money,
                "total_expenses": total_cont_expenses,
                "net_profit": None,  # بدون صافي ربح
                "indent": 1
            })

            legs = frappe.db.sql("""
                SELECT 
                    idx, route_name, loading, off_loading, km, 
                    activity, IFNULL(diesel_amount, 0) as diesel_amount, 
                    IFNULL(trip_amount, 0) as trip_amount
                FROM `tabRoute Details`
                WHERE parent = %s
                ORDER BY idx ASC
            """, (cwb.name,), as_dict=True)

            assigned_wbs = set()

            if legs:
                for leg in legs:
                    leg_label = f"Leg-{leg.idx}: {leg.activity}" if leg.activity else f"Leg-{leg.idx}"
                    leg_node_id = f"{cont_node_id}__leg_{leg.idx}"
                    d_amt = flt(leg.diesel_amount)
                    t_amt = flt(leg.trip_amount)

                    # المستوى 2: الخطوة المخططة
                    data.append({
                        "node_id": leg_node_id,
                        "parent_node": cont_node_id,
                        "entity_name": leg_label,
                        "reference_doc": None,
                        "reference_doctype": None,
                        "waybill_type": None,
                        "waybill_status": None,
                        "posting_date": None,
                        "vehicle": None,
                        "route": f"{leg.loading or '-'} -> {leg.off_loading or '-'}",
                        "distance_km": flt(leg.km),
                        "revenue": 0,
                        "total_diesel": d_amt,
                        "total_trip_money": t_amt,
                        "total_expenses": d_amt + t_amt,
                        "net_profit": None,  # مصاريف فقط
                        "indent": 2
                    })

                    matched_wb = None
                    for rwb in related_wbs:
                        if rwb.name in assigned_wbs:
                            continue

                        rwb_match = frappe.db.sql("""
                            SELECT 1 FROM `tabRoute Details`
                            WHERE parent = %s AND (
                                activity = %s 
                                OR (loading = %s AND off_loading = %s)
                            ) LIMIT 1
                        """, (rwb.name, leg.activity, leg.loading, leg.off_loading))

                        if rwb_match or (rwb.loading_location == leg.loading and rwb.delivery_location == leg.off_loading):
                            matched_wb = rwb
                            assigned_wbs.add(rwb.name)
                            break

                    if matched_wb:
                        r_diesel = flt(matched_wb.diesel_amt)
                        r_trip = flt(matched_wb.trip_money_amt)
                        r_exp = r_diesel + r_trip

                        # المستوى 3: البوليصة المنفذة Non-chargeable (مصاريف فقط)
                        data.append({
                            "node_id": f"{leg_node_id}__{matched_wb.name}",
                            "parent_node": leg_node_id,
                            "entity_name": matched_wb.name,
                            "reference_doc": matched_wb.name,
                            "reference_doctype": "Project Waybill",
                            "waybill_type": matched_wb.waybill_type,
                            "waybill_status": matched_wb.status,
                            "posting_date": matched_wb.posting_date,
                            "vehicle": matched_wb.vehicle,
                            "route": f"{matched_wb.loading_location or '-'} -> {matched_wb.delivery_location or '-'}",
                            "distance_km": flt(matched_wb.total_trip_km),
                            "revenue": 0,
                            "total_diesel": r_diesel,
                            "total_trip_money": r_trip,
                            "total_expenses": r_exp,
                            "net_profit": None,  # مصاريف فقط
                            "indent": 3
                        })
                    else:
                        data.append({
                            "node_id": f"{leg_node_id}__unassigned",
                            "parent_node": leg_node_id,
                            "entity_name": _("لم يكتمل / Not Executed"),
                            "reference_doc": None,
                            "reference_doctype": None,
                            "waybill_type": None,
                            "waybill_status": _("Pending Execution"),
                            "posting_date": None,
                            "vehicle": None,
                            "route": "-",
                            "distance_km": 0,
                            "revenue": 0,
                            "total_diesel": 0,
                            "total_trip_money": 0,
                            "total_expenses": 0,
                            "net_profit": None,
                            "indent": 3
                        })

            remaining_wbs = [r for r in related_wbs if r.name not in assigned_wbs]
            for rem_wb in remaining_wbs:
                r_diesel = flt(rem_wb.diesel_amt)
                r_trip = flt(rem_wb.trip_money_amt)
                r_exp = r_diesel + r_trip
                data.append({
                    "node_id": f"{cont_node_id}__{rem_wb.name}",
                    "parent_node": cont_node_id,
                    "entity_name": rem_wb.name,
                    "reference_doc": rem_wb.name,
                    "reference_doctype": "Project Waybill",
                    "waybill_type": rem_wb.waybill_type,
                    "waybill_status": rem_wb.status,
                    "posting_date": rem_wb.posting_date,
                    "vehicle": rem_wb.vehicle,
                    "route": f"{rem_wb.loading_location or '-'} -> {rem_wb.delivery_location or '-'}",
                    "distance_km": flt(rem_wb.total_trip_km),
                    "revenue": 0,
                    "total_diesel": r_diesel,
                    "total_trip_money": r_trip,
                    "total_expenses": r_exp,
                    "net_profit": None,  # مصاريف فقط
                    "indent": 2
                })

    return data

def flt(val):
    try:
        return float(val or 0.0)
    except (ValueError, TypeError):
        return 0.0