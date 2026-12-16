import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, getdate, now_datetime

CONTAINER_SIZES = ("20DC", "40DC", "20HC", "40HC")
INACTIVE_STATUSES = ("Expired", "Cancelled", "Removed")


class InboundEntry(Document):
	def insert(self, *args, **kwargs):
		self._prepare_container_serials()
		return super().insert(*args, **kwargs)

	def _save(self, *args, **kwargs):
		if not self.is_new():
			self._prepare_container_serials()
		return super()._save(*args, **kwargs)

	def before_validate(self):
		self._prepare_container_serials()

	def validate(self):
		self._validate_eta()
		self._validate_containers()
		self._update_container_counts()

	def _prepare_container_serials(self):
		self._fill_sizes_from_containers()
		self._ensure_container_serials()

	def _validate_eta(self):
		if not self.eta:
			frappe.throw(_("E.T.A. is required."))
		has_expected = any(
			(row.status or "Expected").strip() == "Expected" for row in (self.get("containers") or [])
		)
		if has_expected or cint(self.docstatus) == 0:
			_assert_eta_not_past(self.eta)

	def _fill_sizes_from_containers(self):
		for row in self.get("containers") or []:
			container = (row.container_number or "").strip()
			if not container:
				continue
			if not frappe.db.exists("Serial No", container):
				continue
			item_code = (frappe.db.get_value("Serial No", container, "item_code") or "").strip()
			if item_code in CONTAINER_SIZES:
				row.size = item_code

	def _ensure_container_serials(self):
		created = []
		for row in self.get("containers") or []:
			container = (row.container_number or "").strip()
			if not container:
				continue
			size = (row.size or "").strip()
			if frappe.db.exists("Serial No", container):
				existing = (frappe.db.get_value("Serial No", container, "item_code") or "").strip()
				if existing in CONTAINER_SIZES:
					row.size = existing
				continue
			if size not in CONTAINER_SIZES:
				frappe.throw(
					_(
						"Container {0} does not exist. Select Item Code (20DC / 40DC / 20HC / 40HC) in row {1}."
					).format(container, row.idx)
				)
			result = _ensure_container_serial(container, size)
			row.container_number = result["name"]
			row.size = result["item_code"]
			if cint(result.get("created")):
				created.append(f"{result['name']} ({result['item_code']})")

		if created and not frappe.flags.get("mute_messages"):
			frappe.msgprint(
				_("Created {0} container(s): {1}").format(len(created), ", ".join(created)),
				indicator="green",
				alert=True,
			)

	def _validate_containers(self):
		rows = self.get("containers") or []
		if not rows:
			frappe.throw(_("Add at least one container."))

		seen = set()
		for row in rows:
			if not (row.status or "").strip():
				row.status = "Expected"
			size = (row.size or "").strip()
			if size and size not in CONTAINER_SIZES:
				frappe.throw(
					_("Item Code must be one of {0} in row {1}.").format(", ".join(CONTAINER_SIZES), row.idx)
				)
			container = (row.container_number or "").strip()
			if not container:
				continue
			key = container.upper()
			if key in seen:
				frappe.throw(_("Container {0} is duplicated on this Inbound Entry.").format(container))
			seen.add(key)
			if not frappe.db.exists("Serial No", container):
				frappe.throw(
					_("Container {0} was not registered. Select Item Code in row {1} and save again.").format(
						container, row.idx
					)
				)

	def _update_container_counts(self):
		rows = self.get("containers") or []
		counts = count_inbound_containers(rows)
		self.received_count = counts["received"]
		self.remaining_count = counts["remaining"]
		if self.meta.has_field("container_qty"):
			self.container_qty = len(rows)


def count_inbound_containers(rows):
	received = 0
	remaining = 0
	for row in rows or []:
		if isinstance(row, dict):
			status = row.get("status")
		else:
			status = getattr(row, "status", None)
		status = (status or "Expected").strip()
		if status == "Received":
			received += 1
		elif status not in INACTIVE_STATUSES:
			remaining += 1
	return {"received": received, "remaining": remaining}


def _get_writable_inbound(inbound_entry: str):
	inbound_entry = (inbound_entry or "").strip()
	if not inbound_entry:
		frappe.throw(_("Inbound Entry is required."))
	doc = frappe.get_doc("Inbound Entry", inbound_entry)
	doc.check_permission("write")
	if cint(doc.docstatus) == 2:
		frappe.throw(_("Cancelled Inbound Entry cannot be changed."))
	return doc


