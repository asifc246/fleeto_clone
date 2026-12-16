import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, cstr, date_diff, flt, get_datetime, get_link_to_form, getdate, now_datetime

from fleeto.fleeto.doctype.container_stay_tariff.container_stay_tariff import (
	calculate_stay_charge,
	find_stay_tariff,
	get_out_stay_tariff_date,
	throw_missing_stay_tariff,
)


def yard_location_from_block(yard_block, yard=None):
	slot = compose_yard_slot(yard, yard_block, 0, 0, 0, "")
	return slot.get("yard_location")


def bay_span(container_type):
	code = (container_type or "").strip().upper()
	return 2 if code.startswith("40") else 1


def format_yard_slot(block_code, row, bay, tier, row_count, bay_count):
	row_width = max(2, len(str(max(cint(row_count), 1))))
	bay_width = max(2, len(str(max(cint(bay_count), 1))))
	return f"{(block_code or '').strip().upper()}-{cint(row):0{row_width}d}-{cint(bay):0{bay_width}d}-{cint(tier)}"


def compose_yard_slot(yard, yard_block, yard_row, yard_bay, yard_tier, container_type):
	block = (yard_block or "").strip()
	row = cint(yard_row)
	bay = cint(yard_bay)
	tier = cint(yard_tier)
	yard = (yard or "").strip()
	if not block:
		return {
			"yard_block": None,
			"yard_row": 0,
			"yard_bay": 0,
			"yard_tier": 0,
			"yard_location": None,
		}
	if not frappe.db.exists("DocType", "Yard Block"):
		frappe.throw(_("Yard Block is not available."))
	fields = ["name", "yard", "block_code"]
	if frappe.db.has_column("Yard Block", "row_count"):
		fields.extend(["row_count", "bay_count", "max_tier"])
	block_doc = frappe.db.get_value("Yard Block", block, fields, as_dict=True)
	if not block_doc:
		frappe.throw(_("Yard Block {0} was not found.").format(block))
	if yard and (block_doc.yard or "").strip() != yard:
		frappe.throw(_("Block {0} is not in yard {1}.").format(block_doc.block_code, yard))
	if not (row and bay and tier):
		return {
			"yard_block": block,
			"yard_row": row,
			"yard_bay": bay,
			"yard_tier": tier,
			"yard_location": (block_doc.block_code or "").strip() or block,
			"block_code": block_doc.block_code,
			"row_count": cint(block_doc.get("row_count")),
			"bay_count": cint(block_doc.get("bay_count")),
			"max_tier": cint(block_doc.get("max_tier")),
		}
	row_count = cint(block_doc.get("row_count"))
	bay_count = cint(block_doc.get("bay_count"))
	max_tier = cint(block_doc.get("max_tier"))
	if row_count and bay_count and max_tier:
		if row > row_count or bay > bay_count or tier > max_tier:
			frappe.throw(
				_("Slot is outside block {0}. Rows 1-{1}, bays 1-{2}, tier 1-{3}.").format(
					block_doc.block_code, row_count, bay_count, max_tier
				)
			)
		if bay_span(container_type) == 2 and bay + 1 > bay_count:
			frappe.throw(
				_("A 40ft container needs bay {0} and the next bay. Block {1} only goes to bay {2}.").format(
					bay, block_doc.block_code, bay_count
				)
			)
	return {
		"yard_block": block,
		"yard_row": row,
		"yard_bay": bay,
		"yard_tier": tier,
		"yard_location": format_yard_slot(block_doc.block_code, row, bay, tier, row_count or row, bay_count or bay),
		"block_code": block_doc.block_code,
		"row_count": row_count,
		"bay_count": bay_count,
		"max_tier": max_tier,
	}


def _next_out_match_sql(in_alias="e", out_alias="o"):
	return f"""
		{out_alias}.container_number = {in_alias}.container_number
		and {out_alias}.yard = {in_alias}.yard
		and {out_alias}.gate_pass_type = 'OUT'
		and {out_alias}.docstatus = 1
		and {out_alias}.creation > {in_alias}.creation
		and not exists (
			select 1
			from `tabEIR` mid
			where mid.container_number = {in_alias}.container_number
				and mid.yard = {in_alias}.yard
				and mid.gate_pass_type = 'IN'
				and mid.docstatus = 1
				and mid.name != {in_alias}.name
				and mid.creation > {in_alias}.creation
				and mid.creation < {out_alias}.creation
		)
	"""


def _parse_exclude_slots(exclude_slots):
	if isinstance(exclude_slots, str):
		exclude_slots = frappe.parse_json(exclude_slots) if exclude_slots else []
	return exclude_slots or []


def yard_slot_conflict_message(yard, block, row, bay, tier, container_type, exclude="", exclude_slots=None):
	yard = (yard or "").strip()
	block = (block or "").strip()
	row = cint(row)
	bay = cint(bay)
	tier = cint(tier)
	exclude = (exclude or "").strip()
	if exclude.startswith("new-"):
		exclude = ""
	if not yard or not block or not row or not bay or not tier:
		return None
	if not frappe.db.has_column("EIR", "yard_row"):
		return None
	block_doc = frappe.db.get_value(
		"Yard Block",
		block,
		["block_code", "row_count", "bay_count"],
		as_dict=True,
	)
	if not block_doc:
		return None
	span = bay_span(container_type)
	own_bays = set(range(bay, bay + span))
	for item in _parse_exclude_slots(exclude_slots):
		if not isinstance(item, dict):
			continue
		if (item.get("yard_block") or "").strip() != block:
			continue
		if cint(item.get("yard_row")) != row or cint(item.get("yard_tier")) != tier:
			continue
		other_start = cint(item.get("yard_bay"))
		other_bays = set(range(other_start, other_start + bay_span(item.get("container_type"))))
		hit = sorted(own_bays & other_bays)
		if not hit:
			continue
		label = format_yard_slot(
			block_doc.block_code,
			row,
			hit[0],
			tier,
			cint(block_doc.row_count),
			cint(block_doc.bay_count),
		)
		return _("Slot {0} is already used by another container in this batch.").format(label)
	holders = frappe.db.sql(
		f"""
		select e.name, e.container_number, e.container_type, e.yard_bay
		from `tabEIR` e
		where e.yard = %(yard)s
			and e.yard_block = %(block)s
			and e.yard_row = %(row)s
			and e.yard_tier = %(tier)s
			and e.gate_pass_type = 'IN'
			and e.docstatus = 1
			and (%(exclude)s = '' or e.name != %(exclude)s)
			and not exists (
				select 1
				from `tabEIR` o
				where {_next_out_match_sql("e", "o")}
			)
		""",
		{"yard": yard, "block": block, "row": row, "tier": tier, "exclude": exclude},
		as_dict=True,
	)
	conflicts = []
	seen = set()
	for holder in holders:
		start = cint(holder.yard_bay)
		covered = set(range(start, start + bay_span(holder.container_type)))
		for hit in sorted(own_bays & covered):
			label = format_yard_slot(
				block_doc.block_code,
				row,
				hit,
				tier,
				cint(block_doc.row_count),
				cint(block_doc.bay_count),
			)
			key = (label, holder.name)
			if key in seen:
				continue
			seen.add(key)
			conflicts.append((label, holder.container_number, holder.name))
	if not conflicts:
		return None
	labels = []
	containers = []
	seen_labels = set()
	seen_names = set()
	for label, container_number, name in conflicts:
		if label not in seen_labels:
			seen_labels.add(label)
			labels.append(label)
		if name not in seen_names:
			seen_names.add(name)
			containers.append((container_number, name))
	if len(labels) == 1 and len(containers) == 1:
		return _("Slot {0} is already used by container {1} ({2}).").format(
			labels[0], containers[0][0], containers[0][1]
		)
	slot_text = " and ".join(labels)
	container_text = " and ".join(
		_("container {0} ({1})").format(number, name) for number, name in containers
	)
	return _("Slot {0} are already used by {1}.").format(slot_text, container_text)


def _occupied_bays(yard, exclude=""):
	occupied = set()
	if not frappe.db.has_column("EIR", "yard_row"):
		return occupied
	exclude = (exclude or "").strip()
	if exclude.startswith("new-"):
		exclude = ""
	rows = frappe.db.sql(
		f"""
		select e.yard_block, e.yard_row, e.yard_bay, e.yard_tier, e.container_type
		from `tabEIR` e
		where e.yard = %(yard)s
			and ifnull(e.yard_block, '') != ''
			and ifnull(e.yard_row, 0) > 0
			and ifnull(e.yard_bay, 0) > 0
			and ifnull(e.yard_tier, 0) > 0
			and e.gate_pass_type = 'IN'
			and e.docstatus = 1
			and (%(exclude)s = '' or e.name != %(exclude)s)
			and not exists (
				select 1
				from `tabEIR` o
				where {_next_out_match_sql("e", "o")}
			)
		""",
		{"yard": yard, "exclude": exclude},
		as_dict=True,
	)
	for row in rows:
		start = cint(row.yard_bay)
		for bay in range(start, start + bay_span(row.container_type)):
			occupied.add((row.yard_block, cint(row.yard_row), bay, cint(row.yard_tier)))
	return occupied


