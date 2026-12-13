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

	pw_status = ""
	if "status" in frappe.db.get_table_columns("Project Waybill"):
		pw_status = "AND IFNULL(pw.status, '') != 'Cancelled'"

	query = f"""
		SELECT
			fte.way_bill,
			pw.posting_date AS waybill_posting_date,
			fte.name AS expense,
			fte.name AS name,
			fte.posting_date,
			fte.remarks,
			IFNULL(NULLIF(fte.vehicle, ''), pw.vehicle) AS vehicle,
			COALESCE(d_fte.full_name, d_pw.full_name, fte.driver, pw.driver) AS driver_full_name,
			fte.amount AS amount,
			CASE
				WHEN je.docstatus = 1 THEN COALESCE(NULLIF(je.total_credit, 0), je.total_debit, 0)
				ELSE 0
			END AS je_total,
			CASE WHEN je.docstatus = 1 THEN je.name ELSE NULL END AS journal_entry,
			CASE
				WHEN IFNULL(NULLIF(fte.payment_status, ''), 'Unpaid') = 'Paid' THEN fte.amount
				WHEN IFNULL(NULLIF(fte.payment_status, ''), 'Unpaid') = 'Unpaid' THEN 0
				ELSE IFNULL(fte.paid_amount, 0)
			END AS paid_amount,
			CASE
				WHEN IFNULL(NULLIF(fte.payment_status, ''), 'Unpaid') = 'Paid' THEN 0
				WHEN IFNULL(NULLIF(fte.payment_status, ''), 'Unpaid') = 'Unpaid' THEN fte.amount
				ELSE GREATEST(fte.amount - IFNULL(fte.paid_amount, 0), 0)
			END AS outstanding_amount,
			IFNULL(NULLIF(fte.payment_status, ''), 'Unpaid') AS payment_status,
			COALESCE(u.full_name, fte.owner) AS created_by_full_name,
			fte.currency,
			IFNULL(NULLIF(fte.project, ''), pw.project) AS project
		FROM `tabFleet Trip Expense` fte
		INNER JOIN `tabProject Waybill` pw
			ON pw.name = fte.way_bill
			AND pw.docstatus < 2
			{pw_status}
		LEFT JOIN `tabJournal Entry` je
			ON je.name = fte.journal_entry
		LEFT JOIN `tabDriver` d_fte
			ON d_fte.name = fte.driver
		LEFT JOIN `tabDriver` d_pw
			ON d_pw.name = pw.driver
			AND (fte.driver IS NULL OR fte.driver = '')
		LEFT JOIN `tabUser` u
			ON u.name = fte.owner
		WHERE {conditions}
		ORDER BY fte.posting_date DESC, fte.way_bill DESC, fte.name DESC
	"""

	rows = frappe.db.sql(query, values, as_dict=1)
	_apply_expense_kinds(rows)
	return rows


def _apply_expense_kinds(rows):
	if not rows:
		return

	adj_by_expense = {}
	if frappe.db.exists("DocType", "Waybill Diesel Adjustment"):
		names = [row.expense for row in rows if row.get("expense")]
		if names:
			for chunk_start in range(0, len(names), 500):
				chunk = names[chunk_start : chunk_start + 500]
				for adj in frappe.get_all(
					"Waybill Diesel Adjustment",
					filters={"trip_expense": ["in", chunk], "parenttype": "Project Waybill"},
					fields=["trip_expense", "adjustment_type"],
				):
					kind = (adj.adjustment_type or "").strip()
					if kind:
						adj_by_expense[adj.trip_expense] = kind

	for row in rows:
		kind = adj_by_expense.get(row.get("expense") or "")
		if not kind:
			remarks = (row.get("remarks") or "").lower()
			if "extra" in remarks:
				kind = "Extra"
			elif "deduction" in remarks:
				kind = "Deduction"
			else:
				kind = "Diesel"
		row["expense_kind"] = kind

		if kind == "Deduction" or flt(row.get("amount")) < 0:
			row["expense_kind"] = "Deduction"
			row["amount"] = -abs(flt(row.get("amount")))
			row["je_total"] = -abs(flt(row.get("je_total")))
			row["paid_amount"] = -abs(flt(row.get("paid_amount")))
			if row.get("payment_status") != "Paid":
				row["outstanding_amount"] = -max(
					abs(flt(row.get("amount"))) - abs(flt(row.get("paid_amount"))), 0
				)
			else:
				row["outstanding_amount"] = 0

		row.pop("remarks", None)


def _money_fields(rows):
	return {
		"amount": sum(flt(r.get("amount")) for r in rows),
		"je_total": sum(flt(r.get("je_total")) for r in rows),
		"paid_amount": sum(flt(r.get("paid_amount")) for r in rows),
		"outstanding_amount": sum(flt(r.get("outstanding_amount")) for r in rows),
	}


def group_data_by_key(raw_data, group_key, default_label):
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