import frappe
from frappe import _
from frappe.desk.utils import provide_binary_file
from frappe.utils import cint, cstr, getdate, today

from fleeto.fleeto.doctype.inbound_entry.inbound_entry import (
	CONTAINER_SIZES,
	_collect_inbound_container_issues,
	_eta_is_ok,
)
from fleeto.fleeto.report.container_movement.container_movement import (
	_export_period_label,
	_make_manager_xlsx,
)

_RELEASE_EQUIPMENT_TYPES = frozenset({"BOX", "FLAT", "OTOP", "PLAI", "RFFF", "TANK", "VENT", "HTOP"})

STATUS = {
	"not": ("NOT STARTED", "#e9eef3", "#3d4b59", "#9aa5af"),
	"prog": ("IN PROGRESS", "#fff3d6", "#7a4b00", "#d98e04"),
	"done": ("COMPLETED", "#e4f5e9", "#14653a", "#16a34a"),
}


def _pct(received, total):
	return min(round((received / total) * 100), 100) if total and total > 0 else 0


def _derive_kind(expected, received):
	expected = cint(expected)
	received = cint(received)
	if expected > 0 and received > 0:
		return "prog"
	if expected == 0 and received > 0:
		return "done"
	return "not"


def _days_left(eta):
	if not eta:
		return None
	return (getdate(eta) - getdate(today())).days


def _days_left_label(days_left):
	if days_left is None:
		return "No E.T.A.", "#5b6770"
	if days_left < 0:
		return f"Overdue by {abs(days_left)} day(s)", "#8f1d49"
	if days_left == 0:
		return "Due today", "#7a4b00"
	return f"Expected in {days_left} day(s)", "#1f6fd1" if days_left > 2 else "#7a4b00"


_REPAIR_DONE_STATUSES = frozenset({"Completed", "Invoiced"})
_REPAIR_PENDING_STATUSES = frozenset({"Open", "In Progress"})


def _empty_repair_stats():
	return {
		"repair_total": 0,
		"repair_pending": 0,
		"repair_done": 0,
		"repair_open": 0,
		"repair_in_progress": 0,
	}


def _is_repair_done(mr_status: str) -> bool:
	return (mr_status or "").strip() in _REPAIR_DONE_STATUSES


def _repair_stats_by_inbound(inbound_names: list[str]) -> dict[str, dict]:
	out = {n: _empty_repair_stats() for n in inbound_names}
	if not inbound_names or not frappe.db.exists("DocType", "Container Repair"):
		return out

	rows = frappe.db.sql(
		"""
		SELECT
			e.inbound_entry AS inbound_entry,
			IFNULL(cr.mr_status, 'Open') AS mr_status
		FROM `tabContainer Repair` cr
		INNER JOIN `tabEIR` e ON e.name = cr.eir
		WHERE e.inbound_entry IN %(parents)s
			AND IFNULL(e.inbound_entry, '') != ''
			AND cr.docstatus < 2
		""",
		{"parents": inbound_names},
		as_dict=True,
	)
	for row in rows:
		inbound = (row.inbound_entry or "").strip()
		if not inbound or inbound not in out:
			continue
		bucket = out[inbound]
		bucket["repair_total"] += 1
		status = (row.mr_status or "Open").strip()
		if status == "Open":
			bucket["repair_open"] += 1
			bucket["repair_pending"] += 1
		elif status == "In Progress":
			bucket["repair_in_progress"] += 1
			bucket["repair_pending"] += 1
		elif _is_repair_done(status):
			bucket["repair_done"] += 1
		else:
			bucket["repair_pending"] += 1
	return out


