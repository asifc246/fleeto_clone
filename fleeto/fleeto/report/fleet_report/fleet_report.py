import io
import json
import re
from collections import defaultdict
from copy import copy

import frappe
import openpyxl
from frappe import _
from frappe.utils import flt
from frappe.utils.pdf import get_pdf
from openpyxl.chart import DoughnutChart, Reference
from openpyxl.chart.series import DataPoint
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

TRUCK_OWNER_ID_ON_ESTIMARA = "7011038994"

# Name of this report (used by the Prepared Report toggle)
REPORT_NAME = "Fleet Report"

# Users counted in the dashboard "User Activity" section
USER_MODULE_PROFILE = "FLEETO"

# Colours of the trip pipeline stages (Create, Loading, Leave, Arrive, Delivered)
PIPELINE_COLORS = ["#c7cbd1", "#2a78d6", "#e0a239", "#1f9d92", "#2fa84f"]

# Must match DIESEL_EXPENSE_TYPE used in the Project Waybill controller
DIESEL_EXPENSE_TYPE = "Diesel"

# Optional columns hidden by default; passing this to get_columns() reveals all of them
# (used by the Excel column picker so hidden columns can still be exported)
ALL_OPTIONAL_COLUMNS = {"show_material_columns": 1, "show_revenue_lolo": 1}

# Excel number formats for date / time columns of the export
EXCEL_DATE_FORMAT = "dd-mm-yyyy"
EXCEL_TIME_FORMAT = "hh:mm:ss"
EXCEL_DATETIME_FORMAT = "dd-mm-yyyy hh:mm:ss"


def can_view_dashboard():
	"""Dashboard cards are hidden for everyone except the role set in
	Fleeto Settings > Dashboard Cards Role. No role set = hidden for everyone."""
	role = frappe.db.get_single_value("Fleeto Settings", "dashboard_cards_role")
	return bool(role) and role in frappe.get_roles()


def block_auto_prepared_report():
	"""Frappe switches 'Prepared Report' on by itself when a report runs longer than its time
	limit. The 'Disable Prepared Report' flag stops that. If the report is currently live
	(prepared_report = 0) make sure that flag is set, so a slow run can not flip the report.
	Turning Prepared Report ON on purpose (toggle button) clears the flag again."""
	try:
		if not frappe.get_meta("Report").has_field("disable_prepared_report"):
			return
		row = frappe.db.get_value(
			"Report", REPORT_NAME, ["prepared_report", "disable_prepared_report"], as_dict=True
		)
		if row and not row.prepared_report and not row.disable_prepared_report:
			frappe.db.set_value("Report", REPORT_NAME, "disable_prepared_report", 1)
			frappe.db.commit()
	except Exception:
		frappe.log_error(frappe.get_traceback(), "Fleet Report: could not set disable_prepared_report")


def execute(filters=None):
	block_auto_prepared_report()
	filters = filters or {}
	if isinstance(filters, str):
		try:
			filters = json.loads(filters)
		except Exception:
			filters = {}
	columns = get_columns(filters)
	data = get_data(filters)
	return columns, data


def parse_bulk_vehicles(val):
	if not val:
		return []

	raw_str = str(val).strip()
	if not raw_str:
		return []

	tokens = re.split(r"[\n\r,;\t]+", raw_str)
	cleaned_plates = []

	for token in tokens:
		item = token.strip()
		if not item:
			continue
		sub_tokens = re.findall(r"\b\d{3,4}\s*[A-Za-z\u0600-\u06FF]{2,4}\b", item)
		if sub_tokens and len(sub_tokens) > 1:
			cleaned_plates.extend([t.strip() for t in sub_tokens if t.strip()])
		else:
			cleaned_plates.append(item)

	seen = set()
	return [x for x in cleaned_plates if not (x in seen or seen.add(x))]


def get_resolved_vehicle_names_and_plates(vehicle_inputs):
	if not vehicle_inputs:
		return [], []

	compact_inputs = [re.sub(r"\s+", "", v).upper() for v in vehicle_inputs if v]

	db_vehicles = frappe.db.sql(
		"""
		SELECT name, license_plate
		FROM `tabVehicle`
		WHERE name IN %(raw)s
			OR license_plate IN %(raw)s
			OR UPPER(REPLACE(name, ' ', '')) IN %(compact)s
			OR UPPER(REPLACE(IFNULL(license_plate, ''), ' ', '')) IN %(compact)s
		""",
		{"raw": tuple(vehicle_inputs), "compact": tuple(compact_inputs)},
		as_dict=True,
	)

	resolved_raw = set(vehicle_inputs)
	resolved_compact = set(compact_inputs)

	for row in db_vehicles:
		if row.name:
			resolved_raw.add(row.name)
			resolved_compact.add(re.sub(r"\s+", "", row.name).upper())
		if row.license_plate:
			resolved_raw.add(row.license_plate)
			resolved_compact.add(re.sub(r"\s+", "", row.license_plate).upper())

	return list(resolved_raw), list(resolved_compact)


def parse_multiselect_values(val):
	if not val:
		return []
	if isinstance(val, (list, tuple, set)):
		return [str(x).strip() for x in val if str(x).strip()]
	if isinstance(val, str):
		val = val.strip()
		if not val or val == "[]":
			return []
		try:
			parsed = frappe.parse_json(val)
			if isinstance(parsed, list):
				return [str(x).strip() for x in parsed if str(x).strip()]
		except Exception:
			pass
		return [s.strip() for s in val.split(",") if s.strip()]
	return [str(val).strip()]


