import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, cstr, date_diff, flt, getdate, today


@frappe.whitelist()
def get_default_parts_warehouse(company=None):
	filters = {
		"disabled": 0,
		"is_group": 0,
		"name": ["like", "%WORKSHOP%"],
	}
	company = (company or "").strip()
	if company:
		filters["company"] = company
	names = frappe.get_all(
		"Warehouse",
		filters=filters,
		pluck="name",
		order_by="name asc",
		limit=1,
	)
	if names:
		return names[0]
	if company:
		return get_default_parts_warehouse(company=None)
	return None


class ContainerRepair(Document):
	def validate(self):
		self._default_parts_warehouse()
		self._validate_items()
		self._validate_parts()
		self._normalize_parts()
		self._recalc_costs()
		self._recalc_days_held()

	def on_update(self):
		_sync_eir_damage_from_repair(self)

	def before_submit(self):
		if (self.mr_status or "").strip() in ("", "Open", "In Progress"):
			self.mr_status = "Completed"
		if not self.repair_date:
			self.repair_date = today()
		if not (self.repaired_by or "").strip():
			self.repaired_by = frappe.session.user
		self._validate_parts_for_submit()
		self._recalc_days_held()

	def on_submit(self):
		self._create_parts_stock_entry()
		self._sync_eir_after_repair()

	def on_cancel(self):
		self._cancel_parts_stock_entry()
		if (self.mr_status or "").strip() == "Completed":
			self.db_set("mr_status", "Open", update_modified=False)

	def _default_parts_warehouse(self):
		if cint(self.docstatus) > 0:
			return
		if (self.parts_warehouse or "").strip():
			return
		workshop = get_default_parts_warehouse()
		if workshop:
			self.parts_warehouse = workshop
		elif (self.yard or "").strip():
			self.parts_warehouse = self.yard

	def _validate_items(self):
		rows = self.get("items") or []
		if not rows:
			frappe.throw(_("Add at least one repair item."))
		for row in rows:
			if not (row.location or "").strip():
				frappe.throw(_("Location is required in row {0}.").format(row.idx))
			if not (row.damage_type or "").strip():
				frappe.throw(_("Damage Type is required in row {0}.").format(row.idx))

	def _validate_parts(self):
		damage_idxs = {cint(row.idx) for row in (self.get("items") or [])}
		parts = self.get("parts") or []
		if parts and not (self.parts_warehouse or "").strip():
			frappe.throw(_("Parts Warehouse is required when Parts are added."))

		for row in parts:
			idx = cint(row.repair_item_idx)
			if idx <= 0:
				frappe.throw(_("Damage No. is required in Parts row {0}.").format(row.idx))
			if idx not in damage_idxs:
				frappe.throw(
					_("Parts row {0}: Damage No. {1} does not match any Repair Items row.").format(
						row.idx, idx
					)
				)
			if not (row.item_code or "").strip():
				frappe.throw(_("Item is required in Parts row {0}.").format(row.idx))
			if flt(row.qty) <= 0:
				frappe.throw(_("Qty must be greater than zero in Parts row {0}.").format(row.idx))
			if not (row.source_warehouse or "").strip():
				row.source_warehouse = (self.parts_warehouse or "").strip()
			if not (row.source_warehouse or "").strip():
				frappe.throw(_("Warehouse is required in Parts row {0}.").format(row.idx))

			is_stock = frappe.db.get_value("Item", row.item_code, "is_stock_item")
			if not cint(is_stock):
				frappe.throw(
					_("Item {0} in Parts row {1} must be a stock item.").format(row.item_code, row.idx)
				)

	def _validate_parts_for_submit(self):
		self._validate_parts()

	def _normalize_parts(self):
		for row in self.get("parts") or []:
			row.qty = flt(row.qty)
			row.rate = flt(row.rate)
			row.amount = flt(row.qty) * flt(row.rate)
			if not (row.uom or "").strip() and (row.item_code or "").strip():
				row.uom = frappe.db.get_value("Item", row.item_code, "stock_uom")
			if not (row.item_name or "").strip() and (row.item_code or "").strip():
				row.item_name = frappe.db.get_value("Item", row.item_code, "item_name")

	def _recalc_costs(self):
		hours = 0.0
		labour = 0.0
		misc_material = 0.0
		for row in self.get("items") or []:
			if not flt(row.labour_cost) and flt(row.hours) and flt(self.ordinary_hours_rate):
				row.labour_cost = flt(row.hours) * flt(self.ordinary_hours_rate)
			hours += flt(row.hours)
			labour += flt(row.labour_cost)
			misc_material += flt(row.material_cost)

		parts_total = 0.0
		for row in self.get("parts") or []:
			row.amount = flt(row.qty) * flt(row.rate)
			parts_total += flt(row.amount)

		self.ordinary_hours = hours
		self.labour_cost = labour
		self.material_cost = misc_material
		self.part_cost = parts_total
		self.total_cost = flt(labour) + flt(misc_material) + flt(parts_total)

	def _recalc_days_held(self):
		if not self.held_from:
			eir = (self.eir or "").strip()
			if eir and frappe.db.exists("EIR", eir):
				gate_in = frappe.db.get_value("EIR", eir, "gate_in_time")
				if gate_in:
					self.held_from = getdate(gate_in)
			if not self.held_from:
				self.held_from = getdate(today())
		end = getdate(self.repair_date) if self.repair_date else getdate(today())
		start = getdate(self.held_from)
		self.days_held = max(0, date_diff(end, start))

	def _sync_eir_after_repair(self):
		eir_name = (self.eir or "").strip()
		if not eir_name or not frappe.db.exists("EIR", eir_name):
			return
		if not frappe.db.has_column("EIR", "container_repair"):
			return
		frappe.db.set_value(
			"EIR",
			eir_name,
			{
				"container_repair": self.name,
				"condition": "Sound",
			},
			update_modified=True,
		)

	def _company(self):
		serial_company = None
		if (self.container_number or "").strip():
			serial_company = frappe.db.get_value("Serial No", self.container_number, "company")
		return serial_company or frappe.defaults.get_user_default("Company")

	def _create_parts_stock_entry(self):
		parts = self.get("parts") or []
		if not parts:
			return
		if (self.stock_entry_ref or "").strip():
			se_status = frappe.db.get_value("Stock Entry", self.stock_entry_ref, "docstatus")
			if cint(se_status) == 1:
				return
			self.db_set("stock_entry_ref", None, update_modified=False)
			self.stock_entry_ref = None

		company = self._company()
		if not company:
			frappe.throw(_("Company is required to issue parts stock."))

		stock_entry = frappe.new_doc("Stock Entry")
		stock_entry.company = company
		stock_entry.stock_entry_type = "Material Issue"
		stock_entry.remarks = _("Container Repair {0} · {1}").format(self.name, self.container_number or "")

		for row in parts:
			warehouse = (row.source_warehouse or self.parts_warehouse or "").strip()
			item_row = stock_entry.append("items", {})
			item_row.item_code = row.item_code
			item_row.qty = flt(row.qty)
			item_row.uom = row.uom or frappe.db.get_value("Item", row.item_code, "stock_uom")
			item_row.s_warehouse = warehouse
			item_row.basic_rate = flt(row.rate)
			item_row.conversion_factor = 1
			item_row.transfer_qty = flt(row.qty)

		stock_entry.flags.ignore_permissions = True
		try:
			stock_entry.insert()
			stock_entry.submit()
		except frappe.ValidationError:
			raise
		except Exception as e:
			frappe.log_error(frappe.get_traceback(), "Container Repair Stock Entry Failed")
			frappe.throw(_("Error creating Stock Entry: {0}").format(cstr(e)))

		self.db_set("stock_entry_ref", stock_entry.name, update_modified=False)
		frappe.msgprint(
			_("Stock Entry <b>{0}</b> created for repair parts.").format(stock_entry.name),
			alert=True,
		)

	def _cancel_parts_stock_entry(self):
		ref = (self.stock_entry_ref or "").strip()
		if not ref or not frappe.db.exists("Stock Entry", ref):
			return
		stock_entry = frappe.get_doc("Stock Entry", ref)
		if cint(stock_entry.docstatus) == 1:
			stock_entry.flags.ignore_permissions = True
			stock_entry.cancel()
			frappe.msgprint(
				_("Associated Stock Entry <b>{0}</b> cancelled.").format(stock_entry.name),
				alert=True,
			)


