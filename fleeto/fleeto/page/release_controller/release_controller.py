import frappe
from frappe import _
from frappe.desk.utils import provide_binary_file
from frappe.utils import cint, cstr, getdate, today

from fleeto.fleeto.report.container_movement.container_movement import (
	_export_period_label,
	_make_manager_xlsx,
)

STATUS = {
	"not": ("NOT STARTED", "#e9eef3", "#3d4b59", "#9aa5af"),
	"prog": ("IN PROGRESS", "#fff3d6", "#7a4b00", "#d98e04"),
	"done": ("COMPLETED", "#e4f5e9", "#14653a", "#16a34a"),
}


def _pct(released, booked):
	return min(round((released / booked) * 100), 100) if booked and booked > 0 else 0


def _derive_kind(booked, released, balance):
	booked = cint(booked)
	released = cint(released)
	balance = cint(balance)
	if booked <= 0:
		return "not"
	if balance <= 0 and released > 0:
		return "done"
	if released > 0:
		return "prog"
	return "not"


def _days_left(fta):
	if not fta:
		return None
	return (getdate(fta) - getdate(today())).days


def _days_left_label(days_left):
	if days_left is None:
		return "No F.T.A.", "#5b6770"
	if days_left < 0:
		return f"Overdue by {abs(days_left)} day(s)", "#8f1d49"
	if days_left == 0:
		return "Due today", "#7a4b00"
	return f"Expected in {days_left} day(s)", "#1f6fd1" if days_left > 2 else "#7a4b00"


def _empty_kpis():
	return {
		"total": 0,
		"booked": 0,
		"released": 0,
		"balance": 0,
		"pct": 0,
		"overdue": 0,
		"done_count": 0,
		"out_eir_count": 0,
	}


