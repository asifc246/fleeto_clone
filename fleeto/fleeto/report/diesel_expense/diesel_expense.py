import frappe
from frappe import _
from frappe.utils import cint, flt


def execute(filters=None):
    if not filters:
        filters = {}

    columns = get_columns()
    raw_data = get_raw_data(filters)

    group_by = filters.get("group_by", "None")

    if group_by == "Creator":
        data = group_data_by_key(raw_data, group_key="created_by_full_name", default_label=_("Unknown Creator"))
    elif group_by == "Vehicle":
        data = group_data_by_key(raw_data, group_key="vehicle", default_label=_("Unassigned Vehicle"))
    else:
        # Flat view
        data = []
        for row in raw_data:
            flat_row = dict(row)
            flat_row.pop("indent", None)
            data.append(flat_row)

        if data:
            data.append(get_total_row(raw_data))

    report_summary = get_report_summary(raw_data)

    return columns, data, None, None, report_summary


def group_data_by_key(raw_data, group_key, default_label):
    if not raw_data:
        return []

    from collections import OrderedDict

    grouped = OrderedDict()
    for row in raw_data:
        key_val = row.get(group_key) or default_label
        grouped.setdefault(key_val, []).append(row)

    final_data = []

    for group_title, items in grouped.items():
        subtotal_original = sum(flt(item.get("diesel_original")) for item in items)
        subtotal_extra = sum(flt(item.get("diesel_extra")) for item in items)
        subtotal_deduction = sum(flt(item.get("diesel_deduction")) for item in items)
        subtotal_final = sum(flt(item.get("diesel_final")) for item in items)
        subtotal_paid = sum(flt(item.get("paid_amount")) for item in items)
        subtotal_outstanding = sum(flt(item.get("outstanding_amount")) for item in items)
        currency = items[0].get("currency") if items else ""

        # Parent subtotal row
        header_row = {
            "name": f"{group_title}_header",
            "way_bill": f"<b>{group_title} ({len(items)})</b>",
            "diesel_original": subtotal_original,
            "diesel_extra": subtotal_extra,
            "diesel_deduction": subtotal_deduction,
            "diesel_final": subtotal_final,
            "paid_amount": subtotal_paid,
            "outstanding_amount": subtotal_outstanding,
            "currency": currency,
            "indent": 0,
            "has_value": True,
        }

        # Keep the group label clear in its own column as well
        if group_key == "vehicle":
            header_row["vehicle"] = f"<b>{group_title}</b>"
        elif group_key == "created_by_full_name":
            header_row["created_by_full_name"] = f"<b>{group_title}</b>"

        final_data.append(header_row)

        # Child transactions
        for item in items:
            child_row = dict(item)
            child_row["indent"] = 1
            final_data.append(child_row)

    # Append bottom Grand Total row
    final_data.append(get_total_row(raw_data))
    return final_data


def get_columns():
    return [
        {
            "label": _("Waybill"),
            "fieldname": "way_bill",
            "fieldtype": "Link",
            "options": "Project Waybill",
            "width": 145,
        },
        {
            "label": _("Posting Date"),
            "fieldname": "posting_date",
            "fieldtype": "Date",
            "width": 105,
        },
        {
            "label": _("Vehicle"),
            "fieldname": "vehicle",
            "fieldtype": "Link",
            "options": "Vehicle",
            "width": 110,
        },
        {
            "label": _("Driver Full Name"),
            "fieldname": "driver_full_name",
            "fieldtype": "Data",
            "width": 160,
        },
        {
            "label": _("Diesel Original"),
            "fieldname": "diesel_original",
            "fieldtype": "Currency",
            "options": "currency",
            "width": 120,
        },
        {
            "label": _("Diesel Extra"),
            "fieldname": "diesel_extra",
            "fieldtype": "Currency",
            "options": "currency",
            "width": 110,
        },
        {
            "label": _("Diesel Deduction"),
            "fieldname": "diesel_deduction",
            "fieldtype": "Currency",
            "options": "currency",
            "width": 120,
        },
        {
            "label": _("Diesel Final"),
            "fieldname": "diesel_final",
            "fieldtype": "Currency",
            "options": "currency",
            "width": 120,
        },
        {
            "label": _("Paid Amount"),
            "fieldname": "paid_amount",
            "fieldtype": "Currency",
            "options": "currency",
            "width": 120,
        },
        {
            "label": _("Outstanding"),
            "fieldname": "outstanding_amount",
            "fieldtype": "Currency",
            "options": "currency",
            "width": 115,
        },
        {
            "label": _("Payment Status"),
            "fieldname": "payment_status",
            "fieldtype": "Data",
            "width": 115,
        },
        {
            "label": _("Created By"),
            "fieldname": "created_by_full_name",
            "fieldtype": "Data",
            "width": 140,
        },
        {
            "label": _("Project"),
            "fieldname": "project",
            "fieldtype": "Link",
            "options": "Project",
            "width": 120,
        },
    ]


