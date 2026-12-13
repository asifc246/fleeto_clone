import frappe
from frappe import _
from frappe.utils import flt, getdate


@frappe.whitelist()
def get_project_routes_query(doctype, txt, searchfield, start, page_len, filters):
    """
    Supplies the dropdown list for Transport Route.
    When a project is picked, it only returns routes inside that Project's custom_fleeto_project_routes.
    """
    project = filters.get("project") if filters else None
    if not project:
        return frappe.db.sql("""
            SELECT name, route_name
            FROM `tabTransport Route`
            WHERE name LIKE %(txt)s OR route_name LIKE %(txt)s
            LIMIT %(start)s, %(page_len)s
        """, {"txt": f"%{txt}%", "start": start, "page_len": page_len})

    return frappe.db.sql("""
        SELECT DISTINCT transport_route, transport_route
        FROM `tabFleet Route`
        WHERE parent = %(project)s
          AND parentfield = 'custom_fleeto_project_routes'
          AND transport_route LIKE %(txt)s
        ORDER BY idx ASC
        LIMIT %(start)s, %(page_len)s
    """, {
        "project": project,
        "txt": f"%{txt}%",
        "start": start,
        "page_len": page_len
    })


# --------------------------------------------------------------------------
# Main entry
# --------------------------------------------------------------------------
def execute(filters=None):
    filters = frappe._dict(filters or {})

    potential_routes = get_active_routes(filters)
    data, active_routes, other_trips, total_trips, daily = get_data_and_active_routes(filters, potential_routes)

    columns = get_columns(active_routes, filters, has_other=other_trips > 0)
    chart = get_chart_data(active_routes, data, daily, filters)
    summary = get_report_summary(data, active_routes, other_trips, total_trips)

    # columns, data, message, chart, report_summary
    return columns, data, None, chart, summary


# --------------------------------------------------------------------------
# Candidate routes
# --------------------------------------------------------------------------
def get_active_routes(filters):
    """
    Fetches candidate routes:
    - If transport_route filter is selected: limits to just that route.
    - If Project is specified: loads from Project's custom_fleeto_project_routes child table.
    - If Project is NOT specified: dynamically finds distinct routes from waybills.
    """
    project = filters.get("project")
    selected_route = filters.get("transport_route")

    if selected_route:
        return [selected_route]

    if project:
        fleet_routes = frappe.get_all(
            "Fleet Route",
            filters={"parent": project, "parentfield": "custom_fleeto_project_routes"},
            fields=["transport_route", "route_name"],
            order_by="idx asc"
        )
        seen = set()
        routes = []
        for r in fleet_routes:
            val = r.transport_route or r.route_name
            if val and val not in seen:
                seen.add(val)
                routes.append(val)
        return routes

    # When NO project is selected, discover all routes actively logged in Waybills
    conditions = ["pw.docstatus < 2"]
    if filters.get("from_date"):
        conditions.append("pw.posting_date >= %(from_date)s")
    if filters.get("to_date"):
        conditions.append("pw.posting_date <= %(to_date)s")

    where_clause = " AND ".join(conditions)

    return frappe.db.sql_list(f"""
        SELECT DISTINCT COALESCE(rd.route_master, rd.route_name) AS r_name
        FROM `tabProject Waybill` pw
        INNER JOIN `tabRoute Details` rd ON rd.parent = pw.name AND rd.parentfield = 'route_details'
        WHERE {where_clause}
          AND COALESCE(rd.route_master, rd.route_name) IS NOT NULL
        ORDER BY r_name ASC
    """, filters)


