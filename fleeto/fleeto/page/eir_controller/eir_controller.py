import frappe
from frappe import _
from frappe.desk.utils import provide_binary_file
from frappe.utils import cint, cstr, flt, get_datetime, getdate, now_datetime, today

from fleeto.fleeto.doctype.container_repair.container_repair import (
	create_from_eir,
	get_default_parts_warehouse,
	get_repair_part_rate,
)
from fleeto.fleeto.doctype.inbound_entry.inbound_entry import (
	_assert_eta_not_past,
	_parse_container_list,
	_parse_damage_details,
	create_in_eirs_from_inbound,
)
from fleeto.fleeto.page.inbound_controller.inbound_controller import create_release_order_from_inbound
from fleeto.fleeto.report.container_movement.container_movement import _make_manager_xlsx

ROW_CAP = 2500
KIND_RANK = {"need_in": 0, "repair": 1, "need_release": 2, "need_out": 3}


def _empty_kpis():
	return {
		"total": 0,
		"need_in": 0,
		"repair": 0,
		"need_release": 0,
		"need_out": 0,
	}


def _days_left(value):
	if not value:
		return None
	return (getdate(value) - getdate(today())).days


def _when_label(days_left, missing):
	if days_left is None:
		return missing, "#5b6770"
	if days_left < 0:
		return f"Overdue by {abs(days_left)} day(s)", "#8f1d49"
	if days_left == 0:
		return "Due today", "#7a4b00"
	if days_left <= 2:
		return f"Due in {days_left} day(s)", "#7a4b00"
	return f"Due in {days_left} day(s)", "#1f6fd1"


def _fmt_date(value):
	if not value:
		return ""
	return frappe.format_value(value, {"fieldtype": "Date"})


def _fmt_dt(value):
	if not value:
		return ""
	return frappe.format_value(value, {"fieldtype": "Datetime"})


def _like(term):
	return f"%{(term or '').strip()}%"


def _sort_key(row):
	when = row.get("when_sort") or "9999-12-31"
	return (
		0 if cint(row.get("overdue")) else 1,
		KIND_RANK.get(row.get("kind"), 9),
		when,
		cstr(row.get("job")),
	)


def _search_clause(columns):
	parts = [f"IFNULL({column}, '') LIKE %(search)s" for column in columns]
	return "(" + " OR ".join(parts) + ")"


def _style(kind, overdue):
	if overdue and kind in ("need_in", "need_out"):
		return "OVERDUE", "#fde7ef", "#8f1d49"
	if kind == "need_in":
		return "NEED IN", "#fff3d6", "#7a4b00"
	if kind == "repair":
		return "REPAIR", "#fde7ef", "#8f1d49"
	if kind == "need_release":
		return "NEED RELEASE", "#e8f1fb", "#1f6fd1"
	return "NEED OUT", "#fff1e7", "#c2410c"


def _gate_for(kind):
	return {
		"need_in": "IN",
		"repair": "REPAIR",
		"need_release": "RELEASE",
		"need_out": "OUT",
	}.get(kind, "")


def _base_row(kind, container, inbound, line, project, vessel, voyage, size, yard, when_value, when_name):
	overdue = bool(when_value and getdate(when_value) < getdate(today()) and kind in ("need_in", "need_out"))
	status_label, pill_bg, pill_fg = _style(kind, overdue)
	days_left = _days_left(when_value)
	missing = "No E.T.A." if when_name == "ETA" else "No F.T.A." if when_name == "FTA" else "No date"
	days_label, days_color = _when_label(days_left, missing)
	when_fmt = _fmt_dt(when_value) if when_name == "Gate In" else _fmt_date(when_value)
	return {
		"id": f"{kind}::{inbound}::{container}",
		"kind": kind,
		"gate": _gate_for(kind),
		"job": container,
		"ref": inbound,
		"ref_doctype": "Inbound Entry",
		"party": line or "",
		"party_extra": project or "",
		"yard": yard or "",
		"when_label": when_name,
		"when_fmt": when_fmt,
		"when_sort": str(get_datetime(when_value))[:19] if when_value else "",
		"days_label": days_label,
		"days_color": days_color,
		"detail": size or "",
		"detail_extra": "",
		"vessel": vessel or "",
		"voyage": voyage or "",
		"qty": 1,
		"overdue": 1 if overdue else 0,
		"status_label": status_label,
		"pill_bg": pill_bg,
		"pill_fg": pill_fg,
		"release_order": "",
		"inbound_entry": inbound,
		"eir": "",
		"repair": "",
		"customer": line or "",
		"container_type": size or "",
		"destination": "",
	}


