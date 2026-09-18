import frappe
from frappe import _
from frappe.model.mapper import get_mapped_doc
from frappe.utils import cint

from fleeto.api.project_waybill import (
	get_terminal_way_bill_status_filter_values,
	is_terminal_way_bill_status,
)


def _vehicle_has_open_trip(
	vehicle: str,
	pending_way_bill: tuple[str, str] | None = None,
	exclude_way_bill: str | None = None,
) -> bool:
	vehicle = (vehicle or "").strip()
	if not vehicle:
		return False

	exclude_way_bill = (exclude_way_bill or "").strip()
	for row in frappe.get_all(
		"Project Waybill",
		filters={"docstatus": 1, "vehicle": vehicle},
		fields=["name", "status"],
	):
		if exclude_way_bill and row.name == exclude_way_bill:
			continue
		status = row.status
		if pending_way_bill and row.name == pending_way_bill[0]:
			status = pending_way_bill[1]
		if not is_terminal_way_bill_status(status):
			return True
	return False


def _driver_has_open_trip(
	driver: str,
	pending_way_bill: tuple[str, str] | None = None,
	exclude_way_bill: str | None = None,
) -> bool:
	driver = (driver or "").strip()
	if not driver:
		return False

	exclude_way_bill = (exclude_way_bill or "").strip()
	for row in frappe.get_all(
		"Project Waybill",
		filters={"docstatus": 1, "driver": driver},
		fields=["name", "status"],
	):
		if exclude_way_bill and row.name == exclude_way_bill:
			continue
		status = row.status
		if pending_way_bill and row.name == pending_way_bill[0]:
			status = pending_way_bill[1]
		if not is_terminal_way_bill_status(status):
			return True
	return False


def sync_trip_allocation(
	vehicle: str | None = None,
	driver: str | None = None,
	pending_way_bill: tuple[str, str] | None = None,
):
	vehicle = (vehicle or "").strip()
	driver = (driver or "").strip()

	if vehicle and frappe.db.exists("Vehicle", vehicle):
		frappe.db.set_value(
			"Vehicle",
			vehicle,
			"custom_allocation_status",
			"Not Available" if _vehicle_has_open_trip(vehicle, pending_way_bill) else "Available",
		)

	if driver and frappe.db.exists("Driver", driver):
		frappe.db.set_value(
			"Driver",
			driver,
			"custom_allocation_status",
			"Not Available" if _driver_has_open_trip(driver, pending_way_bill) else "Available",
		)


def sync_trip_allocation_for_way_bill(way_bill, previous=None):
	pending_way_bill = None
	if getattr(way_bill, "name", None):
		pending_way_bill = (way_bill.name, way_bill.status)

	outsource = cint(getattr(way_bill, "outsource_transport", 0))
	vehicle = None if outsource else getattr(way_bill, "vehicle", None)
	sync_trip_allocation(
		vehicle,
		getattr(way_bill, "driver", None),
		pending_way_bill=pending_way_bill,
	)
	if previous:
		previous_vehicle = (getattr(previous, "vehicle", None) or "").strip()
		previous_driver = (getattr(previous, "driver", None) or "").strip()
		current_vehicle = (getattr(way_bill, "vehicle", None) or "").strip()
		current_driver = (getattr(way_bill, "driver", None) or "").strip()
		previous_outsource = cint(getattr(previous, "outsource_transport", 0))

		if previous_vehicle and previous_vehicle != current_vehicle and not previous_outsource:
			sync_trip_allocation(vehicle=previous_vehicle, pending_way_bill=pending_way_bill)
		if previous_driver and previous_driver != current_driver:
			sync_trip_allocation(driver=previous_driver, pending_way_bill=pending_way_bill)

	sync_live_project_for_way_bill(way_bill, pending_way_bill=pending_way_bill)


def sync_all_trip_allocations():
	vehicles = frappe.get_all("Vehicle", pluck="name")
	drivers = frappe.get_all("Driver", pluck="name")
	for vehicle in vehicles:
		sync_trip_allocation(vehicle=vehicle)
	for driver in drivers:
		sync_trip_allocation(driver=driver)


def sync_all_active_assignment_fleet():
	for assignment_name in frappe.get_all(
		"Fleet Truck Driver Assign", filters={"status": "Active"}, pluck="name"
	):
		sync_assignment_fleet_locked(frappe.get_doc("Fleet Truck Driver Assign", assignment_name))


@frappe.whitelist()
def repair_all_fleet_live_project_data():
	"""Rebuild custom_live_project and related fleet fields from active assignments and open trips."""
	touched_vehicles: set[str] = set()
	touched_drivers: set[str] = set()
	active_assignments = 0
	open_way_bills = 0
	cleared_vehicles = 0
	cleared_drivers = 0

	for assignment_name in frappe.get_all(
		"Fleet Truck Driver Assign", filters={"status": "Active"}, pluck="name"
	):
		assignment = frappe.get_doc("Fleet Truck Driver Assign", assignment_name)
		sync_assignment_fleet_locked(assignment)
		active_assignments += 1
		if assignment.vehicle:
			touched_vehicles.add((assignment.vehicle or "").strip())
		touched_drivers.update(get_driver_ids_from_assignment(assignment))

	for row in frappe.get_all(
		"Project Waybill",
		filters={"docstatus": 1, "status": ["not in", get_terminal_way_bill_status_filter_values()]},
		fields=["name"],
	):
		way_bill = frappe.get_doc("Project Waybill", row.name)
		sync_live_project_for_way_bill(way_bill)
		sync_trip_allocation(
			getattr(way_bill, "vehicle", None),
			getattr(way_bill, "driver", None),
			pending_way_bill=(way_bill.name, way_bill.status),
		)
		open_way_bills += 1
		vehicle = (getattr(way_bill, "vehicle", None) or "").strip()
		driver = (getattr(way_bill, "driver", None) or "").strip()
		if vehicle:
			touched_vehicles.add(vehicle)
		if driver:
			touched_drivers.add(driver)

	for vehicle in frappe.get_all("Vehicle", pluck="name"):
		vehicle = (vehicle or "").strip()
		if not vehicle or vehicle in touched_vehicles:
			continue

		fleet_status = frappe.db.get_value("Vehicle", vehicle, "custom_fleet_status") or "Available"
		live_project = frappe.db.get_value("Vehicle", vehicle, "custom_live_project")
		unavailable_reason = ""
		if frappe.db.has_column("Vehicle", "custom_unavailable_reason"):
			unavailable_reason = (
				frappe.db.get_value("Vehicle", vehicle, "custom_unavailable_reason") or ""
			).strip()
		# Keep vehicles marked unavailable for cancel reasons (breakdown/accident/etc.).
		if unavailable_reason:
			continue
		if fleet_status == "Available" and not live_project:
			continue

		frappe.db.set_value(
			"Vehicle",
			vehicle,
			{
				"custom_fleet_status": "Available",
				"custom_live_project": None,
			},
		)
		sync_trip_allocation(vehicle=vehicle)
		cleared_vehicles += 1

	for driver in frappe.get_all("Driver", pluck="name"):
		driver = (driver or "").strip()
		if not driver or driver in touched_drivers:
			continue

		fleet_status = frappe.db.get_value("Driver", driver, "custom_fleet_availability") or "Available"
		live_project = frappe.db.get_value("Driver", driver, "custom_live_project")
		assigned_vehicle = frappe.db.get_value("Driver", driver, "custom_assigned_vehicle")
		if fleet_status == "Available" and not live_project and not assigned_vehicle:
			continue

		frappe.db.set_value(
			"Driver",
			driver,
			{
				"custom_fleet_availability": "Available",
				"custom_assigned_vehicle": None,
				"custom_live_project": None,
			},
		)
		sync_trip_allocation(driver=driver)
		cleared_drivers += 1

	frappe.db.commit()

	return {
		"active_assignments": active_assignments,
		"open_way_bills": open_way_bills,
		"cleared_vehicles": cleared_vehicles,
		"cleared_drivers": cleared_drivers,
		"message": _(
			"Repaired fleet live project data. Active assignments: {0}, open Project Waybills: {1}, cleared vehicles: {2}, cleared drivers: {3}."
		).format(active_assignments, open_way_bills, cleared_vehicles, cleared_drivers),
	}


def get_driver_ids_from_assignment(assignment_doc) -> list[str]:
	return [
		(row.driver or "").strip() for row in (assignment_doc.driver_list or []) if (row.driver or "").strip()
	]


def get_primary_driver_row(assignment_doc):
	primary_rows = [row for row in (assignment_doc.driver_list or []) if row.primary_driver]
	if len(primary_rows) == 1:
		return primary_rows[0]
	if len(assignment_doc.driver_list or []) == 1:
		return assignment_doc.driver_list[0]
	return None


def sync_primary_driver_fields(assignment_doc):
	primary_row = get_primary_driver_row(assignment_doc)
	if primary_row:
		assignment_doc.driver = primary_row.driver
		assignment_doc.driver_name = primary_row.driver_name or frappe.db.get_value(
			"Driver", primary_row.driver, "full_name"
		)
	else:
		assignment_doc.driver = None
		assignment_doc.driver_name = None


def assert_vehicle_and_drivers_available(
	vehicle: str, driver_ids: list[str], exclude_assignment: str | None = None
):
	vehicle = (vehicle or "").strip()
	if not vehicle:
		frappe.throw(_("Vehicle is required."))

	vehicle_status = frappe.db.get_value("Vehicle", vehicle, "custom_fleet_status") or "Available"
	if vehicle_status != "Available":
		reason = ""
		if frappe.db.has_column("Vehicle", "custom_unavailable_reason"):
			reason = (frappe.db.get_value("Vehicle", vehicle, "custom_unavailable_reason") or "").strip()
		detail = f" ({reason})" if reason else ""
		frappe.throw(
			_("Vehicle {0} is not available{1}.").format(vehicle, detail),
			title=_("Vehicle Not Available"),
		)

	if not _is_available_for_dispatch("Vehicle", vehicle):
		frappe.throw(
			_("Vehicle {0} is on an open trip and cannot be assigned.").format(vehicle),
			title=_("Vehicle Not Available"),
		)

	for driver_id in driver_ids:
		driver_status = frappe.db.get_value("Driver", driver_id, "custom_fleet_availability") or "Available"
		if driver_status != "Available":
			active_assignment = _get_active_assignment_for_driver(driver_id, exclude_assignment)
			if active_assignment:
				frappe.throw(
					_("Driver {0} is already assigned in {1}.").format(driver_id, active_assignment),
					title=_("Driver Not Available"),
				)
			frappe.throw(
				_("Driver {0} is not available.").format(driver_id),
				title=_("Driver Not Available"),
			)
		elif not _is_available_for_dispatch("Driver", driver_id):
			frappe.throw(
				_("Driver {0} is on an open trip and cannot be assigned.").format(driver_id),
				title=_("Driver Not Available"),
			)


