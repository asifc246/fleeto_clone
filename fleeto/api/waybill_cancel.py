import frappe
from frappe import _

WAYBILL_CANCEL_REASONS = (
	"Vehicle Breakdown",
	"Vehicle Total Loss",
	"Vehicle Accident",
	"Other",
	"Container Transfer",
)
VEHICLE_CANCEL_REASONS = frozenset(
	{
		"Vehicle Breakdown",
		"Vehicle Total Loss",
		"Vehicle Accident",
	}
)
OTHER_CANCEL_REASON = "Other"
# set only by a Container Transfer that cancels and recreates the waybill; no vehicle status change
TRANSFER_CANCEL_REASON = "Container Transfer"


def normalize_cancel_reason(reason: str | None) -> str:
	return (reason or "").strip()


def is_vehicle_cancel_reason(reason: str | None) -> bool:
	return normalize_cancel_reason(reason) in VEHICLE_CANCEL_REASONS


def validate_cancel_reason(reason: str | None, detail: str | None = None) -> tuple[str, str]:
	reason = normalize_cancel_reason(reason)
	detail = (detail or "").strip()

	if not reason:
		frappe.throw(_("Cancel Reason is required."), title=_("Cancel Reason Required"))

	if reason not in WAYBILL_CANCEL_REASONS:
		frappe.throw(_("Invalid Cancel Reason: {0}").format(reason))

	if reason == OTHER_CANCEL_REASON and not detail:
		frappe.throw(
			_("Please specify the cancel reason detail."),
			title=_("Cancel Reason Detail Required"),
		)

	if reason not in (OTHER_CANCEL_REASON, TRANSFER_CANCEL_REASON):
		detail = ""

	return reason, detail


def apply_vehicle_status_for_cancel_reason(vehicle: str | None, reason: str | None) -> None:
	vehicle = (vehicle or "").strip()
	reason = normalize_cancel_reason(reason)
	if not vehicle or not is_vehicle_cancel_reason(reason):
		return
	if not frappe.db.exists("Vehicle", vehicle):
		return

	updates = {"custom_fleet_status": "Not Available"}
	if frappe.db.has_column("Vehicle", "custom_unavailable_reason"):
		updates["custom_unavailable_reason"] = reason

	frappe.db.set_value("Vehicle", vehicle, updates, update_modified=True)


@frappe.whitelist()
def set_waybill_cancel_reason(
	way_bill_name: str,
	cancel_reason: str,
	cancel_reason_detail: str | None = None,
):
	way_bill_name = (way_bill_name or "").strip()
	if not way_bill_name:
		frappe.throw(_("Project Waybill name is required."))

	way_bill = frappe.get_doc("Project Waybill", way_bill_name)
	way_bill.check_permission("write")

	if int(way_bill.docstatus or 0) != 1:
		frappe.throw(_("Project Waybill must be submitted before it can be canceled."))

	reason, detail = validate_cancel_reason(cancel_reason, cancel_reason_detail)
	way_bill.db_set(
		{
			"cancel_reason": reason,
			"cancel_reason_detail": detail,
		},
		update_modified=False,
	)

	return {
		"cancel_reason": reason,
		"cancel_reason_detail": detail,
	}


@frappe.whitelist()
def mark_vehicle_available(vehicle: str):
	"""Admin-only: set fleet status back to Available and clear unavailable reason."""
	if frappe.session.user != "Administrator" and "System Manager" not in frappe.get_roles():
		frappe.throw(_("Only System Manager can mark a vehicle available."), frappe.PermissionError)

	vehicle = (vehicle or "").strip()
	if not vehicle or not frappe.db.exists("Vehicle", vehicle):
		frappe.throw(_("Vehicle not found."))

	frappe.get_doc("Vehicle", vehicle).check_permission("write")

	updates = {"custom_fleet_status": "Available"}
	if frappe.db.has_column("Vehicle", "custom_unavailable_reason"):
		updates["custom_unavailable_reason"] = None

	frappe.db.set_value("Vehicle", vehicle, updates, update_modified=True)
	return {
		"vehicle": vehicle,
		"custom_fleet_status": "Available",
		"message": _("Vehicle marked as Available."),
	}
