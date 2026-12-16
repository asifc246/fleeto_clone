import frappe
from frappe import _
from frappe.utils import cint, cstr, now_datetime

from fleeto.fleeto.doctype.container_stay_tariff.container_stay_tariff import (
	find_stay_tariff,
	get_out_stay_tariff_date,
	throw_missing_stay_tariff,
)
from fleeto.fleeto.doctype.eir.eir import session_cancel_user
from fleeto.fleeto.doctype.transport_location.transport_location import (
	get_own_yard_warehouse,
	is_own_yard_warehouse,
)

STATUS_EIR_MAP = {
	"Leave": "OUT",
	"Delivered": "IN",
}

GATE_TYPE_STATUS = {
	"OUT": "Leave",
	"IN": "Delivered",
}

PRESERVE_EIR_FIELDS = (
	"condition",
	"inspected_by",
	"yard_location",
	"yard_block",
	"yard_row",
	"yard_bay",
	"yard_tier",
	"customer",
	"transporter",
	"vehicle",
	"driver",
	"steel_floor",
)


def _yard_slot_for_container(container_number: str, yard_slots: list | None):
	number = (container_number or "").strip()
	for row in yard_slots or []:
		if not isinstance(row, dict):
			continue
		if (row.get("container_number") or "").strip() != number:
			continue
		block = (row.get("yard_block") or "").strip()
		row_no = cint(row.get("yard_row"))
		bay = cint(row.get("yard_bay"))
		tier = cint(row.get("yard_tier"))
		if not block or not row_no or not bay or not tier:
			return None
		return {
			"yard_block": block,
			"yard_row": row_no,
			"yard_bay": bay,
			"yard_tier": tier,
		}
	return None


@frappe.whitelist()
def pending_in_yard(way_bill_name):
	way_bill_name = (way_bill_name or "").strip()
	if not way_bill_name:
		return {"yard": "", "containers": []}
	way_bill = frappe.get_doc("Project Waybill", way_bill_name)
	way_bill.check_permission("read")
	route_warehouse = get_own_yard_warehouse(_resolve_location_for_status(way_bill, "Delivered")) or ""
	containers = []
	for row in way_bill.get("containers") or []:
		number = (row.get("container_number") or "").strip()
		container_type = (row.get("container_type") or "").strip()
		if not number or not container_type:
			continue
		if _eir_already_exists(way_bill.name, number, "IN"):
			continue
		warehouse = _resolve_warehouse_for_container("IN", number, route_warehouse)
		if not warehouse:
			continue
		containers.append({"container_number": number, "container_type": container_type})
	has_blocks = bool(
		route_warehouse
		and containers
		and frappe.db.exists("DocType", "Yard Block")
		and frappe.db.exists("Yard Block", {"yard": route_warehouse})
	)
	if not route_warehouse or not containers:
		return {"yard": "", "has_blocks": 0, "containers": []}
	return {"yard": route_warehouse, "has_blocks": 1 if has_blocks else 0, "containers": containers}


def _resolve_container_condition(container_number: str, container_conditions: list | None):
	by_container = {}
	wildcard = None
	for row in container_conditions or []:
		if not isinstance(row, dict):
			continue
		number = (row.get("container_number") or "").strip()
		if number == "*":
			wildcard = row
			continue
		if number:
			by_container[number] = row
	entry = by_container.get((container_number or "").strip()) or wildcard
	if not entry:
		return None, []
	condition = (entry.get("condition") or "").strip() or None
	damage_details = entry.get("damage_details") if condition == "Damaged" else []
	return condition, damage_details or []