def _rows_by_container(doc):
	out = {}
	for row in doc.get("containers") or []:
		container = (row.container_number or "").strip()
		if container:
			out[container.upper()] = row
	return out


def _sync_inbound_after_container_change(doc):
	doc._update_container_counts()
	doc.flags.ignore_validate_update_after_submit = True
	doc.save()
	return {
		"received": cint(doc.received_count),
		"remaining": cint(doc.remaining_count),
	}


def _empty_expected_targets(rows, size):
	exact = None
	blank = None
	wrong = []
	for row in rows or []:
		if (row.container_number or "").strip():
			continue
		if (row.status or "Expected").strip() != "Expected":
			continue
		row_size = (row.size or "").strip()
		if size and row_size == size and exact is None:
			exact = row
		elif not row_size and blank is None:
			blank = row
		elif row_size and row_size != size:
			wrong.append(row)
	return exact, blank, wrong


def _inbound_container_placement(doc, container_number, container_type=None):
	container_number = (container_number or "").strip()
	size = (container_type or "").strip()
	rows = doc.get("containers") or []
	qty = len(rows)
	for row in rows:
		if (row.container_number or "").strip().upper() == container_number.upper():
			return {"action": "exists", "qty": qty, "name": doc.name}
	exact, blank, wrong = _empty_expected_targets(rows, size)
	if exact or blank:
		return {"action": "fill", "qty": qty, "name": doc.name}
	if size in CONTAINER_SIZES and wrong:
		wrong_types = []
		for row in wrong:
			row_size = (row.size or "").strip()
			if row_size not in wrong_types:
				wrong_types.append(row_size)
		return {
			"action": "mismatch",
			"qty": qty,
			"name": doc.name,
			"container_type": size,
			"wrong_types": wrong_types,
		}
	if wrong:
		return {"action": "type_required", "qty": qty, "name": doc.name}
	return {"action": "increase", "qty": qty, "name": doc.name}


@frappe.whitelist()
def preview_inbound_container_placement(
	inbound_entry: str | None = None,
	container_number: str | None = None,
	container_type: str | None = None,
):
	inbound_entry = (inbound_entry or "").strip()
	container_number = (container_number or "").strip()
	if not inbound_entry or not container_number:
		return None
	if not frappe.db.exists("Inbound Entry", inbound_entry):
		return None
	doc = frappe.get_doc("Inbound Entry", inbound_entry)
	doc.check_permission("read")
	if cint(doc.docstatus) == 2:
		frappe.throw(_("Cancelled Inbound Entry cannot be changed."))
	return _inbound_container_placement(doc, container_number, container_type)


def _require_container_type_for_new_serial(container_number, size, inbound_name):
	if not frappe.db.exists("Serial No", container_number) and size not in CONTAINER_SIZES:
		frappe.throw(
			_("Select Container Type before adding {0} to {1}.").format(container_number, inbound_name)
		)


def _append_inbound_container(doc, container_number, size):
	_require_container_type_for_new_serial(container_number, size, doc.name)
	doc.append(
		"containers",
		{
			"container_number": container_number,
			"size": size if size in CONTAINER_SIZES else None,
			"status": "Expected",
		},
	)
	doc.flags.ignore_validate_update_after_submit = True
	doc.save()
	return {"action": "added", "qty": cint(doc.container_qty), "name": doc.name}


@frappe.whitelist()
def apply_inbound_container_from_eir(
	inbound_entry: str | None = None,
	container_number: str | None = None,
	container_type: str | None = None,
	allow_increase: int | str | None = 0,
	replace_type: int | str | None = 0,
):
	doc = _get_writable_inbound(inbound_entry)
	container_number = (container_number or "").strip()
	size = (container_type or "").strip()
	if not container_number:
		frappe.throw(_("Container Number is required."))
	placement = _inbound_container_placement(doc, container_number, size)
	if placement["action"] == "exists":
		return placement
	if placement["action"] == "increase":
		if not cint(allow_increase):
			return placement
		return _append_inbound_container(doc, container_number, size)
	if placement["action"] == "mismatch":
		if cint(replace_type):
			wrong = _empty_expected_targets(doc.get("containers") or [], size)[2]
			target = wrong[0] if wrong else None
			if not target:
				return placement
			_require_container_type_for_new_serial(container_number, size, doc.name)
			target.container_number = container_number
			target.size = size
			doc.flags.ignore_validate_update_after_submit = True
			doc.save()
			return {"action": "replaced", "qty": cint(doc.container_qty), "name": doc.name}
		if cint(allow_increase):
			return _append_inbound_container(doc, container_number, size)
		return placement
	row_name = assign_inbound_container_from_eir(doc.name, container_number, size)
	return {"action": "filled", "qty": placement["qty"], "name": doc.name, "row": row_name}