@frappe.whitelist()
def get_release_report_data(
	from_date=None,
	to_date=None,
	line=None,
	vessel=None,
	shipper=None,
	destination=None,
	search_term=None,
	limit=200,
):
	conditions = ["ro.docstatus < 2"]
	values = {}

	if from_date and to_date:
		conditions.append("IFNULL(ro.fta, ro.release_date) BETWEEN %(from_date)s AND %(to_date)s")
		values.update(from_date=from_date, to_date=to_date)
	elif from_date:
		conditions.append("IFNULL(ro.fta, ro.release_date) >= %(from_date)s")
		values["from_date"] = from_date
	elif to_date:
		conditions.append("IFNULL(ro.fta, ro.release_date) <= %(to_date)s")
		values["to_date"] = to_date

	if line:
		conditions.append("ro.line = %(line)s")
		values["line"] = line
	if vessel:
		conditions.append("ro.vessel_name = %(vessel)s")
		values["vessel"] = vessel
	if shipper:
		conditions.append("ro.shipper = %(shipper)s")
		values["shipper"] = shipper
	if destination:
		conditions.append("ro.destination = %(destination)s")
		values["destination"] = destination

	if search_term:
		conditions.append(
			"""(
				ro.name LIKE %(search)s
				OR IFNULL(ro.release_order_no, '') LIKE %(search)s
				OR IFNULL(ro.voyage, '') LIKE %(search)s
				OR IFNULL(ro.vessel_name, '') LIKE %(search)s
				OR IFNULL(ro.line, '') LIKE %(search)s
				OR IFNULL(ro.shipper, '') LIKE %(search)s
			)"""
		)
		values["search"] = f"%{(search_term or '').strip()}%"

	values["limit"] = cint(limit) or 200
	where_clause = " AND ".join(conditions)

	orders = frappe.db.sql(
		f"""
		SELECT
			ro.name,
			ro.docstatus,
			ro.release_order_no,
			ro.release_date,
			ro.fta,
			ro.line,
			ro.shipper,
			ro.destination,
			ro.vessel_name,
			ro.voyage,
			IFNULL(ro.booked_count, 0) AS booked_count,
			IFNULL(ro.released_count, 0) AS released_count,
			IFNULL(ro.balance_count, 0) AS balance_count
		FROM `tabRelease Order` ro
		WHERE {where_clause}
		ORDER BY IFNULL(ro.fta, ro.release_date) ASC, ro.name ASC
		LIMIT %(limit)s
		""",
		values,
		as_dict=True,
	)

	if not orders:
		return {"rows": [], "kpis": _empty_kpis()}

	names = [o.name for o in orders]
	out_eir_by_ro = {n: 0 for n in names}
	if frappe.db.has_column("EIR", "release_order"):
		for row in frappe.db.sql(
			"""
			SELECT release_order, COUNT(*) AS cnt
			FROM `tabEIR`
			WHERE release_order IN %(parents)s
				AND gate_pass_type = 'OUT'
				AND docstatus < 2
			GROUP BY release_order
			""",
			{"parents": names},
			as_dict=True,
		):
			out_eir_by_ro[row.release_order] = cint(row.cnt)

	today_date = getdate(today())
	rows = []
	total_booked = 0
	total_released = 0
	overdue_count = 0
	done_count = 0
	out_eir_count = 0

	for o in orders:
		booked = cint(o.booked_count)
		released = cint(o.released_count)
		balance = cint(o.balance_count)
		if balance < 0:
			balance = 0
		pct = _pct(released, booked)
		kind = _derive_kind(booked, released, balance)
		fta = o.fta
		overdue = bool(fta and getdate(fta) < today_date and balance > 0)
		out_eirs = cint(out_eir_by_ro.get(o.name) or 0)

		label, pill_bg, pill_fg, bar_color = STATUS[kind]
		if overdue and kind != "done":
			status_label = "OVERDUE"
			pill_bg, pill_fg = "#fde7ef", "#8f1d49"
		else:
			status_label = label

		days_left = _days_left(fta)
		days_label, days_color = _days_left_label(days_left)

		total_booked += booked
		total_released += released
		out_eir_count += out_eirs
		if overdue:
			overdue_count += 1
		if kind == "done":
			done_count += 1

		rows.append(
			{
				"name": o.name,
				"release_order_no": o.release_order_no or "",
				"docstatus": cint(o.docstatus),
				"release_date": o.release_date,
				"release_date_fmt": (
					frappe.format_value(o.release_date, {"fieldtype": "Date"}) if o.release_date else ""
				),
				"fta": fta,
				"fta_fmt": frappe.format_value(fta, {"fieldtype": "Date"}) if fta else "",
				"days_left": days_left,
				"days_label": days_label,
				"days_color": days_color,
				"line": o.line or "",
				"shipper": o.shipper or "",
				"destination": o.destination or "",
				"vessel": o.vessel_name or "",
				"voyage": o.voyage or "",
				"booked": booked,
				"released": released,
				"balance": balance,
				"pct": pct,
				"kind": kind,
				"overdue": 1 if overdue else 0,
				"out_eir_count": out_eirs,
				"status_label": status_label,
				"pill_bg": pill_bg,
				"pill_fg": pill_fg,
				"bar_color": bar_color,
			}
		)

	return {
		"rows": rows,
		"kpis": {
			"total": len(rows),
			"booked": total_booked,
			"released": total_released,
			"balance": max(0, total_booked - total_released),
			"pct": _pct(total_released, total_booked),
			"overdue": overdue_count,
			"done_count": done_count,
			"out_eir_count": out_eir_count,
		},
	}


