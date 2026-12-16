import frappe
from frappe.utils import add_months, cint, date_diff, flt, getdate, today

STAGES = (
	"Expected",
	"Awaiting Repair",
	"Under Repair",
	"Ready for OUT",
	"Gated Out",
)
STAGE_RANK = {stage: index for index, stage in enumerate(STAGES)}
OPEN_REPAIR = {"Open", "In Progress"}
DONE_REPAIR = {"Completed", "Invoiced"}
ACTIVE_STAGES = {"Awaiting Repair", "Under Repair", "Ready for OUT"}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	prepare_filters(filters)
	rows = get_rows(filters)
	shown, message = page_rows(rows, filters)
	return get_columns(), shown, message, build_chart(rows), build_summary(rows, filters)


def prepare_filters(filters):
	if not filters.get("from_date"):
		filters.from_date = add_months(today(), -1)
	if not filters.get("to_date"):
		filters.to_date = today()
	if not filters.get("as_of"):
		filters.as_of = today()
	filters.as_of_date = getdate(filters.as_of)
	filters.max_dwell = int_filter(filters, "max_dwell", 5)
	filters.free_days = int_filter(filters, "free_days", 0)
	filters.ready_alert_days = int_filter(filters, "ready_alert_days", 3)
	filters.storage_rate_20 = rate_filter(filters, "storage_rate_20", 10)
	filters.storage_rate_40 = rate_filter(filters, "storage_rate_40", 20)
	filters.lolo_rate_20 = rate_filter(filters, "lolo_rate_20", 75)
	filters.lolo_rate_40 = rate_filter(filters, "lolo_rate_40", 125)


def int_filter(filters, key, default):
	value = filters.get(key)
	if value in (None, ""):
		return default
	return cint(value)


def rate_filter(filters, key, default):
	value = filters.get(key)
	if value in (None, ""):
		return default
	return flt(value)


