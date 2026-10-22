# import frappe
# from frappe.utils import flt, cint

# @frappe.whitelist()
# def get_booking_report_data(from_date=None, to_date=None, customer=None, search_term=None):
#     conditions = ["so.docstatus < 2"]
#     values = {}

#     if from_date and to_date:
#         conditions.append("so.transaction_date BETWEEN %(from_date)s AND %(to_date)s")
#         values["from_date"] = from_date
#         values["to_date"] = to_date

#     if customer:
#         conditions.append("(so.customer LIKE %(customer)s OR so.customer_name LIKE %(customer)s)")
#         values["customer"] = f"%{customer}%"

#     if search_term:
#         conditions.append("""(
#             so.name LIKE %(search)s 
#             OR so.custom_order_number_or_cro_number LIKE %(search)s 
#             OR so.custom_booking_project LIKE %(search)s
#         )""")
#         values["search"] = f"%{search_term}%"

#     where_clause = " AND ".join(conditions)

#     # 1. Fetch Sales Orders (Bookings)
#     orders = frappe.db.sql(f"""
#         SELECT
#             so.name,
#             so.transaction_date,
#             so.custom_booking_project,
#             so.customer_name,
#             so.custom_order_number_or_cro_number,
#             so.custom_container_qty,
#             so.custom_truck_qty,
#             so.custom_trailer_type,
#             so.custom_material
#         FROM `tabSales Order` so
#         WHERE {where_clause}
#         ORDER BY so.transaction_date DESC
#     """, values, as_dict=True)

#     if not orders:
#         return {"rows": [], "kpis": {"total": 0, "est": 0, "cmpl": 0, "bal": 0, "pct": 0, "done_count": 0}}

#     order_names = [o.name for o in orders]

#     # 2. Fetch Routes per Order (POL / POD / Activity)
#     routes = frappe.get_all(
#         "Booking Route Details",
#         filters={"parent": ["in", order_names]},
#         fields=["parent", "loading", "off_loading", "activity"]
#     )
#     route_map = {}
#     for r in routes:
#         if r.parent not in route_map:
#             route_map[r.parent] = r

#     # 3. Fetch Completed Waybill counts grouped by booking_number
#     waybills = frappe.db.sql("""
#         SELECT 
#             booking_number,
#             COUNT(name) as total_trips,
#             SUM(CASE WHEN docstatus = 1 THEN 1 ELSE 0 END) as completed_trips
#         FROM `tabProject Waybill`
#         WHERE booking_number IN %(orders)s AND status != 'Cancelled'
#         GROUP BY booking_number
#     """, {"orders": tuple(order_names)}, as_dict=True)

#     waybill_map = {w.booking_number: cint(w.completed_trips) for w in waybills}

#     # 4. Construct Row Data and KPIs
#     total_est = 0
#     total_cmpl = 0
#     done_orders_count = 0
#     formatted_rows = []

#     for o in orders:
#         # Determine Estimated quantity (containers or trucks)
#         est = cint(o.custom_container_qty) or cint(o.custom_truck_qty) or 1
#         cmpl = waybill_map.get(o.name, 0)
#         bal = max(0, est - cmpl)
#         pct = round((cmpl / est) * 100) if est > 0 else 0

#         route = route_map.get(o.name, {})

#         if cmpl == 0:
#             kind = "not"
#             status_label = "NOT STARTED"
#             pill_bg, pill_fg = "#e9eef3", "#3d4b59"
#             bar_color = "#9aa5af"
#         elif bal == 0:
#             kind = "done"
#             status_label = "COMPLETED"
#             pill_bg, pill_fg = "#e4f5e9", "#14653a"
#             bar_color = "#16a34a"
#             done_orders_count += 1
#         else:
#             kind = "prog"
#             status_label = "IN PROGRESS"
#             pill_bg, pill_fg = "#fff3d6", "#7a4b00"
#             bar_color = "#d98e04"

#         total_est += est
#         total_cmpl += cmpl

