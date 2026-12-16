import frappe
from frappe import _
from frappe.utils import cint, now_datetime

WAY_BILL_STATUS_ORDER = ("Create", "Loading", "Leave", "Arrive", "Delivered")
WAY_BILL_CANCELED_STATUS = "Canceled"
WAY_BILL_TERMINAL_STATUSES = frozenset({"Delivered", WAY_BILL_CANCELED_STATUS, "Completed"})
LEGACY_CANCELED_STATUS = "Cancel"
WAY_BILL_STATUS_TIMESTAMP_FIELDS = {
	"Loading": "loading_arrival_time",
	"Leave": "loading_departure_time",
	"Arrive": "delivery_arrival_time",
	"Delivered": "delivery_departure_time",
}


def _normalize_way_bill_status(status: str | None) -> str:
	normalized = (status or "").strip() or "Create"
	if normalized == LEGACY_CANCELED_STATUS:
		return WAY_BILL_CANCELED_STATUS
	return normalized


def is_terminal_way_bill_status(status: str | None) -> bool:
	return _normalize_way_bill_status(status) in WAY_BILL_TERMINAL_STATUSES


def get_terminal_way_bill_status_filter_values() -> list[str]:
	return sorted(WAY_BILL_TERMINAL_STATUSES | {LEGACY_CANCELED_STATUS})


def _status_index(status: str) -> int | None:
	try:
		return WAY_BILL_STATUS_ORDER.index(status)
	except ValueError:
		return None


def get_next_way_bill_status(current_status: str | None) -> str | None:
	current = _normalize_way_bill_status(current_status)
	if current in WAY_BILL_TERMINAL_STATUSES:
		return None

	status_index = _status_index(current)
	if status_index is None or status_index + 1 >= len(WAY_BILL_STATUS_ORDER):
		return None

	return WAY_BILL_STATUS_ORDER[status_index + 1]


def get_allowed_way_bill_statuses(current_status: str | None) -> list[str]:
	current = _normalize_way_bill_status(current_status)
	next_status = get_next_way_bill_status(current)
	if next_status:
		return [current, next_status]
	return [current]


def validate_way_bill_status_transition(way_bill) -> None:
	docstatus = int(getattr(way_bill, "docstatus", 0) or 0)

	if docstatus == 0:
		way_bill.status = "Create"
		return

	if docstatus == 2:
		way_bill.status = WAY_BILL_CANCELED_STATUS
		return

	if way_bill.is_new():
		return

	previous = way_bill.get_doc_before_save()
	if not previous:
		return

	previous_status = _normalize_way_bill_status(previous.status)
	new_status = _normalize_way_bill_status(way_bill.status)
	if previous_status == new_status:
		return

	next_status = get_next_way_bill_status(previous_status)
	if new_status != next_status:
		if previous_status in WAY_BILL_TERMINAL_STATUSES:
			message = _("Status cannot be changed after Project Waybill is {0}.").format(previous_status)
		elif next_status:
			message = _("Invalid status transition from {0} to {1}. Next status must be {2}.").format(
				previous_status,
				new_status,
				next_status,
			)
		else:
			message = _("Project Waybill status cannot be changed from {0}.").format(previous_status)
		frappe.throw(message, title=_("Invalid Status Transition"))


def apply_way_bill_status_timestamps(way_bill, previous_status: str | None = None) -> None:
	if int(getattr(way_bill, "docstatus", 0) or 0) != 1:
		return
	if way_bill.is_new():
		return

	if previous_status is None:
		previous = way_bill.get_doc_before_save()
		if not previous:
			return
		previous_status = previous.status

	previous_status = _normalize_way_bill_status(previous_status)
	new_status = _normalize_way_bill_status(way_bill.status)
	if previous_status == new_status:
		return

	fieldname = WAY_BILL_STATUS_TIMESTAMP_FIELDS.get(new_status)
	if not fieldname or getattr(way_bill, fieldname, None):
		return

	way_bill.set(fieldname, now_datetime())
	_update_way_bill_duration_kpis(way_bill)


def _update_way_bill_duration_kpis(way_bill) -> None:
	from frappe.utils import time_diff_in_hours

	if way_bill.loading_arrival_time and way_bill.loading_departure_time:
		way_bill.actual_loading_duration = time_diff_in_hours(
			way_bill.loading_departure_time,
			way_bill.loading_arrival_time,
		)

	if way_bill.delivery_arrival_time and way_bill.delivery_departure_time:
		way_bill.actual_delivery_duration = time_diff_in_hours(
			way_bill.delivery_departure_time,
			way_bill.delivery_arrival_time,
		)

	if way_bill.actual_loading_duration or way_bill.actual_delivery_duration:
		loading_hours = way_bill.actual_loading_duration or 0
		delivery_hours = way_bill.actual_delivery_duration or 0
		way_bill.total_billable_hours = loading_hours + delivery_hours


