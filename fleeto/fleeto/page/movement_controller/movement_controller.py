import frappe
from frappe import _
from frappe.desk.utils import provide_binary_file
from frappe.utils import cint, cstr, format_datetime

from fleeto.fleeto.doctype.eir.eir import find_following_in, find_following_out
from fleeto.fleeto.report.container_movement.container_movement import (
	STATUS_IN_TRANSIT,
	STATUS_IN_YARD,
	_make_manager_xlsx,
	get_data,
)

STATUS_STYLE = {
	STATUS_IN_YARD: ("IN YARD", "#ecfdf5", "#0f766e"),
	STATUS_IN_TRANSIT: ("IN TRANSIT", "#fff1e7", "#c2410c"),
}


def _empty_kpis():
	return {
		"total": 0,
		"in_yard": 0,
		"in_transit": 0,
		"watch": 0,
		"critical": 0,
		"need_in": 0,
	}


def _fmt_dt(value):
	if not value:
		return ""
	try:
		return format_datetime(value)
	except Exception:
		return cstr(value)


def _match_search(row, term):
	term = cstr(term).strip().lower()
	if not term:
		return True
	hay = " ".join(
		[
			cstr(row.get("container_number")),
			cstr(row.get("project_waybill")),
			cstr(row.get("cro_number")),
			cstr(row.get("order_number")),
			cstr(row.get("vehicle")),
			cstr(row.get("driver")),
			cstr(row.get("driver_name")),
			cstr(row.get("customer")),
			cstr(row.get("out_eir")),
			cstr(row.get("in_eir")),
			cstr(row.get("current_yard")),
			cstr(row.get("movement_path")),
		]
	).lower()
	return term in hay


def _enrich_row(row):
	status = cstr(row.get("current_status") or "").strip() or STATUS_IN_TRANSIT
	label, pill_bg, pill_fg = STATUS_STYLE.get(status, ("UNKNOWN", "#e9eef3", "#3d4b59"))
	dwell = cint(row.get("dwell_days"))
	out_eir = cstr(row.get("out_eir") or "").strip()
	in_eir = cstr(row.get("in_eir") or "").strip()
	need_in = 1 if status == STATUS_IN_TRANSIT and out_eir and not in_eir else 0
	watch = 1 if status == STATUS_IN_YARD and 3 <= dwell <= 6 else 0
	critical = 1 if status == STATUS_IN_YARD and dwell >= 7 else 0

	row.update(
		{
			"status_label": label,
			"pill_bg": pill_bg,
			"pill_fg": pill_fg,
			"dwell_days": dwell,
			"need_in": need_in,
			"watch": watch,
			"critical": critical,
			"out_time_fmt": _fmt_dt(row.get("out_time")),
			"in_time_fmt": _fmt_dt(row.get("in_time")),
			"storage_price": row.get("storage_price"),
		}
	)
	return row


def _build_kpis(rows):
	kpis = _empty_kpis()
	seen = set()
	for row in rows:
		container = cstr(row.get("container_number")).strip().upper()
		if container and container not in seen:
			seen.add(container)
			kpis["total"] += 1
			if row.get("current_status") == STATUS_IN_YARD:
				kpis["in_yard"] += 1
			elif row.get("current_status") == STATUS_IN_TRANSIT:
				kpis["in_transit"] += 1
		if cint(row.get("watch")):
			kpis["watch"] += 1
		if cint(row.get("critical")):
			kpis["critical"] += 1
		if cint(row.get("need_in")):
			kpis["need_in"] += 1
	return kpis


def _filter_tab_rows(rows, kind="all"):
	kind = cstr(kind).strip() or "all"
	if kind == "all":
		return rows
	if kind == "in_yard":
		return [r for r in rows if r.get("current_status") == STATUS_IN_YARD]
	if kind == "in_transit":
		return [r for r in rows if r.get("current_status") == STATUS_IN_TRANSIT]
	if kind == "watch":
		return [r for r in rows if cint(r.get("watch"))]
	if kind == "critical":
		return [r for r in rows if cint(r.get("critical"))]
	if kind == "need_in":
		return [r for r in rows if cint(r.get("need_in"))]
	return rows


@frappe.whitelist()
def get_movement_report_data(
	yard=None,
	customer=None,
	project=None,
	search_term=None,
	project_waybill=None,
):
	filters = frappe._dict(
		{
			"yard": cstr(yard).strip() or None,
			"customer": cstr(customer).strip() or None,
			"project": cstr(project).strip() or None,
			"project_waybill": cstr(project_waybill).strip() or None,
			"show_canceled": 0,
			"show_all_legs": 0,
			"row_limit": 0,
		}
	)
	raw = get_data(filters) or []
	rows = []
	for row in raw:
		if cint(row.get("is_canceled")):
			continue
		enriched = _enrich_row(dict(row))
		if not _match_search(enriched, search_term):
			continue
		rows.append(enriched)

	return {"rows": rows, "kpis": _build_kpis(rows)}