#         formatted_rows.append({
#             "name": o.name,
#             "kind": kind,
#             "status_label": status_label,
#             "pill_bg": pill_bg,
#             "pill_fg": pill_fg,
#             "order": o.custom_order_number_or_cro_number or o.name,
#             "rcv": str(o.transaction_date),
#             "file": o.custom_booking_project or "-",
#             "cust": o.customer_name or "-",
#             "act": route.get("activity", "Full Container"),
#             "pol": route.get("loading", "-"),
#             "pod": route.get("off_loading", "-"),
#             "cargo": o.custom_material or o.custom_trailer_type or "BULK",
#             "est": est,
#             "cmpl": cmpl,
#             "bal": bal,
#             "pct": min(pct, 100),
#             "bar_color": bar_color,
#             "bal_bg": "#fde7ef" if bal > 0 else "#e4f5e9",
#             "bal_fg": "#8f1d49" if bal > 0 else "#14653a",
#             "row_bg": "#f6fbf7" if kind == "done" else "#ffffff"
#         })

#     return {
#         "rows": formatted_rows,
#         "kpis": {
#             "total": len(orders),
#             "est": total_est,
#             "cmpl": total_cmpl,
#             "bal": max(0, total_est - total_cmpl),
#             "pct": round((total_cmpl / total_est) * 100) if total_est > 0 else 0,
#             "done_count": done_orders_count
#         }
#     }

# import frappe
# from frappe.utils import cint, format_date

# @frappe.whitelist()
# def get_booking_report_data(
#     from_date=None, 
#     to_date=None, 
#     customer=None, 
#     project=None,
#     operation_type=None,
#     loading=None,
#     off_loading=None,
#     search_term=None,
#     limit=200
# ):
#     """
#     Fetches filtered Sales Orders and calculates booking logistics KPIs,
#     multi-leg route summaries, and waybill trip completions.
#     """
#     conditions = ["so.docstatus < 2"]
#     values = {}

#     # 1. Flexible Date Filtering
#     if from_date and to_date:
#         conditions.append("so.transaction_date BETWEEN %(from_date)s AND %(to_date)s")
#         values["from_date"] = from_date
#         values["to_date"] = to_date
#     elif from_date:
#         conditions.append("so.transaction_date >= %(from_date)s")
#         values["from_date"] = from_date
#     elif to_date:
#         conditions.append("so.transaction_date <= %(to_date)s")
#         values["to_date"] = to_date

#     # 2. Customer Filter (Exact match on Customer DocType ID or LIKE on Customer Name)
#     if customer:
#         conditions.append("(so.customer = %(customer)s OR so.customer_name LIKE %(customer_like)s)")
#         values["customer"] = customer
#         values["customer_like"] = f"%{customer}%"

#     # 3. Project Filter (Exact match on Project DocType ID or LIKE on Project Name)
#     if project:
#         conditions.append("""(
#             so.custom_booking_project = %(project)s 
#             OR so.custom_project_name LIKE %(project_like)s
#             OR so.project = %(project)s
#         )""")
#         values["project"] = project
#         values["project_like"] = f"%{project}%"

#     # 4. Operation Type (Select field: exact match on header or child route activity)
#     if operation_type:
#         conditions.append("""(
#             so.custom_operation_type = %(operation_type)s 
#             OR EXISTS (
#                 SELECT 1 FROM `tabBooking Route Details` brd
#                 WHERE brd.parent = so.name AND brd.activity = %(operation_type)s
#             )
#         )""")
#         values["operation_type"] = operation_type

#     # 5. Loading (POL) - Matches header custom_pol OR route leg loading
#     if loading:
#         conditions.append("""(
#             so.custom_pol LIKE %(loading)s
#             OR EXISTS (
#                 SELECT 1 FROM `tabBooking Route Details` brd
#                 WHERE brd.parent = so.name AND brd.loading LIKE %(loading)s
#             )
#         )""")
#         values["loading"] = f"%{loading}%"

