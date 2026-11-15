import re

import frappe
from frappe import _

LICENSE_PLATE_PATTERN = re.compile(r"^[0-9]+ [A-Z]{2,}$")


def validate_vehicle_license_plate(doc, method=None):
	license_plate = (doc.license_plate or "").strip()
	if not license_plate:
		return
	if LICENSE_PLATE_PATTERN.fullmatch(license_plate):
		return
	frappe.throw(
		_("License Plate must be like {0} (numbers, a space, then 2 or more capital letters).").format(
			"1324 ADB"
		),
		title=_("Invalid License Plate"),
	)


@frappe.whitelist()
def get_vehicle_petroapp(vehicle):
	vehicle = (vehicle or "").strip()
	if not vehicle or not frappe.db.exists("Vehicle", vehicle):
		return {"exists": False, "reason": "missing"}
	if not frappe.has_permission("Vehicle", "read", vehicle):
		frappe.throw(_("You do not have permission to read this Vehicle."))

	doc = frappe.get_doc("Vehicle", vehicle)
	from fleeto.fleeto.doctype.project_waybill.project_waybill import _petroapp_plate

	plate = _petroapp_plate(doc)
	if not plate:
		return {"exists": False, "reason": "no_plate"}

	settings = frappe.get_single("PetroApp Settings")
	if not settings.enabled:
		return {"exists": False, "reason": "disabled", "plate": plate}

	account = (doc.get("custom_petroapp_account") or "").strip() or None
	environment = settings.environment
	if account:
		environment = frappe.db.get_value("PetroApp Account", account, "environment") or environment
	reference = {"reference_doctype": "Vehicle", "reference_name": doc.name}
	try:
		row = _lookup_petroapp_vehicle(environment, plate, account, reference)
	except Exception:
		frappe.log_error(title="PetroApp vehicle", message=frappe.get_traceback())
		return {"exists": False, "reason": "error", "plate": plate}

	if not row:
		return {"exists": False, "reason": "not_found", "plate": plate}

	from fleeto.fleeto.doctype.project_waybill.project_waybill import _active_trip_number

	trip_number = _active_trip_number(row)
	active_trips = []
	if trip_number:
		try:
			trip_row = _lookup_petroapp_trip(environment, trip_number, account, reference)
		except Exception:
			frappe.log_error(title="PetroApp vehicle trip", message=frappe.get_traceback())
			trip_row = None
		active_trips.append(_petroapp_trip_payload(trip_number, trip_row))

	return {
		"exists": True,
		"plate": plate,
		"account": account or "",
		"environment": environment or "",
		"vehicle": _petroapp_vehicle_payload(row),
		"consumption": _petroapp_consumption_payload(row),
		"active_trips": active_trips,
	}


def _lookup_petroapp_vehicle(environment, plate, account, reference):
	from petroapp.petroapp_integration.client import call

	from fleeto.fleeto.doctype.project_waybill.project_waybill import (
		_petroapp_rows,
		_plate_key,
		_vehicle_plate,
	)

	payload = call(
		environment,
		"get_vehicles",
		query={"page": 1, "plate": plate},
		record=False,
		account=account,
		**reference,
	)
	rows = _petroapp_rows(payload)
	wanted = _plate_key(plate)
	for row in rows:
		keys = (
			_plate_key(_vehicle_plate(row)),
			_plate_key(row.get("structure_no")),
		)
		if wanted and wanted in keys:
			return row
	if len(rows) == 1:
		return rows[0]
	return None


def _lookup_petroapp_trip(environment, trip_number, account, reference):
	from petroapp.petroapp_integration.client import call

	from fleeto.fleeto.doctype.project_waybill.project_waybill import _petroapp_rows

	payload = call(
		environment,
		"get_vehicles_trip_log",
		query={"page": 1, "trip_number": trip_number},
		record=False,
		account=account,
		**reference,
	)
	for row in _petroapp_rows(payload):
		if str(row.get("trip_number") or "").strip() == trip_number:
			return row
	return None


def _petroapp_vehicle_payload(row):
	from fleeto.fleeto.doctype.project_waybill.project_waybill import _vehicle_plate

	return {
		"id": row.get("vehicle_id") or "",
		"plate": _vehicle_plate(row),
		"arabic_plate": _join_values(row.get("arabic_plate_letter"), row.get("arabic_plate_number")),
		"branch": row.get("branch_name") or "",
		"brand": row.get("brand") or "",
		"model": row.get("model") or "",
		"type": row.get("type") or "",
		"fuel": row.get("fuel_type") or "",
		"year": row.get("year") or "",
		"active": row.get("active"),
		"method": row.get("consumption_method") or "",
		"consumption_type": row.get("consumption_type") or "",
		"odometer": row.get("odometer") if row.get("odometer") is not None else "",
		"structure_no": row.get("structure_no") or "",
		"chassis": row.get("chassis_number") or "",
		"trip_number": row.get("trip_number") or "",
	}


def _petroapp_consumption_payload(row):
	from fleeto.fleeto.doctype.project_waybill.project_waybill import _petroapp_amount

	return {
		"max_sar": _petroapp_amount(row.get("max_consumption_by_rial")),
		"current_sar": _petroapp_amount(row.get("current_consumption_by_rial")),
		"max_liters": _petroapp_amount(row.get("max_consumption_by_liters")),
		"current_liters": _petroapp_amount(row.get("current_consumption_by_liters")),
		"method": row.get("consumption_method") or "",
		"consumption_type": row.get("consumption_type") or "",
	}


def _petroapp_trip_payload(trip_number, row):
	from fleeto.fleeto.doctype.project_waybill.project_waybill import _petroapp_amount

	row = row or {}
	max_amount = _petroapp_amount(row.get("trip_consumption"))
	if max_amount is None:
		max_amount = _petroapp_amount(row.get("trip_consumption_by_rial"))
	consumed = _petroapp_amount(row.get("current_consumption_by_rial"))
	if consumed is None:
		consumed = _petroapp_amount(row.get("consumed"))
	remaining = _petroapp_amount(row.get("remaining_balance"))
	if remaining is None and max_amount is not None and consumed is not None:
		remaining = max_amount - consumed
	waybill = trip_number if frappe.db.exists("Project Waybill", trip_number) else ""
	active = row.get("active")
	if active in (None, ""):
		active = "Active"
	return {
		"trip_number": trip_number,
		"waybill": waybill,
		"branch": row.get("branch_name") or "",
		"start": row.get("trip_start") or row.get("trip_start_date") or "",
		"end": row.get("trip_end") or row.get("trip_end_date") or "",
		"max": max_amount,
		"consumed": consumed,
		"remaining": remaining,
		"active": active,
		"fuel": row.get("fuel_type") or "",
	}


def _join_values(*values):
	return " ".join(str(value).strip() for value in values if str(value or "").strip())
