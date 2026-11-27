import frappe
from frappe import _
from frappe.utils import cint, getdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	columns = get_columns()
	data = get_data(filters)
	return columns, data


def execute_for_type(filters=None, chargeable_type: str | None = None):
	filters = frappe._dict(filters or {})
	if chargeable_type:
		filters.chargeable_type = chargeable_type
	columns = get_columns(chargeable_type=chargeable_type)
	data = get_data(filters)
	return columns, data


def get_columns(chargeable_type: str | None = None):
	chargeable_type = (chargeable_type or "").strip()
	columns = [
		{
			"label": _("Chargeable Waybill"),
			"fieldname": "waybill",
			"fieldtype": "Link",
			"options": "Project Waybill",
			"width": 150,
		},
		{
			"label": _("Project"),
			"fieldname": "project",
			"fieldtype": "Link",
			"options": "Project",
			"width": 130,
		},
		{
			"label": _("Customer"),
			"fieldname": "customer",
			"fieldtype": "Link",
			"options": "Customer",
			"width": 140,
		},
		{
			"label": _("Booking"),
			"fieldname": "booking_number",
			"fieldtype": "Link",
			"options": "Sales Order",
			"width": 130,
		},
	]
	if not chargeable_type:
		columns.append(
			{
				"label": _("Type"),
				"fieldname": "chargeable_type",
				"fieldtype": "Data",
				"width": 130,
			}
		)
	columns.extend(
		[
			{
				"label": _("Container Number"),
				"fieldname": "container_number",
				"fieldtype": "Data",
				"width": 140,
			},
			{
				"label": _("Container Type"),
				"fieldname": "container_type",
				"fieldtype": "Data",
				"width": 100,
			},
			{
				"label": _("Item"),
				"fieldname": "item",
				"fieldtype": "Link",
				"options": "Item",
				"width": 130,
			},
			{
				"label": _("Rate"),
				"fieldname": "rate",
				"fieldtype": "Currency",
				"width": 110,
			},
		]
	)
	if chargeable_type != "Monthly Basic":
		columns.extend(
			[
				{
					"label": _("Outsource Cost"),
					"fieldname": "outsource_cost",
					"fieldtype": "Currency",
					"width": 120,
				},
				{
					"label": _("Transporter"),
					"fieldname": "transporter",
					"fieldtype": "Link",
					"options": "Supplier",
					"width": 130,
				},
				{
					"label": _("City Path"),
					"fieldname": "city_path",
					"fieldtype": "Data",
					"width": 160,
				},
				{
					"label": _("Routes Completed"),
					"fieldname": "routes_completed_label",
					"fieldtype": "Data",
					"width": 120,
				},
				{
					"label": _("Routes Incomplete"),
					"fieldname": "routes_incomplete",
					"fieldtype": "Int",
					"width": 120,
				},
			]
		)
	if chargeable_type != "Container Movement":
		columns.append(
			{
				"label": _("Vehicle"),
				"fieldname": "vehicle",
				"fieldtype": "Link",
				"options": "Vehicle",
				"width": 110,
			}
		)
	columns.extend(
		[
			{
				"label": _("Closing Date"),
				"fieldname": "closing_date",
				"fieldtype": "Date",
				"width": 110,
			},
			{
				"label": _("Sales Invoice"),
				"fieldname": "sales_invoice",
				"fieldtype": "Link",
				"options": "Sales Invoice",
				"width": 140,
			},
			{
				"label": _("Invoice Date"),
				"fieldname": "invoice_date",
				"fieldtype": "Date",
				"width": 110,
			},
			{
				"label": _("Invoice Docstatus"),
				"fieldname": "invoice_docstatus",
				"fieldtype": "Data",
				"width": 120,
			},
			{
				"label": _("Invoicing Status"),
				"fieldname": "invoicing_status",
				"fieldtype": "Data",
				"width": 120,
			},
			{
				"label": _("Waybill Status"),
				"fieldname": "status",
				"fieldtype": "Data",
				"width": 110,
			},
		]
	)
	return columns