def _iter_block_slots(blocks):
	for block in blocks:
		rows = max(cint(block.row_count), 0)
		bays = max(cint(block.bay_count), 0)
		tiers = max(cint(block.max_tier), 0)
		for tier in range(1, tiers + 1):
			for row in range(1, rows + 1):
				for bay in range(1, bays + 1):
					yield block, row, bay, tier


def plan_container_slots(yard, container_types, yard_block, yard_row, yard_bay, yard_tier, exclude=""):
	types = [(item or "").strip() for item in (container_types or [])]
	start_block = (yard_block or "").strip()
	start_row = cint(yard_row)
	start_bay = cint(yard_bay)
	start_tier = cint(yard_tier)
	start = {
		"yard_block": start_block,
		"yard_row": start_row,
		"yard_bay": start_bay,
		"yard_tier": start_tier,
	}
	if len(types) <= 1:
		return [start]
	blocks = frappe.get_all(
		"Yard Block",
		filters={"yard": (yard or "").strip()},
		fields=["name", "block_code", "row_count", "bay_count", "max_tier"],
		order_by="block_code asc",
		limit=200,
	)
	occupied = _occupied_bays(yard, exclude)
	assigned = []
	started = False
	for block, row, bay, tier in _iter_block_slots(blocks):
		if not started:
			if block.name == start_block and row == start_row and bay == start_bay and tier == start_tier:
				started = True
			else:
				continue
		container_type = types[len(assigned)]
		span = bay_span(container_type)
		if bay + span - 1 > cint(block.bay_count):
			if not assigned:
				frappe.throw(
					_("A 40ft container needs bay {0} and the next bay. Block {1} only goes to bay {2}.").format(
						bay, block.block_code, cint(block.bay_count)
					)
				)
			continue
		needed = [(block.name, row, hit, tier) for hit in range(bay, bay + span)]
		if any(item in occupied for item in needed):
			if not assigned:
				message = yard_slot_conflict_message(
					yard, block.name, row, bay, tier, container_type, exclude
				)
				frappe.throw(message or _("Slot is already used."))
			continue
		assigned.append(
			{
				"yard_block": block.name,
				"yard_row": row,
				"yard_bay": bay,
				"yard_tier": tier,
			}
		)
		occupied.update(needed)
		if len(assigned) == len(types):
			return assigned
	frappe.throw(_("Not enough free slots after the selected slot."))


@frappe.whitelist()
def yard_slot_in_use(
	yard=None,
	yard_block=None,
	yard_row=None,
	yard_bay=None,
	yard_tier=None,
	container_type=None,
	eir=None,
	exclude_slots=None,
):
	if not frappe.has_permission("EIR", "read") and not frappe.has_permission("Yard Move", "read"):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	message = yard_slot_conflict_message(
		yard,
		yard_block,
		yard_row,
		yard_bay,
		yard_tier,
		container_type,
		eir,
		exclude_slots=exclude_slots,
	)
	return {"in_use": bool(message), "message": message or ""}


@frappe.whitelist()
def suggest_yard_slots(
	yard=None,
	container_type=None,
	customer=None,
	preferred_block=None,
	exclude_eir=None,
	exclude_slots=None,
	limit=5,
):
	if not frappe.has_permission("EIR", "read") and not frappe.has_permission("Yard Move", "read"):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	yard = (yard or "").strip()
	container_type = (container_type or "").strip()
	preferred_block = (preferred_block or "").strip()
	customer = (customer or "").strip()
	limit = max(1, min(cint(limit) or 5, 10))
	if not yard or not frappe.db.has_column("Yard Block", "row_count"):
		return {"enabled": True, "suggestions": []}
	blocks = frappe.get_all(
		"Yard Block",
		filters={"yard": yard},
		fields=["name", "block_code", "row_count", "bay_count", "max_tier"],
		order_by="block_code asc",
		limit=200,
	)
	if preferred_block:
		blocks.sort(key=lambda block: 0 if block.name == preferred_block else 1)
	occupied = _occupied_bays(yard, exclude_eir)
	for item in _parse_exclude_slots(exclude_slots):
		if not isinstance(item, dict):
			continue
		start = cint(item.get("yard_bay"))
		for bay in range(start, start + bay_span(item.get("container_type"))):
			occupied.add(
				(
					(item.get("yard_block") or "").strip(),
					cint(item.get("yard_row")),
					bay,
					cint(item.get("yard_tier")),
				)
			)
	span = bay_span(container_type)
	suggestions = []
	for block, row, bay, tier in _iter_block_slots(blocks):
		if bay + span - 1 > cint(block.bay_count):
			continue
		needed = [(block.name, row, hit, tier) for hit in range(bay, bay + span)]
		if any(item in occupied for item in needed):
			continue
		reasons = []
		if tier == 1:
			reasons.append(_("Ground"))
		reasons.append(_("Free"))
		suggestions.append(
			{
				"yard_block": block.name,
				"yard_row": row,
				"yard_bay": bay,
				"yard_tier": tier,
				"yard_location": format_yard_slot(
					block.block_code, row, bay, tier, cint(block.row_count), cint(block.bay_count)
				),
				"reasons": reasons,
			}
		)
		if len(suggestions) >= limit:
			break
	return {"enabled": True, "suggestions": suggestions, "customer": customer}