def _buying_price_list(company=None):
	return frappe.db.get_single_value("Buying Settings", "buying_price_list") or None


def _item_price_rate(item_code, price_list=None, currency=None):
	if not item_code:
		return None

	def _lookup(extra=None):
		filters = {"item_code": item_code, "buying": 1}
		if price_list:
			filters["price_list"] = price_list
		if extra:
			filters.update(extra)
		rows = frappe.get_all(
			"Item Price",
			filters=filters,
			fields=["price_list_rate"],
			order_by="valid_from desc",
			limit=1,
		)
		if rows:
			return flt(rows[0].price_list_rate)
		return None

	if currency:
		rate = _lookup({"currency": currency})
		if rate is not None:
			return rate
	return _lookup()


def _valuation_rate(item_code, warehouse=None):
	if not item_code:
		return None
	if warehouse:
		rate = frappe.db.get_value("Bin", {"item_code": item_code, "warehouse": warehouse}, "valuation_rate")
		if flt(rate):
			return flt(rate)
	rows = frappe.get_all(
		"Bin",
		filters={"item_code": item_code, "valuation_rate": [">", 0]},
		fields=["valuation_rate"],
		order_by="modified desc",
		limit=1,
	)
	return flt(rows[0].valuation_rate) if rows else None


@frappe.whitelist()
def get_repair_part_rate(item_code=None, warehouse=None, currency=None, company=None):
	item_code = (item_code or "").strip()
	if not item_code:
		frappe.throw(_("Item is required."))
	if not frappe.db.exists("Item", item_code):
		frappe.throw(_("Item {0} not found.").format(item_code))

	warehouse = (warehouse or "").strip() or None
	currency = (currency or "").strip() or None
	company = (company or "").strip() or frappe.defaults.get_user_default("Company")
	price_list = _buying_price_list(company)

	rate = _item_price_rate(item_code, price_list=price_list, currency=currency)
	source = "item_price" if rate is not None else None
	if rate is None:
		rate = _valuation_rate(item_code, warehouse)
		source = "valuation_rate" if rate is not None else None
	if rate is None:
		rate = flt(frappe.db.get_value("Item", item_code, "last_purchase_rate"))
		source = "last_purchase_rate" if rate else None

	item = frappe.db.get_value("Item", item_code, ["item_name", "stock_uom", "is_stock_item"], as_dict=True)
	return {
		"item_code": item_code,
		"item_name": item.item_name if item else "",
		"uom": item.stock_uom if item else "",
		"is_stock_item": cint(item.is_stock_item) if item else 0,
		"rate": flt(rate),
		"source": source or "",
	}