def _draft_in_by_container(inbound_names):
	if not inbound_names or not frappe.db.has_column("EIR", "inbound_entry"):
		return {}
	found = {}
	for row in frappe.db.sql(
		"""
		SELECT name, inbound_entry, container_number
		FROM `tabEIR`
		WHERE docstatus = 0
			AND gate_pass_type = 'IN'
			AND inbound_entry IN %(parents)s
			AND IFNULL(container_number, '') != ''
		ORDER BY modified DESC
		""",
		{"parents": inbound_names},
		as_dict=True,
	):
		key = ((row.inbound_entry or "").strip(), (row.container_number or "").strip().upper())
		found.setdefault(key, row.name)
	return found


def _need_in_rows(line=None, search_term=None):
	if not frappe.has_permission("Inbound Entry", "read"):
		return []
	conditions = [
		"ic.parenttype = 'Inbound Entry'",
		"ie.docstatus = 1",
		"IFNULL(ic.status, 'Expected') = 'Expected'",
		"IFNULL(ic.container_number, '') != ''",
		"IFNULL(sn.warehouse, '') = ''",
	]
	values = {}
	if line:
		conditions.append("ie.line = %(line)s")
		values["line"] = line
	if search_term:
		conditions.append(
			_search_clause(
				[
					"ic.container_number",
					"ie.name",
					"ie.line",
					"ie.vessel_name",
					"ie.voyage",
					"ie.project",
					"ic.size",
				]
			)
		)
		values["search"] = _like(search_term)
	if frappe.db.has_column("EIR", "inbound_entry"):
		conditions.append(
			"""NOT EXISTS (
				SELECT 1 FROM `tabEIR` e
				WHERE e.docstatus = 1
					AND e.gate_pass_type = 'IN'
					AND e.inbound_entry = ie.name
					AND e.container_number = ic.container_number
			)"""
		)
	rows = frappe.db.sql(
		f"""
		SELECT
			ic.container_number,
			IFNULL(ic.size, '') AS size,
			ie.name AS inbound_entry,
			ie.line,
			ie.project,
			ie.vessel_name,
			ie.voyage,
			ie.eta
		FROM `tabInbound Container` ic
		INNER JOIN `tabInbound Entry` ie ON ie.name = ic.parent
		LEFT JOIN `tabSerial No` sn ON sn.name = ic.container_number
		WHERE {" AND ".join(conditions)}
		""",
		values,
		as_dict=True,
	)
	drafts = _draft_in_by_container(list({row.inbound_entry for row in rows}))
	out = []
	for row in rows:
		item = _base_row(
			"need_in",
			row.container_number,
			row.inbound_entry,
			row.line,
			row.project,
			row.vessel_name,
			row.voyage,
			row.size,
			"",
			row.eta,
			"ETA",
		)
		draft = drafts.get((row.inbound_entry, (row.container_number or "").strip().upper()))
		if draft:
			item["eir"] = draft
			item["detail_extra"] = draft
		out.append(item)
	return out


def _latest_in_eirs(inbound_names):
	if not inbound_names or not frappe.db.has_column("EIR", "inbound_entry"):
		return {}
	found = {}
	for row in frappe.db.sql(
		"""
		SELECT
			name,
			inbound_entry,
			container_number,
			container_type,
			`condition`,
			yard,
			customer,
			gate_in_time,
			container_repair
		FROM `tabEIR`
		WHERE docstatus = 1
			AND gate_pass_type = 'IN'
			AND inbound_entry IN %(parents)s
			AND IFNULL(container_number, '') != ''
		ORDER BY gate_in_time DESC, creation DESC
		""",
		{"parents": inbound_names},
		as_dict=True,
	):
		key = ((row.inbound_entry or "").strip(), (row.container_number or "").strip().upper())
		found.setdefault(key, row)
	return found