def auto_create_eirs_for_waybill(
	way_bill,
	status: str,
	remarks: str | None = None,
	container_condition: str | None = None,
	damage_details: list | None = None,
	container_conditions: list | None = None,
	yard_slots: list | None = None,
) -> list[str]:
	gate_pass_type = STATUS_EIR_MAP.get((status or "").strip())
	if not gate_pass_type:
		return []

	if not container_conditions and container_condition:
		container_conditions = [
			{
				"container_number": "*",
				"condition": (container_condition or "").strip(),
				"damage_details": damage_details or [],
			}
		]

	containers = [
		row for row in (way_bill.get("containers") or []) if (row.get("container_number") or "").strip()
	]
	if not containers:
		return []

	route_warehouse = get_own_yard_warehouse(_resolve_location_for_status(way_bill, status))
	eir_remarks = (remarks or "").strip() or None

	pending = []
	for row in containers:
		container_number = (row.get("container_number") or "").strip()
		container_type = (row.get("container_type") or "").strip()
		if not container_type:
			frappe.throw(
				_("Container Type is required for container {0} before creating EIR.").format(
					container_number
				)
			)

		if _eir_already_exists(way_bill.name, container_number, gate_pass_type):
			continue

		warehouse = _resolve_warehouse_for_container(gate_pass_type, container_number, route_warehouse)
		if not warehouse:
			continue

		if gate_pass_type == "OUT":
			_assert_stay_tariff_available(way_bill, container_number, container_type, warehouse)

		pending.append(
			{
				"container_number": container_number,
				"container_type": container_type,
				"warehouse": warehouse,
			}
		)

	if not pending:
		return []

	created = []
	prev_mute = frappe.flags.get("mute_messages")
	failed = None
	try:
		frappe.flags.mute_messages = True
		for item in pending:
			container_number = item["container_number"]
			container_type = item["container_type"]
			warehouse = item["warehouse"]

			_ensure_container_serial(container_number, container_type, way_bill.get("company"))

			destination = _resolve_eir_destination(way_bill, gate_pass_type)
			if destination and warehouse and destination == warehouse:
				destination = ""

			eir = frappe.get_doc(
				{
					"doctype": "EIR",
					"gate_pass_type": gate_pass_type,
					"container_number": container_number,
					"container_type": container_type,
					"project_waybill": way_bill.name,
					"yard": warehouse,
					"destination": destination,
					"remarks": eir_remarks,
				}
			)
			if gate_pass_type == "IN":
				eir.gate_in_time = now_datetime()
				slot = _yard_slot_for_container(container_number, yard_slots)
				if slot:
					eir.yard_block = slot["yard_block"]
					eir.yard_row = slot["yard_row"]
					eir.yard_bay = slot["yard_bay"]
					eir.yard_tier = slot["yard_tier"]
				condition, per_damage = _resolve_container_condition(container_number, container_conditions)
				if condition:
					eir.condition = condition
				if condition == "Damaged":
					for dmg in per_damage or []:
						if not isinstance(dmg, dict):
							continue
						location = (dmg.get("location") or "").strip()
						damage_type = (dmg.get("damage_type") or "").strip()
						if not location or not damage_type:
							continue
						eir.append(
							"damage_details",
							{
								"location": location,
								"damage_type": damage_type,
								"photo": dmg.get("photo"),
								"notes": dmg.get("notes"),
							},
						)
			else:
				eir.gate_out_time = now_datetime()
			if way_bill.get("customer"):
				eir.customer = way_bill.customer
			if way_bill.get("transporter"):
				eir.transporter = way_bill.transporter
			if way_bill.get("vehicle"):
				eir.vehicle = way_bill.vehicle
			if way_bill.get("driver"):
				eir.driver = way_bill.driver
			eir.flags.ignore_permissions = True
			eir.flags.mute_eir_messages = True
			try:
				eir.insert()
				eir.submit()
			except frappe.ValidationError as exc:
				failed = exc
				break
			created.append(eir.name)
	finally:
		frappe.flags.mute_messages = prev_mute
		if failed is None:
			frappe.clear_messages()

	if failed is not None:
		msg = failed.args[0] if failed.args else str(failed)
		frappe.throw(msg, title=_("Cannot create EIR"))

	return created


def _assert_stay_tariff_available(way_bill, container_number, container_type, yard):
	if not frappe.db.exists("DocType", "Container Stay Tariff"):
		return
	if not frappe.db.has_column("EIR", "stay_tariff"):
		return
	customer = (way_bill.get("customer") or "").strip()
	project = (way_bill.get("project") or "").strip()
	on_date = get_out_stay_tariff_date(container_number=container_number, yard=yard)
	tariff = find_stay_tariff(customer, container_type, yard, on_date, project=project)
	if tariff:
		return
	throw_missing_stay_tariff(
		customer=customer,
		project=project,
		container_type=container_type,
		yard=yard,
		on_date=on_date,
		container_number=container_number,
	)