def assign_inbound_container_from_eir(inbound, container_number, container_type=None):
	inbound = (inbound or "").strip()
	container_number = (container_number or "").strip()
	if not inbound or not container_number or cint(
		frappe.db.get_value("Inbound Entry", inbound, "docstatus")
	) == 2:
		return None
	existing = frappe.db.get_value(
		"Inbound Container",
		{
			"parent": inbound,
			"parenttype": "Inbound Entry",
			"container_number": container_number,
		},
		"name",
	)
	if existing:
		return existing
	rows = frappe.get_all(
		"Inbound Container",
		filters={"parent": inbound, "parenttype": "Inbound Entry"},
		fields=["name", "container_number", "size", "status", "idx"],
		order_by="idx asc",
	)
	size = (container_type or "").strip()
	exact, blank, _wrong = _empty_expected_targets(rows, size)
	target = exact or blank
	if not target:
		return None
	values = {"container_number": container_number}
	if not (target.size or "").strip() and size in CONTAINER_SIZES:
		values["size"] = size
	frappe.db.set_value("Inbound Container", target.name, values, update_modified=False)
	return target.name


def refresh_inbound_entry_counts(inbound_entry: str | None = None):
	inbound_entry = (inbound_entry or "").strip()
	if not inbound_entry:
		return None
	if not frappe.db.has_column("Inbound Entry", "received_count"):
		return None
	rows = frappe.get_all(
		"Inbound Container",
		filters={"parent": inbound_entry, "parenttype": "Inbound Entry"},
		fields=["status"],
	)
	counts = count_inbound_containers(rows)
	frappe.db.set_value(
		"Inbound Entry",
		inbound_entry,
		{
			"received_count": counts["received"],
			"remaining_count": counts["remaining"],
		},
		update_modified=False,
	)
	return counts


@frappe.whitelist()
def backfill_inbound_list_counts(names=None):
	if isinstance(names, str):
		names = frappe.parse_json(names) if names else []
	names = [((name or "").strip()) for name in (names or []) if (name or "").strip()]
	if not names:
		return {}
	if not frappe.db.has_column("Inbound Entry", "received_count"):
		return {}

	allowed = []
	for name in names:
		if frappe.has_permission("Inbound Entry", "read", doc=name):
			allowed.append(name)
	if not allowed:
		return {}

	rows = frappe.get_all(
		"Inbound Container",
		filters={"parent": ["in", allowed], "parenttype": "Inbound Entry"},
		fields=["parent", "status"],
	)
	by_parent = {}
	for row in rows:
		by_parent.setdefault(row.parent, []).append(row)

	out = {}
	for name in allowed:
		counts = count_inbound_containers(by_parent.get(name, []))
		out[name] = counts
		if frappe.has_permission("Inbound Entry", "write", doc=name):
			frappe.db.set_value(
				"Inbound Entry",
				name,
				{
					"received_count": counts["received"],
					"remaining_count": counts["remaining"],
				},
				update_modified=False,
			)
	return out


def _eta_is_ok(eta) -> bool:
	if not eta:
		return False
	return getdate(eta) >= getdate()


def _assert_eta_not_past(eta):
	if not _eta_is_ok(eta):
		frappe.throw(_("E.T.A. cannot be in the past. Update E.T.A. to today or a future date."))


def _parse_container_list(containers):
	if isinstance(containers, str):
		containers = frappe.parse_json(containers) if containers else []
	return [(cstr or "").strip() for cstr in (containers or []) if (cstr or "").strip()]