def _latest_out_times(containers):
	if not containers:
		return {}
	found = {}
	for row in frappe.db.sql(
		"""
		SELECT container_number, MAX(gate_out_time) AS gate_out_time
		FROM `tabEIR`
		WHERE docstatus = 1
			AND gate_pass_type = 'OUT'
			AND container_number IN %(containers)s
		GROUP BY container_number
		""",
		{"containers": containers},
		as_dict=True,
	):
		if row.gate_out_time:
			found[(row.container_number or "").strip().upper()] = get_datetime(row.gate_out_time)
	return found


def _repairs_by_eir(eir_names):
	if not eir_names or not frappe.db.exists("DocType", "Container Repair"):
		return {}
	found = {}
	for row in frappe.db.sql(
		"""
		SELECT name, eir, docstatus, mr_status, modified
		FROM `tabContainer Repair`
		WHERE eir IN %(eirs)s
		ORDER BY modified DESC
		""",
		{"eirs": eir_names},
		as_dict=True,
	):
		current = found.get(row.eir)
		if not current or (cint(row.docstatus) == 0 and cint(current.docstatus) != 0):
			found[row.eir] = row
	return found


def _release_balances(line=None):
	if not frappe.has_permission("Release Order", "read"):
		return {}
	if not frappe.db.has_column("Release Order", "balance_count"):
		return {}
	conditions = ["ro.docstatus = 1", "IFNULL(q.balance_qty, 0) > 0"]
	values = {}
	if line:
		conditions.append("ro.line = %(line)s")
		values["line"] = line
	rows = frappe.db.sql(
		f"""
		SELECT
			ro.name,
			ro.line,
			ro.destination,
			ro.fta,
			ro.release_order_no,
			q.size,
			q.balance_qty
		FROM `tabRelease Order` ro
		INNER JOIN `tabRelease Order Qty` q
			ON q.parent = ro.name AND q.parenttype = 'Release Order'
		WHERE {" AND ".join(conditions)}
		ORDER BY IFNULL(ro.fta, '9999-12-31') ASC, ro.name ASC
		""",
		values,
		as_dict=True,
	)
	found = {}
	for row in rows:
		key = ((row.line or "").strip(), (row.size or "").strip())
		found.setdefault(key, []).append(row)
	return found


def _left_after_in(out_time, gate_in_time):
	if not out_time or not gate_in_time:
		return False
	return get_datetime(out_time) >= get_datetime(gate_in_time)


def _repair_open(eir_row, repair):
	if (eir_row.condition or "").strip() != "Damaged":
		return False
	if not repair:
		return True
	return cint(repair.docstatus) != 1


