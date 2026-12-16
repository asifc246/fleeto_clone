import frappe
from frappe.utils import add_months, cint, flt, today


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.get("from_date"):
		filters.from_date = add_months(today(), -1)
	if not filters.get("to_date"):
		filters.to_date = today()
	rows = get_rows(filters)
	shown, message = page_rows(rows, filters)
	return get_columns(), shown, message, build_chart(rows), build_summary(rows)


def get_columns():
	return [
		{"fieldname": "container_number", "label": "Container Number", "fieldtype": "Data", "width": 150},
		{"fieldname": "eir", "label": "EIR No.", "fieldtype": "Link", "options": "EIR", "width": 140},
		{"fieldname": "repair", "label": "Repair No.", "fieldtype": "Link", "options": "Container Repair", "width": 140},
		{"fieldname": "damage_no", "label": "Damage No.", "fieldtype": "Int", "width": 100},
		{"fieldname": "location", "label": "Location", "fieldtype": "Data", "width": 130},
		{"fieldname": "damage_type", "label": "Damage Type", "fieldtype": "Data", "width": 130},
		{"fieldname": "photo", "label": "Photo", "fieldtype": "Data", "width": 80},
		{"fieldname": "notes", "label": "Notes", "fieldtype": "Data", "width": 180},
		{"fieldname": "hours", "label": "Hours", "fieldtype": "Float", "width": 90},
		{"fieldname": "labour_cost", "label": "Labour Cost", "fieldtype": "Currency", "width": 120},
		{"fieldname": "material_cost", "label": "Material Cost", "fieldtype": "Currency", "width": 130},
		{"fieldname": "part_item", "label": "Part Item", "fieldtype": "Data", "width": 160},
		{"fieldname": "part_qty", "label": "Part Qty", "fieldtype": "Float", "width": 100},
		{"fieldname": "uom", "label": "UOM", "fieldtype": "Data", "width": 80},
		{"fieldname": "part_rate", "label": "Part Rate", "fieldtype": "Currency", "width": 110},
		{"fieldname": "part_amount", "label": "Part Amount", "fieldtype": "Currency", "width": 120},
		{"fieldname": "line_cost", "label": "Line Cost", "fieldtype": "Currency", "width": 120},
	]


def get_rows(filters):
	clauses = [
		"e.docstatus = 1",
		"e.gate_pass_type = 'IN'",
		"ed.parenttype = 'EIR'",
		"""(
			(ie.name IS NOT NULL AND ie.docstatus < 2 AND ie.posting_date BETWEEN %(from_date)s AND %(to_date)s)
			OR (
				IFNULL(e.inbound_entry, '') = ''
				AND DATE(e.gate_in_time) BETWEEN %(from_date)s AND %(to_date)s
			)
		)""",
	]
	params = {"from_date": filters.from_date, "to_date": filters.to_date}
	if filters.get("project"):
		clauses.append("(ie.project = %(project)s OR (ie.name IS NULL AND e.project = %(project)s))")
		params["project"] = filters.project
	if filters.get("line"):
		clauses.append("ie.line = %(line)s")
		params["line"] = filters.line
	if filters.get("container_number"):
		clauses.append("e.container_number = %(container_number)s")
		params["container_number"] = filters.container_number
	if filters.get("yard"):
		clauses.append("e.yard = %(yard)s")
		params["yard"] = filters.yard
	if filters.get("damage_type"):
		clauses.append("ed.damage_type = %(damage_type)s")
		params["damage_type"] = filters.damage_type
	if filters.get("location"):
		clauses.append("ed.location = %(location)s")
		params["location"] = filters.location
	raw = frappe.db.sql(
		f"""
		SELECT
			e.container_number,
			e.name AS eir,
			cr.name AS repair,
			ed.name AS damage_name,
			ed.idx AS damage_no,
			ed.location,
			ed.damage_type,
			CASE WHEN IFNULL(ed.photo, '') = '' THEN '' ELSE 'Yes' END AS photo,
			ed.notes
		FROM `tabEIR Damage Detail` ed
		INNER JOIN `tabEIR` e ON e.name = ed.parent
		LEFT JOIN `tabInbound Entry` ie ON ie.name = e.inbound_entry
		LEFT JOIN `tabContainer Repair` cr
			ON cr.docstatus < 2
			AND cr.name = (
				SELECT c2.name
				FROM `tabContainer Repair` c2
				WHERE c2.docstatus < 2
					AND (
						c2.name = NULLIF(e.container_repair, '')
						OR c2.eir = e.name
					)
				ORDER BY CASE WHEN c2.name = NULLIF(e.container_repair, '') THEN 0 ELSE 1 END,
					c2.repair_date DESC, c2.name DESC
				LIMIT 1
			)
		WHERE {" AND ".join(clauses)}
		ORDER BY e.gate_in_time, e.name, ed.idx
		""",
		params,
		as_dict=1,
	)
	rows = [
		{
			"container_number": row.container_number,
			"eir": row.eir,
			"repair": row.repair,
			"damage_name": row.damage_name,
			"damage_no": row.damage_no,
			"location": row.location,
			"damage_type": row.damage_type,
			"photo": row.photo,
			"notes": row.notes,
			"hours": None,
			"labour_cost": None,
			"material_cost": None,
			"part_item": None,
			"part_qty": None,
			"uom": None,
			"part_rate": None,
			"part_amount": None,
			"line_cost": None,
		}
		for row in raw
	]
	attach_repair_costs(rows)
	for row in rows:
		row.pop("damage_name", None)
	return rows


