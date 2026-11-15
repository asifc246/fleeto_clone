import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, cstr


class ReleaseOrder(Document):
	def validate(self):
		self._guard_released_quantity_rows()
		self._normalize_quantities()
		self._sync_released_containers()
		self._update_counts()

	def before_update_after_submit(self):
		self._sync_released_containers()

	def before_cancel(self):
		if not frappe.db.has_column("EIR", "release_order"):
			return
		linked = frappe.db.count(
			"EIR",
			{"release_order": self.name, "gate_pass_type": "OUT", "docstatus": 1},
		)
		if cint(linked) > 0:
			frappe.throw(
				_("Cannot cancel Release Order {0}: {1} submitted OUT EIR(s) are linked.").format(
					self.name, linked
				)
			)

	def _guard_released_quantity_rows(self):
		if self.is_new():
			return
		old_rows = frappe.get_all(
			"Release Order Qty",
			filters={"parent": self.name, "parenttype": "Release Order"},
			fields=["name", "size", "equipment_type", "released_qty", "booked_qty"],
		)
		if not old_rows:
			return
		old_by_name = {row.name: row for row in old_rows}
		current_names = set()
		for row in self.get("quantities") or []:
			if row.name:
				current_names.add(row.name)
			old = old_by_name.get(row.name) if row.name else None
			released = max(cint(row.released_qty), cint(old.released_qty) if old else 0)
			if released <= 0:
				continue
			if old:
				if (row.size or "").strip() != (old.size or "").strip():
					frappe.throw(
						_("Cannot change size for {0} · {1}: containers already released.").format(
							old.size, old.equipment_type or "BOX"
						)
					)
				old_type = (old.equipment_type or "").strip() or "BOX"
				new_type = (row.equipment_type or "").strip() or "BOX"
				if new_type != old_type:
					frappe.throw(
						_("Cannot change type for {0} · {1}: containers already released.").format(
							old.size, old_type
						)
					)
			if cint(row.booked_qty) < released:
				frappe.throw(
					_("Booked qty for {0} · {1} cannot be less than released ({2}).").format(
						row.size or (old.size if old else "?"),
						(row.equipment_type or "").strip() or "BOX",
						released,
					)
				)

		for old in old_rows:
			if cint(old.released_qty) <= 0:
				continue
			if old.name not in current_names:
				frappe.throw(
					_("Cannot delete {0} · {1}: {2} container(s) already released.").format(
						old.size,
						(old.equipment_type or "").strip() or "BOX",
						cint(old.released_qty),
					)
				)

	def _normalize_quantities(self):
		seen = set()
		for row in self.get("quantities") or []:
			size = (row.size or "").strip()
			eq_type = (row.equipment_type or "").strip() or "BOX"
			row.size = size
			row.equipment_type = eq_type
			row.booked_qty = max(0, cint(row.booked_qty))
			row.released_qty = max(0, cint(row.released_qty))
			if row.released_qty > row.booked_qty:
				frappe.throw(
					_("Booked qty for {0} · {1} cannot be less than released ({2}).").format(
						size, eq_type, row.released_qty
					)
				)
			row.balance_qty = max(0, cint(row.booked_qty) - cint(row.released_qty))
			key = (size, eq_type)
			if size and key in seen:
				frappe.throw(_("Duplicate quantity row for {0} · {1}.").format(size, eq_type))
			if size:
				seen.add(key)
			if row.booked_qty <= 0:
				frappe.throw(_("Booked qty must be greater than zero in row {0}.").format(row.idx))

	def _update_counts(self):
		booked = 0
		released = 0
		for row in self.get("quantities") or []:
			booked += cint(row.booked_qty)
			released += cint(row.released_qty)
			row.balance_qty = max(0, cint(row.booked_qty) - cint(row.released_qty))
		self.booked_count = booked
		self.released_count = released
		self.balance_count = max(0, booked - released)

	def _sync_released_containers(self):
		if self.is_new() or not self.meta.has_field("containers"):
			return
		if not frappe.db.table_exists("Release Order Container"):
			return
		if not frappe.db.has_column("EIR", "release_order"):
			return
		if self.get("containers") is None:
			self.set("containers", [])
		wanted = _released_container_rows(self.name)
		current = [
			(
				(row.container_number or "").strip(),
				(row.size or "").strip(),
				(row.eir or "").strip(),
				cstr(row.gate_out_time)[:19],
			)
			for row in (self.get("containers") or [])
		]
		incoming = [
			(
				(row.container_number or "").strip(),
				(row.container_type or "").strip(),
				(row.name or "").strip(),
				cstr(row.gate_out_time)[:19],
			)
			for row in wanted
		]
		if current == incoming:
			return
		self.set("containers", [])
		for row in wanted:
			self.append(
				"containers",
				{
					"container_number": row.container_number,
					"size": (row.container_type or "").strip(),
					"eir": row.name,
					"gate_out_time": row.gate_out_time,
				},
			)


def refresh_release_order_counts(release_order: str | None = None):
	release_order = (release_order or "").strip()
	if not release_order or not frappe.db.exists("Release Order", release_order):
		return
	doc = frappe.get_doc("Release Order", release_order)
	released_by_size = _count_released_eirs(release_order)
	used = {}
	for row in doc.get("quantities") or []:
		size = (row.size or "").strip()
		already = cint(used.get(size) or 0)
		total_for_size = cint(released_by_size.get(size) or 0)
		remaining = max(0, total_for_size - already)
		assign = min(cint(row.booked_qty), remaining)
		row.released_qty = assign
		row.balance_qty = max(0, cint(row.booked_qty) - assign)
		used[size] = already + assign
	doc._sync_released_containers()
	doc._update_counts()
	doc.flags.ignore_validate_update_after_submit = True
	doc.save(ignore_permissions=True)