def _in_yard_rows(line=None, yard=None, search_term=None):
	if not frappe.has_permission("Inbound Entry", "read"):
		return []
	conditions = [
		"ic.parenttype = 'Inbound Entry'",
		"ie.docstatus = 1",
		"IFNULL(ic.status, '') = 'Received'",
		"IFNULL(ic.container_number, '') != ''",
		"IFNULL(sn.warehouse, '') != ''",
	]
	values = {}
	if line:
		conditions.append("ie.line = %(line)s")
		values["line"] = line
	if yard:
		conditions.append("sn.warehouse = %(yard)s")
		values["yard"] = yard
	if search_term:
		conditions.append(
			_search_clause(
				[
					"ic.container_number",
					"ie.name",
					"ie.line",
					"ie.vessel_name",
					"ie.voyage",
					"ie.project",
					"ic.size",
					"sn.warehouse",
				]
			)
		)
		values["search"] = _like(search_term)
	received = frappe.db.sql(
		f"""
		SELECT
			ic.container_number,
			IFNULL(ic.size, '') AS size,
			ie.name AS inbound_entry,
			ie.line,
			ie.project,
			ie.vessel_name,
			ie.voyage,
			ie.eta,
			sn.warehouse
		FROM `tabInbound Container` ic
		INNER JOIN `tabInbound Entry` ie ON ie.name = ic.parent
		INNER JOIN `tabSerial No` sn ON sn.name = ic.container_number
		WHERE {" AND ".join(conditions)}
		""",
		values,
		as_dict=True,
	)
	if not received:
		return []
	inbounds = list({row.inbound_entry for row in received})
	containers = list({(row.container_number or "").strip() for row in received if row.container_number})
	in_eirs = _latest_in_eirs(inbounds)
	out_times = _latest_out_times(containers)
	eir_names = [row.name for row in in_eirs.values()]
	repairs = _repairs_by_eir(eir_names)
	balances = _release_balances(line=line)
	out = []
	for row in received:
		key = (row.inbound_entry, (row.container_number or "").strip().upper())
		eir = in_eirs.get(key)
		gate_in = eir.gate_in_time if eir else None
		if _left_after_in(out_times.get(key[1]), gate_in):
			continue
		size = ((eir.container_type if eir else "") or row.size or "").strip()
		current_yard = ((eir.yard if eir else "") or row.warehouse or "").strip()
		repair = repairs.get(eir.name) if eir else None
		if eir and (eir.container_repair or "").strip() and not repair:
			repair = frappe.db.get_value(
				"Container Repair",
				eir.container_repair,
				["name", "eir", "docstatus", "mr_status"],
				as_dict=True,
			)
		if eir and _repair_open(eir, repair):
			item = _base_row(
				"repair",
				row.container_number,
				row.inbound_entry,
				row.line,
				row.project,
				row.vessel_name,
				row.voyage,
				size,
				current_yard,
				gate_in or row.eta,
				"Gate In",
			)
			item["eir"] = eir.name
			item["customer"] = (eir.customer or "").strip() or (row.line or "")
			item["container_type"] = size
			if repair:
				item["repair"] = repair.name
				item["detail_extra"] = repair.name
			else:
				item["detail_extra"] = _("Damaged")
			out.append(item)
			continue
		matches = balances.get(((row.line or "").strip(), size)) or []
		kind = "need_out" if matches else "need_release"
		when_value = matches[0].fta if matches and matches[0].fta else (gate_in or row.eta)
		when_name = "FTA" if matches and matches[0].fta else "Gate In"
		item = _base_row(
			kind,
			row.container_number,
			row.inbound_entry,
			row.line,
			row.project,
			row.vessel_name,
			row.voyage,
			size,
			current_yard,
			when_value,
			when_name,
		)
		if eir:
			item["eir"] = eir.name
			item["customer"] = (eir.customer or "").strip() or (row.line or "")
		item["container_type"] = size
		if matches:
			chosen = matches[0]
			item["release_order"] = chosen.name
			item["detail_extra"] = chosen.release_order_no or chosen.name
			destination = (chosen.destination or "").strip()
			if destination and destination != current_yard:
				item["destination"] = destination
			item["qty"] = sum(cint(match.balance_qty) for match in matches)
		out.append(item)
	return out


def _kpis(rows):
	kpis = _empty_kpis()
	kpis["total"] = len(rows)
	for row in rows:
		kind = row.get("kind")
		if kind in kpis:
			kpis[kind] += 1
	return kpis


def _public_row(row):
	data = dict(row)
	data.pop("when_sort", None)
	return data


def _collect_rows(line=None, yard=None, search_term=None):
	line = cstr(line).strip() or None
	yard = cstr(yard).strip() or None
	search_term = cstr(search_term).strip() or None
	rows = []
	rows.extend(_need_in_rows(line=line, search_term=search_term))
	rows.extend(_in_yard_rows(line=line, yard=yard, search_term=search_term))
	rows.sort(key=_sort_key)
	return rows


@frappe.whitelist()
def get_eir_ops_data(line=None, yard=None, search_term=None):
	rows = _collect_rows(line=line, yard=yard, search_term=search_term)
	kpis = _kpis(rows)
	truncated = 0
	if len(rows) > ROW_CAP:
		truncated = 1
		rows = rows[:ROW_CAP]
	return {
		"rows": [_public_row(row) for row in rows],
		"kpis": kpis,
		"truncated": truncated,
	}