def attach_repair_costs(rows):
	repairs = [name for name in dict.fromkeys(row["repair"] for row in rows) if name]
	if not repairs:
		return
	items = frappe.db.sql(
		"""
		SELECT parent, idx, eir_damage_detail, location, damage_type, hours, labour_cost, material_cost
		FROM `tabContainer Repair Item`
		WHERE parenttype = 'Container Repair' AND parent IN %(names)s
		ORDER BY idx
		""",
		{"names": repairs},
		as_dict=1,
	)
	parts = frappe.db.sql(
		"""
		SELECT parent, repair_item_idx, item_code, qty, uom, rate, amount
		FROM `tabContainer Repair Part`
		WHERE parenttype = 'Container Repair' AND parent IN %(names)s
		ORDER BY idx
		""",
		{"names": repairs},
		as_dict=1,
	)
	parts_by_item = {}
	for part in parts:
		parts_by_item.setdefault((part.parent, part.repair_item_idx), []).append(part)
	by_link = {}
	unlinked = {}
	for item in items:
		if item.eir_damage_detail:
			by_link.setdefault((item.parent, item.eir_damage_detail), []).append(item)
		else:
			unlinked.setdefault((item.parent, item.location, item.damage_type), []).append(item)
	pending = {}
	for row in rows:
		matched = by_link.get((row["repair"], row["damage_name"]))
		if matched:
			apply_item_costs(row, matched, parts_by_item)
			continue
		pending.setdefault((row["repair"], row["location"], row["damage_type"]), []).append(row)
	for key, group in pending.items():
		pool = unlinked.get(key) or []
		if not pool or not key[0]:
			continue
		if len(group) == 1:
			apply_item_costs(group[0], pool, parts_by_item)
			continue
		for index, row in enumerate(group):
			if index >= len(pool):
				break
			chunk = pool[index:] if index == len(group) - 1 else [pool[index]]
			apply_item_costs(row, chunk, parts_by_item)


def apply_item_costs(row, items, parts_by_item):
	if not items:
		return
	hours = 0
	labour = 0
	material = 0
	part_items = []
	qty = 0
	uoms = []
	rates = []
	amount = 0
	has_part = False
	for item in items:
		hours += flt(item.hours)
		labour += flt(item.labour_cost)
		material += flt(item.material_cost)
		for part in parts_by_item.get((item.parent, item.idx), []):
			has_part = True
			if part.item_code:
				part_items.append(part.item_code)
			qty += flt(part.qty)
			if part.uom and part.uom not in uoms:
				uoms.append(part.uom)
			rates.append(flt(part.rate))
			amount += flt(part.amount)
	row["hours"] = hours
	row["labour_cost"] = labour
	row["material_cost"] = material
	row["part_item"] = ", ".join(part_items) or None
	row["part_qty"] = qty if has_part else None
	row["uom"] = uoms[0] if len(uoms) == 1 else None
	row["part_rate"] = rates[0] if len(rates) == 1 else None
	row["part_amount"] = amount if has_part else None
	row["line_cost"] = labour + material + (amount if has_part else 0)


def build_summary(rows):
	hours = 0
	labour = 0
	material = 0
	parts = 0
	cost = 0
	photos = 0
	for row in rows:
		hours += flt(row["hours"])
		labour += flt(row["labour_cost"])
		material += flt(row["material_cost"])
		parts += flt(row["part_amount"])
		cost += flt(row["line_cost"])
		if row["photo"] == "Yes":
			photos += 1
	coverage = round(photos * 100 / len(rows), 1) if rows else 0
	return [
		{"label": "Damage Lines", "value": len(rows), "datatype": "Int", "indicator": "Blue"},
		{"label": "Hours", "value": round(hours, 2), "datatype": "Float", "indicator": "Blue"},
		{"label": "Labour", "value": labour, "datatype": "Currency", "indicator": "Orange"},
		{"label": "Material", "value": material, "datatype": "Currency", "indicator": "Orange"},
		{"label": "Parts", "value": parts, "datatype": "Currency", "indicator": "Orange"},
		{"label": "Line Cost", "value": cost, "datatype": "Currency", "indicator": "Red"},
		{"label": "With Photo", "value": photos, "datatype": "Int", "indicator": "Green"},
		{"label": "Photo Coverage", "value": coverage, "datatype": "Percent", "indicator": "Green"},
	]


def build_chart(rows):
	counts = {}
	for row in rows:
		key = row["damage_type"] or "Unspecified"
		counts[key] = counts.get(key, 0) + 1
	ranked = sorted(counts.items(), key=lambda item: item[1], reverse=True)[:12]
	return {
		"data": {
			"labels": [item[0] for item in ranked],
			"datasets": [{"name": "Lines", "values": [item[1] for item in ranked]}],
		},
		"type": "bar",
		"colors": ["#be123c"],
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


@frappe.whitelist()
def export_damage_lines(filters=None):
	from fleeto.fleeto.report.mnr_damage_lines.mnr_damage_lines_export import export_workbook

	export_workbook(filters)