def _count_released_eirs(release_order: str):
	if not frappe.db.has_column("EIR", "release_order"):
		return {}
	rows = frappe.db.sql(
		"""
		select ifnull(container_type, '') as size, count(*) as qty
		from `tabEIR`
		where release_order = %(release_order)s
			and gate_pass_type = 'OUT'
			and docstatus = 1
		group by ifnull(container_type, '')
		""",
		{"release_order": release_order},
		as_dict=True,
	)
	out = {}
	for row in rows:
		size = (row.size or "").strip()
		if size:
			out[size] = cint(row.qty)
	return out


def _released_container_rows(release_order: str):
	if not frappe.db.has_column("EIR", "release_order"):
		return []
	return frappe.db.sql(
		"""
		select name, container_number, container_type, gate_out_time
		from `tabEIR`
		where release_order = %(release_order)s
			and gate_pass_type = 'OUT'
			and docstatus = 1
			and ifnull(container_number, '') != ''
		order by ifnull(gate_out_time, creation) asc, creation asc
		""",
		{"release_order": release_order},
		as_dict=True,
	)


def assert_release_order_balance(release_order: str, container_type: str, exclude_eir: str | None = None):
	release_order = (release_order or "").strip()
	container_type = (container_type or "").strip()
	exclude_eir = (exclude_eir or "").strip()
	if not release_order or not container_type:
		return
	if not frappe.db.exists("Release Order", release_order):
		frappe.throw(_("Release Order {0} not found.").format(release_order))

	doc = frappe.get_doc("Release Order", release_order)
	if cint(doc.docstatus) != 1:
		frappe.throw(_("Release Order {0} must be submitted.").format(release_order))

	booked = 0
	for row in doc.get("quantities") or []:
		if (row.size or "").strip() == container_type:
			booked += cint(row.booked_qty)

	if booked <= 0:
		frappe.throw(
			_("No booked quantity for size {0} on Release Order {1}.").format(container_type, release_order)
		)

	filters = {
		"release_order": release_order,
		"gate_pass_type": "OUT",
		"docstatus": 1,
		"container_type": container_type,
	}
	if exclude_eir and not exclude_eir.startswith("new-"):
		filters["name"] = ["!=", exclude_eir]

	released = cint(frappe.db.count("EIR", filters))
	if released >= booked:
		frappe.throw(
			_("No balance left for {0} on Release Order {1} ({2}/{3}).").format(
				container_type, release_order, released, booked
			)
		)


@frappe.whitelist()
def get_release_order_summary(release_order: str | None = None):
	release_order = (release_order or "").strip()
	if not release_order or not frappe.db.exists("Release Order", release_order):
		return None
	doc = frappe.get_doc("Release Order", release_order)
	return {
		"name": doc.name,
		"release_order_no": doc.release_order_no,
		"line": doc.line,
		"shipper": doc.shipper,
		"vessel_name": doc.vessel_name,
		"voyage": doc.voyage,
		"fta": doc.fta,
		"destination": doc.destination,
		"booked": cint(doc.booked_count),
		"released": cint(doc.released_count),
		"balance": cint(doc.balance_count),
		"docstatus": cint(doc.docstatus),
		"quantities": [
			{
				"size": row.size,
				"equipment_type": row.equipment_type,
				"booked_qty": cint(row.booked_qty),
				"released_qty": cint(row.released_qty),
				"balance_qty": cint(row.balance_qty),
			}
			for row in (doc.get("quantities") or [])
		],
		"containers": [
			{
				"container_number": row.container_number,
				"size": row.size,
				"eir": row.eir,
			}
			for row in (doc.get("containers") or [])
		]
		if doc.meta.has_field("containers")
		else [],
	}


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def release_order_query(doctype, txt, searchfield, start, page_len, filters):
	filters = filters or {}
	container_type = (filters.get("container_type") or "").strip()
	line = (filters.get("line") or "").strip()
	txt = (txt or "").strip()
	start = cint(start)
	page_len = cint(page_len) or 20

	conditions = ["ro.docstatus = 1", "ifnull(ro.balance_count, 0) > 0"]
	values = {}

	if txt:
		conditions.append(
			"""(
				ro.name like %(txt)s
				or ifnull(ro.release_order_no, '') like %(txt)s
				or ifnull(ro.line, '') like %(txt)s
				or ifnull(ro.shipper, '') like %(txt)s
				or ifnull(ro.voyage, '') like %(txt)s
			)"""
		)
		values["txt"] = f"%{txt}%"

	if line:
		conditions.append("ro.line = %(line)s")
		values["line"] = line

	join_sql = ""
	if container_type:
		join_sql = """
			inner join `tabRelease Order Qty` rq
				on rq.parent = ro.name
				and rq.parenttype = 'Release Order'
				and rq.size = %(container_type)s
				and (ifnull(rq.booked_qty, 0) - ifnull(rq.released_qty, 0)) > 0
		"""
		values["container_type"] = container_type

	where_sql = " and ".join(conditions)
	return frappe.db.sql(
		f"""
		select ro.name, ro.release_order_no, ro.line, ro.voyage, ro.balance_count
		from `tabRelease Order` ro
		{join_sql}
		where {where_sql}
		order by ro.modified desc
		limit %(start)s, %(page_len)s
		""",
		{**values, "start": start, "page_len": page_len},
	)