def get_columns(filters=None):
	filters = filters or {}
	cint = frappe.utils.cint

	# NOTE: Frappe drops unchecked Check filters (value 0) before sending them to the server,
	# so a Check filter must mean "show something" (absent == 0 == default), never
	# "hide something" with a default of 1. Material columns are therefore driven by
	# `show_material_columns`. They are also shown automatically when the Material or
	# Material Movement filter is being used.
	# Material columns are hidden by default. They show only when "Show Material Columns"
	# is ticked, or when the Material / Material Movement filter is being used.
	show_material = (
		cint(filters.get("show_material_columns"))
		or bool(filters.get("material"))
		or bool(filters.get("material_movement"))
	)
	hide_material = 0 if show_material else 1

	# Revenue and LOLO Charge are hidden by default; shown only with "Show Revenue & LOLO Charge"
	hide_rev_lolo = 0 if cint(filters.get("show_revenue_lolo")) else 1

	hide_to_type = cint(filters.get("hide_to_type"))
	hide_shipping_line = cint(filters.get("hide_shipping_line"))
	hide_vessel = cint(filters.get("hide_vessel"))
	hide_voy = cint(filters.get("hide_voy"))
	hide_pol = cint(filters.get("hide_pol"))
	hide_plant = cint(filters.get("hide_plant"))
	hide_vessel_dep = cint(filters.get("hide_vessel_departure_date"))

	return [
		{"label": _("Select"), "fieldname": "_select", "fieldtype": "Data", "width": 45, "sortable": False},
		{"label": _("Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 110},
		{"label": _("Time"), "fieldname": "posting_time", "fieldtype": "Time", "width": 110},
		{
			"label": _("Waybill Number"),
			"fieldname": "waybill_number",
			"fieldtype": "Link",
			"options": "Project Waybill",
			"width": 150,
		},
		{"label": _("Created By"), "fieldname": "created_by", "fieldtype": "Data", "width": 130},
		{"label": _("Location of User"), "fieldname": "user_location", "fieldtype": "Data", "width": 170},
		{
			"label": _("Project"),
			"fieldname": "project",
			"fieldtype": "Link",
			"options": "Project",
			"width": 150,
		},
		{
			"label": _("Customer"),
			"fieldname": "customer",
			"fieldtype": "Link",
			"options": "Customer",
			"width": 150,
		},
		{"label": _("Order Number"), "fieldname": "customer_po", "fieldtype": "Data", "width": 220},
		{
			"label": _("Booking Number"),
			"fieldname": "booking_number",
			"fieldtype": "Link",
			"options": "Sales Order",
			"width": 190,
		},
		{"label": _("Container Transfer Log"), "fieldname": "container_transfer_log", "fieldtype": "Data", "width": 320},
		# {"label": _("Order Number / CR Number"), "fieldname": "order_cr_number", "fieldtype": "Data", "width": 180},
		{"label": _("Operation Type"), "fieldname": "operation_type", "fieldtype": "Data", "width": 150},
		{
			"label": _("Material Movement"),
			"fieldname": "material_movement",
			"fieldtype": "Data",
			"width": 130,
			"hidden": hide_material,
		},
		{"label": _("Delivery Number"), "fieldname": "delivery_number", "fieldtype": "Data", "width": 120},
		{"label": _("Shipment Number"), "fieldname": "shipment_number", "fieldtype": "Data", "width": 120},
		{"label": _("Route"), "fieldname": "route", "fieldtype": "Data", "width": 250},
		{"label": _("Loading"), "fieldname": "loading_location", "fieldtype": "Data", "width": 190},
		{"label": _("Off Loading"), "fieldname": "off_loading_location", "fieldtype": "Data", "width": 190},
		{"label": _("Activity"), "fieldname": "activity", "fieldtype": "Data", "width": 180},
		{
			"label": _("Material"),
			"fieldname": "material",
			"fieldtype": "Data",
			"width": 150,
			"hidden": hide_material,
		},
		{
			"label": _("Material Weight / Qty"),
			"fieldname": "weight",
			"fieldtype": "Float",
			"width": 110,
			"precision": 2,
			"hidden": hide_material,
		},
		{
			"label": _("Pallet Qty"),
			"fieldname": "pallet_qty",
			"fieldtype": "Int",
			"width": 95,
			"hidden": hide_material,
		},
		{
			"label": _("Truck Qty"),
			"fieldname": "truck_qty",
			"fieldtype": "Int",
			"width": 90,
			"hidden": hide_material,
		},
		{
			"label": _("Material Details Breakdown"),
			"fieldname": "material_breakdown",
			"fieldtype": "Data",
			"width": 200,
			"hidden": hide_material,
		},
		{
			"label": _("To Type"),
			"fieldname": "to_type",
			"fieldtype": "Data",
			"width": 95,
			"hidden": hide_to_type,
		},
		{
			"label": _("Shipping Line"),
			"fieldname": "shipping_line",
			"fieldtype": "Data",
			"width": 115,
			"hidden": hide_shipping_line,
		},
		{
			"label": _("Remarks"),
			"fieldname": "remarks",
			"fieldtype": "Data",
			"width": 250,
		},
		{
			"label": _("Vessel"),
			"fieldname": "vessel",
			"fieldtype": "Data",
			"width": 120,
			"hidden": hide_vessel,
		},
		{
			"label": _("Voyage (VOY)"),
			"fieldname": "voy",
			"fieldtype": "Data",
			"width": 105,
			"hidden": hide_voy,
		},
		{"label": _("POL"), "fieldname": "pol", "fieldtype": "Data", "width": 135, "hidden": hide_pol},
		{"label": _("Plant"), "fieldname": "plant", "fieldtype": "Data", "width": 120, "hidden": hide_plant},
		{
			"label": _("Vessel Departure Date"),
			"fieldname": "vessel_departure_date",
			"fieldtype": "Date",
			"width": 135,
			"hidden": hide_vessel_dep,
		},
		{"label": _("Container Qty"), "fieldname": "container_qty", "fieldtype": "Int", "width": 95},
		{"label": _("Container Number"), "fieldname": "container_number", "fieldtype": "Data", "width": 160},
		{"label": _("Container Types"), "fieldname": "container_types", "fieldtype": "Data", "width": 120},
		{
			"label": _("Total Container Weight"),
			"fieldname": "container_weights",
			"fieldtype": "Float",
			"width": 120,
			"precision": 2,
		},
		{"label": _("Driver Name"), "fieldname": "driver_name", "fieldtype": "Data", "width": 180},
		{"label": _("Contact Number"), "fieldname": "contact_number", "fieldtype": "Data", "width": 140},
		{"label": _("Driver Iqama"), "fieldname": "driver_iqama_number", "fieldtype": "Data", "width": 150},
		# {"label": _("Truck Owner ID on Estimara"), "fieldname": "truck_owner_id", "fieldtype": "Data", "width": 130},
		{"label": _("Truck Number"), "fieldname": "truck_number", "fieldtype": "Data", "width": 150},
		{
			"label": _("Vehicle Group"),
			"fieldname": "vehicle_group",
			"fieldtype": "Link",
			"options": "Vehicle Group",
			"width": 120,
		},
		{"label": _("Transporter"), "fieldname": "transporter_name", "fieldtype": "Data", "width": 220},
		{
			"label": _("Movement Remarks"),
			"fieldname": "movement_remarks",
			"fieldtype": "Data",
			"width": 250,
		},
		{"label": _("Trailer Type"), "fieldname": "trailer_type", "fieldtype": "Data", "width": 110},
		{"label": _("Assignment Type"), "fieldname": "assignment_type", "fieldtype": "Data", "width": 130},
		{"label": _("Bayan Number"), "fieldname": "bayan_number", "fieldtype": "Data", "width": 110},
		{"label": _("Fasah Number"), "fieldname": "fasah_number", "fieldtype": "Data", "width": 110},
		{"label": _("Provided By"), "fieldname": "provided_by", "fieldtype": "Data", "width": 110},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 130},
		{"label": _("Invoicing Status"), "fieldname": "invoicing_status", "fieldtype": "Data", "width": 150},
		{
			"label": _("Loading Arrival Time"),
			"fieldname": "loading_arrival_time",
			"fieldtype": "Datetime",
			"width": 150,
		},
		{
			"label": _("Loading Departure Time"),
			"fieldname": "loading_departure_time",
			"fieldtype": "Datetime",
			"width": 160,
		},
		{
			"label": _("Loading Duration"),
			"fieldname": "loading_duration",
			"fieldtype": "Float",
			"width": 100,
			"precision": 2,
		},
		{
			"label": _("Delivery Arrival Time"),
			"fieldname": "delivery_arrival_time",
			"fieldtype": "Datetime",
			"width": 155,
		},
		{
			"label": _("Delivery Departure Time"),
			"fieldname": "delivery_departure_time",
			"fieldtype": "Datetime",
			"width": 165,
		},
		{
			"label": _("Delivery Duration"),
			"fieldname": "delivery_duration",
			"fieldtype": "Float",
			"width": 100,
			"precision": 2,
		},
		{
			"label": _("Billable Hours"),
			"fieldname": "total_billable_hours",
			"fieldtype": "Float",
			"width": 110,
			"precision": 2,
		},
		{
			"label": _("Trip KM"),
			"fieldname": "total_trip_km",
			"fieldtype": "Float",
			"width": 100,
			"precision": 2,
		},
		{"label": _("Trip Amount"), "fieldname": "total_trip_amount", "fieldtype": "Currency", "width": 110},
		{
			"label": _("Trip Amount Status"),
			"fieldname": "trip_amount_status",
			"fieldtype": "Data",
			"width": 130,
		},
		{"label": _("Diesel Cost"), "fieldname": "total_diesel_cost", "fieldtype": "Currency", "width": 110},
		{
			"label": _("Diesel Money Status"),
			"fieldname": "diesel_money_status",
			"fieldtype": "Data",
			"width": 135,
		},
		{
			"label": _("Revenue"),
			"fieldname": "route_revenue",
			"fieldtype": "Currency",
			"width": 110,
			"hidden": hide_rev_lolo,
		},
		{
			"label": _("LOLO Charge"),
			"fieldname": "route_lolo",
			"fieldtype": "Currency",
			"width": 110,
			"hidden": hide_rev_lolo,
		},
		
		
	]


def get_container_transfer_map(wb_names):
	"""{waybill: Container Transfer Log text} (transfer, action, bookings, reason), newest first."""
	if not wb_names or not frappe.db.exists("DocType", "Project Waybill Transfer Log"):
		return {}
	from fleeto.fleeto.doctype.fleeto_container_transfer.fleeto_container_transfer import (
		get_waybill_transfer_summary,
	)

	return get_waybill_transfer_summary(wb_names)


# ---------------------------------------------------------------------------
# Trip Amount / Diesel Money payment status
# ---------------------------------------------------------------------------


def get_expense_claim_waybill_field():
	"""Link field on Expense Claim that points to Project Waybill.
	(You can import `_expense_claim_waybill_field` from the waybill controller instead.)"""
	if not frappe.db.exists("DocType", "Expense Claim"):
		return None
	for df in frappe.get_meta("Expense Claim").fields:
		if df.fieldtype == "Link" and df.options == "Project Waybill":
			return df.fieldname
	return None


def get_diesel_status_groups_sql(with_names=False):
	"""ONE grouped query: Diesel Money status per waybill that HAS diesel expenses
	(Fleet Trip Expense). Waybills missing from the result are 'Not Created'.

	The old version was a correlated sub-select run once per report row (and the Fleet Trip
	Expense table has no index on way_bill), so it scanned that table for every waybill.
	"""
	if not frappe.db.table_exists("Fleet Trip Expense"):
		return None
	names_cond = " AND fte.way_bill IN %(wb_names)s" if with_names else ""
	return f"""SELECT fte.way_bill AS waybill,
			CASE
				WHEN SUM(CASE WHEN fte.payment_status = 'Paid'
					OR (IFNULL(fte.amount, 0) > 0 AND IFNULL(fte.paid_amount, 0) >= fte.amount)
					THEN 1 ELSE 0 END) = COUNT(fte.name) THEN 'Paid'
				ELSE 'Unpaid'
			END AS status
		FROM `tabFleet Trip Expense` fte
		WHERE IFNULL(fte.way_bill, '') != ''
			AND fte.docstatus < 2
			AND fte.status != 'Cancelled'
			AND fte.expense_type = {frappe.db.escape(DIESEL_EXPENSE_TYPE)}
			{names_cond}
		GROUP BY fte.way_bill"""


def get_trip_status_groups_sql(with_names=False):
	"""ONE grouped query: Trip Amount (Trip Money) status per waybill that HAS expense claims.
	Waybills missing from the result are 'Not Created'."""
	field = get_expense_claim_waybill_field()
	if not field:
		return None
	names_cond = f" AND ec.`{field}` IN %(wb_names)s" if with_names else ""
	return f"""SELECT ec.`{field}` AS waybill,
			CASE
				WHEN SUM(CASE WHEN ec.status = 'Paid'
					OR (IFNULL(ec.grand_total, 0) > 0 AND IFNULL(ec.total_amount_reimbursed, 0) >= ec.grand_total)
					THEN 1 ELSE 0 END) = COUNT(ec.name) THEN 'Paid'
				WHEN SUM(CASE WHEN IFNULL(ec.total_amount_reimbursed, 0) > 0 THEN 1 ELSE 0 END) > 0 THEN 'Partly Paid'
				ELSE 'Unpaid'
			END AS status
		FROM `tabExpense Claim` ec
		WHERE IFNULL(ec.`{field}`, '') != ''
			AND ec.docstatus < 2
			{names_cond}
		GROUP BY ec.`{field}`"""


def get_payment_status_map(group_sql, waybills):
	"""{waybill: status} for the given waybills, in a few grouped queries (5000 names each)."""
	result = {}
	if not group_sql or not waybills:
		return result
	for i in range(0, len(waybills), 5000):
		chunk = waybills[i : i + 5000]
		for r in frappe.db.sql(group_sql, {"wb_names": tuple(chunk)}, as_dict=True):
			result[r.waybill] = r.status
	return result


def build_payment_status_condition(group_sql, statuses, key):
	"""WHERE part for the Trip Amount / Diesel Money status filter. The grouped query is not
	correlated, so MySQL runs it once instead of once per waybill."""
	if not group_sql or not statuses:
		return "", {}
	wanted = [x for x in statuses if x != "Not Created"]
	parts = []
	values = {}
	if wanted:
		parts.append(f"pw.name IN (SELECT t.waybill FROM ({group_sql}) t WHERE t.status IN %({key})s)")
		values[key] = tuple(wanted)
	if "Not Created" in statuses:
		parts.append(f"pw.name NOT IN (SELECT t2.waybill FROM ({group_sql}) t2)")
	if not parts:
		return "", {}
	return " AND (" + " OR ".join(parts) + ")", values


def add_report_indexes():
	"""Run once (bench console or a patch): indexes the columns the status lookups filter on.
	bench --site <site> execute fleeto.fleeto.report.fleet_report.fleet_report.add_report_indexes
	"""
	if frappe.db.table_exists("Fleet Trip Expense"):
		frappe.db.add_index("Fleet Trip Expense", ["way_bill"])
	field = get_expense_claim_waybill_field()
	if field:
		frappe.db.add_index("Expense Claim", [field])
	frappe.db.add_index("Project Waybill", ["posting_date"])
	frappe.db.commit()


def get_material_breakdown_expr():
	"""Sub-select that joins every Waybill Material Details row into one text value.

	Every part is wrapped in IFNULL: a single NULL qty / pallet_qty used to turn the whole
	CONCAT into NULL, and GROUP_CONCAT drops NULLs, so the column came out empty.
	Only fields that exist on the child doctype are used.
	"""
	if not frappe.db.table_exists("Waybill Material Details"):
		return "NULL"

	meta = frappe.get_meta("Waybill Material Details")
	if not meta.has_field("material"):
		return "NULL"

	extras = []
	if meta.has_field("qty"):
		extras.append("CONCAT(ROUND(IFNULL(wmd.qty, 0), 2), ' Qty')")
	if meta.has_field("pallet_qty"):
		extras.append("CONCAT(IFNULL(wmd.pallet_qty, 0), ' Pallets')")

	label = "IFNULL(wmd.material, '')"
	if extras:
		label = f"CONCAT({label}, ' (', CONCAT_WS(', ', {', '.join(extras)}), ')')"

	return f"""(
			SELECT GROUP_CONCAT({label} ORDER BY wmd.idx ASC SEPARATOR ' | ')
			FROM `tabWaybill Material Details` wmd
			WHERE wmd.parent = pw.name
		)"""


def get_data(filters, needed_fields=None):
	conditions, values = get_conditions(filters)

	pw_meta = frappe.get_meta("Project Waybill")
	veh_meta = frappe.get_meta("Vehicle")

	has_custom_driver_name = pw_meta.has_field("custom_driver_name")
	driver_name_fallback = "pw.custom_driver_name" if has_custom_driver_name else "NULL"

	has_booking_number = pw_meta.has_field("booking_number")
	booking_number_expr = "pw.booking_number" if has_booking_number else "NULL"

	has_order_cr_number = has_booking_number and frappe.get_meta("Sales Order").has_field(
		"custom_order_number_or_cro_number"
	)
	order_cr_number_expr = "so.custom_order_number_or_cro_number" if has_order_cr_number else "NULL"
	sales_order_join = (
		"LEFT JOIN `tabSales Order` so ON so.name = pw.booking_number" if has_booking_number else ""
	)

	has_activity = frappe.get_meta("Route Details").has_field("activity")
	activity_expr = (
		"""(
			SELECT GROUP_CONCAT(DISTINCT rd.activity ORDER BY rd.idx ASC SEPARATOR ', ')
			FROM `tabRoute Details` rd
			WHERE rd.parent = pw.name AND rd.activity IS NOT NULL AND rd.activity != ''
		)"""
		if has_activity
		else "NULL"
	)

	material_expr = "pw.material" if pw_meta.has_field("material") else "NULL"
	material_movement_expr = "pw.material_movement" if pw_meta.has_field("material_movement") else "NULL"
	weight_expr = "pw.weight" if pw_meta.has_field("weight") else "0"
	pallet_qty_expr = "pw.pallet_qty" if pw_meta.has_field("pallet_qty") else "0"
	truck_qty_expr = "pw.truck_qty" if pw_meta.has_field("truck_qty") else "0"
	delivery_number_expr = "pw.delivery_number" if pw_meta.has_field("delivery_number") else "NULL"
	shipment_number_expr = "pw.shipment_number" if pw_meta.has_field("shipment_number") else "NULL"

	to_type_expr = "pw.to_type" if pw_meta.has_field("to_type") else "NULL"
	shipping_line_expr = "pw.shipping_line" if pw_meta.has_field("shipping_line") else "NULL"
	vessel_expr = "pw.vessel" if pw_meta.has_field("vessel") else "NULL"
	voy_expr = "pw.voy" if pw_meta.has_field("voy") else "NULL"
	pol_expr = "pw.pol" if pw_meta.has_field("pol") else "NULL"
	plant_expr = "pw.plant" if pw_meta.has_field("plant") else "NULL"
	vessel_dep_expr = "pw.vessel_departure_date" if pw_meta.has_field("vessel_departure_date") else "NULL"
	invoicing_status_expr = "pw.invoicing_status" if pw_meta.has_field("invoicing_status") else "NULL"
	remarks_expr = "pw.remarks" if pw_meta.has_field("remarks") else "NULL"
	movement_remarks_expr = "pw.movement_remarks" if pw_meta.has_field("movement_remarks") else "NULL"

	driver_iqama_expr = (
		"pw.driver_iqama_number"
		if pw_meta.has_field("driver_iqama_number")
		else (
			"drv.custom_iqama_number"
			if frappe.get_meta("Driver").has_field("custom_iqama_number")
			else "NULL"
		)
	)

	has_user_location = frappe.get_meta("User").has_field("location")
	user_location_expr = "creator.location" if has_user_location else "NULL"

	has_vehicle_group = veh_meta.has_field("custom_vehicle_group")
	vehicle_group_expr = "veh.custom_vehicle_group" if has_vehicle_group else "NULL"

	material_breakdown_expr = get_material_breakdown_expr()

	# Trip Amount (Expense Claim) and Diesel Money (Fleet Trip Expense) payment status are
	# NOT computed per row in the main query (that was the slow part). They are looked up
	# afterwards with one grouped query each, for the waybills on screen.
	trip_status_sql = get_trip_status_groups_sql(with_names=True)
	diesel_status_sql = get_diesel_status_groups_sql(with_names=True)

	# GROUP_CONCAT is cut at 1024 characters by default, which silently truncates long breakdowns
	try:
		frappe.db.sql("SET SESSION group_concat_max_len = 1000000")
	except Exception:
		pass

	has_wc = frappe.db.table_exists("Waybill Container")
	wc_meta = frappe.get_meta("Waybill Container") if has_wc else None
	has_container_type = wc_meta.has_field("container_type") if wc_meta else False
	has_container_weight = wc_meta.has_field("container_weight") if wc_meta else False

	container_num_expr = (
		"""(
			SELECT GROUP_CONCAT(wc.container_number ORDER BY wc.idx ASC SEPARATOR ', ')
			FROM `tabWaybill Container` wc
			WHERE wc.parent = pw.name
		)"""
		if has_wc
		else "NULL"
	)
	container_type_expr = (
		"""(
			SELECT GROUP_CONCAT(DISTINCT wc.container_type SEPARATOR ', ')
			FROM `tabWaybill Container` wc
			WHERE wc.parent = pw.name AND wc.container_type IS NOT NULL AND wc.container_type != ''
		)"""
		if has_container_type
		else "NULL"
	)
	container_weight_expr = (
		"""(
			SELECT SUM(wc.container_weight)
			FROM `tabWaybill Container` wc
			WHERE wc.parent = pw.name
		)"""
		if has_container_weight
		else "0"
	)

	has_rd = frappe.db.table_exists("Route Details")
	rd_meta = frappe.get_meta("Route Details") if has_rd else None
	has_revenue = rd_meta.has_field("revenue") if rd_meta else False
	has_lolo = rd_meta.has_field("lolo") if rd_meta else False

	route_expr = (
		"""(
			SELECT GROUP_CONCAT(COALESCE(NULLIF(rd.route_name, ''), rd.route_master) ORDER BY rd.idx ASC SEPARATOR ' / ')
			FROM `tabRoute Details` rd
			WHERE rd.parent = pw.name
		)"""
		if has_rd
		else "NULL"
	)
	loading_expr = (
		"""(
			SELECT GROUP_CONCAT(NULLIF(rd.loading, '') ORDER BY rd.idx ASC SEPARATOR ' / ')
			FROM `tabRoute Details` rd
			WHERE rd.parent = pw.name
		)"""
		if has_rd
		else "NULL"
	)
	off_loading_expr = (
		"""(
			SELECT GROUP_CONCAT(NULLIF(rd.off_loading, '') ORDER BY rd.idx ASC SEPARATOR ' / ')
			FROM `tabRoute Details` rd
			WHERE rd.parent = pw.name
		)"""
		if has_rd
		else "NULL"
	)
	total_revenue_expr = (
		"""(
			SELECT SUM(IFNULL(rd.revenue, 0))
			FROM `tabRoute Details` rd
			WHERE rd.parent = pw.name
		)"""
		if has_revenue
		else "0"
	)
	total_lolo_expr = (
		"""(
			SELECT SUM(IFNULL(rd.lolo, 0))
			FROM `tabRoute Details` rd
			WHERE rd.parent = pw.name
		)"""
		if has_lolo
		else "0"
	)

	# The Excel export only writes some columns: the heavy sub-selects of the others are skipped
	# (needed_fields is None for the normal report view, which keeps every expression).
	if needed_fields is not None:
		if "material_breakdown" not in needed_fields:
			material_breakdown_expr = "NULL"
		if "container_number" not in needed_fields:
			container_num_expr = "NULL"
		if "container_types" not in needed_fields:
			container_type_expr = "NULL"
		if "container_weights" not in needed_fields:
			container_weight_expr = "0"
		if "route" not in needed_fields:
			route_expr = "NULL"
		if "loading_location" not in needed_fields:
			loading_expr = "NULL"
		if "off_loading_location" not in needed_fields:
			off_loading_expr = "NULL"
		if "route_revenue" not in needed_fields:
			total_revenue_expr = "0"
		if "route_lolo" not in needed_fields:
			total_lolo_expr = "0"
		if "activity" not in needed_fields:
			activity_expr = "NULL"
		if "trip_amount_status" not in needed_fields:
			trip_status_sql = None
		if "diesel_money_status" not in needed_fields:
			diesel_status_sql = None

	has_tda = frappe.db.table_exists("Fleet Truck Driver Assign")
	tda_meta = frappe.get_meta("Fleet Truck Driver Assign") if has_tda else None
	has_assignment_flags = (
		tda_meta.has_field("fully_assign") and tda_meta.has_field("temporary_assign") if tda_meta else False
	)
	assignment_type_expr = (
		"""CASE
			WHEN tda.fully_assign = 1 THEN 'Full Assignment'
			WHEN tda.temporary_assign = 1 THEN 'Temporary Assignment'
			ELSE ''
		END"""
		if has_assignment_flags
		else "NULL"
	)

	query = f"""
		SELECT
			'' AS _select,
			pw.posting_date AS posting_date,
			pw.posting_time AS posting_time,
			pw.name AS waybill_number,
			pw.project AS project_name_raw,
			COALESCE(proj.project_type, proj_by_name.project_type, '') AS project_type_raw,
			CASE
				WHEN LOWER(TRIM(COALESCE(proj.project_type, proj_by_name.project_type, ''))) = 'material' THEN 1
				ELSE 0
			END AS is_material_project,
			COALESCE(proj.project_name, proj_by_name.project_name, pw.project) AS project,
			pw.customer AS customer,
			pw.customer_po AS customer_po,
			{booking_number_expr} AS booking_number,
			{order_cr_number_expr} AS order_cr_number,
			{material_movement_expr} AS material_movement,
			{delivery_number_expr} AS delivery_number,
			{shipment_number_expr} AS shipment_number,
			{material_expr} AS material,
			{weight_expr} AS weight,
			{pallet_qty_expr} AS pallet_qty,
			{truck_qty_expr} AS truck_qty,
			{material_breakdown_expr} AS material_breakdown,
			{to_type_expr} AS to_type,
			{shipping_line_expr} AS shipping_line,
			{vessel_expr} AS vessel,
			{voy_expr} AS voy,
			{pol_expr} AS pol,
			{plant_expr} AS plant,
			{vessel_dep_expr} AS vessel_departure_date,
			pw.container_qty AS container_qty,
			{container_num_expr} AS container_number,
			{container_type_expr} AS container_types,
			{container_weight_expr} AS container_weights,
			pw.operation_type AS operation_type,
			{route_expr} AS route,
			{loading_expr} AS loading_location,
			{off_loading_expr} AS off_loading_location,
			{total_revenue_expr} AS route_revenue,
			{total_lolo_expr} AS route_lolo,
			{activity_expr} AS activity,
			pw.vehicle AS vehicle_name_raw,
			pw.driver AS driver_name_raw,
			pw.owner AS owner_raw,
			COALESCE(drv.full_name, pw.driver_name, {driver_name_fallback}) AS driver_name,
			COALESCE(pw.driver_phone_number, drv.custom_primary_phone_number) AS contact_number,
			{driver_iqama_expr} AS driver_iqama_number,
			%(truck_owner_id)s AS truck_owner_id,
			COALESCE(veh.license_plate, pw.vehicle) AS truck_number,
			{vehicle_group_expr} AS vehicle_group,
			COALESCE(pw.transporter, veh.custom_transporter) AS transporter_name,
			pw.trailer_type AS trailer_type,
			{assignment_type_expr} AS assignment_type,
			pw.bayan_document_no AS bayan_number,
			pw.fash AS fasah_number,
			CASE WHEN pw.provided_by_customer = 1 THEN 'Customer' ELSE 'Company' END AS provided_by,
			pw.status AS status,
			{invoicing_status_expr} AS invoicing_status,
			COALESCE(NULLIF(TRIM(CONCAT(IFNULL(creator.first_name, ''), ' ', IFNULL(creator.last_name, ''))), ''), pw.owner) AS created_by,
			{user_location_expr} AS user_location,
			pw.loading_arrival_time AS loading_arrival_time,
			pw.loading_departure_time AS loading_departure_time,
			pw.actual_loading_duration AS loading_duration,
			pw.delivery_arrival_time AS delivery_arrival_time,
			pw.delivery_departure_time AS delivery_departure_time,
			pw.actual_delivery_duration AS delivery_duration,
			pw.total_billable_hours AS total_billable_hours,
			pw.total_trip_km AS total_trip_km,
			pw.total_trip_amount AS total_trip_amount,
			pw.total_diesel_cost AS total_diesel_cost,
			NULL AS trip_amount_status,
			NULL AS diesel_money_status,
			{remarks_expr} AS remarks,
			{movement_remarks_expr} AS movement_remarks
		FROM `tabProject Waybill` pw
		LEFT JOIN `tabDriver` drv ON drv.name = pw.driver
		LEFT JOIN `tabVehicle` veh ON veh.name = pw.vehicle
		LEFT JOIN `tabProject` proj ON proj.name = pw.project
		LEFT JOIN `tabProject` proj_by_name ON proj_by_name.project_name = pw.project
		LEFT JOIN `tabFleet Truck Driver Assign` tda ON tda.name = pw.truck_driver_assign
		LEFT JOIN `tabUser` creator ON creator.name = pw.owner
		{sales_order_join}
		WHERE 1=1
			{conditions}
		ORDER BY pw.posting_date DESC, pw.name DESC
	"""

	values["truck_owner_id"] = TRUCK_OWNER_ID_ON_ESTIMARA

	rows = frappe.db.sql(query, values, as_dict=True)
	if not rows:
		return []

	wb_names = [r.waybill_number for r in rows if r.get("waybill_number")]

	trip_map = get_payment_status_map(trip_status_sql, wb_names)
	diesel_map = get_payment_status_map(diesel_status_sql, wb_names)
	transfer_map = get_container_transfer_map(wb_names)
	for r in rows:
		r["trip_amount_status"] = trip_map.get(r.waybill_number, "Not Created") if trip_status_sql else None
		r["diesel_money_status"] = (
			diesel_map.get(r.waybill_number, "Not Created") if diesel_status_sql else None
		)
		r["container_transfer_log"] = transfer_map.get(r.waybill_number, "")

	route_details = frappe.get_all(
		"Route Details",
		filters={"parent": ["in", wb_names]},
		fields=[
			"parent",
			"idx",
			"route_master",
			"route_name",
			"loading",
			"off_loading",
			"activity",
			"revenue",
			"lolo",
		],
		order_by="idx asc",
	)

	wb_legs = defaultdict(list)
	for rd in route_details:
		wb_legs[rd.parent].append(rd)

	show_legs = frappe.utils.cint(filters.get("show_legs"))
	expanded_rows = []
	for parent_row in rows:
		legs = wb_legs.get(parent_row.waybill_number, [])
		parent_row["legs_count"] = len(legs)

		if len(legs) <= 1:
			if legs:
				leg = legs[0]
				parent_row["route"] = leg.route_name or leg.route_master or parent_row.get("route")
				parent_row["loading_location"] = leg.loading or parent_row.get("loading_location")
				parent_row["off_loading_location"] = leg.off_loading or parent_row.get("off_loading_location")
				parent_row["route_revenue"] = (
					leg.revenue if leg.revenue is not None else parent_row.get("route_revenue")
				)
				parent_row["route_lolo"] = leg.lolo if leg.lolo is not None else parent_row.get("route_lolo")
				parent_row["activity"] = leg.activity or parent_row.get("activity")
			expanded_rows.append(parent_row)
		else:
			expanded_rows.append(parent_row)
			if not show_legs:
				# Legs hidden: the parent row already shows the joined route,
				# total revenue and total LOLO for all legs.
				continue
			for idx, leg in enumerate(legs, 1):
				child_row = dict(parent_row)
				child_row.update(
					{
						"_is_leg_row": 1,
						"_select": "",
						"route": f"Leg {idx}: {leg.route_name or leg.route_master or ''}",
						"loading_location": leg.loading or "",
						"off_loading_location": leg.off_loading or "",
						"activity": leg.activity or "",
						"route_revenue": leg.revenue or 0,
						"route_lolo": leg.lolo or 0,
					}
				)
				expanded_rows.append(child_row)

	return expanded_rows


def get_conditions(filters):
	conditions = ""
	values = {}

	if filters.get("from_date"):
		conditions += " AND pw.posting_date >= %(from_date)s"
		values["from_date"] = filters["from_date"]

	if filters.get("to_date"):
		conditions += " AND pw.posting_date <= %(to_date)s"
		values["to_date"] = filters["to_date"]

	waybill_numbers = parse_multiselect_values(filters.get("waybill_number"))
	if waybill_numbers:
		conditions += " AND pw.name IN %(filter_waybills)s"
		values["filter_waybills"] = tuple(waybill_numbers)

	if filters.get("company"):
		conditions += " AND pw.company = %(company)s"
		values["company"] = filters["company"]

	customers = parse_multiselect_values(filters.get("customer"))
	if customers:
		conditions += " AND pw.customer IN %(filter_customers)s"
		values["filter_customers"] = tuple(customers)

	projects = parse_multiselect_values(filters.get("projects"))
	if projects:
		conditions += """ AND (
			pw.project IN %(filter_projects)s
			OR proj.name IN %(filter_projects)s
			OR proj.project_name IN %(filter_projects)s
			OR proj_by_name.name IN %(filter_projects)s
			OR proj_by_name.project_name IN %(filter_projects)s
		)"""
		values["filter_projects"] = tuple(projects)

	picker_vehicles = parse_multiselect_values(filters.get("vehicle"))
	bulk_vehicles = parse_bulk_vehicles(filters.get("vehicle_bulk"))
	all_vehicles = list(dict.fromkeys(picker_vehicles + bulk_vehicles))

	if all_vehicles:
		resolved_raw, resolved_compact = get_resolved_vehicle_names_and_plates(all_vehicles)
		conditions += """ AND (
			pw.vehicle IN %(filter_vehicles_raw)s
			OR veh.name IN %(filter_vehicles_raw)s
			OR veh.license_plate IN %(filter_vehicles_raw)s
			OR UPPER(REPLACE(IFNULL(pw.vehicle, ''), ' ', '')) IN %(filter_vehicles_compact)s
			OR UPPER(REPLACE(IFNULL(veh.license_plate, ''), ' ', '')) IN %(filter_vehicles_compact)s
		)"""
		values["filter_vehicles_raw"] = tuple(resolved_raw)
		values["filter_vehicles_compact"] = tuple(resolved_compact)

	vehicle_groups = parse_multiselect_values(filters.get("vehicle_group"))
	if vehicle_groups:
		conditions += " AND veh.custom_vehicle_group IN %(filter_vehicle_groups)s"
		values["filter_vehicle_groups"] = tuple(vehicle_groups)

	drivers = parse_multiselect_values(filters.get("driver"))
	if drivers:
		conditions += " AND pw.driver IN %(filter_drivers)s"
		values["filter_drivers"] = tuple(drivers)

	transporters = parse_multiselect_values(filters.get("transporter"))
	if transporters:
		conditions += " AND (COALESCE(pw.transporter, veh.custom_transporter) IN %(filter_transporters)s)"
		values["filter_transporters"] = tuple(transporters)

	booking_numbers = parse_multiselect_values(filters.get("booking_number"))
	if booking_numbers:
		conditions += " AND pw.booking_number IN %(filter_booking_numbers)s"
		values["filter_booking_numbers"] = tuple(booking_numbers)

	containers = parse_multiselect_values(filters.get("container_number"))
	if containers:
		conditions += """ AND EXISTS (
			SELECT 1 FROM `tabWaybill Container` wc
			WHERE wc.parent = pw.name AND wc.container_number IN %(filter_containers)s
		)"""
		values["filter_containers"] = tuple(containers)

	op_types = parse_multiselect_values(filters.get("operation_type"))
	if op_types:
		conditions += " AND pw.operation_type IN %(filter_op_types)s"
		values["filter_op_types"] = tuple(op_types)

	routes = parse_multiselect_values(filters.get("route"))
	if routes:
		conditions += """ AND EXISTS (
			SELECT 1 FROM `tabRoute Details` rd
			WHERE rd.parent = pw.name AND (
				rd.route_master IN %(filter_routes)s
				OR rd.route_name IN %(filter_routes)s
			)
		)"""
		values["filter_routes"] = tuple(routes)

	if filters.get("loading") and str(filters["loading"]).strip():
		conditions += """ AND EXISTS (
			SELECT 1 FROM `tabRoute Details` rd
			WHERE rd.parent = pw.name AND LOWER(rd.loading) LIKE %(filter_loading)s
		)"""
		values["filter_loading"] = f"%{str(filters['loading']).strip().lower()}%"

	if filters.get("off_loading") and str(filters["off_loading"]).strip():
		conditions += """ AND EXISTS (
			SELECT 1 FROM `tabRoute Details` rd
			WHERE rd.parent = pw.name AND LOWER(rd.off_loading) LIKE %(filter_off_loading)s
		)"""
		values["filter_off_loading"] = f"%{str(filters['off_loading']).strip().lower()}%"

	activities = parse_multiselect_values(filters.get("activity"))
	if activities:
		conditions += """ AND EXISTS (
			SELECT 1 FROM `tabRoute Details` rd
			WHERE rd.parent = pw.name AND rd.activity IN %(filter_activities)s
		)"""
		values["filter_activities"] = tuple(activities)

	pricing_rules = parse_multiselect_values(filters.get("pricing_rule"))
	if pricing_rules:
		conditions += """ AND EXISTS (
			SELECT 1 FROM `tabBlanket Order Item` boi
			WHERE CONCAT(',', REPLACE(boi.custom_waybills, ', ', ','), ',')
				LIKE CONCAT('%%,', pw.name, ',%%')
			AND boi.custom_operation_price_rule_template IN %(filter_pricing_rules)s
		)"""
		values["filter_pricing_rules"] = tuple(pricing_rules)

	if filters.get("created_by"):
		conditions += " AND pw.owner = %(created_by)s"
		values["created_by"] = filters["created_by"]

	if filters.get("order_cr_number"):
		conditions += " AND so.custom_order_number_or_cro_number LIKE %(order_cr_number)s"
		values["order_cr_number"] = f"%{filters['order_cr_number']}%"

	if filters.get("delivery_number"):
		conditions += " AND pw.delivery_number LIKE %(delivery_number)s"
		values["delivery_number"] = f"%{filters['delivery_number']}%"

	if filters.get("shipment_number"):
		conditions += " AND pw.shipment_number LIKE %(shipment_number)s"
		values["shipment_number"] = f"%{filters['shipment_number']}%"

	if filters.get("material"):
		material_parts = []
		if frappe.get_meta("Project Waybill").has_field("material"):
			material_parts.append("pw.material LIKE %(material)s")
		if frappe.db.table_exists("Waybill Material Details"):
			material_parts.append(
				"EXISTS (SELECT 1 FROM `tabWaybill Material Details` wmd "
				"WHERE wmd.parent = pw.name AND wmd.material LIKE %(material)s)"
			)
		if material_parts:
			conditions += " AND (" + " OR ".join(material_parts) + ")"
			values["material"] = f"%{filters['material']}%"

	if filters.get("material_movement") and frappe.get_meta("Project Waybill").has_field("material_movement"):
		conditions += " AND pw.material_movement = %(material_movement)s"
		values["material_movement"] = filters["material_movement"]

	invoicing_statuses = parse_multiselect_values(filters.get("invoicing_status"))
	if invoicing_statuses and frappe.get_meta("Project Waybill").has_field("invoicing_status"):
		conditions += " AND pw.invoicing_status IN %(filter_invoicing_statuses)s"
		values["filter_invoicing_statuses"] = tuple(invoicing_statuses)

	# Trip Amount status (Expense Claim) / Diesel Money status (Fleet Trip Expense).
	# Uncorrelated grouped sub-selects, so they also work for the dashboard queries.
	trip_statuses = parse_multiselect_values(filters.get("trip_amount_status"))
	if trip_statuses:
		cond, vals = build_payment_status_condition(
			get_trip_status_groups_sql(), trip_statuses, "filter_trip_status"
		)
		conditions += cond
		values.update(vals)

	diesel_statuses = parse_multiselect_values(filters.get("diesel_money_status"))
	if diesel_statuses:
		cond, vals = build_payment_status_condition(
			get_diesel_status_groups_sql(), diesel_statuses, "filter_diesel_status"
		)
		conditions += cond
		values.update(vals)

	status_list = parse_multiselect_values(filters.get("status"))
	if status_list:
		conditions += " AND pw.status IN %(filter_statuses)s"
		values["filter_statuses"] = tuple(status_list)
	else:
		conditions += " AND pw.status != 'Canceled'"

	if filters.get("project_type"):
		conditions += """ AND (
			proj.project_type = %(project_type)s
			OR proj_by_name.project_type = %(project_type)s
		)"""
		values["project_type"] = filters["project_type"]

	transport_systems = parse_multiselect_values(filters.get("transportation_system"))
	if transport_systems and frappe.get_meta("Project").has_field("custom_transportation_system"):
		conditions += """ AND (
			proj.custom_transportation_system IN %(filter_transport_systems)s
			OR proj_by_name.custom_transportation_system IN %(filter_transport_systems)s
		)"""
		values["filter_transport_systems"] = tuple(transport_systems)

	return conditions, values


@frappe.whitelist()
def get_export_column_options(filters=None):
	"""Every exportable column (including ones hidden by default) for the column picker.

	`default` marks the columns that are currently visible in the report.
	"""
	filters = frappe.parse_json(filters) if isinstance(filters, str) else (filters or {})

	visible = {
		c.get("fieldname")
		for c in get_columns(filters)
		if c.get("fieldname") != "_select" and not c.get("hidden")
	}

	# optional columns (material, revenue / LOLO) are hidden unless asked for; ask for them so they can be picked too
	all_columns = get_columns(ALL_OPTIONAL_COLUMNS)

	return [
		{
			"fieldname": c.get("fieldname"),
			"label": c.get("label"),
			"default": 1 if c.get("fieldname") in visible else 0,
		}
		for c in all_columns
		if c.get("fieldname") != "_select"
	]


# ---------------------------------------------------------------------------
# Prepared Report toggle (can be switched from the report itself)
# ---------------------------------------------------------------------------


@frappe.whitelist()
def get_prepared_report_state():
	"""Current 'Prepared Report' flag of this report + whether the user may change it."""
	return {
		"enabled": frappe.utils.cint(frappe.db.get_value("Report", REPORT_NAME, "prepared_report")),
		"can_toggle": 1 if "System Manager" in frappe.get_roles() else 0,
	}


@frappe.whitelist()
def set_prepared_report(enable=1):
	"""Turn 'Prepared Report' on/off for this report. Global setting: System Manager only.

	Turning it OFF also sets 'Disable Prepared Report', so Frappe does not switch it on again
	by itself when the report is slow. Turning it ON clears that flag.
	"""
	if "System Manager" not in frappe.get_roles():
		frappe.throw(_("Only a System Manager can change this setting."), frappe.PermissionError)

	enable = 1 if frappe.utils.cint(enable) else 0
	values = {"prepared_report": enable}

	if frappe.get_meta("Report").has_field("disable_prepared_report"):
		values["disable_prepared_report"] = 0 if enable else 1

	frappe.db.set_value("Report", REPORT_NAME, values)
	frappe.db.commit()
	frappe.clear_cache()
	return get_prepared_report_state()


@frappe.whitelist()
def export_styled_excel(filters=None, columns=None):
	filters = frappe.parse_json(filters) if isinstance(filters, str) else (filters or {})

	selected_fieldnames = parse_multiselect_values(columns) if columns else []
	if selected_fieldnames:
		# user-picked columns: keep the report's column order, ignore unknown names
		picked = set(selected_fieldnames)
		columns = [
			c
			for c in get_columns(ALL_OPTIONAL_COLUMNS)
			if c.get("fieldname") in picked and c.get("fieldname") != "_select"
		]
		if not columns:
			frappe.throw(_("None of the selected columns are available for export."))
	else:
		columns = get_columns(filters)

	# Skip the select column and every column hidden by the report filters
	export_cols = [c for c in columns if c.get("fieldname") != "_select" and not c.get("hidden")]
	headers = [c.get("label") for c in export_cols]

	# only the exported columns are computed by the query (the heavy sub-selects are skipped)
	data = get_data(filters, {c.get("fieldname") for c in export_cols})

	wb = openpyxl.Workbook()
	ws = wb.active
	ws.title = "Fleet Report"

	header_fill = PatternFill(start_color="1D4ED8", end_color="1D4ED8", fill_type="solid")
	header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
	center_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
	left_align = Alignment(horizontal="left", vertical="center")
	right_align = Alignment(horizontal="right", vertical="center")
	leg_row_fill = PatternFill(start_color="F0F9FF", end_color="F0F9FF", fill_type="solid")

	_edge = Side(style="thin", color="E2E8F0")
	thin_border = Border(left=_edge, right=_edge, top=_edge, bottom=_edge)

	# Styling cell by cell (fill + border + alignment + number format on every cell) is what made
	# the export slow. Each distinct look is built ONCE on a scratch sheet and its style array is
	# copied onto the cells, which is far cheaper.
	scratch = wb.create_sheet("_styles")
	style_count = [0]

	def make_style(fill=None, font=None, align=None, fmt=None):
		style_count[0] += 1
		c = scratch.cell(row=1, column=style_count[0])
		c.border = thin_border
		if fill:
			c.fill = fill
		if font:
			c.font = font
		if align:
			c.alignment = align
		if fmt:
			c.number_format = fmt
		return c._style

	regular_styles = []
	leg_styles = []
	for c in export_cols:
		ftype = c.get("fieldtype")
		if ftype in ("Currency", "Float"):
			align, fmt = right_align, "#,##0.00"
		elif ftype == "Int":
			align, fmt = center_align, "#,##0"
		elif ftype == "Date":
			# the style array copied onto each cell replaces openpyxl's automatic date format,
			# so without an explicit format Excel shows the raw serial number (e.g. 46344)
			align, fmt = left_align, EXCEL_DATE_FORMAT
		elif ftype == "Time":
			# MySQL TIME comes back as timedelta = fraction of a day (e.g. 0.6159...)
			align, fmt = left_align, EXCEL_TIME_FORMAT
		elif ftype == "Datetime":
			align, fmt = left_align, EXCEL_DATETIME_FORMAT
		else:
			align, fmt = left_align, None
		regular_styles.append(make_style(align=align, fmt=fmt))
		leg_styles.append(make_style(fill=leg_row_fill, align=align, fmt=fmt))
	header_style = make_style(fill=header_fill, font=header_font, align=center_align)

	# ---- heading: one centred line across the sheet: "<from> - <to>  Fleet Operation Report" ----
	title_font = Font(name="Calibri", size=16, bold=True, color="1D4ED8")

	def _fmt_date(val):
		return frappe.utils.formatdate(val) if val else ""

	from_date = _fmt_date(filters.get("from_date"))
	to_date = _fmt_date(filters.get("to_date"))
	if from_date and to_date:
		title_text = f"{from_date} - {to_date}  Fleet Operation Report"
	elif from_date:
		title_text = f"From {from_date}  Fleet Operation Report"
	elif to_date:
		title_text = f"Up to {to_date}  Fleet Operation Report"
	else:
		title_text = "Fleet Operation Report"

	title_cell = ws.cell(row=1, column=1, value=title_text)
	title_cell.font = title_font
	title_cell.alignment = Alignment(horizontal="center", vertical="center")
	ws.row_dimensions[1].height = 30
	if len(export_cols) > 1:
		ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(export_cols))

	header_row = 2
	ws.row_dimensions[header_row].height = 28
	for col_num, h in enumerate(headers, start=1):
		cell = ws.cell(row=header_row, column=col_num, value=h)
		cell._style = copy(header_style)

	leg_fields = {
		"route",
		"loading_location",
		"off_loading_location",
		"activity",
		"route_revenue",
		"route_lolo",
	}
	fieldnames = [c.get("fieldname") for c in export_cols]
	max_len = [len(str(h or "")) for h in headers]  # widest value per column, tracked while writing

	row_idx = header_row + 1
	for row in data:
		is_leg = row.get("_is_leg_row")
		styles = leg_styles if is_leg else regular_styles

		for col_idx, fn in enumerate(fieldnames):
			if is_leg and fn not in leg_fields:
				val = None
			else:
				val = row.get(fn)

			cell = ws.cell(row=row_idx, column=col_idx + 1, value=val)
			cell._style = copy(styles[col_idx])

			if val is not None:
				n = len(str(val))
				if n > max_len[col_idx]:
					max_len[col_idx] = n

		row_idx += 1

	# widths come from the header + data rows only (the long title must not widen column A)
	for col_idx, n in enumerate(max_len, start=1):
		ws.column_dimensions[get_column_letter(col_idx)].width = min(max(n + 4, 14), 80)

	# few columns selected: make sure the sheet is wide enough to show the whole centred title
	total_width = sum(
		ws.column_dimensions[get_column_letter(i)].width or 0 for i in range(1, len(export_cols) + 1)
	)
	needed = len(title_text) * 1.6 + 4  # 16pt bold text needs more room than the default font
	if total_width < needed:
		first = ws.column_dimensions[get_column_letter(1)]
		first.width = (first.width or 14) + (needed - total_width)

	ws.freeze_panes = ws.cell(row=header_row + 1, column=1)
	ws.auto_filter.ref = f"A{header_row}:{get_column_letter(len(export_cols))}{max(ws.max_row, header_row)}"

	# ---- second sheet: the dashboard cards (only for the role set in Fleeto Settings) ----
	try:
		summary = get_dashboard_summary(filters)
		if summary.get("dashboard_enabled"):
			add_dashboard_sheet(wb, filters, summary)
	except Exception:
		# the main report must still download if the dashboard sheet fails
		frappe.log_error(frappe.get_traceback(), "Fleet Report: dashboard sheet export failed")

	wb.remove(scratch)

	output = io.BytesIO()
	wb.save(output)
	output.seek(0)

	frappe.response["filename"] = f"Fleet_Report_{frappe.utils.today()}.xlsx"
	frappe.response["filecontent"] = output.getvalue()
	frappe.response["type"] = "binary"


