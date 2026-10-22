import json

import frappe
from frappe import _


def execute(filters=None):
	filters = filters or {}
	columns = get_columns()

	inv = filters.get("sales_invoice")
	if not inv:
		return columns, []

	frappe.has_permission("Sales Invoice", "read", inv, throw=True)
	raw = frappe.db.get_value("Sales Invoice", inv, "custom_trip_scan_data")
	try:
		data = json.loads(raw) if raw else []
	except Exception:
		data = []
	all_rows = data.get("rows", []) if isinstance(data, dict) else data

	rows = all_rows
	if filters.get("status"):
		rows = [r for r in rows if r.get("status") == filters["status"]]
	if filters.get("waybill"):
		needle = filters["waybill"].lower()
		rows = [r for r in rows if needle in (r.get("waybill") or "").lower()]

	billed = sum(1 for r in all_rows if r.get("status") == "Billed")
	not_billed = len(all_rows) - billed
	summary = [
		{"label": _("Legs Scanned"), "value": len(all_rows), "datatype": "Int"},
		{"label": _("Billed"), "value": billed, "datatype": "Int", "indicator": "green"},
		{"label": _("Not Billed"), "value": not_billed, "datatype": "Int", "indicator": "red"},
	]
	return columns, rows, None, None, summary


def get_columns():
	def c(label, fn, w=120, ft="Data", opt=None):
		d = {"label": _(label), "fieldname": fn, "fieldtype": ft, "width": w}
		if opt:
			d["options"] = opt
		return d

	return [
		c("Status", "status", 90),
		c("Waybill", "waybill", 140, "Link", "Project Waybill"),
		c("Booking No", "booking_number", 120),
		c("Container", "container", 130),
		c("Type", "container_type", 70),
		c("Route", "route", 180),
		c("Loading", "loading", 130),
		c("Off Loading", "off_loading", 130),
		c("Activity", "activity", 130),
		c("Operation", "operation_type", 120),
		c("Billed By Rule", "applied_rule", 260),
		c("Closest Rejections (Why not billed)", "closest_rejections", 450),
	]