def _ensure_container_serial(container_number: str, item_code: str):
	container_number = (container_number or "").strip()
	item_code = (item_code or "").strip()
	if not container_number:
		frappe.throw(_("Container Number is required."))
	if item_code not in CONTAINER_SIZES:
		frappe.throw(_("Item Code must be one of {0}.").format(", ".join(CONTAINER_SIZES)))

	if frappe.db.exists("Serial No", container_number):
		existing = (frappe.db.get_value("Serial No", container_number, "item_code") or "").strip()
		if existing and existing != item_code:
			frappe.throw(_("Container {0} already exists as {1}.").format(container_number, existing))
		return {"name": container_number, "item_code": existing or item_code, "created": 0}

	if not frappe.db.exists("Item", item_code):
		frappe.throw(
			_("Item {0} does not exist. Create Items 20DC, 40DC, 20HC, 40HC first.").format(item_code)
		)

	serial = frappe.new_doc("Serial No")
	serial.item_code = item_code
	serial.serial_no = container_number
	serial.company = frappe.defaults.get_user_default("Company")
	serial.flags.ignore_permissions = True
	serial.insert()
	return {"name": serial.name, "item_code": item_code, "created": 1}


@frappe.whitelist()
def ensure_container_serial(container_number: str | None = None, item_code: str | None = None):
	return _ensure_container_serial(container_number or "", item_code or "")


@frappe.whitelist()
def get_inbound_container_actions(inbound_entry: str | None = None):
	inbound_entry = (inbound_entry or "").strip()
	if not inbound_entry:
		frappe.throw(_("Inbound Entry is required."))
	doc = frappe.get_doc("Inbound Entry", inbound_entry)
	doc.check_permission("read")
	removable = []
	restorable = []
	for row in doc.get("containers") or []:
		container = (row.container_number or "").strip()
		if not container:
			continue
		status = (row.status or "Expected").strip()
		payload = {
			"container_number": container,
			"size": row.size,
			"status": status,
			"removed_on": row.removed_on,
			"removed_by": row.removed_by,
			"removal_reason": row.removal_reason,
		}
		if status == "Expected":
			removable.append(payload)
		elif status == "Removed":
			restorable.append(payload)
	return {"removable": removable, "restorable": restorable}


@frappe.whitelist()
def remove_inbound_containers(
	inbound_entry: str | None = None,
	containers=None,
	reason: str | None = None,
):
	doc = _get_writable_inbound(inbound_entry)
	selected = set(c.upper() for c in _parse_container_list(containers))
	if not selected:
		frappe.throw(_("Select at least one container to remove."))

	reason = (reason or "").strip() or None
	now = now_datetime()
	user = frappe.session.user
	removed = []

	for row in doc.get("containers") or []:
		container = (row.container_number or "").strip()
		if not container or container.upper() not in selected:
			continue
		status = (row.status or "Expected").strip()
		if status != "Expected":
			frappe.throw(_("Only Expected containers can be removed. {0} is {1}.").format(container, status))
		row.status = "Removed"
		row.removed_on = now
		row.removed_by = user
		row.removal_reason = reason
		removed.append(container)

	missing = selected - {c.upper() for c in removed}
	if missing:
		frappe.throw(_("Container(s) not found: {0}.").format(", ".join(sorted(missing))))

	counts = _sync_inbound_after_container_change(doc)
	return {"removed": removed, **counts}


@frappe.whitelist()
def restore_inbound_containers(inbound_entry: str | None = None, containers=None):
	doc = _get_writable_inbound(inbound_entry)
	selected = set(c.upper() for c in _parse_container_list(containers))
	if not selected:
		frappe.throw(_("Select at least one container to restore."))

	if cint(doc.docstatus) == 1:
		_assert_eta_not_past(doc.eta)

	restored = []
	for row in doc.get("containers") or []:
		container = (row.container_number or "").strip()
		if not container or container.upper() not in selected:
			continue
		status = (row.status or "Expected").strip()
		if status != "Removed":
			frappe.throw(_("Only Removed containers can be restored. {0} is {1}.").format(container, status))
		row.status = "Expected"
		row.removed_on = None
		row.removed_by = None
		row.removal_reason = None
		restored.append(container)

	missing = selected - {c.upper() for c in restored}
	if missing:
		frappe.throw(_("Container(s) not found: {0}.").format(", ".join(sorted(missing))))

	counts = _sync_inbound_after_container_change(doc)
	return {"restored": restored, **counts}