def get_user_activity_summary(created_by_rows, project_rows=None):
	"""Active vs silent breakdown for users whose module profile is USER_MODULE_PROFILE.

	`created_by_rows` is the per-creator waybill count for the CURRENT report filters, so
	"active" means: created at least one waybill within those filters; "silent" means none.
	`project_rows` is the per (creator, project) waybill count for the same filters; it feeds
	the unique "projects worked on" list shown for each active user.
	Only enabled users (excluding Administrator / Guest) are counted.
	"""
	user_meta = frappe.get_meta("User")
	if not user_meta.has_field("module_profile"):
		return None

	role_expr = "u.role_profile_name" if user_meta.has_field("role_profile_name") else "NULL"

	users = frappe.db.sql(
		f"""
		SELECT
			u.name AS name,
			COALESCE(NULLIF(TRIM(CONCAT(IFNULL(u.first_name, ''), ' ', IFNULL(u.last_name, ''))), ''), u.name) AS full_name,
			COALESCE(NULLIF(TRIM({role_expr}), ''), 'No Role Profile') AS role_profile
		FROM `tabUser` u
		WHERE u.enabled = 1
			AND u.module_profile = %(module_profile)s
			AND u.name NOT IN ('Administrator', 'Guest')
		ORDER BY full_name ASC
		""",
		{"module_profile": USER_MODULE_PROFILE},
		as_dict=True,
	)

	counts = {r.get("owner"): int(r.get("value") or 0) for r in (created_by_rows or [])}

	# owner -> [{"project": name, "waybills": n}, ...] (already ordered by waybill count)
	projects_by_owner = defaultdict(list)
	for pr in project_rows or []:
		projects_by_owner[pr.get("owner")].append(
			{"project": pr.get("project"), "waybills": int(pr.get("waybills") or 0)}
		)

	active_users = []
	silent_users = []
	role_map = {}

	for u in users:
		wb_count = counts.get(u.name, 0)
		entry = {
			"name": u.name,
			"full_name": u.full_name,
			"role_profile": u.role_profile,
			"waybills": wb_count,
			"projects": projects_by_owner.get(u.name, []),
		}

		role = role_map.setdefault(
			u.role_profile,
			{"role_profile": u.role_profile, "total": 0, "active": 0, "silent": 0, "waybills": 0},
		)
		role["total"] += 1
		role["waybills"] += wb_count

		if wb_count > 0:
			active_users.append(entry)
			role["active"] += 1
		else:
			silent_users.append(entry)
			role["silent"] += 1

	active_users.sort(key=lambda x: (-x["waybills"], (x["full_name"] or "").lower()))
	silent_users.sort(key=lambda x: (x["full_name"] or "").lower())
	role_wise = sorted(role_map.values(), key=lambda x: (-x["total"], x["role_profile"].lower()))

	return {
		"module_profile": USER_MODULE_PROFILE,
		"total_users": len(users),
		"active_count": len(active_users),
		"silent_count": len(silent_users),
		"total_waybills": sum(u["waybills"] for u in active_users),
		"role_wise": role_wise,
		"active_users": active_users,
		"silent_users": silent_users,
	}