class EIR(Document):
	def insert(self, *args, **kwargs):
		self.container_number = (self.container_number or "").strip()
		self._ensure_serial_for_new_container()
		self._drop_invalid_destination_link()
		self._prepare_out_tariff_link()
		return super().insert(*args, **kwargs)

	def save(self, *args, **kwargs):
		self._prepare_out_tariff_link()
		return super().save(*args, **kwargs)

	def _drop_invalid_destination_link(self):
		destination = (self.destination or "").strip()
		if not destination:
			return
		df = self.meta.get_field("destination")
		if not df or df.fieldtype != "Link" or not df.options:
			return
		if not frappe.db.exists(df.options, destination):
			self.destination = None

	def before_validate(self):
		self.container_number = (self.container_number or "").strip()
		self._ensure_serial_for_new_container()
		self._drop_invalid_destination_link()

	def validate(self):
		self._normalize_times_and_days()
		self._drop_invalid_destination_link()
		self._validate_destination_not_from_yard()
		self._validate_condition_and_damage()
		self._apply_yard_slot()
		self._lock_out_customer()
		self._fill_project()
		self._set_customer_from_project()
		self._apply_stay_charge()
		self._apply_waybill_lolo()
		self._validate_release_order()
		self._assign_inbound_container_number()

	def _validate_destination_not_from_yard(self):
		destination = (self.destination or "").strip()
		yard = (self.yard or "").strip()
		if destination and yard and destination == yard:
			frappe.throw(_("Destination cannot be the same as From yard."))

	def _apply_yard_slot(self):
		if not self.meta.has_field("yard_block"):
			return
		gate = (self.gate_pass_type or "").strip()
		if gate == "OUT":
			self._copy_slot_from_last_in()
			return
		if gate != "IN":
			return
		block = (self.get("yard_block") or "").strip()
		row = cint(self.get("yard_row"))
		bay = cint(self.get("yard_bay"))
		tier = cint(self.get("yard_tier"))
		yard = (self.yard or "").strip()
		has_blocks = bool(
			yard
			and frappe.db.exists("DocType", "Yard Block")
			and frappe.db.exists("Yard Block", {"yard": yard})
		)
		if not (block or row or bay or tier):
			if has_blocks and not (self.yard_location or "").strip():
				frappe.throw(_("Select Block, Row, Bay, and Tier."))
			return
		if not (block and row and bay and tier):
			frappe.throw(_("Block, Row, Bay, and Tier are all required."))
		slot = compose_yard_slot(yard, block, row, bay, tier, self.container_type)
		self.yard_block = slot["yard_block"]
		if self.meta.has_field("yard_row"):
			self.yard_row = slot["yard_row"]
			self.yard_bay = slot["yard_bay"]
			self.yard_tier = slot["yard_tier"]
		self.yard_location = slot["yard_location"]
		if block:
			frappe.db.sql("select name from `tabYard Block` where name = %s for update", (block,))
		message = yard_slot_conflict_message(
			yard, self.yard_block, self.yard_row, self.yard_bay, self.yard_tier, self.container_type, self.name
		)
		if message:
			frappe.throw(message)

	def _copy_slot_from_last_in(self):
		self.yard_block = None
		if self.meta.has_field("yard_row"):
			self.yard_row = 0
			self.yard_bay = 0
			self.yard_tier = 0
		self.yard_location = None
		container = (self.container_number or "").strip()
		yard = (self.yard or "").strip()
		if not container or not yard or not frappe.db.has_column("EIR", "yard_block"):
			return
		exclude = ""
		if not self.is_new() and not (self.name or "").startswith("new-"):
			exclude = self.name
		before = get_datetime(self.creation) if self.creation else now_datetime()
		slot_cols = ""
		if frappe.db.has_column("EIR", "yard_row"):
			slot_cols = ", yard_row, yard_bay, yard_tier"
		rows = frappe.db.sql(
			f"""
			select yard_block, yard_location{slot_cols}
			from `tabEIR`
			where container_number = %(container)s
				and yard = %(yard)s
				and gate_pass_type = 'IN'
				and docstatus = 1
				and creation < %(before)s
				and (%(exclude)s = '' or name != %(exclude)s)
			order by creation desc
			limit 1
			""",
			{"container": container, "yard": yard, "before": before, "exclude": exclude},
			as_dict=True,
		)
		if not rows or not (rows[0].yard_location or rows[0].yard_block):
			return
		slot = rows[0]
		self.yard_block = slot.yard_block
		if self.meta.has_field("yard_row"):
			self.yard_row = cint(slot.get("yard_row"))
			self.yard_bay = cint(slot.get("yard_bay"))
			self.yard_tier = cint(slot.get("yard_tier"))
		self.yard_location = slot.yard_location

	def _validate_condition_and_damage(self):
		if not self.meta.has_field("condition"):
			return
		condition = (self.get("condition") or "").strip() or "Sound"
		self.condition = condition
		if not (self.get("inspected_by") or "").strip():
			self.inspected_by = frappe.session.user

		if condition != "Damaged":
			return

		rows = self.get("damage_details") or []
		if not rows:
			frappe.throw(_("Add at least one damage line when Condition is Damaged."))
		for row in rows:
			if not (row.location or "").strip():
				frappe.throw(_("Damage Location is required in row {0}.").format(row.idx))
			if not (row.damage_type or "").strip():
				frappe.throw(_("Damage Type is required in row {0}.").format(row.idx))

	def before_submit(self):
		self._normalize_times_and_days()
		self._drop_invalid_destination_link()
		self.validate_and_prepare_container()

	def _ensure_serial_for_new_container(self):
		container = (self.container_number or "").strip()
		if not container:
			return
		if frappe.db.exists("Serial No", container):
			return
		if self.container_type:
			self.create_new_serial_number()

	def on_update(self):
		self._sync_container_repair_from_damage()

	def on_update_after_submit(self):
		self._sync_container_repair_from_damage()

	def after_insert(self):
		self._sync_container_repair_from_damage()

	def on_submit(self):
		self.create_stock_entry()
		self._sync_inbound_container_status("Received")
		self._sync_release_order_counts()
		self._sync_container_repair_from_damage()

	def before_cancel(self):
		self._validate_cancel_reason()

	def on_cancel(self):
		self.cancel_stock_entry()
		self._sync_inbound_container_status("Expected")
		self._sync_release_order_counts()

	def _validate_cancel_reason(self):
		if not self.meta.has_field("cancel_reason"):
			return
		if self.flags.get("ignore_eir_cancel_reason"):
			return
		reason, detail = normalize_eir_cancel_reason(
			self.get("cancel_reason"), self.get("cancel_reason_detail")
		)
		self.cancel_reason = reason
		self.cancel_reason_detail = detail
		updates = {
			"cancel_reason": reason,
			"cancel_reason_detail": detail,
		}
		if self.meta.has_field("cancel_by") and frappe.db.has_column("EIR", "cancel_by"):
			if not (self.get("cancel_by") or "").strip():
				user, _full_name = session_cancel_user()
				if user:
					self.cancel_by = user
					updates["cancel_by"] = user
		self.db_set(updates, update_modified=False)

	def _sync_container_repair_from_damage(self):
		if frappe.flags.get("in_container_repair_sync"):
			return
		if not self.name or self.is_new():
			return
		if not frappe.db.exists("DocType", "Container Repair"):
			return
		try:
			from fleeto.fleeto.doctype.container_repair.container_repair import sync_repair_from_eir

			result = sync_repair_from_eir(self.name)
		except Exception:
			frappe.log_error(frappe.get_traceback(), "EIR Container Repair Sync Failed")
			frappe.msgprint(
				_("Could not auto-create/update Container Repair. See Error Log."),
				alert=True,
				indicator="red",
			)
			return
		if not result or not result.get("name"):
			return
		if result.get("created"):
			frappe.msgprint(
				_("Container Repair {0} created from damage details.").format(
					get_link_to_form("Container Repair", result["name"])
				),
				alert=True,
				indicator="green",
			)
		elif result.get("updated"):
			frappe.msgprint(
				_("Draft Container Repair {0} updated from damage changes.").format(
					get_link_to_form("Container Repair", result["name"])
				),
				alert=True,
				indicator="blue",
			)
		elif not (self.get("container_repair") or "").strip():
			frappe.msgprint(
				_("Container Repair {0} linked.").format(
					get_link_to_form("Container Repair", result["name"])
				),
				alert=True,
				indicator="blue",
			)

	def _assign_inbound_container_number(self):
		if (self.gate_pass_type or "").strip() != "IN":
			return
		if not self.meta.has_field("inbound_entry"):
			return
		inbound = (self.get("inbound_entry") or "").strip()
		container = (self.container_number or "").strip()
		if not inbound or not container:
			return
		from fleeto.fleeto.doctype.inbound_entry.inbound_entry import assign_inbound_container_from_eir

		assign_inbound_container_from_eir(inbound, container, self.container_type)

	def _sync_inbound_container_status(self, status: str):
		if (self.gate_pass_type or "").strip() != "IN":
			return
		if not self.meta.has_field("inbound_entry") or not frappe.db.has_column("EIR", "inbound_entry"):
			return
		inbound = (self.get("inbound_entry") or "").strip()
		container = (self.container_number or "").strip()
		if not inbound or not container:
			return
		if not frappe.db.exists("DocType", "Inbound Container"):
			return
		self._assign_inbound_container_number()
		row_name = frappe.db.get_value(
			"Inbound Container",
			{
				"parent": inbound,
				"parenttype": "Inbound Entry",
				"container_number": container,
			},
			"name",
		)
		if not row_name:
			return
		frappe.db.set_value("Inbound Container", row_name, "status", status, update_modified=False)
		from fleeto.fleeto.doctype.inbound_entry.inbound_entry import refresh_inbound_entry_counts

		refresh_inbound_entry_counts(inbound)

	def _lock_out_customer(self):
		if (self.gate_pass_type or "").strip() != "OUT":
			return
		container = (self.container_number or "").strip()
		yard = (self.yard or "").strip()
		if not container or not yard:
			return
		row = self._last_in_row()
		if not row:
			return
		customer = _customer_from_in_row(row)
		if customer:
			self.customer = customer

	def _fill_project(self):
		if not self.meta.has_field("project"):
			return
		if (self.get("project") or "").strip():
			return
		project = self._project_from_links()
		if project:
			self.project = project

	def _set_customer_from_project(self):
		if cint(self.docstatus) == 1:
			return
		if not self.meta.has_field("project") or not self.meta.has_field("customer"):
			return
		project = (self.get("project") or "").strip()
		if not project:
			return
		customer = (frappe.db.get_value("Project", project, "customer") or "").strip()
		if customer:
			self.customer = customer

	def _last_in_row(self):
		container = (self.container_number or "").strip()
		yard = (self.yard or "").strip()
		if not container or not yard:
			return None
		filters = {
			"container_number": container,
			"yard": yard,
			"gate_pass_type": "IN",
			"docstatus": 1,
		}
		if not self.is_new():
			filters["name"] = ["!=", self.name]
		fields = ["name", "gate_in_time", "customer"]
		if frappe.db.has_column("EIR", "inbound_entry"):
			fields.append("inbound_entry")
		if frappe.db.has_column("EIR", "project"):
			fields.append("project")
		return frappe.db.get_value(
			"EIR",
			filters,
			fields,
			order_by="gate_in_time desc, creation desc",
			as_dict=True,
		)

	def _prepare_out_tariff_link(self):
		if not self.meta.has_field("stay_tariff_link"):
			return
		if (self.gate_pass_type or "").strip() != "OUT":
			return
		chosen = (self.get("stay_tariff_link") or "").strip()
		live = bool(chosen and frappe.db.exists("Container Stay Tariff", {"name": chosen, "docstatus": 1}))
		if cint(self.docstatus) == 1:
			self.flags.chosen_stay_tariff = chosen if live else (self.stay_tariff or "")
			self.stay_tariff_link = None
			return
		if chosen and not live:
			self.stay_tariff_link = None

	def _apply_stay_charge(self):
		if not self.meta.has_field("stay_tariff"):
			return
		if (self.gate_pass_type or "").strip() != "OUT":
			self._clear_stay_charge()
			return
		if cint(self.docstatus) == 1:
			chosen = (self.flags.get("chosen_stay_tariff") or "").strip()
			if chosen and frappe.db.exists("Container Stay Tariff", {"name": chosen, "docstatus": 1}):
				self._write_stay_from_tariff(frappe.get_doc("Container Stay Tariff", chosen))
			elif self.stay_tariff or self.get("stay_charges"):
				return
			else:
				on_date = self._out_stay_tariff_date()
				tariff = find_stay_tariff(
					self.customer,
					self.container_type,
					self.yard,
					on_date,
					project=self._stay_tariff_project(),
				)
				if tariff:
					self._write_stay_from_tariff(tariff)
				else:
					self._throw_missing_stay_tariff()
			return
		chosen = (
			(self.get("stay_tariff_link") or "").strip() if self.meta.has_field("stay_tariff_link") else ""
		)
		if chosen:
			tariff = frappe.get_doc("Container Stay Tariff", chosen)
			if cint(tariff.docstatus) != 1:
				frappe.throw(_("Select a submitted Stay Tariff."))
		else:
			on_date = self._out_stay_tariff_date()
			tariff = find_stay_tariff(
				self.customer,
				self.container_type,
				self.yard,
				on_date,
				project=self._stay_tariff_project(),
			)
		if not tariff:
			self._throw_missing_stay_tariff()
		self._write_stay_from_tariff(tariff)
		if self.meta.has_field("stay_tariff_link"):
			self.stay_tariff_link = tariff.name

	def _out_stay_tariff_date(self):
		return get_out_stay_tariff_date(
			container_number=self.container_number,
			yard=self.yard,
			gate_in_time=self.gate_in_time,
			exclude_eir=None if self.is_new() else self.name,
		)

	def _throw_missing_stay_tariff(self):
		throw_missing_stay_tariff(
			customer=self.customer,
			project=self._stay_tariff_project(),
			container_type=self.container_type,
			yard=self.yard,
			on_date=self._out_stay_tariff_date(),
			container_number=self.container_number,
		)

	def _stay_tariff_project(self):
		if self.meta.has_field("project"):
			project = (self.get("project") or "").strip()
			if project:
				return project
		return self._project_from_links()

	def _project_from_links(self):
		waybill = (self.get("project_waybill") or "").strip()
		if waybill and frappe.db.exists("Project Waybill", waybill):
			return (frappe.db.get_value("Project Waybill", waybill, "project") or "").strip()
		inbound = (self.get("inbound_entry") or "").strip()
		if inbound and frappe.db.exists("DocType", "Inbound Entry"):
			return (frappe.db.get_value("Inbound Entry", inbound, "project") or "").strip()
		row = self._last_in_row() if (self.gate_pass_type or "").strip() == "OUT" else None
		if row:
			if (getattr(row, "project", None) or "").strip():
				return (row.project or "").strip()
			inbound = (getattr(row, "inbound_entry", None) or "").strip()
			if inbound and frappe.db.exists("DocType", "Inbound Entry"):
				return (frappe.db.get_value("Inbound Entry", inbound, "project") or "").strip()
		return ""

	def _write_stay_from_tariff(self, tariff):
		lines, total = calculate_stay_charge(self.days_in_yard, tariff.slabs)
		self.stay_tariff = tariff.name
		self.stay_currency = tariff.currency
		self.stay_charge_total = total
		self._apply_lolo_charge(tariff)
		self.set("stay_charges", [])
		for line in lines:
			self.append("stay_charges", line)

	def _clear_stay_charge(self):
		self.stay_tariff = None
		if self.meta.has_field("stay_tariff_link"):
			self.stay_tariff_link = None
		self.stay_currency = None
		self.stay_charge_total = 0
		if (self.get("project_waybill") or "").strip() and (self.gate_pass_type or "").strip() == "OUT":
			if not (self.meta.has_field("lolo_manual") and cint(self.get("lolo_manual"))):
				self._set_lolo_charge(self._waybill_lolo_total())
		else:
			self._set_lolo_charge(0)
			if self.meta.has_field("lolo_manual"):
				self.lolo_manual = 0
		self.set("stay_charges", [])

	def _apply_lolo_charge(self, tariff):
		if self.meta.has_field("lolo_manual") and cint(self.get("lolo_manual")):
			amount = flt(self.get("lolo_charge"))
			if amount < 0:
				frappe.throw(_("LoLo cannot be negative."))
			self._set_lolo_charge(amount)
			return
		if (self.get("project_waybill") or "").strip():
			self._set_lolo_charge(self._waybill_lolo_total())
			return
		self._set_lolo_charge(tariff.get("lolo") if tariff else 0)

	def _apply_waybill_lolo(self):
		if (self.gate_pass_type or "").strip() != "OUT":
			return
		if not self.meta.has_field("lolo_charge"):
			return
		if not (self.get("project_waybill") or "").strip():
			return
		if self.meta.has_field("lolo_manual") and cint(self.get("lolo_manual")):
			amount = flt(self.get("lolo_charge"))
			if amount < 0:
				frappe.throw(_("LoLo cannot be negative."))
			self._set_lolo_charge(amount)
			return
		self._set_lolo_charge(self._waybill_lolo_total())

	def _waybill_lolo_total(self, waybill: str | None = None) -> float:
		waybill = (waybill or self.get("project_waybill") or "").strip()
		if not waybill:
			return 0.0
		if not frappe.db.exists("DocType", "Route Details"):
			return 0.0
		rows = frappe.get_all(
			"Route Details",
			filters={"parent": waybill, "parenttype": "Project Waybill"},
			fields=["lolo"],
		)
		return flt(sum(flt(row.lolo) for row in rows))

	def _set_lolo_charge(self, amount):
		if self.meta.has_field("lolo_charge"):
			self.lolo_charge = flt(amount)

	def _validate_release_order(self):
		if not self.meta.has_field("release_order") or not frappe.db.has_column("EIR", "release_order"):
			return
		release_order = (self.get("release_order") or "").strip()
		gate = (self.gate_pass_type or "").strip()
		if gate != "OUT":
			self.release_order = None
			return
		if not release_order:
			return
		from fleeto.fleeto.doctype.release_order.release_order import assert_release_order_balance

		assert_release_order_balance(
			release_order,
			(self.container_type or "").strip(),
			exclude_eir=self.name,
		)

	def _sync_release_order_counts(self):
		if not self.meta.has_field("release_order") or not frappe.db.has_column("EIR", "release_order"):
			return
		if (self.gate_pass_type or "").strip() != "OUT":
			return
		release_order = (self.get("release_order") or "").strip()
		if not release_order:
			return
		from fleeto.fleeto.doctype.release_order.release_order import refresh_release_order_counts

		refresh_release_order_counts(release_order)

	def _normalize_times_and_days(self):
		now = now_datetime()
		if self.gate_pass_type == "IN":
			if not self.gate_in_time:
				self.gate_in_time = now
			self.gate_out_time = None
			self.days_in_yard = max(0, date_diff(getdate(), getdate(self.gate_in_time)))
		elif self.gate_pass_type == "OUT":
			if not self.gate_out_time:
				self.gate_out_time = now
			in_time = self._get_last_gate_in_time()
			if in_time:
				self.gate_in_time = get_datetime(in_time)
				self.days_in_yard = max(0, date_diff(getdate(self.gate_out_time), getdate(self.gate_in_time)))
			else:
				self.gate_in_time = None
				self.days_in_yard = 0
				frappe.msgprint(
					_(
						"No prior IN EIR found for container {0} in yard {1}. "
						"Days in Yard cannot be calculated."
					).format(self.container_number, self.yard),
					indicator="orange",
					alert=True,
				)

	def _get_last_gate_in_time(self):
		container = (self.container_number or "").strip()
		yard = (self.yard or "").strip()
		if not container or not yard:
			return None

		filters = {
			"container_number": container,
			"yard": yard,
			"gate_pass_type": "IN",
			"docstatus": 1,
		}
		if not self.is_new():
			filters["name"] = ["!=", self.name]

		return frappe.db.get_value(
			"EIR",
			filters,
			"gate_in_time",
			order_by="gate_in_time desc, creation desc",
		)

	def validate_and_prepare_container(self):
		if not self.container_type:
			frappe.throw(_("Please select the Container Type first."))

		if not self.container_number:
			frappe.throw(_("Please enter the Container Number."))

		if not self.yard:
			frappe.throw(_("Please select the Yard."))

		serial_doc = frappe.db.get_value(
			"Serial No",
			self.container_number,
			["name", "warehouse", "status", "item_code"],
			as_dict=True,
		)

		if serial_doc and serial_doc.item_code != self.container_type:
			frappe.throw(
				_(
					"Container number <b>{0}</b> is already registered as <b>{1}</b>. "
					"Please correct the Container Type."
				).format(self.container_number, serial_doc.item_code)
			)

		self.flags.eir_bootstrap_stock = False

		if self.gate_pass_type == "IN":
			if serial_doc:
				if serial_doc.warehouse:
					hint = self._related_movement_hint(yard=serial_doc.warehouse)
					frappe.throw(
						_(
							"Container <b>{0}</b> is already in yard <b>{1}</b>. "
							"Register an OUT EIR first.{2}"
						).format(self.container_number, serial_doc.warehouse, hint)
					)
			else:
				self.create_new_serial_number()

		elif self.gate_pass_type == "OUT":
			has_prior_eir = self._has_prior_submitted_eir()
			if not serial_doc:
				if has_prior_eir:
					hint = self._related_movement_hint()
					frappe.throw(
						_(
							"OUT EIR cannot be created for container <b>{0}</b> "
							"because it is not currently in any yard.{1}"
						).format(self.container_number, hint)
					)
				self.create_new_serial_number()
				self.flags.eir_bootstrap_stock = True
			elif not serial_doc.warehouse:
				if has_prior_eir:
					hint = self._related_movement_hint()
					frappe.throw(
						_(
							"OUT EIR cannot be created for container <b>{0}</b> "
							"because it is not currently in any yard.{1}"
						).format(self.container_number, hint)
					)
				self.flags.eir_bootstrap_stock = True
			elif serial_doc.warehouse != self.yard:
				hint = self._related_movement_hint(yard=serial_doc.warehouse)
				frappe.throw(
					_("Container is in yard <b>{0}</b>, not <b>{1}</b>.{2}").format(
						serial_doc.warehouse, self.yard, hint
					)
				)

	def _related_movement_hint(self, yard=None) -> str:
		container = (self.container_number or "").strip()
		if not container:
			return ""

		parts = []
		exclude = None if self.is_new() else self.name

		open_waybills = self._open_waybills_for_container(container, exclude_waybill=self.project_waybill)
		if open_waybills:
			links = ", ".join(
				"{} ({})".format(
					get_link_to_form("Project Waybill", row.name),
					_(row.status) if row.status else _("Unknown"),
				)
				for row in open_waybills
			)
			parts.append(_("Another waybill may not have completed properly: {0}.").format(links))

		last_eir = self._latest_eir_for_container(container, yard=yard, exclude=exclude)
		if not last_eir and yard:
			last_eir = self._latest_eir_for_container(container, exclude=exclude)
		if last_eir:
			eir_bits = [
				get_link_to_form("EIR", last_eir.name),
				last_eir.gate_pass_type or "",
			]
			if last_eir.yard:
				eir_bits.append(last_eir.yard)
			line = _("Last EIR: {0}.").format(" · ".join(b for b in eir_bits if b))
			if last_eir.project_waybill:
				wb_status = frappe.db.get_value("Project Waybill", last_eir.project_waybill, "status") or ""
				wb_link = get_link_to_form("Project Waybill", last_eir.project_waybill)
				if wb_status:
					line += " " + _("Waybill: {0} ({1}).").format(wb_link, _(wb_status))
				else:
					line += " " + _("Waybill: {0}.").format(wb_link)
			parts.append(line)

		if not parts:
			return ""
		return "<br><br>" + "<br>".join(parts)

	def _open_waybills_for_container(self, container: str, exclude_waybill=None):
		values = {"container": container}
		exclude_sql = ""
		if exclude_waybill:
			exclude_sql = "AND pw.name != %(exclude_waybill)s"
			values["exclude_waybill"] = exclude_waybill

		return frappe.db.sql(
			f"""
			select pw.name, pw.status
			from `tabWaybill Container` wc
			inner join `tabProject Waybill` pw
				on pw.name = wc.parent
			where wc.parenttype = 'Project Waybill'
				and wc.container_number = %(container)s
				and pw.docstatus < 2
				and ifnull(pw.status, '') not in ('Delivered', 'Canceled')
				{exclude_sql}
			order by pw.modified desc
			limit 5
			""",
			values,
			as_dict=True,
		)

	def _latest_eir_for_container(self, container: str, yard=None, exclude=None):
		conditions = [
			"container_number = %(container)s",
			"docstatus = 1",
		]
		values = {"container": container}
		if yard:
			conditions.append("yard = %(yard)s")
			values["yard"] = yard
		if exclude:
			conditions.append("name != %(exclude)s")
			values["exclude"] = exclude

		rows = frappe.db.sql(
			f"""
			select name, project_waybill, gate_pass_type, yard
			from `tabEIR`
			where {" and ".join(conditions)}
			order by ifnull(gate_in_time, gate_out_time) desc, creation desc
			limit 1
			""",
			values,
			as_dict=True,
		)
		return rows[0] if rows else None

	def _has_prior_submitted_eir(self):
		container = (self.container_number or "").strip()
		if not container:
			return False

		filters = {
			"container_number": container,
			"docstatus": 1,
		}
		if not self.is_new():
			filters["name"] = ["!=", self.name]

		return bool(frappe.db.exists("EIR", filters))

	def create_new_serial_number(self):
		container_item_code = self.container_type

		if not frappe.db.exists("Item", container_item_code):
			frappe.throw(
				_("Item <b>{0}</b> does not exist. Create Items 20DC, 40DC, 20HC, 40HC first.").format(
					container_item_code
				)
			)

		new_serial = frappe.new_doc("Serial No")
		new_serial.item_code = container_item_code
		new_serial.serial_no = self.container_number
		new_serial.company = self.get("company") or frappe.defaults.get_user_default("Company")
		new_serial.flags.ignore_permissions = True
		new_serial.insert()

		if not (self.flags.get("mute_eir_messages") or frappe.flags.get("mute_messages")):
			frappe.msgprint(
				_("Container <b>{0}</b> registered as <b>{1}</b>.").format(
					self.container_number, container_item_code
				)
			)

	def create_stock_entry(self):
		if self.stock_entry_ref:
			se_status = frappe.db.get_value("Stock Entry", self.stock_entry_ref, "docstatus")
			if se_status == 1:
				return
			if se_status == 0:
				frappe.throw(
					_("Stock Entry already exists for this gate pass: <b>{0}</b>").format(
						self.stock_entry_ref
					)
				)
			self.db_set("stock_entry_ref", None, update_modified=False)
			self.stock_entry_ref = None

		if self.gate_pass_type not in ("IN", "OUT"):
			frappe.throw(_("EIR Type must be either IN or OUT."))

		if not self.container_number or not self.yard:
			frappe.throw(_("Please specify both the Container Number and the Yard."))

		bootstrap = bool(self.flags.get("eir_bootstrap_stock"))
		receipt = None
		quiet = bool(self.flags.get("mute_eir_messages") or frappe.flags.get("mute_messages"))

		try:
			if self.gate_pass_type == "OUT" and bootstrap:
				receipt = self._submit_stock_entry(
					"Material Receipt",
					remarks=self._bootstrap_receipt_remarks(),
				)
				if not quiet:
					frappe.msgprint(
						_(
							"Opening stock created for container <b>{0}</b> in <b>{1}</b> "
							"(first EIR — no prior yard stock)."
						).format(self.container_number, self.yard),
						indicator="blue",
						alert=True,
					)

			stock_type = "Material Receipt" if self.gate_pass_type == "IN" else "Material Issue"
			stock_entry = self._submit_stock_entry(stock_type)
		except Exception:
			if receipt and receipt.docstatus == 1:
				receipt.flags.ignore_permissions = True
				receipt.cancel()
			raise

		self.db_set("stock_entry_ref", stock_entry.name, update_modified=False)
		if not quiet:
			frappe.msgprint(
				_("Stock Entry <b>{0}</b> created for <b>{1}</b>.").format(
					stock_entry.name, self.container_type
				),
				alert=True,
			)

	def _bootstrap_receipt_remarks(self):
		return _("Bootstrap stock for EIR {0}").format(self.name)

	def _eir_stock_remarks(self):
		return _("Automatically created from EIR {0} - Waybill {1}").format(
			self.name, self.project_waybill or "-"
		)

	def _submit_stock_entry(self, stock_type, remarks=None):
		serial_company = frappe.db.get_value("Serial No", self.container_number, "company")
		company = serial_company or self.get("company") or frappe.defaults.get_user_default("Company")

		is_in = stock_type == "Material Receipt"
		bundle_type = "Inward" if is_in else "Outward"
		bundle_qty = 1 if is_in else -1

		try:
			bundle = frappe.get_doc(
				{
					"doctype": "Serial and Batch Bundle",
					"item_code": self.container_type,
					"warehouse": self.yard,
					"type_of_transaction": bundle_type,
					"voucher_type": "Stock Entry",
					"has_serial_no": 1,
					"has_batch_no": 0,
					"company": company,
					"entries": [
						{
							"serial_no": self.container_number,
							"qty": bundle_qty,
							"warehouse": self.yard,
						}
					],
				}
			)
			bundle.flags.ignore_permissions = True
			bundle.insert()
		except frappe.ValidationError:
			raise
		except Exception as e:
			frappe.log_error(frappe.get_traceback(), "EIR Serial Bundle Failed")
			frappe.throw(_("Error creating Serial and Batch Bundle: {0}").format(_exception_message(e)))

		stock_entry = frappe.new_doc("Stock Entry")
		stock_entry.company = company
		stock_entry.stock_entry_type = stock_type
		stock_entry.remarks = remarks or self._eir_stock_remarks()

		item_row = stock_entry.append("items", {})
		item_row.item_code = self.container_type
		item_row.qty = 1
		item_row.allow_zero_valuation_rate = 1
		item_row.use_serial_batch_fields = 1
		item_row.serial_no = self.container_number
		item_row.serial_and_batch_bundle = bundle.name

		if is_in:
			item_row.t_warehouse = self.yard
		else:
			item_row.s_warehouse = self.yard

		stock_entry.flags.ignore_permissions = True

		try:
			stock_entry.insert()
			stock_entry.submit()
		except frappe.ValidationError:
			raise
		except Exception as e:
			frappe.log_error(frappe.get_traceback(), "EIR Stock Entry Failed")
			frappe.throw(_("Error creating Stock Entry: {0}").format(_exception_message(e)))

		return stock_entry

	def cancel_stock_entry(self):
		if self.stock_entry_ref and frappe.db.exists("Stock Entry", self.stock_entry_ref):
			stock_entry = frappe.get_doc("Stock Entry", self.stock_entry_ref)
			if stock_entry.docstatus == 1:
				stock_entry.flags.ignore_permissions = True
				stock_entry.cancel()
				frappe.msgprint(
					_("Associated Stock Entry <b>{0}</b> cancelled.").format(stock_entry.name),
					alert=True,
				)

		bootstrap_name = frappe.db.get_value(
			"Stock Entry",
			{
				"remarks": self._bootstrap_receipt_remarks(),
				"stock_entry_type": "Material Receipt",
				"docstatus": 1,
			},
			"name",
		)
		if bootstrap_name:
			bootstrap = frappe.get_doc("Stock Entry", bootstrap_name)
			bootstrap.flags.ignore_permissions = True
			bootstrap.cancel()
			frappe.msgprint(
				_("Bootstrap Stock Entry <b>{0}</b> cancelled.").format(bootstrap.name),
				alert=True,
			)