def _eir_damage_rows(eir_doc):
	rows = []
	for row in eir_doc.get("damage_details") or []:
		location = (row.location or "").strip()
		damage_type = (row.damage_type or "").strip()
		if not location or not damage_type:
			continue
		rows.append(row)
	return rows


def _repair_damage_items(repair):
	rows = []
	for item in repair.get("items") or []:
		location = (item.location or "").strip()
		damage_type = (item.damage_type or "").strip()
		if not location or not damage_type:
			continue
		rows.append(item)
	return rows


def _stamp_repair_item_links(repair, eir_doc):
	damage_rows = _eir_damage_rows(eir_doc)
	used = set()
	for item in _repair_damage_items(repair):
		src = (item.eir_damage_detail or "").strip()
		if src and any(d.name == src for d in damage_rows):
			used.add(src)
			continue
		matched = None
		for dmg in damage_rows:
			if dmg.name in used:
				continue
			if (item.location or "").strip() != (dmg.location or "").strip():
				continue
			if (item.damage_type or "").strip() != (dmg.damage_type or "").strip():
				continue
			matched = dmg
			break
		if not matched:
			continue
		used.add(matched.name)
		if (item.eir_damage_detail or "").strip() == matched.name:
			continue
		item.eir_damage_detail = matched.name
		if (item.name or "").strip():
			frappe.db.set_value(
				"Container Repair Item",
				item.name,
				"eir_damage_detail",
				matched.name,
				update_modified=False,
			)