@frappe.whitelist()
def get_dashboard_summary(filters=None):
	filters = frappe.parse_json(filters) if isinstance(filters, str) else (filters or {})

	# Dashboard cards are only for the role set in Fleeto Settings > Dashboard Cards Role
	if not can_view_dashboard():
		return {"dashboard_enabled": 0}

	conditions, values = get_conditions(filters)

	summary_rows = frappe.db.sql(
		f"""
		SELECT
			pw.status AS status,
			COUNT(pw.name) AS trip_count
		FROM `tabProject Waybill` pw
		LEFT JOIN `tabVehicle` veh ON veh.name = pw.vehicle
		LEFT JOIN `tabProject` proj ON proj.name = pw.project
		LEFT JOIN `tabProject` proj_by_name ON proj_by_name.project_name = pw.project
		LEFT JOIN `tabSales Order` so ON so.name = pw.booking_number
		WHERE 1=1
			{conditions}
		GROUP BY pw.status
		""",
		values,
		as_dict=True,
	)

	counts = {}
	for row in summary_rows:
		counts[row.status] = row.trip_count

	# Unique trucks on a live trip. This is ONE query across all statuses: counting distinct
	# trucks per status and adding them up counted a truck twice when it had waybills in
	# two statuses (e.g. Leave and Arrive).
	active_row = frappe.db.sql(
		f"""
		SELECT COUNT(DISTINCT pw.vehicle) AS cnt
		FROM `tabProject Waybill` pw
		LEFT JOIN `tabVehicle` veh ON veh.name = pw.vehicle
		LEFT JOIN `tabProject` proj ON proj.name = pw.project
		LEFT JOIN `tabProject` proj_by_name ON proj_by_name.project_name = pw.project
		LEFT JOIN `tabSales Order` so ON so.name = pw.booking_number
		WHERE pw.vehicle IS NOT NULL AND pw.vehicle != ''
			AND pw.status NOT IN ('Delivered', 'Canceled')
			{conditions}
		""",
		values,
		as_dict=True,
	)
	active_trucks = active_row[0].cnt if active_row else 0

	total_trips = sum(counts.values())
	ready_to_dispatch = counts.get("Create", 0) + counts.get("Loading", 0)
	in_transit = counts.get("Leave", 0)
	at_site = counts.get("Arrive", 0)
	delivered = counts.get("Delivered", 0)
	pending_trips = total_trips - delivered

	truck_conditions, truck_values = get_truck_conditions(filters)
	total_row = frappe.db.sql(
		f"""
		SELECT COUNT(DISTINCT tda.vehicle) AS cnt
		FROM `tabFleet Truck Driver Assign` tda
		WHERE tda.status = 'Active'
			{truck_conditions}
		""",
		truck_values,
		as_dict=True,
	)
	total_trucks = total_row[0].cnt if total_row else 0
	available_trucks = max(total_trucks - active_trucks, 0)

	total_fleet = frappe.db.count("Vehicle", filters={"docstatus": ["<", 2]})
	assigned_trucks = frappe.db.count("Fleet Truck Driver Assign", filters={"status": "Active"})
	unassigned_trucks = max(total_fleet - assigned_trucks, 0)

	has_fleet_status = frappe.get_meta("Vehicle").has_field("custom_fleet_status")
	fleet_status_condition = (
		"AND (veh.custom_fleet_status IS NULL OR veh.custom_fleet_status != 'Not Available')"
		if has_fleet_status
		else ""
	)

	available_now_row = frappe.db.sql(
		f"""
		SELECT COUNT(veh.name) AS cnt
		FROM `tabVehicle` veh
		LEFT JOIN `tabFleet Truck Driver Assign` tda
			ON tda.vehicle = veh.name AND tda.status = 'Active'
		WHERE veh.docstatus < 2
			AND tda.name IS NULL
			{fleet_status_condition}
		""",
		as_dict=True,
	)
	available_now = available_now_row[0].cnt if available_now_row else 0

	has_asset_field = frappe.get_meta("Vehicle").has_field("custom_is_asset")
	if has_asset_field:
		own_total_fleet = frappe.db.count("Vehicle", filters={"docstatus": ["<", 2], "custom_is_asset": 1})

		own_assigned_row = frappe.db.sql(
			"""
			SELECT COUNT(DISTINCT tda.vehicle) AS cnt
			FROM `tabFleet Truck Driver Assign` tda
			INNER JOIN `tabVehicle` veh ON veh.name = tda.vehicle
			WHERE tda.status = 'Active'
				AND veh.custom_is_asset = 1
			""",
			as_dict=True,
		)
		own_assigned_trucks = own_assigned_row[0].cnt if own_assigned_row else 0

		own_active_row = frappe.db.sql(
			f"""
			SELECT COUNT(DISTINCT pw.vehicle) AS cnt
			FROM `tabProject Waybill` pw
			INNER JOIN `tabVehicle` veh ON veh.name = pw.vehicle
			LEFT JOIN `tabProject` proj ON proj.name = pw.project
			LEFT JOIN `tabProject` proj_by_name ON proj_by_name.project_name = pw.project
			LEFT JOIN `tabSales Order` so ON so.name = pw.booking_number
			WHERE pw.vehicle IS NOT NULL
				AND pw.status NOT IN ('Delivered', 'Canceled')
				AND veh.custom_is_asset = 1
				{conditions}
			""",
			values,
			as_dict=True,
		)
		own_active_trucks = own_active_row[0].cnt if own_active_row else 0

		own_available_now_row = frappe.db.sql(
			f"""
			SELECT COUNT(veh.name) AS cnt
			FROM `tabVehicle` veh
			LEFT JOIN `tabFleet Truck Driver Assign` tda
				ON tda.vehicle = veh.name AND tda.status = 'Active'
			WHERE veh.docstatus < 2
				AND veh.custom_is_asset = 1
				AND tda.name IS NULL
				{fleet_status_condition}
			""",
			as_dict=True,
		)
		own_available_now = own_available_now_row[0].cnt if own_available_now_row else 0
	else:
		own_total_fleet = 0
		own_assigned_trucks = 0
		own_active_trucks = 0
		own_available_now = 0

	# Every creator in the current filter (no LIMIT: the old LIMIT 20 hid the rest)
	created_by_rows = frappe.db.sql(
		f"""
		SELECT
			pw.owner AS owner,
			COALESCE(NULLIF(TRIM(CONCAT(IFNULL(u.first_name, ''), ' ', IFNULL(u.last_name, ''))), ''), pw.owner) AS label,
			COUNT(pw.name) AS value
		FROM `tabProject Waybill` pw
		LEFT JOIN `tabUser` u ON u.name = pw.owner
		LEFT JOIN `tabVehicle` veh ON veh.name = pw.vehicle
		LEFT JOIN `tabProject` proj ON proj.name = pw.project
		LEFT JOIN `tabProject` proj_by_name ON proj_by_name.project_name = pw.project
		LEFT JOIN `tabSales Order` so ON so.name = pw.booking_number
		WHERE 1=1
			{conditions}
		GROUP BY pw.owner
		ORDER BY value DESC, label ASC
		""",
		values,
		as_dict=True,
	)

	# Unique projects each creator worked on (within the current filters)
	project_rows = frappe.db.sql(
		f"""
		SELECT
			pw.owner AS owner,
			COALESCE(proj.project_name, proj_by_name.project_name, pw.project) AS project,
			COUNT(pw.name) AS waybills
		FROM `tabProject Waybill` pw
		LEFT JOIN `tabVehicle` veh ON veh.name = pw.vehicle
		LEFT JOIN `tabProject` proj ON proj.name = pw.project
		LEFT JOIN `tabProject` proj_by_name ON proj_by_name.project_name = pw.project
		LEFT JOIN `tabSales Order` so ON so.name = pw.booking_number
		WHERE pw.project IS NOT NULL AND pw.project != ''
			{conditions}
		GROUP BY pw.owner, COALESCE(proj.project_name, proj_by_name.project_name, pw.project)
		ORDER BY waybills DESC, project ASC
		""",
		values,
		as_dict=True,
	)

	try:
		user_activity = get_user_activity_summary(created_by_rows, project_rows)
	except Exception:
		frappe.log_error(frappe.get_traceback(), "Fleet Report: user activity summary failed")
		user_activity = None

	return {
		"dashboard_enabled": 1,
		"total_trips": total_trips,
		"ready_to_dispatch": ready_to_dispatch,
		"in_transit": in_transit,
		"at_site": at_site,
		"delivered": delivered,
		"pending_trips": pending_trips,
		"total_trucks": total_trucks,
		"active_trucks": active_trucks,
		"available_trucks": available_trucks,
		"pipeline": [
			{"label": "Create", "value": counts.get("Create", 0)},
			{"label": "Loading", "value": counts.get("Loading", 0)},
			{"label": "Leave", "value": counts.get("Leave", 0)},
			{"label": "Arrive", "value": counts.get("Arrive", 0)},
			{"label": "Delivered", "value": counts.get("Delivered", 0)},
		],
		"total_fleet": total_fleet,
		"assigned_trucks": assigned_trucks,
		"unassigned_trucks": unassigned_trucks,
		"available_now": available_now,
		"own_total_fleet": own_total_fleet,
		"own_assigned_trucks": own_assigned_trucks,
		"own_active_trucks": own_active_trucks,
		"own_available_now": own_available_now,
		"created_by_breakdown": created_by_rows,
		"user_activity": user_activity,
	}


