import frappe
from frappe import _
from frappe.utils import cint, getdate, now_datetime, nowdate

WAY_BILL_STATUS_ORDER = ("Create", "Loading", "Leave", "Arrive", "Delivered")
MONTHLY_WAY_BILL_STATUS_ORDER = ("Open", "Closed")
WAY_BILL_CANCELED_STATUS = "Canceled"
WAY_BILL_TERMINAL_STATUSES = frozenset({"Delivered", "Closed", WAY_BILL_CANCELED_STATUS, "Completed"})
LEGACY_CANCELED_STATUS = "Cancel"
WAY_BILL_STATUS_TIMESTAMP_FIELDS = {
	"Loading": "loading_arrival_time",
	"Leave": "loading_departure_time",
	"Arrive": "delivery_arrival_time",
	"Delivered": "delivery_departure_time",
}


def _project_transport_system_for_waybill(way_bill) -> str:
	project = (getattr(way_bill, "project", None) or "").strip()
	if not project:
		return ""
	if not frappe.get_meta("Project").has_field("custom_transportation_system"):
		return ""
	return (frappe.db.get_value("Project", project, "custom_transportation_system") or "").strip()


def is_monthly_chargeable_waybill(way_bill) -> bool:
	waybill_type = (getattr(way_bill, "waybill_type", None) or "").strip()
	if waybill_type != "Chargeable":
		return False
	return _project_transport_system_for_waybill(way_bill) == "Monthly Basic"


def is_container_movement_chargeable_waybill(way_bill) -> bool:
	waybill_type = (getattr(way_bill, "waybill_type", None) or "").strip()
	if waybill_type != "Chargeable":
		return False
	return _project_transport_system_for_waybill(way_bill) == "Container Movement"


def uses_open_closed_waybill_status(way_bill) -> bool:
	return is_monthly_chargeable_waybill(way_bill) or is_container_movement_chargeable_waybill(way_bill)


def get_way_bill_status_order(way_bill=None) -> tuple[str, ...]:
	if way_bill is not None and uses_open_closed_waybill_status(way_bill):
		return MONTHLY_WAY_BILL_STATUS_ORDER
	return WAY_BILL_STATUS_ORDER


def get_default_way_bill_status(way_bill=None) -> str:
	if way_bill is not None and uses_open_closed_waybill_status(way_bill):
		return "Open"
	return "Create"


MONTHLY_OPEN_BLOCKED_STATUSES = frozenset(
	{"Closed", WAY_BILL_CANCELED_STATUS, LEGACY_CANCELED_STATUS, "Delivered", "Completed"}
)


def get_project_custom_assigned_truck_vehicles(project: str) -> list[str]:
	project = (project or "").strip()
	if not project:
		return []
	if not frappe.get_meta("Project").has_field("custom_assigned_trucks"):
		return []
	return [
		(vehicle or "").strip()
		for vehicle in frappe.get_all(
			"Assigned Truck",
			filters={
				"parent": project,
				"parenttype": "Project",
				"parentfield": "custom_assigned_trucks",
			},
			pluck="vehicle",
			distinct=True,
		)
		if (vehicle or "").strip()
	]


def validate_monthly_chargeable_vehicle_open(way_bill) -> None:
	"""Monthly Chargeable vehicle rules:
	- Any open Monthly Chargeable for the vehicle (any project) must be closed first.
	- Same project + vehicle: another waybill is only allowed in a different month.
	"""
	if int(getattr(way_bill, "docstatus", 0) or 0) == 2:
		return
	if not is_monthly_chargeable_waybill(way_bill):
		return

	from fleeto.api.monthly_chargeable import (
		_find_monthly_chargeable_same_month,
		_find_open_monthly_chargeable,
	)

	status = _normalize_way_bill_status(getattr(way_bill, "status", None), way_bill)
	vehicle = (getattr(way_bill, "vehicle", None) or "").strip()
	if not vehicle:
		return

	project = (getattr(way_bill, "project", None) or "").strip()
	exclude = (getattr(way_bill, "name", None) or "").strip()
	assigned = set(get_project_custom_assigned_truck_vehicles(project))
	if vehicle not in assigned:
		frappe.throw(
			_("Vehicle {0} is not on Assigned Trucks for project {1}.").format(
				frappe.bold(vehicle), frappe.bold(project)
			),
			title=_("Vehicle Not Assigned"),
		)

	if status not in MONTHLY_OPEN_BLOCKED_STATUSES:
		existing = _find_open_monthly_chargeable(vehicle, exclude=exclude)
		if existing:
			other_name = existing.get("name")
			other_project = (existing.get("project") or "").strip()
			if other_project and project and other_project == project:
				frappe.throw(
					_(
						"Close Monthly Chargeable waybill {0} for vehicle {1} on this project before creating another."
					).format(
						frappe.bold(other_name),
						frappe.bold(vehicle),
					),
					title=_("Previous Waybill Still Open"),
				)
			frappe.throw(
				_(
					"Vehicle {0} already has open Monthly Chargeable waybill {1} on project {2}. "
					"Close it before using this vehicle on another project."
				).format(
					frappe.bold(vehicle),
					frappe.bold(other_name),
					frappe.bold(other_project or _("Unknown")),
				),
				title=_("Vehicle Already Open"),
			)

	start = getattr(way_bill, "start", None) or getattr(way_bill, "posting_date", None)
	same_month = _find_monthly_chargeable_same_month(
		project, vehicle, start, exclude=exclude
	)
	if same_month and status not in MONTHLY_OPEN_BLOCKED_STATUSES:
		from fleeto.api.monthly_chargeable import can_create_monthly_despite_same_month

		if can_create_monthly_despite_same_month(project, same_month):
			return
		same_status = (same_month.get("status") or "").strip()
		if same_status == "Closed":
			frappe.throw(
				_(
					"Vehicle {0} already has Closed Monthly Chargeable waybill {1} for this month on project {2}. "
					"Only users listed under Allowed Same-Month Reopen Users on the project may create another."
				).format(
					frappe.bold(vehicle),
					frappe.bold(same_month.get("name")),
					frappe.bold(project or _("Unknown")),
				),
				title=_("Same Month Not Allowed"),
			)
		frappe.throw(
			_(
				"Vehicle {0} already has Monthly Chargeable waybill {1} for this month on project {2}. "
				"Create the next chargeable in a new month."
			).format(
				frappe.bold(vehicle),
				frappe.bold(same_month.get("name")),
				frappe.bold(project or _("Unknown")),
			),
			title=_("Same Month Not Allowed"),
		)