def get_columns():
	link = "Link"
	return [
		col("container_number", "Container Number", "Data", 150),
		col("current_stage", "Current Stage", "Data", 150),
		col("current_condition", "Current Condition", "Data", 140),
		col("ready_since", "Ready to Move Out Since", "Date", 160),
		col("days_ready", "Days Ready to Move Out", "Int", 160),
		col("inbound", "Inbound No.", link, 140, "Inbound Entry"),
		col("posting_date", "Posting Date", "Date", 110),
		col("project", "Project", link, 140, "Project"),
		col("line", "Shipping Line", link, 140, "Project Shipping Line"),
		col("agent", "Agent", link, 140, "Customer"),
		col("vessel_name", "Vessel Name", link, 140, "Project Vessel"),
		col("voyage", "Voyage", "Data", 110),
		col("eta", "E.T.A", "Date", 110),
		col("inbound_status", "Inbound Status", "Data", 130),
		col("size", "Container Type", "Data", 120),
		col("container_type_code", "Type", link, 120, "Container Type"),
		col("height", "Height", "Data", 90),
		col("container_status", "Container Status", "Data", 130),
		col("in_eir", "IN EIR No.", link, 140, "EIR"),
		col("gate_in", "Gate In Date", "Date", 120),
		col("yard", "From (Yard)", link, 140, "Warehouse"),
		col("condition_at_in", "Condition at IN", "Data", 130),
		col("grade", "Grade", link, 110, "Container Grade"),
		col("inspected_by", "Inspected By", link, 140, "User"),
		col("transporter", "Transporter", link, 140, "Supplier"),
		col("vehicle", "Vehicle", link, 120, "Vehicle"),
		col("driver_name", "Driver Name", "Data", 140),
		col("damage_lines", "Damage Lines", "Int", 110),
		col("repair", "Repair No.", link, 140, "Container Repair"),
		col("mr_status", "M&R Status", "Data", 120),
		col("repair_date", "Repair Date", "Date", 110),
		col("shop_code", "Shop Code", "Data", 110),
		col("damage_cause_type", "Damage Cause Type", "Data", 150),
		col("ordinary_hours", "Ordinary Hours", "Float", 120),
		col("labour_cost", "Labour Cost", "Currency", 120),
		col("material_cost", "Material Cost", "Currency", 120),
		col("part_cost", "Part Cost", "Currency", 120),
		col("total_repair_cost", "Total Repair Cost", "Currency", 140),
		col("out_eir", "OUT EIR No.", link, 140, "EIR"),
		col("gate_out", "Gate Out Date", "Date", 120),
		col("destination", "To", link, 140, "Warehouse"),
		col("release_order", "Release Order", link, 140, "Release Order"),
		col("arrival_variance", "Arrival Variance (days)", "Int", 160),
		col("late_arrival", "Late Arrival?", "Data", 110),
		col("days_late", "Days Late", "Int", 100),
		col("days_in_terminal", "Days in Terminal", "Int", 130),
		col("free_days", "Free Days", "Int", 100),
		col("chargeable_days", "Chargeable Storage Days", "Int", 170),
		col("storage_rate", "Storage Rate/Day", "Currency", 130),
		col("storage_charge", "Storage Charge", "Currency", 130),
		col("lolo_moves", "LOLO Moves", "Int", 110),
		col("lolo_rate", "LOLO Rate", "Currency", 110),
		col("lolo_charge", "LOLO Charge", "Currency", 120),
		col("terminal_charges", "Total Terminal Charges", "Currency", 160),
		col("stay_tariff", "Stay Tariff", "Data", 160),
		col("repair_tat", "Repair TAT", "Int", 110),
		col("over_dwell", "Over Dwell?", "Data", 110),
		col("gate_in_to_repair", "Gate-in to Repair Order", "Int", 170),
		col("repair_to_out", "Repair Done to OUT", "Int", 150),
		col("cycle_time", "Cycle Time", "Int", 110),
		col("days_in_stage", "Days in Current Stage", "Int", 160),
		col("stage_age_bucket", "Stage Age Bucket", "Data", 130),
		col("open_repair_age", "Open Repair Age", "Int", 140),
		col("same_day_gate_out", "Same-day Gate-out?", "Data", 150),
		col("data_quality_flag", "Data-quality Flag", "Data", 220),
	]


def col(fieldname, label, fieldtype, width, options=None):
	column = {
		"fieldname": fieldname,
		"label": label,
		"fieldtype": fieldtype,
		"width": width,
	}
	if options:
		column["options"] = options
	return column


def get_rows(filters):
	inbounds = fetch_inbounds(filters)
	if not inbounds:
		return []
	inbound_names = unique(row.inbound for row in inbounds)
	container_numbers = unique(row.container_number for row in inbounds)
	ins = fetch_gate("IN", inbound_names, container_numbers)
	outs = fetch_gate("OUT", [], container_numbers)
	ins_by_pair = index_latest(
		ins,
		lambda row: (row.inbound_entry or "", row.container_number or ""),
		lambda row: str(row.gate_in_time or ""),
	)
	loose_ins = {}
	for row in ins:
		if row.inbound_entry or not row.container_number:
			continue
		current = loose_ins.get(row.container_number)
		if current is None or str(row.gate_in_time or "") >= str(current.gate_in_time or ""):
			loose_ins[row.container_number] = row
	repairs = fetch_repairs(
		unique(row.name for row in ins),
		unique(row.container_repair for row in ins),
	)
	repairs_by_name = {row.name: row for row in repairs}
	repairs_by_eir = {}
	for repair in sorted(repairs, key=lambda row: (str(row.repair_date or ""), row.name), reverse=True):
		if repair.eir and repair.eir not in repairs_by_eir:
			repairs_by_eir[repair.eir] = repair
	damage = fetch_damage(unique(row.name for row in ins))
	built = []
	for inbound in inbounds:
		in_eir = None
		if inbound.container_number:
			in_eir = ins_by_pair.get((inbound.inbound, inbound.container_number)) or loose_ins.get(
				inbound.container_number
			)
		repair = None
		if in_eir:
			repair = repairs_by_name.get(in_eir.container_repair) or repairs_by_eir.get(in_eir.name)
		out_eir = pick_out(outs, inbound, in_eir)
		if filters.get("yard") and (not in_eir or in_eir.yard != filters.yard):
			continue
		row = build_row(inbound, in_eir, repair, out_eir, damage, filters)
		if filters.get("stage") and row["current_stage"] != filters.stage:
			continue
		built.append(row)
	built.sort(key=lambda row: (STAGE_RANK.get(row["current_stage"], 9), row["container_number"] or "", row["inbound"] or ""))
	return built


