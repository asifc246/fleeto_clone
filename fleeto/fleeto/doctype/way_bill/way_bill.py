# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from fleeto.api.driver_payment import auto_create_diesel_trip_expense_on_submit, validate_way_bill_leave
from fleeto.api.trip_expense import round_company_currency_amount
from fleeto.api.truck_driver_assign import (
	assert_allocation_available,
	find_active_assignment_for_way_bill,
	get_driver_ids_from_assignment,
	sync_trip_allocation_for_way_bill,
)
from fleeto.api.way_bill import validate_way_bill_status_transition


class WayBill(Document):
	def validate(self):
		self._set_default_company()
		self._round_trip_totals()
		if int(self.docstatus or 0) == 0:
			self.truck_driver_assign = None
		self._validate_truck_driver_assign()
		validate_way_bill_status_transition(self)
		validate_way_bill_leave(self)

	def on_submit(self):
		assert_allocation_available(self.vehicle, self.driver, exclude_way_bill=self.name)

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
		sync_trip_allocation_for_way_bill(self)
		auto_create_diesel_trip_expense_on_submit(self)

	def on_update(self):
		if getattr(self, "_action", None) == "submit":
			return
		self._sync_trip_allocation_if_needed()

	def on_cancel(self):
		self.status = "Canceled"
		self.db_set("status", "Canceled", update_modified=False)
		self._sync_trip_allocation_if_needed()

	def _sync_trip_allocation_if_needed(self):
		if int(self.docstatus or 0) != 1 and getattr(self, "_action", None) != "cancel":
			return

		previous = self.get_doc_before_save()
		previous_snapshot = None
		if previous:
			previous_snapshot = frappe._dict(
				{
					"vehicle": getattr(previous, "vehicle", None),
					"driver": getattr(previous, "driver", None),
					"status": getattr(previous, "status", None),
				}
			)

		sync_trip_allocation_for_way_bill(self, previous_snapshot)

	def _set_default_company(self):
		if self.company:
			return
		default_company = frappe.defaults.get_user_default("Company")
		if default_company:
			self.company = default_company

	def _round_trip_totals(self):
		diesel_precision = self.meta.get_field("total_diesel_cost").precision or 2
		self.total_diesel_cost = flt(self.total_diesel_cost, diesel_precision)

		if self.company:
			self.total_trip_amount = round_company_currency_amount(self.total_trip_amount, self.company)
		else:
			trip_precision = self.meta.get_field("total_trip_amount").precision or 2
			self.total_trip_amount = flt(self.total_trip_amount, trip_precision)

		for row in self.route_details or []:
			row.diesel_amount = flt(row.diesel_amount, diesel_precision)

	def _validate_truck_driver_assign(self):
		if not self.truck_driver_assign:
			return
		if not frappe.db.exists("Truck Driver Assign", self.truck_driver_assign):
			frappe.throw(_("Truck Driver Assign {0} was not found.").format(self.truck_driver_assign))

		assignment = frappe.get_doc("Truck Driver Assign", self.truck_driver_assign)
		if assignment.vehicle and self.vehicle and assignment.vehicle != self.vehicle:
			frappe.throw(_("Way Bill vehicle must match Truck Driver Assign vehicle."))
		if self.driver and assignment.status == "Active":
			assigned_drivers = get_driver_ids_from_assignment(assignment)
			if assigned_drivers and self.driver not in assigned_drivers:
				frappe.throw(
					_("Way Bill driver must be one of the drivers assigned to this truck."),
					title=_("Driver Not Assigned"),
				)