def _has_cm_pricing_table() -> bool:
	return frappe.db.exists("DocType", "Waybill Container Chargeable Item") and bool(
		frappe.get_meta("Project Waybill").has_field("container_chargeable_items")
	)


def _has_chargeable_route_table() -> bool:
	return frappe.db.exists("DocType", "Chargeable Route Detail") and bool(
		frappe.get_meta("Project Waybill").has_field("chargeable_route_details")
	)


def _invoice_docstatus_label(docstatus) -> str:
	value = int(docstatus or 0)
	if value == 0:
		return _("Draft")
	if value == 1:
		return _("Submitted")
	if value == 2:
		return _("Cancelled")
	return str(value)


def _base_conditions(filters, values: dict, transportation_system: str | None = None) -> list[str]:
	conditions = [
		"pw.docstatus = 1",
		"pw.waybill_type = 'Chargeable'",
		"(IFNULL(pw.invoicing_status, '') = 'Invoiced' OR IFNULL(pw.sales_invoice, '') != '')",
	]

	from_date = getdate(filters.get("from_date")) if filters.get("from_date") else None
	to_date = getdate(filters.get("to_date")) if filters.get("to_date") else None
	if from_date:
		conditions.append(
			"COALESCE(si.posting_date, pw.end, pw.posting_date) >= %(from_date)s"
		)
		values["from_date"] = from_date
	if to_date:
		conditions.append(
			"COALESCE(si.posting_date, pw.end, pw.posting_date) <= %(to_date)s"
		)
		values["to_date"] = to_date

	if filters.get("project"):
		conditions.append("pw.project = %(project)s")
		values["project"] = filters.project

	if filters.get("sales_invoice"):
		conditions.append("pw.sales_invoice = %(sales_invoice)s")
		values["sales_invoice"] = filters.sales_invoice

	container = (filters.get("container_number") or "").strip()
	if container:
		conditions.append("IFNULL(item.container_number, '') = %(container_number)s")
		values["container_number"] = container

	transportation_system = (transportation_system or "").strip()
	if transportation_system:
		conditions.append(
			"IFNULL(p.custom_transportation_system, '') = %(transportation_system)s"
		)
		values["transportation_system"] = transportation_system

	return conditions


def _select_sql(item_alias: str, include_outsource: bool) -> str:
	outsource = f"{item_alias}.outsource_cost" if include_outsource else "0"
	city_path = f"{item_alias}.city_path" if include_outsource else "NULL"
	transporter = f"{item_alias}.transporter" if include_outsource else "NULL"
	return f"""
		SELECT
			pw.name AS waybill,
			pw.project AS project,
			pw.customer AS customer,
			pw.booking_number AS booking_number,
			%(chargeable_type)s AS chargeable_type,
			IFNULL({item_alias}.container_number, '') AS container_number,
			IFNULL({item_alias}.container_type, '') AS container_type,
			IFNULL({item_alias}.item, '') AS item,
			IFNULL({item_alias}.rate, 0) AS rate,
			IFNULL({outsource}, 0) AS outsource_cost,
			IFNULL({transporter}, '') AS transporter,
			IFNULL({city_path}, '') AS city_path,
			pw.vehicle AS vehicle,
			pw.end AS closing_date,
			pw.sales_invoice AS sales_invoice,
			si.posting_date AS invoice_date,
			si.docstatus AS invoice_docstatus_raw,
			pw.invoicing_status AS invoicing_status,
			pw.status AS status,
			COALESCE(si.posting_date, pw.end, pw.posting_date) AS sort_date,
			pw.modified AS modified
		FROM `tabProject Waybill` pw
		INNER JOIN `tabProject` p
			ON p.name = pw.project
		LEFT JOIN `tabSales Invoice` si
			ON si.name = pw.sales_invoice
	"""