@frappe.whitelist()
def get_release_order_detail(release_order=None):
	release_order = (release_order or "").strip()
	if not release_order:
		frappe.throw(frappe._("Release Order is required."))

	doc = frappe.get_doc("Release Order", release_order)
	doc.check_permission("read")

	quantities = []
	for row in doc.get("quantities") or []:
		quantities.append(
			{
				"size": row.size or "",
				"equipment_type": row.equipment_type or "BOX",
				"booked_qty": cint(row.booked_qty),
				"released_qty": cint(row.released_qty),
				"balance_qty": cint(row.balance_qty),
			}
		)

	eirs = []
	if frappe.db.has_column("EIR", "release_order"):
		eirs = frappe.get_all(
			"EIR",
			filters={"release_order": release_order, "gate_pass_type": "OUT", "docstatus": ["<", 2]},
			fields=[
				"name",
				"container_number",
				"container_type",
				"yard",
				"destination",
				"docstatus",
				"gate_out_time",
			],
			order_by="creation asc",
		)

	days_left = _days_left(doc.fta)
	days_label, days_color = _days_left_label(days_left)
	booked = cint(doc.booked_count)
	released = cint(doc.released_count)
	balance = cint(doc.balance_count)

	return {
		"name": doc.name,
		"release_order_no": doc.release_order_no or "",
		"docstatus": cint(doc.docstatus),
		"release_date": doc.release_date,
		"fta": doc.fta,
		"days_left": days_left,
		"days_label": days_label,
		"days_color": days_color,
		"line": doc.line or "",
		"shipper": doc.shipper or "",
		"destination": doc.destination or "",
		"vessel": doc.vessel_name or "",
		"voyage": doc.voyage or "",
		"booked": booked,
		"released": released,
		"balance": balance,
		"pct": _pct(released, booked),
		"quantities": quantities,
		"eirs": eirs,
		"out_eir_count": len(eirs),
	}


def _filter_export_rows(rows, kind="all", hide_completed=1):
	rows = rows or []
	kind = (kind or "all").strip() or "all"
	hide_completed = cint(hide_completed)
	if hide_completed and kind != "done":
		rows = [r for r in rows if r.get("kind") != "done"]
	if kind == "all":
		return rows
	if kind == "overdue":
		return [r for r in rows if cint(r.get("overdue"))]
	return [r for r in rows if r.get("kind") == kind]


def _release_xlsx_rows(rows):
	headers = [
		_("Status"),
		_("Release Order"),
		_("RelOrder No"),
		_("Docstatus"),
		_("F.T.A"),
		_("Expected In"),
		_("Days Left"),
		_("Shipping Line"),
		_("Shipper"),
		_("Destination"),
		_("Vessel"),
		_("Voyage"),
		_("Booked"),
		_("Released"),
		_("Balance"),
		_("Progress %"),
		_("OUT EIRs"),
		_("Overdue"),
	]
	data = [headers]
	for r in rows:
		data.append(
			[
				cstr(r.get("status_label") or ""),
				cstr(r.get("name") or ""),
				cstr(r.get("release_order_no") or ""),
				_("Submitted") if cint(r.get("docstatus")) == 1 else _("Draft"),
				cstr(r.get("fta_fmt") or r.get("fta") or ""),
				cstr(r.get("days_label") or ""),
				"" if r.get("days_left") is None else cint(r.get("days_left")),
				cstr(r.get("line") or ""),
				cstr(r.get("shipper") or ""),
				cstr(r.get("destination") or ""),
				cstr(r.get("vessel") or ""),
				cstr(r.get("voyage") or ""),
				cint(r.get("booked")),
				cint(r.get("released")),
				cint(r.get("balance")),
				cint(r.get("pct")),
				cint(r.get("out_eir_count")),
				_("Yes") if cint(r.get("overdue")) else _("No"),
			]
		)
	return data


@frappe.whitelist()
def export_release_excel(
	from_date=None,
	to_date=None,
	line=None,
	vessel=None,
	shipper=None,
	destination=None,
	search_term=None,
	kind="all",
	hide_completed=1,
):
	data = get_release_report_data(
		from_date=from_date,
		to_date=to_date,
		line=line,
		vessel=vessel,
		shipper=shipper,
		destination=destination,
		search_term=search_term,
		limit=5000,
	)
	rows = _filter_export_rows(data.get("rows") or [], kind=kind, hide_completed=hide_completed)
	if not rows:
		frappe.throw(_("No data available to export."))

	xlsx_data = _release_xlsx_rows(rows)
	period_label = _export_period_label({"from_date": from_date, "to_date": to_date})
	file_title = _("Release Controller")
	content = _make_manager_xlsx(
		xlsx_data,
		column_widths=[12, 16, 14, 12, 12, 16, 10, 16, 16, 14, 16, 12, 10, 10, 10, 10, 10, 10],
		report_title=file_title,
		period_label=period_label,
	).getvalue()
	provide_binary_file(file_title, "xlsx", content)
