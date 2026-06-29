# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from fleeto.api.truck_driver_assign import (
	assert_allocation_available,
	find_active_assignment_for_way_bill,
	mark_allocation_available,
	mark_allocation_unavailable,
)


class WayBill(Document):
	def validate(self):
		self._set_default_company()
		if int(self.docstatus or 0) == 0:
			self.truck_driver_assign = None
		self._validate_truck_driver_assign()
		self._release_allocation_on_trip_end()

	def on_submit(self):
		assert_allocation_available(self.vehicle, self.driver)

		assignment_name = find_active_assignment_for_way_bill(self)
		if assignment_name:
			self.truck_driver_assign = assignment_name
			self.db_set("truck_driver_assign", assignment_name, update_modified=False)
		elif self.driver:
			driver_status = (
				frappe.db.get_value("Driver", self.driver, "custom_fleet_availability") or "Available"
			)
			if driver_status != "Available":
				frappe.throw(
					_("Driver {0} is not available. Use a driver from an active Truck Driver Assign.").format(
						self.driver
					),
					title=_("Driver Not Available"),
				)

		self._validate_truck_driver_assign()
		mark_allocation_unavailable(self.vehicle, self.driver)

	def on_cancel(self):
		mark_allocation_available(self.vehicle, self.driver)

	def _set_default_company(self):
		if self.company:
			return
		default_company = frappe.defaults.get_user_default("Company")
		if default_company:
			self.company = default_company

	def _validate_truck_driver_assign(self):
		if not self.truck_driver_assign:
			return
		if not frappe.db.exists("Truck Driver Assign", self.truck_driver_assign):
			frappe.throw(_("Truck Driver Assign {0} was not found.").format(self.truck_driver_assign))

		assignment = frappe.get_doc("Truck Driver Assign", self.truck_driver_assign)
		if assignment.vehicle and self.vehicle and assignment.vehicle != self.vehicle:
			frappe.throw(_("Way Bill vehicle must match Truck Driver Assign vehicle."))
		if assignment.driver and self.driver and assignment.driver != self.driver:
			frappe.throw(_("Way Bill driver must match Truck Driver Assign primary driver."))

	def _release_allocation_on_trip_end(self):
		if int(self.docstatus or 0) != 1:
			return
		if self.status not in ("Delivered", "Cancel"):
			return

		previous = self.get_doc_before_save()
		if previous and previous.status in ("Delivered", "Cancel"):
			return

		mark_allocation_available(self.vehicle, self.driver)
