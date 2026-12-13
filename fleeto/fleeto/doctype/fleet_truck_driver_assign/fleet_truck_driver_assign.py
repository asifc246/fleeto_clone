# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from fleeto.api.truck_driver_assign import (
	assert_vehicle_and_drivers_available,
	get_driver_ids_from_assignment,
	mark_drivers_fleet_available,
	release_assignment,
	sync_assignment_fleet_locked,
	sync_primary_driver_fields,
	sync_project_assigned_trucks,
	sync_customer_assigned_trucks
)


class FleetTruckDriverAssign(Document):
	def validate(self):
		self._sync_from_project()
		self._validate_based_on_fields()
		self.set_driver_from_name()
		self._validate_driver_list()
		sync_primary_driver_fields(self)
		self._validate_active_assignment_constraints()

	def on_update(self):
		previous = self.get_doc_before_save()
		if self.status == "Active" and (not previous or previous.status != "Active"):
			self._apply_active_assignment()
			return

		if self.status == "Active" and previous and previous.status == "Active":
			self._sync_active_driver_changes(previous)

	def _sync_from_project(self):
		if self.based_on != "Project" or not self.project:
			return
		if not frappe.db.exists("Project", self.project):
			frappe.throw(_("Project {0} not found.").format(self.project))

		project = frappe.db.get_value(
			"Project",
			self.project,
			["customer", "company"],
			as_dict=True,
		)
		if not project:
			return

		self.customer = self.customer or project.customer
		if not self.customer_name and project.customer:
			self.customer_name = frappe.db.get_value("Customer", project.customer, "customer_name")
		self.company = self.company or project.company

	def _validate_based_on_fields(self):
		if not self.company:
			frappe.throw(_("Company is required."))
		if self.based_on == "Project" and not self.project:
			frappe.throw(_("Project is required when Based On is Project."))
		if self.based_on == "Customer" and not self.customer:
			frappe.throw(_("Customer is required when Based On is Customer."))

	def _validate_driver_list(self):
		if not self.vehicle:
			frappe.throw(_("Vehicle is required."))
		if not self.driver_list:
			frappe.throw(_("At least one driver is required."))

		if len(self.driver_list) == 1:
			self.driver_list[0].primary_driver = 1

		primary_rows = [row for row in self.driver_list if row.primary_driver]
		if len(primary_rows) != 1:
			frappe.throw(_("Exactly one primary driver must be selected."))

		driver_ids = get_driver_ids_from_assignment(self)
		if len(driver_ids) != len(self.driver_list):
			frappe.throw(_("Each driver row must have a driver selected."))

		if len(set(driver_ids)) != len(driver_ids):
			frappe.throw(_("Each driver can only appear once in the driver list."))

		if self.status == "Draft":
			assert_vehicle_and_drivers_available(self.vehicle, driver_ids, exclude_assignment=self.name)

	def _validate_active_assignment_constraints(self):
		if self.status != "Active" or self.is_new():
			return

		previous = self.get_doc_before_save()
		if not previous or previous.status != "Active":
			return

		if (previous.vehicle or "").strip() != (self.vehicle or "").strip():
			frappe.throw(
				_("Vehicle cannot be changed on an active assignment."),
				title=_("Active Assignment"),
			)

	def _apply_active_assignment(self):
		driver_ids = get_driver_ids_from_assignment(self)
		assert_vehicle_and_drivers_available(self.vehicle, driver_ids, exclude_assignment=self.name)
		sync_assignment_fleet_locked(self)
		# sync_project_assigned_trucks(self)
		if self.based_on == "Project":
			sync_project_assigned_trucks(self)
		elif self.based_on == "Customer":
			sync_customer_assigned_trucks(self)

	def _sync_active_driver_changes(self, previous):
		previous_driver_ids = set(get_driver_ids_from_assignment(previous))
		current_driver_ids = set(get_driver_ids_from_assignment(self))

		added_drivers = sorted(current_driver_ids - previous_driver_ids)
		removed_drivers = sorted(previous_driver_ids - current_driver_ids)

		if added_drivers:
			assert_vehicle_and_drivers_available(self.vehicle, added_drivers, exclude_assignment=self.name)

		if removed_drivers:
			mark_drivers_fleet_available(removed_drivers)

		if added_drivers or removed_drivers or previous.driver != self.driver:
			sync_assignment_fleet_locked(self)
			# sync_project_assigned_trucks(self)
			if self.based_on == "Project":
				sync_project_assigned_trucks(self)
			elif self.based_on == "Customer":
				sync_customer_assigned_trucks(self)

	def set_driver_from_name(self):
		for row in self.get("driver_list", []):
			if row.get("driver_name") and not row.get("driver"):
				name_to_search = row.driver_name.strip()

				# 1. Search Driver standard field 'full_name'
				driver_id = frappe.db.get_value(
					"Driver",
					{"full_name": name_to_search},
					"name"
				)

				# 2. Fallback check for custom 'driver_name' field
				if not driver_id and frappe.db.has_column("Driver", "driver_name"):
					driver_id = frappe.db.get_value(
						"Driver",
						{"driver_name": name_to_search},
						"name"
					)

				if driver_id:
					row.driver = driver_id
				else:
					frappe.throw(
						f"Row #{row.idx}: No Driver found matching name '{row.driver_name}'"
					)


@frappe.whitelist()
def activate_truck_driver_assign(assignment_name: str):
	assignment_name = (assignment_name or "").strip()
	if not assignment_name:
		frappe.throw(_("Fleet Truck Driver Assign name is required."))
	if not frappe.db.exists("Fleet Truck Driver Assign", assignment_name):
		frappe.throw(_("Fleet Truck Driver Assign {0} not found.").format(assignment_name))

	doc = frappe.get_doc("Fleet Truck Driver Assign", assignment_name)
	if doc.status == "Active":
		frappe.throw(_("Fleet Truck Driver Assign {0} is already active.").format(assignment_name))
	if doc.status in ("Released", "Cancelled"):
		frappe.throw(
			_("Released or cancelled Fleet Truck Driver Assign records cannot be activated."),
			title=_("Invalid Status"),
		)

	doc.status = "Active"
	doc.save()

	return {
		"name": doc.name,
		"message": _("Fleet Truck Driver Assign {0} activated.").format(assignment_name),
	}


@frappe.whitelist()
def release_truck_driver_assign(assignment_name: str):
	release_assignment(assignment_name, status="Released")
	return {"message": _("Fleet Truck Driver Assign {0} released.").format(assignment_name)}