@frappe.whitelist()
def add_inbound_containers(inbound_entry: str | None = None, containers=None):
	doc = _get_writable_inbound(inbound_entry)
	if isinstance(containers, str):
		containers = frappe.parse_json(containers) if containers else []
	containers = containers or []
	if not containers:
		frappe.throw(_("Add at least one container."))

	if cint(doc.docstatus) == 1:
		_assert_eta_not_past(doc.eta)

	by_container = _rows_by_container(doc)
	added = []
	restored = []

	for item in containers:
		if isinstance(item, str):
			item = {"container_number": item}
		container = (item.get("container_number") or "").strip()
		size = (item.get("size") or "").strip()
		ctype = (item.get("type") or "").strip() or None
		height = (item.get("height") or "").strip() or None
		if not container:
			frappe.throw(_("Container Number is required."))

		existing = by_container.get(container.upper())
		if existing:
			status = (existing.status or "Expected").strip()
			if status == "Removed":
				existing.status = "Expected"
				existing.removed_on = None
				existing.removed_by = None
				existing.removal_reason = None
				if size in CONTAINER_SIZES:
					existing.size = size
				if ctype:
					existing.type = ctype
				if height:
					existing.height = height
				restored.append(container)
				continue
			frappe.throw(_("Container {0} is already on this Inbound Entry ({1}).").format(container, status))

		if size and size not in CONTAINER_SIZES:
			frappe.throw(
				_("Item Code must be one of {0} for {1}.").format(", ".join(CONTAINER_SIZES), container)
			)
		if not frappe.db.exists("Serial No", container):
			if size not in CONTAINER_SIZES:
				frappe.throw(
					_("Container {0} does not exist. Select Item Code (20DC / 40DC / 20HC / 40HC).").format(
						container
					)
				)
			result = _ensure_container_serial(container, size)
			container = result["name"]
			size = result["item_code"]
		elif not size:
			item_code = (frappe.db.get_value("Serial No", container, "item_code") or "").strip()
			if item_code in CONTAINER_SIZES:
				size = item_code

		doc.append(
			"containers",
			{
				"container_number": container,
				"size": size,
				"type": ctype,
				"height": height,
				"status": "Expected",
			},
		)
		by_container[container.upper()] = doc.containers[-1]
		added.append(container)

	doc._prepare_container_serials()
	counts = _sync_inbound_after_container_change(doc)
	return {"added": added, "restored": restored, **counts}


def _collect_inbound_container_issues(doc):
	eta_ok = _eta_is_ok(doc.eta)
	rows = doc.get("containers") or []
	names = [(row.container_number or "").strip() for row in rows if (row.container_number or "").strip()]
	warehouses = {}
	exists = set()
	if names:
		for sn in frappe.get_all(
			"Serial No",
			filters={"name": ["in", names]},
			fields=["name", "warehouse", "item_code"],
		):
			exists.add(sn.name)
			warehouses[sn.name] = (sn.warehouse or "").strip() or None

	issues = []
	for row in rows:
		container = (row.container_number or "").strip()
		if not container:
			continue
		status = (row.status or "Expected").strip()
		if status != "Expected":
			continue

		reasons = []
		size = (row.size or "").strip()
		if size not in CONTAINER_SIZES:
			reasons.append(_("Missing Item Code"))
		if container not in exists:
			reasons.append(_("Serial No missing"))
		elif warehouses.get(container):
			reasons.append(_("Already in yard {0}").format(warehouses[container]))
		if cint(doc.docstatus) == 1 and not eta_ok:
			reasons.append(_("E.T.A. is in the past"))
		if cint(doc.docstatus) == 1 and _open_in_eir_exists(doc.name, container):
			reasons.append(_("Open IN EIR already exists"))

		if reasons:
			issues.append(
				{
					"container_number": container,
					"size": size,
					"status": status,
					"issues": reasons,
					"issue_text": "; ".join(reasons),
				}
			)

	return {
		"issues": issues,
		"count": len(issues),
		"eta_ok": eta_ok,
		"docstatus": cint(doc.docstatus),
	}


@frappe.whitelist()
def get_inbound_container_issues(inbound_entry: str | None = None):
	inbound_entry = (inbound_entry or "").strip()
	if not inbound_entry:
		return {"issues": [], "count": 0, "eta_ok": True, "docstatus": 0}
	if not frappe.db.exists("Inbound Entry", inbound_entry):
		return {"issues": [], "count": 0, "eta_ok": True, "docstatus": 0}
	doc = frappe.get_doc("Inbound Entry", inbound_entry)
	doc.check_permission("read")
	return _collect_inbound_container_issues(doc)