def fetch_inbounds(filters):
	clauses = [
		"ic.parenttype = 'Inbound Entry'",
		"ie.docstatus < 2",
		"IFNULL(ic.status, '') NOT IN ('Removed', 'Cancelled', 'Expired')",
		"ie.posting_date BETWEEN %(from_date)s AND %(to_date)s",
	]
	params = {"from_date": filters.from_date, "to_date": filters.to_date}
	if filters.get("project"):
		clauses.append("ie.project = %(project)s")
		params["project"] = filters.project
	if filters.get("line"):
		clauses.append("ie.line = %(line)s")
		params["line"] = filters.line
	if filters.get("container_number"):
		clauses.append("ic.container_number = %(container_number)s")
		params["container_number"] = filters.container_number
	return frappe.db.sql(
		f"""
		SELECT
			ic.name AS row_name,
			ic.container_number,
			ic.size,
			ic.type AS container_type_code,
			ic.height,
			ic.status AS container_status,
			ie.name AS inbound,
			ie.posting_date,
			ie.project,
			ie.line,
			ie.agent,
			ie.vessel_name,
			ie.voyage,
			ie.eta,
			ie.docstatus,
			ie.received_count,
			ie.remaining_count
		FROM `tabInbound Container` ic
		INNER JOIN `tabInbound Entry` ie ON ie.name = ic.parent
		WHERE {" AND ".join(clauses)}
		ORDER BY ie.posting_date, ie.name, ic.idx
		""",
		params,
		as_dict=1,
	)


def fetch_gate(pass_type, inbounds, containers):
	ors = []
	params = {"pass_type": pass_type}
	if inbounds:
		ors.append("inbound_entry IN %(inbounds)s")
		params["inbounds"] = inbounds
	if containers:
		ors.append("container_number IN %(containers)s")
		params["containers"] = containers
	if not ors:
		return []
	return frappe.db.sql(
		f"""
		SELECT {gate_columns(pass_type)}
		FROM `tabEIR`
		WHERE docstatus = 1
			AND gate_pass_type = %(pass_type)s
			AND ({" OR ".join(ors)})
		""",
		params,
		as_dict=1,
	)


def gate_columns(pass_type):
	columns = [
		"name",
		"container_number",
		"inbound_entry",
		"container_repair",
		"container_type",
		"gate_in_time",
		"gate_out_time",
		"yard",
		"destination",
		"`condition`",
		"grade",
		"inspected_by",
		"transporter",
		"vehicle",
		"driver_name",
		"release_order",
	]
	if pass_type != "OUT":
		return ", ".join(columns)
	meta = frappe.get_meta("EIR")
	for field, alias in (
		("stay_charge_total", "stay_charge_total"),
		("lolo_charge", "out_lolo_charge"),
		("stay_tariff", "stay_tariff"),
	):
		if meta.has_field(field):
			columns.append(field if field == alias else f"{field} AS {alias}")
		else:
			columns.append(f"NULL AS {alias}")
	return ", ".join(columns)