def _resolve_warehouse_for_container(
	gate_pass_type: str, container_number: str, route_warehouse: str | None
) -> str | None:
	if gate_pass_type == "OUT":
		serial_warehouse = (frappe.db.get_value("Serial No", container_number, "warehouse") or "").strip()
		if serial_warehouse and is_own_yard_warehouse(serial_warehouse):
			return serial_warehouse
		return route_warehouse

	return route_warehouse


def _resolve_location_for_status(way_bill, status: str) -> str | None:
	routes = list(way_bill.get("route_details") or [])
	if status == "Leave":
		if routes:
			return _route_location(routes[0], "loading") or (
				(way_bill.get("loading_location") or "").strip() or None
			)
		return (way_bill.get("loading_location") or "").strip() or None

	if status == "Delivered":
		if routes:
			return _route_location(routes[-1], "off_loading") or (
				(way_bill.get("delivery_location") or "").strip() or None
			)
		return (way_bill.get("delivery_location") or "").strip() or None

	return None


def _route_location(route_row, fieldname: str) -> str | None:
	value = (route_row.get(fieldname) or "").strip()
	if value:
		return value

	route_master = (route_row.get("route_master") or "").strip()
	if not route_master:
		return None

	return (frappe.db.get_value("Transport Route", route_master, fieldname) or "").strip() or None


def _resolve_destination(way_bill, gate_pass_type: str) -> str:
	if gate_pass_type == "OUT":
		routes = list(way_bill.get("route_details") or [])
		if routes:
			return (
				_route_location(routes[-1], "off_loading")
				or (way_bill.get("delivery_location") or "").strip()
			)
		return (way_bill.get("delivery_location") or "").strip()
	return ""


def _resolve_eir_destination(way_bill, gate_pass_type: str) -> str:
	raw = _resolve_destination(way_bill, gate_pass_type)
	if not raw:
		return ""

	df = frappe.get_meta("EIR").get_field("destination")
	link_doctype = df.options if df and df.fieldtype == "Link" and df.options else "Warehouse"

	if frappe.db.exists(link_doctype, raw):
		return raw

	mapped = get_own_yard_warehouse(raw)
	if mapped and frappe.db.exists(link_doctype, mapped):
		return mapped

	return ""


def _eir_already_exists(waybill_name: str, container_number: str, gate_pass_type: str) -> bool:
	return bool(
		frappe.db.exists(
			"EIR",
			{
				"project_waybill": waybill_name,
				"container_number": container_number,
				"gate_pass_type": gate_pass_type,
				"docstatus": ["<", 2],
			},
		)
	)


def _ensure_container_serial(container_number: str, container_type: str, company: str | None = None):
	container_number = (container_number or "").strip()
	container_type = (container_type or "").strip()
	if not container_number or not container_type:
		return
	if frappe.db.exists("Serial No", container_number):
		return
	if not frappe.db.exists("Item", container_type):
		frappe.throw(
			_("Item <b>{0}</b> does not exist. Create Items 20DC, 40DC, 20HC, 40HC first.").format(
				container_type
			)
		)
	serial = frappe.new_doc("Serial No")
	serial.item_code = container_type
	serial.serial_no = container_number
	serial.company = company or frappe.defaults.get_user_default("Company")
	serial.flags.ignore_permissions = True
	serial.insert()


def get_advanced_updation_role() -> str:
	role = ""
	if frappe.db.exists("DocType", "Fleeto Settings") and frappe.db.exists(
		"Fleeto Settings", "Fleeto Settings"
	):
		role = (frappe.db.get_single_value("Fleeto Settings", "advanced_updation_user_role") or "").strip()
	return role or "System Manager"


def _assert_advanced_updation_role():
	if frappe.session.user == "Administrator":
		return
	role = get_advanced_updation_role()
	if role not in frappe.get_roles():
		frappe.throw(
			_("Only users with role {0} can recreate EIRs after container or route changes.").format(role),
			title=_("Not Permitted"),
		)


def _parse_json_list(value):
	if value is None:
		return None
	if isinstance(value, str):
		value = frappe.parse_json(value) if value else []
	if not isinstance(value, list):
		frappe.throw(_("Expected a list."))
	return value