# --------------------------------------------------------------------------
# Columns
# --------------------------------------------------------------------------
def get_columns(active_routes, filters, has_other=False):
    columns = [
        {"label": _("Rank"), "fieldname": "sr_no", "fieldtype": "Int", "width": 60},
    ]

    if not filters.get("project"):
        columns.append({
            "label": _("Project"),
            "fieldname": "project",
            "fieldtype": "Link",
            "options": "Project",
            "width": 130
        })

    columns.extend([
        {"label": _("Truck No"), "fieldname": "vehicle", "fieldtype": "Link", "options": "Vehicle", "width": 115},
        {"label": _("Transporter"), "fieldname": "transporter", "fieldtype": "Link", "options": "Supplier", "width": 160},
        {"label": _("Driver ID"), "fieldname": "driver_id", "fieldtype": "Data", "width": 100},
        {"label": _("Driver Name"), "fieldname": "driver_name", "fieldtype": "Data", "width": 150},
    ])

    # Dynamic route columns (only routes that actually have trips)
    for idx, item in enumerate(active_routes):
        columns.append({
            "label": item["route"].strip(),
            "fieldname": f"route_{idx}",
            "fieldtype": "Int",
            "width": 130
        })

    # Trips that did not match any listed route, so each row still adds up
    if has_other:
        columns.append({
            "label": _("Other Routes"),
            "fieldname": "other_trips",
            "fieldtype": "Int",
            "width": 110
        })

    columns.extend([
        {"label": _("Total Trips"), "fieldname": "total_trips", "fieldtype": "Int", "width": 95},
        {"label": _("Share of Trips"), "fieldname": "share", "fieldtype": "Percent", "width": 110},
    ])

    return columns


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------
def get_data_and_active_routes(filters, potential_routes):
    conditions = ["pw.docstatus < 2"]

    if filters.get("project"):
        conditions.append("pw.project = %(project)s")
    if filters.get("customer"):
        conditions.append("pw.customer = %(customer)s")
    if filters.get("from_date"):
        conditions.append("pw.posting_date >= %(from_date)s")
    if filters.get("to_date"):
        conditions.append("pw.posting_date <= %(to_date)s")
    if filters.get("vehicle"):
        conditions.append("pw.vehicle = %(vehicle)s")
    if filters.get("transporter"):
        conditions.append("pw.transporter = %(transporter)s")

    where_clause = " AND ".join(conditions)

    records = frappe.db.sql(f"""
        SELECT
            pw.name AS waybill,
            pw.project,
            pw.vehicle,
            pw.transporter,
            COALESCE(pw.driver_salary_code, pw.driver_iqama_number, pw.driver) AS driver_id,
            pw.driver_name,
            pw.posting_date,
            COALESCE(rd.route_master, rd.route_name, CONCAT(TRIM(pw.loading_location), ' / ', TRIM(pw.delivery_location))) AS route_name
        FROM `tabProject Waybill` pw
        LEFT JOIN `tabRoute Details` rd ON rd.parent = pw.name AND rd.parentfield = 'route_details'
        WHERE {where_clause}
        ORDER BY pw.project ASC, pw.vehicle ASC
    """, filters, as_dict=True)

    def clean(val):
        return " ".join(str(val or "").strip().split()).upper()

    cleaned_route_names = {clean(r): r for r in potential_routes}
    route_totals = {r: 0 for r in potential_routes}
    other_total = 0
    daily = {}

    grouped = {}
    for r in records:
        group_key = (r.project, r.vehicle, r.driver_id) if not filters.get("project") else (r.vehicle, r.driver_id)

        if group_key not in grouped:
            grouped[group_key] = {
                "project": r.project or "",
                "vehicle": r.vehicle,
                "transporter": r.transporter or "",
                "driver_id": r.driver_id or "",
                "driver_name": r.driver_name or "",
                "total_trips": 0,
                "other_trips": 0,
                "route_counts": {}
            }

        target = grouped[group_key]
        target["total_trips"] += 1
        if r.posting_date:
            daily[r.posting_date] = daily.get(r.posting_date, 0) + 1

        matched_route = cleaned_route_names.get(clean(r.route_name))
        if matched_route:
            target["route_counts"][matched_route] = target["route_counts"].get(matched_route, 0) + 1
            route_totals[matched_route] += 1
        else:
            target["other_trips"] += 1
            other_total += 1

    # Keep only routes that actually have trips
    active_routes = [
        {"route": r, "total": route_totals[r]}
        for r in potential_routes if route_totals[r] > 0
    ]

    total_trips = sum(row["total_trips"] for row in grouped.values())

    # Rank trucks by trips (highest first)
    ranked = sorted(grouped.values(), key=lambda x: x["total_trips"], reverse=True)

    result = []
    for rank, row in enumerate(ranked, start=1):
        clean_row = {
            "sr_no": rank,
            "project": row["project"],
            "vehicle": row["vehicle"],
            "transporter": row["transporter"],
            "driver_id": row["driver_id"],
            "driver_name": row["driver_name"],
            "other_trips": row["other_trips"],
            "total_trips": row["total_trips"],
            "share": round(flt(row["total_trips"]) / total_trips * 100, 1) if total_trips else 0,
        }
        for idx, item in enumerate(active_routes):
            clean_row[f"route_{idx}"] = row["route_counts"].get(item["route"], 0)

        result.append(clean_row)

    return result, active_routes, other_total, total_trips, daily