def _find_draft_in(inbound_entry, container):
	if not frappe.db.has_column("EIR", "inbound_entry"):
		return None
	return frappe.db.get_value(
		"EIR",
		{
			"docstatus": 0,
			"gate_pass_type": "IN",
			"inbound_entry": inbound_entry,
			"container_number": container,
		},
		"name",
	)


def _apply_in_fields(
	doc,
	yard,
	gate_in_time,
	transporter,
	vehicle,
	driver,
	yard_location,
	yard_block,
	yard_row,
	yard_bay,
	yard_tier,
	remarks,
	condition,
	inspected_by,
	damage_rows,
):
	doc.yard = yard
	doc.gate_in_time = gate_in_time or now_datetime()
	doc.transporter = transporter
	doc.vehicle = vehicle
	doc.driver = driver
	if yard_block and doc.meta.has_field("yard_block"):
		doc.yard_block = yard_block
	if doc.meta.has_field("yard_row"):
		doc.yard_row = cint(yard_row)
		doc.yard_bay = cint(yard_bay)
		doc.yard_tier = cint(yard_tier)
	if yard_location and doc.meta.has_field("yard_location") and not cint(yard_row):
		doc.yard_location = yard_location
	doc.remarks = remarks
	if doc.meta.has_field("condition"):
		doc.condition = condition
	if doc.meta.has_field("inspected_by"):
		doc.inspected_by = inspected_by
	if doc.meta.has_field("damage_details"):
		doc.set("damage_details", damage_rows if condition == "Damaged" else [])


@frappe.whitelist()
def submit_in_from_controller(
	inbound_entry=None,
	containers=None,
	yard=None,
	transporter=None,
	vehicle=None,
	driver=None,
	gate_in_time=None,
	yard_location=None,
	yard_block=None,
	yard_row=None,
	yard_bay=None,
	yard_tier=None,
	remarks=None,
	condition=None,
	inspected_by=None,
	damage_details=None,
):
	inbound_entry = (inbound_entry or "").strip()
	yard = (yard or "").strip()
	condition = (condition or "").strip() or "Sound"
	inspected_by = (inspected_by or "").strip() or frappe.session.user
	damage_rows = _parse_damage_details(damage_details)
	selected = _parse_container_list(containers)
	if not inbound_entry:
		frappe.throw(_("Inbound Entry is required."))
	doc = frappe.get_doc("Inbound Entry", inbound_entry)
	doc.check_permission("read")
	_assert_eta_not_past(doc.eta)
	drafts = []
	fresh = []
	for container in selected:
		draft = _find_draft_in(inbound_entry, container)
		if draft:
			drafts.append(draft)
		else:
			fresh.append(container)
	created = []
	yard_block = (yard_block or "").strip() or None
	draft_docs = [frappe.get_doc("EIR", name) for name in drafts]
	by_container = {
		(row.container_number or "").strip().upper(): row for row in (doc.get("containers") or [])
	}
	types = [eir.container_type for eir in draft_docs]
	for container in fresh:
		row = by_container.get(container.upper())
		types.append((row.size or "").strip() if row else "")
	slots = None
	if yard_block and types and frappe.db.has_column("EIR", "yard_row"):
		from fleeto.fleeto.doctype.eir.eir import plan_container_slots

		slots = plan_container_slots(yard, types, yard_block, yard_row, yard_bay, yard_tier)
	for index, eir in enumerate(draft_docs):
		slot = slots[index] if slots else None
		_apply_in_fields(
			eir,
			yard,
			gate_in_time,
			(transporter or "").strip() or None,
			(vehicle or "").strip() or None,
			(driver or "").strip() or None,
			(yard_location or "").strip() or None,
			(slot or {}).get("yard_block") or yard_block,
			(slot or {}).get("yard_row") if slot else yard_row,
			(slot or {}).get("yard_bay") if slot else yard_bay,
			(slot or {}).get("yard_tier") if slot else yard_tier,
			(remarks or "").strip() or None,
			condition,
			inspected_by,
			damage_rows,
		)
		eir.flags.ignore_permissions = True
		eir.flags.mute_eir_messages = True
		eir.save()
		eir.submit()
		created.append(eir.name)
	if fresh:
		result = create_in_eirs_from_inbound(
			inbound_entry=inbound_entry,
			containers=fresh,
			yard=yard,
			transporter=transporter,
			vehicle=vehicle,
			driver=driver,
			gate_in_time=gate_in_time,
			yard_location=yard_location,
			yard_block=yard_block,
			yard_row=yard_row,
			yard_bay=yard_bay,
			yard_tier=yard_tier,
			slots=(slots[len(draft_docs) :] if slots else None),
			remarks=remarks,
			condition=condition,
			inspected_by=inspected_by,
			damage_details=damage_rows if condition == "Damaged" else [],
			submit=1,
		)
		created.extend(result.get("created_eirs") or [])
	if not created:
		frappe.throw(_("No IN EIRs were submitted."))
	return {"created_eirs": created}