def _row_get(row, key, default=None):
	if isinstance(row, dict):
		return row.get(key, default)
	return row.get(key, default) if hasattr(row, "get") else getattr(row, key, default)


def _build_proposed_waybill(waybill_name: str, containers=None, route_details=None):
	doc = frappe.get_doc("Project Waybill", waybill_name)
	doc.check_permission("write")

	proposed_containers = _parse_json_list(containers)
	proposed_routes = _parse_json_list(route_details)

	container_rows = (
		proposed_containers if proposed_containers is not None else list(doc.get("containers") or [])
	)
	route_rows = proposed_routes if proposed_routes is not None else list(doc.get("route_details") or [])

	data = frappe._dict(doc.as_dict())
	data.containers = container_rows
	data.route_details = route_rows
	if route_rows:
		first = route_rows[0]
		last = route_rows[-1]
		loading = _route_location(first, "loading")
		off_loading = _route_location(last, "off_loading")
		if loading:
			data.loading_location = loading
		if off_loading:
			data.delivery_location = off_loading
	return data


def _container_rename_map(waybill_name: str, proposed_containers) -> dict[str, str]:
	saved = {
		(row.name or "").strip(): (row.container_number or "").strip()
		for row in frappe.get_all(
			"Waybill Container",
			filters={"parent": waybill_name, "parenttype": "Project Waybill"},
			fields=["name", "container_number"],
		)
		if (row.name or "").strip()
	}
	renames = {}
	for row in proposed_containers or []:
		row_name = (cstr(_row_get(row, "name")) or "").strip()
		if not row_name or row_name not in saved:
			continue
		old = saved[row_name]
		new = (cstr(_row_get(row, "container_number")) or "").strip()
		if old and new and old.upper() != new.upper():
			renames[old] = new
	return renames


def _container_type_map(proposed_containers) -> dict[str, str]:
	out = {}
	for row in proposed_containers or []:
		number = (cstr(_row_get(row, "container_number")) or "").strip()
		ctype = (cstr(_row_get(row, "container_type")) or "").strip()
		if number:
			out[number.upper()] = ctype
	return out


def _route_location_signature(routes) -> list[tuple[str, str, str]]:
	sig = []
	for row in routes or []:
		sig.append(
			(
				(cstr(_row_get(row, "loading")) or "").strip(),
				(cstr(_row_get(row, "off_loading")) or "").strip(),
				(cstr(_row_get(row, "route_master")) or "").strip(),
			)
		)
	return sig


def _saved_route_location_signature(waybill_name: str) -> list[tuple[str, str, str]]:
	rows = frappe.get_all(
		"Route Details",
		filters={"parent": waybill_name, "parenttype": "Project Waybill"},
		fields=["loading", "off_loading", "route_master", "idx"],
		order_by="idx asc",
	)
	return _route_location_signature(rows)


def _route_locations_changed(waybill_name: str, proposed_routes) -> bool:
	return _saved_route_location_signature(waybill_name) != _route_location_signature(proposed_routes)


def _open_waybill_eirs(waybill_name: str) -> list[dict]:
	return frappe.get_all(
		"EIR",
		filters={"project_waybill": waybill_name, "docstatus": ["<", 2]},
		fields=[
			"name",
			"gate_pass_type",
			"container_number",
			"container_type",
			"yard",
			"destination",
			"gate_in_time",
			"gate_out_time",
			"docstatus",
			"remarks",
			"condition",
		],
		order_by="creation asc",
	)


def _resolved_targets(
	way_bill, gate_pass_type: str, container_number: str, prefer_route: bool = False
) -> tuple[str, str]:
	status = GATE_TYPE_STATUS.get(gate_pass_type)
	route_warehouse = (
		get_own_yard_warehouse(_resolve_location_for_status(way_bill, status)) if status else None
	)
	if prefer_route:
		yard = route_warehouse or ""
	else:
		yard = _resolve_warehouse_for_container(gate_pass_type, container_number, route_warehouse) or ""
	destination = _resolve_eir_destination(way_bill, gate_pass_type) or ""
	if destination and yard and destination == yard:
		destination = ""
	return yard, destination