def _active_assignment_filters(extra: dict | None = None) -> dict:
	filters = {"status": "Active"}
	if extra:
		filters.update(extra)
	return filters


def _project_uses_shared_fleet(project: str | None) -> bool:
	project = (project or "").strip()
	if not project:
		return False
	if not frappe.get_meta("Project").has_field("custom_using_shared_fleet"):
		return False
	return cint(frappe.db.get_value("Project", project, "custom_using_shared_fleet"))


def _shared_fleet_assignment_filters(company: str | None = None) -> dict | None:
	if not frappe.get_meta("Fleet Truck Driver Assign").has_field("shared_between_project"):
		return None
	return _active_assignment_filters({"shared_between_project": 1})


def _unique_names(values: list[str] | None) -> list[str]:
	seen: set[str] = set()
	out: list[str] = []
	for value in values or []:
		value = (value or "").strip()
		if value and value not in seen:
			seen.add(value)
			out.append(value)
	return out


def _get_shared_fleet_assignment_names(company: str | None = None) -> list[str]:
	filters = _shared_fleet_assignment_filters(company)
	if not filters:
		return []
	return frappe.get_all("Fleet Truck Driver Assign", filters=filters, pluck="name")


def _get_shared_fleet_vehicles(company: str | None = None) -> list[str]:
	filters = _shared_fleet_assignment_filters(company)
	if not filters:
		return []
	return _unique_names(
		frappe.get_all("Fleet Truck Driver Assign", filters=filters, pluck="vehicle", distinct=True)
	)


def _get_active_assignment_for_vehicle(vehicle: str, exclude_assignment: str | None = None) -> str | None:
	filters = _active_assignment_filters({"vehicle": vehicle})
	if exclude_assignment:
		filters["name"] = ["!=", exclude_assignment]
	return frappe.db.get_value("Fleet Truck Driver Assign", filters, "name")


def _get_active_assignment_for_driver(driver: str, exclude_assignment: str | None = None) -> str | None:
	assignments = frappe.get_all(
		"Fleet Truck Driver Assign", filters=_active_assignment_filters(), pluck="name"
	)
	for assignment_name in assignments:
		if exclude_assignment and assignment_name == exclude_assignment:
			continue
		if frappe.db.exists(
			"Fleet Truck Driver Assignment Item",
			{"parent": assignment_name, "parenttype": "Fleet Truck Driver Assign", "driver": driver},
		):
			return assignment_name
	return None


def _get_fleet_availability_status(doctype: str, name: str) -> str:
	if not name or not frappe.db.exists(doctype, name):
		return "Available"
	if doctype == "Driver":
		return frappe.db.get_value("Driver", name, "custom_fleet_availability") or "Available"
	return frappe.db.get_value("Vehicle", name, "custom_fleet_status") or "Available"


def _is_on_active_assignment(doctype: str, name: str, truck_driver_assign: str | None) -> bool:
	truck_driver_assign = (truck_driver_assign or "").strip()
	if not truck_driver_assign:
		return False

	if doctype == "Vehicle":
		return (
			frappe.db.get_value("Fleet Truck Driver Assign", truck_driver_assign, "vehicle") or ""
		).strip() == name

	return frappe.db.exists(
		"Fleet Truck Driver Assignment Item",
		{"parent": truck_driver_assign, "parenttype": "Fleet Truck Driver Assign", "driver": name},
	)


def _is_on_fleet_and_working(doctype: str, name: str, truck_driver_assign: str | None = None) -> bool:
	name = (name or "").strip()
	if not name:
		return True

	if _get_fleet_availability_status(doctype, name) == "Available":
		return True

	return _is_on_active_assignment(doctype, name, truck_driver_assign)


def _is_available_for_dispatch(doctype: str, name: str, exclude_way_bill: str | None = None) -> bool:
	name = (name or "").strip()
	if not name:
		return True

	if doctype == "Vehicle":
		return not _vehicle_has_open_trip(name, exclude_way_bill=exclude_way_bill)
	return not _driver_has_open_trip(name, exclude_way_bill=exclude_way_bill)


def assert_allocation_available(vehicle: str, driver: str | None = None, exclude_way_bill: str | None = None):
	vehicle = (vehicle or "").strip()
	if vehicle:
		unavailable_reason = ""
		if frappe.db.has_column("Vehicle", "custom_unavailable_reason"):
			unavailable_reason = (
				frappe.db.get_value("Vehicle", vehicle, "custom_unavailable_reason") or ""
			).strip()
		if unavailable_reason:
			frappe.throw(
				_("Vehicle {0} is not available ({1}).").format(vehicle, unavailable_reason),
				title=_("Vehicle Not Ready"),
			)

		fleet_status = frappe.db.get_value("Vehicle", vehicle, "custom_fleet_status") or "Available"
		if fleet_status != "Available" and not _get_active_assignment_for_vehicle(vehicle):
			frappe.throw(
				_("Vehicle {0} is not available.").format(vehicle),
				title=_("Vehicle Not Ready"),
			)

		if not _is_available_for_dispatch("Vehicle", vehicle, exclude_way_bill=exclude_way_bill):
			frappe.throw(
				_("Vehicle {0} is not available for dispatch.").format(vehicle),
				title=_("Vehicle Not Ready"),
			)

	driver = (driver or "").strip()
	if driver and not _is_available_for_dispatch("Driver", driver, exclude_way_bill=exclude_way_bill):
		frappe.throw(
			_("Driver {0} is not available for dispatch.").format(driver),
			title=_("Driver Not Ready"),
		)


def _resolve_live_project(project: str | None = None, customer: str | None = None) -> str | None:
	project = (project or "").strip()
	if project and frappe.db.exists("Project", project):
		return project
	return None


def _resolve_live_project_from_way_bill(way_bill) -> str | None:
	way_bill_project = (getattr(way_bill, "project", None) or "").strip()
	if way_bill_project:
		return _resolve_live_project(way_bill_project)

	assignment_name = find_active_assignment_for_way_bill(way_bill)
	if not assignment_name:
		return None

	assignment_project = frappe.db.get_value("Fleet Truck Driver Assign", assignment_name, "project")
	return _resolve_live_project(assignment_project)


def _set_live_project_on_fleet(
	*,
	vehicle: str | None = None,
	driver: str | None = None,
	driver_ids: list[str] | None = None,
	live_project: str | None,
):
	live_project = live_project or None
	vehicle = (vehicle or "").strip()
	driver = (driver or "").strip()
	target_driver_ids = list(driver_ids or [])
	if driver and driver not in target_driver_ids:
		target_driver_ids.append(driver)

	if vehicle and frappe.db.exists("Vehicle", vehicle):
		frappe.db.set_value("Vehicle", vehicle, "custom_live_project", live_project)

	for driver_id in target_driver_ids:
		driver_id = (driver_id or "").strip()
		if driver_id and frappe.db.exists("Driver", driver_id):
			frappe.db.set_value("Driver", driver_id, "custom_live_project", live_project)


def sync_live_project_for_way_bill(way_bill, pending_way_bill: tuple[str, str] | None = None):
	if int(getattr(way_bill, "docstatus", 0) or 0) != 1:
		return

	if pending_way_bill is None and getattr(way_bill, "name", None):
		pending_way_bill = (way_bill.name, way_bill.status)

	if is_terminal_way_bill_status(getattr(way_bill, "status", None)):
		restore_live_project_after_trip(way_bill, pending_way_bill=pending_way_bill)
		return

	live_project = _resolve_live_project_from_way_bill(way_bill)
	if not live_project:
		return

	vehicle = None if cint(getattr(way_bill, "outsource_transport", 0)) else getattr(way_bill, "vehicle", None)
	_set_live_project_on_fleet(
		vehicle=vehicle,
		driver=getattr(way_bill, "driver", None),
		live_project=live_project,
	)


def restore_live_project_after_trip(way_bill, pending_way_bill: tuple[str, str] | None = None):
	assignment_name = find_active_assignment_for_way_bill(way_bill)
	if assignment_name:
		assignment = frappe.get_doc("Fleet Truck Driver Assign", assignment_name)
		if assignment.status == "Active":
			live_project = _resolve_live_project(assignment.project, assignment.customer)
			sync_assignment_fleet_locked(
				assignment,
				live_project=live_project,
				pending_way_bill=pending_way_bill,
			)
			return

	vehicle = (getattr(way_bill, "vehicle", None) or "").strip()
	driver = (getattr(way_bill, "driver", None) or "").strip()

	if vehicle and not _get_active_assignment_for_vehicle(vehicle):
		frappe.db.set_value("Vehicle", vehicle, "custom_live_project", None)
	if driver and not _get_active_assignment_for_driver(driver):
		frappe.db.set_value("Driver", driver, "custom_live_project", None)


def mark_fleet_unavailable(
	vehicle: str, driver_ids: list[str], project: str | None = None, customer: str | None = None
):
	live_project = _resolve_live_project(project, customer)
	vehicle = (vehicle or "").strip()

	if vehicle and frappe.db.exists("Vehicle", vehicle):
		frappe.db.set_value(
			"Vehicle",
			vehicle,
			{
				"custom_fleet_status": "Not Available",
				"custom_live_project": live_project,
				"custom_allocation_status": "Available",
			},
		)

	for driver_id in driver_ids:
		driver_id = (driver_id or "").strip()
		if not driver_id or not frappe.db.exists("Driver", driver_id):
			continue
		frappe.db.set_value(
			"Driver",
			driver_id,
			{
				"custom_fleet_availability": "Not Available",
				"custom_assigned_vehicle": vehicle or None,
				"custom_live_project": live_project,
				"custom_allocation_status": "Available",
			},
		)


