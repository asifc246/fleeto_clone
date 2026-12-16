import io

import frappe
from frappe.utils import add_months, today
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

NAVY = "1F4E79"
BLUE = "2E75B6"
ORANGE = "C55A11"
THIN = Border(
	left=Side(style="thin"),
	right=Side(style="thin"),
	top=Side(style="thin"),
	bottom=Side(style="thin"),
)
MONEY = "#,##0.00;(#,##0.00);-"
COLUMNS = (
	("container_number", "Container Number", "text", True, BLUE, 16),
	("eir", "EIR No.", "text", True, BLUE, 13),
	("repair", "Repair No.", "text", True, BLUE, 13),
	("damage_no", "Damage No.", "int", True, BLUE, 10),
	("location", "Location", "text", True, BLUE, 14),
	("damage_type", "Damage Type", "text", True, BLUE, 14),
	("photo", "Photo", "text", True, BLUE, 10),
	("notes", "Notes", "text", True, BLUE, 18),
	("hours", "Hours", "number", True, ORANGE, 8),
	("labour_cost", "Labour Cost (SAR)", "money", False, ORANGE, 14),
	("material_cost", "Material Cost (SAR)", "money", True, ORANGE, 14),
	("part_item", "Part Item", "text", True, ORANGE, 18),
	("part_qty", "Part Qty", "number", True, ORANGE, 9),
	("uom", "UOM", "text", True, ORANGE, 8),
	("part_rate", "Part Rate", "money", True, ORANGE, 10),
	("part_amount", "Part Amount (SAR)", "money", False, ORANGE, 14),
	("line_cost", "Line Cost (SAR)", "money", False, ORANGE, 14),
)


def export_workbook(filters):
	if isinstance(filters, str):
		filters = frappe.parse_json(filters)
	filters = frappe._dict(filters or {})
	if not filters.get("from_date"):
		filters.from_date = add_months(today(), -1)
	if not filters.get("to_date"):
		filters.to_date = today()
	frappe.permissions.can_export("EIR", raise_exception=True)
	from fleeto.fleeto.report.mnr_damage_lines.mnr_damage_lines import get_rows

	content = build_workbook(get_rows(filters))
	frappe.response["filename"] = f"MNR_Damage_Lines_{filters.to_date}.xlsx"
	frappe.response["filecontent"] = content
	frappe.response["type"] = "binary"


def build_workbook(rows):
	book = Workbook()
	sheet = book.active
	sheet.title = "Damage Lines"
	write_damage_lines(sheet, rows)
	output = io.BytesIO()
	book.save(output)
	return output.getvalue()


def write_damage_lines(ws, rows):
	ws.freeze_panes = "B4"
	ws.row_dimensions[3].height = 32
	title = ws["A1"]
	title.value = "Damage & Repair Lines (EIR Damage Details + Container Repair Items + Parts)"
	title.font = Font(name="Arial", size=14, bold=True, color=NAVY)
	for index, (_field, label, _kind, _source, color, width) in enumerate(COLUMNS, start=1):
		ws.column_dimensions[get_column_letter(index)].width = width
		cell = ws.cell(3, index, label)
		cell.fill = PatternFill("solid", fgColor=color)
		cell.font = Font(name="Arial", size=9, bold=True, color="FFFFFF")
		cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
		cell.border = THIN
	for offset, row in enumerate(rows):
		for index, (field, _label, kind, source, _color, _width) in enumerate(COLUMNS, start=1):
			value = row.get(field)
			if field == "photo":
				value = "Attached" if value == "Yes" else None
			elif value == "":
				value = None
			cell = ws.cell(4 + offset, index, value)
			cell.font = Font(name="Arial", size=10, color="0000FF" if source else "000000")
			cell.border = THIN
			if kind == "money" and value is not None:
				cell.number_format = MONEY