def _previous_linked_damage_names(repair):
	before = None
	try:
		before = repair.get_doc_before_save()
	except Exception:
		before = None
	if not before:
		return set()
	names = set()
	for item in before.get("items") or []:
		src = (item.eir_damage_detail or "").strip()
		if src:
			names.add(src)
	return names


def _sync_eir_damage_from_repair(repair):
	if frappe.flags.get("in_container_repair_sync"):
		return
	if cint(repair.docstatus) != 0:
		return
	eir_name = (repair.eir or "").strip()
	if not eir_name or not frappe.db.exists("EIR", eir_name):
		return
	if not frappe.get_meta("EIR").has_field("damage_details"):
		return

	repair_items = _repair_damage_items(repair)
	previously_linked = _previous_linked_damage_names(repair)
	frappe.flags.in_container_repair_sync = True
	try:
		eir_doc = frappe.get_doc("EIR", eir_name)
		existing = {row.name: row for row in (eir_doc.get("damage_details") or []) if row.name}
		keep_names = set()
		changed = False

		for item in repair_items:
			src = (item.eir_damage_detail or "").strip()
			location = (item.location or "").strip()
			damage_type = (item.damage_type or "").strip()
			photo = item.photo
			notes = item.notes
			if src and src in existing and src not in keep_names:
				row = existing[src]
				keep_names.add(src)
				if (
					(row.location or "").strip() != location
					or (row.damage_type or "").strip() != damage_type
					or (row.photo or "") != (photo or "")
					or (row.notes or "") != (notes or "")
				):
					row.location = location
					row.damage_type = damage_type
					row.photo = photo
					row.notes = notes
					changed = True
				continue
			eir_doc.append(
				"damage_details",
				{
					"location": location,
					"damage_type": damage_type,
					"photo": photo,
					"notes": notes,
				},
			)
			changed = True

		for row in list(eir_doc.get("damage_details") or []):
			row_name = (row.name or "").strip()
			if not row_name:
				continue
			if row_name in keep_names:
				continue
			if row_name not in previously_linked:
				continue
			eir_doc.remove(row)
			changed = True

		remaining = _eir_damage_rows(eir_doc)
		next_condition = "Damaged" if remaining else "Sound"
		current_condition = (eir_doc.get("condition") or "").strip() or "Sound"
		if current_condition != next_condition:
			eir_doc.condition = next_condition
			changed = True

		if not changed:
			_stamp_repair_item_links(repair, eir_doc)
			return

		eir_doc.flags.ignore_permissions = True
		eir_doc.flags.ignore_validate_update_after_submit = True
		eir_doc.save()
		_stamp_repair_item_links(repair, eir_doc)
		_link_eir_container_repair(eir_name, repair.name)
	finally:
		frappe.flags.in_container_repair_sync = False


def _find_repair_for_eir(eir_name):
	linked = None
	if frappe.db.has_column("EIR", "container_repair"):
		linked = (frappe.db.get_value("EIR", eir_name, "container_repair") or "").strip()
	if linked and frappe.db.exists("Container Repair", linked):
		return linked
	draft = frappe.db.get_value(
		"Container Repair",
		{"eir": eir_name, "docstatus": 0},
		"name",
		order_by="creation desc",
	)
	if draft:
		return draft
	return frappe.db.get_value(
		"Container Repair",
		{"eir": eir_name, "docstatus": 1},
		"name",
		order_by="creation desc",
	)