def fetch_repairs(eir_names, repair_names):
	found = {}
	fields = """
		name, eir, mr_status, repair_date, shop_code, damage_cause_type,
		ordinary_hours, labour_cost, material_cost, part_cost, total_cost
	"""
	if repair_names:
		for row in frappe.db.sql(
			f"""
			SELECT {fields}
			FROM `tabContainer Repair`
			WHERE docstatus < 2 AND name IN %(names)s
			""",
			{"names": repair_names},
			as_dict=1,
		):
			found[row.name] = row
	if eir_names:
		for row in frappe.db.sql(
			f"""
			SELECT {fields}
			FROM `tabContainer Repair`
			WHERE docstatus < 2 AND eir IN %(names)s
			""",
			{"names": eir_names},
			as_dict=1,
		):
			found[row.name] = row
	return list(found.values())


def fetch_damage(eir_names):
	if not eir_names:
		return {}
	rows = frappe.db.sql(
		"""
		SELECT parent,
			COUNT(*) AS `lines`,
			SUM(CASE WHEN IFNULL(photo, '') != '' THEN 1 ELSE 0 END) AS photos
		FROM `tabEIR Damage Detail`
		WHERE parenttype = 'EIR' AND parent IN %(names)s
		GROUP BY parent
		""",
		{"names": eir_names},
		as_dict=1,
	)
	return {row.parent: row for row in rows}


def index_latest(rows, key_fn, when_fn):
	chosen = {}
	for row in rows:
		key = key_fn(row)
		if not key or not key[1]:
			continue
		current = chosen.get(key)
		if current is None or when_fn(row) >= when_fn(current):
			chosen[key] = row
	return chosen


def pick_out(outs, inbound, in_eir):
	if not in_eir or not inbound.container_number:
		return None
	gate_in = as_date(in_eir.gate_in_time)
	pool = []
	for out in outs:
		if out.container_number != inbound.container_number:
			continue
		if out.inbound_entry and out.inbound_entry != inbound.inbound:
			continue
		gate_out = as_date(out.gate_out_time)
		if gate_in and gate_out and gate_out < gate_in:
			continue
		pool.append(out)
	if not pool:
		return None
	same = [out for out in pool if out.inbound_entry == inbound.inbound]
	chosen = same or pool
	chosen.sort(key=lambda out: str(out.gate_out_time or ""))
	return chosen[-1]


