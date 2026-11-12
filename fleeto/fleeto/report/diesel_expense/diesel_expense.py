import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
    if not filters:
        filters = {}

    columns = get_columns()
    raw_data = get_raw_data(filters)

    if filters.get("group_by_creator", 1):
        data = group_data_by_creator(raw_data)
    else:
        data = list(raw_data)
        if data:
            data.append(get_total_row(raw_data))

    report_summary = get_report_summary(raw_data)

    # Return None for chart
    return columns, data, None, None, report_summary


def get_columns():
    return [
        {
            "label": _("Expense ID"),
            "fieldname": "name",
            "fieldtype": "Link",
            "options": "Fleet Trip Expense",
            "width": 145,
        },
        {
            "label": _("Posting Date"),
            "fieldname": "posting_date",
            "fieldtype": "Date",
            "width": 105,
        },
        {
            "label": _("Waybill"),
            "fieldname": "way_bill",
            "fieldtype": "Link",
            "options": "Project Waybill",
            "width": 135,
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
            "width": 170,
        },
        {
            "label": _("Diesel Amount"),
            "fieldname": "amount",
            "fieldtype": "Currency",
            "options": "currency",
            "width": 125,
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
            "width": 120,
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
            "width": 160,
        },
        {
            "label": _("Paid By"),
            "fieldname": "paid_by_full_name",
            "fieldtype": "Data",
            "width": 160,
        },
        {
            "label": _("Payment Ref"),
            "fieldname": "payment_ref",
            "fieldtype": "Dynamic Link",
            "options": "payment_ref_type",
            "width": 130,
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
            fte.name,
            fte.posting_date,
            fte.way_bill,
            fte.vehicle,
            COALESCE(d.full_name, fte.driver) AS driver_full_name,
            fte.amount,
            fte.paid_amount,
            fte.outstanding_amount,
            fte.payment_status,
            COALESCE(u_create.full_name, fte.owner) AS created_by_full_name,
            CASE 
                WHEN fte.payment_entry IS NOT NULL AND fte.payment_entry != '' THEN fte.payment_entry
                WHEN fte.journal_entry IS NOT NULL AND fte.journal_entry != '' THEN fte.journal_entry
                ELSE ''
            END AS payment_ref,
            CASE 
                WHEN fte.payment_entry IS NOT NULL AND fte.payment_entry != '' THEN 'Payment Entry'
                WHEN fte.journal_entry IS NOT NULL AND fte.journal_entry != '' THEN 'Journal Entry'
                ELSE ''
            END AS payment_ref_type,
            CASE 
                WHEN fte.payment_status IN ('Paid', 'Partially Paid') THEN COALESCE(u_pe.full_name, u_jv.full_name, '')
                ELSE ''
            END AS paid_by_full_name,
            fte.currency,
            fte.project
        FROM
            `tabFleet Trip Expense` fte
        LEFT JOIN
            `tabDriver` d ON fte.driver = d.name
        LEFT JOIN
            `tabUser` u_create ON fte.owner = u_create.name
        LEFT JOIN
            `tabPayment Entry` pe ON fte.payment_entry = pe.name
        LEFT JOIN
            `tabUser` u_pe ON pe.modified_by = u_pe.name
        LEFT JOIN
            `tabJournal Entry` jv ON fte.journal_entry = jv.name
        LEFT JOIN
            `tabUser` u_jv ON jv.modified_by = u_jv.name
        {conditions}
        ORDER BY
            u_create.full_name ASC, fte.posting_date DESC
    """,
        values,
        as_dict=1,
    )


def group_data_by_creator(raw_data):
    if not raw_data:
        return []

    from collections import OrderedDict

    grouped = OrderedDict()
    for row in raw_data:
        creator = row.get("created_by_full_name") or _("System / Unknown")
        grouped.setdefault(creator, []).append(row)

    final_data = []

    for creator_name, items in grouped.items():
        subtotal_amount = sum(flt(item.get("amount")) for item in items)
        subtotal_paid = sum(flt(item.get("paid_amount")) for item in items)
        subtotal_outstanding = sum(flt(item.get("outstanding_amount")) for item in items)
        currency = items[0].get("currency") if items else ""

        # Parent subtotal row
        final_data.append(
            {
                "name": f"<b>{creator_name} ({len(items)})</b>",
                "created_by_full_name": f"<b>{creator_name}</b>",
                "amount": subtotal_amount,
                "paid_amount": subtotal_paid,
                "outstanding_amount": subtotal_outstanding,
                "currency": currency,
                "indent": 0,
                "has_value": True,
            }
        )

        # Child transaction rows
        for item in items:
            child_row = dict(item)
            child_row["indent"] = 1
            final_data.append(child_row)

    # Append bottom Grand Total row
    final_data.append(get_total_row(raw_data))

    return final_data


def get_total_row(raw_data):
    total_amount = sum(flt(row.get("amount")) for row in raw_data)
    total_paid = sum(flt(row.get("paid_amount")) for row in raw_data)
    total_outstanding = sum(flt(row.get("outstanding_amount")) for row in raw_data)
    currency = raw_data[0].get("currency") if raw_data else ""

    return {
        "name": f"<b>{_('Total')}</b>",
        "posting_date": None,
        "way_bill": "",
        "vehicle": "",
        "driver_full_name": "",
        "amount": total_amount,
        "paid_amount": total_paid,
        "outstanding_amount": total_outstanding,
        "payment_status": "",
        "created_by_full_name": "",
        "paid_by_full_name": "",
        "payment_ref": "",
        "project": "",
        "currency": currency,
        "indent": 0,
        "has_value": True,
    }


def get_report_summary(data):
    if not data:
        return []

    total_diesel = sum(flt(row.get("amount")) for row in data)
    total_paid = sum(flt(row.get("paid_amount")) for row in data)
    total_outstanding = sum(flt(row.get("outstanding_amount")) for row in data)
    currency = data[0].get("currency") if data else ""

    return [
        {
            "value": total_diesel,
            "label": _("Total Diesel"),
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
            "label": _("Count"),
            "datatype": "Int",
        },
    ]