def _repairs_by_container_for_inbound(inbound_entry: str) -> dict[str, dict]:
	inbound_entry = (inbound_entry or "").strip()
	if not inbound_entry or not frappe.db.exists("DocType", "Container Repair"):
		return {}

	rows = frappe.db.sql(
		"""
		SELECT
			cr.name,
			cr.container_number,
			IFNULL(cr.mr_status, 'Open') AS mr_status,
			cr.docstatus,
			cr.modified
		FROM `tabContainer Repair` cr
		INNER JOIN `tabEIR` e ON e.name = cr.eir
		WHERE e.inbound_entry = %(inbound)s
			AND cr.docstatus < 2
			AND IFNULL(cr.container_number, '') != ''
		ORDER BY cr.modified DESC
		""",
		{"inbound": inbound_entry},
		as_dict=True,
	)
	out = {}
	for row in rows:
		container = (row.container_number or "").strip().upper()
		if not container or container in out:
			continue
		status = (row.mr_status or "Open").strip()
		out[container] = {
			"repair_name": row.name,
			"repair_status": status,
			"repair_pending": 0 if _is_repair_done(status) else 1,
			"repair_done": 1 if _is_repair_done(status) else 0,
		}
	return out


@frappe.whitelist()
def get_inbound_report_data(
	from_date=None,
	to_date=None,
	project=None,
	line=None,
	vessel=None,
	search_term=None,
	limit=200,
):
	conditions = ["ie.docstatus < 2"]
	values = {}

	if from_date and to_date:
		conditions.append("ie.eta BETWEEN %(from_date)s AND %(to_date)s")
		values.update(from_date=from_date, to_date=to_date)
	elif from_date:
		conditions.append("ie.eta >= %(from_date)s")
		values["from_date"] = from_date
	elif to_date:
		conditions.append("ie.eta <= %(to_date)s")
		values["to_date"] = to_date

	if project:
		conditions.append("ie.project = %(project)s")
		values["project"] = project

	if line:
		conditions.append("ie.line = %(line)s")
		values["line"] = line

	if vessel:
		conditions.append("ie.vessel_name = %(vessel)s")
		values["vessel"] = vessel

	if search_term:
		conditions.append(
			"""(
				ie.name LIKE %(search)s
				OR IFNULL(ie.voyage, '') LIKE %(search)s
				OR IFNULL(ie.vessel_name, '') LIKE %(search)s
				OR IFNULL(ie.agent, '') LIKE %(search)s
				OR EXISTS (
					SELECT 1 FROM `tabCustomer` cu
					WHERE cu.name = ie.agent
						AND IFNULL(cu.customer_name, '') LIKE %(search)s
				)
				OR EXISTS (
					SELECT 1 FROM `tabInbound Container` ic
					WHERE ic.parent = ie.name
					AND ic.parenttype = 'Inbound Entry'
					AND ic.container_number LIKE %(search)s
				)
			)"""
		)
		values["search"] = f"%{(search_term or '').strip()}%"

	values["limit"] = cint(limit) or 200
	where_clause = " AND ".join(conditions)

	entries = frappe.db.sql(
		f"""
		SELECT
			ie.name,
			ie.docstatus,
			ie.posting_date,
			ie.eta,
			ie.project,
			ie.line,
			ie.agent,
			ie.vessel_name,
			ie.voyage,
			ie.received_count,
			ie.remaining_count
		FROM `tabInbound Entry` ie
		WHERE {where_clause}
		ORDER BY ie.eta ASC, ie.name ASC
		LIMIT %(limit)s
		""",
		values,
		as_dict=True,
	)

	if not entries:
		return {
			"rows": [],
			"kpis": {
				"total": 0,
				"expected": 0,
				"received": 0,
				"remaining": 0,
				"pct": 0,
				"overdue": 0,
				"with_issues": 0,
				"done_count": 0,
				"repair_total": 0,
				"repair_pending": 0,
				"repair_done": 0,
			},
		}

	names = [e.name for e in entries]
	repair_by_inbound = _repair_stats_by_inbound(names)
	counts_by_parent = {n: {"expected": 0, "received": 0, "removed": 0} for n in names}

	for row in frappe.db.sql(
		"""
		SELECT parent, IFNULL(status, 'Expected') AS status, COUNT(*) AS cnt
		FROM `tabInbound Container`
		WHERE parenttype = 'Inbound Entry'
			AND parent IN %(parents)s
			AND IFNULL(container_number, '') != ''
		GROUP BY parent, IFNULL(status, 'Expected')
		""",
		{"parents": names},
		as_dict=True,
	):
		bucket = counts_by_parent.setdefault(row.parent, {"expected": 0, "received": 0, "removed": 0})
		status = (row.status or "Expected").strip()
		if status == "Expected":
			bucket["expected"] = cint(row.cnt)
		elif status == "Received":
			bucket["received"] = cint(row.cnt)
		elif status == "Removed":
			bucket["removed"] = cint(row.cnt)

	expected_rows = frappe.db.sql(
		"""
		SELECT
			parent,
			container_number,
			IFNULL(size, '') AS size
		FROM `tabInbound Container`
		WHERE parenttype = 'Inbound Entry'
			AND parent IN %(parents)s
			AND IFNULL(container_number, '') != ''
			AND IFNULL(status, 'Expected') = 'Expected'
		""",
		{"parents": names},
		as_dict=True,
	)

	container_names = list(
		{(r.container_number or "").strip() for r in expected_rows if (r.container_number or "").strip()}
	)
	serial_map = {}
	if container_names:
		for sn in frappe.get_all(
			"Serial No",
			filters={"name": ["in", container_names]},
			fields=["name", "warehouse"],
		):
			serial_map[sn.name] = (sn.warehouse or "").strip() or None

	open_eir_keys = set()
	if frappe.db.has_column("EIR", "inbound_entry") and names:
		for eir in frappe.get_all(
			"EIR",
			filters={
				"inbound_entry": ["in", names],
				"gate_pass_type": "IN",
				"docstatus": ["<", 2],
			},
			fields=["inbound_entry", "container_number"],
		):
			c = (eir.container_number or "").strip()
			if c:
				open_eir_keys.add((eir.inbound_entry, c))

	entry_by_name = {e.name: e for e in entries}
	today_date = getdate(today())
	issues_by_parent = {n: 0 for n in names}
	for row in expected_rows:
		parent = row.parent
		container = (row.container_number or "").strip()
		size = (row.size or "").strip()
		reasons = 0
		if size not in CONTAINER_SIZES:
			reasons += 1
		if container not in serial_map:
			reasons += 1
		elif serial_map.get(container):
			reasons += 1
		entry = entry_by_name.get(parent)
		if entry and cint(entry.docstatus) == 1 and entry.eta and getdate(entry.eta) < today_date:
			reasons += 1
		if entry and cint(entry.docstatus) == 1 and (parent, container) in open_eir_keys:
			reasons += 1
		if reasons:
			issues_by_parent[parent] = cint(issues_by_parent.get(parent)) + 1

	project_names = list({(e.project or "").strip() for e in entries if (e.project or "").strip()})
	project_title = {}
	if project_names:
		for p in frappe.get_all(
			"Project", filters={"name": ["in", project_names]}, fields=["name", "project_name"]
		):
			project_title[p.name] = p.project_name or p.name

	agent_names = list({(e.agent or "").strip() for e in entries if (e.agent or "").strip()})
	agent_title = {}
	if agent_names:
		for customer in frappe.get_all(
			"Customer", filters={"name": ["in", agent_names]}, fields=["name", "customer_name"]
		):
			agent_title[customer.name] = customer.customer_name or customer.name

	rows = []
	total_expected = 0
	total_received = 0
	overdue_count = 0
	with_issues = 0
	done_count = 0
	repair_total = 0
	repair_pending = 0
	repair_done = 0

	for e in entries:
		c = counts_by_parent.get(e.name) or {"expected": 0, "received": 0, "removed": 0}
		expected = cint(c["expected"])
		received = cint(c["received"])
		removed = cint(c["removed"])
		total_active = expected + received
		remaining = expected
		pct = _pct(received, total_active)
		kind = _derive_kind(expected, received)
		overdue = bool(e.eta and getdate(e.eta) < today_date and expected > 0)
		issues_count = cint(issues_by_parent.get(e.name) or 0)
		repairs = repair_by_inbound.get(e.name) or _empty_repair_stats()

		label, pill_bg, pill_fg, bar_color = STATUS[kind]
		if overdue and kind != "done":
			status_label = "OVERDUE"
			pill_bg, pill_fg = "#fde7ef", "#8f1d49"
		else:
			status_label = label

		days_left = _days_left(e.eta)
		days_label, days_color = _days_left_label(days_left)

		total_expected += expected
		total_received += received
		if overdue:
			overdue_count += 1
		if issues_count:
			with_issues += 1
		if kind == "done":
			done_count += 1
		repair_total += cint(repairs.get("repair_total"))
		repair_pending += cint(repairs.get("repair_pending"))
		repair_done += cint(repairs.get("repair_done"))

		rows.append(
			{
				"name": e.name,
				"docstatus": cint(e.docstatus),
				"posting_date": e.posting_date,
				"eta": e.eta,
				"eta_fmt": frappe.format_value(e.eta, {"fieldtype": "Date"}) if e.eta else "",
				"days_left": days_left,
				"days_label": days_label,
				"days_color": days_color,
				"project": e.project or "",
				"project_name": project_title.get(e.project) or e.project or "",
				"line": e.line or "",
				"agent": e.agent or "",
				"agent_name": agent_title.get(e.agent) or e.agent or "",
				"vessel": e.vessel_name or "",
				"voyage": e.voyage or "",
				"expected": expected,
				"requested": total_active,
				"received": received,
				"removed": removed,
				"remaining": remaining,
				"total_active": total_active,
				"pct": pct,
				"kind": kind,
				"overdue": 1 if overdue else 0,
				"issues_count": issues_count,
				"status_label": status_label,
				"pill_bg": pill_bg,
				"pill_fg": pill_fg,
				"bar_color": bar_color,
				"eta_ok": 1 if _eta_is_ok(e.eta) else 0,
				"repair_total": cint(repairs.get("repair_total")),
				"repair_pending": cint(repairs.get("repair_pending")),
				"repair_done": cint(repairs.get("repair_done")),
				"repair_open": cint(repairs.get("repair_open")),
				"repair_in_progress": cint(repairs.get("repair_in_progress")),
			}
		)

	total_remaining = total_expected
	return {
		"rows": rows,
		"kpis": {
			"total": len(rows),
			"expected": total_expected,
			"received": total_received,
			"remaining": total_remaining,
			"pct": _pct(total_received, total_expected + total_received),
			"overdue": overdue_count,
			"with_issues": with_issues,
			"done_count": done_count,
			"repair_total": repair_total,
			"repair_pending": repair_pending,
			"repair_done": repair_done,
		},
	}