@frappe.whitelist()
def get_movement_leg_detail(container=None, project_waybill=None, out_eir=None, in_eir=None):
	container = cstr(container).strip()
	project_waybill = cstr(project_waybill).strip()
	out_eir = cstr(out_eir).strip()
	in_eir = cstr(in_eir).strip()
	if not container and not out_eir and not in_eir:
		frappe.throw(_("Container or EIR is required."))

	filters = frappe._dict(
		{
			"container_number": container or None,
			"project_waybill": project_waybill or None,
			"show_canceled": 0,
			"show_all_legs": 1,
			"row_limit": 0,
		}
	)
	legs = get_data(filters) or []
	leg = None
	for row in legs:
		if cint(row.get("is_canceled")):
			continue
		if out_eir and cstr(row.get("out_eir")) == out_eir:
			leg = row
			break
		if in_eir and cstr(row.get("in_eir")) == in_eir:
			leg = row
			break
		if (
			container
			and cstr(row.get("container_number")).strip().upper() == container.upper()
			and (not project_waybill or cstr(row.get("project_waybill")) == project_waybill)
		):
			leg = row
			break

	if not leg and (out_eir or in_eir):
		eir_name = out_eir or in_eir
		eir = frappe.get_doc("EIR", eir_name)
		eir.check_permission("read")
		leg = {
			"container_number": eir.container_number,
			"container_type": eir.container_type,
			"project_waybill": eir.project_waybill,
			"out_eir": eir.name if eir.gate_pass_type == "OUT" else None,
			"in_eir": eir.name if eir.gate_pass_type == "IN" else None,
			"out_yard": eir.yard if eir.gate_pass_type == "OUT" else None,
			"in_yard": eir.yard if eir.gate_pass_type == "IN" else None,
			"out_time": (eir.gate_out_time or eir.gate_in_time) if eir.gate_pass_type == "OUT" else None,
			"in_time": eir.gate_in_time if eir.gate_pass_type == "IN" else None,
			"vehicle": eir.vehicle,
			"driver": eir.driver,
			"driver_name": eir.driver_name,
			"customer": eir.customer,
			"current_status": None,
			"current_yard": eir.yard,
			"movement_path": None,
			"dwell_days": cint(eir.days_in_yard),
		}

	if not leg:
		frappe.throw(_("Movement leg not found."))

	enriched = _enrich_row(dict(leg))
	following_in = find_following_in(enriched.get("out_eir")) if enriched.get("out_eir") else None
	following_out = find_following_out(enriched.get("in_eir")) if enriched.get("in_eir") else None

	return {
		**enriched,
		"following_in": following_in,
		"following_out": following_out,
		"can_create_following_in": cint(
			enriched.get("out_eir")
			and not enriched.get("in_eir")
			and not following_in
			and enriched.get("current_status") == STATUS_IN_TRANSIT
		),
		"can_create_following_out": cint(
			enriched.get("in_eir") and enriched.get("current_status") == STATUS_IN_YARD and not following_out
		),
	}


def _movement_xlsx_rows(rows):
	headers = [
		_("Status"),
		_("Container"),
		_("Type"),
		_("Current Yard"),
		_("Movement"),
		_("Dwell Days"),
		_("OUT Time"),
		_("IN Time"),
		_("OUT EIR"),
		_("IN EIR"),
		_("Waybill"),
		_("CRO"),
		_("Customer"),
		_("Project"),
		_("Truck"),
		_("Driver"),
		_("Transporter"),
		_("Need Following IN"),
		_("Storage Price"),
	]
	data = [headers]
	for r in rows:
		data.append(
			[
				cstr(r.get("status_label") or r.get("current_status") or ""),
				cstr(r.get("container_number") or ""),
				cstr(r.get("container_type") or ""),
				cstr(r.get("current_yard") or ""),
				cstr(r.get("movement_path") or ""),
				cint(r.get("dwell_days")),
				cstr(r.get("out_time_fmt") or r.get("out_time") or ""),
				cstr(r.get("in_time_fmt") or r.get("in_time") or ""),
				cstr(r.get("out_eir") or ""),
				cstr(r.get("in_eir") or ""),
				cstr(r.get("project_waybill") or ""),
				cstr(r.get("cro_number") or ""),
				cstr(r.get("customer") or ""),
				cstr(r.get("project") or ""),
				cstr(r.get("vehicle") or ""),
				cstr(r.get("driver_name") or r.get("driver") or ""),
				cstr(r.get("transporter") or ""),
				_("Yes") if cint(r.get("need_in")) else _("No"),
				r.get("storage_price") if r.get("storage_price") is not None else "",
			]
		)
	return data


@frappe.whitelist()
def export_movement_excel(
	yard=None,
	customer=None,
	project=None,
	search_term=None,
	project_waybill=None,
	kind="all",
):
	data = get_movement_report_data(
		yard=yard,
		customer=customer,
		project=project,
		search_term=search_term,
		project_waybill=project_waybill,
	)
	rows = _filter_tab_rows(data.get("rows") or [], kind=kind)
	if not rows:
		frappe.throw(_("No data available to export."))

	xlsx_data = _movement_xlsx_rows(rows)
	period_label = ""
	file_title = _("Movement Controller")
	content = _make_manager_xlsx(
		xlsx_data,
		column_widths=[
			12,
			14,
			8,
			16,
			18,
			10,
			16,
			16,
			14,
			14,
			14,
			12,
			14,
			12,
			12,
			14,
			14,
			12,
			12,
		],
		report_title=file_title,
		period_label=period_label,
	).getvalue()
	provide_binary_file(file_title, "xlsx", content)