def _repair_for_eir(eir_name):
	if not eir_name or not frappe.db.exists("DocType", "Container Repair"):
		return None
	name = frappe.db.get_value(
		"Container Repair",
		{"eir": eir_name, "docstatus": 0},
		"name",
		order_by="modified desc",
	)
	if name:
		return name
	linked = (
		frappe.db.get_value("EIR", eir_name, "container_repair")
		if frappe.db.has_column("EIR", "container_repair")
		else None
	)
	if linked and cint(frappe.db.get_value("Container Repair", linked, "docstatus")) == 0:
		return linked
	return None


@frappe.whitelist()
def get_repair_work(eir=None):
	eir = (eir or "").strip()
	if not eir:
		frappe.throw(_("EIR is required."))
	doc = frappe.get_doc("EIR", eir)
	doc.check_permission("read")
	repair_name = _repair_for_eir(eir)
	items = []
	parts = []
	parts_warehouse = get_default_parts_warehouse() or (doc.yard or "")
	if repair_name:
		repair = frappe.get_doc("Container Repair", repair_name)
		parts_warehouse = (repair.parts_warehouse or "").strip() or parts_warehouse
		for row in repair.get("items") or []:
			items.append(
				{
					"idx": cint(row.idx),
					"location": row.location or "",
					"damage_type": row.damage_type or "",
					"hours": flt(row.hours),
					"notes": row.notes or "",
				}
			)
		for row in repair.get("parts") or []:
			parts.append(
				{
					"repair_item_idx": cint(row.repair_item_idx),
					"item_code": row.item_code or "",
					"item_name": row.item_name or "",
					"qty": flt(row.qty),
					"source_warehouse": row.source_warehouse or "",
				}
			)
	else:
		for idx, row in enumerate(doc.get("damage_details") or [], start=1):
			items.append(
				{
					"idx": idx,
					"location": row.location or "",
					"damage_type": row.damage_type or "",
					"hours": 0,
					"notes": row.notes or "",
				}
			)
	return {
		"eir": doc.name,
		"repair": repair_name or "",
		"container_number": doc.container_number,
		"container_type": doc.container_type,
		"yard": doc.yard,
		"parts_warehouse": parts_warehouse,
		"items": items,
		"parts": parts,
	}


def _parse_rows(value):
	if isinstance(value, str):
		value = frappe.parse_json(value) if value else []
	return value or []


