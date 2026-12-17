import json

import frappe
from frappe.utils import cint, flt, format_date

# kind -> (label, pill_bg, pill_fg, bar_color)
STATUS = {
    "not": ("NOT STARTED", "#e9eef3", "#3d4b59", "#9aa5af"),
    "prog": ("IN PROGRESS", "#fff3d6", "#7a4b00", "#d98e04"),
    "done": ("COMPLETED", "#e4f5e9", "#14653a", "#16a34a"),
}

# ---------------------------------------------------------------------------
# Field-name candidates (first one that exists on the doctype is used).
# If your fields are named differently, add the real name at the front of a list.
# ---------------------------------------------------------------------------
CONTAINER_FIELDS = ["container_number", "container_no", "container", "container_id"]
LEG_FIELDS = ["route_idx", "leg_no", "leg", "route_no", "booking_route_idx"]
VEHICLE_FIELDS = ["vehicle", "vehicle_no", "vehicle_number", "truck", "truck_no"]
DRIVER_FIELDS = ["driver_name", "driver", "driver_id"]
WB_LOADING_FIELDS = ["loading_location", "loading", "loading_point", "pol"]
WB_OFFLOADING_FIELDS = ["delivery_location", "off_loading", "off_loading_point", "pod"]
WB_STATUS_FIELDS = ["status", "waybill_status"]
WB_MOVEMENT_FIELDS = ["material_movement"]


def _pct(c, e):
    return min(round((c / e) * 100), 100) if e and e > 0 else 0