@frappe.whitelist()
def get_inbound_entry_containers(inbound_entry=None):
	inbound_entry = (inbound_entry or "").strip()
	if not inbound_entry:
		frappe.throw(frappe._("Inbound Entry is required."))

	doc = frappe.get_doc("Inbound Entry", inbound_entry)
	doc.check_permission("read")

	issue_data = _collect_inbound_container_issues(doc)
	issue_map = {
		(i.get("container_number") or "").strip().upper(): i for i in (issue_data.get("issues") or [])
	}

	repair_map = _repairs_by_container_for_inbound(inbound_entry)
	repair_stats = _empty_repair_stats()
	for info in repair_map.values():
		repair_stats["repair_total"] += 1
		if cint(info.get("repair_done")):
			repair_stats["repair_done"] += 1
		else:
			repair_stats["repair_pending"] += 1
			status = (info.get("repair_status") or "").strip()
			if status == "Open":
				repair_stats["repair_open"] += 1
			elif status == "In Progress":
				repair_stats["repair_in_progress"] += 1

	containers = []
	expected = received = removed = 0
	for row in doc.get("containers") or []:
		container = (row.container_number or "").strip()
		if not container:
			continue
		status = (row.status or "Expected").strip()
		if status == "Expected":
			expected += 1
		elif status == "Received":
			received += 1
		elif status == "Removed":
			removed += 1
		issue = issue_map.get(container.upper()) or {}
		repair = repair_map.get(container.upper()) or {}
		containers.append(
			{
				"name": row.name,
				"container_number": container,
				"size": row.size or "",
				"type": row.type or "",
				"height": row.height or "",
				"status": status,
				"removed_on": row.removed_on,
				"removed_by": row.removed_by,
				"removal_reason": row.removal_reason or "",
				"issue_text": issue.get("issue_text") or "",
				"has_issue": 1 if issue else 0,
				"repair_name": repair.get("repair_name") or "",
				"repair_status": repair.get("repair_status") or "",
				"repair_pending": cint(repair.get("repair_pending")),
				"repair_done": cint(repair.get("repair_done")),
			}
		)

	days_left = _days_left(doc.eta)
	days_label, days_color = _days_left_label(days_left)

	return {
		"name": doc.name,
		"docstatus": cint(doc.docstatus),
		"eta": doc.eta,
		"eta_ok": 1 if issue_data.get("eta_ok") else 0,
		"days_left": days_left,
		"days_label": days_label,
		"days_color": days_color,
		"project": doc.project or "",
		"line": doc.line or "",
		"vessel": doc.vessel_name or "",
		"voyage": doc.voyage or "",
		"expected": expected,
		"requested": expected + received,
		"received": received,
		"removed": removed,
		"remaining": expected,
		"issues_count": cint(issue_data.get("count") or 0),
		"repair_total": cint(repair_stats.get("repair_total")),
		"repair_pending": cint(repair_stats.get("repair_pending")),
		"repair_done": cint(repair_stats.get("repair_done")),
		"repair_open": cint(repair_stats.get("repair_open")),
		"repair_in_progress": cint(repair_stats.get("repair_in_progress")),
		"containers": containers,
		"issues": issue_data.get("issues") or [],
	}