@frappe.whitelist()
def complete_container_repair(eir=None, items=None, parts=None, parts_warehouse=None):
	eir = (eir or "").strip()
	if not eir:
		frappe.throw(_("EIR is required."))
	doc = frappe.get_doc("EIR", eir)
	doc.check_permission("read")
	repair_name = _repair_for_eir(eir)
	if not repair_name:
		created = create_from_eir(eir) or {}
		repair_name = created.get("name")
	if not repair_name:
		frappe.throw(_("Container Repair was not created."))
	repair = frappe.get_doc("Container Repair", repair_name)
	if cint(repair.docstatus) != 0:
		frappe.throw(_("Container Repair {0} is already submitted.").format(repair.name))
	item_rows = _parse_rows(items)
	by_idx = {cint(row.idx): row for row in repair.get("items") or []}
	for item in item_rows:
		target = by_idx.get(cint(item.get("idx")))
		if not target:
			continue
		target.hours = flt(item.get("hours"))
	warehouse = (
		(parts_warehouse or "").strip()
		or (repair.parts_warehouse or "").strip()
		or get_default_parts_warehouse()
		or doc.yard
	)
	if warehouse:
		repair.parts_warehouse = warehouse
	part_rows = _parse_rows(parts)
	repair.set("parts", [])
	for part in part_rows:
		item_code = (part.get("item_code") or "").strip()
		if not item_code:
			continue
		source = (part.get("source_warehouse") or "").strip() or warehouse
		rate_info = get_repair_part_rate(item_code, warehouse=source)
		repair.append(
			"parts",
			{
				"repair_item_idx": cint(part.get("repair_item_idx")) or 1,
				"item_code": item_code,
				"item_name": rate_info.get("item_name"),
				"qty": flt(part.get("qty") or 1),
				"uom": rate_info.get("uom"),
				"rate": flt(rate_info.get("rate")),
				"source_warehouse": source,
			},
		)
	repair.flags.ignore_permissions = True
	repair.save()
	repair.submit()
	return {"name": repair.name, "eir": eir}


def _draft_release_for_inbound(inbound_entry, line):
	conditions = ["docstatus = 0", "IFNULL(remarks, '') LIKE %(remarks)s"]
	values = {"remarks": f"%{inbound_entry}%"}
	if line:
		conditions.append("line = %(line)s")
		values["line"] = line
	rows = frappe.db.sql(
		f"""
		SELECT name
		FROM `tabRelease Order`
		WHERE {" AND ".join(conditions)}
		ORDER BY modified DESC
		LIMIT 1
		""",
		values,
	)
	return rows[0][0] if rows else None


@frappe.whitelist()
def create_and_submit_release_from_inbound(inbound_entry=None):
	inbound_entry = (inbound_entry or "").strip()
	if not inbound_entry:
		frappe.throw(_("Inbound Entry is required."))
	inbound = frappe.get_doc("Inbound Entry", inbound_entry)
	inbound.check_permission("read")
	existing = _draft_release_for_inbound(inbound_entry, (inbound.line or "").strip())
	if existing:
		release = frappe.get_doc("Release Order", existing)
	else:
		created = create_release_order_from_inbound(inbound_entry)
		release = frappe.get_doc("Release Order", created.get("name"))
	if cint(release.docstatus) == 0:
		release.submit()
	return {
		"name": release.name,
		"booked": cint(release.booked_count),
		"inbound_entry": inbound_entry,
	}


@frappe.whitelist()
def get_out_options(container=None, inbound_entry=None):
	container = (container or "").strip()
	inbound_entry = (inbound_entry or "").strip()
	if not container:
		frappe.throw(_("Container is required."))
	inbound = frappe.get_doc("Inbound Entry", inbound_entry) if inbound_entry else None
	if inbound:
		inbound.check_permission("read")
	line = (inbound.line or "").strip() if inbound else ""
	eir = None
	if inbound_entry and frappe.db.has_column("EIR", "inbound_entry"):
		eir = frappe.db.get_value(
			"EIR",
			{
				"docstatus": 1,
				"gate_pass_type": "IN",
				"inbound_entry": inbound_entry,
				"container_number": container,
			},
			["name", "container_type", "yard", "customer", "gate_in_time"],
			as_dict=True,
			order_by="gate_in_time desc",
		)
	size = ((eir.container_type if eir else "") or "").strip()
	if not size and inbound:
		size = (
			frappe.db.get_value(
				"Inbound Container",
				{"parent": inbound_entry, "parenttype": "Inbound Entry", "container_number": container},
				"size",
			)
			or ""
		).strip()
	yard = (
		(eir.yard if eir else "") or frappe.db.get_value("Serial No", container, "warehouse") or ""
	).strip()
	customer = ((eir.customer if eir else "") or "").strip()
	if not customer and inbound and (inbound.project or "").strip():
		customer = (frappe.db.get_value("Project", inbound.project, "customer") or "").strip()
	options = []
	for row in _release_balances(line=line).get((line, size), []):
		options.append(
			{
				"name": row.name,
				"release_order_no": row.release_order_no or row.name,
				"destination": row.destination or "",
				"balance": cint(row.balance_qty),
				"fta": _fmt_date(row.fta),
			}
		)
	suggested = options[0]["name"] if options else ""
	destination = ""
	if options:
		raw_destination = (options[0]["destination"] or "").strip()
		if raw_destination and raw_destination != yard:
			destination = raw_destination
	return {
		"container_number": container,
		"container_type": size,
		"yard": yard,
		"customer": customer,
		"inbound_entry": inbound_entry,
		"eir": eir.name if eir else "",
		"release_order": suggested,
		"destination": destination,
		"release_orders": options,
	}