EIR_CANCEL_REASONS = (
	"Container Change",
	"Route Change",
	"Container and Route Change",
	"Other",
)


def session_cancel_user():
	user = frappe.session.user
	if not user or user == "Guest":
		return None, None
	full_name = frappe.db.get_value("User", user, "full_name") or user
	return user, full_name


def normalize_eir_cancel_reason(reason: str | None, detail: str | None = None) -> tuple[str, str]:
	reason = (reason or "").strip()
	detail = (detail or "").strip()
	if not reason:
		frappe.throw(_("Cancel Reason is required."), title=_("Cancel Reason Required"))
	if reason not in EIR_CANCEL_REASONS:
		frappe.throw(_("Invalid Cancel Reason: {0}").format(reason))
	if reason == "Other" and not detail:
		frappe.throw(
			_("Please specify the cancel reason detail."),
			title=_("Cancel Reason Detail Required"),
		)
	if reason != "Other" and not detail:
		detail = ""
	return reason, detail


@frappe.whitelist()
def set_eir_cancel_reason(
	eir: str | None = None, cancel_reason: str | None = None, cancel_reason_detail: str | None = None
):
	eir = (eir or "").strip()
	if not eir:
		frappe.throw(_("EIR is required."))
	doc = frappe.get_doc("EIR", eir)
	doc.check_permission("write")
	if cint(doc.docstatus) != 1:
		frappe.throw(_("EIR must be submitted before it can be canceled."))
	reason, detail = normalize_eir_cancel_reason(cancel_reason, cancel_reason_detail)
	doc.db_set(
		{
			"cancel_reason": reason,
			"cancel_reason_detail": detail,
		},
		update_modified=False,
	)
	return {"cancel_reason": reason, "cancel_reason_detail": detail}