def build_row(inbound, in_eir, repair, out_eir, damage, filters):
	repair = repair or frappe._dict()
	in_eir = in_eir or frappe._dict()
	out_eir = out_eir or frappe._dict()
	status = repair.mr_status or ""
	condition = in_eir.condition or ""
	gate_in = as_date(in_eir.gate_in_time)
	gate_out = as_date(out_eir.gate_out_time)
	repair_date = as_date(repair.repair_date)
	stage = current_stage(in_eir.name, out_eir.name, condition, status)
	current = current_condition(stage, condition, status)
	ready = ready_since(stage, status, repair_date, gate_in)
	days_ready = ready_days(stage, ready, gate_out, filters.as_of_date)
	days_stage = days_in_stage(stage, gate_in, repair_date, ready, filters.as_of_date)
	days_terminal = span(gate_in, gate_out or filters.as_of_date) if gate_in else None
	variance = span(inbound.eta, gate_in)
	late = variance is not None and variance > 0
	charges = terminal_charges(inbound.size, gate_in, gate_out, days_terminal, out_eir, filters)
	damage_row = damage.get(in_eir.name) if in_eir.name else None
	flags = quality_flags(stage, condition, status, in_eir, repair.name, days_stage)
	tat = span(gate_in, repair_date) if status in DONE_REPAIR else None
	return {
		"container_number": inbound.container_number,
		"current_stage": stage,
		"current_condition": current,
		"ready_since": ready,
		"days_ready": days_ready,
		"inbound": inbound.inbound,
		"posting_date": inbound.posting_date,
		"project": inbound.project,
		"line": inbound.line,
		"agent": inbound.agent,
		"vessel_name": inbound.vessel_name,
		"voyage": inbound.voyage,
		"eta": inbound.eta,
		"inbound_status": inbound_status(inbound),
		"size": inbound.size,
		"container_type_code": inbound.container_type_code,
		"height": inbound.height,
		"container_status": inbound.container_status,
		"in_eir": in_eir.name,
		"gate_in": gate_in,
		"yard": in_eir.yard,
		"condition_at_in": condition,
		"grade": in_eir.grade,
		"inspected_by": in_eir.inspected_by,
		"transporter": in_eir.transporter,
		"vehicle": in_eir.vehicle,
		"driver_name": in_eir.driver_name,
		"damage_lines": cint(damage_row.lines) if damage_row else (0 if in_eir.name else None),
		"repair": repair.name,
		"mr_status": status,
		"repair_date": repair_date,
		"shop_code": repair.shop_code,
		"damage_cause_type": repair.damage_cause_type,
		"ordinary_hours": flt(repair.ordinary_hours) if repair.name else None,
		"labour_cost": flt(repair.labour_cost) if repair.name else None,
		"material_cost": flt(repair.material_cost) if repair.name else None,
		"part_cost": flt(repair.part_cost) if repair.name else None,
		"total_repair_cost": flt(repair.total_cost) if repair.name else None,
		"out_eir": out_eir.name,
		"gate_out": gate_out,
		"destination": out_eir.destination,
		"release_order": out_eir.release_order,
		"arrival_variance": variance,
		"late_arrival": "Yes" if late else "",
		"days_late": variance if late else None,
		"days_in_terminal": days_terminal,
		"free_days": charges["free_days"],
		"chargeable_days": charges["chargeable_days"],
		"storage_rate": charges["storage_rate"],
		"storage_charge": charges["storage_charge"],
		"lolo_moves": charges["lolo_moves"],
		"lolo_rate": charges["lolo_rate"],
		"lolo_charge": charges["lolo_charge"],
		"terminal_charges": charges["terminal_charges"],
		"stay_tariff": charges["stay_tariff"],
		"repair_tat": tat,
		"over_dwell": "Yes" if days_terminal is not None and days_terminal > filters.max_dwell else "",
		"gate_in_to_repair": span(gate_in, repair_date) if repair.name else None,
		"repair_to_out": span(repair_date, gate_out) if status in DONE_REPAIR else None,
		"cycle_time": span(gate_in, gate_out),
		"days_in_stage": days_stage,
		"stage_age_bucket": age_bucket(stage, days_stage),
		"open_repair_age": span(repair_date or gate_in, filters.as_of_date) if status in OPEN_REPAIR else None,
		"same_day_gate_out": "Yes" if gate_in and gate_out and span(gate_in, gate_out) == 0 else "",
		"data_quality_flag": ", ".join(flags),
	}


def current_stage(in_name, out_name, condition, status):
	if not in_name:
		return "Expected"
	if out_name:
		return "Gated Out"
	if status in OPEN_REPAIR:
		return "Under Repair"
	if condition == "Damaged" and status not in DONE_REPAIR:
		return "Awaiting Repair"
	return "Ready for OUT"


def current_condition(stage, condition, status):
	if stage == "Expected":
		return ""
	if status in DONE_REPAIR:
		return "Sound"
	if stage == "Gated Out" and condition != "Damaged":
		return "Sound"
	return condition


def ready_since(stage, status, repair_date, gate_in):
	if stage not in ("Ready for OUT", "Gated Out"):
		return None
	if status in DONE_REPAIR and repair_date:
		return repair_date
	return gate_in


def ready_days(stage, ready, gate_out, as_of):
	if not ready:
		return None
	if stage == "Ready for OUT":
		return span(ready, as_of)
	if stage == "Gated Out" and gate_out:
		return span(ready, gate_out)
	return None


