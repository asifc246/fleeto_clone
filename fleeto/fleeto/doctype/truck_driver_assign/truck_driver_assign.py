# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from fleeto.api.truck_driver_assign import (
	assert_vehicle_and_drivers_available,
	get_driver_ids_from_assignment,
	mark_fleet_available,
	mark_fleet_unavailable,
	release_assignment,
	sync_primary_driver_fields,
	sync_project_assigned_trucks,
)


class TruckDriverAssign(Document):
	def validate(self):
		self._sync_from_project()
		self._validate_based_on_fields()
		self._validate_driver_list()
		sync_primary_driver_fields(self)
		self._sync_status_from_docstatus()
		self._validate_no_edit_after_submit()

	def on_submit(self):
		driver_ids = get_driver_ids_from_assignment(self)
		assert_vehicle_and_drivers_available(self.vehicle, driver_ids, exclude_assignment=self.name)
		mark_fleet_unavailable(self.vehicle, driver_ids, self.project, self.customer)
		self.db_set("status", "Active", update_modified=False)
		sync_project_assigned_trucks(self)

	def on_cancel(self):
		driver_ids = get_driver_ids_from_assignment(self)
		mark_fleet_available(self.vehicle, driver_ids)
		self.db_set("status", "Cancelled", update_modified=False)
		sync_project_assigned_trucks(self)

	def _sync_from_project(self):
		if self.based_on != "Project" or not self.project:
			return
		if not frappe.db.exists("Project", self.project):
			frappe.throw(_("Project {0} not found.").format(self.project))

		project = frappe.get_doc("Project", self.project)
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

		if int(self.docstatus or 0) == 0:
			assert_vehicle_and_drivers_available(self.vehicle, driver_ids, exclude_assignment=self.name)

	def _sync_status_from_docstatus(self):
		if self.status == "Released":
			return
		status_by_docstatus = {0: "Draft", 1: "Active", 2: "Cancelled"}
		if int(self.docstatus or 0) in status_by_docstatus:
			if int(self.docstatus or 0) != 1 or self.status in ("Draft", "Active"):
				self.status = status_by_docstatus[int(self.docstatus or 0)]

	def _validate_no_edit_after_submit(self):
		if self.is_new():
			return
		previous_doc = self.get_doc_before_save()
		if not previous_doc or int(previous_doc.docstatus or 0) != 1:
			return
		if int(self.docstatus or 0) == 2:
			return
		frappe.throw(
			_("Truck Driver Assign cannot be edited after submission."),
			title=_("Read Only Document"),
		)


@frappe.whitelist()
def release_truck_driver_assign(assignment_name: str):
	release_assignment(assignment_name, status="Released")
	return {"message": _("Truck Driver Assign {0} released.").format(assignment_name)}
