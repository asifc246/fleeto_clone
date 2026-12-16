import io

import frappe
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from fleeto.fleeto.report.mnr_report.mnr_report import prepare_filters

NAVY = "1F4E79"
GREEN = "548235"
AMBER = "BF8F00"
ORANGE = "C55A11"
PURPLE = "7030A0"
BLUE = "2E75B6"
SLATE = "5B6B7B"
THIN = Border(
	left=Side(style="thin"),
	right=Side(style="thin"),
	top=Side(style="thin"),
	bottom=Side(style="thin"),
)
MONEY = "#,##0"
STAGE_STYLE = {
	"Expected": ("D9D9D9", "404040"),
	"Awaiting Repair": ("F4B6B6", "9C0006"),
	"Under Repair": ("FFD966", "7F6000"),
	"Ready for OUT": ("A9D18E", "1E4620"),
	"Gated Out": ("9DC3E6", "1F3864"),
}
ALERT_FILL = "F4B084"
ALERT_INK = "9C0006"
MNR_COLUMNS = (
	("container_number", "Container Number", "text", True),
	("current_stage", "Current Stage", "text", False),
	("current_condition", "Current Condition", "text", False),
	("ready_since", "Ready to Move Out Since", "date", False),
	("days_ready", "Days Ready to Move Out (waiting / until OUT)", "int", False),
	("inbound", "Inbound No.", "text", True),
	("posting_date", "Posting Date", "date", True),
	("project", "Project", "text", True),
	("line", "Shipping Line", "text", True),
	("agent", "Agent", "text", True),
	("vessel_name", "Vessel Name", "text", True),
	("voyage", "Voyage", "text", True),
	("eta", "E.T.A", "date", True),
	("inbound_status", "Inbound Status", "text", True),
	("size", "Container Type", "text", True),
	("container_type_code", "Type", "text", True),
	("height", "Height", "text", True),
	("container_status", "Container Status", "text", True),
	("in_eir", "IN EIR No.", "text", True),
	("gate_in", "Gate In Date", "date", True),
	("yard", "From (Yard)", "text", True),
	("condition_at_in", "Condition at IN", "text", True),
	("grade", "Grade", "text", True),
	("inspected_by", "Inspected By", "text", True),
	("transporter", "Transporter", "text", True),
	("vehicle", "Vehicle", "text", True),
	("driver_name", "Driver Name", "text", True),
	("damage_lines", "Damage Lines", "int", False),
	("repair", "Repair No.", "text", True),
	("mr_status", "M&R Status", "text", True),
	("repair_date", "Repair Date", "date", True),
	("shop_code", "Shop Code", "text", True),
	("damage_cause_type", "Damage Cause Type", "text", True),
	("ordinary_hours", "Ordinary Hours", "float", True),
	("labour_cost", "Labour Cost (SAR)", "money", True),
	("material_cost", "Material Cost (SAR)", "money", True),
	("part_cost", "Part Cost (SAR)", "money", True),
	("total_repair_cost", "Total Repair Cost (SAR)", "money", True),
	("out_eir", "OUT EIR No.", "text", True),
	("gate_out", "Gate Out Date", "date", True),
	("destination", "To", "text", True),
	("release_order", "Release Order", "text", True),
	("arrival_variance", "Arrival Variance (days, + = late)", "int", False),
	("late_arrival", "Late Arrival? (after ETA)", "text", False),
	("days_late", "Days Late", "int", False),
	("days_in_terminal", "Days in Terminal (IN EIR to OUT / as-of)", "int", False),
	("free_days", "Free Days", "int", False),
	("chargeable_days", "Chargeable Storage Days", "int", False),
	("storage_rate", "Storage Rate / Day (SAR)", "money", False),
	("storage_charge", "Storage Charge (SAR)", "money", False),
	("lolo_moves", "LOLO Moves (lift-off IN + lift-on OUT)", "int", False),
	("lolo_rate", "LOLO Rate / Move (SAR)", "money", False),
	("lolo_charge", "LOLO Charge (SAR)", "money", False),
	("terminal_charges", "Total Terminal Charges (SAR)", "money", False),
	("repair_tat", "Repair TAT (days)", "int", False),
	("over_dwell", "Over Dwell?", "text", False),
	("gate_in_to_repair", "Gate-in to Repair Order (days)", "int", False),
	("repair_to_out", "Repair Done to OUT EIR (days)", "int", False),
	("cycle_time", "Cycle Time (days)", "int", False),
	("days_in_stage", "Days in Current Stage", "int", False),
	("stage_age_bucket", "Stage Age Bucket", "text", False),
	("open_repair_age", "Open Repair Age (days)", "int", False),
	("same_day_gate_out", "Same-day Gate-out?", "text", False),
	("data_quality_flag", "Data-quality Flag", "text", False),
)
MNR_WIDTHS = (
	16, 17, 12, 13, 16, 14, 12, 12, 11, 10, 20, 9, 12, 15, 10, 8, 8, 12, 13, 12, 12, 12, 9, 13,
	22, 10, 18, 9, 14, 12, 12, 10, 14, 10, 13, 13, 13, 14, 13, 12, 14, 12, 13, 12, 9, 15, 8, 12,
	12, 13, 14, 12, 13, 14, 11, 10, 12, 12, 10, 11, 10, 11, 11, 24,
)
MNR_GROUPS = (
	(1, 1, "KEY", NAVY),
	(2, 5, "STATUS", "375623"),
	(6, 14, "INBOUND ENTRY", NAVY),
	(15, 18, "CONTAINER", SLATE),
	(19, 28, "IN EIR", BLUE),
	(29, 38, "CONTAINER REPAIR", ORANGE),
	(39, 42, "OUT EIR", GREEN),
	(43, 54, "ARRIVAL & TERMINAL CHARGES", AMBER),
	(55, 64, "KPI / CALCULATED", PURPLE),
)
CENTER_FIELDS = {
	"current_stage",
	"current_condition",
	"container_status",
	"late_arrival",
	"over_dwell",
	"same_day_gate_out",
	"stage_age_bucket",
}