#     # 6. Off-Loading (POD) - Matches route leg off-loading
#     if off_loading:
#         conditions.append("""EXISTS (
#             SELECT 1 FROM `tabBooking Route Details` brd
#             WHERE brd.parent = so.name AND brd.off_loading LIKE %(off_loading)s
#         )""")
#         values["off_loading"] = f"%{off_loading}%"

#     # 7. Global Search (CRO, SO Name, Project, Shipping Line)
#     if search_term:
#         conditions.append("""(
#             so.name LIKE %(search)s 
#             OR so.custom_order_number_or_cro_number LIKE %(search)s 
#             OR so.custom_booking_project LIKE %(search)s
#             OR so.custom_project_name LIKE %(search)s
#             OR so.custom_shipping_line LIKE %(search)s
#         )""")
#         values["search"] = f"%{search_term}%"

#     where_clause = " AND ".join(conditions)
#     values["limit"] = cint(limit) or 200

#     # 8. Fetch Sales Orders (Bookings)
#     orders = frappe.db.sql(f"""
#         SELECT
#             so.name,
#             so.transaction_date,
#             so.custom_booking_project,
#             so.custom_project_name,
#             so.customer,
#             so.customer_name,
#             so.custom_order_number_or_cro_number,
#             so.custom_operation_type,
#             so.custom_container_qty,
#             so.custom_container_type,
#             so.custom_truck_qty,
#             so.custom_trailer_type,
#             so.custom_material,
#             so.custom_shipping_line,
#             so.custom_pol
#         FROM `tabSales Order` so
#         WHERE {where_clause}
#         ORDER BY so.transaction_date DESC
#         LIMIT %(limit)s
#     """, values, as_dict=True)

#     if not orders:
#         return {
#             "rows": [],
#             "kpis": {"total": 0, "est": 0, "cmpl": 0, "bal": 0, "pct": 0, "done_count": 0}
#         }

#     order_names = [o.name for o in orders]

#     # 9. Fetch Multi-leg Routes (ordered by idx)
#     routes = frappe.get_all(
#         "Booking Route Details",
#         filters={"parent": ["in", order_names], "parentfield": "custom_route_details"},
#         fields=["parent", "loading", "off_loading", "activity", "idx"],
#         order_by="idx asc"
#     )
    
#     order_routes = {}
#     for r in routes:
#         order_routes.setdefault(r.parent, []).append(r)

#     # 10. Fetch Completed Waybill counts grouped by booking_number
#     waybills = frappe.db.sql("""
#         SELECT 
#             booking_number,
#             COUNT(name) as total_trips,
#             SUM(CASE WHEN docstatus = 1 THEN 1 ELSE 0 END) as completed_trips
#         FROM `tabProject Waybill`
#         WHERE booking_number IN %(orders)s AND docstatus < 2
#         GROUP BY booking_number
#     """, {"orders": tuple(order_names)}, as_dict=True)

#     waybill_map = {w.booking_number: cint(w.completed_trips) for w in waybills}

#     # 11. Aggregate Metrics and Format Rows
#     total_est = 0
#     total_cmpl = 0
#     total_bal = 0
#     done_orders_count = 0
#     formatted_rows = []

#     for o in orders:
#         est = cint(o.custom_container_qty) or cint(o.custom_truck_qty) or 1
#         cmpl = waybill_map.get(o.name, 0)
#         bal = max(0, est - cmpl)
#         pct = round((cmpl / est) * 100) if est > 0 else 0

#         # Multi-leg route resolution
#         r_list = order_routes.get(o.name, [])
#         first_leg = r_list[0] if r_list else {}
#         last_leg = r_list[-1] if r_list else {}

#         pol = first_leg.get("loading") or o.custom_pol or "-"
#         pod = last_leg.get("off_loading") or "-"
#         leg_count = len(r_list)