def days_in_stage(stage, gate_in, repair_date, ready, as_of):
	if stage in ("Expected", "Gated Out"):
		return 0
	if stage == "Awaiting Repair":
		return span(gate_in, as_of) or 0
	if stage == "Under Repair":
		return span(repair_date or gate_in, as_of) or 0
	if stage == "Ready for OUT":
		return span(ready, as_of) or 0
	return 0


def age_bucket(stage, days):
	if stage not in ACTIVE_STAGES or days is None:
		return ""
	if days <= 1:
		return "0-1"
	if days <= 3:
		return "2-3"
	if days <= 7:
		return "4-7"
	return ">7"


def quality_flags(stage, condition, status, in_eir, repair_name, days_stage):
	flags = []
	if stage == "Awaiting Repair" and not repair_name and cint(days_stage) >= 1:
		flags.append("No repair order >24h")
	if stage == "Gated Out" and condition == "Damaged" and status not in DONE_REPAIR:
		flags.append("Out while damaged")
	if in_eir.name and not in_eir.grade:
		flags.append("Missing grade")
	return flags


def terminal_charges(size, gate_in, gate_out, days_terminal, out_eir, filters):
	moves = (1 if gate_in else 0) + (1 if gate_out else 0)
	is_20 = (size or "").strip().upper().startswith("20")
	if out_eir.name:
		storage = flt(out_eir.stay_charge_total)
		lolo = flt(out_eir.out_lolo_charge)
		return {
			"free_days": None,
			"chargeable_days": None,
			"storage_rate": None,
			"storage_charge": storage,
			"lolo_moves": moves,
			"lolo_rate": None,
			"lolo_charge": lolo,
			"terminal_charges": storage + lolo,
			"stay_tariff": out_eir.stay_tariff or "",
		}
	storage_rate = filters.storage_rate_20 if is_20 else filters.storage_rate_40
	lolo_rate = filters.lolo_rate_20 if is_20 else filters.lolo_rate_40
	chargeable = None
	storage = 0
	if days_terminal is not None:
		chargeable = max(days_terminal - filters.free_days, 0)
		storage = flt(chargeable) * storage_rate
	lolo = moves * lolo_rate
	return {
		"free_days": filters.free_days if gate_in else None,
		"chargeable_days": chargeable,
		"storage_rate": storage_rate if gate_in else None,
		"storage_charge": storage if gate_in else 0,
		"lolo_moves": moves,
		"lolo_rate": lolo_rate if moves else None,
		"lolo_charge": lolo,
		"terminal_charges": (storage if gate_in else 0) + lolo,
		"stay_tariff": "",
	}


def inbound_status(inbound):
	if cint(inbound.docstatus) == 2:
		return "Cancelled"
	received = cint(inbound.received_count)
	remaining = cint(inbound.remaining_count)
	if remaining <= 0 and received > 0:
		return "Fully Received"
	if remaining > 0 and received > 0:
		return "Partial"
	if cint(inbound.docstatus) == 1:
		return "Expected"
	return "Draft"


