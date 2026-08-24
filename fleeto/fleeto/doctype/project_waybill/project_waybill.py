# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from fleeto.api.project_waybill import apply_way_bill_status_timestamps, validate_way_bill_status_transition
from fleeto.api.trip_expense import round_company_currency_amount
from fleeto.api.truck_driver_assign import (
	assert_allocation_available,
	find_active_assignment_for_way_bill,
	get_driver_ids_from_assignment,
	get_way_bill_scope_from_customer,
	get_way_bill_scope_from_project,
	sync_trip_allocation_for_way_bill,
)
from fleeto.api.waybill_cancel import (
	apply_vehicle_status_for_cancel_reason,
	validate_cancel_reason,
)


class ProjectWaybill(Document):
	def validate(self):
		self._set_default_company()
		self._sync_scope_from_assignment()
		self._sync_allow_branch_deliveries()
		self._clear_branch_deliveries_if_disabled()
		self._round_trip_totals()
		self._validate_containers()
		self._validate_duplicate_route_activities()
		if int(self.docstatus or 0) == 0:
			self.truck_driver_assign = None
		self._validate_truck_driver_assign()
		validate_way_bill_status_transition(self)
		apply_way_bill_status_timestamps(self)

	def before_update_after_submit(self):
		validate_way_bill_status_transition(self)
		apply_way_bill_status_timestamps(self)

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
					_(
						"Driver {0} is not available. Use a driver from an active Fleet Truck Driver Assign."
					).format(self.driver),
					title=_("Driver Not Available"),
				)

		self._validate_truck_driver_assign()
		sync_trip_allocation_for_way_bill(self)

	def on_update(self):
		if getattr(self, "_action", None) == "submit":
			return
		self._sync_trip_allocation_if_needed()

	def on_update_after_submit(self):
		self._sync_trip_allocation_if_needed()

	def on_cancel(self):
		reason, detail = validate_cancel_reason(self.cancel_reason, self.cancel_reason_detail)
		self.cancel_reason = reason
		self.cancel_reason_detail = detail
		self.db_set(
			{
				"status": "Canceled",
				"cancel_reason": reason,
				"cancel_reason_detail": detail,
			},
			update_modified=False,
		)
		self.status = "Canceled"
		self._sync_trip_allocation_if_needed()
		# After allocation release: keep vehicle unavailable for vehicle-related cancel reasons.
		apply_vehicle_status_for_cancel_reason(self.vehicle, reason)

	def before_cancel(self):
		validate_cancel_reason(self.cancel_reason, self.cancel_reason_detail)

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

	def _sync_scope_from_assignment(self):
		if self.project:
			scope = get_way_bill_scope_from_project(self.project, self.company)
			if not scope:
				frappe.throw(
					_("No active Fleet Truck Driver Assignment was found for project {0}.").format(
						self.project
					),
					title=_("No Active Assignment"),
				)
			if scope.get("customer"):
				self.customer = scope["customer"]
			if scope.get("company"):
				self.company = scope["company"]
			return

		if self.customer:
			scope = get_way_bill_scope_from_customer(self.customer, self.company)
			if not scope:
				frappe.throw(
					_("No active Fleet Truck Driver Assignment was found for customer {0}.").format(
						self.customer
					),
					title=_("No Active Assignment"),
				)
			if scope.get("project"):
				self.project = scope["project"]
			if scope.get("company"):
				self.company = scope["company"]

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

		for row in self.route_branch_details or []:
			row.diesel_amount = flt(row.diesel_amount, diesel_precision)

	def _sync_allow_branch_deliveries(self):
		if not self.project:
			self.allow_branch_deliveries = 0
			return

		self.allow_branch_deliveries = cint(
			frappe.db.get_value("Project", self.project, "custom_allow_branch_deliveries")
		)

	def _clear_branch_deliveries_if_disabled(self):
		if self.allow_branch_deliveries:
			return

		if self.route_branch_details:
			self.route_branch_details = []

	def _validate_containers(self):
		qty = cint(self.container_qty)
		if qty < 0:
			frappe.throw(_("Container Qty cannot be negative."))

		rows = self.get("containers") or []
		if qty == 0:
			if rows:
				self.set("containers", [])
			return

		if len(rows) > qty:
			frappe.throw(
				_("Number of containers ({0}) cannot exceed Container Qty ({1}).").format(
					len(rows), qty
				),
				title=_("Container Limit"),
			)

	def _validate_truck_driver_assign(self):
		if not self.truck_driver_assign:
			return
		if not frappe.db.exists("Fleet Truck Driver Assign", self.truck_driver_assign):
			frappe.throw(_("Fleet Truck Driver Assign {0} was not found.").format(self.truck_driver_assign))

		assignment = frappe.get_doc("Fleet Truck Driver Assign", self.truck_driver_assign)
		if assignment.vehicle and self.vehicle and assignment.vehicle != self.vehicle:
			frappe.throw(_("Project Waybill vehicle must match Fleet Truck Driver Assign vehicle."))
		if self.driver and assignment.status == "Active":
			assigned_drivers = get_driver_ids_from_assignment(assignment)
			if assigned_drivers and self.driver not in assigned_drivers:
				frappe.throw(
					_("Project Waybill driver must be one of the drivers assigned to this truck."),
					title=_("Driver Not Assigned"),
				)

	def _validate_duplicate_route_activities(self):
		booking_no = self.get("booking_number")
		routes = self.get("route_details") or []

		if not booking_no or not routes:
			return

		# 1. Fetch other non-cancelled Project Waybill IDs for this booking
		filters = {
			"booking_number": booking_no,
			"docstatus": ["!=", 2],
		}
		if self.name:
			filters["name"] = ["!=", self.name]

		existing_waybills = frappe.get_all("Project Waybill", filters=filters, pluck="name")
		if not existing_waybills:
			return

		# 2. Get child table doctype dynamically from field metadata
		child_doctype = self.meta.get_field("route_details").options or "Route Detail"

		# 3. Fetch all completed route-activity pairs from previous waybills
		existing_routes = frappe.get_all(
			child_doctype,
			filters={
				"parent": ["in", existing_waybills],
				"parenttype": "Project Waybill",
			},
			fields=["parent", "route_master", "activity", "loading", "off_loading"],
		)

		# 4. Compare current rows against existing routes
		for row in routes:
			for ex in existing_routes:
				if (
					ex.get("route_master") == row.get("route_master")
					and ex.get("activity") == row.get("activity")
					and (ex.get("loading") or "").strip() == (row.get("loading") or "").strip()
					and (ex.get("off_loading") or "").strip() == (row.get("off_loading") or "").strip()
				):
					frappe.throw(
						_(
							"Row #{0}: Route <b>{1}</b> with Activity <b>{2}</b> (Loading: {3} &rarr; Delivery: {4}) "
							"has already been processed in Waybill <a href='/app/project-waybill/{5}' target='_blank'><b>{5}</b></a>."
						).format(
							row.idx,
							row.get("route_name") or row.get("route_master"),
							row.get("activity"),
							row.get("loading") or "N/A",
							row.get("off_loading") or "N/A",
							ex.get("parent"),
						),
						title=_("Duplicate Route Activity"),
					)