def _exception_message(exc):
	msg = frappe.as_unicode(exc)
	if msg:
		return msg
	if getattr(exc, "args", None) and exc.args:
		return frappe.as_unicode(exc.args[0])
	logs = getattr(frappe.local, "message_log", None) or []
	if logs:
		last = logs[-1]
		if isinstance(last, dict):
			return frappe.as_unicode(last.get("message") or last)
		return frappe.as_unicode(last)
	return _("Unknown error — check Error Log")


@frappe.whitelist()
def get_recent_containers(yard: str | None = None, limit: int = 10):
	yard = (yard or "").strip()
	limit = max(1, min(cint(limit) or 10, 20))
	filters = {
		"docstatus": 1,
		"container_number": ["is", "set"],
	}
	if yard:
		filters["yard"] = yard

	history = frappe.get_all(
		"EIR",
		filters=filters,
		fields=["container_number", "gate_pass_type", "container_type", "yard", "creation"],
		order_by="creation desc",
		limit_page_length=limit * 5,
	)

	seen = set()
	picked = []
	for row in history:
		container = (row.container_number or "").strip()
		if not container or container in seen:
			continue
		seen.add(container)
		picked.append(row)
		if len(picked) >= limit:
			break

	warehouses = {}
	if picked:
		for sn in frappe.get_all(
			"Serial No",
			filters={"name": ["in", [row.container_number for row in picked]]},
			fields=["name", "warehouse"],
		):
			warehouses[sn.name] = sn.warehouse

	results = []
	for row in picked:
		in_yard = bool(warehouses.get(row.container_number))
		results.append(
			{
				"container_number": row.container_number,
				"gate_pass_type": row.gate_pass_type,
				"container_type": row.container_type,
				"yard": row.yard,
				"suggested_type": "OUT" if in_yard else "IN",
				"label": "{} · {}".format(
					row.container_number,
					_("In yard") if in_yard else _("Not in yard"),
				),
			}
		)
	return results


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def container_number_query(doctype, txt, searchfield, start, page_len, filters):
	txt = (txt or "").strip()
	filters = filters or {}
	inbound = (filters.get("inbound_entry") or "").strip()
	inbound_clause = ""
	if inbound:
		inbound_clause = """
			and exists (
				select 1
				from `tabInbound Container` ic
				where ic.parenttype = 'Inbound Entry'
					and ic.parent = %(inbound)s
					and ic.container_number = sn.name
			)
		"""
	rows = frappe.db.sql(
		f"""
		select
			sn.name,
			sn.item_code,
			ifnull(sn.warehouse, '') as warehouse,
			ifnull(sn.status, '') as status,
			(
				select pw.name
				from `tabWaybill Container` wc
				inner join `tabProject Waybill` pw on pw.name = wc.parent
				where wc.parenttype = 'Project Waybill'
					and wc.container_number = sn.name
					and pw.docstatus < 2
				order by
					case
						when ifnull(pw.status, '') not in ('Delivered', 'Canceled') then 0
						else 1
					end,
					pw.modified desc
				limit 1
			) as waybill
		from `tabSerial No` sn
		where (
			sn.name like %(txt)s
			or sn.serial_no like %(txt)s
			or ifnull(sn.warehouse, '') like %(txt)s
			or sn.item_code like %(txt)s
		)
		{inbound_clause}
		order by
			case when ifnull(sn.warehouse, '') != '' then 0 else 1 end,
			sn.modified desc
		limit %(start)s, %(page_len)s
		""",
		{
			"txt": f"%{txt}%",
			"start": cint(start),
			"page_len": cint(page_len) or 20,
			"inbound": inbound,
		},
		as_dict=True,
	)

	results = []
	for row in rows:
		in_yard = bool(row.warehouse)
		parts = []
		if row.item_code:
			parts.append(row.item_code)
		if in_yard:
			parts.append(row.warehouse)
			parts.append(_("In yard"))
		else:
			parts.append(_("Not in yard"))
		if row.waybill:
			parts.append(row.waybill)
		results.append([row.name, " · ".join(parts)])
	return results