@frappe.whitelist()
def get_selectable_containers(inbound_entry: str | None = None):
	inbound_entry = (inbound_entry or "").strip()
	if not inbound_entry:
		frappe.throw(_("Inbound Entry is required."))

	doc = frappe.get_doc("Inbound Entry", inbound_entry)
	if cint(doc.docstatus) != 1:
		frappe.throw(_("Submit the Inbound Entry before creating IN EIRs."))

	eta_ok = _eta_is_ok(doc.eta)

	rows = []
	for row in doc.get("containers") or []:
		container = (row.container_number or "").strip()
		if not container:
			continue
		if (row.status or "Expected").strip() != "Expected":
			continue
		if _open_in_eir_exists(inbound_entry, container):
			continue
		size = (row.size or "").strip()
		if size not in CONTAINER_SIZES:
			continue
		warehouse = (frappe.db.get_value("Serial No", container, "warehouse") or "").strip()
		if warehouse:
			continue
		rows.append(
			{
				"container_number": container,
				"size": row.size,
				"type": row.type,
				"height": row.height,
				"status": row.status or "Expected",
			}
		)

	return {
		"containers": rows,
		"eta": doc.eta,
		"eta_ok": eta_ok,
		"line": doc.line,
		"vessel_name": doc.vessel_name,
		"voyage": doc.voyage,
	}


def _open_in_eir_exists(inbound_entry: str, container: str) -> bool:
	filters = {
		"container_number": container,
		"gate_pass_type": "IN",
		"docstatus": ["<", 2],
	}
	if frappe.db.has_column("EIR", "inbound_entry"):
		filters["inbound_entry"] = inbound_entry
	return bool(frappe.db.exists("EIR", filters))


def _parse_damage_details(damage_details):
	if isinstance(damage_details, str):
		damage_details = frappe.parse_json(damage_details) if damage_details else []
	rows = []
	for item in damage_details or []:
		if not isinstance(item, dict):
			continue
		location = (item.get("location") or item.get("side") or "").strip()
		damage_type = (item.get("damage_type") or "").strip()
		notes = (item.get("notes") or "").strip() or None
		photo = (item.get("photo") or "").strip() or None
		if not (location or damage_type or notes or photo):
			continue
		rows.append(
			{
				"location": location,
				"damage_type": damage_type,
				"notes": notes,
				"photo": photo,
			}
		)
	return rows