# ---------------------------------------------------------------------------
# Dashboard export (PDF + Excel sheet). Both use get_dashboard_cards(), so the
# exported cards always match the dashboard on screen.
# ---------------------------------------------------------------------------


def _pct(part, total):
	return round(flt(part) / flt(total) * 100) if flt(total) > 0 else 0


def get_report_title(filters):
	fd = frappe.utils.formatdate(filters.get("from_date")) if filters.get("from_date") else ""
	td = frappe.utils.formatdate(filters.get("to_date")) if filters.get("to_date") else ""
	if fd and td:
		return f"{fd} - {td}  Fleet Report"
	if fd:
		return f"From {fd}  Fleet Report"
	if td:
		return f"Up to {td}  Fleet Report"
	return "Fleet Report"


def get_dashboard_cards(d):
	"""Same cards as the dashboard on screen:
	[{title, cards: [{label, value, sub, bg, fg, icon, pct}]}]"""
	total = d.get("total_trips") or 0
	tt = d.get("total_trucks") or 0
	tf = d.get("total_fleet") or 0
	own = d.get("own_total_fleet") or 0

	def card(label, value, bg, fg, sub, icon="", pct=0):
		return {"label": label, "value": value or 0, "bg": bg, "fg": fg, "sub": sub, "icon": icon, "pct": pct}

	def of_trips(v):
		return f"{_pct(v, total)}% of trips"

	return [
		{
			"title": "Trip Status",
			"cards": [
				card(
					"Total Trips",
					d["total_trips"],
					"#eef0f2",
					"#3b4353",
					"All statuses",
					"🚚",
					100 if total else 0,
				),
				card(
					"Ready to Dispatch",
					d["ready_to_dispatch"],
					"#e3edfb",
					"#1c5ab5",
					of_trips(d["ready_to_dispatch"]),
					"🕒",
					_pct(d["ready_to_dispatch"], total),
				),
				card(
					"In Transit",
					d["in_transit"],
					"#fdecd2",
					"#a15c07",
					of_trips(d["in_transit"]),
					"🛣️",
					_pct(d["in_transit"], total),
				),
				card(
					"At Site",
					d["at_site"],
					"#dcf3f1",
					"#106b63",
					of_trips(d["at_site"]),
					"📍",
					_pct(d["at_site"], total),
				),
				card(
					"Delivered",
					d["delivered"],
					"#dff5e3",
					"#1e7d34",
					of_trips(d["delivered"]),
					"✅",
					_pct(d["delivered"], total),
				),
				card(
					"Pending Trips",
					d["pending_trips"],
					"#fbe2e0",
					"#b5341c",
					of_trips(d["pending_trips"]),
					"⚠️",
					_pct(d["pending_trips"], total),
				),
			],
		},
		{
			"title": "Fleet (Filtered)",
			"cards": [
				card(
					"Total Trucks",
					d["total_trucks"],
					"#ece7fb",
					"#5b34b5",
					"Active assignments",
					"🚛",
					100 if tt else 0,
				),
				card(
					"Active Trucks",
					d["active_trucks"],
					"#e3edfb",
					"#1c5ab5",
					f"In current filter · {_pct(d['active_trucks'], tt)}% utilization",
					"⚙️",
					_pct(d["active_trucks"], tt),
				),
				card(
					"Available Trucks",
					d["available_trucks"],
					"#dff5e3",
					"#1e7d34",
					f"In current filter · {_pct(d['available_trucks'], tt)}% idle",
					"🅿️",
					_pct(d["available_trucks"], tt),
				),
			],
		},
		{
			"title": "Fleet Overview — All Trucks (company-wide, not affected by filters)",
			"cards": [
				card(
					"Total Fleet",
					d["total_fleet"],
					"#ece7fb",
					"#5b34b5",
					"All vehicles",
					"🚛",
					100 if tf else 0,
				),
				card(
					"Assigned",
					d["assigned_trucks"],
					"#e3edfb",
					"#1c5ab5",
					"Active project/customer assignment",
					"🔗",
					_pct(d["assigned_trucks"], tf),
				),
				card(
					"Unassigned",
					d["unassigned_trucks"],
					"#fdecd2",
					"#a15c07",
					"No active assignment",
					"⛔",
					_pct(d["unassigned_trucks"], tf),
				),
				card(
					"Available Now",
					d["available_now"],
					"#dff5e3",
					"#1e7d34",
					"Not on a live trip right now",
					"🅿️",
					_pct(d["available_now"], tf),
				),
			],
		},
		{
			"title": "Own Fleet (Asset Trucks)",
			"cards": [
				card(
					"Own Fleet",
					d["own_total_fleet"],
					"#e0f2fe",
					"#0369a1",
					"Total own asset vehicles",
					"🏢",
					100 if own else 0,
				),
				card(
					"Own Assigned",
					d["own_assigned_trucks"],
					"#ede9fe",
					"#6d28d9",
					"Own trucks assigned",
					"🔗",
					_pct(d["own_assigned_trucks"], own),
				),
				card(
					"Own Active",
					d["own_active_trucks"],
					"#fef3c7",
					"#b45309",
					"Own trucks on trip",
					"⚙️",
					_pct(d["own_active_trucks"], own),
				),
				card(
					"Own Available",
					d["own_available_now"],
					"#dcfce7",
					"#15803d",
					"Own unassigned & ready",
					"🅿️",
					_pct(d["own_available_now"], own),
				),
			],
		},
	]