def _build_recreation_plan(waybill_name: str, containers=None, route_details=None) -> list[dict]:
	way_bill = _build_proposed_waybill(waybill_name, containers=containers, route_details=route_details)
	renames = _container_rename_map(waybill_name, way_bill.containers)
	type_map = _container_type_map(way_bill.containers)
	route_changed = _route_locations_changed(waybill_name, way_bill.route_details)
	items = []
	seen = set()

	if not renames and not route_changed:
		return items

	for eir in _open_waybill_eirs(waybill_name):
		old_container = (eir.container_number or "").strip()
		if not old_container:
			continue
		gate_pass_type = (eir.gate_pass_type or "").strip()
		if gate_pass_type not in ("IN", "OUT"):
			continue

		new_container = renames.get(old_container, old_container)
		rename_hit = old_container.upper() != new_container.upper()
		if not rename_hit and not route_changed:
			continue

		new_type = (
			type_map.get(new_container.upper())
			or type_map.get(old_container.upper())
			or (eir.container_type or "").strip()
		)
		new_yard, new_destination = _resolved_targets(
			way_bill, gate_pass_type, new_container, prefer_route=True
		)
		old_yard = (eir.yard or "").strip()
		old_destination = (eir.destination or "").strip()
		targets_differ = (new_yard != old_yard) or (new_destination != old_destination)
		route_hit = bool(route_changed and targets_differ)

		if not rename_hit and not route_hit:
			continue
		if not new_yard:
			frappe.throw(
				_(
					"Cannot recreate EIR {0}: yard could not be resolved for container {1} "
					"from the current route."
				).format(eir.name, new_container),
				title=_("EIR Recreation Required"),
			)

		key = (eir.name, new_container, gate_pass_type)
		if key in seen:
			continue
		seen.add(key)

		reason = (
			"both" if rename_hit and route_hit else ("container_rename" if rename_hit else "route_mismatch")
		)
		items.append(
			{
				"old_eir": eir.name,
				"docstatus": cint(eir.docstatus),
				"gate_pass_type": gate_pass_type,
				"old_container": old_container,
				"new_container": new_container,
				"old_container_type": (eir.container_type or "").strip(),
				"new_container_type": new_type,
				"old_yard": old_yard,
				"new_yard": new_yard,
				"old_destination": old_destination,
				"new_destination": new_destination,
				"gate_in_time": eir.gate_in_time,
				"gate_out_time": eir.gate_out_time,
				"condition": eir.condition,
				"reason": reason,
			}
		)

	return items


@frappe.whitelist()
def preview_waybill_eir_recreation(waybill=None, containers=None, route_details=None):
	waybill = (waybill or "").strip()
	if not waybill:
		frappe.throw(_("Project Waybill is required."))
	if not frappe.db.exists("Project Waybill", waybill):
		frappe.throw(_("Project Waybill {0} not found.").format(waybill))

	items = _build_recreation_plan(waybill, containers=containers, route_details=route_details)
	user, full_name = session_cancel_user()
	for item in items:
		item["cancel_by"] = user or ""
		item["cancel_by_name"] = full_name or ""
	allowed_role = get_advanced_updation_role()
	can_confirm = frappe.session.user == "Administrator" or allowed_role in frappe.get_roles()
	return {
		"items": items,
		"count": len(items),
		"allowed_role": allowed_role,
		"can_confirm": can_confirm,
	}


def _copy_damage_details(old_doc) -> list[dict]:
	rows = []
	for row in old_doc.get("damage_details") or []:
		rows.append(
			{
				"location": row.get("location"),
				"damage_type": row.get("damage_type"),
				"notes": row.get("notes"),
				"photo": row.get("photo"),
			}
		)
	return rows


def _eir_sort_timestamp(item: dict):
	from frappe.utils import get_datetime

	gate = (item.get("gate_pass_type") or "").strip()
	raw = item.get("gate_out_time") if gate == "OUT" else item.get("gate_in_time")
	raw = raw or item.get("gate_in_time") or item.get("gate_out_time")
	if not raw:
		return 0
	try:
		return get_datetime(raw).timestamp()
	except Exception:
		return 0


def _original_eir_remarks(remarks) -> str | None:
	text = (remarks or "").strip()
	if not text:
		return None
	kept = []
	for line in text.splitlines():
		stripped = line.strip()
		if not stripped:
			continue
		lower = stripped.lower()
		if lower.startswith("recreated from ") and "after waybill update" in lower:
			continue
		kept.append(stripped)
	return "\n".join(kept).strip() or None