def mark_drivers_fleet_available(driver_ids: list[str]):
	for driver_id in driver_ids:
		driver_id = (driver_id or "").strip()
		if not driver_id or not frappe.db.exists("Driver", driver_id):
			continue
		if _get_active_assignment_for_driver(driver_id):
			continue
		frappe.db.set_value(
			"Driver",
			driver_id,
			{
				"custom_fleet_availability": "Available",
				"custom_assigned_vehicle": None,
				"custom_live_project": None,
			},
		)
		sync_trip_allocation(driver=driver_id)


def mark_vehicle_fleet_available(vehicle: str):
	vehicle = (vehicle or "").strip()
	if not vehicle or not frappe.db.exists("Vehicle", vehicle):
		return
	if _get_active_assignment_for_vehicle(vehicle):
		return
	frappe.db.set_value(
		"Vehicle",
		vehicle,
		{
			"custom_fleet_status": "Available",
			"custom_live_project": None,
		},
	)
	sync_trip_allocation(vehicle=vehicle)


def mark_fleet_available(vehicle: str, driver_ids: list[str]):
	mark_drivers_fleet_available(driver_ids)
	mark_vehicle_fleet_available(vehicle)


def sync_assignment_fleet_locked(
	assignment_doc,
	live_project: str | None = None,
	pending_way_bill: tuple[str, str] | None = None,
):
	live_project = (
		live_project
		if live_project is not None
		else _resolve_live_project(assignment_doc.project, assignment_doc.customer)
	)
	vehicle = (assignment_doc.vehicle or "").strip()
	driver_ids = get_driver_ids_from_assignment(assignment_doc)

	if vehicle and frappe.db.exists("Vehicle", vehicle):
		frappe.db.set_value(
			"Vehicle",
			vehicle,
			{
				"custom_fleet_status": "Not Available",
				"custom_live_project": live_project,
			},
		)
		sync_trip_allocation(vehicle=vehicle, pending_way_bill=pending_way_bill)

	for driver_id in driver_ids:
		driver_id = (driver_id or "").strip()
		if not driver_id or not frappe.db.exists("Driver", driver_id):
			continue
		frappe.db.set_value(
			"Driver",
			driver_id,
			{
				"custom_fleet_availability": "Not Available",
				"custom_assigned_vehicle": vehicle or None,
				"custom_live_project": live_project,
			},
		)
		sync_trip_allocation(driver=driver_id, pending_way_bill=pending_way_bill)


def sync_project_assigned_trucks(assignment_doc):
	project = (assignment_doc.project or "").strip()
	if not project or not frappe.db.exists("Project", project):
		return

	assignment_name = (assignment_doc.name or "").strip()
	if not assignment_name:
		return

	parent_filters = {
		"parent": project,
		"parenttype": "Project",
		"parentfield": "custom_assigned_trucks",
	}

	for row_name in frappe.get_all(
		"Assigned Truck",
		filters={**parent_filters, "truck_driver_assign": ["in", ["", None]]},
		pluck="name",
	):
		frappe.delete_doc("Assigned Truck", row_name, force=1, ignore_permissions=True)

	if assignment_doc.status == "Active":
		row_data = {
			"vehicle": assignment_doc.vehicle,
			"truck_driver_assign": assignment_name,
			"fully_assigned": int(assignment_doc.fully_assign or 0),
			"temporary_assigned": int(assignment_doc.temporary_assign or 0),
		}
		existing_name = frappe.db.get_value(
			"Assigned Truck",
			{**parent_filters, "truck_driver_assign": assignment_name},
		)
		if existing_name:
			frappe.db.set_value("Assigned Truck", existing_name, row_data)
			return

		child = frappe.new_doc("Assigned Truck")
		child.update(parent_filters)
		child.update(row_data)
		child.insert(ignore_permissions=True)
		return

	for row_name in frappe.get_all(
		"Assigned Truck",
		filters={**parent_filters, "truck_driver_assign": assignment_name},
		pluck="name",
	):
		frappe.delete_doc("Assigned Truck", row_name, force=1, ignore_permissions=True)

def sync_customer_assigned_trucks(assignment_doc):
    customer = (assignment_doc.customer or "").strip()
    if not customer or not frappe.db.exists("Customer", customer):
        return

    assignment_name = (assignment_doc.name or "").strip()
    if not assignment_name:
        return

    parent_filters = {
        "parent": customer,
        "parenttype": "Customer",
        "parentfield": "custom_assigned_trucks",
    }

    # 1. Clean up orphaned / empty rows
    for row_name in frappe.get_all(
        "Assigned Truck",
        filters={**parent_filters, "truck_driver_assign": ["in", ["", None]]},
        pluck="name",
    ):
        frappe.delete_doc("Assigned Truck", row_name, force=1, ignore_permissions=True)

    # 2. Insert or update the row if Active
    if assignment_doc.status == "Active":
        row_data = {
            "vehicle": assignment_doc.vehicle,
            "truck_driver_assign": assignment_name,
            "fully_assigned": int(assignment_doc.fully_assign or 0),
            "temporary_assigned": int(assignment_doc.temporary_assign or 0),
        }
        existing_name = frappe.db.get_value(
            "Assigned Truck",
            {**parent_filters, "truck_driver_assign": assignment_name},
        )
        if existing_name:
            frappe.db.set_value("Assigned Truck", existing_name, row_data)
            return

        child = frappe.new_doc("Assigned Truck")
        child.update(parent_filters)
        child.update(row_data)
        child.insert(ignore_permissions=True)
        return

    # 3. If Released / Cancelled / Draft, remove the assignment row
    for row_name in frappe.get_all(
        "Assigned Truck",
        filters={**parent_filters, "truck_driver_assign": assignment_name},
        pluck="name",
    ):
        frappe.delete_doc("Assigned Truck", row_name, force=1, ignore_permissions=True)


def _assert_no_open_way_bills_for_assignment(assignment_doc):
	filters = {
		"docstatus": 1,
		"status": ["not in", get_terminal_way_bill_status_filter_values()],
	}
	if assignment_doc.project:
		filters["project"] = assignment_doc.project
	if assignment_doc.vehicle:
		filters["vehicle"] = assignment_doc.vehicle

	open_way_bill = frappe.db.get_value("Project Waybill", filters, "name")
	if open_way_bill:
		frappe.throw(
			_("Cannot release while open Project Waybill {0} exists for this assignment.").format(
				open_way_bill
			),
			title=_("Open Project Waybill"),
		)


# def release_assignment(assignment_name: str, status: str = "Released"):
# 	if not assignment_name or not frappe.db.exists("Fleet Truck Driver Assign", assignment_name):
# 		return

# 	assignment_doc = frappe.get_doc("Fleet Truck Driver Assign", assignment_name)
# 	if assignment_doc.status != "Active":
# 		return

# 	_assert_no_open_way_bills_for_assignment(assignment_doc)

# 	driver_ids = get_driver_ids_from_assignment(assignment_doc)
# 	vehicle = assignment_doc.vehicle
# 	assignment_doc.status = status
# 	assignment_doc.db_set("status", status, update_modified=False)
# 	mark_fleet_available(vehicle, driver_ids)
# 	sync_project_assigned_trucks(assignment_doc)
# 	sync_customer_assigned_trucks(assignment_doc)

def release_assignment(assignment_name: str, status: str = "Released"):
    if not assignment_name or not frappe.db.exists("Fleet Truck Driver Assign", assignment_name):
        return

    assignment_doc = frappe.get_doc("Fleet Truck Driver Assign", assignment_name)
    if assignment_doc.status != "Active":
        return

    _assert_no_open_way_bills_for_assignment(assignment_doc)

    driver_ids = get_driver_ids_from_assignment(assignment_doc)
    vehicle = assignment_doc.vehicle
    assignment_doc.status = status
    assignment_doc.db_set("status", status, update_modified=False)
    mark_fleet_available(vehicle, driver_ids)

    if assignment_doc.based_on == "Project":
        sync_project_assigned_trucks(assignment_doc)
    elif assignment_doc.based_on == "Customer":
        sync_customer_assigned_trucks(assignment_doc)


def find_active_assignment_for_way_bill(way_bill) -> str | None:
	assignment_name = (getattr(way_bill, "truck_driver_assign", None) or "").strip()
	if assignment_name and frappe.db.exists("Fleet Truck Driver Assign", assignment_name):
		return assignment_name

	vehicle = (getattr(way_bill, "vehicle", None) or "").strip()
	if vehicle:
		assignment_name = frappe.db.get_value(
			"Fleet Truck Driver Assign",
			_active_assignment_filters({"vehicle": vehicle}),
			"name",
		)
		if assignment_name:
			return assignment_name

	driver = (getattr(way_bill, "driver", None) or "").strip()
	if driver:
		return _get_active_assignment_for_driver(driver)

	return None


@frappe.whitelist()
def create_truck_driver_assign_from_project(project_name: str, target_doc=None):
	if not project_name:
		frappe.throw(_("Project name is required."))
	if not frappe.db.exists("Project", project_name):
		frappe.throw(_("Project {0} not found.").format(project_name))

	def set_missing_values(source, target):
		target.based_on = "Project"
		target.project = source.name
		target.customer = source.customer
		if source.customer:
			target.customer_name = frappe.db.get_value("Customer", source.customer, "customer_name")
		target.company = source.company or frappe.defaults.get_user_default("Company")

	return get_mapped_doc(
		"Project",
		project_name,
		{"Project": {"doctype": "Fleet Truck Driver Assign"}},
		target_doc,
		set_missing_values,
	)


