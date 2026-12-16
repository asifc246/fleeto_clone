# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, get_datetime, now_datetime

from fleeto.fleeto.doctype.eir.eir import compose_yard_slot, yard_slot_conflict_message


class YardMove(Document):
	def validate(self):
		open_in = self._resolve_open_in()
		self.open_in_eir = open_in.name
		self.container_type = open_in.container_type
		self.customer = open_in.customer
		if self.docstatus == 0:
			self._snapshot_from_block(open_in)
		self._compose_to_block()
		self._assert_block_changed()
		self._assert_no_other_draft(open_in.name)
		if not self.move_time:
			self.move_time = now_datetime()

	def before_submit(self):
		open_in = self._resolve_open_in()
		if open_in.name != (self.open_in_eir or "").strip():
			frappe.throw(_("Open IN EIR changed. Save again before submit."))
		self._snapshot_from_block(open_in)
		self._compose_to_block()
		self._assert_block_changed()

	def on_submit(self):
		self._apply_slot_to_open_in(
			self.to_yard_block, self.to_yard_row, self.to_yard_bay, self.to_yard_tier, self.to_yard_location
		)

	def before_cancel(self):
		self._assert_can_cancel()

	def on_cancel(self):
		self._assert_open_in_still_at_to()
		self._apply_slot_to_open_in(
			self.from_yard_block,
			self.from_yard_row,
			self.from_yard_bay,
			self.from_yard_tier,
			self.from_yard_location,
		)

	def _resolve_open_in(self):
		row = find_open_in_row(self.container_number, self.yard)
		if not row:
			frappe.throw(
				_("Container {0} is not in yard {1} (no open IN EIR).").format(
					(self.container_number or "").strip(),
					(self.yard or "").strip(),
				)
			)
		return row

	def _snapshot_from_block(self, open_in):
		self.from_yard_block = open_in.yard_block
		self.from_yard_row = cint(open_in.yard_row)
		self.from_yard_bay = cint(open_in.yard_bay)
		self.from_yard_tier = cint(open_in.yard_tier)
		self.from_yard_location = open_in.yard_location

	def _compose_to_block(self):
		block = (self.to_yard_block or "").strip()
		row = cint(self.to_yard_row)
		bay = cint(self.to_yard_bay)
		tier = cint(self.to_yard_tier)
		if not (block and row and bay and tier):
			frappe.throw(_("To Block, Row, Bay, and Tier are all required."))
		slot = compose_yard_slot(self.yard, block, row, bay, tier, self.container_type)
		self.to_yard_block = slot["yard_block"]
		self.to_yard_row = slot["yard_row"]
		self.to_yard_bay = slot["yard_bay"]
		self.to_yard_tier = slot["yard_tier"]
		self.to_yard_location = slot["yard_location"]
		message = yard_slot_conflict_message(
			self.yard,
			self.to_yard_block,
			self.to_yard_row,
			self.to_yard_bay,
			self.to_yard_tier,
			self.container_type,
			self.open_in_eir,
		)
		if message:
			frappe.throw(message)

	def _assert_block_changed(self):
		if (
			(self.from_yard_block or "").strip() == (self.to_yard_block or "").strip()
			and cint(self.from_yard_row) == cint(self.to_yard_row)
			and cint(self.from_yard_bay) == cint(self.to_yard_bay)
			and cint(self.from_yard_tier) == cint(self.to_yard_tier)
		):
			frappe.throw(_("To slot must be different from the current slot."))

	def _assert_no_other_draft(self, open_in_name):
		exclude = ""
		if not self.is_new() and not (self.name or "").startswith("new-"):
			exclude = self.name
		other = frappe.db.sql(
			"""
			select name
			from `tabYard Move`
			where open_in_eir = %(open_in)s
				and docstatus = 0
				and (%(exclude)s = '' or name != %(exclude)s)
			limit 1
			""",
			{"open_in": open_in_name, "exclude": exclude},
		)
		if other:
			frappe.throw(
				_("Draft Yard Move {0} already exists for EIR {1}.").format(other[0][0], open_in_name)
			)

	def _assert_can_cancel(self):
		open_in = (self.open_in_eir or "").strip()
		if not open_in:
			return
		later = frappe.db.sql(
			"""
			select name
			from `tabYard Move`
			where open_in_eir = %(open_in)s
				and docstatus = 1
				and name != %(exclude)s
				and creation > %(creation)s
			order by creation asc
			limit 1
			""",
			{
				"open_in": open_in,
				"exclude": self.name,
				"creation": get_datetime(self.creation) if self.creation else now_datetime(),
			},
		)
		if later:
			frappe.throw(_("Cancel Yard Move {0} first before cancelling this move.").format(later[0][0]))

	def _assert_open_in_still_at_to(self):
		row = find_open_in_row(self.container_number, self.yard)
		if not row:
			frappe.throw(
				_("Container {0} is no longer in yard {1}; cannot restore the block.").format(
					(self.container_number or "").strip(),
					(self.yard or "").strip(),
				)
			)
		if row.name != (self.open_in_eir or "").strip():
			frappe.throw(
				_("Open IN EIR changed from {0} to {1}; cannot restore the block.").format(
					self.open_in_eir, row.name
				)
			)
		if (
			(row.yard_block or "").strip() != (self.to_yard_block or "").strip()
			or cint(row.yard_row) != cint(self.to_yard_row)
			or cint(row.yard_bay) != cint(self.to_yard_bay)
			or cint(row.yard_tier) != cint(self.to_yard_tier)
		):
			frappe.throw(
				_("EIR {0} is no longer at {1}.").format(row.name, self.to_yard_location or self.to_yard_block)
			)

	def _apply_slot_to_open_in(self, block, row, bay, tier, location):
		open_in = (self.open_in_eir or "").strip()
		if not open_in:
			frappe.throw(_("Open IN EIR is missing."))
		if not frappe.db.has_column("EIR", "yard_block"):
			frappe.throw(_("EIR Block field is missing. Run migrate, then try again."))
		values = {
			"yard_block": (block or "").strip() or None,
			"yard_location": (location or "").strip() or None,
		}
		if frappe.db.has_column("EIR", "yard_row"):
			values.update(
				{
					"yard_row": cint(row) or 0,
					"yard_bay": cint(bay) or 0,
					"yard_tier": cint(tier) or 0,
				}
			)
		frappe.db.set_value("EIR", open_in, values, update_modified=True)


