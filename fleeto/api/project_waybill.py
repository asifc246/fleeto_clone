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


@frappe.whitelist()
def advance_way_bill_status(
	way_bill_name: str,
	new_status: str | None = None,
	eir_remarks: str | None = None,
	pod_attachment: str | None = None,
	pod_received: int | None = None,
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

	created_eirs = auto_create_eirs_for_waybill(
		way_bill, requested_status, remarks=(eir_remarks or "").strip() or None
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

	if requested_status == "Arrive" and cint(defer_trip_money):
		from fleeto.fleeto.doctype.project_waybill.project_waybill import queue_deferred_trip_money

		queue_deferred_trip_money(way_bill.name)
		way_bill.reload()

	way_bill.status = requested_status
	apply_way_bill_status_timestamps(way_bill, previous_status=current_status)
	way_bill.save()

	if requested_status == "Delivered" and uploaded_pod:
		_link_pod_file(way_bill.name, uploaded_pod)

	return {
		"status": way_bill.status,
		"next_status": get_next_way_bill_status(way_bill.status),
		"created_eirs": created_eirs,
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