#         # Status categorization
#         if cmpl == 0:
#             kind = "not"
#             status_label = "NOT STARTED"
#             pill_bg, pill_fg = "#e9eef3", "#3d4b59"
#             bar_color = "#9aa5af"
#         elif bal == 0:
#             kind = "done"
#             status_label = "COMPLETED"
#             pill_bg, pill_fg = "#e4f5e9", "#14653a"
#             bar_color = "#16a34a"
#             done_orders_count += 1
#         else:
#             kind = "prog"
#             status_label = "IN PROGRESS"
#             pill_bg, pill_fg = "#fff3d6", "#7a4b00"
#             bar_color = "#d98e04"

#         total_est += est
#         total_cmpl += cmpl
#         total_bal += bal

#         # Cargo descriptor
#         cargo_type = o.custom_container_type or o.custom_trailer_type or o.custom_material or "BULK"
#         cargo_desc = f"{cargo_type} ({o.custom_shipping_line})" if o.custom_shipping_line else cargo_type

#         formatted_rows.append({
#             "name": o.name,
#             "kind": kind,
#             "status_label": status_label,
#             "pill_bg": pill_bg,
#             "pill_fg": pill_fg,
#             "order": o.custom_order_number_or_cro_number or o.name,
#             "rcv": format_date(o.transaction_date) if o.transaction_date else "-",
#             "project_name": o.custom_project_name or o.custom_booking_project or "-",
#             "project_code": o.custom_booking_project or "",
#             "cust_id": o.customer or "",
#             "cust": o.customer_name or o.customer or "-",
#             "act": o.custom_operation_type or (first_leg.get("activity") if first_leg else "Full Container"),
#             "pol": pol,
#             "pod": pod,
#             "leg_count": leg_count,
#             "cargo": cargo_desc,
#             "est": est,
#             "cmpl": cmpl,
#             "bal": bal,
#             "pct": min(pct, 100),
#             "bar_color": bar_color,
#             "bal_bg": "#fde7ef" if bal > 0 else "#e4f5e9",
#             "bal_fg": "#8f1d49" if bal > 0 else "#14653a",
#             "row_bg": "#f6fbf7" if kind == "done" else "#ffffff"
#         })

#     return {
#         "rows": formatted_rows,
#         "kpis": {
#             "total": len(orders),
#             "est": total_est,
#             "cmpl": total_cmpl,
#             "bal": total_bal,
#             "pct": round((total_cmpl / total_est) * 100) if total_est > 0 else 0,
#             "done_count": done_orders_count
#         }
#     }

import frappe
from collections import Counter
from frappe.utils import cint, format_date

# True  -> waybills with docstatus 0 or 1 count as completed (same as Material Booking Summary report)
# False -> only submitted waybills (docstatus 1) count
COUNT_DRAFT_WAYBILLS = True


def _material_key(unique_name, material, customer_name):
    """Match key between booking material rows and waybill material rows."""
    u = (unique_name or "").strip()
    if u:
        return ("U", u)
    return ("M", f"{(material or '').strip().upper()}::{(customer_name or '').strip().upper()}")


def _classify(movement, mat_in=0, mat_out=0):
    """Returns (is_in, is_out). Direct counts as both."""
    m = (movement or "").strip().lower()
    mat_in, mat_out = cint(mat_in), cint(mat_out)
    direct = m == "direct" or (mat_in == 1 and mat_out == 1)
    is_in = direct or (mat_in == 1 and mat_out == 0) or ("in" in m and "out" not in m)
    is_out = direct or (mat_out == 1 and mat_in == 0) or ("out" in m and "in" not in m)
    return is_in, is_out


def _count_done(hits_map, booking, mats):
    """Count booking material rows that have a matching waybill hit."""
    used = Counter()
    done = 0
    for m in mats:
        key = _material_key(m.unique_name, m.material, m.customer_name)
        n = len(hits_map.get((booking, key), ()))
        if key[0] == "U":
            ok = n > 0
        else:
            # same material+customer without unique_name: consume one waybill per row
            ok = n > used[key]
            if ok:
                used[key] += 1
        if ok:
            done += 1
    return done