def _line_from_eir(eir_doc):
	return eir_doc.get("customer")


def _new_repair_from_eir(eir_doc, damage_rows):
	repair = frappe.new_doc("Container Repair")
	repair.container_number = eir_doc.container_number
	repair.container_type = eir_doc.container_type
	repair.yard = eir_doc.yard
	repair.parts_warehouse = get_default_parts_warehouse() or eir_doc.yard
	repair.line = _line_from_eir(eir_doc)
	repair.eir = eir_doc.name
	repair.mr_status = "Open"
	repair.currency = "SAR"
	repair.ordinary_hours_rate = 40
	repair.held_from = getdate(eir_doc.gate_in_time) if eir_doc.gate_in_time else getdate(today())
	repair.repair_date = getdate(today())
	repair.repaired_by = frappe.session.user
	repair.days_held = max(0, date_diff(repair.repair_date, repair.held_from))
	for row in damage_rows:
		repair.append(
			"items",
			{
				"eir_damage_detail": row.name,
				"location": row.location,
				"damage_type": row.damage_type,
				"photo": row.photo,
				"notes": row.notes,
			},
		)
	repair.insert(ignore_permissions=True)
	return repair


def _stamp_legacy_damage_links(repair, damage_rows):
	used = {
		(item.eir_damage_detail or "").strip()
		for item in (repair.get("items") or [])
		if (item.eir_damage_detail or "").strip()
	}
	stamped = False
	for item in repair.get("items") or []:
		linked = (item.eir_damage_detail or "").strip()
		if linked:
			continue
		for dmg in damage_rows:
			if dmg.name in used:
				continue
			if (item.location or "").strip() != (dmg.location or "").strip():
				continue
			if (item.damage_type or "").strip() != (dmg.damage_type or "").strip():
				continue
			item.eir_damage_detail = dmg.name
			used.add(dmg.name)
			stamped = True
			break
	return stamped


def _sync_draft_repair_items(repair, damage_rows):
	changed = _stamp_legacy_damage_links(repair, damage_rows)

	by_source = {}
	manual_items = []
	for item in repair.get("items") or []:
		source = (item.eir_damage_detail or "").strip()
		if source:
			by_source[source] = item
		else:
			manual_items.append(item)

	idx_to_source = {}
	for item in repair.get("items") or []:
		source = (item.eir_damage_detail or "").strip()
		if source:
			idx_to_source[cint(item.idx)] = source

	parts_by_source = {}
	manual_parts = []
	for part in repair.get("parts") or []:
		source = idx_to_source.get(cint(part.repair_item_idx))
		payload = {
			"item_code": part.item_code,
			"item_name": part.item_name,
			"qty": part.qty,
			"uom": part.uom,
			"rate": part.rate,
			"amount": part.amount,
			"source_warehouse": part.source_warehouse,
		}
		if source:
			parts_by_source.setdefault(source, []).append(payload)
		else:
			manual_parts.append(payload)

	eir_names = {row.name for row in damage_rows}

	new_item_rows = []
	for dmg in damage_rows:
		existing = by_source.get(dmg.name)
		row = {
			"eir_damage_detail": dmg.name,
			"location": dmg.location,
			"damage_type": dmg.damage_type,
			"photo": dmg.photo,
			"notes": dmg.notes,
			"hours": flt(existing.hours) if existing else 0,
			"labour_cost": flt(existing.labour_cost) if existing else 0,
			"material_cost": flt(existing.material_cost) if existing else 0,
		}
		if not existing:
			changed = True
		elif (
			(existing.location or "").strip() != (dmg.location or "").strip()
			or (existing.damage_type or "").strip() != (dmg.damage_type or "").strip()
			or (existing.photo or "") != (dmg.photo or "")
			or (existing.notes or "") != (dmg.notes or "")
		):
			changed = True
		new_item_rows.append(row)

	for item in manual_items:
		new_item_rows.append(
			{
				"eir_damage_detail": "",
				"location": item.location,
				"damage_type": item.damage_type,
				"photo": item.photo,
				"notes": item.notes,
				"hours": flt(item.hours),
				"labour_cost": flt(item.labour_cost),
				"material_cost": flt(item.material_cost),
			}
		)

	removed_sources = set(by_source.keys()) - eir_names
	if removed_sources:
		changed = True
	if len(repair.get("items") or []) != len(new_item_rows):
		changed = True

	old_sources = [(r.eir_damage_detail or "").strip() for r in (repair.get("items") or [])]
	new_sources = [(r.get("eir_damage_detail") or "").strip() for r in new_item_rows]
	if old_sources != new_sources:
		changed = True

	if not changed:
		return False

	repair.set("items", [])
	for row in new_item_rows:
		repair.append("items", row)

	source_to_idx = {}
	for item in repair.get("items") or []:
		source = (item.eir_damage_detail or "").strip()
		if source:
			source_to_idx[source] = cint(item.idx)

	repair.set("parts", [])
	for source, part_rows in parts_by_source.items():
		new_idx = source_to_idx.get(source)
		if not new_idx:
			continue
		for part in part_rows:
			part = dict(part)
			part["repair_item_idx"] = new_idx
			repair.append("parts", part)
	for part in manual_parts:
		repair.append("parts", part)

	return True