# --------------------------------------------------------------------------
# Summary cards (the "statistics" strip above the table)
# --------------------------------------------------------------------------
def get_report_summary(data, active_routes, other_trips, total_trips):
    if not data:
        return []

    trucks = len(data)
    drivers = len({r["driver_id"] for r in data if r["driver_id"]})
    transporters = len({r["transporter"] for r in data if r["transporter"]})
    avg_per_truck = round(total_trips / trucks, 1) if trucks else 0

    summary = [
        {"value": total_trips, "label": _("Total Trips"), "datatype": "Int", "indicator": "Blue"},
        {"value": trucks, "label": _("Trucks Used"), "datatype": "Int", "indicator": "Blue"},
        {"value": drivers, "label": _("Drivers"), "datatype": "Int", "indicator": "Blue"},
        {"value": transporters, "label": _("Transporters"), "datatype": "Int", "indicator": "Blue"},
        {"value": avg_per_truck, "label": _("Avg Trips / Truck"), "datatype": "Float", "indicator": "Orange"},
    ]

    if active_routes:
        top_route = max(active_routes, key=lambda x: x["total"])
        summary.append({
            "value": top_route["route"],
            "label": _("Busiest Route ({0} trips)").format(top_route["total"]),
            "datatype": "Data",
            "indicator": "Green",
        })

    # Best performers (a truck/driver can appear in several rows, so aggregate first)
    for rows, label, name_key in (
        (aggregate(data, "vehicle"), _("Best Truck"), None),
        (aggregate(data, "driver_id", "driver_name"), _("Best Driver"), None),
        (aggregate(data, "transporter"), _("Best Transporter"), None),
    ):
        if rows:
            best = rows[0]
            share = round(best["total"] / total_trips * 100, 1) if total_trips else 0
            summary.append({
                "value": best["label"],
                "label": _("{0} ({1} trips, {2}%)").format(label, best["total"], share),
                "datatype": "Data",
                "indicator": "Green",
            })

    # Least active truck, useful to spot under-used vehicles
    trucks_ranked = aggregate(data, "vehicle")
    if len(trucks_ranked) > 1:
        lowest = trucks_ranked[-1]
        summary.append({
            "value": lowest["label"],
            "label": _("Least Active Truck ({0} trips)").format(lowest["total"]),
            "datatype": "Data",
            "indicator": "Orange",
        })

    if other_trips:
        summary.append({
            "value": other_trips,
            "label": _("Trips on Unlisted Routes"),
            "datatype": "Int",
            "indicator": "Red",
        })

    return summary


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def aggregate(data, key_field, label_field=None):
    """Sum total_trips per key (truck, driver, transporter), highest first."""
    totals = {}
    for r in data:
        key = r.get(key_field)
        if not key:
            continue
        label = key
        if label_field and r.get(label_field):
            label = r.get(label_field)
        entry = totals.setdefault(key, {"key": key, "label": label, "total": 0})
        entry["total"] += r["total_trips"]
    return sorted(totals.values(), key=lambda x: x["total"], reverse=True)


def _short(text, n=28):
    text = str(text).strip()
    return text if len(text) <= n else text[: n - 2] + ".."


# --------------------------------------------------------------------------
# Chart (optional, can be switched off with the 'Show Chart' filter)
# --------------------------------------------------------------------------
def get_chart_data(active_routes, data, daily, filters):
    """
    Chart is optional. Filters:
      - Show Chart: tick/untick to show or hide it
      - Chart By: Routes / Trucks / Drivers / Transporters / Daily Trend
      - Top N in Chart: 5 / 10 / 15 / All  (ignored for Daily Trend)
    """
    # Chart is optional: skip it entirely when the user turns it off
    if not filters.get("show_chart"):
        return None

    chart_by = filters.get("chart_by") or "Routes"
    limit = filters.get("chart_routes") or "10"

    # ---- Daily trend (line chart) ----
    if chart_by == "Daily Trend":
        days = sorted(daily.items(), key=lambda x: getdate(x[0]))
        if not days:
            return None
        return {
            "title": _("Daily Trips Trend"),
            "data": {
                "labels": [getdate(d).strftime("%d %b") for d, _c in days],
                "datasets": [{"name": _("Trips"), "values": [c for _d, c in days]}],
            },
            "type": "line",
            "height": 300,
            "colors": ["#4b7bec"],
            "fieldtype": "Int",
            "axisOptions": {"xIsSeries": 1},
            "lineOptions": {"regionFill": 1, "hideDots": 0},
        }

    # ---- Ranked bar charts ----
    if chart_by == "Trucks":
        items = aggregate(data, "vehicle")
        noun = _("Trucks")
    elif chart_by == "Drivers":
        items = aggregate(data, "driver_id", "driver_name")
        noun = _("Drivers")
    elif chart_by == "Transporters":
        items = aggregate(data, "transporter")
        noun = _("Transporters")
    else:
        items = sorted(
            [{"label": r["route"], "total": r["total"]} for r in active_routes],
            key=lambda x: x["total"], reverse=True
        )
        noun = _("Routes")

    if str(limit).lower() != "all":
        items = items[: int(limit)]

    title = _("Top {0} {1} by Trips").format(len(items), noun) if items else _("Trips by {0}").format(noun)
    if not items:
        return None

    return {
        "title": title,
        "data": {
            "labels": [_short(i["label"], 18) for i in items],
            "datasets": [{"name": _("Trips"), "values": [i["total"] for i in items]}],
        },
        "type": "bar",
        "height": 300,
        "colors": ["#4b7bec"],
        "fieldtype": "Int",
        "valuesOverPoints": 1,  # show the trip count on top of each bar
        "axisOptions": {"xIsSeries": 0},
        "barOptions": {"spaceRatio": 0.35},
    }