def _get_fleet_details_from_assignment(assignment_name: str | None) -> dict:
	assignment_name = (assignment_name or "").strip()
	if not assignment_name:
		return {}

	details = frappe.db.get_value(
		"Fleet Truck Driver Assign",
		assignment_name,
		["vehicle", "driver", "driver_name"],
		as_dict=True,
	)
	if not details:
		return {}

	return {
		"vehicle": details.vehicle or "",
		"driver": details.driver or "",
		"driver_name": details.driver_name or "",
		"truck_driver_assign": assignment_name,
	}


# def get_dispatch_availability_status(
# 	vehicle: str | None = None,
# 	driver: str | None = None,
# 	exclude_way_bill: str | None = None,
# 	truck_driver_assign: str | None = None,
# ) -> dict:
# 	vehicle = (vehicle or "").strip()
# 	driver = (driver or "").strip()
# 	exclude_way_bill = (exclude_way_bill or "").strip() or None
# 	truck_driver_assign = (truck_driver_assign or "").strip() or None

# 	vehicle_on_fleet = not vehicle or _is_on_fleet_and_working("Vehicle", vehicle, truck_driver_assign)
# 	driver_on_fleet = not driver or _is_on_fleet_and_working("Driver", driver, truck_driver_assign)

# 	vehicle_available = not vehicle or _is_available_for_dispatch(
# 		"Vehicle", vehicle, exclude_way_bill=exclude_way_bill
# 	)
# 	driver_available = not driver or _is_available_for_dispatch(
# 		"Driver", driver, exclude_way_bill=exclude_way_bill
# 	)

# 	messages = []
# 	if vehicle and not vehicle_on_fleet:
# 		messages.append(_("Vehicle {0} is not available on the fleet.").format(vehicle))
# 	if driver and not driver_on_fleet:
# 		driver_label = frappe.db.get_value("Driver", driver, "full_name") or driver
# 		messages.append(_("Driver {0} is not available on the fleet.").format(driver_label))
# 	if vehicle and vehicle_on_fleet and not vehicle_available:
# 		messages.append(_("Vehicle {0} is not available for dispatch.").format(vehicle))
# 	if driver and driver_on_fleet and not driver_available:
# 		driver_label = frappe.db.get_value("Driver", driver, "full_name") or driver
# 		messages.append(
# 			_("Driver {0} is not available for dispatch (on an active trip).").format(driver_label)
# 		)

# 	return {
# 		"vehicle_on_fleet": vehicle_on_fleet,
# 		"driver_on_fleet": driver_on_fleet,
# 		"vehicle_available": vehicle_available,
# 		"driver_available": driver_available,
# 		"available_for_dispatch": (
# 			vehicle_on_fleet and driver_on_fleet and vehicle_available and driver_available
# 		),
# 		"dispatch_message": " ".join(messages),
# 	}


def get_dispatch_availability_status(
    vehicle: str | None = None,
    driver: str | None = None,
    exclude_way_bill: str | None = None,
    truck_driver_assign: str | None = None,
    project: str | None = None,
    customer: str | None = None,
) -> dict:
    vehicle = (vehicle or "").strip()
    driver = (driver or "").strip()
    exclude_way_bill = (exclude_way_bill or "").strip() or None
    truck_driver_assign = (truck_driver_assign or "").strip() or None

    # Check master flag override
    allow_all = _has_allow_all_drivers_and_vehicles(project=project, customer=customer)

    print("all",allow_all)

    # If allow_all is active, bypass fleet-assignment check completely
    if allow_all:
        vehicle_on_fleet = True
        driver_on_fleet = True
    else:
        vehicle_on_fleet = not vehicle or _is_on_fleet_and_working("Vehicle", vehicle, truck_driver_assign)
        driver_on_fleet = not driver or _is_on_fleet_and_working("Driver", driver, truck_driver_assign)

    vehicle_available = not vehicle or _is_available_for_dispatch(
        "Vehicle", vehicle, exclude_way_bill=exclude_way_bill
    )
    driver_available = not driver or _is_available_for_dispatch(
        "Driver", driver, exclude_way_bill=exclude_way_bill
    )

    messages = []
    if vehicle and not vehicle_on_fleet:
        messages.append(_("Vehicle {0} is not available on the fleet.").format(vehicle))
    if driver and not driver_on_fleet:
        driver_label = frappe.db.get_value("Driver", driver, "full_name") or driver
        messages.append(_("Driver {0} is not available on the fleet.").format(driver_label))
    if vehicle and vehicle_on_fleet and not vehicle_available:
        messages.append(_("Vehicle {0} is not available for dispatch.").format(vehicle))
    if driver and driver_on_fleet and not driver_available:
        driver_label = frappe.db.get_value("Driver", driver, "full_name") or driver
        messages.append(
            _("Driver {0} is not available for dispatch (on an active trip).").format(driver_label)
        )

    return {
        "vehicle_on_fleet": vehicle_on_fleet,
        "driver_on_fleet": driver_on_fleet,
        "vehicle_available": vehicle_available,
        "driver_available": driver_available,
        "available_for_dispatch": (
            vehicle_on_fleet and driver_on_fleet and vehicle_available and driver_available
        ),
        "dispatch_message": " ".join(messages),
    }

def _enrich_fleet_details_with_dispatch_status(details: dict, exclude_way_bill: str | None = None,project: str | None = None,
	customer: str | None = None,) -> dict:
	if not details:
		return details
	details.update(
		get_dispatch_availability_status(
			vehicle=details.get("vehicle"),
			driver=details.get("driver"),
			exclude_way_bill=exclude_way_bill,
			truck_driver_assign=details.get("truck_driver_assign"),
			project=project,
			customer=customer
		)
	)
	return details


# def _find_active_assignment_for_vehicle_scoped(
# 	vehicle: str,
# 	project: str | None = None,
# 	customer: str | None = None,
# 	company: str | None = None,
# ) -> str | None:
# 	vehicle = (vehicle or "").strip()
# 	if not vehicle:
# 		return None

# 	filters = _active_assignment_filters({"vehicle": vehicle})
# 	if company:
# 		filters["company"] = company
# 	if project:
# 		filters["project"] = project
# 	if customer:
# 		filters["customer"] = customer

# 	assignment_name = frappe.db.get_value("Fleet Truck Driver Assign", filters, "name")
# 	if assignment_name:
# 		return assignment_name

# 	if not _project_uses_shared_fleet(project):
# 		return None

# 	shared_filters = _shared_fleet_assignment_filters(company)
# 	if not shared_filters:
# 		return None
# 	shared_filters["vehicle"] = vehicle
# 	return frappe.db.get_value("Fleet Truck Driver Assign", shared_filters, "name")

def _find_active_assignment_for_vehicle_scoped(
    vehicle: str,
    project: str | None = None,
    customer: str | None = None,
    company: str | None = None,
) -> str | None:
    vehicle = (vehicle or "").strip()
    project = (project or "").strip()
    customer = (customer or "").strip()

    if not vehicle or (not project and not customer):
        return None

    # 1. Scoped assignment search
    base_filters = {"vehicle": vehicle}
    if project:
        base_filters["based_on"] = "Project"
        base_filters["project"] = project
        if customer:
            base_filters["customer"] = customer
    elif customer:
        base_filters["based_on"] = "Customer"
        base_filters["customer"] = customer

    if company:
        base_filters["company"] = company

    filters = _active_assignment_filters(base_filters)
    assignment_name = frappe.db.get_value("Fleet Truck Driver Assign", filters, "name")
    if assignment_name:
        return assignment_name

    # 2. Shared fleet fallback (only applies to projects)
    if not project or not _project_uses_shared_fleet(project):
        return None

    shared_filters = _shared_fleet_assignment_filters(company)
    if not shared_filters:
        return None
    shared_filters["vehicle"] = vehicle
    return frappe.db.get_value("Fleet Truck Driver Assign", shared_filters, "name")


# def _find_active_assignment_for_driver_scoped(
# 	driver: str,
# 	project: str | None = None,
# 	customer: str | None = None,
# 	company: str | None = None,
# ) -> str | None:
# 	filters = _active_assignment_filters()
# 	if company:
# 		filters["company"] = company
# 	if project:
# 		filters["project"] = project
# 	if customer:
# 		filters["customer"] = customer

# 	assignment_names = frappe.get_all("Fleet Truck Driver Assign", filters=filters, pluck="name")
# 	if _project_uses_shared_fleet(project):
# 		assignment_names = _unique_names(assignment_names + _get_shared_fleet_assignment_names(company))

# 	for assignment_name in assignment_names:
# 		if frappe.db.exists(
# 			"Fleet Truck Driver Assignment Item",
# 			{"parent": assignment_name, "parenttype": "Fleet Truck Driver Assign", "driver": driver},
# 		):
# 			return assignment_name
# 	return None

def _find_active_assignment_for_driver_scoped(
    driver: str,
    project: str | None = None,
    customer: str | None = None,
    company: str | None = None,
) -> str | None:
    driver = (driver or "").strip()
    project = (project or "").strip()
    customer = (customer or "").strip()

    if not driver or (not project and not customer):
        return None

    base_filters = {}
    if project:
        base_filters["based_on"] = "Project"
        base_filters["project"] = project
        if customer:
            base_filters["customer"] = customer
    elif customer:
        base_filters["based_on"] = "Customer"
        base_filters["customer"] = customer

    if company:
        base_filters["company"] = company

    filters = _active_assignment_filters(base_filters)
    assignment_names = frappe.get_all("Fleet Truck Driver Assign", filters=filters, pluck="name")

    # Only check shared fleet if a project is present
    if project and _project_uses_shared_fleet(project):
        assignment_names = _unique_names(assignment_names + _get_shared_fleet_assignment_names(company))

    if not assignment_names:
        return None

    # Find matching parent in a single query rather than an N+1 loop
    return frappe.db.get_value(
        "Fleet Truck Driver Assignment Item",
        {
            "parent": ["in", assignment_names],
            "parenttype": "Fleet Truck Driver Assign",
            "driver": driver,
        },
        "parent",
    )