def _equipment_type_from_inbound(row_type):
	eq = (row_type or "").strip().upper()
	if eq in _RELEASE_EQUIPMENT_TYPES:
		return eq
	return "BOX"


def _received_qty_rows_from_inbound(doc):
	counts = {}
	for row in doc.get("containers") or []:
		if (row.status or "Expected").strip() != "Received":
			continue
		size = (row.size or "").strip()
		if size not in CONTAINER_SIZES:
			continue
		eq_type = _equipment_type_from_inbound(row.type)
		key = (size, eq_type)
		counts[key] = counts.get(key, 0) + 1
	return [
		{"size": size, "equipment_type": eq_type, "booked_qty": qty}
		for (size, eq_type), qty in sorted(counts.items(), key=lambda item: (item[0][0], item[0][1]))
	]


@frappe.whitelist()
def create_release_order_from_inbound(inbound_entry=None):
	inbound_entry = (inbound_entry or "").strip()
	if not inbound_entry:
		frappe.throw(_("Inbound Entry is required."))

	if not frappe.has_permission("Release Order", "create"):
		frappe.throw(_("Not permitted to create Release Order."), frappe.PermissionError)

	doc = frappe.get_doc("Inbound Entry", inbound_entry)
	doc.check_permission("read")

	line = (doc.line or "").strip()
	if not line:
		frappe.throw(
			_("Set Shipping Line on Inbound Entry {0} before creating a Release Order.").format(doc.name)
		)

	quantities = _received_qty_rows_from_inbound(doc)
	if not quantities:
		frappe.throw(_("No Received containers with a valid size on Inbound Entry {0}.").format(doc.name))

	ro = frappe.new_doc("Release Order")
	ro.release_date = today()
	ro.line = line
	ro.vessel_name = (doc.vessel_name or "").strip()
	ro.voyage = (doc.voyage or "").strip()
	ro.remarks = _("Created from Inbound Entry {0}").format(doc.name)
	for qty in quantities:
		ro.append(
			"quantities",
			{
				"size": qty["size"],
				"equipment_type": qty["equipment_type"],
				"booked_qty": qty["booked_qty"],
				"released_qty": 0,
				"balance_qty": qty["booked_qty"],
			},
		)
	ro.insert()

	return {
		"name": ro.name,
		"booked": cint(ro.booked_count),
		"quantities": quantities,
		"inbound_entry": doc.name,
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
	if kind == "issues":
		return [r for r in rows if cint(r.get("issues_count"))]
	return [r for r in rows if r.get("kind") == kind]


def _inbound_xlsx_rows(rows):
	headers = [
		_("Status"),
		_("Inbound Entry"),
		_("Docstatus"),
		_("ETA"),
		_("Expected In"),
		_("Days Left"),
		_("Project"),
		_("Shipping Line"),
		_("Agent Name"),
		_("Vessel"),
		_("Voyage"),
		_("Requested"),
		_("Received"),
		_("Remaining"),
		_("Total Active"),
		_("Progress %"),
		_("Work Orders"),
		_("WO Pending"),
		_("WO Done"),
		_("Issues"),
		_("Overdue"),
	]
	data = [headers]
	for r in rows:
		data.append(
			[
				cstr(r.get("status_label") or ""),
				cstr(r.get("name") or ""),
				_("Submitted") if cint(r.get("docstatus")) == 1 else _("Draft"),
				cstr(r.get("eta_fmt") or r.get("eta") or ""),
				cstr(r.get("days_label") or ""),
				"" if r.get("days_left") is None else cint(r.get("days_left")),
				cstr(r.get("project_name") or r.get("project") or ""),
				cstr(r.get("line") or ""),
				cstr(r.get("agent_name") or r.get("agent") or ""),
				cstr(r.get("vessel") or ""),
				cstr(r.get("voyage") or ""),
				cint(r.get("requested")),
				cint(r.get("received")),
				cint(r.get("remaining")),
				cint(r.get("total_active")),
				cint(r.get("pct")),
				cint(r.get("repair_total")),
				cint(r.get("repair_pending")),
				cint(r.get("repair_done")),
				cint(r.get("issues_count")),
				_("Yes") if cint(r.get("overdue")) else _("No"),
			]
		)
	return data


@frappe.whitelist()
def export_inbound_excel(
	from_date=None,
	to_date=None,
	project=None,
	line=None,
	vessel=None,
	search_term=None,
	kind="all",
	hide_completed=1,
):
	data = get_inbound_report_data(
		from_date=from_date,
		to_date=to_date,
		project=project,
		line=line,
		vessel=vessel,
		search_term=search_term,
		limit=5000,
	)
	rows = _filter_export_rows(data.get("rows") or [], kind=kind, hide_completed=hide_completed)
	if not rows:
		frappe.throw(_("No data available to export."))

	xlsx_data = _inbound_xlsx_rows(rows)
	period_label = _export_period_label({"from_date": from_date, "to_date": to_date})
	file_title = _("Inbound Controller")
	content = _make_manager_xlsx(
		xlsx_data,
		column_widths=[12, 16, 12, 12, 16, 10, 18, 16, 18, 16, 12, 12, 10, 10, 12, 10, 12, 11, 10, 10, 10],
		report_title=file_title,
		period_label=period_label,
	).getvalue()
	provide_binary_file(file_title, "xlsx", content)
