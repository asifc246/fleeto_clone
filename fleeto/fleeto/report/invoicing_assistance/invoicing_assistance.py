import frappe
from frappe import _
from frappe.utils import flt

from fleeto.api.invoicing_assistance import build_invoicing_assistance_rows


def execute(filters=None):
	filters = frappe._dict(filters or {})
	data = build_invoicing_assistance_rows(
		customer=filters.get("customer"),
		project=filters.get("project"),
		company=filters.get("company"),
		from_date=filters.get("from_date"),
		to_date=filters.get("to_date"),
		invoicing_status=filters.get("invoicing_status"),
		status=filters.get("status"),
	)
	columns = get_columns()
	summary = get_report_summary(data)
	return columns, data, None, None, summary


def get_columns():
	return [
		{
			"label": _("Waybill"),
			"fieldname": "waybill",
			"fieldtype": "Link",
			"options": "Project Waybill",
			"width": 140,
		},
		{
			"label": _("Invoicing Status"),
			"fieldname": "invoicing_status",
			"fieldtype": "Data",
			"width": 120,
		},
		{
			"label": _("Project"),
			"fieldname": "project",
			"fieldtype": "Link",
			"options": "Project",
			"width": 120,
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
			"fieldname": "driver",
			"fieldtype": "Data",
			"width": 140,
		},
		{
			"label": _("Transporter"),
			"fieldname": "transporter",
			"fieldtype": "Link",
			"options": "Supplier",
			"width": 130,
		},
		{
			"label": _("Revenue"),
			"fieldname": "revenue",
			"fieldtype": "Currency",
			"width": 120,
		},
		{
			"label": _("LoLo"),
			"fieldname": "lolo",
			"fieldtype": "Currency",
			"width": 110,
		},
	]


def get_report_summary(data):
	uninvoiced_rows = [
		row for row in data if (row.get("invoicing_status") or "Uninvoiced") == "Uninvoiced"
	]
	invoiced_rows = [row for row in data if (row.get("invoicing_status") or "") == "Invoiced"]

	uninvoiced_revenue = sum(flt(row.get("revenue")) for row in uninvoiced_rows)
	invoiced_revenue = sum(flt(row.get("revenue")) for row in invoiced_rows)
	total_revenue = sum(flt(row.get("revenue")) for row in data)
	total_lolo = sum(flt(row.get("lolo")) for row in data)

	return [
		{
			"value": uninvoiced_revenue,
			"label": _("Uninvoiced Revenue"),
			"datatype": "Currency",
			"indicator": "Orange",
		},
		{
			"value": len(uninvoiced_rows),
			"label": _("Uninvoiced Waybills"),
			"datatype": "Int",
			"indicator": "Orange",
		},
		{
			"value": invoiced_revenue,
			"label": _("Invoiced Revenue"),
			"datatype": "Currency",
			"indicator": "Green",
		},
		{
			"value": len(invoiced_rows),
			"label": _("Invoiced Waybills"),
			"datatype": "Int",
			"indicator": "Green",
		},
		{
			"value": total_revenue,
			"label": _("Total Revenue"),
			"datatype": "Currency",
			"indicator": "Blue",
		},
		{
			"value": len(data),
			"label": _("Total Waybills"),
			"datatype": "Int",
			"indicator": "Blue",
		},
		{
			"value": total_lolo,
			"label": _("Total LoLo"),
			"datatype": "Currency",
			"indicator": "Purple",
		},
	]