@frappe.whitelist()
def get_container_defaults(container_number: str | None = None):
	container = (container_number or "").strip()
	if not container:
		return {}

	result = frappe._dict(
		{
			"container_number": container,
			"container_type": None,
			"yard": None,
			"gate_pass_type": "IN",
			"customer": None,
			"transporter": None,
			"vehicle": None,
			"driver": None,
			"driver_name": None,
			"project_waybill": None,
			"destination": None,
		}
	)

	serial_doc = frappe.db.get_value(
		"Serial No",
		container,
		["name", "item_code", "warehouse", "status"],
		as_dict=True,
	)
	if serial_doc:
		if serial_doc.item_code in ("20DC", "40DC", "20HC", "40HC"):
			result.container_type = serial_doc.item_code
		if serial_doc.warehouse:
			result.yard = serial_doc.warehouse
			result.gate_pass_type = "OUT"
		else:
			result.gate_pass_type = "IN"

	waybill = _latest_waybill_for_container(container)
	if waybill:
		result.project_waybill = waybill.name
		result.project = (waybill.project or "").strip() or None
		result.customer = waybill.customer
		if result.project:
			project_customer = (frappe.db.get_value("Project", result.project, "customer") or "").strip()
			if project_customer:
				result.customer = project_customer
		result.transporter = waybill.transporter
		result.vehicle = waybill.vehicle
		result.driver = waybill.driver
		result.driver_name = waybill.driver_name
		result.destination = waybill.delivery_location or waybill.offloading_point or None
		if not result.container_type:
			ctype = frappe.db.get_value(
				"Waybill Container",
				{
					"parent": waybill.name,
					"parenttype": "Project Waybill",
					"container_number": container,
				},
				"container_type",
			)
			if ctype:
				result.container_type = ctype

	if not result.vehicle or not result.driver:
		last_eir = frappe.db.get_value(
			"EIR",
			{"container_number": container, "docstatus": 1},
			["vehicle", "driver", "driver_name", "transporter", "customer", "yard"],
			order_by="creation desc",
			as_dict=True,
		)
		if last_eir:
			result.vehicle = result.vehicle or last_eir.vehicle
			result.driver = result.driver or last_eir.driver
			result.driver_name = result.driver_name or last_eir.driver_name
			result.transporter = result.transporter or last_eir.transporter
			result.customer = result.customer or last_eir.customer
			if not result.yard and last_eir.yard and result.gate_pass_type == "OUT":
				result.yard = last_eir.yard

	if result.driver and not result.driver_name:
		result.driver_name = frappe.db.get_value("Driver", result.driver, "full_name")

	return result


