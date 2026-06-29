import frappe
from frappe import _
from frappe.model.mapper import get_mapped_doc

TERMINAL_WAY_BILL_STATUSES = ("Delivered", "Cancel", "Completed")


def _normalize_way_bill_status(status: str | None) -> str:
	return (status or "").strip()


def is_terminal_way_bill_status(status: str | None) -> bool:
	return _normalize_way_bill_status(status) in TERMINAL_WAY_BILL_STATUSES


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
		"Way Bill",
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
		"Way Bill",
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


def _has_open_way_bill_for_vehicle(vehicle: str) -> bool:
	return _vehicle_has_open_trip(vehicle)


def _has_open_way_bill_for_driver(driver: str) -> bool:
	return _driver_has_open_trip(driver)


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

	sync_trip_allocation(
		getattr(way_bill, "vehicle", None),
		getattr(way_bill, "driver", None),
		pending_way_bill=pending_way_bill,
	)
	if not previous:
		return

	previous_vehicle = (getattr(previous, "vehicle", None) or "").strip()
	previous_driver = (getattr(previous, "driver", None) or "").strip()
	current_vehicle = (getattr(way_bill, "vehicle", None) or "").strip()
	current_driver = (getattr(way_bill, "driver", None) or "").strip()

	if previous_vehicle and previous_vehicle != current_vehicle:
		sync_trip_allocation(vehicle=previous_vehicle, pending_way_bill=pending_way_bill)
	if previous_driver and previous_driver != current_driver:
		sync_trip_allocation(driver=previous_driver, pending_way_bill=pending_way_bill)