@frappe.whitelist()
def submit_out_from_controller(
	container=None,
	inbound_entry=None,
	release_order=None,
	yard=None,
	destination=None,
	gate_out_time=None,
	transporter=None,
	vehicle=None,
	driver=None,
):
	container = (container or "").strip()
	inbound_entry = (inbound_entry or "").strip()
	release_order = (release_order or "").strip()
	yard = (yard or "").strip()
	destination = (destination or "").strip()
	if not container:
		frappe.throw(_("Container is required."))
	if not release_order:
		frappe.throw(_("Release Order is required."))
	options = get_out_options(container=container, inbound_entry=inbound_entry)
	if not yard:
		yard = (options.get("yard") or "").strip()
	if destination and destination == yard:
		destination = ""
	payload = {
		"doctype": "EIR",
		"gate_pass_type": "OUT",
		"container_number": container,
		"container_type": options.get("container_type"),
		"yard": yard,
		"customer": options.get("customer"),
		"release_order": release_order,
		"gate_out_time": gate_out_time or now_datetime(),
		"transporter": (transporter or "").strip() or None,
		"vehicle": (vehicle or "").strip() or None,
		"driver": (driver or "").strip() or None,
	}
	if destination:
		payload["destination"] = destination
	if inbound_entry and frappe.db.has_column("EIR", "inbound_entry"):
		payload["inbound_entry"] = inbound_entry
	eir = frappe.get_doc(payload)
	eir.flags.ignore_permissions = True
	eir.flags.mute_eir_messages = True
	eir.insert()
	eir.submit()
	return {"name": eir.name}


def _xlsx_rows(rows):
	data = [
		[
			_("Stage"),
			_("Container"),
			_("Inbound"),
			_("Line"),
			_("Yard"),
			_("When"),
			_("Size"),
			_("Detail"),
			_("Vessel"),
			_("Voyage"),
			_("EIR"),
			_("Repair"),
			_("Release Order"),
		]
	]
	for row in rows:
		when = " ".join(part for part in (cstr(row.get("when_label")), cstr(row.get("when_fmt"))) if part)
		data.append(
			[
				cstr(row.get("status_label")),
				cstr(row.get("job")),
				cstr(row.get("ref")),
				cstr(row.get("party")),
				cstr(row.get("yard")),
				when,
				cstr(row.get("detail")),
				cstr(row.get("detail_extra")),
				cstr(row.get("vessel")),
				cstr(row.get("voyage")),
				cstr(row.get("eir")),
				cstr(row.get("repair")),
				cstr(row.get("release_order")),
			]
		)
	return data


@frappe.whitelist()
def export_eir_ops_excel(line=None, yard=None, search_term=None, kind="all"):
	rows = [_public_row(row) for row in _collect_rows(line=line, yard=yard, search_term=search_term)]
	kind = cstr(kind).strip() or "all"
	if kind in ("need_in", "repair", "need_release", "need_out"):
		rows = [row for row in rows if row.get("kind") == kind]
	if not rows:
		frappe.throw(_("No data available to export."))
	content = _make_manager_xlsx(
		_xlsx_rows(rows),
		column_widths=[14, 16, 16, 18, 16, 22, 10, 18, 16, 12, 14, 16, 16],
		report_title=_("EIR Controller"),
		period_label="",
	).getvalue()
	provide_binary_file(_("EIR Controller"), "xlsx", content)