def _route_completion_by_waybill(waybill_names: list[str]) -> dict[str, dict]:
	names = [(n or "").strip() for n in (waybill_names or []) if (n or "").strip()]
	if not names or not _has_chargeable_route_table():
		return {}
	has_completed = frappe.get_meta("Chargeable Route Detail").has_field("completed")
	completed_expr = (
		"SUM(CASE WHEN IFNULL(crd.completed, 0) = 1 THEN 1 ELSE 0 END)"
		if has_completed
		else "SUM(CASE WHEN IFNULL(crd.source_waybill, '') != '' THEN 1 ELSE 0 END)"
	)
	rows = frappe.db.sql(
		f"""
		SELECT
			crd.parent AS waybill,
			COUNT(*) AS routes_total,
			{completed_expr} AS routes_completed
		FROM `tabChargeable Route Detail` crd
		WHERE crd.parenttype = 'Project Waybill'
			AND crd.parent IN %(names)s
			AND IFNULL(crd.route, '') != ''
		GROUP BY crd.parent
		""",
		{"names": names},
		as_dict=True,
	)
	out = {}
	for row in rows:
		waybill = (row.get("waybill") or "").strip()
		if not waybill:
			continue
		total = cint(row.get("routes_total"))
		completed = cint(row.get("routes_completed"))
		out[waybill] = {
			"routes_total": total,
			"routes_completed": completed,
			"routes_incomplete": max(total - completed, 0),
		}
	return out


def get_data(filters):
	values: dict = {}
	parts: list[list] = []
	chargeable_type = (filters.get("chargeable_type") or "").strip()
	has_cm = _has_cm_pricing_table()

	if has_cm and chargeable_type in ("", "Container Movement"):
		cm_values = dict(values)
		cm_values["chargeable_type"] = "Container Movement"
		cm_conditions = _base_conditions(
			filters, cm_values, transportation_system="Container Movement"
		)
		cm_sql = (
			_select_sql("item", True)
			+ """
			INNER JOIN `tabWaybill Container Chargeable Item` item
				ON item.parent = pw.name
				AND item.parenttype = 'Project Waybill'
			WHERE {where}
			""".format(where=" AND ".join(cm_conditions))
		)
		parts.append(frappe.db.sql(cm_sql, cm_values, as_dict=True))

	if chargeable_type in ("", "Monthly Basic"):
		mi_values = dict(values)
		mi_values["chargeable_type"] = "Monthly Basic"
		mi_conditions = _base_conditions(
			filters, mi_values, transportation_system="Monthly Basic"
		)
		mi_sql = (
			_select_sql("item", False)
			+ """
			INNER JOIN `tabWaybill Monthly Item` item
				ON item.parent = pw.name
				AND item.parenttype = 'Project Waybill'
			WHERE {where}
			""".format(where=" AND ".join(mi_conditions))
		)
		parts.append(frappe.db.sql(mi_sql, mi_values, as_dict=True))

	rows = []
	for chunk in parts:
		rows.extend(chunk or [])

	route_stats = _route_completion_by_waybill(
		[
			row.get("waybill")
			for row in rows
			if (row.get("chargeable_type") or "").strip() == "Container Movement"
		]
	)

	rows.sort(
		key=lambda row: (
			row.get("sort_date") or getdate("1900-01-01"),
			row.get("waybill") or "",
			row.get("container_number") or "",
			row.get("modified") or "",
		),
		reverse=True,
	)

	for row in rows:
		row["invoice_docstatus"] = _invoice_docstatus_label(
			row.pop("invoice_docstatus_raw", None)
		)
		row.pop("sort_date", None)
		row.pop("modified", None)
		if (row.get("chargeable_type") or "").strip() == "Container Movement":
			stats = route_stats.get((row.get("waybill") or "").strip()) or {}
			total = cint(stats.get("routes_total"))
			completed = cint(stats.get("routes_completed"))
			incomplete = cint(stats.get("routes_incomplete"))
			row["routes_total"] = total
			row["routes_completed"] = completed
			row["routes_incomplete"] = incomplete
			row["routes_completed_label"] = (
				f"{completed}/{total}" if total else "0/0"
			)
		else:
			row["transporter"] = ""
			row["routes_total"] = None
			row["routes_completed"] = None
			row["routes_incomplete"] = None
			row["routes_completed_label"] = ""

	return rows