# def _get_way_bill_scope_label(project: str | None = None, customer: str | None = None) -> str:
# 	project = (project or "").strip()
# 	customer = (customer or "").strip()
# 	if project and customer:
# 		return f"{project} / {customer}"
# 	if project:
# 		return project
# 	if customer:
# 		return frappe.db.get_value("Customer", customer, "customer_name") or customer
# 	return ""

def _get_way_bill_scope_label(project: str | None = None, customer: str | None = None) -> str:
    project = (project or "").strip()
    customer = (customer or "").strip()

    customer_label = ""
    if customer:
        customer_label = frappe.db.get_value("Customer", customer, "customer_name") or customer

    if project and customer_label:
        return f"{project} / {customer_label}"
    if project:
        return project
    if customer_label:
        return customer_label
    return ""


# def _way_bill_has_fleet_scope(project: str | None = None, customer: str | None = None) -> bool:
# 	return bool((project or "").strip() and (customer or "").strip())

def _way_bill_has_fleet_scope(project: str | None = None, customer: str | None = None) -> bool:
    return bool((project or "").strip() or (customer or "").strip())


def _way_bill_scope_required_message() -> str:
	return _("Select Project and Customer before choosing fleet.")


@frappe.whitelist()
def get_way_bill_scope_from_project(project: str | None = None, company: str | None = None):
	project = (project or "").strip()
	company = (company or "").strip()
	if not project:
		return {}

	filters = _active_assignment_filters({"project": project})
	if company:
		filters["company"] = company

	rows = frappe.get_all(
		"Fleet Truck Driver Assign",
		filters=filters,
		fields=["customer", "company"],
		limit=2,
	)
	if not rows:
		if _project_uses_shared_fleet(project):
			project_customer, project_company = frappe.db.get_value(
				"Project", project, ["customer", "company"]
			) or (None, None)
			return {
				"customer": project_customer,
				"company": project_company or company or None,
			}
		return {}

	customers = {row.customer for row in rows if row.customer}
	if len(customers) > 1:
		frappe.throw(
			_("Multiple active Fleet Truck Driver Assignments for {0} have different customers.").format(
				project
			),
			title=_("Ambiguous Customer"),
		)

	row = rows[0]
	return {
		"customer": row.customer,
		"company": row.company or company or None,
	}


@frappe.whitelist()
def get_way_bill_scope_from_customer(customer: str | None = None, company: str | None = None):
	customer = (customer or "").strip()
	company = (company or "").strip()
	if not customer:
		return {}

	filters = _active_assignment_filters({"customer": customer, "project": ["is", "set"]})
	if company:
		filters["company"] = company

	rows = frappe.get_all(
		"Fleet Truck Driver Assign",
		filters=filters,
		fields=["project", "company"],
		limit=10,
	)
	if not rows:
		return {}

	projects = {row.project for row in rows if row.project}
	if len(projects) > 1:
		frappe.throw(
			_("Multiple active Fleet Truck Driver Assignments for {0} have different projects.").format(
				customer
			),
			title=_("Ambiguous Project"),
		)

	row = next(row for row in rows if row.project)
	return {
		"project": row.project,
		"company": row.company or company or None,
	}


# def _is_driver_valid_for_way_bill_scope(
# 	driver: str,
# 	project: str | None = None,
# 	customer: str | None = None,
# 	company: str | None = None,
# ) -> tuple[bool, str]:
# 	driver = (driver or "").strip()
# 	if not driver:
# 		return True, ""
# 	if not _way_bill_has_fleet_scope(project, customer):
# 		return False, _way_bill_scope_required_message()

# 	assigned_drivers = _get_assigned_driver_ids(project, customer, company)
# 	if driver in assigned_drivers:
# 		return True, ""

# 	driver_label = frappe.db.get_value("Driver", driver, "full_name") or driver
# 	scope_label = _get_way_bill_scope_label(project, customer)
# 	if not assigned_drivers:
# 		return False, _("No drivers are assigned to {0} yet.").format(scope_label)
# 	return False, _("Driver {0} is not assigned to {1}.").format(driver_label, scope_label)

# def _has_allow_all_drivers_and_vehicles(project: str | None = None, customer: str | None = None) -> bool:
#     """Checks custom_allow_all_driver_and_vehicle with Project prioritized over Customer."""
#     print(project,"pr")
#     if project:
#         print("in project")
#         print(frappe.db.get_value("Project", project.strip(), "custom_allow_all_driver_and_vehicle"))
#         return bool(frappe.db.get_value("Project", project.strip(), "custom_allow_all_driver_and_vehicle"))
#     elif customer and not project:
#         print("in")
#         return bool(frappe.db.get_value("Customer", customer.strip(), "custom_allow_all_driver_and_vehicle"))
#     return False

import inspect

def _has_allow_all_drivers_and_vehicles(project: str | None = None, customer: str | None = None) -> bool:
    """Checks custom_allow_all_driver_and_vehicle with Project prioritized over Customer."""
    # Inspect the immediate caller:
    stack = inspect.stack()
    caller_frame = stack[1]
    print(f"Called from: {caller_frame.filename}:{caller_frame.lineno} in {caller_frame.function}")

    # Or print the entire call stack trace:
    # import traceback; traceback.print_stack()

    print(project,customer)

    if project:
        print(bool(frappe.db.get_value("Project", project.strip(), "custom_allow_all_driver_and_vehicle")))
        return bool(frappe.db.get_value("Project", project.strip(), "custom_allow_all_driver_and_vehicle"))
    elif customer and not project:
        print(bool(frappe.db.get_value("Customer", customer.strip(), "custom_allow_all_driver_and_vehicle")))
        return bool(frappe.db.get_value("Customer", customer.strip(), "custom_allow_all_driver_and_vehicle"))
    return False


def _is_driver_valid_for_way_bill_scope(
    driver: str,
    project: str | None = None,
    customer: str | None = None,
    company: str | None = None,
) -> tuple[bool, str]:
    driver = (driver or "").strip()
    if not driver:
        return True, ""

    # 1. Flag check: Validate Driver availability statuses directly
    if _has_allow_all_drivers_and_vehicles(project, customer):
        driver_data = frappe.db.get_value(
            "Driver",
            driver,
            ["full_name", "custom_allocation_status"],
			# ["full_name", "custom_fleet_availability", "custom_allocation_status"],
            as_dict=True,
        )

        if not driver_data:
            return False, _("Driver {0} does not exist.").format(driver)

        # fleet_avail = (driver_data.custom_fleet_availability or "").strip()
        alloc_status = (driver_data.custom_allocation_status or "").strip()

        # if fleet_avail not in ["Available", ""]:
        #     return False, _("Driver {0} is currently '{1}' (Fleet Availability).").format(
        #         driver_data.full_name or driver, fleet_avail
        #     )

        if alloc_status not in ["Available", ""]:
            return False, _("Driver {0} is currently '{1}' (Allocation Status).").format(
                driver_data.full_name or driver, alloc_status
            )

        return True, ""

    # 2. Standard assignment validation when flag is not enabled
    if not _way_bill_has_fleet_scope(project, customer):
        return False, _way_bill_scope_required_message()

    assigned_drivers = _get_assigned_driver_ids(project, customer, company)
    if driver in assigned_drivers:
        return True, ""

    driver_label = frappe.db.get_value("Driver", driver, "full_name") or driver
    scope_label = _get_way_bill_scope_label(project, customer)
    if not assigned_drivers:
        return False, _("No drivers are assigned to {0} yet.").format(scope_label)
    return False, _("Driver {0} is not assigned to {1}.").format(driver_label, scope_label)


# def _is_vehicle_valid_for_way_bill_scope(
# 	vehicle: str,
# 	project: str | None = None,
# 	customer: str | None = None,
# 	company: str | None = None,
# ) -> tuple[bool, str]:
# 	vehicle = (vehicle or "").strip()
# 	if not vehicle:
# 		return True, ""
# 	if not _way_bill_has_fleet_scope(project, customer):
# 		return False, _way_bill_scope_required_message()

# 	assigned_vehicles = _get_assigned_vehicle_names(project, customer, company)
# 	if vehicle in assigned_vehicles:
# 		return True, ""

# 	scope_label = _get_way_bill_scope_label(project, customer)
# 	if not assigned_vehicles:
# 		return False, _("No vehicles are assigned to {0} yet.").format(scope_label)
# 	return False, _("Vehicle {0} is not assigned to {1}.").format(vehicle, scope_label)

def _is_vehicle_valid_for_way_bill_scope(
    vehicle: str,
    project: str | None = None,
    customer: str | None = None,
    company: str | None = None,
) -> tuple[bool, str]:
    vehicle = (vehicle or "").strip()
    if not vehicle:
        return True, ""

    # 1. When custom_allow_all_driver_and_vehicle is enabled, validate status fields directly
    if _has_allow_all_drivers_and_vehicles(project, customer):
        vehicle_data = frappe.db.get_value(
            "Vehicle",
            vehicle,
            ["name","custom_allocation_status"],
			# ["name", "custom_fleet_status", "custom_allocation_status"],
            as_dict=True,
        )

        if not vehicle_data:
            return False, _("Vehicle {0} does not exist.").format(vehicle)

        # fleet_status = (vehicle_data.custom_fleet_status or "").strip()
        alloc_status = (vehicle_data.custom_allocation_status or "").strip()

        # if fleet_status not in ["Available", ""]:
        #     return False, _("Vehicle {0} is currently '{1}' (Fleet Status).").format(
        #         vehicle, fleet_status
        #     )

        if alloc_status not in ["Available", ""]:
            return False, _("Vehicle {0} is currently '{1}' (Allocation Status).").format(
                vehicle, alloc_status
            )

        return True, ""

    # 2. Standard scope and assignment validation
    if not _way_bill_has_fleet_scope(project, customer):
        return False, _way_bill_scope_required_message()

    assigned_vehicles = _get_assigned_vehicle_names(project, customer, company)
    if vehicle in assigned_vehicles:
        return True, ""

    scope_label = _get_way_bill_scope_label(project, customer)
    if not assigned_vehicles:
        return False, _("No vehicles are assigned to {0} yet.").format(scope_label)
    return False, _("Vehicle {0} is not assigned to {1}.").format(vehicle, scope_label)