def _latest_waybill_for_container(container: str):
	select_fields = [
		"pw.name",
		"pw.customer",
		"pw.project",
		"pw.transporter",
		"pw.vehicle",
		"pw.driver",
		"pw.driver_name",
		"pw.status",
		"pw.docstatus",
	]
	for optional in ("delivery_location", "offloading_point"):
		if frappe.db.has_column("Project Waybill", optional):
			select_fields.append(f"pw.{optional}")

	rows = frappe.db.sql(
		f"""
		select {", ".join(select_fields)}
		from `tabWaybill Container` wc
		inner join `tabProject Waybill` pw on pw.name = wc.parent
		where wc.parenttype = 'Project Waybill'
			and wc.container_number = %(container)s
			and pw.docstatus < 2
		order by
			case
				when ifnull(pw.status, '') not in ('Delivered', 'Canceled') then 0
				else 1
			end,
			pw.modified desc
		limit 1
		""",
		{"container": container},
		as_dict=True,
	)
	if not rows:
		return None
	row = rows[0]
	row.delivery_location = row.get("delivery_location")
	row.offloading_point = row.get("offloading_point")
	return row


def _following_in_remark(out_name: str) -> str:
	return _("Following OUT {0}").format(out_name)


def find_following_in(out_eir: str | None = None):
	out_eir = (out_eir or "").strip()
	if not out_eir:
		return None
	return frappe.db.exists(
		"EIR",
		{
			"gate_pass_type": "IN",
			"docstatus": ["<", 2],
			"remarks": ["like", f"%Following OUT {out_eir}%"],
		},
	)


@frappe.whitelist()
def get_following_in(out_eir: str | None = None):
	return find_following_in(out_eir)


@frappe.whitelist()
def create_following_in(out_eir: str | None = None, to_yard: str | None = None):
	out_eir = (out_eir or "").strip()
	to_yard = (to_yard or "").strip()
	if not out_eir:
		frappe.throw(_("OUT EIR is required."))

	out_doc = frappe.get_doc("EIR", out_eir)
	if out_doc.gate_pass_type != "OUT":
		frappe.throw(_("Only an OUT EIR can create a following IN."))
	if out_doc.docstatus != 1:
		frappe.throw(_("Submit the OUT EIR first."))
	if not out_doc.container_number:
		frappe.throw(_("OUT EIR has no container number."))
	if not to_yard:
		destination = (out_doc.destination or "").strip()
		if destination and frappe.db.exists("Warehouse", destination):
			to_yard = destination
	if not to_yard:
		frappe.throw(_("Please select the To yard for the following IN."))
	if not frappe.db.exists("Warehouse", to_yard):
		frappe.throw(_("To yard {0} is not a valid Warehouse.").format(to_yard))
	if to_yard == out_doc.yard:
		frappe.throw(_("To yard must be different from the OUT From yard."))

	existing = find_following_in(out_doc.name)
	if existing:
		return existing

	in_doc = frappe.new_doc("EIR")
	in_doc.gate_pass_type = "IN"
	in_doc.container_number = out_doc.container_number
	in_doc.container_type = out_doc.container_type
	in_doc.customer = out_doc.customer
	in_doc.transporter = out_doc.transporter
	in_doc.vehicle = out_doc.vehicle
	in_doc.driver = out_doc.driver
	in_doc.yard = to_yard
	in_doc.gate_in_time = now_datetime()
	in_doc.gate_out_time = None
	in_doc.days_in_yard = 0
	in_doc.remarks = _following_in_remark(out_doc.name)
	in_doc.flags.ignore_permissions = True
	in_doc.insert()
	return in_doc.name


def _following_out_remark(in_name: str) -> str:
	return _("Following IN {0}").format(in_name)


def find_following_out(in_eir: str | None = None):
	in_eir = (in_eir or "").strip()
	if not in_eir:
		return None
	return frappe.db.exists(
		"EIR",
		{
			"gate_pass_type": "OUT",
			"docstatus": ["<", 2],
			"remarks": ["like", f"%Following IN {in_eir}%"],
		},
	)


@frappe.whitelist()
def get_following_out(in_eir: str | None = None):
	return find_following_out(in_eir)


@frappe.whitelist()
def create_following_out(in_eir: str | None = None, destination: str | None = None):
	in_eir = (in_eir or "").strip()
	destination = (destination or "").strip()
	if not in_eir:
		frappe.throw(_("IN EIR is required."))

	in_doc = frappe.get_doc("EIR", in_eir)
	if in_doc.gate_pass_type != "IN":
		frappe.throw(_("Only an IN EIR can create a following OUT."))
	if in_doc.docstatus != 1:
		frappe.throw(_("Submit the IN EIR first."))
	if not in_doc.container_number:
		frappe.throw(_("IN EIR has no container number."))
	if not in_doc.yard:
		frappe.throw(_("IN EIR has no yard."))
	if not destination:
		frappe.throw(_("Please select the To yard for the following OUT."))
	if not frappe.db.exists("Warehouse", destination):
		frappe.throw(_("To yard {0} is not a valid Warehouse.").format(destination))
	if destination == in_doc.yard:
		frappe.throw(_("To yard must be different from the IN yard."))

	existing = find_following_out(in_doc.name)
	if existing:
		return existing

	out_doc = frappe.new_doc("EIR")
	out_doc.gate_pass_type = "OUT"
	out_doc.container_number = in_doc.container_number
	out_doc.container_type = in_doc.container_type
	out_doc.customer = in_doc.customer
	out_doc.transporter = in_doc.transporter
	out_doc.vehicle = in_doc.vehicle
	out_doc.driver = in_doc.driver
	out_doc.yard = in_doc.yard
	out_doc.destination = destination
	out_doc.gate_out_time = now_datetime()
	out_doc.gate_in_time = in_doc.gate_in_time
	if out_doc.gate_in_time and out_doc.gate_out_time:
		out_doc.days_in_yard = max(
			0, date_diff(getdate(out_doc.gate_out_time), getdate(out_doc.gate_in_time))
		)
	else:
		out_doc.days_in_yard = 0
	out_doc.remarks = _following_out_remark(in_doc.name)
	out_doc.insert()
	return out_doc.name


@frappe.whitelist()
def get_inbound_summary(
	inbound_entry: str | None = None,
	container_number: str | None = None,
):
	inbound_entry = (inbound_entry or "").strip()
	container_number = (container_number or "").strip()
	if not inbound_entry:
		return None
	if not frappe.db.exists("Inbound Entry", inbound_entry):
		return None

	doc = frappe.get_doc("Inbound Entry", inbound_entry)
	from fleeto.fleeto.doctype.inbound_entry.inbound_entry import count_inbound_containers

	counts = count_inbound_containers(doc.get("containers") or [])
	container_status = None
	container_size = None
	for row in doc.get("containers") or []:
		if (row.container_number or "").strip().upper() != container_number.upper():
			continue
		container_status = (row.status or "Expected").strip()
		container_size = (row.size or "").strip() or None
		break

	eta = doc.eta
	days_left = None
	if eta:
		days_left = date_diff(getdate(eta), getdate())

	return {
		"name": doc.name,
		"project": doc.project,
		"line": doc.line,
		"agent": doc.agent,
		"vessel_name": doc.vessel_name,
		"voyage": doc.voyage,
		"eta": eta,
		"days_left": days_left,
		"received": counts["received"],
		"remaining": counts["remaining"],
		"docstatus": cint(doc.docstatus),
		"container_status": container_status,
		"container_size": container_size,
	}


@frappe.whitelist()
def find_inbound_for_container(container_number: str | None = None):
	container_number = (container_number or "").strip()
	if not container_number:
		return None
	if not frappe.db.exists("DocType", "Inbound Container"):
		return None

	row = frappe.db.sql(
		"""
		select ic.parent, ic.size, ic.status
		from `tabInbound Container` ic
		inner join `tabInbound Entry` ie on ie.name = ic.parent
		where ic.parenttype = 'Inbound Entry'
			and ic.container_number = %s
			and ie.docstatus = 1
		order by
			case when ifnull(ic.status, 'Expected') = 'Expected' then 0 else 1 end,
			ie.modified desc
		limit 1
		""",
		(container_number,),
		as_dict=True,
	)
	if not row:
		return None
	return {
		"inbound_entry": row[0].parent,
		"size": (row[0].size or "").strip() or None,
		"status": (row[0].status or "Expected").strip(),
	}


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def inbound_entry_query(doctype, txt, searchfield, start, page_len, filters):
	txt = (txt or "").strip()
	start = cint(start)
	page_len = cint(page_len) or 20

	conditions = ["ie.docstatus < 2"]
	values = {}

	if txt:
		conditions.append(
			"""(
				ie.name like %(txt)s
				or ifnull(ie.project, '') like %(txt)s
				or ifnull(ie.line, '') like %(txt)s
				or ifnull(ie.vessel_name, '') like %(txt)s
				or ifnull(ie.voyage, '') like %(txt)s
			)"""
		)
		values["txt"] = f"%{txt}%"

	where_sql = " and ".join(conditions)
	return frappe.db.sql(
		f"""
		select ie.name, ie.project, ie.line, ie.vessel_name, ie.eta
		from `tabInbound Entry` ie
		where {where_sql}
		order by ie.modified desc
		limit %(start)s, %(page_len)s
		""",
		{**values, "start": start, "page_len": page_len},
	)