def _normalize_way_bill_status(status: str | None, way_bill=None) -> str:
	normalized = (status or "").strip() or get_default_way_bill_status(way_bill)
	if normalized == LEGACY_CANCELED_STATUS:
		return WAY_BILL_CANCELED_STATUS
	return normalized


def is_terminal_way_bill_status(status: str | None) -> bool:
	return _normalize_way_bill_status(status) in WAY_BILL_TERMINAL_STATUSES


def get_terminal_way_bill_status_filter_values() -> list[str]:
	return sorted(WAY_BILL_TERMINAL_STATUSES | {LEGACY_CANCELED_STATUS})


def _status_index(status: str, way_bill=None) -> int | None:
	order = get_way_bill_status_order(way_bill)
	try:
		return order.index(status)
	except ValueError:
		return None


def get_next_way_bill_status(current_status: str | None, way_bill=None) -> str | None:
	current = _normalize_way_bill_status(current_status, way_bill)
	if current in WAY_BILL_TERMINAL_STATUSES:
		return None

	order = get_way_bill_status_order(way_bill)
	status_index = _status_index(current, way_bill)
	if status_index is None or status_index + 1 >= len(order):
		return None

	return order[status_index + 1]


def get_allowed_way_bill_statuses(current_status: str | None, way_bill=None) -> list[str]:
	current = _normalize_way_bill_status(current_status, way_bill)
	next_status = get_next_way_bill_status(current, way_bill)
	if next_status:
		return [current, next_status]
	return [current]


def validate_way_bill_status_transition(way_bill) -> None:
	docstatus = int(getattr(way_bill, "docstatus", 0) or 0)
	open_closed = uses_open_closed_waybill_status(way_bill)

	if docstatus == 0:
		way_bill.status = get_default_way_bill_status(way_bill)
		return

	if docstatus == 2:
		way_bill.status = WAY_BILL_CANCELED_STATUS
		return

	if way_bill.is_new():
		return

	# Submitted Open/Closed chargeable waybills start at Open.
	if open_closed and _normalize_way_bill_status(way_bill.status, way_bill) in (
		"Create",
		"Loading",
		"",
	):
		way_bill.status = "Open"

	previous = way_bill.get_doc_before_save()
	if not previous:
		return

	previous_status = _normalize_way_bill_status(previous.status, way_bill)
	new_status = _normalize_way_bill_status(way_bill.status, way_bill)
	if previous_status == new_status:
		return

	# Allow first save after enabling Open/Closed chargeable to jump Create -> Open.
	if open_closed and previous_status == "Create" and new_status == "Open":
		return

	next_status = get_next_way_bill_status(previous_status, way_bill)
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


def apply_container_movement_closing_date(way_bill, previous_status: str | None = None) -> None:
	if not is_container_movement_chargeable_waybill(way_bill):
		return
	if not getattr(way_bill, "meta", None) or not way_bill.meta.has_field("end"):
		return

	if previous_status is None:
		previous = way_bill.get_doc_before_save()
		if not previous:
			return
		previous_status = previous.status

	previous_status = _normalize_way_bill_status(previous_status, way_bill)
	new_status = _normalize_way_bill_status(way_bill.status, way_bill)
	if new_status != "Closed" or previous_status == "Closed":
		return

	way_bill.end = getdate(nowdate())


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

	apply_container_movement_closing_date(way_bill, previous_status=previous_status)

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

	current_status = _normalize_way_bill_status(way_bill.status, way_bill)
	expected_next = get_next_way_bill_status(current_status, way_bill)

	if not expected_next:
		frappe.throw(_("Project Waybill status cannot be advanced from {0}.").format(current_status))

	if new_status is None or not (new_status or "").strip():
		requested_status = expected_next
	else:
		requested_status = _normalize_way_bill_status(new_status, way_bill)

	if requested_status != expected_next:
		frappe.throw(_("Next status must be {0}.").format(expected_next))

	if requested_status == "Closed" and is_container_movement_chargeable_waybill(way_bill):
		from fleeto.api.monthly_chargeable import assert_cm_chargeable_can_close

		assert_cm_chargeable_can_close(way_bill)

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

	if cint(defer_trip_money):
		from fleeto.fleeto.doctype.project_waybill.project_waybill import queue_deferred_trip_money

		queue_deferred_trip_money(way_bill.name)
		way_bill.reload()

	way_bill.status = requested_status
	apply_container_movement_closing_date(way_bill, previous_status=current_status)
	apply_way_bill_status_timestamps(way_bill, previous_status=current_status)
	way_bill.save()

	if requested_status == "Delivered" and uploaded_pod:
		_link_pod_file(way_bill.name, uploaded_pod)

	return {
		"status": way_bill.status,
		"next_status": get_next_way_bill_status(way_bill.status, way_bill),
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