def get_conditions(filters):
    # docstatus < 2 excludes cancelled Fleet Trip Expenses
    conditions = ["fte.docstatus < 2", "fte.expense_type = 'Diesel'"]
    values = {}

    if filters.get("company"):
        conditions.append("fte.company = %(company)s")
        values["company"] = filters.get("company")

    if filters.get("from_date"):
        conditions.append("fte.posting_date >= %(from_date)s")
        values["from_date"] = filters.get("from_date")

    if filters.get("to_date"):
        conditions.append("fte.posting_date <= %(to_date)s")
        values["to_date"] = filters.get("to_date")

    if filters.get("vehicle"):
        conditions.append("fte.vehicle = %(vehicle)s")
        values["vehicle"] = filters.get("vehicle")

    if filters.get("driver_full_name"):
        conditions.append("d.full_name LIKE %(driver_full_name)s")
        values["driver_full_name"] = f"%{filters.get('driver_full_name')}%"

    if filters.get("created_by_full_name"):
        conditions.append("u_create.full_name LIKE %(created_by_full_name)s")
        values["created_by_full_name"] = f"%{filters.get('created_by_full_name')}%"

    if filters.get("payment_status"):
        conditions.append("fte.payment_status = %(payment_status)s")
        values["payment_status"] = filters.get("payment_status")

    if filters.get("way_bill"):
        conditions.append("fte.way_bill = %(way_bill)s")
        values["way_bill"] = filters.get("way_bill")

    if filters.get("project"):
        conditions.append("fte.project = %(project)s")
        values["project"] = filters.get("project")

    condition_str = f"WHERE {' AND '.join(conditions)}"
    return condition_str, values


def get_raw_data(filters):
    conditions, values = get_conditions(filters)

    return frappe.db.sql(
        f"""
        SELECT
            fte.way_bill,
            fte.way_bill AS name,
            MAX(fte.posting_date) AS posting_date,
            MAX(fte.vehicle) AS vehicle,
            COALESCE(MAX(d.full_name), MAX(fte.driver)) AS driver_full_name,
            COALESCE(MAX(pw.diesel_original), 0.0) AS diesel_original,
            COALESCE(MAX(pw.diesel_extra), 0.0) AS diesel_extra,
            COALESCE(MAX(pw.diesel_deduction), 0.0) AS diesel_deduction,
            COALESCE(MAX(pw.diesel_final), 0.0) AS diesel_final,
            SUM(fte.amount) AS amount,
            SUM(fte.paid_amount) AS paid_amount,
            CASE 
                WHEN COALESCE(MAX(pw.diesel_final), 0.0) > SUM(fte.paid_amount) 
                THEN (COALESCE(MAX(pw.diesel_final), 0.0) - SUM(fte.paid_amount))
                ELSE 0.0
            END AS outstanding_amount,
            CASE 
                WHEN SUM(fte.paid_amount) <= 0 THEN 'Unpaid'
                WHEN SUM(fte.paid_amount) >= COALESCE(MAX(pw.diesel_final), 0.0) AND COALESCE(MAX(pw.diesel_final), 0.0) > 0 THEN 'Paid'
                ELSE 'Partially Paid'
            END AS payment_status,
            COALESCE(MAX(u_create.full_name), MAX(fte.owner)) AS created_by_full_name,
            MAX(fte.currency) AS currency,
            MAX(fte.project) AS project
        FROM
            `tabFleet Trip Expense` fte
        INNER JOIN
            `tabProject Waybill` pw ON TRIM(fte.way_bill) = TRIM(pw.name) AND pw.docstatus < 2
        LEFT JOIN
            `tabDriver` d ON fte.driver = d.name
        LEFT JOIN
            `tabUser` u_create ON fte.owner = u_create.name
        {conditions}
        GROUP BY
            fte.way_bill
        ORDER BY
            posting_date DESC, fte.way_bill DESC
    """,
        values,
        as_dict=1,
    )