def _pick(meta, candidates):
    for c in candidates:
        if meta.has_field(c):
            return c
    return None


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
      material : every row of custom_material_details is estimated at 2
                 (1 IN + 1 OUT, regardless of the IN/OUT checkboxes), so 3 rows = 6.
                 Cmpl = IN/OUT movements on submitted waybills, matched by unique_name,
                 at most 1 IN and 1 OUT per row
      trips    : Est = legs * containers (or trucks)
                 Cmpl = submitted waybills (one waybill = one container on one leg), capped at Est
    A booking is in material mode when it has material rows.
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

    has_legs = frappe.get_meta("Sales Order").has_field("custom_legs")
    legs_select = ", so.custom_legs" if has_legs else ""

    orders = frappe.db.sql(
        f"""
        SELECT so.name, so.transaction_date, so.custom_booking_project,
               so.custom_project_name, so.customer, so.customer_name,
               so.custom_order_number_or_cro_number, so.custom_operation_type,
               so.custom_container_qty, so.custom_container_type,
               so.custom_truck_qty, so.custom_trailer_type, so.custom_material,
               so.custom_shipping_line, so.custom_pol, so.custom_weight{legs_select}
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
    # every material row = 1 IN + 1 OUT (estimate 2), whatever its checkboxes say
    mat_rows = frappe.get_all(
        "Booking Material Details",
        filters={"parent": ["in", order_names], "parentfield": "custom_material_details"},
        fields=["parent", "name", "unique_name", "qty", "pallet_qty"],
    )
    est_mat = {}
    for m in mat_rows:
        d = est_mat.setdefault(m.parent, {"in": 0, "out": 0, "qty": 0.0, "pallets": 0, "lines": {}})
        d["in"] += 1
        d["out"] += 1
        d["qty"] += flt(m.qty)
        d["pallets"] += cint(m.pallet_qty)
        line = d["lines"].setdefault((m.unique_name or m.name or "").strip(), {"in": 0, "out": 0})
        line["in"] += 1
        line["out"] += 1

    # ---- 3. Submitted waybills per booking (1 waybill = 1 container x 1 leg)
    wb_rows = frappe.db.sql(
        """
        SELECT booking_number, COUNT(name) AS waybills
        FROM `tabProject Waybill`
        WHERE booking_number IN %(orders)s AND docstatus = 1
        GROUP BY booking_number
        """,
        {"orders": names_tuple},
        as_dict=True,
    )
    waybill_count_map = {w.booking_number: cint(w.waybills) for w in wb_rows}

    # ---- 3b. Net containers moved by submitted Container Transfers ---------
    ct_qty, ct_names = _container_transfer_qty(names_tuple)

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
        cmpl_mat.setdefault(c.booking_number, {})[(c.unique_name or "").strip()] = {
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
        is_container = cint(o.custom_container_qty) > 0
        units = cint(o.custom_container_qty) or cint(o.custom_truck_qty) or 1
        r_list = order_routes.get(o.name, [])
        wb_count = waybill_count_map.get(o.name, 0)

        # material movements
        em = est_mat.get(o.name, {"in": 0, "out": 0, "qty": 0.0, "pallets": 0, "lines": {}})
        in_est, out_est = em["in"], em["out"]
        in_cmpl = out_cmpl = pool_in = pool_out = 0
        for un, c in cmpl_mat.get(o.name, {}).items():
            line = em["lines"].get(un) if un else None
            if line:  # matched to a booking row by unique_name: cap per row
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
            legs = len(r_list)
            est, cmpl = in_est + out_est, in_cmpl + out_cmpl
        else:
            # container / truck bookings:
            #   legs = custom_legs, else route rows, else 1
            #   Est  = legs x containers (or trucks)
            #   Cmpl = submitted waybills (one per container per leg), capped at Est
            mode, unit = "trips", "Legs"
            legs = (cint(o.get("custom_legs")) if has_legs else 0) or len(r_list) or 1
            est = legs * units
            cmpl = min(wb_count, est)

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
            "legs": legs,
            "units": units,
            "units_label": "Cont" if is_container else "Trucks",
            "waybills": wb_count,
            "ct_qty": ct_qty.get(o.name, 0),
            "ct_names": sorted(ct_names.get(o.name, ())),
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


def _container_transfer_qty(names_tuple):
    """Container qty change per booking from submitted Fleeto Container Transfers, as each transfer
    applied it to custom_container_qty (stored in its snapshot as qty_delta).
    Returns ({booking: net qty}, {booking: {transfer names}})."""
    if not frappe.db.exists("DocType", "Fleeto Container Transfer"):
        return {}, {}
    rows = frappe.db.sql(
        """
        SELECT name, from_booking, to_booking, transfer_snapshot
        FROM `tabFleeto Container Transfer`
        WHERE docstatus = 1
          AND (from_booking IN %(orders)s OR to_booking IN %(orders)s)
        """,
        {"orders": names_tuple},
        as_dict=True,
    )
    qty, names = {}, {}
    for r in rows:
        deltas = (json.loads(r.transfer_snapshot or "{}") or {}).get("qty_delta") or {}
        for booking in (r.from_booking, r.to_booking):
            names.setdefault(booking, set()).add(r.name)
            qty[booking] = qty.get(booking, 0) + cint(deltas.get(booking))
    return qty, names


# ---------------------------------------------------------------------------
# Leg prediction helpers
# ---------------------------------------------------------------------------
def _booking_containers(booking, units):
    """ALL containers of a booking, in serial order.

    - Every row of the booking's container child table is included (Sales Order table
      whose doctype name contains 'container' and that has a container-number field,
      e.g. custom_containers / Booking Container).
    - Rows with no container number yet become placeholders 'Container <sr>'.
    - If the table has fewer rows than the booked quantity, placeholders are added up to
      the booked quantity.
    Placeholders are replaced by the real number when a waybill carries one.
    """
    so_meta = frappe.get_meta("Sales Order")

    table_df, table_cf = None, None
    for df in so_meta.get_table_fields():
        if "container" not in (df.options or "").lower():
            continue
        cf = _pick(frappe.get_meta(df.options), CONTAINER_FIELDS)
        if cf:
            table_df, table_cf = df, cf
            break

    containers = []
    if table_df:
        rows = frappe.get_all(
            table_df.options,
            filters={"parent": booking, "parentfield": table_df.fieldname},
            fields=[table_cf, "idx"],
            order_by="idx asc",
        )
        for i, r in enumerate(rows, start=1):
            no = (r.get(table_cf) or "").strip()
            containers.append({"no": no or f"Container {i}", "placeholder": not no})

    # pad up to the booked quantity
    for i in range(len(containers) + 1, max(units, 1) + 1):
        containers.append({"no": f"Container {i}", "placeholder": True})

    return containers


def _leg_grid(containers, legs_n, waybills, cfield, lfield):
    """Match submitted waybills to (container, leg) slots.

    - waybill has container no. -> that container (a free placeholder is renamed if unknown)
    - waybill has a leg field   -> that leg if free, else first free leg
    - otherwise                 -> first free slot, container by container, in creation order
    Returns (grid, unmatched) where grid[container_index][leg_no] = waybill row.
    """
    grid = {i: {} for i in range(len(containers))}
    unmatched = []

    def free_leg(ci, preferred=0):
        if preferred and 1 <= preferred <= legs_n and preferred not in grid[ci]:
            return preferred
        for lg in range(1, legs_n + 1):
            if lg not in grid[ci]:
                return lg
        return None

    for w in waybills:
        cno = (w.get(cfield) or "").strip() if cfield else ""
        pref = cint(w.get(lfield)) if lfield else 0
        ci = None

        if cno:
            ci = next((i for i, c in enumerate(containers) if c["no"] == cno), None)
            if ci is None:
                ci = next((i for i, c in enumerate(containers)
                           if c["placeholder"] and not grid[i]), None)
                if ci is not None:
                    containers[ci]["no"] = cno
                    containers[ci]["placeholder"] = False
                else:
                    containers.append({"no": cno, "placeholder": False})
                    ci = len(containers) - 1
                    grid[ci] = {}
        else:
            ci = next((i for i in grid if free_leg(i) is not None), None)

        leg = free_leg(ci, pref) if ci is not None else None
        if leg is None:
            unmatched.append(w)
            continue
        grid[ci][leg] = w

    return grid, unmatched


def _container_transfer_details(booking):
    """Containers a Container Transfer brought into this booking and those it took out:
    ({CONTAINER: "From SAL-ORD-.. by CT-.. on <date> (reason)"}, [transferred-out rows])."""
    if not frappe.db.exists("DocType", "Fleeto Container Transfer"):
        return {}, []
    from fleeto.fleeto.doctype.fleeto_container_transfer.fleeto_container_transfer import (
        get_booking_container_transfers,
    )

    def text(prefix, i):
        t = f"{prefix} {i['booking'] or '-'} by {i['transfer']}"
        if i.get("posting_date"):
            t += f" on {format_date(i['posting_date'])}"
        if i.get("reason"):
            t += f" ({i['reason']})"
        return t

    res = get_booking_container_transfers(booking)
    incoming = {c: text("From", i) for c, i in res["in"].items()}
    outgoing = [
        {
            "no": c,
            "to_booking": i["booking"],
            "transfer": i["transfer"],
            "date": format_date(i["posting_date"]) if i.get("posting_date") else "",
            "reason": i.get("reason") or "",
            "text": text("To", i),
        }
        for c, i in res["out"].items()
    ]
    return incoming, outgoing


def _transfer_info(waybills, booking):
    """{waybill: text} for waybills brought to this booking by a submitted Container Transfer:
    'CT-.. (recreated from PWB-..)' or 'CT-.. (moved from SAL-ORD-..)'. Read from the waybill's
    Container Transfer Log; the latest transfer wins."""
    if not waybills or not frappe.db.exists("DocType", "Project Waybill Transfer Log"):
        return {}
    logs = frappe.db.sql(
        """
        SELECT lg.parent, lg.container_transfer, lg.action, lg.source_waybill, lg.from_booking
        FROM `tabProject Waybill Transfer Log` lg
        INNER JOIN `tabFleeto Container Transfer` ct ON ct.name = lg.container_transfer
        WHERE lg.parent IN %(wbs)s AND lg.parenttype = 'Project Waybill'
          AND lg.action IN ('Moved', 'Recreated From')
          AND lg.to_booking = %(booking)s AND ct.docstatus = 1
        ORDER BY lg.idx ASC
        """,
        {"wbs": tuple(waybills), "booking": booking},
        as_dict=True,
    )
    info = {}
    for lg in logs:
        if lg.action == "Recreated From":
            info[lg.parent] = f"{lg.container_transfer} (recreated from {lg.source_waybill or '-'})"
        else:
            info[lg.parent] = f"{lg.container_transfer} (moved from {lg.from_booking or '-'})"
    return info


# ---------------------------------------------------------------------------
# Material prediction helpers
# ---------------------------------------------------------------------------
def _row_kinds(movement, row):
    """Which slots a waybill material row fills.

    Returns (kinds, direct):
      - header 'material_movement' containing 'direct'  -> IN + OUT, direct
      - row with both IN and OUT ticked                 -> IN + OUT, direct
      - row with only IN / only OUT ticked              -> that one
      - row with neither ticked                         -> taken from the header (...-In / ...-Out)
    """
    m = (movement or "").lower()
    if "direct" in m:
        return ["in", "out"], True
    i, o = cint(row.get("material_in")), cint(row.get("material_out"))
    if i and o:
        return ["in", "out"], True
    if i:
        return ["in"], False
    if o:
        return ["out"], False
    if "out" in m:
        return ["out"], False
    if "in" in m:
        return ["in"], False
    return [], False


def _route_text_pair(routes):
    """(loading, off_loading) spanning a list of route rows."""
    if not routes:
        return "", ""
    return routes[0].get("loading") or "", routes[-1].get("off_loading") or ""


def _material_prediction(booking, mats):
    """IN / OUT slots for every material line of a booking, filled by waybills.

    Estimate: every material row = 1 IN + 1 OUT (2 per row), whatever its checkboxes say.

    Matching: a waybill material row belongs to the booking line with the SAME unique_name
    (the only value shared by both documents). Waybill routes differ from the booking
    route, so the route shown is always the waybill's own. A row with a blank unique_name
    (old waybills) falls back to the first free slot; a non-blank unique_name that matches
    no free slot is reported as unmatched, never moved to another line.

    Submitted waybills (docstatus 1) count as completed. Draft waybills (docstatus 0) are
    shown (waybill id, vehicle, driver, own route) and labelled Draft, but are NOT counted.
    Submitted waybills claim slots first, so a draft never hides a submitted one.
    """
    wmeta = frappe.get_meta("Project Waybill")
    vf = _pick(wmeta, VEHICLE_FIELDS)
    drf = _pick(wmeta, DRIVER_FIELDS)
    sf = _pick(wmeta, WB_STATUS_FIELDS)
    mf = _pick(wmeta, WB_MOVEMENT_FIELDS)
    wlf = _pick(wmeta, WB_LOADING_FIELDS)
    wof = _pick(wmeta, WB_OFFLOADING_FIELDS)

    wb_fields = ["name", "creation", "docstatus"]
    for f in (vf, drf, sf, mf, wlf, wof):
        if f and f not in wb_fields:
            wb_fields.append(f)

    waybills = frappe.get_all(
        "Project Waybill",
        filters={"booking_number": booking, "docstatus": ["in", [0, 1]]},
        fields=wb_fields,
        order_by="docstatus desc, creation asc",  # submitted first, then drafts
    )
    wb_names = [w.name for w in waybills]
    transfers = _transfer_info(wb_names, booking)

    wb_mat, wb_routes = {}, {}
    if wb_names:
        for r in frappe.get_all(
            "Waybill Material Details",
            filters={"parent": ["in", wb_names], "parentfield": "material_details"},
            fields=["parent", "unique_name", "material_in", "material_out", "idx"],
            order_by="idx asc",
        ):
            wb_mat.setdefault(r.parent, []).append(r)
        for r in frappe.get_all(
            "Route Details",
            filters={"parent": ["in", wb_names], "parentfield": "route_details"},
            fields=["parent", "loading", "off_loading", "idx"],
            order_by="idx asc",
        ):
            wb_routes.setdefault(r.parent, []).append(r)

    lines = []
    for i, m in enumerate(mats, start=1):
        lines.append({
            "sr": i,
            "key": (m.unique_name or m.name or "").strip(),
            "qty": flt(m.qty, 2),
            "pallets": cint(m.pallet_qty),
            "est": {"in": 1, "out": 1},  # every material row = 1 IN + 1 OUT
            "slot": {"in": None, "out": None},
        })
    by_key = {ln["key"]: ln for ln in lines}

    unmatched = []
    for w in waybills:
        w_load, w_off = _route_text_pair(wb_routes.get(w.name, []))
        is_draft = cint(w.get("docstatus")) == 0
        info = {
            "name": w.name,
            "draft": is_draft,
            "status": (w.get(sf) if sf else None) or ("Draft" if is_draft else "Submitted"),
            "vehicle": (w.get(vf) if vf else None) or "",
            "driver": (w.get(drf) if drf else None) or "",
            "loading": w_load or (w.get(wlf) if wlf else None) or "",
            "off_loading": w_off or (w.get(wof) if wof else None) or "",
            "transfer": transfers.get(w.name, ""),
        }
        movement = w.get(mf) if mf else ""

        for r in wb_mat.get(w.name, []):
            kinds, direct = _row_kinds(movement, r)
            un = (r.unique_name or "").strip()
            for kind in kinds:
                target = None
                if un:
                    # strict: same unique_name only
                    ln = by_key.get(un)
                    if ln and ln["est"][kind] and ln["slot"][kind] is None:
                        target = ln
                else:
                    # legacy waybill without unique_name: first free slot of that kind
                    target = next((ln for ln in lines
                                   if ln["est"][kind] and ln["slot"][kind] is None), None)
                if not target:
                    # only submitted waybills are worth warning about
                    if not is_draft and w.name not in unmatched:
                        unmatched.append(w.name)
                    continue
                target["slot"][kind] = {**info, "direct": direct}

    out_lines = []
    tot = {"in_est": 0, "in_cmpl": 0, "out_est": 0, "out_cmpl": 0}
    for ln in lines:
        moves = []
        for kind in ("in", "out"):
            if not ln["est"][kind]:
                continue
            s = ln["slot"][kind]
            counted = bool(s) and not s["draft"]
            tot[f"{kind}_est"] += 1
            if counted:
                tot[f"{kind}_cmpl"] += 1
            moves.append({
                "type": kind.upper(),
                "done": counted,
                "draft": bool(s and s["draft"]),
                "direct": bool(s and s["direct"]),
                "loading": (s["loading"] if s else ""),
                "off_loading": (s["off_loading"] if s else ""),
                "waybill": ({k_: s[k_] for k_ in ("name", "status", "vehicle", "driver", "transfer")} if s else None),
            })
        out_lines.append({
            "sr": ln["sr"],
            "line": ln["key"],
            "qty": ln["qty"],
            "pallets": ln["pallets"],
            "in_est": ln["est"]["in"],
            "out_est": ln["est"]["out"],
            "in_cmpl": 1 if (ln["slot"]["in"] and not ln["slot"]["in"]["draft"]) else 0,
            "out_cmpl": 1 if (ln["slot"]["out"] and not ln["slot"]["out"]["draft"]) else 0,
            "moves": moves,
        })

    return {
        "lines": out_lines,
        "totals": tot,
        "est": tot["in_est"] + tot["out_est"],
        "cmpl": tot["in_cmpl"] + tot["out_cmpl"],
        "bal": (tot["in_est"] - tot["in_cmpl"]) + (tot["out_est"] - tot["out_cmpl"]),
        "unmatched_waybills": unmatched,
    }


@frappe.whitelist()
def get_leg_details(booking):
    """Leg-level prediction for one booking.

    Container / trip mode -> every container x every leg, with waybill details where done
    Material mode         -> every material line x (1 IN + 1 OUT)
    """
    so_meta = frappe.get_meta("Sales Order")
    fields = [
        "name", "customer_name", "custom_order_number_or_cro_number",
        "custom_operation_type", "custom_container_qty", "custom_truck_qty",
    ]
    has_legs = so_meta.has_field("custom_legs")
    if has_legs:
        fields.append("custom_legs")

    so = frappe.db.get_value("Sales Order", booking, fields, as_dict=True)
    if not so:
        frappe.throw("Booking not found")

    routes = frappe.get_all(
        "Booking Route Details",
        filters={"parent": booking, "parentfield": "custom_route_details"},
        fields=["idx", "activity", "loading", "off_loading"],
        order_by="idx asc",
    )

    mats = frappe.get_all(
        "Booking Material Details",
        filters={"parent": booking, "parentfield": "custom_material_details"},
        fields=["name", "unique_name", "qty", "pallet_qty"],
        order_by="idx asc",
    )
    is_material = len(mats) > 0

    base = {
        "booking": so.name,
        "order": so.custom_order_number_or_cro_number or so.name,
        "customer": so.customer_name,
        "operation": so.custom_operation_type,
    }

    # ---------------- MATERIAL: IN / OUT per line ----------------
    if is_material:
        return {**base, "mode": "material", **_material_prediction(booking, mats)}

    # ---------------- CONTAINER / TRIPS: containers x legs ----------------
    legs_n = (cint(so.get("custom_legs")) if has_legs else 0) or len(routes) or 1
    units = cint(so.custom_container_qty) or cint(so.custom_truck_qty) or 1
    est = legs_n * units

    wmeta = frappe.get_meta("Project Waybill")
    cf = _pick(wmeta, CONTAINER_FIELDS)
    lf = _pick(wmeta, LEG_FIELDS)
    vf = _pick(wmeta, VEHICLE_FIELDS)
    df_ = _pick(wmeta, DRIVER_FIELDS)
    wlf = _pick(wmeta, WB_LOADING_FIELDS)
    wof = _pick(wmeta, WB_OFFLOADING_FIELDS)
    sf = _pick(wmeta, WB_STATUS_FIELDS)

    wb_fields = ["name", "creation"]
    for f in (cf, lf, vf, df_, wlf, wof, sf):
        if f and f not in wb_fields:
            wb_fields.append(f)

    waybills = frappe.get_all(
        "Project Waybill",
        filters={"booking_number": booking, "docstatus": 1},
        fields=wb_fields,
        order_by="creation asc",
    )

    containers = _booking_containers(booking, units)
    grid, unmatched = _leg_grid(containers, legs_n, waybills, cf, lf)
    transfers = _transfer_info([w.name for w in waybills], booking)
    transfer_in, transfer_out = _container_transfer_details(booking)

    cont_out, filled = [], 0
    for ci, c in enumerate(containers):
        leg_rows, c_cmpl = [], 0
        for lg in range(1, legs_n + 1):
            rt = routes[lg - 1] if lg <= len(routes) else {}
            w = grid[ci].get(lg)
            wb = None
            if w:
                c_cmpl += 1
                wb = {
                    "name": w.name,
                    "status": (w.get(sf) if sf else None) or "Submitted",
                    "vehicle": (w.get(vf) if vf else None) or "",
                    "driver": (w.get(df_) if df_ else None) or "",
                    "loading": (w.get(wlf) if wlf else None) or "",
                    "off_loading": (w.get(wof) if wof else None) or "",
                    "transfer": transfers.get(w.name, ""),
                }
            leg_rows.append({
                "leg": lg,
                "activity": rt.get("activity") or "",
                "loading": (wb and wb["loading"]) or rt.get("loading") or "",
                "off_loading": (wb and wb["off_loading"]) or rt.get("off_loading") or "",
                "done": bool(w),
                "waybill": wb,
            })
        filled += c_cmpl
        cont_out.append({
            "sr": ci + 1,
            "no": c["no"], "placeholder": c["placeholder"],
            "cmpl": c_cmpl, "legs": leg_rows,
            "transfer_in": "" if c["placeholder"] else transfer_in.get(c["no"].strip().upper(), ""),
        })

    cmpl = min(filled, est)
    return {
        **base,
        "mode": "trips",
        "legs": legs_n,
        "units": units,
        "unit_label": "Containers" if cint(so.custom_container_qty) else "Trucks",
        "est": est,
        "cmpl": cmpl,
        "bal": max(0, est - cmpl),
        "source": "custom_legs" if (has_legs and cint(so.get("custom_legs"))) else "route rows",
        "containers": cont_out,
        "total_containers": len(cont_out),
        "transferred_out": transfer_out,
        "unmatched_waybills": [w.name for w in unmatched],
    }


# ---------------------------------------------------------------------------
# Excel export
# ---------------------------------------------------------------------------
# (field, header, width, number_format)
EXPORT_COLUMNS = [
    ("order", "Order/CRO", 18, None),
    ("name", "Sales Order", 18, None),
    ("rcv", "Date", 12, None),
    ("project_name", "Project Name", 26, None),
    ("project_code", "Project Code", 16, None),
    ("cust", "Customer", 26, None),
    ("cust_id", "Customer ID", 16, None),
    ("act", "Operation Type", 16, None),
    ("pol", "Loading (POL)", 20, None),
    ("pod", "Off-Loading (POD)", 20, None),
    ("leg_count", "Route Rows", 10, "0"),
    ("cargo", "Cargo", 22, None),
    ("status_label", "Status", 14, None),
    ("mode", "Mode", 10, None),
    ("unit", "Unit", 8, None),
    ("legs", "Legs", 8, "0"),
    ("units", "Cont / Trucks", 12, "0"),
    ("est", "Est", 8, "0"),
    ("cmpl", "Cmpl", 8, "0"),
    ("bal", "Bal", 8, "0"),
    ("pct", "Progress %", 11, "0"),
    ("in_est", "IN Est", 8, "0"),
    ("in_cmpl", "IN Cmpl", 8, "0"),
    ("out_est", "OUT Est", 8, "0"),
    ("out_cmpl", "OUT Cmpl", 9, "0"),
    ("mat_qty", "Material Qty (T)", 14, "#,##0.00"),
    ("pal_est", "Pallets Est", 11, "0"),
    ("waybills", "Waybills", 10, "0"),
]
SUMMARY_TEXT_COLS = {"order", "name", "rcv", "project_name", "project_code", "cust", "cust_id",
                     "act", "pol", "pod", "cargo", "mode", "unit", "status_label"}
SUMMARY_CENTER_COLS = {"rcv", "status_label", "mode", "unit"}
SUMMARY_COL_IDX = {f: i for i, (f, *_x) in enumerate(EXPORT_COLUMNS, start=1)}

# Leg-detail table (12 columns) sits under each booking row in the prediction export.
# Column i of the detail table shares column i of the summary grid, so these are the
# minimum widths each of the first 12 columns must have to fit the detail text.
DETAIL_MIN_WIDTHS = [8, 20, 8, 16, 22, 22, 14, 16, 20, 20, 15, 30]
NDET = len(DETAIL_MIN_WIDTHS)

_FONT = "Calibri"


def _borders():
    from openpyxl.styles import Border, Side

    thin = Side(style="thin", color="D9DEE3")
    return Border(left=thin, right=thin, top=thin, bottom=thin)


def _write_row(ws, rr, columns, row, text_cols, center_cols, fill_hex=None):
    """Write one data row of `columns` at row `rr` (borders, alignment, number formats)."""
    from openpyxl.styles import Alignment, Font, PatternFill

    f_body = Font(name=_FONT, size=10)
    border = _borders()
    for ci, (field, _h, _w, nf) in enumerate(columns, start=1):
        val = row.get(field)
        c = ws.cell(rr, ci, "" if val is None else val)
        c.font, c.border = f_body, border
        if field in text_cols:
            c.alignment = Alignment(
                horizontal="center" if field in center_cols else "left",
                vertical="center", wrap_text=True,
            )
        else:
            c.alignment = Alignment(
                horizontal="center" if field in center_cols else "right", vertical="center"
            )
        if nf:
            c.number_format = nf
        if fill_hex:
            c.fill = PatternFill("solid", fgColor=fill_hex)


def _write_header_row(ws, columns, widths=None):
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    f_head = Font(name=_FONT, size=10, bold=True, color="FFFFFF")
    fill_head = PatternFill("solid", fgColor="1F3A5F")
    border = _borders()
    for ci, (_f, header, width, _nf) in enumerate(columns, start=1):
        c = ws.cell(1, ci, header)
        c.font, c.fill, c.border = f_head, fill_head, border
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(ci)].width = (widths[ci - 1] if widths else width)
    ws.row_dimensions[1].height = 30


def _page_setup(ws):
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "1:1"


def _summary_hook(ws, rr, row):
    """Status pill / balance colouring for a booking row."""
    from openpyxl.styles import Font, PatternFill

    status_style = {"not": ("E9EEF3", "3D4B59"), "prog": ("FFF3D6", "7A4B00"), "done": ("E4F5E9", "14653A")}
    bg, fg = status_style.get(row["kind"], status_style["not"])
    sc = ws.cell(rr, SUMMARY_COL_IDX["status_label"])
    sc.fill = PatternFill("solid", fgColor=bg)
    sc.font = Font(name=_FONT, size=10, bold=True, color=fg)

    pending = row["bal"] > 0
    bc = ws.cell(rr, SUMMARY_COL_IDX["bal"])
    bc.fill = PatternFill("solid", fgColor="FDE7EF" if pending else "E4F5E9")
    bc.font = Font(name=_FONT, size=10, bold=True, color="8F1D49" if pending else "14653A")
    ws.cell(rr, SUMMARY_COL_IDX["cmpl"]).font = Font(name=_FONT, size=10, bold=True, color="14653A")


def _write_summary_sheet(ws, rows):
    """Plain booking summary (Export Excel)."""
    from openpyxl.utils import get_column_letter

    ws.sheet_view.showGridLines = False
    _write_header_row(ws, EXPORT_COLUMNS)
    for n, row in enumerate(rows):
        rr = n + 2
        _write_row(ws, rr, EXPORT_COLUMNS, row, SUMMARY_TEXT_COLS, SUMMARY_CENTER_COLS,
                   fill_hex="F6F8FA" if n % 2 == 1 else None)
        _summary_hook(ws, rr, row)

    ws.freeze_panes = "C2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(EXPORT_COLUMNS))}{max(len(rows) + 1, 1)}"
    _page_setup(ws)


def _write_prediction_sheet(ws, rows, details):
    """Single sheet: booking data row (all summary columns) followed by its prediction
    (container bands + leg tables, or material line bands + IN/OUT movement tables).
    Prediction rows are grouped so they can be collapsed with the +/- buttons in Excel."""
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.properties import Outline

    ws.sheet_view.showGridLines = False
    ws.sheet_properties.outlinePr = Outline(summaryBelow=False)

    widths = [max(w, DETAIL_MIN_WIDTHS[i]) if i < NDET else w
              for i, (_f, _h, w, _nf) in enumerate(EXPORT_COLUMNS)]
    _write_header_row(ws, EXPORT_COLUMNS, widths)

    border = _borders()
    fill = lambda hex_: PatternFill("solid", fgColor=hex_)  # noqa: E731
    cur = {"r": 2}

    def nxt(level=1, height=None):
        r = cur["r"]
        cur["r"] += 1
        if level:
            ws.row_dimensions[r].outlineLevel = level
        if height:
            ws.row_dimensions[r].height = height
        return r

    def band(text, bg, fg, bold=True, height=20):
        r = nxt(height=height)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=NDET)
        c = ws.cell(r, 1, text)
        c.font = Font(name=_FONT, size=10, bold=bold, color=fg)
        c.fill = fill(bg)
        c.alignment = Alignment(horizontal="left", vertical="center", indent=1, wrap_text=True)

    def header(labels):
        r = nxt(height=22)
        for ci, lab in enumerate(labels, start=1):
            c = ws.cell(r, ci, lab)
            c.font = Font(name=_FONT, size=9, bold=True, color="3D4B59")
            c.fill = fill("EEF1F4")
            c.border = border
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    def data_row(values, aligns, zebra=False):
        r = nxt()
        for ci, (v, al) in enumerate(zip(values, aligns), start=1):
            c = ws.cell(r, ci, "" if v is None else v)
            c.font = Font(name=_FONT, size=10)
            c.border = border
            c.alignment = Alignment(horizontal=al, vertical="center", wrap_text=True)
            if zebra:
                c.fill = fill("F6F8FA")
        return r

    def status_cell(rr, col, done, direct, draft=False):
        sc = ws.cell(rr, col)
        if draft:
            sc.fill, color = fill("FFF3D6"), "7A4B00"
        elif done and direct:
            sc.fill, color = fill("E0ECFB"), "1F6FD1"
        elif done:
            sc.fill, color = fill("E4F5E9"), "14653A"
        else:
            sc.fill, color = fill("FDE7EF"), "8F1D49"
        sc.font = Font(name=_FONT, size=10, bold=True, color=color)

    for row, d in zip(rows, details):
        # ---- booking row: full summary data --------------------------------
        r = nxt(level=0, height=24)
        _write_row(ws, r, EXPORT_COLUMNS, row, SUMMARY_TEXT_COLS, SUMMARY_CENTER_COLS,
                   fill_hex="E3EEFB")
        _summary_hook(ws, r, row)
        ws.cell(r, 1).font = Font(name=_FONT, size=10, bold=True, color="1F3A5F")

        # ---- material booking ----------------------------------------------
        if d["mode"] == "material":
            t = d["totals"]
            band(
                f"Material mode   |   Estimated: {d['est']} (2 per material row)   |   "
                f"IN {t['in_cmpl']} / {t['in_est']}   |   OUT {t['out_cmpl']} / {t['out_est']}   |   "
                f"Completed: {d['cmpl']}   |   Balance: {d['bal']}   |   "
                f"Draft waybills are shown but not counted",
                "F6F8FA", "3D4B59",
            )
            if d.get("unmatched_waybills"):
                band("Unmatched waybills (no free IN/OUT slot): " + ", ".join(d["unmatched_waybills"]),
                     "FFF3D6", "7A4B00", height=18)

            total_l = len(d["lines"])
            for ln in d["lines"]:
                band(
                    f"Material {ln['sr']} of {total_l}   ·   {ln['line']}   ·   {ln['qty']} T   ·   "
                    f"{ln['pallets']} pallets   ·   IN {ln['in_cmpl']}/{ln['in_est']}   "
                    f"OUT {ln['out_cmpl']}/{ln['out_est']}",
                    "DCE8F7", "1F3A5F",
                )
                header(["Sr", "Material Line", "Move", "Qty (T)", "Loading", "Off-Loading",
                       "Status", "Vehicle", "Driver", "Waybill ID", "Waybill Status", "Container Transfer"])
                for j, mv in enumerate(ln["moves"], start=1):
                    w = mv["waybill"] or {}
                    if mv["draft"]:
                        label = "Draft (Direct)" if mv["direct"] else "Draft"
                    elif mv["done"]:
                        label = "Done (Direct)" if mv["direct"] else "Done"
                    else:
                        label = "Pending"
                    rr = data_row(
                        [ln["sr"], ln["line"], mv["type"], ln["qty"], mv["loading"] or "-",
                         mv["off_loading"] or "-", label, w.get("vehicle") or "-",
                         w.get("driver") or "-", w.get("name") or "-", w.get("status") or "-",
                         w.get("transfer") or "-"],
                        ["center", "left", "center", "right", "left", "left",
                         "center", "left", "left", "left", "center", "left"],
                        zebra=(j % 2 == 0),
                    )
                    ws.cell(rr, 4).number_format = "#,##0.00"
                    mc = ws.cell(rr, 3)
                    mc.font = Font(name=_FONT, size=10, bold=True,
                                   color="1F6FD1" if mv["type"] == "IN" else "B26A00")
                    status_cell(rr, 7, mv["done"], mv["direct"], mv["draft"])
            nxt(level=0, height=8)
            continue

        # ---- container / truck booking -------------------------------------
        band(
            f"Legs per {'truck' if d['unit_label'] == 'Trucks' else 'container'}: {d['legs']}   |   "
            f"{d['unit_label']}: {d['units']}   |   Estimated: {d['est']}   |   "
            f"Completed: {d['cmpl']}   |   Balance: {d['bal']}   |   Legs from {d['source']}",
            "F6F8FA", "3D4B59",
        )
        if d.get("unmatched_waybills"):
            band("Unmatched waybills (no free container/leg slot): " + ", ".join(d["unmatched_waybills"]),
                 "FFF3D6", "7A4B00", height=18)

        total_c = d.get("total_containers", len(d["containers"]))
        for c in d["containers"]:
            pct = _pct(c["cmpl"], d["legs"])
            cno = c["no"]
            suffix = "   (no container no. yet)" if c["placeholder"] else ""
            if c.get("transfer_in"):
                suffix += f"   ·   {c['transfer_in']}"
            band(
                f"Container {c['sr']} of {total_c}   ·   {cno}{suffix}   ·   "
                f"{c['cmpl']} / {d['legs']} legs ({pct}%)",
                "DCE8F7", "1F3A5F",
            )
            header(["Sr", "Container", "Leg", "Activity", "Loading", "Off-Loading",
                    "Status", "Vehicle", "Driver", "Waybill ID", "Waybill Status", "Container Transfer"])
            for lg in c["legs"]:
                w = lg["waybill"] or {}
                rr = data_row(
                    [c["sr"], cno, lg["leg"], lg["activity"] or "-", lg["loading"] or "-",
                     lg["off_loading"] or "-", "Done" if lg["done"] else "Pending",
                     w.get("vehicle") or "-", w.get("driver") or "-",
                     w.get("name") or "-", w.get("status") or "-", w.get("transfer") or "-"],
                    ["center", "left", "center", "left", "left", "left",
                     "center", "left", "left", "left", "center", "left"],
                    zebra=(lg["leg"] % 2 == 0),
                )
                status_cell(rr, 7, lg["done"], False)
        if d.get("transferred_out"):
            band(f"Containers transferred out of this booking: {len(d['transferred_out'])}", "FFF3D6", "7A4B00")
            for t in d["transferred_out"]:
                band(f"{t['no']}   ·   {t['text']}", "FFFFFF", "3D4B59", bold=False, height=18)
        nxt(level=0, height=8)

    ws.freeze_panes = "A2"
    _page_setup(ws)


@frappe.whitelist()
def export_booking_excel(
    from_date=None,
    to_date=None,
    customer=None,
    project=None,
    operation_type=None,
    search_term=None,
    kind="all",
    include_prediction=0,
):
    """Styled Excel honouring page filters + status tab.

    include_prediction=0 -> one sheet: booking summary
    include_prediction=1 -> ONE sheet: each booking's full data row followed by its
                            container / leg or material IN-OUT prediction (same as the dialog)
    """
    from io import BytesIO

    from openpyxl import Workbook

    include_prediction = cint(include_prediction)

    data = get_booking_report_data(
        from_date=from_date, to_date=to_date, customer=customer, project=project,
        operation_type=operation_type, search_term=search_term, limit=5000,
    )
    rows = [r for r in data["rows"] if kind in (None, "", "all") or r["kind"] == kind]

    wb = Workbook()
    ws = wb.active
    ws.title = "Booking Controller"

    if include_prediction:
        details = [get_leg_details(r["name"]) for r in rows]
        _write_prediction_sheet(ws, rows, details)
    else:
        _write_summary_sheet(ws, rows)

    buf = BytesIO()
    wb.save(buf)
    suffix = "_Prediction" if include_prediction else ""
    frappe.response["filename"] = f"Booking_Controller{suffix}_{frappe.utils.nowdate()}.xlsx"
    frappe.response["filecontent"] = buf.getvalue()
    frappe.response["type"] = "binary"