def _link_eir_container_repair(eir: str, repair_name: str):
	if not frappe.db.has_column("EIR", "container_repair"):
		return
	current = (frappe.db.get_value("EIR", eir, "container_repair") or "").strip()
	if current != repair_name:
		frappe.db.set_value("EIR", eir, "container_repair", repair_name, update_modified=False)


@frappe.whitelist()
def sync_repair_from_eir(eir: str | None = None):
	eir = (eir or "").strip()
	if not eir or not frappe.db.exists("EIR", eir):
		return None
	if frappe.flags.get("in_container_repair_sync"):
		return None

	eir_doc = frappe.get_doc("EIR", eir)
	condition = (eir_doc.get("condition") or "").strip()
	damage_rows = _eir_damage_rows(eir_doc)

	if condition != "Damaged" or not damage_rows:
		return None

	frappe.flags.in_container_repair_sync = True
	try:
		repair_name = _find_repair_for_eir(eir)
		created = 0
		updated = 0

		if not repair_name:
			repair = _new_repair_from_eir(eir_doc, damage_rows)
			created = 1
		else:
			repair = frappe.get_doc("Container Repair", repair_name)
			if cint(repair.docstatus) != 0:
				_link_eir_container_repair(eir, repair.name)
				return {"name": repair.name, "created": 0, "updated": 0, "skipped": "submitted"}
			if _sync_draft_repair_items(repair, damage_rows):
				repair.flags.ignore_permissions = True
				repair.save()
				updated = 1

		_link_eir_container_repair(eir, repair.name)
		return {"name": repair.name, "created": created, "updated": updated}
	finally:
		frappe.flags.in_container_repair_sync = False


@frappe.whitelist()
def create_from_eir(eir: str | None = None):
	eir = (eir or "").strip()
	if not eir:
		frappe.throw(_("EIR is required."))
	if not frappe.db.exists("EIR", eir):
		frappe.throw(_("EIR {0} not found.").format(eir))

	doc = frappe.get_doc("EIR", eir)
	if (doc.get("condition") or "").strip() != "Damaged":
		frappe.throw(_("EIR condition must be Damaged to create a repair."))
	if not _eir_damage_rows(doc):
		frappe.throw(_("EIR has no damage details."))

	result = sync_repair_from_eir(eir) or {}
	if not result.get("name"):
		frappe.throw(_("Could not create or sync Container Repair for {0}.").format(eir))
	return result