@frappe.whitelist()
def get_last_gate_in(
	container_number: str | None = None,
	yard: str | None = None,
	exclude: str | None = None,
	gate_out_time: str | None = None,
):
	container_number = (container_number or "").strip()
	yard = (yard or "").strip()
	if not container_number or not yard:
		return None

	filters = {
		"container_number": container_number,
		"yard": yard,
		"gate_pass_type": "IN",
		"docstatus": 1,
	}
	exclude = (exclude or "").strip()
	if exclude and not exclude.startswith("new-"):
		filters["name"] = ["!=", exclude]

	fields = ["name", "gate_in_time", "customer"]
	if frappe.db.has_column("EIR", "inbound_entry"):
		fields.append("inbound_entry")
	if frappe.db.has_column("EIR", "project"):
		fields.append("project")
	for fieldname in ("yard_block", "yard_row", "yard_bay", "yard_tier", "yard_location"):
		if frappe.db.has_column("EIR", fieldname):
			fields.append(fieldname)
	row = frappe.db.get_value(
		"EIR",
		filters,
		fields,
		order_by="gate_in_time desc, creation desc",
		as_dict=True,
	)
	if not row or not row.gate_in_time:
		return None

	out_dt = get_datetime(gate_out_time) if gate_out_time else now_datetime()
	return {
		"gate_in_time": row.gate_in_time,
		"days_in_yard": max(0, date_diff(getdate(out_dt), getdate(row.gate_in_time))),
		"customer": _customer_from_in_row(row),
		"project": _project_from_in_row(row),
		"yard_block": row.get("yard_block"),
		"yard_row": cint(row.get("yard_row")),
		"yard_bay": cint(row.get("yard_bay")),
		"yard_tier": cint(row.get("yard_tier")),
		"yard_location": row.get("yard_location"),
	}


def _customer_from_in_row(row):
	if not row:
		return ""
	customer = (row.get("customer") if hasattr(row, "get") else row.customer) or ""
	customer = cstr(customer).strip()
	if customer:
		return customer
	inbound = ""
	if hasattr(row, "get"):
		inbound = (row.get("inbound_entry") or "").strip()
	else:
		inbound = (getattr(row, "inbound_entry", None) or "").strip()
	if not inbound or not frappe.db.exists("DocType", "Inbound Entry"):
		return ""
	project = (frappe.db.get_value("Inbound Entry", inbound, "project") or "").strip()
	if project:
		project_customer = (frappe.db.get_value("Project", project, "customer") or "").strip()
		if project_customer:
			return project_customer
	return (frappe.db.get_value("Inbound Entry", inbound, "agent") or "").strip()


def _project_from_in_row(row):
	if not row:
		return ""
	if hasattr(row, "get"):
		project = (row.get("project") or "").strip()
		inbound = (row.get("inbound_entry") or "").strip()
	else:
		project = (getattr(row, "project", None) or "").strip()
		inbound = (getattr(row, "inbound_entry", None) or "").strip()
	if project:
		return project
	if not inbound or not frappe.db.exists("DocType", "Inbound Entry"):
		return ""
	return (frappe.db.get_value("Inbound Entry", inbound, "project") or "").strip()


@frappe.whitelist()
def suggest_stay_tariff(
	customer: str | None = None,
	container_type: str | None = None,
	yard: str | None = None,
	on_date: str | None = None,
	project: str | None = None,
	days_in_yard: int | None = None,
	project_waybill: str | None = None,
	inbound_entry: str | None = None,
):
	project = (project or "").strip()
	if not project:
		waybill = (project_waybill or "").strip()
		if waybill and frappe.db.exists("Project Waybill", waybill):
			project = (frappe.db.get_value("Project Waybill", waybill, "project") or "").strip()
		elif (inbound_entry or "").strip() and frappe.db.exists("DocType", "Inbound Entry"):
			project = (frappe.db.get_value("Inbound Entry", inbound_entry.strip(), "project") or "").strip()

	on_date = getdate(on_date) if on_date else getdate()
	tariff = find_stay_tariff(
		customer,
		container_type,
		yard,
		on_date,
		project=project,
	)
	if not tariff:
		return None
	lines, total = calculate_stay_charge(cint(days_in_yard), tariff.slabs)
	return {
		"name": tariff.name,
		"currency": tariff.currency,
		"lolo": flt(tariff.lolo),
		"stay_charge_total": total,
		"lines": lines,
	}


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def stay_tariff_query(doctype, txt, searchfield, start, page_len, filters):
	filters = filters or {}
	customer = (filters.get("customer") or "").strip()
	project = (filters.get("project") or "").strip()
	container_type = (filters.get("container_type") or "").strip()
	yard = (filters.get("yard") or "").strip()
	txt = (txt or "").strip()
	start = cint(start)
	page_len = cint(page_len) or 20

	conditions = ["t.docstatus = 1"]
	values = {}
	if txt:
		conditions.append(
			"""(
				t.name like %(txt)s
				or ifnull(t.customer, '') like %(txt)s
				or ifnull(t.project, '') like %(txt)s
			)"""
		)
		values["txt"] = f"%{txt}%"
	if customer:
		conditions.append("(ifnull(t.customer, '') = '' or t.customer = %(customer)s)")
		values["customer"] = customer
	if project:
		conditions.append("(ifnull(t.project, '') = '' or t.project = %(project)s)")
		values["project"] = project
	if container_type:
		conditions.append("(ifnull(t.container_type, '') = '' or t.container_type = %(container_type)s)")
		values["container_type"] = container_type
	if yard:
		conditions.append("(ifnull(t.yard, '') = '' or t.yard = %(yard)s)")
		values["yard"] = yard

	where_sql = " and ".join(conditions)
	return frappe.db.sql(
		f"""
		select t.name, t.customer, t.project, t.container_type, t.yard
		from `tabContainer Stay Tariff` t
		where {where_sql}
		order by
			case when ifnull(t.customer, '') = %(customer_rank)s then 0 else 1 end,
			case when ifnull(t.project, '') = %(project_rank)s then 0 else 1 end,
			t.valid_from desc,
			t.modified desc
		limit %(start)s, %(page_len)s
		""",
		{
			**values,
			"customer_rank": customer,
			"project_rank": project,
			"start": start,
			"page_len": page_len,
		},
	)


@frappe.whitelist()
def driver_for_vehicle(vehicle=None):
	vehicle = (vehicle or "").strip()
	if not vehicle or not frappe.db.exists("Vehicle", vehicle):
		return {}
	if _vehicle_is_outsourced(vehicle):
		return _driver_from_outsource_import(vehicle)
	return _driver_from_truck_assignment(vehicle)


def _vehicle_is_outsourced(vehicle):
	if not frappe.get_meta("Vehicle").has_field("custom_owner"):
		return False
	owner = (frappe.db.get_value("Vehicle", vehicle, "custom_owner") or "").strip()
	if not owner or not frappe.db.exists("DocType", "Vehicles Owner"):
		return False
	return bool(frappe.db.get_value("Vehicles Owner", owner, "third_party"))


def _driver_from_outsource_import(vehicle):
	rows = frappe.db.sql(
		"""
		SELECT item.driver
		FROM `tabFleet Outsource Transport Import Item` item
		INNER JOIN `tabFleet Outsource Transport Import` imp ON imp.name = item.parent
		WHERE item.parenttype = 'Fleet Outsource Transport Import'
			AND item.vehicle = %(vehicle)s
			AND IFNULL(item.driver, '') != ''
			AND IFNULL(item.import_status, '') != 'Error'
			AND imp.status = 'Imported'
			AND imp.docstatus < 2
		ORDER BY
			COALESCE(item.imported_date, imp.import_date) DESC,
			COALESCE(item.imported_time, imp.import_time) DESC,
			imp.creation DESC,
			item.idx DESC
		LIMIT 1
		""",
		{"vehicle": vehicle},
		as_dict=1,
	)
	if not rows:
		return {}
	return {"driver": rows[0].driver}


def _driver_from_truck_assignment(vehicle):
	driver = frappe.db.get_value(
		"Fleet Truck Driver Assign",
		{"vehicle": vehicle, "status": "Active"},
		"driver",
		order_by="modified desc",
	)
	if not driver:
		return {}
	return {"driver": driver}
