import frappe
from frappe import _
from frappe.utils import flt


GROUP_FIELD_MAP = {
	"Waybill": "way_bill",
	"Vehicle": "vehicle",
	"Creator": "created_by_full_name",
}


def execute(filters=None):
	filters = filters or {}
	group_by = filters.get("group_by") or "Waybill"
	columns = get_columns(group_by)
	raw_data = get_raw_data(filters)

	if group_by == "Waybill":
		data = group_data_by_key(raw_data, "way_bill", _("No Waybill"))
	elif group_by == "Vehicle":
		data = group_data_by_key(raw_data, "vehicle", _("Unassigned Vehicle"))
	elif group_by == "Creator":
		data = group_data_by_key(raw_data, "created_by_full_name", _("Unknown Creator"))
	else:
		data = [dict(row) for row in raw_data]
		if data:
			data.append(get_total_row(raw_data))

	return columns, data, None, None, get_report_summary(raw_data)


def get_columns(group_by=None):
	columns = [
		{
			"label": _("Waybill"),
			"fieldname": "way_bill",
			"fieldtype": "Link",
			"options": "Project Waybill",
			"width": 140,
		},
		{
			"label": _("W - Posting Date"),
			"fieldname": "waybill_posting_date",
			"fieldtype": "Date",
			"width": 120,
		},
		{
			"label": _("Expense"),
			"fieldname": "expense",
			"fieldtype": "Link",
			"options": "Fleet Trip Expense",
			"width": 150,
		},
		{
			"label": _("E - Posting Date"),
			"fieldname": "posting_date",
			"fieldtype": "Date",
			"width": 120,
		},
		{
			"label": _("Type"),
			"fieldname": "expense_kind",
			"fieldtype": "Data",
			"width": 110,
		},
		{
			"label": _("Vehicle"),
			"fieldname": "vehicle",
			"fieldtype": "Link",
			"options": "Vehicle",
			"width": 110,
		},
		{
			"label": _("Driver"),
			"fieldname": "driver_full_name",
			"fieldtype": "Data",
			"width": 150,
		},
		{
			"label": _("Amount"),
			"fieldname": "amount",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 115,
		},
		{
			"label": _("JE Total"),
			"fieldname": "je_total",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 115,
		},
		{
			"label": _("Journal Entry"),
			"fieldname": "journal_entry",
			"fieldtype": "Link",
			"options": "Journal Entry",
			"width": 140,
		},
		{
			"label": _("Paid Amount"),
			"fieldname": "paid_amount",
			"fieldtype": "Currency",
			"options": "currency",
			"width": 115,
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
			"width": 110,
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

	first_field = GROUP_FIELD_MAP.get(group_by)
	if not first_field:
		return columns

	first_col = None
	rest = []
	for col in columns:
		if col["fieldname"] == first_field and first_col is None:
			first_col = col
		else:
			rest.append(col)
	return [first_col, *rest] if first_col else columns


def get_conditions(filters):
	conditions = [
		"fte.docstatus < 2",
		"fte.expense_type = 'Diesel'",
		"(fte.status IS NULL OR fte.status != 'Cancelled')",
	]
	values = {}

	if filters.get("company"):
		conditions.append("fte.company = %(company)s")
		values["company"] = filters.get("company")

	date_basis = (filters.get("date_basis") or "Expense").strip()
	if date_basis == "Waybill":
		if filters.get("waybill_from_date"):
			conditions.append("pw.posting_date >= %(waybill_from_date)s")
			values["waybill_from_date"] = filters.get("waybill_from_date")
		if filters.get("waybill_to_date"):
			conditions.append("pw.posting_date <= %(waybill_to_date)s")
			values["waybill_to_date"] = filters.get("waybill_to_date")
	else:
		if filters.get("from_date"):
			conditions.append("fte.posting_date >= %(from_date)s")
			values["from_date"] = filters.get("from_date")
		if filters.get("to_date"):
			conditions.append("fte.posting_date <= %(to_date)s")
			values["to_date"] = filters.get("to_date")

	if filters.get("way_bill"):
		conditions.append("fte.way_bill = %(way_bill)s")
		values["way_bill"] = filters.get("way_bill")

	if filters.get("created_by_full_name"):
		conditions.append("fte.owner = %(created_by_full_name)s")
		values["created_by_full_name"] = filters.get("created_by_full_name")

	if filters.get("payment_status"):
		conditions.append("fte.payment_status = %(payment_status)s")
		values["payment_status"] = filters.get("payment_status")

	if filters.get("vehicle"):
		conditions.append(
			"(fte.vehicle = %(vehicle)s OR ((fte.vehicle IS NULL OR fte.vehicle = '') AND pw.vehicle = %(vehicle)s))"
		)
		values["vehicle"] = filters.get("vehicle")

	if filters.get("driver_full_name"):
		conditions.append(
			"(fte.driver = %(driver_full_name)s OR ((fte.driver IS NULL OR fte.driver = '') AND pw.driver = %(driver_full_name)s))"
		)
		values["driver_full_name"] = filters.get("driver_full_name")

	if filters.get("project"):
		conditions.append(
			"(fte.project = %(project)s OR ((fte.project IS NULL OR fte.project = '') AND pw.project = %(project)s))"
		)
		values["project"] = filters.get("project")

	return " AND ".join(conditions), values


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
                WHEN fte.payment_status = 'Paid' THEN COALESCE(u_pe.full_name, u_jv.full_name, '')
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
		grouped.setdefault(row.get(group_key) or default_label, []).append(row)

	final_data = []
	for group_title, items in grouped.items():
		totals = _money_fields(items)
		currency = items[0].get("currency") if items else ""
		waybill_count = len(
			{(row.get("way_bill") or "").strip() for row in items if (row.get("way_bill") or "").strip()}
		)
		waybill_dates = sorted(
			{row.get("waybill_posting_date") for row in items if row.get("waybill_posting_date")}
		)
		header_waybill_date = None
		if group_key == "way_bill":
			header_waybill_date = items[0].get("waybill_posting_date")
		elif len(waybill_dates) == 1:
			header_waybill_date = waybill_dates[0]

		header = {
			"name": f"{group_title}_header",
			"way_bill": (
				group_title if group_key == "way_bill" else _("{0} waybill(s)").format(waybill_count)
			),
			"waybill_posting_date": header_waybill_date,
			"expense": _("{0} expense(s)").format(len(items)),
			"posting_date": None,
			"expense_kind": "",
			"vehicle": items[0].get("vehicle") or "",
			"driver_full_name": items[0].get("driver_full_name") or "",
			"journal_entry": None,
			"payment_status": "",
			"created_by_full_name": "",
			"project": items[0].get("project") or "",
			"currency": currency,
			"indent": 0,
			"is_group_header": 1,
			"has_value": True,
			**totals,
		}
		if group_key == "vehicle":
			header["vehicle"] = group_title
		elif group_key == "created_by_full_name":
			header["created_by_full_name"] = group_title
		final_data.append(header)
		for item in items:
			child = dict(item)
			child["indent"] = 1
			final_data.append(child)

	final_data.append(get_total_row(raw_data))
	return final_data


def get_total_row(raw_data):
	totals = _money_fields(raw_data)
	currency = raw_data[0].get("currency") if raw_data else ""
	return {
		"name": "grand_total_row",
		"way_bill": _("Total"),
		"waybill_posting_date": None,
		"expense": "",
		"posting_date": None,
		"expense_kind": "",
		"vehicle": "",
		"driver_full_name": "",
		"journal_entry": None,
		"payment_status": "",
		"created_by_full_name": "",
		"project": "",
		"currency": currency,
		"indent": 0,
		"is_total_row": 1,
		"has_value": True,
		**totals,
	}


def get_report_summary(data):
	if not data:
		return []

	totals = _money_fields(data)
	waybills = {(r.get("way_bill") or "").strip() for r in data if (r.get("way_bill") or "").strip()}
	currency = data[0].get("currency") if data else ""

	return [
		{
			"value": totals["amount"],
			"label": _("Total Amount"),
			"datatype": "Currency",
			"currency": currency,
		},
		{
			"value": totals["je_total"],
			"label": _("JE Total"),
			"datatype": "Currency",
			"currency": currency,
			"indicator": "Blue",
		},
		{
			"value": totals["paid_amount"],
			"label": _("Total Paid"),
			"datatype": "Currency",
			"currency": currency,
			"indicator": "Green",
		},
		{
			"value": totals["outstanding_amount"],
			"label": _("Total Outstanding"),
			"datatype": "Currency",
			"currency": currency,
			"indicator": "Orange" if totals["outstanding_amount"] > 0 else "Green",
		},
		{
			"value": len(data),
			"label": _("Expense Count"),
			"datatype": "Int",
		},
		{
			"value": len(waybills),
			"label": _("Waybill Count"),
			"datatype": "Int",
		},
	]