def export_workbook(filters):
	if isinstance(filters, str):
		filters = frappe.parse_json(filters)
	filters = frappe._dict(filters or {})
	filters.show_all = 1
	frappe.permissions.can_export("Inbound Entry", raise_exception=True)
	prepare_filters(filters)
	from fleeto.fleeto.report.mnr_report.mnr_report import get_rows

	rows = get_rows(filters)
	content = build_workbook(rows, filters)
	frappe.response["filename"] = f"MNR_Report_{filters.to_date}.xlsx"
	frappe.response["filecontent"] = content
	frappe.response["type"] = "binary"


def build_workbook(rows, filters):
	book = Workbook()
	tracker = book.active
	tracker.title = "MNR Report"
	write_tracker(tracker, rows, filters)
	output = io.BytesIO()
	book.save(output)
	return output.getvalue()


def write_tracker(ws, rows, filters):
	ws.sheet_view.showGridLines = False
	ws.freeze_panes = "B5"
	ws.auto_filter.ref = f"A4:{get_column_letter(len(MNR_COLUMNS))}{max(len(rows) + 4, 5)}"
	ws.row_dimensions[4].height = 54
	for index, width in enumerate(MNR_WIDTHS, start=1):
		ws.column_dimensions[get_column_letter(index)].width = width
	_title(
		ws,
		"A1",
		"MNR Container Tracker - Inbound - IN EIR - Repair - OUT EIR (one row per container)",
		14,
	)
	_note(
		ws,
		"A2",
		"Blue text is stored on the document. Black text is calculated. "
		"As-of date, free days, storage and LOLO rates are the report filters.",
		9,
		"666666",
	)
	for start, end, title, color in MNR_GROUPS:
		cell = ws.cell(3, start, title)
		_header_cell(cell, color, wrap=False)
		if end > start:
			ws.merge_cells(start_row=3, start_column=start, end_row=3, end_column=end)
			for col in range(start, end + 1):
				ws.cell(3, col).fill = PatternFill("solid", fgColor=color)
	group_color = {}
	for start, end, _group_title, color in MNR_GROUPS:
		for col in range(start, end + 1):
			group_color[col] = color
	for index, (_field, label, _kind, _source) in enumerate(MNR_COLUMNS, start=1):
		cell = ws.cell(4, index, label)
		_header_cell(cell, group_color[index])
		cell.border = THIN
	for offset, row in enumerate(rows):
		excel_row = 5 + offset
		for index, (field, _label, kind, source) in enumerate(MNR_COLUMNS, start=1):
			_write_tracker_cell(ws.cell(excel_row, index), row, field, kind, source, filters)



def _write_tracker_cell(cell, row, field, kind, source, filters):
	value = row.get(field)
	cell.value = None if value == "" else value
	color = "0000FF" if source else "000000"
	bold = False
	fill = None
	stage = row.get("current_stage")
	if field == "current_stage" and stage in STAGE_STYLE:
		fill, color = STAGE_STYLE[stage]
		bold = True
	elif field == "current_condition" and value == "Damaged":
		fill, color = "F4B6B6", "9C0006"
		bold = True
	elif field == "current_condition" and value == "Sound":
		fill, color = "A9D18E", "1E4620"
		bold = True
	elif field == "days_ready" and stage == "Ready for OUT" and (value or 0) > filters.ready_alert_days:
		fill, color = ALERT_FILL, ALERT_INK
		bold = True
	elif field in ("late_arrival", "over_dwell") and value == "Yes":
		fill, color = ALERT_FILL, ALERT_INK
		bold = True
	cell.font = Font(name="Arial", size=10, bold=bold, color=color)
	cell.border = THIN
	cell.alignment = Alignment(horizontal="center" if field in CENTER_FIELDS or fill else None, vertical="center")
	if fill:
		cell.fill = PatternFill("solid", fgColor=fill)
	if value in (None, ""):
		return
	if kind == "date":
		cell.number_format = "DD-MM-YYYY"
	elif kind == "money":
		cell.number_format = MONEY
	elif kind == "float":
		cell.number_format = "0.0"
	elif kind == "int":
		cell.number_format = "0"



def _title(ws, coordinate, text, size):
	cell = ws[coordinate]
	cell.value = text
	cell.font = Font(name="Arial", size=size, bold=True, color=NAVY)


def _note(ws, coordinate, text, size, color):
	cell = ws[coordinate]
	cell.value = text
	cell.font = Font(name="Arial", size=size, color=color)


def _header_cell(cell, color, wrap=True):
	cell.fill = PatternFill("solid", fgColor=color)
	cell.font = Font(name="Arial", size=10 if not wrap else 9, bold=True, color="FFFFFF")
	cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=wrap)