def _prepare_recreate_snapshot(way_bill, item: dict) -> dict:
	old_name = (item.get("old_eir") or "").strip()
	if not old_name or not frappe.db.exists("EIR", old_name):
		frappe.throw(_("EIR {0} not found.").format(old_name or "-"))

	old = frappe.get_doc("EIR", old_name)
	gate_pass_type = (item.get("gate_pass_type") or old.gate_pass_type or "").strip()
	new_container = (item.get("new_container") or "").strip()
	new_type = (item.get("new_container_type") or old.container_type or "").strip()
	new_yard = (item.get("new_yard") or "").strip()
	new_destination = (item.get("new_destination") or "").strip()
	gate_in_time = item.get("gate_in_time") or old.gate_in_time
	gate_out_time = item.get("gate_out_time") or old.gate_out_time

	if not new_container:
		frappe.throw(_("New container number is required to recreate EIR {0}.").format(old_name))
	if not new_type:
		frappe.throw(_("Container Type is required to recreate EIR {0}.").format(old_name))
	if not new_yard:
		frappe.throw(_("Yard could not be resolved for EIR {0}.").format(old_name))

	if gate_pass_type == "OUT":
		_assert_stay_tariff_available(way_bill, new_container, new_type, new_yard)

	preserved = {field: old.get(field) for field in PRESERVE_EIR_FIELDS if old.meta.has_field(field)}
	damage_rows = _copy_damage_details(old)
	remarks = _original_eir_remarks(old.remarks)
	cancel_reason, cancel_detail = _cancel_reason_for_recreate(way_bill, item)

	return {
		"old_name": old_name,
		"was_submitted": cint(old.docstatus) == 1,
		"was_draft": cint(old.docstatus) == 0,
		"gate_pass_type": gate_pass_type,
		"new_container": new_container,
		"new_type": new_type,
		"new_yard": new_yard,
		"new_destination": new_destination,
		"gate_in_time": gate_in_time,
		"gate_out_time": gate_out_time,
		"preserved": preserved,
		"damage_rows": damage_rows,
		"remarks": remarks,
		"cancel_reason": cancel_reason,
		"cancel_reason_detail": cancel_detail,
		"has_amended_from": bool(old.meta.has_field("amended_from")),
		"gate_pass_type_rank_in": 0 if gate_pass_type == "IN" else 1,
		"gate_pass_type_rank_out": 0 if gate_pass_type == "OUT" else 1,
		"sort_ts": _eir_sort_timestamp(item),
	}


def _cancel_reason_for_recreate(way_bill, item: dict) -> tuple[str, str]:
	code = (item.get("reason") or "").strip()
	reason_map = {
		"container_rename": "Container Change",
		"route_mismatch": "Route Change",
		"both": "Container and Route Change",
	}
	reason = reason_map.get(code) or "Other"
	parts = []
	waybill_name = (way_bill.name if hasattr(way_bill, "name") else "") or ""
	if waybill_name:
		parts.append(_("Project Waybill {0}").format(waybill_name))

	old_container = (item.get("old_container") or "").strip()
	new_container = (item.get("new_container") or "").strip()
	if old_container and new_container and old_container.upper() != new_container.upper():
		parts.append(_("container {0} to {1}").format(old_container, new_container))

	old_yard = (item.get("old_yard") or "").strip()
	new_yard = (item.get("new_yard") or "").strip()
	if old_yard != new_yard:
		parts.append(_("yard {0} to {1}").format(old_yard or "-", new_yard or "-"))

	old_destination = (item.get("old_destination") or "").strip()
	new_destination = (item.get("new_destination") or "").strip()
	if old_destination != new_destination:
		parts.append(_("destination {0} to {1}").format(old_destination or "-", new_destination or "-"))

	detail = _("Recreated after waybill update")
	if parts:
		detail = "{}: {}".format(detail, "; ".join(parts))
	return reason, detail