def _parse_damage_details(damage_details):
	if not damage_details:
		return []
	if isinstance(damage_details, str):
		damage_details = frappe.parse_json(damage_details)
	if not isinstance(damage_details, list):
		return []
	rows = []
	for row in damage_details:
		if not isinstance(row, dict):
			continue
		location = (row.get("location") or "").strip()
		damage_type = (row.get("damage_type") or "").strip()
		if not location or not damage_type:
			continue
		rows.append(
			{
				"location": location,
				"damage_type": damage_type,
				"photo": (row.get("photo") or "").strip() or None,
				"notes": (row.get("notes") or "").strip() or None,
			}
		)
	return rows


def _parse_yard_slots(yard_slots):
	if not yard_slots:
		return []
	if isinstance(yard_slots, str):
		yard_slots = frappe.parse_json(yard_slots)
	if not isinstance(yard_slots, list):
		return []
	rows = []
	for row in yard_slots:
		if not isinstance(row, dict):
			continue
		container_number = (row.get("container_number") or "").strip()
		block = (row.get("yard_block") or "").strip()
		row_no = cint(row.get("yard_row"))
		bay = cint(row.get("yard_bay"))
		tier = cint(row.get("yard_tier"))
		if not container_number or not block or not row_no or not bay or not tier:
			continue
		rows.append(
			{
				"container_number": container_number,
				"yard_block": block,
				"yard_row": row_no,
				"yard_bay": bay,
				"yard_tier": tier,
			}
		)
	return rows


def _parse_container_conditions(container_conditions, fallback_condition=None, fallback_damage=None):
	rows = []
	if container_conditions:
		if isinstance(container_conditions, str):
			container_conditions = frappe.parse_json(container_conditions)
		if isinstance(container_conditions, list):
			for row in container_conditions:
				if not isinstance(row, dict):
					continue
				container_number = (row.get("container_number") or "").strip()
				if not container_number:
					continue
				condition = (row.get("condition") or "").strip() or "Sound"
				if condition not in ("Sound", "Damaged", "Unclean"):
					frappe.throw(
						_("Invalid condition for container {0}: {1}").format(container_number, condition)
					)
				damage_rows = _parse_damage_details(row.get("damage_details"))
				if condition == "Damaged" and not damage_rows:
					frappe.throw(
						_("Add at least one damage line for container {0}.").format(container_number)
					)
				rows.append(
					{
						"container_number": container_number,
						"condition": condition,
						"damage_details": damage_rows if condition == "Damaged" else [],
					}
				)

	if rows:
		return rows

	condition = (fallback_condition or "").strip() or None
	damage_rows = _parse_damage_details(fallback_damage)
	if condition == "Damaged" and not damage_rows:
		frappe.throw(_("Add at least one damage line when condition is Damaged."))
	if condition and condition not in ("Sound", "Damaged", "Unclean"):
		frappe.throw(_("Invalid container condition: {0}").format(condition))
	if not condition:
		return []
	return [
		{
			"container_number": "*",
			"condition": condition,
			"damage_details": damage_rows if condition == "Damaged" else [],
		}
	]


def _container_condition_map(parsed_rows):
	by_container = {}
	wildcard = None
	for row in parsed_rows or []:
		number = (row.get("container_number") or "").strip()
		if number == "*":
			wildcard = row
			continue
		if number:
			by_container[number] = row
	return by_container, wildcard