@frappe.whitelist()
def get_booking_report_data(
    from_date=None,
    to_date=None,
    customer=None,
    project=None,
    operation_type=None,
    loading=None,
    off_loading=None,
    search_term=None,
    limit=200
):
    """
    Fetches filtered Sales Orders and calculates booking KPIs using material-level
    waybill matching (separate Material In / Material Out / Direct), the same way
    as the Material Booking Summary report.
    """
    conditions = ["so.docstatus < 2"]
    values = {}

    # 1. Date filter
    if from_date and to_date:
        conditions.append("so.transaction_date BETWEEN %(from_date)s AND %(to_date)s")
        values["from_date"] = from_date
        values["to_date"] = to_date
    elif from_date:
        conditions.append("so.transaction_date >= %(from_date)s")
        values["from_date"] = from_date
    elif to_date:
        conditions.append("so.transaction_date <= %(to_date)s")
        values["to_date"] = to_date

    # 2. Customer
    if customer:
        conditions.append("(so.customer = %(customer)s OR so.customer_name LIKE %(customer_like)s)")
        values["customer"] = customer
        values["customer_like"] = f"%{customer}%"

    # 3. Project
    if project:
        conditions.append("""(
            so.custom_booking_project = %(project)s
            OR so.custom_project_name LIKE %(project_like)s
            OR so.project = %(project)s
        )""")
        values["project"] = project
        values["project_like"] = f"%{project}%"

    # 4. Operation type
    if operation_type:
        conditions.append("""(
            so.custom_operation_type = %(operation_type)s
            OR EXISTS (
                SELECT 1 FROM `tabBooking Route Details` brd
                WHERE brd.parent = so.name AND brd.activity = %(operation_type)s
            )
        )""")
        values["operation_type"] = operation_type

    # 5. Loading (POL)
    if loading:
        conditions.append("""(
            so.custom_pol LIKE %(loading)s
            OR EXISTS (
                SELECT 1 FROM `tabBooking Route Details` brd
                WHERE brd.parent = so.name AND brd.loading LIKE %(loading)s
            )
        )""")
        values["loading"] = f"%{loading}%"

    # 6. Off-loading (POD)
    if off_loading:
        conditions.append("""EXISTS (
            SELECT 1 FROM `tabBooking Route Details` brd
            WHERE brd.parent = so.name AND brd.off_loading LIKE %(off_loading)s
        )""")
        values["off_loading"] = f"%{off_loading}%"

    # 7. Global search
    if search_term:
        conditions.append("""(
            so.name LIKE %(search)s
            OR so.custom_order_number_or_cro_number LIKE %(search)s
            OR so.custom_booking_project LIKE %(search)s
            OR so.custom_project_name LIKE %(search)s
            OR so.custom_shipping_line LIKE %(search)s
        )""")
        values["search"] = f"%{search_term}%"

    where_clause = " AND ".join(conditions)
    values["limit"] = cint(limit) or 200

    # 8. Sales Orders
    orders = frappe.db.sql(f"""
        SELECT
            so.name,
            so.transaction_date,
            so.custom_booking_project,
            so.custom_project_name,
            so.customer,
            so.customer_name,
            so.custom_order_number_or_cro_number,
            so.custom_operation_type,
            so.custom_container_qty,
            so.custom_container_type,
            so.custom_truck_qty,
            so.custom_trailer_type,
            so.custom_material,
            so.custom_shipping_line,
            so.custom_pol
        FROM `tabSales Order` so
        WHERE {where_clause}
        ORDER BY so.transaction_date DESC
        LIMIT %(limit)s
    """, values, as_dict=True)

    empty_kpis = {
        "total": 0, "est": 0, "in_cmpl": 0, "out_cmpl": 0, "cmpl": 0,
        "bal": 0, "pct": 0, "in_pct": 0, "out_pct": 0, "done_count": 0
    }
    if not orders:
        return {"rows": [], "kpis": empty_kpis}

    order_names = [o.name for o in orders]

    # 9. Route legs
    routes = frappe.get_all(
        "Booking Route Details",
        filters={"parent": ["in", order_names], "parentfield": "custom_route_details"},
        fields=["parent", "loading", "off_loading", "activity", "idx"],
        order_by="idx asc"
    )
    order_routes = {}
    for r in routes:
        order_routes.setdefault(r.parent, []).append(r)

    # 10. Booking materials (defines Estimated count)
    materials = frappe.get_all(
        "Booking Material Details",
        filters={"parent": ["in", order_names], "parenttype": "Sales Order"},
        fields=["parent", "material", "customer_name", "unique_name", "idx"],
        order_by="idx asc"
    )
    mat_map = {}
    for m in materials:
        mat_map.setdefault(m.parent, []).append(m)

    # 11. Waybills
    min_docstatus = 0 if COUNT_DRAFT_WAYBILLS else 1
    waybills = frappe.db.sql("""
        SELECT name, booking_number, material_movement
        FROM `tabProject Waybill`
        WHERE booking_number IN %(orders)s
          AND docstatus >= %(min_ds)s AND docstatus < 2
    """, {"orders": tuple(order_names), "min_ds": min_docstatus}, as_dict=True)

    wb_dict = {w.name: w for w in waybills}

    # Waybill-level hits (used when an order has no booking material rows)
    wb_level_in, wb_level_out = {}, {}
    for w in waybills:
        w_in, w_out = _classify(w.material_movement)
        if w_in:
            wb_level_in.setdefault(w.booking_number, set()).add(w.name)
        if w_out:
            wb_level_out.setdefault(w.booking_number, set()).add(w.name)

    # Material-level hits: {(booking, key): {waybill names}}
    in_hits, out_hits = {}, {}
    wb_with_mats = set()
    if wb_dict:
        wb_mats = frappe.get_all(
            "Waybill Material Details",
            filters={"parent": ["in", list(wb_dict.keys())], "parenttype": "Project Waybill"},
            fields=["parent", "material", "customer_name", "unique_name", "material_in", "material_out"]
        )
        for wm in wb_mats:
            wb = wb_dict.get(wm.parent)
            if not wb:
                continue
            wb_with_mats.add(wb.name)
            is_in, is_out = _classify(wb.material_movement, wm.material_in, wm.material_out)
            key = (wb.booking_number, _material_key(wm.unique_name, wm.material, wm.customer_name))
            if is_in:
                in_hits.setdefault(key, set()).add(wb.name)
            if is_out:
                out_hits.setdefault(key, set()).add(wb.name)

    # Waybills that have NO material rows: counted by their movement type only
    orphan_in, orphan_out = {}, {}
    for bk, names in wb_level_in.items():
        names = {n for n in names if n not in wb_with_mats}
        if names:
            orphan_in[bk] = names
    for bk, names in wb_level_out.items():
        names = {n for n in names if n not in wb_with_mats}
        if names:
            orphan_out[bk] = names

    # 12. Aggregate
    total_est = total_in = total_out = total_bal = 0
    done_orders_count = 0
    formatted_rows = []

    for o in orders:
        mats = mat_map.get(o.name, [])
        wb_only_in = len(orphan_in.get(o.name, ())) if mats else 0
        wb_only_out = len(orphan_out.get(o.name, ())) if mats else 0

        if mats:
            est = len(mats)
            # material-matched waybills + waybills without material rows (by movement)
            in_cmpl = min(est, _count_done(in_hits, o.name, mats) + len(orphan_in.get(o.name, ())))
            out_cmpl = min(est, _count_done(out_hits, o.name, mats) + len(orphan_out.get(o.name, ())))
        else:
            # no booking materials: every waybill counts by its movement type
            est = cint(o.custom_container_qty) or cint(o.custom_truck_qty) or 1
            in_cmpl = min(len(wb_level_in.get(o.name, ())), est)
            out_cmpl = min(len(wb_level_out.get(o.name, ())), est)

        in_bal = max(est - in_cmpl, 0)
        out_bal = max(est - out_cmpl, 0)
        in_pct = min(round(in_cmpl / est * 100), 100) if est else 0
        out_pct = min(round(out_cmpl / est * 100), 100) if est else 0

        cmpl = in_cmpl + out_cmpl
        bal = in_bal + out_bal
        pct = round((in_pct + out_pct) / 2)

        # Route resolution
        r_list = order_routes.get(o.name, [])
        first_leg = r_list[0] if r_list else {}
        last_leg = r_list[-1] if r_list else {}
        pol = first_leg.get("loading") or o.custom_pol or "-"
        pod = last_leg.get("off_loading") or "-"

        # Status
        if cmpl == 0:
            kind, status_label = "not", "NOT STARTED"
            pill_bg, pill_fg, bar_color = "#e9eef3", "#3d4b59", "#9aa5af"
        elif bal == 0:
            kind, status_label = "done", "COMPLETED"
            pill_bg, pill_fg, bar_color = "#e4f5e9", "#14653a", "#16a34a"
            done_orders_count += 1
        else:
            kind, status_label = "prog", "IN PROGRESS"
            pill_bg, pill_fg, bar_color = "#fff3d6", "#7a4b00", "#d98e04"

        total_est += est
        total_in += in_cmpl
        total_out += out_cmpl
        total_bal += bal

        cargo_type = o.custom_container_type or o.custom_trailer_type or o.custom_material or "BULK"
        cargo_desc = f"{cargo_type} ({o.custom_shipping_line})" if o.custom_shipping_line else cargo_type

        formatted_rows.append({
            "name": o.name,
            "kind": kind,
            "status_label": status_label,
            "pill_bg": pill_bg,
            "pill_fg": pill_fg,
            "order": o.custom_order_number_or_cro_number or o.name,
            "rcv": format_date(o.transaction_date) if o.transaction_date else "-",
            "project_name": o.custom_project_name or o.custom_booking_project or "-",
            "project_code": o.custom_booking_project or "",
            "cust_id": o.customer or "",
            "cust": o.customer_name or o.customer or "-",
            "act": o.custom_operation_type or (first_leg.get("activity") if first_leg else "Full Container"),
            "pol": pol,
            "pod": pod,
            "leg_count": len(r_list),
            "cargo": cargo_desc,
            "est": est,
            "basis": "Materials" if mats else "Waybills",
            "mat_count": len(mats),
            "wb_only_in": wb_only_in,
            "wb_only_out": wb_only_out,
            "in_cmpl": in_cmpl,
            "in_bal": in_bal,
            "out_cmpl": out_cmpl,
            "out_bal": out_bal,
            "cmpl": cmpl,
            "bal": bal,
            "in_pct": in_pct,
            "out_pct": out_pct,
            "pct": min(pct, 100),
            "bar_color": bar_color,
            "bal_bg": "#fde7ef" if bal > 0 else "#e4f5e9",
            "bal_fg": "#8f1d49" if bal > 0 else "#14653a",
            "row_bg": "#f6fbf7" if kind == "done" else "#ffffff"
        })

    # Overall progress = (in% + out%) / 2, same as the report dashboard
    overall_in_pct = min(round(total_in / total_est * 100), 100) if total_est else 0
    overall_out_pct = min(round(total_out / total_est * 100), 100) if total_est else 0

    return {
        "rows": formatted_rows,
        "kpis": {
            "total": len(orders),
            "est": total_est,
            "in_cmpl": total_in,
            "out_cmpl": total_out,
            "cmpl": total_in + total_out,
            "bal": total_bal,
            "in_pct": overall_in_pct,
            "out_pct": overall_out_pct,
            "pct": round((overall_in_pct + overall_out_pct) / 2),
            "done_count": done_orders_count
        }
    }