def find_open_in_row(container, yard):
	container = (container or "").strip()
	yard = (yard or "").strip()
	if not container or not yard:
		return None
	if not frappe.db.has_column("EIR", "yard_block"):
		return None
	slot_cols = ""
	if frappe.db.has_column("EIR", "yard_row"):
		slot_cols = ", e.yard_row, e.yard_bay, e.yard_tier"
	rows = frappe.db.sql(
		f"""
		select
			e.name,
			e.container_type,
			e.customer,
			e.yard_block,
			e.yard_location
			{slot_cols}
		from `tabEIR` e
		where e.container_number = %(container)s
			and e.yard = %(yard)s
			and e.gate_pass_type = 'IN'
			and e.docstatus = 1
			and not exists (
				select 1
				from `tabEIR` o
				where o.container_number = e.container_number
					and o.yard = e.yard
					and o.gate_pass_type = 'OUT'
					and o.docstatus = 1
					and o.creation > e.creation
					and not exists (
						select 1
						from `tabEIR` mid
						where mid.container_number = e.container_number
							and mid.yard = e.yard
							and mid.gate_pass_type = 'IN'
							and mid.docstatus = 1
							and mid.name != e.name
							and mid.creation > e.creation
							and mid.creation < o.creation
					)
			)
		order by e.creation desc
		limit 1
		""",
		{"container": container, "yard": yard},
		as_dict=True,
	)
	return rows[0] if rows else None


@frappe.whitelist()
def get_open_in_for_move(container=None, yard=None):
	if not frappe.has_permission("Yard Move", "read") and not frappe.has_permission("EIR", "read"):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	row = find_open_in_row(container, yard)
	if not row:
		return None
	return {
		"name": row.name,
		"container_type": row.container_type,
		"customer": row.customer,
		"yard_block": row.yard_block,
		"yard_row": cint(row.get("yard_row")),
		"yard_bay": cint(row.get("yard_bay")),
		"yard_tier": cint(row.get("yard_tier")),
		"yard_location": row.yard_location,
	}
