import frappe
from frappe.utils import cint, flt, format_date

# kind -> (label, pill_bg, pill_fg, bar_color)
STATUS = {
    "not": ("NOT STARTED", "#e9eef3", "#3d4b59", "#9aa5af"),
    "prog": ("IN PROGRESS", "#fff3d6", "#7a4b00", "#d98e04"),
    "done": ("COMPLETED", "#e4f5e9", "#14653a", "#16a34a"),
}


def _pct(c, e):
    return min(round((c / e) * 100), 100) if e and e > 0 else 0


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
    limit=200,
):
    """
    Booking report that works for every project type.

    Each booking is measured in ONE of two modes:
      material : Est = sum(material_in) + sum(material_out) over custom_material_details
                 Cmpl = IN/OUT movements on submitted waybills, capped per booking row
      trips    : Est = container_qty or truck_qty or 1
                 Cmpl = containers (or trucks) on submitted waybills
    A booking is in material mode when its material rows carry at least one IN/OUT flag.
    """
    conditions = ["so.docstatus < 2"]
    values = {}

    if from_date and to_date:
        conditions.append("so.transaction_date BETWEEN %(from_date)s AND %(to_date)s")
        values.update(from_date=from_date, to_date=to_date)
    elif from_date:
        conditions.append("so.transaction_date >= %(from_date)s")
        values["from_date"] = from_date
    elif to_date:
        conditions.append("so.transaction_date <= %(to_date)s")
        values["to_date"] = to_date

    if customer:
        conditions.append("(so.customer = %(customer)s OR so.customer_name LIKE %(customer_like)s)")
        values.update(customer=customer, customer_like=f"%{customer}%")

    if project:
        conditions.append(
            """(so.custom_booking_project = %(project)s
                OR so.project = %(project)s
                OR so.custom_project_name LIKE %(project_like)s)"""
        )
        values.update(project=project, project_like=f"%{project}%")

    if operation_type:
        conditions.append(
            """(so.custom_operation_type = %(operation_type)s
                OR EXISTS (SELECT 1 FROM `tabBooking Route Details` brd
                           WHERE brd.parent = so.name AND brd.activity = %(operation_type)s))"""
        )
        values["operation_type"] = operation_type

    if loading:
        conditions.append(
            """(so.custom_pol LIKE %(loading)s
                OR EXISTS (SELECT 1 FROM `tabBooking Route Details` brd
                           WHERE brd.parent = so.name AND brd.loading LIKE %(loading)s))"""
        )
        values["loading"] = f"%{loading}%"

    if off_loading:
        conditions.append(
            """EXISTS (SELECT 1 FROM `tabBooking Route Details` brd
                       WHERE brd.parent = so.name AND brd.off_loading LIKE %(off_loading)s)"""
        )
        values["off_loading"] = f"%{off_loading}%"

    if search_term:
        conditions.append(
            """(so.name LIKE %(search)s
                OR so.custom_order_number_or_cro_number LIKE %(search)s
                OR so.custom_booking_project LIKE %(search)s
                OR so.custom_project_name LIKE %(search)s
                OR so.custom_shipping_line LIKE %(search)s)"""
        )
        values["search"] = f"%{search_term}%"

    values["limit"] = cint(limit) or 200
    where_clause = " AND ".join(conditions)

    orders = frappe.db.sql(
        f"""
        SELECT so.name, so.transaction_date, so.custom_booking_project,
               so.custom_project_name, so.customer, so.customer_name,
               so.custom_order_number_or_cro_number, so.custom_operation_type,
               so.custom_container_qty, so.custom_container_type,
               so.custom_truck_qty, so.custom_trailer_type, so.custom_material,
               so.custom_shipping_line, so.custom_pol, so.custom_weight
        FROM `tabSales Order` so
        WHERE {where_clause}
        ORDER BY so.transaction_date DESC
        LIMIT %(limit)s
        """,
        values,
        as_dict=True,
    )

    empty_kpis = {
        "total": 0, "done_count": 0, "est": 0, "cmpl": 0, "bal": 0, "pct": 0,
        "trip_orders": 0, "trip_est": 0, "trip_cmpl": 0, "trip_pct": 0,
        "mat_orders": 0, "mat_est": 0, "mat_cmpl": 0, "mat_pct": 0,
        "mat_in_est": 0, "mat_in_cmpl": 0, "mat_out_est": 0, "mat_out_cmpl": 0,
    }
    if not orders:
        return {"rows": [], "kpis": empty_kpis}

    order_names = [o.name for o in orders]
    names_tuple = tuple(order_names)

    # ---- 1. Routes (multi-leg) -------------------------------------------
    routes = frappe.get_all(
        "Booking Route Details",
        filters={"parent": ["in", order_names], "parentfield": "custom_route_details"},
        fields=["parent", "loading", "off_loading", "activity", "idx"],
        order_by="idx asc",
    )
    order_routes = {}
    for r in routes:
        order_routes.setdefault(r.parent, []).append(r)

    # ---- 2. Estimated material movements per booking ---------------------
    mat_rows = frappe.get_all(
        "Booking Material Details",
        filters={"parent": ["in", order_names], "parentfield": "custom_material_details"},
        fields=["parent", "name", "unique_name", "qty", "pallet_qty", "material_in", "material_out"],
    )
    est_mat = {}
    for m in mat_rows:
        d = est_mat.setdefault(m.parent, {"in": 0, "out": 0, "qty": 0.0, "pallets": 0, "lines": {}})
        mi, mo = cint(m.material_in), cint(m.material_out)
        d["in"] += mi
        d["out"] += mo
        d["qty"] += flt(m.qty)
        d["pallets"] += cint(m.pallet_qty)
        line = d["lines"].setdefault(m.unique_name or m.name, {"in": 0, "out": 0})
        line["in"] += mi
        line["out"] += mo

    # ---- 3. Completed trips / containers per booking ---------------------
    # container waybills count their container_qty, truck waybills count truck_qty, else 1
    wb_rows = frappe.db.sql(
        """
        SELECT booking_number,
               SUM(CASE
                     WHEN IFNULL(container_qty, 0) > 0 THEN container_qty
                     WHEN IFNULL(truck_qty, 0) > 0 THEN truck_qty
                     ELSE 1
                   END) AS units,
               COUNT(name) AS waybills
        FROM `tabProject Waybill`
        WHERE booking_number IN %(orders)s AND docstatus = 1
        GROUP BY booking_number
        """,
        {"orders": names_tuple},
        as_dict=True,
    )
    trip_cmpl_map = {w.booking_number: cint(w.units) for w in wb_rows}
    waybill_count_map = {w.booking_number: cint(w.waybills) for w in wb_rows}

    # ---- 4. Completed material movements per booking row -----------------
    cmpl_rows = frappe.db.sql(
        """
        SELECT wb.booking_number,
               IFNULL(wm.unique_name, '') AS unique_name,
               SUM(IFNULL(wm.material_in, 0))  AS in_cnt,
               SUM(IFNULL(wm.material_out, 0)) AS out_cnt
        FROM `tabProject Waybill` wb
        INNER JOIN `tabWaybill Material Details` wm
                ON wm.parent = wb.name AND wm.parentfield = 'material_details'
        WHERE wb.booking_number IN %(orders)s AND wb.docstatus = 1
        GROUP BY wb.booking_number, wm.unique_name
        """,
        {"orders": names_tuple},
        as_dict=True,
    )
    cmpl_mat = {}
    for c in cmpl_rows:
        cmpl_mat.setdefault(c.booking_number, {})[c.unique_name] = {
            "in": cint(c.in_cnt),
            "out": cint(c.out_cnt),
        }

    # ---- 5. Build rows + KPIs --------------------------------------------
    k = {
        "est": 0, "cmpl": 0, "done": 0,
        "trip_orders": 0, "trip_est": 0, "trip_cmpl": 0,
        "mat_orders": 0, "mat_est": 0, "mat_cmpl": 0,
        "mat_in_est": 0, "mat_in_cmpl": 0, "mat_out_est": 0, "mat_out_cmpl": 0,
    }
    rows = []

    for o in orders:
        # trips / containers
        is_container = cint(o.custom_container_qty) > 0
        trip_est = cint(o.custom_container_qty) or cint(o.custom_truck_qty) or 1
        trip_cmpl = trip_cmpl_map.get(o.name, 0)

        # material movements
        em = est_mat.get(o.name, {"in": 0, "out": 0, "qty": 0.0, "pallets": 0, "lines": {}})
        in_est, out_est = em["in"], em["out"]
        in_cmpl = out_cmpl = pool_in = pool_out = 0
        for un, c in cmpl_mat.get(o.name, {}).items():
            line = em["lines"].get(un)
            if line:  # matched to a booking row: cap per row
                in_cmpl += min(c["in"], line["in"])
                out_cmpl += min(c["out"], line["out"])
            else:  # old waybills with blank/unknown unique_name
                pool_in += c["in"]
                pool_out += c["out"]
        in_cmpl += max(0, min(pool_in, in_est - in_cmpl))
        out_cmpl += max(0, min(pool_out, out_est - out_cmpl))

        is_material = (in_est + out_est) > 0
        if is_material:
            mode, unit = "material", "Mov"
            est, cmpl = in_est + out_est, in_cmpl + out_cmpl
        else:
            mode = "trips"
            unit = "Cont" if is_container else "Trips"
            est, cmpl = trip_est, trip_cmpl

        bal = max(0, est - cmpl)
        pct = _pct(cmpl, est)

        if cmpl <= 0:
            kind = "not"
        elif bal <= 0:
            kind = "done"
            k["done"] += 1
        else:
            kind = "prog"
        label, pill_bg, pill_fg, bar = STATUS[kind]

        # KPI accumulation (completed capped at estimate)
        capped = min(cmpl, est)
        k["est"] += est
        k["cmpl"] += capped
        if is_material:
            k["mat_orders"] += 1
            k["mat_est"] += est
            k["mat_cmpl"] += capped
            k["mat_in_est"] += in_est
            k["mat_in_cmpl"] += in_cmpl
            k["mat_out_est"] += out_est
            k["mat_out_cmpl"] += out_cmpl
        else:
            k["trip_orders"] += 1
            k["trip_est"] += est
            k["trip_cmpl"] += capped

        r_list = order_routes.get(o.name, [])
        first_leg = r_list[0] if r_list else {}
        last_leg = r_list[-1] if r_list else {}

        cargo_type = o.custom_container_type or o.custom_trailer_type or o.custom_material or "BULK"
        cargo_desc = f"{cargo_type} ({o.custom_shipping_line})" if o.custom_shipping_line else cargo_type

        rows.append({
            "name": o.name,
            "kind": kind,
            "status_label": label,
            "pill_bg": pill_bg,
            "pill_fg": pill_fg,
            "order": o.custom_order_number_or_cro_number or o.name,
            "rcv": format_date(o.transaction_date) if o.transaction_date else "-",
            "project_name": o.custom_project_name or o.custom_booking_project or "-",
            "project_code": o.custom_booking_project or "",
            "cust_id": o.customer or "",
            "cust": o.customer_name or o.customer or "-",
            "act": o.custom_operation_type or first_leg.get("activity") or "Full Container",
            "pol": first_leg.get("loading") or o.custom_pol or "-",
            "pod": last_leg.get("off_loading") or "-",
            "leg_count": len(r_list),
            "cargo": cargo_desc,
            # primary measure
            "mode": mode,
            "unit": unit,
            "est": est,
            "cmpl": cmpl,
            "bal": bal,
            "pct": pct,
            # secondary info
            "in_est": in_est, "in_cmpl": in_cmpl,
            "out_est": out_est, "out_cmpl": out_cmpl,
            "mat_qty": flt(em["qty"], 2),
            "pal_est": em["pallets"],
            "trip_est": trip_est,
            "trip_cmpl": trip_cmpl,
            "waybills": waybill_count_map.get(o.name, 0),
            "bar_color": bar,
            "bal_bg": "#fde7ef" if bal > 0 else "#e4f5e9",
            "bal_fg": "#8f1d49" if bal > 0 else "#14653a",
            "row_bg": "#f6fbf7" if kind == "done" else "#ffffff",
        })

    return {
        "rows": rows,
        "kpis": {
            "total": len(orders),
            "done_count": k["done"],
            "est": k["est"],
            "cmpl": k["cmpl"],
            "bal": max(0, k["est"] - k["cmpl"]),
            "pct": _pct(k["cmpl"], k["est"]),
            "trip_orders": k["trip_orders"],
            "trip_est": k["trip_est"],
            "trip_cmpl": k["trip_cmpl"],
            "trip_pct": _pct(k["trip_cmpl"], k["trip_est"]),
            "mat_orders": k["mat_orders"],
            "mat_est": k["mat_est"],
            "mat_cmpl": k["mat_cmpl"],
            "mat_pct": _pct(k["mat_cmpl"], k["mat_est"]),
            "mat_in_est": k["mat_in_est"],
            "mat_in_cmpl": k["mat_in_cmpl"],
            "mat_out_est": k["mat_out_est"],
            "mat_out_cmpl": k["mat_out_cmpl"],
        },
    }