def sync_all_trip_allocations():
	vehicles = frappe.get_all("Vehicle", pluck="name")
	drivers = frappe.get_all("Driver", pluck="name")
	for vehicle in vehicles:
		sync_trip_allocation(vehicle=vehicle)
	for driver in drivers:
		sync_trip_allocation(driver=driver)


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
		active_assignment = _get_active_assignment_for_vehicle(vehicle, exclude_assignment)
		if active_assignment:
			frappe.throw(
				_("Vehicle {0} is already assigned in {1}.").format(vehicle, active_assignment),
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


def _get_active_assignment_for_vehicle(vehicle: str, exclude_assignment: str | None = None) -> str | None:
	filters = {"vehicle": vehicle, "status": "Active", "docstatus": 1}
	if exclude_assignment:
		filters["name"] = ["!=", exclude_assignment]
	return frappe.db.get_value("Truck Driver Assign", filters, "name")


def _get_active_assignment_for_driver(driver: str, exclude_assignment: str | None = None) -> str | None:
	assignments = frappe.get_all(
		"Truck Driver Assign",
		filters={"status": "Active", "docstatus": 1},
		pluck="name",
	)
	for assignment_name in assignments:
		if exclude_assignment and assignment_name == exclude_assignment:
			continue
		if frappe.db.exists(
			"Truck Driver Assignment Item",
			{"parent": assignment_name, "parenttype": "Truck Driver Assign", "driver": driver},
		):
			return assignment_name
	return None


def _get_allocation_status(doctype: str, name: str) -> str:
	if not name or not frappe.db.exists(doctype, name):
		return "Available"
	return frappe.db.get_value(doctype, name, "custom_allocation_status") or "Available"


def assert_allocation_available(vehicle: str, driver: str | None = None, exclude_way_bill: str | None = None):
	vehicle = (vehicle or "").strip()
	if vehicle and _vehicle_has_open_trip(vehicle, exclude_way_bill=exclude_way_bill):
		frappe.throw(
			_("Vehicle {0} is not available for dispatch.").format(vehicle),
			title=_("Vehicle Not Ready"),
		)

	driver = (driver or "").strip()
	if driver and _driver_has_open_trip(driver, exclude_way_bill=exclude_way_bill):
		frappe.throw(
			_("Driver {0} is not available for dispatch.").format(driver),
			title=_("Driver Not Ready"),
		)


def mark_allocation_unavailable(vehicle: str, driver: str | None = None):
	sync_trip_allocation(vehicle, driver)


def mark_allocation_available(vehicle: str, driver: str | None = None):
	sync_trip_allocation(vehicle, driver)


def mark_fleet_unavailable(
	vehicle: str, driver_ids: list[str], project: str | None = None, customer: str | None = None
):
	if vehicle and frappe.db.exists("Vehicle", vehicle):
		frappe.db.set_value(
			"Vehicle",
			vehicle,
			{
				"custom_fleet_status": "Not Available",
				"custom_live_project": project or None,
				"custom_allocation_status": "Available",
			},
		)

	for driver_id in driver_ids:
		if not frappe.db.exists("Driver", driver_id):
			continue
		frappe.db.set_value(
			"Driver",
			driver_id,
			{
				"custom_fleet_availability": "Not Available",
				"custom_assigned_vehicle": vehicle,
				"custom_live_project": project or None,
				"custom_allocation_status": "Available",
			},
		)


def mark_fleet_available(vehicle: str, driver_ids: list[str]):
	if vehicle and frappe.db.exists("Vehicle", vehicle):
		frappe.db.set_value(
			"Vehicle",
			vehicle,
			{
				"custom_fleet_status": "Available",
				"custom_live_project": None,
				"custom_allocation_status": "Available",
			},
		)

	for driver_id in driver_ids:
		if not frappe.db.exists("Driver", driver_id):
			continue
		frappe.db.set_value(
			"Driver",
			driver_id,
			{
				"custom_fleet_availability": "Available",
				"custom_assigned_vehicle": None,
				"custom_live_project": None,
				"custom_allocation_status": "Available",
			},
		)


def sync_project_assigned_trucks(assignment_doc):
	project = (assignment_doc.project or "").strip()
	if not project or not frappe.db.exists("Project", project):
		return

	project_doc = frappe.get_doc("Project", project)
	project_doc.custom_assigned_trucks = [
		row for row in (project_doc.custom_assigned_trucks or []) if (row.truck_driver_assign or "").strip()
	]

	existing_row = next(
		(row for row in project_doc.custom_assigned_trucks if row.truck_driver_assign == assignment_doc.name),
		None,
	)

	if assignment_doc.status == "Active" and int(assignment_doc.docstatus or 0) == 1:
		row_data = {
			"vehicle": assignment_doc.vehicle,
			"truck_driver_assign": assignment_doc.name,
			"fully_assigned": assignment_doc.fully_assign,
			"temporary_assigned": assignment_doc.temporary_assign,
		}
		if existing_row:
			existing_row.update(row_data)
		else:
			project_doc.append("custom_assigned_trucks", row_data)
	else:
		project_doc.custom_assigned_trucks = [
			row
			for row in project_doc.custom_assigned_trucks
			if row.truck_driver_assign != assignment_doc.name
		]

	project_doc.flags.ignore_validate_update_after_submit = True
	project_doc.save(ignore_permissions=True)


def _assert_no_open_way_bills_for_assignment(assignment_doc):
	filters = {
		"docstatus": 1,
		"status": ["not in", list(TERMINAL_WAY_BILL_STATUSES)],
	}
	if assignment_doc.project:
		filters["project"] = assignment_doc.project
	if assignment_doc.vehicle:
		filters["vehicle"] = assignment_doc.vehicle

	open_way_bill = frappe.db.get_value("Way Bill", filters, "name")
	if open_way_bill:
		frappe.throw(
			_("Cannot release while open Way Bill {0} exists for this assignment.").format(open_way_bill),
			title=_("Open Way Bill"),
		)


def release_assignment(assignment_name: str, status: str = "Released"):
	if not assignment_name or not frappe.db.exists("Truck Driver Assign", assignment_name):
		return

	assignment_doc = frappe.get_doc("Truck Driver Assign", assignment_name)
	if assignment_doc.status != "Active":
		return

	_assert_no_open_way_bills_for_assignment(assignment_doc)

	driver_ids = get_driver_ids_from_assignment(assignment_doc)
	mark_fleet_available(assignment_doc.vehicle, driver_ids)
	assignment_doc.status = status
	assignment_doc.db_set("status", status, update_modified=False)
	sync_project_assigned_trucks(assignment_doc)


def find_active_assignment_for_way_bill(way_bill) -> str | None:
	assignment_name = (getattr(way_bill, "truck_driver_assign", None) or "").strip()
	if assignment_name and frappe.db.exists("Truck Driver Assign", assignment_name):
		return assignment_name

	vehicle = (getattr(way_bill, "vehicle", None) or "").strip()
	if vehicle:
		assignment_name = frappe.db.get_value(
			"Truck Driver Assign",
			{"vehicle": vehicle, "status": "Active", "docstatus": 1},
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
		{"Project": {"doctype": "Truck Driver Assign"}},
		target_doc,
		set_missing_values,
	)


def _get_fleet_details_from_assignment(assignment_name: str | None) -> dict:
	assignment_name = (assignment_name or "").strip()
	if not assignment_name:
		return {}

	vehicle = frappe.db.get_value("Truck Driver Assign", assignment_name, "vehicle")
	return {
		"vehicle": vehicle or "",
		"truck_driver_assign": assignment_name,
	}


def _find_active_assignment_for_driver_scoped(
	driver: str,
	project: str | None = None,
	customer: str | None = None,
	company: str | None = None,
) -> str | None:
	filters = {"status": "Active", "docstatus": 1}
	if company:
		filters["company"] = company
	if project:
		filters["project"] = project
	elif customer:
		filters["customer"] = customer

	for assignment_name in frappe.get_all("Truck Driver Assign", filters=filters, pluck="name"):
		if frappe.db.exists(
			"Truck Driver Assignment Item",
			{"parent": assignment_name, "parenttype": "Truck Driver Assign", "driver": driver},
		):
			return assignment_name
	return None


@frappe.whitelist()
def get_fleet_details_for_driver(
	driver: str | None = None,
	project: str | None = None,
	customer: str | None = None,
	company: str | None = None,
):
	driver = (driver or "").strip()
	if not driver:
		return {}

	project = (project or "").strip()
	customer = (customer or "").strip()
	company = (company or "").strip()

	assignment_name = _find_active_assignment_for_driver_scoped(driver, project, customer, company)
	if assignment_name:
		return _get_fleet_details_from_assignment(assignment_name)

	assignment_name = _get_active_assignment_for_driver(driver)
	if assignment_name:
		return _get_fleet_details_from_assignment(assignment_name)

	vehicle = frappe.db.get_value("Driver", driver, "custom_assigned_vehicle")
	return {"vehicle": vehicle or ""}


def _get_active_assignment_names(
	project: str | None = None, customer: str | None = None, company: str | None = None
) -> list[str]:
	filters = {"status": "Active", "docstatus": 1}
	if company:
		filters["company"] = company
	if project:
		filters["project"] = project
	elif customer:
		filters["customer"] = customer
	else:
		return []

	return frappe.get_all("Truck Driver Assign", filters=filters, pluck="name")


def _get_assigned_driver_ids(
	project: str | None = None, customer: str | None = None, company: str | None = None
) -> list[str]:
	assignment_names = _get_active_assignment_names(project, customer, company)
	if not assignment_names:
		return []

	return frappe.get_all(
		"Truck Driver Assignment Item",
		filters={"parent": ["in", assignment_names], "parenttype": "Truck Driver Assign"},
		pluck="driver",
		distinct=True,
	)


def _get_assigned_vehicle_names(
	project: str | None = None, customer: str | None = None, company: str | None = None
) -> list[str]:
	filters = {"status": "Active", "docstatus": 1}
	if company:
		filters["company"] = company
	if project:
		filters["project"] = project
	elif customer:
		filters["customer"] = customer
	else:
		return []

	return frappe.get_all("Truck Driver Assign", filters=filters, pluck="vehicle", distinct=True)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def driver_query_for_way_bill(doctype, txt, searchfield, start, page_len, filters):
	filters = filters or {}
	project = (filters.get("project") or "").strip()
	customer = (filters.get("customer") or "").strip()
	company = (filters.get("company") or "").strip()
	current_driver = (filters.get("current_driver") or "").strip()

	assigned_drivers = _get_assigned_driver_ids(project, customer, company)
	if current_driver and current_driver not in assigned_drivers:
		assigned_drivers.append(current_driver)

	pool_condition = """(
		(custom_fleet_availability in ('Available', '') OR custom_fleet_availability IS NULL)
		AND (custom_allocation_status in ('Available', '') OR custom_allocation_status IS NULL)
	)"""
	params = {"txt": f"%{txt}%", "start": start, "page_len": page_len}

	if assigned_drivers:
		conditions = [
			pool_condition,
			"""(
				name in %(assigned_drivers)s
				AND (custom_allocation_status in ('Available', '') OR custom_allocation_status IS NULL)
			)""",
		]
		params["assigned_drivers"] = tuple(assigned_drivers)
	else:
		conditions = [pool_condition]

	return frappe.db.sql(
		f"""
		SELECT name, full_name
		FROM `tabDriver`
		WHERE ({' OR '.join(conditions)})
			AND (name LIKE %(txt)s OR full_name LIKE %(txt)s)
		ORDER BY name
		LIMIT %(start)s, %(page_len)s
		""",
		params,
	)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def vehicle_query_for_way_bill(doctype, txt, searchfield, start, page_len, filters):
	filters = filters or {}
	project = (filters.get("project") or "").strip()
	customer = (filters.get("customer") or "").strip()
	company = (filters.get("company") or "").strip()
	current_vehicle = (filters.get("current_vehicle") or "").strip()

	assigned_vehicles = _get_assigned_vehicle_names(project, customer, company)
	if current_vehicle and current_vehicle not in assigned_vehicles:
		assigned_vehicles.append(current_vehicle)

	pool_condition = """(
		(custom_fleet_status in ('Available', '') OR custom_fleet_status IS NULL)
		AND (custom_allocation_status in ('Available', '') OR custom_allocation_status IS NULL)
	)"""
	params = {"txt": f"%{txt}%", "start": start, "page_len": page_len}

	if assigned_vehicles:
		conditions = [
			pool_condition,
			"""(
				name in %(assigned_vehicles)s
				AND (custom_allocation_status in ('Available', '') OR custom_allocation_status IS NULL)
			)""",
		]
		params["assigned_vehicles"] = tuple(assigned_vehicles)
	else:
		conditions = [pool_condition]

	return frappe.db.sql(
		f"""
		SELECT name, license_plate
		FROM `tabVehicle`
		WHERE ({' OR '.join(conditions)})
			AND (name LIKE %(txt)s OR license_plate LIKE %(txt)s)
		ORDER BY name
		LIMIT %(start)s, %(page_len)s
		""",
		params,
	)