@frappe.whitelist()
def create_in_eirs_from_inbound(
	inbound_entry: str | None = None,
	containers=None,
	yard: str | None = None,
	transporter: str | None = None,
	vehicle: str | None = None,
	driver: str | None = None,
	gate_in_time: str | None = None,
	yard_location: str | None = None,
	yard_block: str | None = None,
	yard_row=None,
	yard_bay=None,
	yard_tier=None,
	slots=None,
	remarks: str | None = None,
	condition: str | None = None,
	inspected_by: str | None = None,
	damage_details=None,
	submit: int | str | None = 1,
):
	inbound_entry = (inbound_entry or "").strip()
	yard = (yard or "").strip()
	transporter = (transporter or "").strip() or None
	vehicle = (vehicle or "").strip() or None
	driver = (driver or "").strip() or None
	yard_block = (yard_block or "").strip() or None
	yard_row = cint(yard_row)
	yard_bay = cint(yard_bay)
	yard_tier = cint(yard_tier)
	slot_list = frappe.parse_json(slots) if isinstance(slots, str) else slots
	yard_location = (yard_location or "").strip() or None
	remarks = (remarks or "").strip() or None
	condition = (condition or "").strip() or "Sound"
	inspected_by = (inspected_by or "").strip() or frappe.session.user
	damage_rows = _parse_damage_details(damage_details)
	do_submit = cint(submit if submit is not None else 1)
	selected = _parse_container_list(containers)

	if condition not in ("Sound", "Unclean", "Damaged"):
		frappe.throw(_("Condition must be Sound, Unclean, or Damaged."))
	if condition == "Damaged" and not damage_rows:
		frappe.throw(_("Add at least one damage line when Condition is Damaged."))
	if condition != "Damaged":
		damage_rows = []

	if not inbound_entry:
		frappe.throw(_("Inbound Entry is required."))
	if not selected:
		frappe.throw(_("Select at least one container."))
	if not yard:
		frappe.throw(_("Yard is required."))
	if not frappe.db.exists("Warehouse", yard):
		frappe.throw(_("Yard {0} is not a valid Warehouse.").format(yard))
	if cint(frappe.db.get_value("Warehouse", yard, "is_group")):
		frappe.throw(_("Yard cannot be a group warehouse."))
	if transporter and not frappe.db.exists("Supplier", transporter):
		frappe.throw(_("Transporter {0} is not valid.").format(transporter))
	if vehicle and not frappe.db.exists("Vehicle", vehicle):
		frappe.throw(_("Vehicle {0} is not valid.").format(vehicle))
	if driver and not frappe.db.exists("Driver", driver):
		frappe.throw(_("Driver {0} is not valid.").format(driver))

	doc = frappe.get_doc("Inbound Entry", inbound_entry)
	if cint(doc.docstatus) != 1:
		frappe.throw(_("Submit the Inbound Entry before creating IN EIRs."))
	_assert_eta_not_past(doc.eta)

	by_container = {
		(row.container_number or "").strip().upper(): row for row in (doc.get("containers") or [])
	}

	created = []
	prev_mute = frappe.flags.get("mute_messages")
	frappe.flags.mute_messages = True
	try:
		ready = []
		for container in selected:
			row = by_container.get(container.upper())
			if not row:
				frappe.throw(_("Container {0} is not on Inbound Entry {1}.").format(container, inbound_entry))
			if (row.status or "Expected").strip() != "Expected":
				frappe.throw(_("Container {0} is not Expected.").format(container))
			if _open_in_eir_exists(inbound_entry, container):
				continue

			size = (row.size or "").strip()
			if size not in CONTAINER_SIZES:
				item_code = (frappe.db.get_value("Serial No", container, "item_code") or "").strip()
				size = item_code if item_code in CONTAINER_SIZES else ""
			if not size:
				frappe.throw(_("Container Type / Size is required for {0}.").format(container))
			ready.append((container, size))

		planned = list(slot_list or [])
		if yard_block and not planned and frappe.db.has_column("EIR", "yard_row"):
			from fleeto.fleeto.doctype.eir.eir import plan_container_slots

			planned = plan_container_slots(
				yard,
				[size for _, size in ready],
				yard_block,
				yard_row,
				yard_bay,
				yard_tier,
			)
		for container, size in ready:
			slot = planned.pop(0) if planned else None
			payload = {
				"doctype": "EIR",
				"gate_pass_type": "IN",
				"container_number": container,
				"container_type": size,
				"yard": yard,
				"gate_in_time": gate_in_time or now_datetime(),
				"transporter": transporter,
				"vehicle": vehicle,
				"driver": driver,
				"remarks": remarks,
			}
			if frappe.db.has_column("EIR", "inbound_entry"):
				payload["inbound_entry"] = inbound_entry
			if slot and frappe.db.has_column("EIR", "yard_block"):
				payload["yard_block"] = (slot.get("yard_block") or yard_block or "").strip() or None
				if frappe.db.has_column("EIR", "yard_row"):
					payload["yard_row"] = cint(slot.get("yard_row"))
					payload["yard_bay"] = cint(slot.get("yard_bay"))
					payload["yard_tier"] = cint(slot.get("yard_tier"))
			elif yard_block and frappe.db.has_column("EIR", "yard_block"):
				payload["yard_block"] = yard_block
				if frappe.db.has_column("EIR", "yard_row"):
					payload["yard_row"] = yard_row
					payload["yard_bay"] = yard_bay
					payload["yard_tier"] = yard_tier
			if yard_location and frappe.db.has_column("EIR", "yard_location"):
				payload["yard_location"] = yard_location
			if frappe.db.has_column("EIR", "condition"):
				payload["condition"] = condition
			if frappe.db.has_column("EIR", "inspected_by"):
				payload["inspected_by"] = inspected_by
			if damage_rows and frappe.db.exists("DocType", "EIR Damage Detail"):
				payload["damage_details"] = damage_rows

			eir = frappe.get_doc(payload)
			eir.flags.ignore_permissions = True
			eir.flags.mute_eir_messages = True
			eir.insert()
			if do_submit:
				eir.submit()
			created.append(eir.name)
	finally:
		frappe.flags.mute_messages = prev_mute
		frappe.clear_messages()

	if not created:
		frappe.throw(_("No IN EIRs were created. Selected containers may already have an open IN EIR."))

	return {"created_eirs": created, "submitted": do_submit}