def _cancel_eir_for_recreate(snapshot: dict):
	old_name = snapshot["old_name"]
	old = frappe.get_doc("EIR", old_name)
	old.flags.ignore_permissions = True
	if snapshot["was_submitted"] and cint(old.docstatus) == 1:
		if old.meta.has_field("cancel_reason"):
			old.cancel_reason = snapshot.get("cancel_reason") or "Other"
			old.cancel_reason_detail = snapshot.get("cancel_reason_detail") or ""
		old.cancel()
	elif snapshot["was_draft"] and cint(old.docstatus) == 0:
		old.delete()
	return old_name


def _create_eir_from_snapshot(way_bill, snapshot: dict) -> str:
	_ensure_container_serial(snapshot["new_container"], snapshot["new_type"], way_bill.get("company"))

	payload = {
		"doctype": "EIR",
		"gate_pass_type": snapshot["gate_pass_type"],
		"container_number": snapshot["new_container"],
		"container_type": snapshot["new_type"],
		"project_waybill": way_bill.name,
		"yard": snapshot["new_yard"],
		"destination": snapshot["new_destination"] or None,
		"remarks": snapshot["remarks"],
	}
	if snapshot["was_submitted"] and snapshot["has_amended_from"]:
		payload["amended_from"] = snapshot["old_name"]
	payload.update({k: v for k, v in (snapshot["preserved"] or {}).items() if v not in (None, "")})
	if not payload.get("customer") and way_bill.get("customer"):
		payload["customer"] = way_bill.customer
	if not payload.get("transporter") and way_bill.get("transporter"):
		payload["transporter"] = way_bill.transporter
	if not payload.get("vehicle") and way_bill.get("vehicle"):
		payload["vehicle"] = way_bill.vehicle
	if not payload.get("driver") and way_bill.get("driver"):
		payload["driver"] = way_bill.driver

	eir = frappe.get_doc(payload)
	if snapshot["gate_pass_type"] == "IN":
		eir.gate_in_time = snapshot["gate_in_time"] or now_datetime()
		eir.gate_out_time = None
	else:
		eir.gate_out_time = snapshot["gate_out_time"] or now_datetime()
		if snapshot["gate_in_time"]:
			eir.gate_in_time = snapshot["gate_in_time"]

	for dmg in snapshot.get("damage_rows") or []:
		if any(dmg.get(k) for k in ("location", "damage_type", "notes", "photo")):
			eir.append("damage_details", dmg)

	eir.flags.ignore_permissions = True
	eir.flags.mute_eir_messages = True
	eir.insert()
	eir.submit()
	return eir.name


@frappe.whitelist()
def apply_waybill_eir_recreation(waybill=None, items=None):
	_assert_advanced_updation_role()
	waybill = (waybill or "").strip()
	if not waybill:
		frappe.throw(_("Project Waybill is required."))
	if not frappe.db.exists("Project Waybill", waybill):
		frappe.throw(_("Project Waybill {0} not found.").format(waybill))

	items = _parse_json_list(items) or []
	if not items:
		frappe.throw(_("No EIR recreation items provided."))

	way_bill = frappe.get_doc("Project Waybill", waybill)
	way_bill.check_permission("write")

	snapshots = []
	for raw in items:
		if not isinstance(raw, dict):
			continue
		snapshots.append(_prepare_recreate_snapshot(way_bill, raw))

	if not snapshots:
		frappe.throw(_("No EIR recreation items provided."))

	cancelled = []
	created = []
	prev_mute = frappe.flags.get("mute_messages")
	failed = None
	try:
		frappe.flags.mute_messages = True
		for snapshot in sorted(snapshots, key=lambda s: (-s["sort_ts"], s["gate_pass_type_rank_in"])):
			try:
				cancelled.append(_cancel_eir_for_recreate(snapshot))
			except frappe.ValidationError as exc:
				failed = exc
				break

		if failed is None:
			for snapshot in sorted(snapshots, key=lambda s: (s["sort_ts"], s["gate_pass_type_rank_out"])):
				try:
					created.append(_create_eir_from_snapshot(way_bill, snapshot))
				except frappe.ValidationError as exc:
					failed = exc
					break
	finally:
		frappe.flags.mute_messages = prev_mute
		if failed is None:
			frappe.clear_messages()

	if failed is not None:
		msg = failed.args[0] if failed.args else str(failed)
		frappe.throw(msg, title=_("Cannot recreate EIR"))

	return {"cancelled": cancelled, "created": created, "count": len(created)}