def get_raw_data(filters):
    conditions, values = get_conditions(filters)

    pw_columns = frappe.db.get_table_columns("Project Waybill")
    status_condition = ""
    if "status" in pw_columns:
        status_condition = "AND (pw.status != 'Cancelled' OR pw.status IS NULL)"

    return frappe.db.sql(
        f"""
        SELECT
            fte.way_bill,
            fte.way_bill AS name,
            MAX(fte.posting_date) AS posting_date,
            MAX(fte.vehicle) AS vehicle,
            COALESCE(MAX(d.full_name), MAX(fte.driver)) AS driver_full_name,
            COALESCE(MAX(pw.diesel_original), 0.0) AS diesel_original,
            COALESCE(MAX(pw.diesel_extra), 0.0) AS diesel_extra,
            COALESCE(MAX(pw.diesel_deduction), 0.0) AS diesel_deduction,
            COALESCE(MAX(pw.diesel_final), 0.0) AS diesel_final,
            SUM(fte.amount) AS amount,

            -- Paid amount capped at diesel_final (shows 16.77 instead of 23.29)
            CASE 
                WHEN COALESCE(MAX(pw.diesel_final), 0.0) > 0 AND SUM(fte.paid_amount) > MAX(pw.diesel_final) 
                    THEN MAX(pw.diesel_final)
                ELSE SUM(fte.paid_amount)
            END AS paid_amount,

            -- Outstanding amount
            CASE 
                WHEN COALESCE(MAX(pw.diesel_final), 0.0) > SUM(fte.paid_amount) 
                    THEN (COALESCE(MAX(pw.diesel_final), 0.0) - SUM(fte.paid_amount))
                ELSE 0.0
            END AS outstanding_amount,

            -- Payment Status
            CASE 
                WHEN SUM(fte.paid_amount) <= 0 THEN 'Unpaid'
                WHEN SUM(fte.paid_amount) >= COALESCE(MAX(pw.diesel_final), 0.0) AND COALESCE(MAX(pw.diesel_final), 0.0) > 0 THEN 'Paid'
                ELSE 'Partially Paid'
            END AS payment_status,

            COALESCE(MAX(u_create.full_name), MAX(fte.owner)) AS created_by_full_name,
            MAX(fte.currency) AS currency,
            MAX(fte.project) AS project
        FROM
            `tabFleet Trip Expense` fte
        INNER JOIN
            `tabProject Waybill` pw 
            ON TRIM(REPLACE(fte.way_bill, '\r', '')) = TRIM(REPLACE(pw.name, '\r', ''))
            AND pw.docstatus < 2
            {status_condition}
        LEFT JOIN
            `tabDriver` d ON fte.driver = d.name
        LEFT JOIN
            `tabUser` u_create ON fte.owner = u_create.name
        {conditions}
        AND fte.status != 'Cancelled'
        GROUP BY
            fte.way_bill
        ORDER BY
            posting_date DESC, fte.way_bill DESC
    """,
        values,
        as_dict=1,
    )
def get_total_row(raw_data):
    total_original = sum(flt(row.get("diesel_original")) for row in raw_data)
    total_extra = sum(flt(row.get("diesel_extra")) for row in raw_data)
    total_deduction = sum(flt(row.get("diesel_deduction")) for row in raw_data)
    total_final = sum(flt(row.get("diesel_final")) for row in raw_data)
    total_paid = sum(flt(row.get("paid_amount")) for row in raw_data)
    total_outstanding = sum(flt(row.get("outstanding_amount")) for row in raw_data)
    currency = raw_data[0].get("currency") if raw_data else ""

    return {
        "name": "grand_total_row",
        "way_bill": f"<b>{_('Total')}</b>",
        "posting_date": None,
        "vehicle": "",
        "driver_full_name": "",
        "diesel_original": total_original,
        "diesel_extra": total_extra,
        "diesel_deduction": total_deduction,
        "diesel_final": total_final,
        "paid_amount": total_paid,
        "outstanding_amount": total_outstanding,
        "payment_status": "",
        "created_by_full_name": "",
        "project": "",
        "currency": currency,
        "indent": 0,
        "has_value": True,
    }


def get_report_summary(data):
    if not data:
        return []

    total_final = sum(flt(row.get("diesel_final")) for row in data)
    total_paid = sum(flt(row.get("paid_amount")) for row in data)
    total_outstanding = sum(flt(row.get("outstanding_amount")) for row in data)
    currency = data[0].get("currency") if data else ""

    return [
        {
            "value": total_final,
            "label": _("Total Final Diesel"),
            "datatype": "Currency",
            "currency": currency,
        },
        {
            "value": total_paid,
            "label": _("Total Paid"),
            "datatype": "Currency",
            "currency": currency,
            "indicator": "Green",
        },
        {
            "value": total_outstanding,
            "label": _("Total Outstanding"),
            "datatype": "Currency",
            "currency": currency,
            "indicator": "Orange" if total_outstanding > 0 else "Green",
        },
        {
            "value": len(data),
            "label": _("Waybill Count"),
            "datatype": "Int",
        },
    ]