def build_summary(rows, filters):
	counts = {stage: 0 for stage in STAGES}
	late = 0
	received = 0
	damaged_at_in = 0
	damaged_now = 0
	completed = 0
	ready_days = []
	repair_tats = []
	terminal_days = []
	ready_too_long = 0
	issues = 0
	terminal_total = 0
	repair_total = 0
	for row in rows:
		counts[row["current_stage"]] = counts.get(row["current_stage"], 0) + 1
		if row["gate_in"]:
			received += 1
		if row["late_arrival"] == "Yes":
			late += 1
		if row["condition_at_in"] == "Damaged":
			damaged_at_in += 1
		if row["current_condition"] == "Damaged":
			damaged_now += 1
		if row["mr_status"] in DONE_REPAIR:
			completed += 1
		if row["current_stage"] == "Ready for OUT" and row["days_ready"] is not None:
			ready_days.append(row["days_ready"])
			if row["days_ready"] > filters.ready_alert_days:
				ready_too_long += 1
		if row["repair_tat"] is not None:
			repair_tats.append(row["repair_tat"])
		if row["days_in_terminal"] is not None:
			terminal_days.append(row["days_in_terminal"])
		if row["data_quality_flag"]:
			issues += 1
		terminal_total += flt(row["terminal_charges"])
		repair_total += flt(row["total_repair_cost"])
	on_time = round((received - late) * 100 / received, 1) if received else 0
	damage_rate = round(damaged_at_in * 100 / received, 1) if received else 0
	alert = filters.ready_alert_days
	return [
		card("Containers", len(rows), "Int", "Blue"),
		card("Expected", counts["Expected"], "Int", "Blue"),
		card("Awaiting Repair", counts["Awaiting Repair"], "Int", "Red"),
		card("Under Repair", counts["Under Repair"], "Int", "Orange"),
		card("Ready to Move Out", counts["Ready for OUT"], "Int", "Green"),
		card("Moved Out", counts["Gated Out"], "Int", "Grey"),
		card("Late Arrivals", late, "Int", "Red" if late else "Green"),
		card("On-time Arrival", on_time, "Percent", "Green"),
		card("Damaged Now", damaged_now, "Int", "Red" if damaged_now else "Green"),
		card("Damage Rate", damage_rate, "Percent", "Orange" if damage_rate else "Green"),
		card("Avg Days to Repair", average(repair_tats), "Float", "Blue"),
		card("Avg Days in Terminal", average(terminal_days), "Float", "Blue"),
		card("In Terminal Now", received - counts["Gated Out"], "Int", "Orange"),
		card("Ready Waiting", len(ready_days), "Int", "Green"),
		card("Avg Days Waiting", average(ready_days), "Float", "Orange"),
		card("Longest Waiting", max(ready_days) if ready_days else 0, "Int", "Red"),
		card(f"Ready Longer Than {alert} Days", ready_too_long, "Int", "Red" if ready_too_long else "Green"),
		card("Repairs Completed", completed, "Int", "Green"),
		card("Data Issues", issues, "Int", "Red" if issues else "Green"),
		card("Terminal Charges", terminal_total, "Currency", "Blue"),
		card("Repair Cost", repair_total, "Currency", "Orange"),
	]


def build_chart(rows):
	counts = {stage: 0 for stage in STAGES}
	for row in rows:
		if row["current_stage"] in counts:
			counts[row["current_stage"]] += 1
	return {
		"data": {
			"labels": list(STAGES),
			"datasets": [{"name": "Containers", "values": [counts[stage] for stage in STAGES]}],
		},
		"type": "bar",
		"colors": ["#475569", "#be123c", "#c2410c", "#0f766e", "#94a3b8"],
	}


def page_rows(rows, filters):
	total = len(rows)
	if cint(filters.get("show_all")):
		limit = 0
	else:
		raw = filters.get("row_limit")
		limit = 100 if raw in (None, "") else cint(raw)
		if limit <= 0:
			limit = 100
	shown = rows if limit == 0 else rows[:limit]
	has_more = 0 if limit == 0 else int(total > len(shown))
	message = (
		f'<span class="mnr-page-meta" data-total="{total}" data-has-more="{has_more}"></span>'
		f"Showing {len(shown)} of {total}"
	)
	return shown, message


def card(label, value, datatype, indicator):
	return {"label": label, "value": value, "datatype": datatype, "indicator": indicator}


def average(values):
	if not values:
		return 0
	return round(sum(values) / len(values), 1)


def span(start, end):
	start = as_date(start)
	end = as_date(end)
	if not start or not end:
		return None
	return date_diff(end, start)


def as_date(value):
	if not value:
		return None
	return getdate(value)


def unique(values):
	return [value for value in dict.fromkeys(values) if value]


@frappe.whitelist()
def export_mnr_workbook(filters=None):
	from fleeto.fleeto.report.mnr_report.mnr_report_export import export_workbook

	export_workbook(filters)