def _fleet_scope_rejection(
	*,
	project: str | None = None,
	customer: str | None = None,
	company: str | None = None,
	way_bill_name: str | None = None,
	driver: str | None = None,
	vehicle: str | None = None,
	scope_message: str,
) -> dict:
	details = {
		"driver": "",
		"vehicle": "",
		"belongs_to_scope": False,
		"scope_message": scope_message,
	}
	if driver:
		details["rejected_driver"] = driver
	if vehicle:
		details["rejected_vehicle"] = vehicle
	return _enrich_fleet_details_with_dispatch_status(details, exclude_way_bill=way_bill_name)


# @frappe.whitelist()
# def get_fleet_details_for_driver(
# 	driver: str | None = None,
# 	project: str | None = None,
# 	customer: str | None = None,
# 	company: str | None = None,
# 	way_bill_name: str | None = None,
# ):
# 	driver = (driver or "").strip()
# 	if not driver:
# 		return {}

# 	project = (project or "").strip()
# 	customer = (customer or "").strip()
# 	company = (company or "").strip()
# 	way_bill_name = (way_bill_name or "").strip() or None
# 	scoped = _way_bill_has_fleet_scope(project, customer)

# 	valid, scope_message = _is_driver_valid_for_way_bill_scope(driver, project, customer, company)
# 	if not valid:
# 		return _fleet_scope_rejection(
# 			project=project,
# 			customer=customer,
# 			company=company,
# 			way_bill_name=way_bill_name,
# 			driver=driver,
# 			scope_message=scope_message,
# 		)

# 	assignment_name = _find_active_assignment_for_driver_scoped(driver, project, customer, company)
# 	if assignment_name:
# 		details = _get_fleet_details_from_assignment(assignment_name)
# 		details["belongs_to_scope"] = True
# 		return _enrich_fleet_details_with_dispatch_status(
# 			details,
# 			exclude_way_bill=way_bill_name,
# 		)

# 	if scoped:
# 		scope_label = _get_way_bill_scope_label(project, customer)
# 		driver_label = frappe.db.get_value("Driver", driver, "full_name") or driver
# 		return _fleet_scope_rejection(
# 			project=project,
# 			customer=customer,
# 			company=company,
# 			way_bill_name=way_bill_name,
# 			driver=driver,
# 			scope_message=_("Driver {0} has no active assignment for {1}.").format(driver_label, scope_label),
# 		)

# 	return _fleet_scope_rejection(
# 		project=project,
# 		customer=customer,
# 		company=company,
# 		way_bill_name=way_bill_name,
# 		driver=driver,
# 		scope_message=_way_bill_scope_required_message(),
# 	)


# @frappe.whitelist()
# def get_fleet_details_for_vehicle(
# 	vehicle: str | None = None,
# 	project: str | None = None,
# 	customer: str | None = None,
# 	company: str | None = None,
# 	way_bill_name: str | None = None,
# 	outsource_transport: int | str | None = None,
# ):
# 	vehicle = (vehicle or "").strip()
# 	if not vehicle:
# 		return {}

# 	if cint(outsource_transport):
# 		return {
# 			"vehicle": vehicle,
# 			"driver": "",
# 			"belongs_to_scope": True,
# 			"available_for_dispatch": True,
# 		}

# 	project = (project or "").strip()
# 	customer = (customer or "").strip()
# 	company = (company or "").strip()
# 	way_bill_name = (way_bill_name or "").strip() or None
# 	scoped = _way_bill_has_fleet_scope(project, customer)

# 	valid, scope_message = _is_vehicle_valid_for_way_bill_scope(vehicle, project, customer, company)
# 	if not valid:
# 		return _fleet_scope_rejection(
# 			project=project,
# 			customer=customer,
# 			company=company,
# 			way_bill_name=way_bill_name,
# 			vehicle=vehicle,
# 			scope_message=scope_message,
# 		)

# 	assignment_name = _find_active_assignment_for_vehicle_scoped(vehicle, project, customer, company)
# 	if assignment_name:
# 		details = _get_fleet_details_from_assignment(assignment_name)
# 		details["belongs_to_scope"] = True
# 		return _enrich_fleet_details_with_dispatch_status(
# 			details,
# 			exclude_way_bill=way_bill_name,
# 		)

# 	if scoped:
# 		scope_label = _get_way_bill_scope_label(project, customer)
# 		return _fleet_scope_rejection(
# 			project=project,
# 			customer=customer,
# 			company=company,
# 			way_bill_name=way_bill_name,
# 			vehicle=vehicle,
# 			scope_message=_("Vehicle {0} has no active assignment for {1}.").format(vehicle, scope_label),
# 		)

# 	return _fleet_scope_rejection(
# 		project=project,
# 		customer=customer,
# 		company=company,
# 		way_bill_name=way_bill_name,
# 		vehicle=vehicle,
# 		scope_message=_way_bill_scope_required_message(),
# 	)

import frappe
from frappe import _
from frappe.utils import cint


@frappe.whitelist()
def get_fleet_details_for_driver(
    driver: str | None = None,
    project: str | None = None,
    customer: str | None = None,
    company: str | None = None,
    way_bill_name: str | None = None,
):
    driver = (driver or "").strip()
    if not driver:
        return {}

    project = (project or "").strip()
    customer = (customer or "").strip()
    company = (company or "").strip()
    way_bill_name = (way_bill_name or "").strip() or None
    scoped = _way_bill_has_fleet_scope(project, customer)
    allow_all = _has_allow_all_drivers_and_vehicles(project, customer)

    valid, scope_message = _is_driver_valid_for_way_bill_scope(driver, project, customer, company)
    if not valid:
        return _fleet_scope_rejection(
            project=project,
            customer=customer,
            company=company,
            way_bill_name=way_bill_name,
            driver=driver,
            scope_message=scope_message,
        )

    assignment_name = _find_active_assignment_for_driver_scoped(driver, project, customer, company)
    if assignment_name:
        details = _get_fleet_details_from_assignment(assignment_name)
        details["belongs_to_scope"] = True
        return _enrich_fleet_details_with_dispatch_status(
            details,
            exclude_way_bill=way_bill_name,
        )

    if allow_all:
    # Look directly inside the child table for any matching assignment
     parent_assignment = frappe.db.get_value(
        "Fleet Truck Driver Assignment Item",
        {
            "parenttype": "Fleet Truck Driver Assign",
            "driver": driver,
        },
        "parent",
        order_by="creation desc",  # Gets the most recent assignment
    )

    allow_all_details = (
        frappe.db.get_value(
            "Fleet Truck Driver Assign",
            parent_assignment,
            ["vehicle", "driver", "driver_name"],
            as_dict=True,
        )
        if parent_assignment
        else {}
    )

    details = {
        "driver": driver,
        "driver_name": frappe.db.get_value("Driver", driver, "full_name") or driver,
        "vehicle": (allow_all_details or {}).get("vehicle") or "",
        "belongs_to_scope": True,
        "available_for_dispatch": True,
    }
    return _enrich_fleet_details_with_dispatch_status(
        details,
        exclude_way_bill=way_bill_name,
        project=project,
        customer=customer,
    )

    if scoped:
        scope_label = _get_way_bill_scope_label(project, customer)
        driver_label = frappe.db.get_value("Driver", driver, "full_name") or driver
        return _fleet_scope_rejection(
            project=project,
            customer=customer,
            company=company,
            way_bill_name=way_bill_name,
            driver=driver,
            scope_message=_("Driver {0} has no active assignment for {1}.").format(driver_label, scope_label),
        )

    return _fleet_scope_rejection(
        project=project,
        customer=customer,
        company=company,
        way_bill_name=way_bill_name,
        driver=driver,
        scope_message=_way_bill_scope_required_message(),
    )


@frappe.whitelist()
def get_fleet_details_for_vehicle(
    vehicle: str | None = None,
    project: str | None = None,
    customer: str | None = None,
    company: str | None = None,
    way_bill_name: str | None = None,
    outsource_transport: int | str | None = None,
):
    vehicle = (vehicle or "").strip()
    if not vehicle:
        return {}

    if cint(outsource_transport):
        return {
            "vehicle": vehicle,
            "driver": "",
            "belongs_to_scope": True,
            "available_for_dispatch": True,
        }

    project = (project or "").strip()
    customer = (customer or "").strip()
    company = (company or "").strip()
    way_bill_name = (way_bill_name or "").strip() or None
    scoped = _way_bill_has_fleet_scope(project, customer)
    allow_all = _has_allow_all_drivers_and_vehicles(project, customer)

    valid, scope_message = _is_vehicle_valid_for_way_bill_scope(vehicle, project, customer, company)
    if not valid:
        return _fleet_scope_rejection(
            project=project,
            customer=customer,
            company=company,
            way_bill_name=way_bill_name,
            vehicle=vehicle,
            scope_message=scope_message,
        )

    assignment_name = _find_active_assignment_for_vehicle_scoped(vehicle, project, customer, company)
    if assignment_name:
        details = _get_fleet_details_from_assignment(assignment_name)
        details["belongs_to_scope"] = True
        return _enrich_fleet_details_with_dispatch_status(
            details,
            exclude_way_bill=way_bill_name,
        )

    # If allow_all is active and there is no assignment record, construct standard fleet payload
    if allow_all:
        allow_all_assignment_name = frappe.db.get_value("Fleet Truck Driver Assign", {"vehicle":vehicle}, "name")
        if allow_all_assignment_name:
         allow_all_details = frappe.db.get_value(
				"Fleet Truck Driver Assign",
				allow_all_assignment_name,
				["vehicle", "driver", "driver_name"],
				as_dict=True,
			)
         details = {
            "vehicle": vehicle,
            "driver": allow_all_details.get("driver") or "",
            "driver_name": allow_all_details.get("driver_name") or "",
            "belongs_to_scope": True,
            "available_for_dispatch": True,
        }
         return _enrich_fleet_details_with_dispatch_status(
            details,
            exclude_way_bill=way_bill_name,
			project=project,
			customer=customer,
        )

    if scoped:
        scope_label = _get_way_bill_scope_label(project, customer)
        return _fleet_scope_rejection(
            project=project,
            customer=customer,
            company=company,
            way_bill_name=way_bill_name,
            vehicle=vehicle,
            scope_message=_("Vehicle {0} has no active assignment for {1}.").format(vehicle, scope_label),
        )

    return _fleet_scope_rejection(
        project=project,
        customer=customer,
        company=company,
        way_bill_name=way_bill_name,
        vehicle=vehicle,
        scope_message=_way_bill_scope_required_message(),
    )