# ------------------------------- Excel sheet -------------------------------


def add_dashboard_sheet(wb, filters, d):
	"""Second sheet: looks like the on-screen dashboard (coloured cards, pipeline strip,
	utilization donut, creator chips, user activity)."""
	ws = wb.create_sheet("Dashboard Summary")
	NCOLS = 6  # cards per row
	for i in range(1, NCOLS + 1):
		ws.column_dimensions[get_column_letter(i)].width = 24
	ws.sheet_view.showGridLines = False

	dark_blue = "1D4ED8"
	# thick white edges around every card = the gap between cards on screen
	gap = Side(style="thick", color="FFFFFF")
	thin = Side(style="thin", color="E2E8F0")

	def hx(c):
		return (c or "").lstrip("#").upper()

	def fill_of(c):
		return PatternFill(start_color=hx(c), end_color=hx(c), fill_type="solid")

	state = {"r": 1}

	# ---- title ----
	c = ws.cell(row=1, column=1, value=get_report_title(filters))
	c.font = Font(name="Calibri", size=18, bold=True, color=dark_blue)
	c.alignment = Alignment(horizontal="center", vertical="center")
	ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=NCOLS)
	ws.row_dimensions[1].height = 34
	state["r"] = 3

	def section(title, subtitle=None):
		r = state["r"]
		ws.cell(row=r, column=1, value=title).font = Font(name="Calibri", size=13, bold=True, color=dark_blue)
		ws.row_dimensions[r].height = 22
		r += 1
		if subtitle:
			ws.cell(row=r, column=1, value=subtitle).font = Font(
				name="Calibri", size=10, italic=True, color="64748B"
			)
			r += 1
		state["r"] = r

	def block(row, col, lines, bg, fg):
		"""One coloured block. lines = [(text, font_size, bold, row_height), ...]"""
		fill = fill_of(bg)
		for k, (text, size, bold, height) in enumerate(lines):
			cell = ws.cell(row=row + k, column=col, value=text)
			cell.fill = fill
			cell.font = Font(name="Calibri", size=size, bold=bold, color=hx(fg))
			cell.alignment = Alignment(horizontal="left", vertical="center", indent=1, wrap_text=True)
			cell.border = Border(
				left=gap,
				right=gap,
				top=gap if k == 0 else None,
				bottom=gap if k == len(lines) - 1 else None,
			)
			if isinstance(text, (int, float)):
				cell.number_format = "#,##0"
			if height:
				ws.row_dimensions[row + k].height = height

	def card_grid(cards):
		"""Cards laid out NCOLS per row, 4 rows each: label, value, share bar, detail."""
		r0 = state["r"]
		for i, cd in enumerate(cards):
			row = r0 + (i // NCOLS) * 5
			col = (i % NCOLS) + 1
			pct = cd.get("pct")
			bar = ""
			if pct is not None and cd.get("pct_bar", True):
				filled = max(0, min(20, round(pct / 100 * 20)))
				bar = "█" * filled + "░" * (20 - filled)
			label = f"{cd.get('icon', '')}  {cd['label']}".strip()
			block(
				row,
				col,
				[
					(label, 11, False, 24),
					(cd["value"], 26, True, 38),
					(bar, 9, False, 12),
					(cd.get("sub") or "", 9, False, 28),
				],
				cd["bg"],
				cd["fg"],
			)
		state["r"] = r0 + ((len(cards) - 1) // NCOLS + 1) * 5

	def table(headers, rows, spans, num_cols=(), wrap_col=None, wrap_chars=45):
		"""spans = [(first_col, last_col), ...] one per column (last_col > first_col merges)."""
		r = state["r"]

		def put(row, values, header=False):
			for i, ((c1, c2), v) in enumerate(zip(spans, values)):
				for cc in range(c1, c2 + 1):
					cell = ws.cell(row=row, column=cc)
					if header:
						cell.fill = fill_of(dark_blue)
						cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
					else:
						cell.border = Border(bottom=thin)
				cell = ws.cell(row=row, column=c1, value=v)
				if c2 > c1:
					ws.merge_cells(start_row=row, start_column=c1, end_row=row, end_column=c2)
				if header:
					cell.font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
					cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
				else:
					cell.font = Font(name="Calibri", size=11)
					cell.alignment = Alignment(
						horizontal="right" if i in num_cols else "left", vertical="center", wrap_text=True
					)

		put(r, headers, header=True)
		ws.row_dimensions[r].height = 22
		r += 1
		if not rows:
			ws.cell(row=r, column=1, value="None").font = Font(name="Calibri", size=11, color="64748B")
			r += 1
		for row in rows:
			put(r, row)
			if wrap_col is not None:
				n = len(str(row[wrap_col] or ""))
				ws.row_dimensions[r].height = max(18, -(-n // wrap_chars) * 15)
			r += 1
		state["r"] = r + 1

	# ---- the dashboard cards ----
	for sec in get_dashboard_cards(d):
		section(sec["title"])
		card_grid(sec["cards"])

	# ---- trip pipeline (coloured strip) ----
	section("Trip Pipeline")
	r0 = state["r"]
	for i, (p, col) in enumerate(zip(d.get("pipeline", []), PIPELINE_COLORS)):
		block(r0, i + 1, [(p["label"], 11, False, 22), (p["value"], 20, True, 32)], col, "#FFFFFF")
	state["r"] = r0 + 3

	# ---- fleet utilization (donut) ----
	active, available = flt(d.get("active_trucks")), flt(d.get("available_trucks"))
	util_total = active + available
	active_pct = round(active / util_total * 100) if util_total else 0
	available_pct = 100 - active_pct if util_total else 0

	section("Fleet Utilization")
	r0 = state["r"]
	box = Border(left=thin, right=thin, top=thin, bottom=thin)

	def legend_row(row, name, val, pct_txt, bg, fg):
		a = ws.cell(row=row, column=1, value=name)
		a.fill, a.font = fill_of(bg), Font(name="Calibri", size=11, bold=True, color=hx(fg))
		b = ws.cell(row=row, column=2, value=val)
		b.font = Font(name="Calibri", size=14, bold=True)
		b.number_format = "#,##0"
		c = ws.cell(row=row, column=3, value=pct_txt)
		c.font = Font(name="Calibri", size=11, color="64748B")
		for cell in (a, b, c):
			cell.border = box
			cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
		ws.row_dimensions[row].height = 24

	legend_row(r0, "Active", int(active), f"{active_pct}%", "#2A78D6", "#FFFFFF")
	legend_row(r0 + 1, "Available", int(available), f"{available_pct}%", "#CBD5E1", "#334155")
	ws.cell(row=r0 + 2, column=1, value="Total trucks").font = Font(name="Calibri", size=11, color="64748B")
	tcell = ws.cell(row=r0 + 2, column=2, value=int(util_total))
	tcell.font = Font(name="Calibri", size=11, bold=True)
	tcell.alignment = Alignment(horizontal="left", indent=1)

	big = ws.cell(row=r0 + 4, column=1, value=f"{active_pct}%")
	big.font = Font(name="Calibri", size=34, bold=True, color=dark_blue)
	big.alignment = Alignment(horizontal="left", vertical="center", indent=1)
	ws.merge_cells(start_row=r0 + 4, start_column=1, end_row=r0 + 4, end_column=2)
	ws.row_dimensions[r0 + 4].height = 46
	ws.cell(row=r0 + 5, column=1, value="Utilization").font = Font(name="Calibri", size=11, color="64748B")

	chart = DoughnutChart()
	chart.holeSize = 65
	chart.add_data(Reference(ws, min_col=2, min_row=r0, max_row=r0 + 1), titles_from_data=False)
	chart.set_categories(Reference(ws, min_col=1, min_row=r0, max_row=r0 + 1))
	for idx, colr in enumerate(("2A78D6", "CBD5E1")):
		pt = DataPoint(idx=idx)
		pt.graphicalProperties.solidFill = colr
		chart.series[0].dPt.append(pt)
	chart.legend = None
	chart.width, chart.height = 7, 5.2
	ws.add_chart(chart, f"D{r0}")
	state["r"] = r0 + 11

	# ---- waybills by creator (chips) ----
	creators = d.get("created_by_breakdown") or []
	section(f"Waybills by Creator ({len(creators)})")
	if not creators:
		ws.cell(row=state["r"], column=1, value="No waybills in the current filter").font = Font(
			name="Calibri", size=11, color="64748B"
		)
		state["r"] += 2
	else:
		r0 = state["r"]
		for i, row in enumerate(creators):
			block(
				r0 + i // NCOLS,
				(i % NCOLS) + 1,
				[(f"{row.get('label') or ''}   ·   {row.get('value') or 0}", 11, False, 30)],
				"#F4F5F7",
				"#3B4353",
			)
		state["r"] = r0 + (len(creators) - 1) // NCOLS + 2

	# ---- user activity ----
	ua = d.get("user_activity")
	if ua:
		section(f"User Activity · {ua['module_profile']} module profile")
		card_grid(
			[
				{
					"label": "Total users",
					"value": ua["total_users"],
					"bg": "#e0f2fe",
					"fg": "#0369a1",
					"sub": "",
					"pct": None,
				},
				{
					"label": "Active users (created waybills)",
					"value": ua["active_count"],
					"bg": "#dcfce7",
					"fg": "#15803d",
					"sub": "",
					"pct": None,
				},
				{
					"label": "Silent users (no waybills)",
					"value": ua["silent_count"],
					"bg": "#fef3c7",
					"fg": "#b45309",
					"sub": "",
					"pct": None,
				},
				{
					"label": "Waybills by these users",
					"value": ua["total_waybills"],
					"bg": "#eef0f2",
					"fg": "#3b4353",
					"sub": "",
					"pct": None,
				},
			]
		)

		section(f"Role Profile wise count ({len(ua['role_wise'])})")
		table(
			["Role Profile", "Users", "Active", "Silent", "Waybills"],
			[
				[x["role_profile"], x["total"], x["active"], x["silent"], x["waybills"]]
				for x in ua["role_wise"]
			],
			spans=[(1, 2), (3, 3), (4, 4), (5, 5), (6, 6)],
			num_cols=(1, 2, 3, 4),
		)

		section(f"Active users ({ua['active_count']})")
		table(
			["#", "Name", "Role Profile", "Projects", "Waybills"],
			[
				[
					i,
					u["full_name"],
					u["role_profile"],
					", ".join(f"{p['project']} ({p['waybills']})" for p in u["projects"]) or "-",
					u["waybills"],
				]
				for i, u in enumerate(ua["active_users"], 1)
			],
			spans=[(1, 1), (2, 2), (3, 3), (4, 5), (6, 6)],
			num_cols=(0, 4),
			wrap_col=3,
			wrap_chars=48,
		)

		section(f"Silent users ({ua['silent_count']})")
		table(
			["#", "Name", "Role Profile", "Waybills"],
			[[i, u["full_name"], u["role_profile"], 0] for i, u in enumerate(ua["silent_users"], 1)],
			spans=[(1, 1), (2, 2), (3, 3), (4, 4)],
			num_cols=(0, 3),
		)


# --------------------------------- PDF ---------------------------------


def _cards_html(cards, per_row=4):
	esc = frappe.utils.escape_html
	out = ['<table style="width:100%; border-collapse:collapse; table-layout:fixed;">']
	for i in range(0, len(cards), per_row):
		chunk = cards[i : i + per_row]
		out.append("<tr>")
		for cd in chunk:
			out.append(
				f'<td style="padding:4px; vertical-align:top;">'
				f'<div style="background:{cd["bg"]}; color:{cd["fg"]}; border-radius:8px; padding:10px 12px;">'
				f'<div style="font-size:11px;">{esc(cd["label"])}</div>'
				f'<div style="font-size:24px; font-weight:bold; line-height:1.2;">{cd["value"]}</div>'
				f'<div style="font-size:10px;">{esc(cd["sub"])}</div></div></td>'
			)
		out.extend(['<td style="padding:4px;"></td>'] * (per_row - len(chunk)))
		out.append("</tr>")
	out.append("</table>")
	return "".join(out)


def _simple_table(headers, rows, num_cols=(), widths=None, chunk=10):
	"""Table for the PDF. Long tables are cut into blocks of `chunk` rows, each its own
	small table inside a no-break div, because this wkhtmltopdf ignores page-break-inside on
	table rows and slices a row in half at the page edge. `widths` (percent per column) keeps
	the columns of the separate blocks lined up."""
	if not widths or len(rows) <= chunk:
		return _simple_table_plain(headers, rows, num_cols)

	esc = frappe.utils.escape_html
	cols = "".join(f'<col style="width:{w}%;">' for w in widths)
	th = "".join(
		f'<th style="text-align:{"right" if i in num_cols else "left"}; padding:5px 8px; background:#1d4ed8; color:#fff; font-size:11px;">{esc(h)}</th>'
		for i, h in enumerate(headers)
	)

	blocks = []
	for start in range(0, len(rows), chunk):
		body = ""
		for row in rows[start : start + chunk]:
			tds = "".join(
				f'<td style="text-align:{"right" if i in num_cols else "left"}; padding:5px 8px; border-bottom:1px solid #e2e8f0; font-size:11px; word-wrap:break-word;">{esc(str(v))}</td>'
				for i, v in enumerate(row)
			)
			body += f"<tr>{tds}</tr>"
		blocks.append(
			'<div style="page-break-inside:avoid;">'
			f'<table style="width:100%; border-collapse:collapse; table-layout:fixed;"><colgroup>{cols}</colgroup>'
			f"{f'<thead><tr>{th}</tr></thead>' if start == 0 else ''}<tbody>{body}</tbody></table></div>"
		)
	return "".join(blocks)


def _simple_table_plain(headers, rows, num_cols=()):
	esc = frappe.utils.escape_html
	th = "".join(
		f'<th style="text-align:{"right" if i in num_cols else "left"}; padding:5px 8px; background:#1d4ed8; color:#fff; font-size:11px;">{esc(h)}</th>'
		for i, h in enumerate(headers)
	)
	body = ""
	for row in rows:
		tds = "".join(
			f'<td style="text-align:{"right" if i in num_cols else "left"}; padding:5px 8px; border-bottom:1px solid #e2e8f0; font-size:11px;">{esc(str(v))}</td>'
			for i, v in enumerate(row)
		)
		body += f'<tr style="page-break-inside:avoid;">{tds}</tr>'
	if not rows:
		body = f'<tr><td colspan="{len(headers)}" style="padding:5px 8px; color:#64748b; font-size:11px;">None</td></tr>'
	return (
		'<table style="width:100%; border-collapse:collapse;">'
		f'<thead style="display:table-header-group;"><tr>{th}</tr></thead>'
		f"<tbody>{body}</tbody></table>"
	)


def build_dashboard_pdf_html(filters, d):
	esc = frappe.utils.escape_html
	h2 = 'style="font-size:14px; color:#1d4ed8; margin:16px 0 6px;"'
	parts = [
		"""<style>
			table { page-break-inside: auto; }
			tr, td, th { page-break-inside: avoid !important; }
			thead { display: table-header-group; }
			tfoot { display: table-row-group; }
			h2 { page-break-after: avoid; }
		</style>""",
		'<div style="font-family:Arial, sans-serif; direction:auto;">',
		f'<h1 style="text-align:center; color:#1d4ed8; font-size:22px; margin:0 0 4px;">{esc(get_report_title(filters))}</h1>',
		f'<p style="text-align:center; color:#64748b; font-size:10px; margin:0 0 12px;">Generated on {frappe.utils.format_datetime(frappe.utils.now_datetime())}</p>',
	]

	for sec in get_dashboard_cards(d):
		per_row = 3 if len(sec["cards"]) in (3, 6) else 4
		parts.append(
			f'<div style="page-break-inside:avoid;"><h2 {h2}>{esc(sec["title"])}</h2>{_cards_html(sec["cards"], per_row)}</div>'
		)

	# pipeline
	pipe = d.get("pipeline", [])
	pipe_total = sum(p["value"] for p in pipe) or 1
	cells = "".join(
		f'<td style="width:{max(round(p["value"] / pipe_total * 100), 8)}%; background:{col}; color:#fff; padding:8px;">'
		f'<div style="font-size:11px;">{esc(p["label"])}</div><div style="font-size:16px; font-weight:bold;">{p["value"]}</div></td>'
		for p, col in zip(pipe, PIPELINE_COLORS)
	)
	parts.append(
		f'<div style="page-break-inside:avoid;"><h2 {h2}>Trip Pipeline</h2>'
		f'<table style="width:100%; border-collapse:collapse;"><tr>{cells}</tr></table></div>'
	)

	# utilisation
	active, available = flt(d.get("active_trucks")), flt(d.get("available_trucks"))
	util_total = active + available
	parts.append(
		f'<div style="page-break-inside:avoid;"><h2 {h2}>Fleet Utilization</h2>'
		+ _simple_table(
			["Metric", "Value", "Share"],
			[
				["Active", int(active), f"{_pct(active, util_total)}%"],
				["Available", int(available), f"{_pct(available, util_total)}%"],
				["Total trucks", int(util_total), ""],
			],
			num_cols=(1, 2),
		)
		+ "</div>"
	)

	# creators (list: name + count)
	creators = d.get("created_by_breakdown") or []
	parts.append(
		f"<h2 {h2}>Waybills by Creator ({len(creators)})</h2>"
		+ _simple_table(
			["#", "Creator", "Waybills"],
			[[i, c.get("label") or "", c.get("value") or 0] for i, c in enumerate(creators, 1)],
			num_cols=(2,),
			widths=(8, 72, 20),
		)
	)

	# user activity
	ua = d.get("user_activity")
	if ua:
		stats = [
			{"label": "Total users", "value": ua["total_users"], "bg": "#e0f2fe", "fg": "#0369a1", "sub": ""},
			{
				"label": "Active users (created waybills)",
				"value": ua["active_count"],
				"bg": "#dcfce7",
				"fg": "#15803d",
				"sub": "",
			},
			{
				"label": "Silent users (no waybills)",
				"value": ua["silent_count"],
				"bg": "#fef3c7",
				"fg": "#b45309",
				"sub": "",
			},
			{
				"label": "Waybills by these users",
				"value": ua["total_waybills"],
				"bg": "#eef0f2",
				"fg": "#3b4353",
				"sub": "",
			},
		]
		parts.append(
			f'<h2 {h2}>User Activity · {esc(ua["module_profile"])} module profile</h2>{_cards_html(stats, 4)}'
		)

		parts.append(
			f"<h2 {h2}>Role Profile wise count</h2>"
			+ _simple_table(
				["Role Profile", "Users", "Active", "Silent", "Waybills"],
				[
					[x["role_profile"], x["total"], x["active"], x["silent"], x["waybills"]]
					for x in ua["role_wise"]
				],
				num_cols=(1, 2, 3, 4),
				widths=(40, 15, 15, 15, 15),
			)
		)
		parts.append(
			f'<h2 {h2}>Active users ({ua["active_count"]})</h2>'
			+ _simple_table(
				["#", "Name", "Role Profile", "Projects", "Waybills"],
				[
					[
						i,
						u["full_name"],
						u["role_profile"],
						", ".join(f"{p['project']} ({p['waybills']})" for p in u["projects"]),
						u["waybills"],
					]
					for i, u in enumerate(ua["active_users"], 1)
				],
				num_cols=(4,),
				widths=(5, 22, 15, 50, 8),
			)
		)
		parts.append(
			f'<h2 {h2}>Silent users ({ua["silent_count"]})</h2>'
			+ _simple_table(
				["#", "Name", "Role Profile"],
				[[i, u["full_name"], u["role_profile"]] for i, u in enumerate(ua["silent_users"], 1)],
				widths=(6, 50, 44),
			)
		)

	parts.append("</div>")
	return "".join(parts)


@frappe.whitelist()
def export_dashboard_pdf(filters=None):
	filters = frappe.parse_json(filters) if isinstance(filters, str) else (filters or {})
	d = get_dashboard_summary(filters)

	if not d.get("dashboard_enabled"):
		frappe.throw(_("You are not allowed to export the dashboard."), frappe.PermissionError)

	html = build_dashboard_pdf_html(filters, d)

	frappe.local.response.filename = f"Fleet_Report_Dashboard_{frappe.utils.today()}.pdf"
	frappe.local.response.filecontent = get_pdf(
		html,
		{"orientation": "Landscape", "page-size": "A4", "margin-top": "10mm", "margin-bottom": "10mm"},
	)
	frappe.local.response.type = "pdf"


def get_truck_conditions(filters):
	conditions = ""
	values = {}

	if filters.get("company"):
		conditions += " AND tda.company = %(truck_company)s"
		values["truck_company"] = filters["company"]

	customers = parse_multiselect_values(filters.get("customer"))
	if customers:
		conditions += " AND tda.customer IN %(truck_customers)s"
		values["truck_customers"] = tuple(customers)

	projects = parse_multiselect_values(filters.get("projects"))
	if projects:
		conditions += " AND tda.project IN %(truck_projects)s"
		values["truck_projects"] = tuple(projects)

	picker_vehicles = parse_multiselect_values(filters.get("vehicle"))
	bulk_vehicles = parse_bulk_vehicles(filters.get("vehicle_bulk"))
	all_vehicles = list(dict.fromkeys(picker_vehicles + bulk_vehicles))

	if all_vehicles:
		resolved_raw, resolved_compact = get_resolved_vehicle_names_and_plates(all_vehicles)
		conditions += """ AND (
			tda.vehicle IN %(truck_vehicles_raw)s
			OR UPPER(REPLACE(IFNULL(tda.vehicle, ''), ' ', '')) IN %(truck_vehicles_compact)s
		)"""
		values["truck_vehicles_raw"] = tuple(resolved_raw)
		values["truck_vehicles_compact"] = tuple(resolved_compact)

	vehicle_groups = parse_multiselect_values(filters.get("vehicle_group"))
	if vehicle_groups:
		conditions += """ AND tda.vehicle IN (
			SELECT name FROM `tabVehicle` WHERE custom_vehicle_group IN %(truck_vehicle_groups)s
		)"""
		values["truck_vehicle_groups"] = tuple(vehicle_groups)

	drivers = parse_multiselect_values(filters.get("driver"))
	if drivers:
		conditions += " AND tda.driver IN %(truck_drivers)s"
		values["truck_drivers"] = tuple(drivers)

	if filters.get("project_type"):
		conditions += """ AND tda.project IN (
			SELECT name FROM `tabProject` WHERE project_type = %(truck_project_type)s
		)"""
		values["truck_project_type"] = filters["project_type"]

	transport_systems = parse_multiselect_values(filters.get("transportation_system"))
	if transport_systems and frappe.get_meta("Project").has_field("custom_transportation_system"):
		conditions += """ AND tda.project IN (
			SELECT name FROM `tabProject` WHERE custom_transportation_system IN %(truck_transport_systems)s
		)"""
		values["truck_transport_systems"] = tuple(transport_systems)

	return conditions, values


@frappe.whitelist()
def create_sales_invoice_from_report(customer, project, waybills, from_date=None, to_date=None):
	if not customer:
		frappe.throw(_("Customer is required to generate a Sales Invoice."))
	if not project:
		frappe.throw(_("Project is required to generate a Sales Invoice."))

	if isinstance(waybills, str):
		try:
			waybills = json.loads(waybills)
		except Exception:
			waybills = [w.strip() for w in waybills.split(",") if w.strip()]

	if not waybills:
		frappe.throw(_("No Project Waybills selected."))

	get_items_from_waybills_ui = None
	get_project_trip_rules = None

	possible_modules = [
		"fleeto.api.sales_invoice",
		"fleeto.sales_invoice",
		"fleeto.fleeto.api.sales_invoice",
		"fleeto.fleeto.doctype.sales_invoice.sales_invoice",
	]

	for mod_path in possible_modules:
		try:
			mod = frappe.get_module(mod_path)
			if hasattr(mod, "get_items_from_waybills_ui") and hasattr(mod, "get_project_trip_rules"):
				get_items_from_waybills_ui = getattr(mod, "get_items_from_waybills_ui")
				get_project_trip_rules = getattr(mod, "get_project_trip_rules")
				break
		except Exception:
			continue

	if not get_items_from_waybills_ui or not get_project_trip_rules:
		frappe.throw(_("Could not locate sales_invoice API in fleeto app. Please verify the module path."))

	trip_config = get_project_trip_rules(project)

	result = get_items_from_waybills_ui(
		customer=customer,
		project=project,
		from_date=from_date,
		to_date=to_date,
		waybills=waybills,
		include_non_delivered=1,
		trip_config=trip_config,
	)

	items = result.get("items") or []
	if not items:
		frappe.throw(
			_("No invoice items could be matched for the selected waybills with the Project's pricing rules.")
		)

	wb_vehicles = frappe.db.sql(
		"""
		SELECT DISTINCT COALESCE(NULLIF(vehicle, ''), name)
		FROM `tabProject Waybill`
		WHERE name IN %(waybills)s
		""",
		{"waybills": tuple(waybills)},
		as_list=True,
	)
	unique_vehicle_count = len(wb_vehicles) if wb_vehicles else len(waybills)

	si_doc = frappe.new_doc("Sales Invoice")
	si_doc.customer = customer
	si_doc.project = project
	si_doc.posting_date = frappe.utils.today()
	si_doc.custom_trip_rules_json = json.dumps(trip_config) if trip_config else ""

	for item in items:
		qty = flt(unique_vehicle_count or 1)
		rate = flt(item.get("rate", 0))
		si_doc.append(
			"items",
			{
				"item_code": item.get("item_code"),
				"item_name": item.get("item_name"),
				"qty": qty,
				"rate": rate,
				"price_list_rate": rate,
				"amount": qty * rate,
				"uom": item.get("uom") or "Nos",
				"custom_waybills": item.get("custom_waybills"),
			},
		)

	si_doc.set_missing_values()
	si_doc.calculate_taxes_and_totals()
	si_doc.flags.ignore_permissions = True
	si_doc.insert()

	frappe.db.commit()

	return {
		"status": "success",
		"sales_invoice": si_doc.name,
	}


@frappe.whitelist()
def create_sales_invoice_from_staged_batches(customer, project, batches):
	if not customer:
		frappe.throw(_("Customer is required to generate a Sales Invoice."))

	if isinstance(batches, str):
		try:
			batches = json.loads(batches)
		except Exception:
			batches = []

	if not batches:
		frappe.throw(_("No staged batches provided."))

	si_doc = frappe.new_doc("Sales Invoice")
	si_doc.customer = customer
	si_doc.project = project
	si_doc.posting_date = frappe.utils.today()

	get_or_create_service_item = None
	possible_modules = [
		"fleeto.api.sales_invoice",
		"fleeto.sales_invoice",
		"fleeto.fleeto.api.sales_invoice",
	]
	for mod_path in possible_modules:
		try:
			mod = frappe.get_module(mod_path)
			if hasattr(mod, "get_or_create_service_item"):
				get_or_create_service_item = getattr(mod, "get_or_create_service_item")
				break
		except Exception:
			continue

	for batch in batches:
		item_name = (batch.get("item_name") or "Transport Service").strip()
		rate = flt(batch.get("rate") or 0)
		uom = (batch.get("uom") or "Nos").strip()
		raw_waybills = batch.get("waybills") or []
		mode = (batch.get("mode") or "Truck Based").strip()

		if mode == "Item Wise":
			# Item Wise: qty is whatever the user entered while staging (default 1)
			qty = flt(batch.get("qty")) or 1
		elif raw_waybills:
			# Truck Based: qty = number of unique trucks
			vehicles_in_batch = frappe.db.sql(
				"""
				SELECT DISTINCT COALESCE(NULLIF(vehicle, ''), name)
				FROM `tabProject Waybill`
				WHERE name IN %(waybills)s
				""",
				{"waybills": tuple(raw_waybills)},
				as_list=True,
			)
			qty = (
				flt(len(vehicles_in_batch))
				if vehicles_in_batch
				else flt(batch.get("qty") or len(raw_waybills))
			)
		else:
			qty = flt(batch.get("qty") or 1)

		if get_or_create_service_item:
			item_code = get_or_create_service_item(item_name, uom=uom, rate=rate)
		else:
			item_code = item_name

		wb_meta = (
			frappe.get_all(
				"Project Waybill",
				filters={"name": ["in", raw_waybills]},
				fields=["name", "booking_number"],
			)
			if raw_waybills
			else []
		)
		wb_bk_map = {w.name: w.booking_number for w in wb_meta if w.booking_number}

		wb_display_list = []
		for wb in raw_waybills:
			bk = wb_bk_map.get(wb)
			wb_display_list.append(f"{wb} ({bk})" if bk else wb)

		custom_waybills_str = ", ".join(wb_display_list)

		si_doc.append(
			"items",
			{
				"item_code": item_code,
				"item_name": item_name,
				"qty": qty,
				"rate": rate,
				"price_list_rate": rate,
				"amount": qty * rate,
				"uom": uom,
				"custom_waybills": custom_waybills_str,
			},
		)

	si_doc.set_missing_values()
	si_doc.calculate_taxes_and_totals()
	si_doc.flags.ignore_permissions = True
	si_doc.insert()

	frappe.db.commit()

	return {
		"status": "success",
		"sales_invoice": si_doc.name,
	}