@frappe.whitelist()
def advance_way_bill_status(
	way_bill_name: str,
	new_status: str | None = None,
	eir_remarks: str | None = None,
	pod_attachment: str | None = None,
	pod_received: int | None = None,
	container_condition: str | None = None,
	damage_details: str | list | None = None,
	container_conditions: str | list | None = None,
	yard_slots: str | list | None = None,
	defer_route_diesel: int | None = None,
	defer_trip_money: int | None = None,
):
	if not way_bill_name:
		frappe.throw(_("Project Waybill name is required."))

	way_bill = frappe.get_doc("Project Waybill", way_bill_name)
	way_bill.check_permission("write")

	if int(way_bill.docstatus or 0) != 1:
		frappe.throw(_("Project Waybill must be submitted before status can be advanced."))

	current_status = _normalize_way_bill_status(way_bill.status)
	expected_next = get_next_way_bill_status(current_status)

	if not expected_next:
		frappe.throw(_("Project Waybill status cannot be advanced from {0}.").format(current_status))

	if new_status is None or not (new_status or "").strip():
		requested_status = expected_next
	else:
		requested_status = _normalize_way_bill_status(new_status)

	if requested_status != expected_next:
		frappe.throw(_("Next status must be {0}.").format(expected_next))

	from fleeto.api.eir_automation import auto_create_eirs_for_waybill

	has_containers = any(
		(row.get("container_number") or "").strip() for row in (way_bill.get("containers") or [])
	)
	has_materials = any(
		(row.get("material") or row.get("unique_name") or "").strip()
		for row in (way_bill.get("material_details") or [])
	)

	parsed_conditions = _parse_container_conditions(container_conditions, container_condition, damage_details)
	parsed_slots = _parse_yard_slots(yard_slots)

	op_activity = (way_bill.get("operation_activity") or "").strip()
	if (
		has_containers
		and requested_status == "Delivered"
		and op_activity.lower() == "shipping line"
		and not parsed_conditions
	):
		frappe.throw(_("Select Sound or Damaged for Shipping Line delivery."))

	if has_containers and requested_status == "Delivered" and op_activity.lower() == "shipping line":
		waybill_numbers = {
			(row.get("container_number") or "").strip()
			for row in (way_bill.get("containers") or [])
			if (row.get("container_number") or "").strip()
		}
		by_container, wildcard = _container_condition_map(parsed_conditions)
		if not wildcard:
			missing = sorted(waybill_numbers - set(by_container.keys()))
			if missing:
				frappe.throw(_("Missing condition for container(s): {0}").format(", ".join(missing)))
			unknown = sorted(set(by_container.keys()) - waybill_numbers)
			if unknown:
				frappe.throw(_("Unknown container(s) in condition list: {0}").format(", ".join(unknown)))

	created_eirs = []
	if has_containers:
		created_eirs = auto_create_eirs_for_waybill(
			way_bill,
			requested_status,
			remarks=(eir_remarks or "").strip() or None,
			container_conditions=parsed_conditions,
			yard_slots=parsed_slots,
		)

	uploaded_pod = (pod_attachment or "").strip()
	if requested_status == "Delivered" and pod_received is not None:
		received = cint(pod_received)
		way_bill.pod_received = received
		if uploaded_pod:
			way_bill.pod_attachment = uploaded_pod
		if received:
			way_bill.pod_received_by = frappe.session.user
			way_bill.pod_received_on = now_datetime()
			way_bill.pod_skipped_by = None
			way_bill.pod_skipped_on = None
		else:
			way_bill.pod_received_by = None
			way_bill.pod_received_on = None
			way_bill.pod_skipped_by = frappe.session.user
			way_bill.pod_skipped_on = now_datetime()

	if requested_status == "Leave":
		from fleeto.fleeto.doctype.project_waybill.project_waybill import (
			maybe_allocate_diesel_to_petroapp_on_leave,
			queue_deferred_route_diesel,
		)

		if cint(defer_route_diesel):
			queue_deferred_route_diesel(way_bill.name)
		else:
			maybe_allocate_diesel_to_petroapp_on_leave(way_bill)
		way_bill.reload()

	if cint(defer_trip_money):
		from fleeto.fleeto.doctype.project_waybill.project_waybill import queue_deferred_trip_money

		queue_deferred_trip_money(way_bill.name)
		way_bill.reload()

	way_bill.status = requested_status
	apply_way_bill_status_timestamps(way_bill, previous_status=current_status)
	way_bill.flags.material_gates_finalized = []
	way_bill.save()

	finalized_materials = []
	if has_materials:
		finalized_materials = list(way_bill.flags.get("material_gates_finalized") or [])
		if not finalized_materials:
			finalized_materials = way_bill.finalize_materials_for_status() or []

	if requested_status == "Delivered" and uploaded_pod:
		_link_pod_file(way_bill.name, uploaded_pod)

	return {
		"status": way_bill.status,
		"next_status": get_next_way_bill_status(way_bill.status),
		"created_eirs": created_eirs,
		"finalized_materials": finalized_materials,
	}


def _link_pod_file(way_bill_name: str, file_url: str) -> None:
	file_name = frappe.db.get_value("File", {"file_url": file_url}, "name")
	if not file_name:
		return

	frappe.db.set_value(
		"File",
		file_name,
		{
			"attached_to_doctype": "Project Waybill",
			"attached_to_name": way_bill_name,
			"attached_to_field": "pod_attachment",
		},
		update_modified=False,
	)