def _get_active_assignment_names(
	project: str | None = None, customer: str | None = None, company: str | None = None
) -> list[str]:
	project = (project or "").strip()
	customer = (customer or "").strip()
	names: list[str] = []
	if project and customer:
		filters = _active_assignment_filters({"project": project, "customer": customer})
		if company:
			filters["company"] = company
		names = frappe.get_all("Fleet Truck Driver Assign", filters=filters, pluck="name")
	if _project_uses_shared_fleet(project):
		names = _unique_names(names + _get_shared_fleet_assignment_names(company))
	return names


# def _get_assigned_driver_ids(
# 	project: str | None = None, customer: str | None = None, company: str | None = None
# ) -> list[str]:
# 	assignment_names = _get_active_assignment_names(project, customer, company)
# 	if not assignment_names:
# 		return []

# 	return frappe.get_all(
# 		"Fleet Truck Driver Assignment Item",
# 		filters={"parent": ["in", assignment_names], "parenttype": "Fleet Truck Driver Assign"},
# 		pluck="driver",
# 		distinct=True,
# 	)

# def _get_assigned_driver_ids(
#     project: str | None = None, customer: str | None = None, company: str | None = None
# ) -> list[str]:
#     project = (project or "").strip()
#     customer = (customer or "").strip()
#     company = (company or "").strip()

#     if not project and not customer:
#         return []

#     base_filters = {}

#     if project:
#         base_filters["based_on"] = "Project"
#         base_filters["project"] = project
#         if customer:
#             base_filters["customer"] = customer
#     elif customer:
#         base_filters["based_on"] = "Customer"
#         base_filters["customer"] = customer

#     if company:
#         base_filters["company"] = company

#     filters = _active_assignment_filters(base_filters)
#     assignment_names = frappe.get_all(
#         "Fleet Truck Driver Assign", filters=filters, pluck="name"
#     )

#     drivers: list[str] = []
#     if assignment_names:
#         drivers = frappe.get_all(
#             "Fleet Truck Driver Assignment Item",
#             filters={
#                 "parent": ["in", assignment_names],
#                 "parenttype": "Fleet Truck Driver Assign",
#             },
#             pluck="driver",
#             distinct=True,
#         )

#     # Shared fleet drivers check only applies to projects
#     if project and _project_uses_shared_fleet(project):
#         drivers = _unique_names(drivers + _get_shared_fleet_driver_ids())

#     return _unique_names(drivers)

def _get_assigned_driver_ids(
    project: str | None = None, customer: str | None = None, company: str | None = None
) -> list[str]:
    project = (project or "").strip()
    customer = (customer or "").strip()
    company = (company or "").strip()

    if not project and not customer:
        return []

    # If flag is active, return all drivers matching availability/allocation statuses
    if _has_allow_all_drivers_and_vehicles(project, customer):
        filters = {
            "custom_fleet_availability": ["in", ["Available", "", None]],
            "custom_allocation_status": ["in", ["Available", "", None]],
        }
        if company and frappe.db.has_column("Driver", "company"):
            filters["company"] = company
        return frappe.get_all("Driver", filters=filters, pluck="name")

    base_filters = {}

    if project:
        base_filters["based_on"] = "Project"
        base_filters["project"] = project
        # Only check project when project exists to prevent auto-filled customer conflicts
    elif customer:
        base_filters["based_on"] = "Customer"
        base_filters["customer"] = customer

    if company:
        base_filters["company"] = company

    filters = _active_assignment_filters(base_filters)
    assignment_names = frappe.get_all(
        "Fleet Truck Driver Assign", filters=filters, pluck="name"
    )

    drivers: list[str] = []
    if assignment_names:
        drivers = frappe.get_all(
            "Fleet Truck Driver Assignment Item",
            filters={
                "parent": ["in", assignment_names],
                "parenttype": "Fleet Truck Driver Assign",
            },
            pluck="driver",
            distinct=True,
        )

    if project and _project_uses_shared_fleet(project):
        drivers = _unique_names(drivers + _get_shared_fleet_driver_ids())

    return _unique_names(drivers)


# def _get_project_assigned_vehicle_names(
# 	project: str | None = None, customer: str | None = None, company: str | None = None
# ) -> list[str]:
# 	project = (project or "").strip()
# 	customer = (customer or "").strip()
# 	if not project or not customer:
# 		return []

# 	filters = _active_assignment_filters({"project": project, "customer": customer})
# 	if company:
# 		filters["company"] = company
# 	return _unique_names(
# 		frappe.get_all("Fleet Truck Driver Assign", filters=filters, pluck="vehicle", distinct=True)
# 	)


def _get_project_assigned_vehicle_names(
    project: str | None = None, customer: str | None = None, company: str | None = None
) -> list[str]:
    project = (project or "").strip()
    customer = (customer or "").strip()

    # Return empty only if neither project nor customer is provided
    if not project and not customer:
        return []

    base_filters = {}

    if project:
        base_filters["based_on"] = "Project"
        base_filters["project"] = project
        if customer:
            base_filters["customer"] = customer
    elif customer:
        base_filters["based_on"] = "Customer"
        base_filters["customer"] = customer

    if company:
        base_filters["company"] = company

    filters = _active_assignment_filters(base_filters)
    return _unique_names(
        frappe.get_all("Fleet Truck Driver Assign", filters=filters, pluck="vehicle", distinct=True)
    )

# def _get_project_assigned_driver_ids(
# 	project: str | None = None, customer: str | None = None, company: str | None = None
# ) -> list[str]:
# 	project = (project or "").strip()
# 	customer = (customer or "").strip()
# 	if not project or not customer:
# 		return []

# 	filters = _active_assignment_filters({"project": project, "customer": customer})
# 	if company:
# 		filters["company"] = company
# 	assignment_names = frappe.get_all("Fleet Truck Driver Assign", filters=filters, pluck="name")
# 	if not assignment_names:
# 		return []
# 	return _unique_names(
# 		frappe.get_all(
# 			"Fleet Truck Driver Assignment Item",
# 			filters={"parent": ["in", assignment_names], "parenttype": "Fleet Truck Driver Assign"},
# 			pluck="driver",
# 			distinct=True,
# 		)
# 	)


def _get_project_assigned_driver_ids(
    project: str | None = None, customer: str | None = None, company: str | None = None
) -> list[str]:
    project = (project or "").strip()
    customer = (customer or "").strip()

    # Must have at least one anchor (project or customer)
    if not project and not customer:
        return []

    base_filters = {}

    if project:
        base_filters["based_on"] = "Project"
        base_filters["project"] = project
        if customer:
            base_filters["customer"] = customer
    elif customer:
        base_filters["based_on"] = "Customer"
        base_filters["customer"] = customer

    if company:
        base_filters["company"] = company

    filters = _active_assignment_filters(base_filters)
    assignment_names = frappe.get_all("Fleet Truck Driver Assign", filters=filters, pluck="name")
    if not assignment_names:
        return []

    return _unique_names(
        frappe.get_all(
            "Fleet Truck Driver Assignment Item",
            filters={"parent": ["in", assignment_names], "parenttype": "Fleet Truck Driver Assign"},
            pluck="driver",
            distinct=True,
        )
    )

def _get_shared_fleet_driver_ids(company: str | None = None) -> list[str]:
	assignment_names = _get_shared_fleet_assignment_names(company)
	if not assignment_names:
		return []
	return _unique_names(
		frappe.get_all(
			"Fleet Truck Driver Assignment Item",
			filters={"parent": ["in", assignment_names], "parenttype": "Fleet Truck Driver Assign"},
			pluck="driver",
			distinct=True,
		)
	)


# def _get_assigned_vehicle_names(
# 	project: str | None = None, customer: str | None = None, company: str | None = None
# ) -> list[str]:
# 	project = (project or "").strip()
# 	customer = (customer or "").strip()
# 	vehicles: list[str] = []
# 	if project and customer:
# 		filters = _active_assignment_filters({"project": project, "customer": customer})
# 		if company:
# 			filters["company"] = company
# 		vehicles = frappe.get_all(
# 			"Fleet Truck Driver Assign", filters=filters, pluck="vehicle", distinct=True
# 		)
# 	if _project_uses_shared_fleet(project):
# 		vehicles = _unique_names(vehicles + _get_shared_fleet_vehicles())
# 	return vehicles

# def _get_assigned_vehicle_names(
#     project: str | None = None, customer: str | None = None, company: str | None = None
# ) -> list[str]:
#     project = (project or "").strip()
#     customer = (customer or "").strip()
#     company = (company or "").strip()

#     if not project and not customer:
#         return []

#     base_filters = {}

#     if project:
#         base_filters["based_on"] = "Project"
#         base_filters["project"] = project
#         if customer:
#             base_filters["customer"] = customer
#     elif customer:
#         base_filters["based_on"] = "Customer"
#         base_filters["customer"] = customer

#     if company:
#         base_filters["company"] = company

#     filters = _active_assignment_filters(base_filters)
#     vehicles = frappe.get_all(
#         "Fleet Truck Driver Assign", filters=filters, pluck="vehicle", distinct=True
#     )

#     # Only check shared fleet if a project is present
#     if project and _project_uses_shared_fleet(project):
#         vehicles = _unique_names(vehicles + _get_shared_fleet_vehicles())

#     return _unique_names(vehicles)

def _get_assigned_vehicle_names(
    project: str | None = None, customer: str | None = None, company: str | None = None
) -> list[str]:
    project = (project or "").strip()
    customer = (customer or "").strip()
    company = (company or "").strip()

    if not project and not customer:
        return []

    # If allow-all is active, fetch all vehicles matching the status filters
    if _has_allow_all_drivers_and_vehicles(project, customer):
        filters = {
            "custom_fleet_status": ["in", ["Available", "", None]],
            "custom_allocation_status": ["in", ["Available", "", None]],
        }
        if company and frappe.db.has_column("Vehicle", "company"):
            filters["company"] = company
        return frappe.get_all("Vehicle", filters=filters, pluck="name")

    base_filters = {}

    # Strict priority: if project is provided, do not constrain by customer
    # to avoid empty matches when customer is auto-filled on the waybill
    if project:
        base_filters["based_on"] = "Project"
        base_filters["project"] = project
    elif customer:
        base_filters["based_on"] = "Customer"
        base_filters["customer"] = customer

    if company:
        base_filters["company"] = company

    filters = _active_assignment_filters(base_filters)
    vehicles = frappe.get_all(
        "Fleet Truck Driver Assign", filters=filters, pluck="vehicle", distinct=True
    )

    # Filter out empty or None values that may exist on assignment headers
    vehicles = [v for v in vehicles if v]

    # Only check shared fleet if a project is present
    if project and _project_uses_shared_fleet(project):
        vehicles = _unique_names(vehicles + _get_shared_fleet_vehicles())

    return _unique_names(vehicles)


def _way_bill_fleet_link_conditions(
	assigned_names: list[str],
	current_value: str,
	*,
	scoped: bool,
	pool_condition: str,
	allocation_field: str = "custom_allocation_status",
	shared_names: list[str] | None = None,
) -> tuple[str, dict]:
	current_value = (current_value or "").strip()
	assigned_names = [name for name in (assigned_names or []) if (name or "").strip()]
	shared_names = [name for name in (shared_names or []) if (name or "").strip()]
	params: dict = {}
	clauses: list[str] = []

	if assigned_names:
		clauses.append(
			f"""(
				name in %(assigned_names)s
				AND ({allocation_field} in ('Available', '') OR {allocation_field} IS NULL)
			)"""
		)
		params["assigned_names"] = tuple(assigned_names)
	if shared_names:
		clauses.append("name in %(shared_names)s")
		params["shared_names"] = tuple(shared_names)

	if scoped:
		if clauses:
			return " OR ".join(clauses), params
		if current_value:
			return "name = %(current_value)s", {"current_value": current_value}
		return "1=0", {}

	if clauses:
		return f"({pool_condition} OR {' OR '.join(clauses)})", params

	return pool_condition, {}


# @frappe.whitelist()
# @frappe.validate_and_sanitize_search_inputs
# def driver_query_for_way_bill(doctype, txt, searchfield, start, page_len, filters):
# 	filters = filters or {}
# 	project = (filters.get("project") or "").strip()
# 	customer = (filters.get("customer") or "").strip()
# 	company = (filters.get("company") or "").strip()
# 	current_driver = (filters.get("current_driver") or "").strip()
# 	scoped = _way_bill_has_fleet_scope(project, customer)

# 	assigned_drivers = _get_project_assigned_driver_ids(project, customer, company)
# 	shared_drivers = _get_shared_fleet_driver_ids() if _project_uses_shared_fleet(project) else []
# 	pool_condition = """(
# 		(custom_fleet_availability in ('Available', '') OR custom_fleet_availability IS NULL)
# 		AND (custom_allocation_status in ('Available', '') OR custom_allocation_status IS NULL)
# 	)"""
# 	conditions, extra_params = _way_bill_fleet_link_conditions(
# 		assigned_drivers,
# 		current_driver,
# 		scoped=scoped,
# 		pool_condition=pool_condition,
# 		shared_names=shared_drivers,
# 	)
# 	params = {
# 		"txt": f"%{txt}%",
# 		"start": start,
# 		"page_len": page_len,
# 		**extra_params,
# 	}

# 	return frappe.db.sql(
# 		f"""
# 		SELECT name, full_name
# 		FROM `tabDriver`
# 		WHERE ({conditions})
# 			AND (name LIKE %(txt)s OR full_name LIKE %(txt)s)
# 		ORDER BY name
# 		LIMIT %(start)s, %(page_len)s
# 		""",
# 		params,
# 	)

@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def driver_query_for_way_bill(doctype, txt, searchfield, start, page_len, filters):
    filters = filters or {}
    project = (filters.get("project") or "").strip()
    customer = (filters.get("customer") or "").strip()
    company = (filters.get("company") or "").strip()
    current_driver = (filters.get("current_driver") or "").strip()

    # Scope exists if either project or customer is provided
    scoped = bool(project or customer)

    # 1. Fetch assigned drivers (checks Project first, falls back to Customer)
    assigned_drivers = _get_project_assigned_driver_ids(
        project=project, customer=customer, company=company
    )

    # 2. Shared fleet: only check project settings if project exists
    shared_drivers = []
    if project and _project_uses_shared_fleet(project):
        shared_drivers = _get_shared_fleet_driver_ids()

    # 3. Base availability pool condition
    pool_condition = """(
        (custom_fleet_availability in ('Available', '') OR custom_fleet_availability IS NULL)
        AND (custom_allocation_status in ('Available', '') OR custom_allocation_status IS NULL)
    )"""

    conditions, extra_params = _way_bill_fleet_link_conditions(
        assigned_drivers,
        current_driver,
        scoped=scoped,
        pool_condition=pool_condition,
        shared_names=shared_drivers,
    )

    params = {
        "txt": f"%{txt}%",
        "start": start,
        "page_len": page_len,
        **extra_params,
    }

    return frappe.db.sql(
        f"""
        SELECT name, full_name
        FROM `tabDriver`
        WHERE ({conditions})
            AND (name LIKE %(txt)s OR full_name LIKE %(txt)s)
        ORDER BY name
        LIMIT %(start)s, %(page_len)s
        """,
        params,
    )


# @frappe.whitelist()
# @frappe.validate_and_sanitize_search_inputs
# def vehicle_query_for_way_bill(doctype, txt, searchfield, start, page_len, filters):
# 	filters = filters or {}
# 	if cint(filters.get("outsource_transport")):
# 		return _vehicle_query_for_outsource_transport(txt, start, page_len)

# 	project = (filters.get("project") or "").strip()
# 	customer = (filters.get("customer") or "").strip()
# 	company = (filters.get("company") or "").strip()
# 	current_vehicle = (filters.get("current_vehicle") or "").strip()
# 	scoped = _way_bill_has_fleet_scope(project, customer)

# 	assigned_vehicles = _get_project_assigned_vehicle_names(project, customer, company)
# 	shared_vehicles = _get_shared_fleet_vehicles() if _project_uses_shared_fleet(project) else []
# 	pool_condition = """(
# 		(custom_fleet_status in ('Available', '') OR custom_fleet_status IS NULL)
# 		AND (custom_allocation_status in ('Available', '') OR custom_allocation_status IS NULL)
# 	)"""
# 	conditions, extra_params = _way_bill_fleet_link_conditions(
# 		assigned_vehicles,
# 		current_vehicle,
# 		scoped=scoped,
# 		pool_condition=pool_condition,
# 		shared_names=shared_vehicles,
# 	)
# 	params = {
# 		"txt": f"%{txt}%",
# 		"start": start,
# 		"page_len": page_len,
# 		**extra_params,
# 	}

# 	return frappe.db.sql(
# 		f"""
# 		SELECT name, license_plate
# 		FROM `tabVehicle`
# 		WHERE ({conditions})
# 			AND (name LIKE %(txt)s OR license_plate LIKE %(txt)s)
# 		ORDER BY name
# 		LIMIT %(start)s, %(page_len)s
# 		""",
# 		params,
# 	)

@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def vehicle_query_for_way_bill(doctype, txt, searchfield, start, page_len, filters):
    filters = filters or {}
    if cint(filters.get("outsource_transport")):
        return _vehicle_query_for_outsource_transport(txt, start, page_len)

    project = (filters.get("project") or "").strip()
    customer = (filters.get("customer") or "").strip()
    company = (filters.get("company") or "").strip()
    current_vehicle = (filters.get("current_vehicle") or "").strip()
    scoped = _way_bill_has_fleet_scope(project, customer)

    # 1. Fetch assigned vehicles (supports Project or Customer)
    assigned_vehicles = _get_project_assigned_vehicle_names(project, customer, company)

    # 2. Only check shared fleet if project exists
    shared_vehicles = []
    if project and _project_uses_shared_fleet(project):
        shared_vehicles = _get_shared_fleet_vehicles()

    # 3. Base vehicle availability pool condition
    pool_condition = """(
        (custom_fleet_status in ('Available', '') OR custom_fleet_status IS NULL)
        AND (custom_allocation_status in ('Available', '') OR custom_allocation_status IS NULL)
    )"""

    conditions, extra_params = _way_bill_fleet_link_conditions(
        assigned_vehicles,
        current_vehicle,
        scoped=scoped,
        pool_condition=pool_condition,
        shared_names=shared_vehicles,
    )
    params = {
        "txt": f"%{txt}%",
        "start": start,
        "page_len": page_len,
        **extra_params,
    }

    return frappe.db.sql(
        f"""
        SELECT name, license_plate
        FROM `tabVehicle`
        WHERE ({conditions})
            AND (name LIKE %(txt)s OR license_plate LIKE %(txt)s)
        ORDER BY name
        LIMIT %(start)s, %(page_len)s
        """,
        params,
    )


def _vehicle_query_for_outsource_transport(txt, start, page_len):
	return frappe.db.sql(
		"""
		SELECT v.name, v.license_plate
		FROM `tabVehicle` v
		INNER JOIN `tabVehicles Owner` vo ON vo.name = v.custom_owner
		WHERE vo.third_party = 1
			AND (v.name LIKE %(txt)s OR v.license_plate LIKE %(txt)s)
		ORDER BY v.name
		LIMIT %(start)s, %(page_len)s
		""",
		{
			"txt": f"%{txt}%",
			"start": start,
			"page_len": page_len,
		},
	)
