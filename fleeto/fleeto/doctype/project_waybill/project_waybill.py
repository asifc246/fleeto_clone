import json
import re
from datetime import datetime as _datetime
from datetime import time as _time

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import (
	add_days,
	cint,
	cstr,
	flt,
	get_datetime,
	get_link_to_form,
	get_time,
	getdate,
	now_datetime,
	nowdate,
)

from fleeto.api.monthly_chargeable import (
	assert_cm_chargeable_can_close,
	assert_cm_trip_containers_have_open_chargeable,
	assert_monthly_chargeable_dates,
)
from fleeto.api.project_route import get_project_route_billing_amounts
from fleeto.api.project_waybill import (
	apply_way_bill_status_timestamps,
	is_container_movement_chargeable_waybill,
	is_monthly_chargeable_waybill,
	is_terminal_way_bill_status,
	uses_open_closed_waybill_status,
	validate_monthly_chargeable_vehicle_open,
	validate_way_bill_status_transition,
)
from fleeto.api.trip_expense import (
	DIESEL_EXPENSE_TYPE,
	DIESEL_JOURNAL_FACTOR,
	TRIP_MONEY_EXPENSE_TYPE,
	_expense_claim_waybill_field,
	_get_way_bill_expense_remark,
	assert_user_can_add_diesel_extra_after_delivered,
	assert_user_can_add_diesel_extra_deduction,
	assert_user_can_add_extra_deduction,
	cancel_expense_claim_safely,
	cancel_fleet_trip_expense_with_journal,
	create_diesel_trip_expense_draft,
	create_trip_expense_from_way_bill,
	create_trip_money_adjustment_claim,
	ensure_diesel_journal_and_submit,
	get_project_trip_money_on,
	post_diesel_delta_expense,
	round_company_currency_amount,
)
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
	def before_validate(self):
		is_chargeable = (self.get("waybill_type") or "").strip() == "Chargeable"
		if is_container_movement_chargeable_waybill(self):
			self.vehicle = None
			self.driver = None
			self.truck_driver_assign = None
			self.transporter = None
			self.outsource_transport = 0
			if not (self.get("customer") or "").strip():
				frappe.throw(_("Customer is required."), title=_("Missing Fields"))
			if not (self.get("company") or "").strip():
				frappe.throw(_("Company is required."), title=_("Missing Fields"))
		if is_chargeable:
			self.flags.ignore_mandatory = True


	def validate(self):
		self._set_default_company()
		self._sync_scope_from_assignment()
		self._sync_allow_branch_deliveries()
		self._clear_branch_deliveries_if_disabled()
		self._sync_waybill_type_from_project()
		self._sync_invoicing_status_from_project()
		self._sync_route_billing_amounts()
		self._validate_containers()
		self._validate_container_renames_against_eir()
		assert_cm_trip_containers_have_open_chargeable(self)
		self.apply_auto_route_container_filter()
		self._validate_row_limits()
		self._validate_duplicate_route_activities()
		self._sync_pod_audit_fields()
		if not is_container_movement_chargeable_waybill(self):
			self._sync_transporter_from_vehicle()

		# Always calculate route and fuel totals on backend validation
		self._calculate_and_set_trip_totals()
		self._round_trip_totals()

		if int(self.docstatus or 0) == 0 or cint(self.outsource_transport):
			self.truck_driver_assign = None
		if not is_container_movement_chargeable_waybill(self):
			self._validate_truck_driver_assign()
		validate_way_bill_status_transition(self)
		validate_monthly_chargeable_vehicle_open(self)
		if is_monthly_chargeable_waybill(self):
			assert_monthly_chargeable_dates(self.get("start"), self.get("end"))
		self._assert_cm_chargeable_close_allowed()
		apply_way_bill_status_timestamps(self)
		self.sync_containers_to_sales_order()
		self.calculate_weight_and_truck_qty()
		self.sync_materials_to_sales_order()
		self.set_material_movement()
		self.validate_project_hold()
		self._set_diesel_adjustment_owners()
		self._set_trip_money_adjustment_owners()
		self._validate_posted_adjustment_rows_immutable()
		self._validate_single_route_adjustment_rows()
		self._validate_extra_deduction_permission()
		self._set_diesel_balance_fields()
		self._set_trip_money_balance_fields()

	def before_update_after_submit(self):
		if (self.get("waybill_type") or "").strip() == "Chargeable":
			self.flags.ignore_mandatory = True
		self._assert_closed_chargeable_not_edited()
		self._validate_container_renames_against_eir()
		self._validate_row_limits()
		self._sync_pod_audit_fields()
		self._sync_fleet_after_submit()
		self._sync_transporter_from_vehicle()
		self._sync_internal_supplier_flag()
		self._sync_invoicing_status_after_waybill_type_change()
		self._set_diesel_adjustment_owners()
		self._set_trip_money_adjustment_owners()
		self._validate_posted_adjustment_rows_immutable()
		self._validate_single_route_adjustment_rows()
		self._validate_extra_deduction_permission()
		self._sync_diesel_adjustment_trip_expenses()
		self._sync_trip_money_adjustment_claims()
		# Totals must be calculated BEFORE the write so they are persisted
		self._calculate_and_set_trip_totals()
		self._round_trip_totals()
		self._set_diesel_balance_fields()
		self._validate_diesel_final_not_negative()
		self._set_trip_money_balance_fields()
		validate_way_bill_status_transition(self)
		validate_monthly_chargeable_vehicle_open(self)
		if is_monthly_chargeable_waybill(self):
			assert_monthly_chargeable_dates(self.get("start"), self.get("end"))
		self._assert_cm_chargeable_close_allowed()
		apply_way_bill_status_timestamps(self)
		self.sync_containers_to_sales_order()

	def _assert_closed_chargeable_not_edited(self):
		if int(self.docstatus or 0) != 1:
			return
		if (self.get("waybill_type") or "").strip() != "Chargeable":
			return
		if not uses_open_closed_waybill_status(self):
			return
		previous = self.get_doc_before_save()
		if not previous:
			return
		prev_status = (previous.get("status") or "").strip()
		new_status = (self.get("status") or "").strip()
		if prev_status != "Closed":
			return
		if new_status in {"Canceled", "Cancel"}:
			return
		frappe.throw(
			_("Closed chargeable Project Waybills cannot be edited."),
			title=_("Closed"),
		)

	def _assert_cm_chargeable_close_allowed(self):
		if int(self.docstatus or 0) != 1:
			return
		if not is_container_movement_chargeable_waybill(self):
			return
		previous = self.get_doc_before_save()
		prev_status = (previous.get("status") or "").strip() if previous else ""
		new_status = (self.get("status") or "").strip()
		if new_status != "Closed" or prev_status == "Closed":
			return
		assert_cm_chargeable_can_close(self)

	def _sync_diesel_adjustment_trip_expenses(self):
		if self.flags.get("skip_diesel_adjustment_sync") or self.flags.get("skip_expense_adjustment"):
			return
		if not self.meta.has_field("diesel_adjustments"):
			return
		if int(self.docstatus or 0) != 1 or cint(self.outsource_transport):
			return
		if not (self.vehicle or "").strip():
			return

		previous = self.get_doc_before_save()
		prev_by_name = {}
		if previous:
			for row in previous.get("diesel_adjustments") or []:
				prev_by_name[(row.name or "").strip()] = row

		current_names = set()
		for row in self.get("diesel_adjustments") or []:
			row_name = (row.name or "").strip()
			if row_name:
				current_names.add(row_name)
			signed = _diesel_adjustment_signed_amount(row)
			if signed is None:
				continue

			expense_name = (row.trip_expense or "").strip()
			if expense_name and frappe.db.exists("Fleet Trip Expense", expense_name):
				expense = frappe.get_doc("Fleet Trip Expense", expense_name)
				if int(expense.docstatus or 0) == 2:
					row.trip_expense = None
					row.journal_entry = None
					expense_name = ""
				elif int(expense.docstatus or 0) == 1:
					continue
				else:
					changed = False
					if flt(expense.amount) != flt(signed):
						expense.amount = signed
						changed = True
					wanted_remarks = _("Extra diesel") if signed > 0 else _("Diesel deduction")
					if (row.remarks or "").strip():
						wanted_remarks = (row.remarks or "").strip()
					if (expense.remarks or "").strip() != wanted_remarks:
						expense.remarks = wanted_remarks
						changed = True
					if changed:
						expense.flags.ignore_diesel_cap = True
						frappe.flags.ignore_diesel_cap = True
						try:
							expense.save(ignore_permissions=True)
						finally:
							frappe.flags.ignore_diesel_cap = False
					continue

			if expense_name:
				continue

			remarks = (row.remarks or "").strip()
			if not remarks:
				remarks = _("Extra diesel") if signed > 0 else _("Diesel deduction")
			draft = create_diesel_trip_expense_draft(
				self,
				signed,
				remarks=remarks,
				added_by=(row.added_by or frappe.session.user or "").strip(),
				ignore_diesel_cap=True,
			)
			row.trip_expense = draft.name

		for row_name, prev_row in prev_by_name.items():
			if row_name in current_names:
				continue
			expense_name = (prev_row.trip_expense or "").strip()
			if not expense_name:
				continue
			cancel_fleet_trip_expense_with_journal(
				expense_name,
				reason=_("Diesel adjustment row removed"),
			)

	def _sync_transporter_from_vehicle(self):
		"""If the transporter is empty, take it from the Vehicle master."""
		if self.transporter or not self.vehicle:
			return
		transporter = frappe.db.get_value("Vehicle", self.vehicle, "custom_transporter")
		if transporter:
			self.transporter = transporter
			self.is_internal_supplier = cint(
				frappe.db.get_value("Supplier", transporter, "is_internal_supplier")
			)

	def _sync_internal_supplier_flag(self):
		"""Keep is_internal_supplier correct when the transporter is changed after submit."""
		if self.transporter:
			self.is_internal_supplier = cint(
				frappe.db.get_value("Supplier", self.transporter, "is_internal_supplier")
			)

	def _sync_fleet_after_submit(self):
		"""Vehicle / driver / outsource / assignment edits on a submitted waybill."""
		if is_container_movement_chargeable_waybill(self):
			self.vehicle = None
			self.driver = None
			self.truck_driver_assign = None
			self.transporter = None
			self.outsource_transport = 0
			return

		previous = self.get_doc_before_save()
		if not previous:
			return

		def _v(doc, field):
			return (doc.get(field) or "").strip()

		vehicle_changed = _v(previous, "vehicle") != _v(self, "vehicle")
		driver_changed = _v(previous, "driver") != _v(self, "driver")
		outsource_changed = cint(previous.get("outsource_transport")) != cint(self.outsource_transport)
		assignment_changed = _v(previous, "truck_driver_assign") != _v(self, "truck_driver_assign")

		# Outsourced waybills never carry an assignment
		if cint(self.outsource_transport):
			self.truck_driver_assign = None
			return

		if not (vehicle_changed or driver_changed or outsource_changed):
			self._validate_truck_driver_assign()  # covers a manual assignment change
			return

		if not is_terminal_way_bill_status(self.status) and not is_monthly_chargeable_waybill(self):
			assert_allocation_available(
				self.vehicle if (vehicle_changed or outsource_changed) else None,
				self.driver if (driver_changed or outsource_changed) else None,
				exclude_way_bill=self.name,
			)

		# If the assignment was not set by hand, the old one no longer applies:
		# clear it so it is looked up again for the new vehicle / driver.
		if not assignment_changed:
			self.truck_driver_assign = None
		self.truck_driver_assign = find_active_assignment_for_way_bill(self)
		self._validate_truck_driver_assign()

	def _update_vehicle_transporter(self):
		"""
		Push the waybill's transporter back to Vehicle.custom_transporter,
		but only when the transporter was actually changed on this waybill.
		"""
		if not self.vehicle or not self.transporter:
			return
		if self.docstatus == 2:
			return

		# Only react to a real change (or a brand-new waybill), so re-saving an
		# old waybill never overwrites a newer Vehicle value.
		previous = None if self.is_new() else self.get_doc_before_save()
		if previous and (previous.get("transporter") or "") == (self.transporter or ""):
			return

		current = frappe.db.get_value("Vehicle", self.vehicle, "custom_transporter")
		if current == self.transporter:
			return

		frappe.db.set_value(
			"Vehicle",
			self.vehicle,
			"custom_transporter",
			self.transporter,
			update_modified=False,
		)

	def _sync_pod_audit_fields(self):
		previous = None if self.is_new() else self.get_doc_before_save()
		was_received = cint(previous.pod_received) if previous else 0
		is_received = cint(self.pod_received)

		if is_received:
			self.pod_skipped_by = None
			self.pod_skipped_on = None
			if not was_received:
				self.pod_received_by = frappe.session.user
				self.pod_received_on = now_datetime()
			return

		self.pod_received_by = None
		self.pod_received_on = None
		if was_received:
			self.pod_skipped_by = frappe.session.user
			self.pod_skipped_on = now_datetime()

	def _validate_container_renames_against_eir(self):
		if self.is_new() or not self.name:
			return
		saved = {
			row.name: (row.container_number or "").strip()
			for row in frappe.get_all(
				"Waybill Container",
				filters={"parent": self.name, "parenttype": "Project Waybill"},
				fields=["name", "container_number"],
			)
		}
		if not saved:
			return
		for row in self.get("containers") or []:
			row_name = (row.name or "").strip()
			if not row_name or row_name not in saved:
				continue
			old = saved[row_name]
			new = (row.container_number or "").strip()
			if not old or not new or old.upper() == new.upper():
				continue
			eirs = frappe.get_all(
				"EIR",
				filters={
					"project_waybill": self.name,
					"container_number": old,
					"docstatus": ["<", 2],
				},
				fields=["name"],
				order_by="creation asc",
			)
			if not eirs:
				continue
			links = ", ".join(get_link_to_form("EIR", eir.name) for eir in eirs)
			frappe.throw(
				_(
					"Cannot change container {0} to {1} because EIR(s) already exist: {2}. "
					"Cancel those EIRs first, or keep the original container number."
				).format(old, new, links),
				title=_("Container Linked to EIR"),
			)

	def on_submit(self):
		if is_container_movement_chargeable_waybill(self):
			self.vehicle = None
			self.driver = None
			self.truck_driver_assign = None
			self.transporter = None
			self.outsource_transport = 0
			self.db_set("vehicle", None, update_modified=False)
			self.db_set("driver", None, update_modified=False)
			self.db_set("truck_driver_assign", None, update_modified=False)
			self.db_set("transporter", None, update_modified=False)
			self.db_set("outsource_transport", 0, update_modified=False)
		elif cint(self.outsource_transport):
			self.truck_driver_assign = None
			self.db_set("truck_driver_assign", None, update_modified=False)
		elif not is_monthly_chargeable_waybill(self):
			assert_allocation_available(self.vehicle, self.driver, exclude_way_bill=self.name)

		if not is_container_movement_chargeable_waybill(self):
			assignment_name = find_active_assignment_for_way_bill(self)
			if assignment_name:
				self.truck_driver_assign = assignment_name
				self.db_set("truck_driver_assign", assignment_name, update_modified=False)
			elif self.driver:
				driver_status = (
					frappe.db.get_value("Driver", self.driver, "custom_fleet_availability")
					or "Available"
				)
				if driver_status != "Available":
					frappe.throw(
						_(
							"Driver {0} is not available. Use a driver from an active Fleet Truck Driver Assign."
						).format(self.driver),
						title=_("Driver Not Available"),
					)

		self._validate_truck_driver_assign()

		if self.get("containers"):
			for row in self.containers:
				frappe.db.set_value(row.doctype, row.name, "is_submitted_record", 1)

		# Update child rows in 'route_details' if not empty
		if self.get("route_details"):
			for row in self.route_details:
				frappe.db.set_value(row.doctype, row.name, "is_submitted_record", 1)
		sync_trip_allocation_for_way_bill(self)
		self.update_booking_status_by_route_completion()
		self.update_sales_order_route_details()
		self.set_non_chargeable_on_damage()

	def on_update(self):
		self._update_vehicle_transporter()
		self._sync_collection_point_to_same_container_waybills()
		self._sync_connected_waybills()
		if getattr(self, "_action", None) == "submit":
			return
		self._sync_trip_allocation_if_needed()
		self.update_booking_status_by_route_completion()

	def after_insert(self):
		self.update_booking_status_by_route_completion()

	def on_update_after_submit(self):
		self._update_vehicle_transporter()
		self._sync_collection_point_to_same_container_waybills()
		self._sync_connected_waybills()
		self._sync_trip_allocation_if_needed()
		self.update_booking_status_by_route_completion()
		self._handle_expense_adjustments_after_submit()

	def on_trash(self):
		self._sync_connected_waybills(removing=True)
		self.update_booking_status_by_route_completion()
		if self.docstatus != 2:  # If deleting while still Draft (0), also unlink
			self.unlink_materials_from_sales_order()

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
		apply_vehicle_status_for_cancel_reason(self.vehicle, reason)
		self.update_booking_status_by_route_completion()
		self.update_sales_order_route_details()
		self.unlink_materials_from_sales_order()
		self._sync_connected_waybills(removing=True)

	def _set_diesel_adjustment_owners(self):
		if not self.meta.has_field("diesel_adjustments"):
			return
		user = frappe.session.user
		for row in self.get("diesel_adjustments") or []:
			if row.meta.has_field("added_by") and not (row.added_by or "").strip():
				row.added_by = user
			if row.meta.has_field("journal_amount"):
				amount = flt(row.amount)
				row.journal_amount = flt(amount * DIESEL_JOURNAL_FACTOR, 2) if amount > 0 else 0

	def _set_diesel_balance_fields(self):
		if not self.meta.has_field("diesel_original"):
			return
		original = flt(self.total_diesel_cost, 2)
		extra = 0.0
		deduction = 0.0
		for row in self.get("diesel_adjustments") or []:
			if _is_deferred_route_diesel_row(row):
				continue
			amount = flt(row.amount)
			if amount <= 0:
				continue
			adjustment_type = (row.adjustment_type or "").strip()
			if adjustment_type == "Deduction":
				deduction += amount
			elif adjustment_type == "Extra":
				extra += amount
		self.diesel_original = original
		self.diesel_extra = flt(extra, 2)
		self.diesel_deduction = flt(deduction, 2)
		self.diesel_final = flt(original + extra - deduction, 2)

	def _validate_diesel_final_not_negative(self):
		if not self.meta.has_field("diesel_final"):
			return
		if flt(self.diesel_final) >= 0:
			return
		frappe.throw(
			_(
				"Diesel Deduction cannot make Diesel Final less than zero. "
				"Original {0} + Extra {1} - Deduction {2} = {3}."
			).format(
				flt(self.diesel_original, 2),
				flt(self.diesel_extra, 2),
				flt(self.diesel_deduction, 2),
				flt(self.diesel_final, 2),
			),
			title=_("Invalid Deduction"),
		)

	def _set_trip_money_adjustment_owners(self):
		if not self.meta.has_field("trip_money_adjustments"):
			return
		user = frappe.session.user
		for row in self.get("trip_money_adjustments") or []:
			if row.meta.has_field("added_by") and not (row.added_by or "").strip():
				row.added_by = user

	def _validate_posted_adjustment_rows_immutable(self):
		if self.flags.get("skip_expense_adjustment"):
			return
		self._assert_locked_child_rows_immutable(
			"diesel_adjustments",
			(
				"adjustment_type",
				"amount",
				"remarks",
				"trip_expense",
				"journal_entry",
				"status",
				"posted_by",
			),
			lambda prev: (prev.status or "").strip() == "Posted" or _is_deferred_route_diesel_row(prev),
			_(
				"Route Diesel and posted diesel adjustments cannot be edited. "
				"Remove the row to cancel the linked expense."
			),
		)
		self._assert_locked_child_rows_immutable(
			"trip_money_adjustments",
			("adjustment_type", "amount", "remarks", "expense_claim", "status", "posted_by"),
			lambda prev: (prev.status or "").strip() == "Posted" or _is_deferred_trip_money_row(prev),
			_(
				"Route Trip and posted trip money adjustments cannot be edited. "
				"Remove the row to cancel the linked expense claim."
			),
		)

	def _assert_locked_child_rows_immutable(self, fieldname, compare_fields, is_locked, message):
		if not self.meta.has_field(fieldname):
			return
		previous = self.get_doc_before_save()
		if not previous:
			return
		prev_by_name = {
			(row.name or "").strip(): row
			for row in (previous.get(fieldname) or [])
			if (row.name or "").strip()
		}
		for row in self.get(fieldname) or []:
			row_name = (row.name or "").strip()
			prev = prev_by_name.get(row_name)
			if not prev or not is_locked(prev):
				continue
			for field in compare_fields:
				if not row.meta.has_field(field):
					continue
				old = prev.get(field)
				new = row.get(field)
				if field in ("amount", "journal_amount"):
					changed = flt(old) != flt(new)
				else:
					changed = (cstr(old) or "").strip() != (cstr(new) or "").strip()
				if changed:
					frappe.throw(message, title=_("Adjustment Locked"))

	def _validate_single_route_adjustment_rows(self):
		if self.meta.has_field("diesel_adjustments"):
			diesel_route_count = sum(
				1 for row in (self.get("diesel_adjustments") or []) if _is_deferred_route_diesel_row(row)
			)
			if diesel_route_count > 1:
				frappe.throw(
					_("Only one Route Diesel row is allowed on Adjustments."),
					title=_("Duplicate Route Diesel"),
				)

		if self.meta.has_field("trip_money_adjustments"):
			trip_route_count = sum(
				1 for row in (self.get("trip_money_adjustments") or []) if _is_deferred_trip_money_row(row)
			)
			if trip_route_count > 1:
				frappe.throw(
					_("Only one Route Trip row is allowed on Trip Money Adjustments."),
					title=_("Duplicate Route Trip"),
				)

	def _validate_extra_deduction_permission(self):
		if self.flags.get("skip_expense_adjustment") or self.flags.get("skip_trip_money_adjustment_sync"):
			return
		if self._extra_deduction_rows_need_permission(
			"diesel_adjustments",
			is_route_row=_is_deferred_route_diesel_row,
		):
			assert_user_can_add_diesel_extra_deduction(self.project, self.status)
		if self._extra_deduction_rows_need_permission(
			"trip_money_adjustments",
			is_route_row=_is_deferred_trip_money_row,
		):
			assert_user_can_add_extra_deduction(self.project)

	def _extra_deduction_rows_need_permission(self, fieldname, *, is_route_row):
		if not self.meta.has_field(fieldname):
			return False

		previous = self.get_doc_before_save()
		prev_by_name = {}
		if previous:
			for row in previous.get(fieldname) or []:
				row_name = (row.name or "").strip()
				if row_name:
					prev_by_name[row_name] = row

		current_names = set()
		for row in self.get(fieldname) or []:
			adjustment_type = (row.adjustment_type or "").strip()
			row_name = (row.name or "").strip()
			if row_name:
				current_names.add(row_name)
			if adjustment_type not in ("Extra", "Deduction"):
				continue
			if is_route_row(row):
				continue
			prev = prev_by_name.get(row_name) if row_name else None
			if not prev:
				return True
			if flt(prev.amount) != flt(row.amount) or (prev.adjustment_type or "") != adjustment_type:
				return True

		for row_name, prev in prev_by_name.items():
			if row_name in current_names:
				continue
			adjustment_type = (prev.adjustment_type or "").strip()
			if adjustment_type not in ("Extra", "Deduction"):
				continue
			if is_route_row(prev):
				continue
			return True
		return False

	def _set_trip_money_balance_fields(self):
		if not self.meta.has_field("trip_money_original"):
			return
		original = flt(self.total_trip_amount, 2)
		extra = 0.0
		deduction = 0.0
		for row in self.get("trip_money_adjustments") or []:
			if _is_deferred_trip_money_row(row):
				continue
			amount = flt(row.amount)
			if amount <= 0:
				continue
			adjustment_type = (row.adjustment_type or "").strip()
			if adjustment_type == "Deduction":
				deduction += amount
			elif adjustment_type == "Extra":
				extra += amount
		self.trip_money_original = original
		self.trip_money_extra = flt(extra, 2)
		self.trip_money_deduction = flt(deduction, 2)
		self.trip_money_final = flt(original + extra - deduction, 2)

	def _sync_trip_money_adjustment_claims(self):
		if self.flags.get("skip_trip_money_adjustment_sync") or self.flags.get("skip_expense_adjustment"):
			return
		if not self.meta.has_field("trip_money_adjustments"):
			return
		if int(self.docstatus or 0) != 1 or cint(self.outsource_transport):
			return
		if not (self.driver or "").strip():
			return

		previous = self.get_doc_before_save()
		prev_by_name = {}
		if previous:
			for row in previous.get("trip_money_adjustments") or []:
				prev_by_name[(row.name or "").strip()] = row

		current_names = set()
		for row in self.get("trip_money_adjustments") or []:
			row_name = (row.name or "").strip()
			if row_name:
				current_names.add(row_name)
			signed = _trip_money_adjustment_signed_amount(row)
			if signed is None:
				continue
			if (row.status or "Draft").strip() == "Posted":
				continue

			claim_name = (row.expense_claim or "").strip()
			remarks = (row.remarks or "").strip()
			if not remarks:
				remarks = _("Extra trip money") if signed > 0 else _("Trip money deduction")
			amount_value = flt(signed)

			if claim_name and frappe.db.exists("Expense Claim", claim_name):
				claim = frappe.get_doc("Expense Claim", claim_name)
				if int(claim.docstatus or 0) == 2:
					row.expense_claim = None
					claim_name = ""
				elif int(claim.docstatus or 0) == 1:
					row.status = "Posted"
					_set_adjustment_posted_by(row)
					continue
				else:
					changed = False
					if flt(claim.total_claimed_amount or claim.grand_total) != amount_value:
						for detail in claim.get("expenses") or []:
							detail.amount = amount_value
							detail.sanctioned_amount = amount_value
						changed = True
					if (claim.remark or "").strip() != remarks:
						claim.remark = remarks
						for detail in claim.get("expenses") or []:
							detail.description = remarks
						changed = True
					if changed:
						claim.flags.ignore_permissions = True
						claim.save(ignore_permissions=True)
					continue

			if claim_name:
				continue

			claim = create_trip_money_adjustment_claim(
				self,
				amount_value,
				remarks,
				submit=False,
			)
			row.expense_claim = claim.name

		for row_name, prev_row in prev_by_name.items():
			if row_name in current_names:
				continue
			claim_name = (prev_row.expense_claim or "").strip()
			if not claim_name:
				continue
			cancel_expense_claim_safely(claim_name, reason=_("Trip money adjustment row removed"))

	def before_cancel(self):
		validate_cancel_reason(self.cancel_reason, self.cancel_reason_detail)

	# ------------------------------------------------------------------
	# Expense handling after submit
	# ------------------------------------------------------------------
	def _handle_expense_adjustments_after_submit(self):
		"""
		Rebuild trip expenses after submit (also after Delivered).

		Diesel      (Fleet Trip Expense) depends on: vehicle, total_diesel_cost
		Trip Money  (Expense Claim)      depends on: driver (employee), vehicle (dimension), total_trip_amount

		- Extra diesel and deductions are posted from the Diesel tab and are left in place.
		- A vehicle or route-diesel change still cancels unpaid route diesel expenses and recreates them.
		- Paid / partly paid expenses are never cancelled: a warning and a comment are added.
		- Switching to Outsource cancels unpaid expenses and creates nothing.
		- Switching back to Internal creates only what the current status calls for
		  (Diesel from Leave, Trip Money from Arrive).
		"""
		if self.flags.get("skip_expense_adjustment"):
			return

		waybill_field = _expense_claim_waybill_field()
		precision = 2
		previous = self.get_doc_before_save()

		def _v(doc, field):
			return (doc.get(field) or "").strip() if doc else ""

		vehicle_changed = bool(previous) and _v(previous, "vehicle") != _v(self, "vehicle")
		driver_changed = bool(previous) and _v(previous, "driver") != _v(self, "driver")
		outsource_changed = bool(previous) and cint(previous.get("outsource_transport")) != cint(
			self.outsource_transport
		)
		fleet_scope_changed = bool(
			previous
			and (
				(previous.get("transporter") or "") != (self.transporter or "")
				or cint(previous.get("is_internal_supplier")) != cint(self.is_internal_supplier)
				or outsource_changed
			)
		)

		# --- Active Diesel expenses ---
		active_fleet_expenses = frappe.get_all(
			"Fleet Trip Expense",
			filters={
				"way_bill": self.name,
				"docstatus": ["<", 2],
				"status": ["!=", "Cancelled"],
				"expense_type": DIESEL_EXPENSE_TYPE,
			},
			fields=["name", "amount", "payment_status", "paid_amount", "payment_entry"],
		)
		adjustment_expenses = set()
		if self.meta.has_field("diesel_adjustments"):
			adjustment_expenses = {
				(row.trip_expense or "").strip()
				for row in (self.get("diesel_adjustments") or [])
				if (row.trip_expense or "").strip()
			}
		if adjustment_expenses:
			active_fleet_expenses = [
				row for row in active_fleet_expenses if row.name not in adjustment_expenses
			]

		# --- Active Trip Money claims ---
		active_claims = []
		if waybill_field and frappe.db.exists("DocType", "Expense Claim"):
			active_claims = frappe.get_all(
				"Expense Claim",
				filters={waybill_field: self.name, "docstatus": ["<", 2]},
				fields=["name", "grand_total", "status", "total_amount_reimbursed"],
			)
		adjustment_claims = set()
		if self.meta.has_field("trip_money_adjustments"):
			adjustment_claims = {
				(row.expense_claim or "").strip()
				for row in (self.get("trip_money_adjustments") or [])
				if (row.expense_claim or "").strip()
			}
		if adjustment_claims:
			active_claims = [row for row in active_claims if row.name not in adjustment_claims]

		paid_fleet = [
			e
			for e in active_fleet_expenses
			if (e.payment_status or "").strip() == "Paid"
			or (flt(e.paid_amount) > 0 and max(flt(e.amount) - flt(e.paid_amount), 0) <= 0)
		]
		paid_claims = [c for c in active_claims if c.status == "Paid" or flt(c.total_amount_reimbursed) > 0]

		# ---- Switched to Outsource: cancel unpaid internal expenses, create nothing ----
		if cint(getattr(self, "outsource_transport", 0)):
			if outsource_changed:
				self._warn_paid_expenses(paid_fleet, paid_claims)
				fleet_names = [e.name for e in active_fleet_expenses if e not in paid_fleet]
				claim_names = [c.name for c in active_claims if c not in paid_claims]
				if fleet_names or claim_names:
					self._safe_cancel_linked_expenses(
						fleet_names,
						claim_names,
						reason=_("Switched to Outsource Transport after submit"),
					)
			return

		# ---- Internal fleet ----
		expenses_allowed = (not self.transporter) or cint(self.is_internal_supplier)
		status = (self.status or "").strip()

		# When switching back to Internal, follow the normal flow: Diesel from Leave, Trip Money from Arrive
		diesel_stage_ok = (not outsource_changed) or status in ("Leave", "Arrive", "Delivered")
		trip_stage_ok = (not outsource_changed) or status in ("Arrive", "Delivered")

		diesel_cost = flt(self.total_diesel_cost, precision)
		trip_amount = flt(self.total_trip_amount, precision)
		existing_diesel = flt(sum(flt(e.amount) for e in active_fleet_expenses), precision)
		existing_trip = flt(sum(flt(c.grand_total) for c in active_claims), precision)

		# Diesel follows the vehicle; Trip Money follows the driver AND the vehicle dimension
		diesel_changed = bool(active_fleet_expenses) and (existing_diesel != diesel_cost or vehicle_changed)
		trip_changed = bool(active_claims) and (
			existing_trip != trip_amount or driver_changed or vehicle_changed
		)

		create_diesel_fresh = (
			fleet_scope_changed
			and expenses_allowed
			and diesel_stage_ok
			and not active_fleet_expenses
			and diesel_cost > 0
		)
		create_trip_fresh = (
			fleet_scope_changed
			and expenses_allowed
			and trip_stage_ok
			and not active_claims
			and trip_amount > 0
		)

		if not (diesel_changed or trip_changed or create_diesel_fresh or create_trip_fresh):
			return

		# Paid expenses are never auto-cancelled or duplicated
		diesel_blocked = diesel_changed and bool(paid_fleet)
		trip_blocked = trip_changed and bool(paid_claims)
		if diesel_blocked or trip_blocked:
			self._warn_paid_expenses(
				paid_fleet if diesel_blocked else [],
				paid_claims if trip_blocked else [],
			)

		rebuild_diesel = diesel_changed and not diesel_blocked
		rebuild_trip = trip_changed and not trip_blocked

		reason = (
			_("Vehicle / driver changed after submit")
			if (vehicle_changed or driver_changed)
			else _("Revised route totals after submit")
		)

		fleet_names = [e.name for e in active_fleet_expenses] if rebuild_diesel else []
		claim_names = [c.name for c in active_claims] if rebuild_trip else []

		fleet_cancel_failed = claims_cancel_failed = False
		if fleet_names or claim_names:
			fleet_cancel_failed, claims_cancel_failed = self._safe_cancel_linked_expenses(
				fleet_names, claim_names, reason=reason
			)

		# Diesel needs a vehicle, Trip Money needs a driver (Employee) - otherwise posting would fail
		missing = []
		if (rebuild_diesel or create_diesel_fresh) and not self.vehicle:
			missing.append(_("Vehicle (Diesel)"))
		if (rebuild_trip or create_trip_fresh) and not self.driver:
			missing.append(_("Driver (Trip Money)"))
		if missing:
			frappe.msgprint(
				_("Expenses were not recreated because these are empty: {0}").format(", ".join(missing)),
				alert=True,
				indicator="orange",
			)

		self._safe_create_expenses_from_totals(
			skip_diesel=not (rebuild_diesel or create_diesel_fresh)
			or fleet_cancel_failed
			or not self.vehicle,
			skip_claim=not (rebuild_trip or create_trip_fresh) or claims_cancel_failed or not self.driver,
			reason=reason,
		)

	def _warn_paid_expenses(self, paid_fleet, paid_claims):
		"""Paid expenses are left as they are; tell the user and leave a trail on the waybill."""
		names = [e.name for e in paid_fleet] + [c.name for c in paid_claims]
		if not names:
			return
		frappe.msgprint(
			_(
				"These expenses are already paid and were not changed: {0}. "
				"Please adjust them manually in Accounts."
			).format(", ".join(names)),
			alert=True,
			indicator="orange",
		)
		self.add_comment(
			"Info",
			_("Vehicle / driver / outsource changed after submit. Paid expenses left untouched: {0}").format(
				", ".join(names)
			),
		)

	def _safe_cancel_linked_expenses(
		self, fleet_expenses, claims, reason="Revised route totals after submit"
	):
		"""
		Cancels records with DB savepoints and appends the cancellation reason
		to original remarks.
		"""
		fleet_failed = False
		claim_failed = False

		# Cancel Fleet Trip Expenses and their Journal Entries
		for exp_name in fleet_expenses:
			safe_name = frappe.scrub(f"cancel_fleet_{exp_name}")
			frappe.db.savepoint(safe_name)
			try:
				cancel_fleet_trip_expense_with_journal(exp_name, reason=reason)
			except Exception as e:
				frappe.db.rollback(save_point=safe_name)
				fleet_failed = True
				frappe.log_error(
					title=f"Failed to cancel Fleet Trip Expense {exp_name}",
					message=frappe.get_traceback(),
				)
				frappe.msgprint(
					_(
						"Cannot cancel Fleet Trip Expense <b>{0}</b>: {1}. "
						"Skipped auto-creating new diesel expense."
					).format(exp_name, str(e)),
					alert=True,
					indicator="red",
				)

		# Cancel Expense Claims
		for claim_name in claims:
			safe_name = frappe.scrub(f"cancel_claim_{claim_name}")
			frappe.db.savepoint(safe_name)
			try:
				cancel_expense_claim_safely(claim_name, reason=reason)
			except Exception as e:
				frappe.db.rollback(save_point=safe_name)
				claim_failed = True
				frappe.log_error(
					title=f"Failed to cancel Expense Claim {claim_name}",
					message=frappe.get_traceback(),
				)
				frappe.msgprint(
					_(
						"Cannot cancel Expense Claim <b>{0}</b>: {1}. "
						"Skipped auto-creating new trip allowance claim."
					).format(claim_name, str(e)),
					alert=True,
					indicator="red",
				)

		return fleet_failed, claim_failed

	def _safe_create_expenses_from_totals(
		self, skip_diesel: bool = False, skip_claim: bool = False, reason: str | None = None
	):
		"""
		Generates new expenses combining original remark (driver/vehicle)
		with the auto-creation reason.
		"""
		diesel_cost = flt(self.total_diesel_cost)
		trip_amount = flt(self.total_trip_amount)
		created_docs = []

		# Build combined remark: original driver/vehicle details + creation reason
		orig_remark = _get_way_bill_expense_remark(self)
		creation_reason = reason or _("Auto-created due to revised route totals after submit")
		full_remark = f"{orig_remark} | {creation_reason}" if orig_remark else creation_reason

		# 1. Diesel Expense
		if diesel_cost > 0 and not skip_diesel:
			sp_diesel = "sp_create_diesel"
			frappe.db.savepoint(sp_diesel)
			try:
				draft = create_diesel_trip_expense_draft(
					self,
					diesel_cost,
					remarks=full_remark,
					ignore_diesel_cap=True,
				)
				created_docs.append(draft.name)
			except Exception as e:
				frappe.db.rollback(save_point=sp_diesel)
				frappe.log_error(
					title="Failed to auto-create Diesel Expense",
					message=frappe.get_traceback(),
				)
				frappe.msgprint(
					_("Failed to create revised Diesel Expense: {0}").format(str(e)),
					alert=True,
					indicator="red",
				)

		# 2. Trip Allowance / Trip Money Claim
		if trip_amount > 0 and not skip_claim:
			sp_claim = "sp_create_claim"
			frappe.db.savepoint(sp_claim)
			try:
				res = create_trip_expense_from_way_bill(
					way_bill_name=self.name,
					amount=trip_amount,
					expense_type=TRIP_MONEY_EXPENSE_TYPE,
					remarks=full_remark,
				)
				created_docs.append(res.get("name"))
			except Exception as e:
				frappe.db.rollback(save_point=sp_claim)
				frappe.log_error(
					title="Failed to auto-create Trip Money Expense Claim",
					message=frappe.get_traceback(),
				)
				frappe.msgprint(
					_("Failed to create revised Trip Money Expense Claim: {0}").format(str(e)),
					alert=True,
					indicator="red",
				)

		if created_docs:
			frappe.msgprint(
				_("Recreated trip expenses based on revised route totals: {0}").format(
					", ".join(created_docs)
				),
				alert=True,
				indicator="green",
			)

	# ------------------------------------------------------------------
	# Totals / scope / validation helpers
	# ------------------------------------------------------------------
	def _calculate_and_set_trip_totals(self):
		"""Calculates total_trip_km, total_diesel_cost, total_trip_amount, and legs from child tables."""
		if self.transporter and not self.is_internal_supplier:
			self.total_diesel_cost = 0
			self.total_trip_amount = 0
			self.legs = 0
			if self.meta.has_field("custom_total_trip_km"):
				self.custom_total_trip_km = 0
			if self.meta.has_field("custom_total_diesel_cost"):
				self.custom_total_diesel_cost = 0
			if self.meta.has_field("custom_total_trip_amount"):
				self.custom_total_trip_amount = 0
			if self.meta.has_field("custom_legs"):
				self.custom_legs = 0
			return

		routes = self.get("route_details") or []
		branch_routes = (self.get("route_branch_details") or []) if self.allow_branch_deliveries else []

		total_km = sum(flt(r.get("km")) for r in routes) + sum(flt(r.get("km")) for r in branch_routes)
		total_diesel = sum(flt(r.get("diesel_amount")) for r in routes) + sum(
			flt(r.get("diesel_amount")) for r in branch_routes
		)
		total_trip = sum(flt(r.get("trip_amount")) for r in routes) + sum(
			flt(r.get("trip_amount")) for r in branch_routes
		)
		legs_count = len(routes)

		self.total_trip_km = cint(total_km)
		self.total_diesel_cost = round(flt(total_diesel), 2)
		self.total_trip_amount = round(flt(total_trip), 2)
		self.legs = legs_count

		if self.meta.has_field("custom_total_trip_km"):
			self.custom_total_trip_km = cint(total_km)
		if self.meta.has_field("custom_total_diesel_cost"):
			self.custom_total_diesel_cost = round(flt(total_diesel), 2)
		if self.meta.has_field("custom_total_trip_amount"):
			self.custom_total_trip_amount = round(flt(total_trip), 2)
		if self.meta.has_field("custom_legs"):
			self.custom_legs = legs_count

		if routes:
			self.loading_location = routes[0].get("loading") or ""
			self.delivery_location = routes[-1].get("off_loading") or ""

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
		if cint(self.outsource_transport):
			if self.project:
				project_customer, project_company = frappe.db.get_value(
					"Project", self.project, ["customer", "company"]
				) or (None, None)
				if project_customer:
					self.customer = project_customer
				if project_company and not self.company:
					self.company = project_company
			return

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
			# Keep project empty for Customer-only Way Bills
			self.project = None
			if scope.get("company"):
				self.company = scope["company"]

	def _round_trip_totals(self):
		diesel_field = self.meta.get_field("total_diesel_cost")
		diesel_precision = cint(diesel_field.precision) if diesel_field and diesel_field.precision else 2
		self.total_diesel_cost = round(flt(self.total_diesel_cost), diesel_precision)

		if self.company:
			self.total_trip_amount = round_company_currency_amount(self.total_trip_amount, self.company)
		else:
			trip_field = self.meta.get_field("total_trip_amount")
			trip_precision = cint(trip_field.precision) if trip_field and trip_field.precision else 2
			self.total_trip_amount = round(flt(self.total_trip_amount), trip_precision)

		for row in self.route_details or []:
			row.diesel_amount = round(flt(row.diesel_amount), diesel_precision)

		for row in self.route_branch_details or []:
			row.diesel_amount = round(flt(row.diesel_amount), diesel_precision)

	def _sync_route_billing_amounts(self):
		if not self.project:
			return

		route_meta = frappe.get_meta("Route Details")
		has_revenue = route_meta.has_field("revenue")
		has_lolo = route_meta.has_field("lolo")
		if not has_revenue and not has_lolo:
			return

		for row in self.route_details or []:
			transport_route = (row.route_master or "").strip()
			if not transport_route:
				if has_revenue:
					row.revenue = 0
				if has_lolo:
					row.lolo = 0
				continue

			amounts = get_project_route_billing_amounts(
				self.project,
				transport_route,
				self.operation_type,
				(row.activity or "").strip(),
			)
			if has_revenue:
				row.revenue = amounts["revenue"]
			if has_lolo:
				row.lolo = amounts["lolo"]

	def _sync_allow_branch_deliveries(self):
		if not self.project:
			self.allow_branch_deliveries = 0
			return

		self.allow_branch_deliveries = cint(
			frappe.db.get_value("Project", self.project, "custom_allow_branch_deliveries")
		)

	def _sync_waybill_type_from_project(self):
		"""If the waybill type is empty, take it from Project.custom_waybill_type."""
		if (self.get("waybill_type") or "").strip():
			return
		if not self.project:
			return
		if not frappe.get_meta("Project").has_field("custom_waybill_type"):
			return

		waybill_type = frappe.db.get_value("Project", self.project, "custom_waybill_type")
		if waybill_type:
			self.waybill_type = waybill_type

	def _apply_invoicing_status_from_waybill_type(self):
		"""
		Non-chargeable waybill type -> invoicing status Non-chargeable
		Chargeable waybill type     -> invoicing status Uninvoiced
		Returns True when the waybill type decided the status.
		"""
		waybill_type = (self.get("waybill_type") or "").strip()
		if waybill_type == "Non-chargeable":
			self.invoicing_status = "Non-chargeable"
			return True
		if waybill_type == "Chargeable":
			self.invoicing_status = "Uninvoiced"
			return True
		return False

	def _sync_invoicing_status_from_project(self):
		if (self.invoicing_status or "") == "Invoiced":
			return

		# Waybill Type decides first
		if self._apply_invoicing_status_from_waybill_type():
			return

		# Fallback: Project chargeable flag (used only when Waybill Type is empty)
		if not self.project:
			return
		if not frappe.get_meta("Project").has_field("custom_is_chargeable"):
			return

		is_chargeable = cint(frappe.db.get_value("Project", self.project, "custom_is_chargeable"))
		if not is_chargeable:
			self.invoicing_status = "Non-chargeable"
		elif (self.invoicing_status or "") == "Non-chargeable":
			self.invoicing_status = "Uninvoiced"

	def _sync_invoicing_status_after_waybill_type_change(self):
		"""After submit: only react when the Waybill Type itself was changed."""
		previous = self.get_doc_before_save()
		if not previous:
			return
		if (previous.get("waybill_type") or "") == (self.get("waybill_type") or ""):
			return
		if (self.invoicing_status or "") == "Invoiced":
			return
		self._apply_invoicing_status_from_waybill_type()

	def _clear_branch_deliveries_if_disabled(self):
		if self.allow_branch_deliveries:
			return

		if self.route_branch_details:
			self.route_branch_details = []

	def _validate_containers(self):
		if is_container_movement_chargeable_waybill(self):
			return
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
				_("Number of containers ({0}) cannot exceed Container Qty ({1}).").format(len(rows), qty),
				title=_("Container Limit"),
			)

	def _validate_row_limits(self):
		limits = get_row_limits()
		container_limits = limits["container_limits"]
		max_routes = limits["route_max_rows"]

		# ---- Containers ----
		rows = [] if is_container_movement_chargeable_waybill(self) else (self.get("containers") or [])
		if rows and container_limits:
			types = {(r.get("container_type") or "20DC").strip().upper() for r in rows}
			applicable = {t: container_limits[t] for t in types if t in container_limits}
			if applicable:
				strictest_type = min(applicable, key=applicable.get)
				allowed = applicable[strictest_type]
				if len(rows) > allowed:
					frappe.throw(
						_(
							"Containers: only {0} row(s) allowed when container type {1} is used "
							"(Fleeto Settings). Found {2} rows."
						).format(allowed, strictest_type, len(rows)),
						title=_("Container Row Limit"),
					)

		# ---- Route Details ----
		route_rows = self.get("route_details") or []
		if max_routes > 0 and len(route_rows) > max_routes:
			frappe.throw(
				_("Route Details: maximum {0} row(s) allowed (Fleeto Settings). Found {1} rows.").format(
					max_routes, len(route_rows)
				),
				title=_("Route Details Row Limit"),
			)

	def _validate_truck_driver_assign(self):
		if cint(self.outsource_transport) or not self.truck_driver_assign:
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
		if is_container_movement_chargeable_waybill(self):
			return
		booking_no = self.get("booking_number")
		routes = self.get("route_details") or []
		containers = [
			(c.get("container_number") or "").strip().upper()
			for c in (self.get("containers") or [])
			if (c.get("container_number") or "").strip()
		]
		materials = [
			(m.get("unique_name") or m.get("name") or "").strip()
			for m in (self.get("material_details") or [])
			if (m.get("unique_name") or m.get("name") or "").strip()
		]

		if not booking_no or not routes:
			return

		def get_route_key(doc_or_dict):
			return (
				(doc_or_dict.get("route_master") or "").strip().upper(),
				(doc_or_dict.get("activity") or "").strip().upper(),
				(doc_or_dict.get("loading") or "").strip().upper(),
				(doc_or_dict.get("off_loading") or "").strip().upper(),
			)

		# 1. Check duplicates within the current document itself
		seen_in_current = set()
		for row in routes:
			r_key = get_route_key(row)
			if r_key in seen_in_current:
				frappe.throw(
					_(
						"Row #{0}: Route <b>{1}</b> with Activity <b>{2}</b> is listed multiple times in this Waybill."
					).format(
						row.idx,
						row.get("route_name") or row.get("route_master"),
						row.get("activity"),
					),
					title=_("Duplicate Route Activity"),
				)
			seen_in_current.add(r_key)

		# Chargeable waybills are billing docs; they must not collide with operational trip waybills.
		self_is_chargeable = (self.get("waybill_type") or "").strip() == "Chargeable"
		filters = {
			"booking_number": booking_no,
			"docstatus": ["!=", 2],
		}
		if self.name and not self.name.startswith("new-"):
			filters["name"] = ["!=", self.name]

		existing_waybills = []
		for row in frappe.get_all(
			"Project Waybill",
			filters=filters,
			fields=["name", "waybill_type"],
		):
			row_is_chargeable = (row.get("waybill_type") or "").strip() == "Chargeable"
			if row_is_chargeable == self_is_chargeable:
				existing_waybills.append(row.name)
		if not existing_waybills:
			return

		child_route_doctype = self.meta.get_field("route_details").options or "Route Details"
		existing_routes = frappe.get_all(
			child_route_doctype,
			filters={
				"parent": ["in", existing_waybills],
				"parenttype": "Project Waybill",
			},
			fields=["parent", "route_master", "activity", "loading", "off_loading"],
		)

		if not existing_routes:
			return

		# Fetch existing containers and materials for completed booking records
		child_container_doctype = self.meta.get_field("containers").options or "Waybill Container"
		existing_container_records = frappe.get_all(
			child_container_doctype,
			filters={
				"parent": ["in", existing_waybills],
				"parenttype": "Project Waybill",
			},
			fields=["parent", "container_number"],
		)

		child_material_doctype = self.meta.get_field("material_details").options or "Waybill Material Details"
		existing_material_records = frappe.get_all(
			child_material_doctype,
			filters={
				"parent": ["in", existing_waybills],
				"parenttype": "Project Waybill",
			},
			fields=["parent", "unique_name", "material", "customer_name"],
		)

		wb_containers_map = {}
		for c in existing_container_records:
			parent = c.get("parent")
			c_no = (c.get("container_number") or "").strip().upper()
			if c_no:
				wb_containers_map.setdefault(parent, set()).add(c_no)

		wb_materials_map = {}
		for m in existing_material_records:
			parent = m.get("parent")
			u_name = (m.get("unique_name") or "").strip()
			if not u_name:
				mat = (m.get("material") or "").strip().upper()
				cust = (m.get("customer_name") or "").strip().upper()
				u_name = f"{mat}::{cust}"
			if u_name:
				wb_materials_map.setdefault(parent, set()).add(u_name)

		existing_container_combos = {}
		existing_material_combos = {}
		existing_plain_route_combos = {}

		for ex in existing_routes:
			parent = ex.get("parent")
			r_key = get_route_key(ex)
			wb_c_set = wb_containers_map.get(parent, set())
			wb_m_set = wb_materials_map.get(parent, set())

			if wb_c_set:
				for c_no in wb_c_set:
					existing_container_combos[(r_key, c_no)] = parent
			elif wb_m_set:
				for u_name in wb_m_set:
					existing_material_combos[(r_key, u_name)] = parent
			else:
				existing_plain_route_combos[r_key] = parent

		# 2. Validate current document against prior waybills
		is_container_mode = bool(containers)
		is_material_mode = bool(materials) and not is_container_mode

		for row in routes:
			current_r_key = get_route_key(row)
			r_label = row.get("route_name") or row.get("route_master")

			if is_container_mode:
				for c_no in containers:
					if (current_r_key, c_no) in existing_container_combos:
						ex_waybill = existing_container_combos[(current_r_key, c_no)]
						frappe.throw(
							_(
								"Row #{0}: Route <b>{1}</b> with Activity <b>{2}</b> for Container <b>{3}</b> "
								"has already been processed in Waybill <a href='/app/project-waybill/{4}' target='_blank'><b>{4}</b></a>."
							).format(
								row.idx,
								r_label,
								row.get("activity"),
								c_no,
								ex_waybill,
							),
							title=_("Duplicate Route Activity"),
						)

			elif is_material_mode:
				for u_name in materials:
					if (current_r_key, u_name) in existing_material_combos:
						ex_waybill = existing_material_combos[(current_r_key, u_name)]
						frappe.throw(
							_(
								"Row #{0}: Route <b>{1}</b> with Activity <b>{2}</b> for Material Line <b>{3}</b> "
								"has already been processed in Waybill <a href='/app/project-waybill/{4}' target='_blank'><b>{4}</b></a>."
							).format(
								row.idx,
								r_label,
								row.get("activity"),
								u_name,
								ex_waybill,
							),
							title=_("Duplicate Route Activity"),
						)

			else:
				# Flat route-only mode (no containers and no materials)
				if current_r_key in existing_plain_route_combos:
					ex_waybill = existing_plain_route_combos[current_r_key]
					frappe.throw(
						_(
							"Row #{0}: Route <b>{1}</b> with Activity <b>{2}</b> "
							"has already been processed in Waybill <a href='/app/project-waybill/{3}' target='_blank'><b>{3}</b></a>."
						).format(
							row.idx,
							r_label,
							row.get("activity"),
							ex_waybill,
						),
						title=_("Duplicate Route Activity"),
					)

	def update_booking_status_by_route_completion(self):
		if (self.get("waybill_type") or "").strip() == "Chargeable":
			return
		so_name = self.get("booking_number")
		if not so_name:
			return

		so_doctype = self.meta.get_field("booking_number").options or "Sales Order"
		if not frappe.db.exists(so_doctype, so_name):
			return

		child_doctype = self.meta.get_field("route_details").options or "Route Detail"
		so_doc = frappe.get_doc(so_doctype, so_name)
		total_routes = len(so_doc.get("custom_route_details") or [])

		active_waybills = frappe.get_all(
			"Project Waybill", filters={"booking_number": so_name, "docstatus": ["!=", 2]}, pluck="name"
		)

		if getattr(self, "flags", {}).get("in_delete") or self.docstatus == 2:
			if self.name in active_waybills:
				active_waybills.remove(self.name)
		else:
			if self.name and self.name not in active_waybills:
				active_waybills.append(self.name)

		delivered_waybills = frappe.get_all(
			"Project Waybill",
			filters={"booking_number": so_name, "status": "Delivered", "docstatus": ["!=", 2]},
			pluck="name",
		)

		current_status = getattr(self, "status", None)
		is_active = not getattr(self, "flags", {}).get("in_delete") and self.docstatus != 2

		if is_active and current_status == "Delivered":
			if self.name and self.name not in delivered_waybills:
				delivered_waybills.append(self.name)
		else:
			if self.name in delivered_waybills:
				delivered_waybills.remove(self.name)

		completed_routes_count = 0
		if delivered_waybills:
			completed_routes_count = frappe.db.count(
				child_doctype, filters={"parent": ["in", delivered_waybills], "parenttype": "Project Waybill"}
			)

		if total_routes > 0 and completed_routes_count >= total_routes:
			new_status = "Delivered"
		elif len(active_waybills) > 0:
			new_status = "Work In Progress"
		else:
			new_status = "Pending"

		frappe.db.set_value(
			so_doctype,
			so_name,
			{
				"custom_total_routes": total_routes,
				"custom_completed_routes": completed_routes_count,
				"custom_document_status": new_status,
			},
			update_modified=True,
		)

	def update_sales_order_route_details(self):
		if (self.get("waybill_type") or "").strip() == "Chargeable":
			return
		booking_no = self.get("booking_number")
		if not booking_no:
			return

		if not frappe.db.exists("Sales Order", booking_no):
			return

		so = frappe.get_doc("Sales Order", booking_no)
		so_containers = so.get("custom_containers") or []
		so_container_numbers = [
			(c.get("container_no") or c.get("container_number") or "").strip().upper()
			for c in so_containers
			if (c.get("container_no") or c.get("container_number") or "").strip()
		]
		target_container_qty = cint(
			so.get("custom_container_qty") or so.get("container_qty") or len(so_container_numbers) or 1
		)

		active_pwbs = frappe.get_all(
			"Project Waybill",
			filters={
				"booking_number": booking_no,
				"docstatus": ["!=", 2],
			},
			pluck="name",
		)

		route_completed_containers = {}
		route_processed_count = {}

		if active_pwbs:
			child_route_doctype = self.meta.get_field("route_details").options or "Route Details"
			pwb_routes = frappe.get_all(
				child_route_doctype,
				filters={"parent": ["in", active_pwbs], "parenttype": "Project Waybill"},
				fields=["parent", "route_master", "activity"],
			)

			child_container_doctype = self.meta.get_field("containers").options or "Waybill Container"
			pwb_containers = frappe.get_all(
				child_container_doctype,
				filters={"parent": ["in", active_pwbs], "parenttype": "Project Waybill"},
				fields=["parent", "container_number"],
			)

			pwb_to_containers = {}
			for c in pwb_containers:
				c_no = (c.get("container_number") or "").strip().upper()
				if c_no:
					pwb_to_containers.setdefault(c.parent, set()).add(c_no)

			for r in pwb_routes:
				r_key = (
					(r.get("route_master") or "").strip().upper(),
					(r.get("activity") or "").strip().upper(),
				)
				route_processed_count[r_key] = route_processed_count.get(r_key, 0) + 1

				assigned_containers = pwb_to_containers.get(r.parent, set())
				if r_key not in route_completed_containers:
					route_completed_containers[r_key] = set()
				for c_no in assigned_containers:
					route_completed_containers[r_key].add(c_no)

		child_table_field = "custom_route_details" if hasattr(so, "custom_route_details") else "route_details"
		so_routes = so.get(child_table_field) or []

		for row in so_routes:
			r_key = (
				(row.get("project_route") or row.get("route_master") or "").strip().upper(),
				(row.get("activity") or "").strip().upper(),
			)

			if so_container_numbers:
				completed_set = route_completed_containers.get(r_key, set())
				all_done = all(c in completed_set for c in so_container_numbers)
			else:
				times_done = route_processed_count.get(r_key, 0)
				all_done = times_done >= target_container_qty

			new_status = 1 if all_done else 0
			child_doctype = row.doctype or "Booking Route Details"
			frappe.db.set_value(child_doctype, row.name, "is_waybill", new_status, update_modified=False)

		frappe.db.commit()

	def apply_auto_route_container_filter(self):
		if not self.booking_number:
			return

		routes = self.get("route_details") or []
		containers = self.get("containers") or []

		auto_filter_containers = len(routes) == 1 and len(containers) > 1
		auto_filter_routes = len(containers) == 1 and len(routes) > 1

		if not (auto_filter_containers or auto_filter_routes):
			return

		completed_pairs = self._get_completed_booking_combos()

		if auto_filter_containers:
			single_route = routes[0]
			r_key = self._get_normalized_route_key(single_route)

			valid_containers = []
			for c in containers:
				c_no = (c.get("container_number") or "").strip().upper()
				if (r_key, c_no) not in completed_pairs:
					valid_containers.append(c)

			if not valid_containers:
				frappe.throw(
					_(
						"All containers in this booking have already been processed for Route {0} ({1})."
					).format(
						single_route.get("route_name") or single_route.get("route_master"),
						single_route.get("activity"),
					),
					title=_("All Containers Processed"),
				)

			if len(valid_containers) != len(containers):
				self.set("containers", valid_containers)
				self.container_qty = len(valid_containers)

		elif auto_filter_routes:
			single_container = containers[0]
			c_no = (single_container.get("container_number") or "").strip().upper()

			valid_routes = []
			for r in routes:
				r_key = self._get_normalized_route_key(r)
				if (r_key, c_no) not in completed_pairs:
					valid_routes.append(r)

			if not valid_routes:
				frappe.throw(
					_("All routes in this booking have already been processed for Container {0}.").format(
						single_container.get("container_number")
					),
					title=_("All Routes Processed"),
				)

			if len(valid_routes) != len(routes):
				self.set("route_details", valid_routes)

	def _get_completed_booking_combos(self):
		completed_combos = set()
		filters = {
			"booking_number": self.booking_number,
			"docstatus": ["!=", 2],
		}
		if self.name:
			filters["name"] = ["!=", self.name]

		self_is_chargeable = (self.get("waybill_type") or "").strip() == "Chargeable"
		existing_pwbs = []
		for row in frappe.get_all(
			"Project Waybill",
			filters=filters,
			fields=["name", "waybill_type"],
		):
			row_is_chargeable = (row.get("waybill_type") or "").strip() == "Chargeable"
			if row_is_chargeable == self_is_chargeable:
				existing_pwbs.append(row.name)
		if not existing_pwbs:
			return completed_combos

		child_route_doctype = self.meta.get_field("route_details").options or "Route Details"
		existing_routes = frappe.get_all(
			child_route_doctype,
			filters={"parent": ["in", existing_pwbs], "parenttype": "Project Waybill"},
			fields=["parent", "route_master", "activity", "loading", "off_loading"],
		)

		child_container_doctype = self.meta.get_field("containers").options or "Waybill Container"
		existing_containers = frappe.get_all(
			child_container_doctype,
			filters={"parent": ["in", existing_pwbs], "parenttype": "Project Waybill"},
			fields=["parent", "container_number"],
		)

		wb_containers_map = {}
		for c in existing_containers:
			c_no = (c.get("container_number") or "").strip().upper()
			if c_no:
				wb_containers_map.setdefault(c.get("parent"), set()).add(c_no)

		for r in existing_routes:
			r_key = self._get_normalized_route_key(r)
			wb_c_set = wb_containers_map.get(r.get("parent"), set())
			if wb_c_set:
				for c_no in wb_c_set:
					completed_combos.add((r_key, c_no))
			else:
				completed_combos.add((r_key, None))

		return completed_combos

	@staticmethod
	def _get_normalized_route_key(doc_or_dict):
		return (
			(doc_or_dict.get("route_master") or "").strip().upper(),
			(doc_or_dict.get("activity") or "").strip().upper(),
			(doc_or_dict.get("loading") or "").strip().upper(),
			(doc_or_dict.get("off_loading") or "").strip().upper(),
		)

	def sync_containers_to_sales_order(self):
		"""
		Syncs container number / weight / seal from Project Waybill back to
		Sales Order's custom_containers.
		- New container numbers fill an empty SO slot (matched by type, then weight).
		- Containers already on the SO get their seal updated if it changed.
		"""
		if is_container_movement_chargeable_waybill(self):
			return
		if not self.booking_number:
			return

		so = frappe.get_doc("Sales Order", self.booking_number)
		so_containers = so.get("custom_containers") or []
		if not so_containers:
			return

		def _no(c):
			return (c.get("container_no") or c.get("container_number") or "").strip()

		updated = False

		for wb_c in self.get("containers") or []:
			wb_c_no = (wb_c.get("container_number") or "").strip().upper()
			if not wb_c_no:
				continue

			wb_seal = (wb_c.get("container_seal") or "").strip()

			# Container already on the SO: only update the seal
			existing_row = next((c for c in so_containers if _no(c).upper() == wb_c_no), None)
			if existing_row:
				if wb_seal and (existing_row.get("container_seal") or "").strip() != wb_seal:
					existing_row.container_seal = wb_seal
					updated = True
				continue

			wb_type = (wb_c.get("container_type") or "20DC").strip()
			wb_weight = flt(wb_c.get("container_weight") or 0)

			# 1. Exact type + weight match on an empty slot
			target_row = None
			for c in so_containers:
				c_type = (c.get("container_type") or "20DC").strip()
				c_weight = flt(c.get("container_weight") or 0)
				if not _no(c) and c_type == wb_type and (wb_weight == 0 or c_weight == wb_weight):
					target_row = c
					break

			# 2. Fallback: type only
			if not target_row:
				for c in so_containers:
					if not _no(c) and (c.get("container_type") or "20DC").strip() == wb_type:
						target_row = c
						break

			# 3. Fallback: any empty slot
			if not target_row:
				target_row = next((c for c in so_containers if not _no(c)), None)

			if target_row:
				if hasattr(target_row, "container_no"):
					target_row.container_no = wb_c_no
				else:
					target_row.container_number = wb_c_no

				if wb_weight:
					target_row.container_weight = wb_weight
				if wb_seal:
					target_row.container_seal = wb_seal

				updated = True

		if updated:
			# Sales Orders are often already submitted (docstatus 1)
			if so.docstatus == 1:
				so.flags.ignore_validate_update_after_submit = True
			so.save(ignore_permissions=True)

	def set_non_chargeable_on_damage(self):
		route_details = self.get("route_details") or []
		has_damage = any((row.get("activity") or "").strip().startswith("Damage") for row in route_details)
		if has_damage:
			self.db_set("invoicing_status", "Non-chargeable")

	def calculate_weight_and_truck_qty(self):
		rows = self.get("material_details") or []
		self.weight = sum(row.qty or 0.0 for row in rows)
		self.truck_qty = len(rows)

	def sync_materials_to_sales_order(self):
		"""
		Syncs material_in and material_out check statuses from Project Waybill
		back to Sales Order's material child table (Booking Material Details).
		Matches rows primarily by unique_name, then by (material + customer_name).
		"""
		if not self.booking_number:
			return

		so = frappe.get_doc("Sales Order", self.booking_number)

		# Replace 'custom_material_details' with the exact fieldname on your Sales Order
		so_materials = so.get("custom_material_details") or so.get("material_details") or []
		if not so_materials:
			return

		updated = False

		for wb_m in self.get("material_details") or []:
			wb_in = cint(wb_m.get("material_in"))
			wb_out = cint(wb_m.get("material_out"))

			# Only sync if at least one check is marked
			if not wb_in and not wb_out:
				continue

			wb_unique = (wb_m.get("unique_name") or "").strip()
			wb_material = (wb_m.get("material") or "").strip().upper()
			wb_customer = (wb_m.get("customer_name") or "").strip().upper()

			target_row = None

			# 1. Match by unique_name if available
			if wb_unique:
				for sm in so_materials:
					if (sm.get("unique_name") or "").strip() == wb_unique:
						target_row = sm
						break

			# 2. Fallback: Match by material and customer_name
			if not target_row and wb_material:
				for sm in so_materials:
					sm_material = (sm.get("material") or "").strip().upper()
					sm_customer = (sm.get("customer_name") or "").strip().upper()
					if sm_material == wb_material and (not wb_customer or sm_customer == wb_customer):
						target_row = sm
						break

			# 3. Apply the checked states (preserves existing 1s with OR assignment)
			if target_row:
				change = False
				if wb_in and not cint(target_row.get("material_in")):
					target_row.material_in = 1
					change = True
				if wb_out and not cint(target_row.get("material_out")):
					target_row.material_out = 1
					change = True

				if change:
					updated = True

		if updated:
			if so.docstatus == 1:
				so.flags.ignore_validate_update_after_submit = True
				so.save(ignore_permissions=True)
			else:
				so.save(ignore_permissions=True)

	def unlink_materials_from_sales_order(self):
		"""
		Unlinks/resets material_in and material_out on the associated Sales Order
		child table rows when this waybill is cancelled or deleted.
		Safely checks if other active Project Waybills still maintain the flag.
		"""
		if not self.booking_number:
			return

		so = frappe.get_doc("Sales Order", self.booking_number)
		so_materials = (
			so.get("custom_material_details")
			or so.get("material_details")
			or so.get("booking_material_details")
			or []
		)
		if not so_materials:
			return

		# 1. Fetch other active waybills for this booking (excluding this waybill and cancelled docs)
		sibling_wb_names = frappe.get_all(
			"Project Waybill",
			filters={
				"booking_number": self.booking_number,
				"name": ["!=", self.name],
				"docstatus": ["!=", 2],
			},
			pluck="name",
		)

		# 2. Map existing active flags from other sibling waybills
		other_in_keys = set()
		other_out_keys = set()

		if sibling_wb_names:
			sibling_materials = frappe.get_all(
				"Waybill Material Details",
				filters={"parent": ["in", sibling_wb_names], "parenttype": "Project Waybill"},
				fields=["unique_name", "material", "customer_name", "material_in", "material_out"],
			)

			for sm in sibling_materials:
				key = (sm.get("unique_name") or "").strip()
				if not key:
					mat = (sm.get("material") or "").strip().upper()
					cust = (sm.get("customer_name") or "").strip().upper()
					key = f"{mat}::{cust}"

				if cint(sm.get("material_in")):
					other_in_keys.add(key)
				if cint(sm.get("material_out")):
					other_out_keys.add(key)

		updated = False

		# 3. For each material in the current waybill, reset Sales Order flags if not backed by siblings
		for wb_m in self.get("material_details") or []:
			wb_in = cint(wb_m.get("material_in"))
			wb_out = cint(wb_m.get("material_out"))

			if not wb_in and not wb_out:
				continue

			wb_unique = (wb_m.get("unique_name") or "").strip()
			wb_mat = (wb_m.get("material") or "").strip().upper()
			wb_cust = (wb_m.get("customer_name") or "").strip().upper()
			wb_fallback_key = f"{wb_mat}::{wb_cust}"

			# Locate matching row in Sales Order
			target_row = None
			if wb_unique:
				for row in so_materials:
					if (row.get("unique_name") or "").strip() == wb_unique:
						target_row = row
						break

			if not target_row and wb_mat:
				for row in so_materials:
					rmat = (row.get("material") or "").strip().upper()
					rcust = (row.get("customer_name") or "").strip().upper()
					if rmat == wb_mat and (not wb_cust or rcust == wb_cust):
						target_row = row
						break

			if not target_row:
				continue

			# Check if another active waybill still supports this material's flags
			has_other_in = (wb_unique in other_in_keys) or (wb_fallback_key in other_in_keys)
			has_other_out = (wb_unique in other_out_keys) or (wb_fallback_key in other_out_keys)

			# Uncheck if the flag was set in this waybill and no other sibling waybill needs it
			if wb_in and not has_other_in and cint(target_row.get("material_in")) == 1:
				target_row.material_in = 0
				updated = True

			if wb_out and not has_other_out and cint(target_row.get("material_out")) == 1:
				target_row.material_out = 0
				updated = True

		# 4. Save Sales Order (allowing submitted document update)
		if updated:
			if so.docstatus == 1:
				so.flags.ignore_validate_update_after_submit = True
				so.save(ignore_permissions=True)
			else:
				so.save(ignore_permissions=True)

	def set_material_movement(self):
		"""
		Determines and sets the parent field material_movement based on child table flags.
		"""
		if not self.get("material_details"):
			return

		has_in = any(cint(m.get("material_in")) == 1 for m in self.material_details)
		has_out = any(cint(m.get("material_out")) == 1 for m in self.material_details)
		if has_in and has_out:
			self.material_movement = "Direct"
		elif has_in and not has_out:
			self.material_movement = "Material-In"
		elif has_out and not has_in:
			self.material_movement = "Material-Out"

		elif not has_in and not has_out:
			self.material_movement = ""

	def _sync_connected_waybills(self, removing=False):
		"""
		Fills `connected_waybill` on every active waybill of this booking.

		Two waybills are connected when they carry the SAME material line
		(matched by unique_name, falling back to material::customer) and one has
		Material In while the other has Material Out.
		A waybill connected to several others gets a comma separated list.

		When this waybill is cancelled / deleted (`removing`), it is left out of the
		calculation so the other waybills lose the link to it, and its own field is cleared.
		"""
		booking = self.get("booking_number")
		if not booking:
			return
		if not frappe.get_meta("Project Waybill").has_field("connected_waybill"):
			return

		in_delete = bool(getattr(self, "flags", None) and self.flags.get("in_delete"))
		exclude_self = bool(removing or self.docstatus == 2 or in_delete)

		names = frappe.get_all(
			"Project Waybill",
			filters={"booking_number": booking, "docstatus": ["!=", 2]},
			pluck="name",
		)
		if exclude_self:
			names = [n for n in names if n != self.name]
		elif self.name and self.name not in names:
			names.append(self.name)

		def _material_key(row):
			key = (row.get("unique_name") or "").strip()
			if key:
				return key
			mat = (row.get("material") or "").strip().upper()
			cust = (row.get("customer_name") or "").strip().upper()
			if not mat and not cust:
				return ""
			return f"{mat}::{cust}"

		# waybill -> material key -> {"in": 0/1, "out": 0/1}
		flows = {}
		if names:
			rows = frappe.get_all(
				"Waybill Material Details",
				filters={"parent": ["in", names], "parenttype": "Project Waybill"},
				fields=["parent", "unique_name", "material", "customer_name", "material_in", "material_out"],
			)
			for r in rows:
				key = _material_key(r)
				if not key:
					continue
				entry = flows.setdefault(r.parent, {}).setdefault(key, {"in": 0, "out": 0})
				if cint(r.get("material_in")):
					entry["in"] = 1
				if cint(r.get("material_out")):
					entry["out"] = 1

		connected = {name: "" for name in names}
		for wb, materials in flows.items():
			links = set()
			for other, other_materials in flows.items():
				if other == wb:
					continue
				for key, flow in materials.items():
					other_flow = other_materials.get(key)
					if not other_flow:
						continue
					if (flow["in"] and other_flow["out"]) or (flow["out"] and other_flow["in"]):
						links.add(other)
						break
			connected[wb] = ", ".join(sorted(links))

		if names:
			current = frappe.get_all(
				"Project Waybill",
				filters={"name": ["in", names]},
				fields=["name", "connected_waybill"],
			)
			for row in current:
				new_value = connected.get(row.name, "")
				if (row.connected_waybill or "") != new_value:
					frappe.db.set_value(
						"Project Waybill",
						row.name,
						"connected_waybill",
						new_value,
						update_modified=False,
					)

		if exclude_self:
			# Clear this waybill's own link (on delete the row is going away anyway)
			if self.name and not in_delete:
				frappe.db.set_value(
					"Project Waybill", self.name, "connected_waybill", "", update_modified=False
				)
			self.connected_waybill = ""
		else:
			self.connected_waybill = connected.get(self.name, "")

	def _sync_collection_point_to_same_container_waybills(self):
		"""
		When collection_point changes on this waybill, copy it to every other active
		waybill (draft or submitted) that has one of the same container numbers.
		"""
		if not self.meta.has_field("collection_point"):
			return
		if self.flags.get("from_collection_point_sync"):
			return

		if not cint(frappe.db.get_single_value("Fleeto Settings", "update_similar_container_waybills")):
			return

		new_value = self.get("collection_point") or ""
		previous = None if self.is_new() else self.get_doc_before_save()

		if previous:
			if (previous.get("collection_point") or "") == new_value:
				return
		elif not new_value:
			return  # brand new waybill with nothing to push

		numbers = {
			(c.get("container_number") or "").strip()
			for c in (self.get("containers") or [])
			if (c.get("container_number") or "").strip()
		}
		if not numbers:
			return

		# match regardless of case
		candidates = list(numbers | {n.upper() for n in numbers})

		parents = frappe.get_all(
			"Waybill Container",
			filters={
				"parenttype": "Project Waybill",
				"parent": ["!=", self.name],
				"container_number": ["in", candidates],
			},
			pluck="parent",
			distinct=True,
		)
		if not parents:
			return

		targets = frappe.get_all(
			"Project Waybill",
			filters={
				"name": ["in", parents],
				"docstatus": ["<", 2],
				"collection_point": ["!=", new_value],
			},
			pluck="name",
		)

		for name in targets:
			# db.set_value bypasses validate / submit locks, so it also works on submitted waybills
			frappe.db.set_value("Project Waybill", name, "collection_point", new_value)
			frappe.get_doc("Project Waybill", name).add_comment(
				"Info",
				_("Collection Point changed to {0} from {1} (same container).").format(
					new_value or _("(empty)"), self.name
				),
			)

		if targets:
			frappe.msgprint(
				_("Collection Point also updated in: {0}").format(", ".join(targets)),
				alert=True,
				indicator="green",
			)

	def validate_project_hold(self):
		"""Block creating a Project Waybill for a Project that is on Hold."""
		project = self.get("project")
		if not project:
			return

		if frappe.db.get_value("Project", project, "custom_cstatus") == "Hold":
			frappe.throw(
				_("Project {0} is on Hold. You cannot create a Waybill for it.").format(frappe.bold(project)),
				title=_("Project on Hold"),
			)


@frappe.whitelist()
def get_row_limits():
	"""Row limits from Fleeto Settings (used by validate and the selection dialog)."""
	settings = frappe.get_cached_doc("Fleeto Settings")
	container_limits = {}
	for row in settings.get("container_row_limits") or []:
		c_type = (row.container_type or "").strip().upper()
		if c_type and cint(row.max_rows) > 0:
			container_limits[c_type] = cint(row.max_rows)

	return {
		"container_limits": container_limits,
		"route_max_rows": cint(settings.get("route_details_max_rows")),
	}


def normalize_str(val):
	if not val:
		return ""
	# Replace non-breaking spaces (\u00a0) and multiple whitespace with single space
	return re.sub(r"\s+", " ", str(val)).strip().upper()


@frappe.whitelist()
def get_pending_so_details(sales_order, current_waybill=None):
	if not sales_order:
		return {}

	so = frappe.get_doc("Sales Order", sales_order)

	# 1. Fetch other waybills excluding the current waybill and cancelled docs
	filters = {
		"booking_number": sales_order,
		"docstatus": ["!=", 2],
	}
	if current_waybill and not current_waybill.startswith("new-"):
		filters["name"] = ["!=", current_waybill]

	existing_pwbs = frappe.get_all("Project Waybill", filters=filters, pluck="name")

	completed_combos = set()
	used_container_numbers = set()
	material_flow_status = {}

	previous_movement_info = {
		"vehicle": "",
		"driver": "",
		"driver_name": "",
		"transporter": "",
		"waybill": "",
		"movement": "",
	}

	if existing_pwbs:
		# Check last active waybill with an assigned vehicle
		last_wb = frappe.db.get_value(
			"Project Waybill",
			{"name": ["in", existing_pwbs], "vehicle": ["!=", ""]},
			["name", "vehicle", "driver", "driver_name", "transporter", "material_movement"],
			as_dict=True,
			order_by="creation desc",
		)
		if last_wb:
			previous_movement_info = {
				"vehicle": last_wb.vehicle or "",
				"driver": last_wb.driver or "",
				"driver_name": last_wb.driver_name or "",
				"transporter": last_wb.transporter or "",
				"waybill": last_wb.name,
				"movement": last_wb.material_movement or "Previous Movement",
			}

		routes = frappe.get_all(
			"Route Details",
			filters={"parent": ["in", existing_pwbs], "parenttype": "Project Waybill"},
			fields=["parent", "route_master", "activity", "loading", "off_loading"],
		)
		containers = frappe.get_all(
			"Waybill Container",
			filters={"parent": ["in", existing_pwbs], "parenttype": "Project Waybill"},
			fields=["parent", "container_number"],
		)
		materials = frappe.get_all(
			"Waybill Material Details",
			filters={"parent": ["in", existing_pwbs], "parenttype": "Project Waybill"},
			fields=[
				"parent",
				"unique_name",
				"material",
				"customer_name",
				"material_in",
				"material_out",
			],
		)

		pwb_containers = {}
		for c in containers:
			c_no = normalize_str(c.get("container_number"))
			if c_no:
				used_container_numbers.add(c_no)
				pwb_containers.setdefault(c.parent, set()).add(c_no)

		for m in materials:
			u_name = (m.get("unique_name") or "").strip()
			if not u_name:
				mat = normalize_str(m.get("material"))
				cust = normalize_str(m.get("customer_name"))
				u_name = f"{mat}::{cust}"

			m_in = cint(m.get("material_in"))
			m_out = cint(m.get("material_out"))

			if u_name not in material_flow_status:
				material_flow_status[u_name] = {"in": 0, "out": 0}
			if m_in:
				material_flow_status[u_name]["in"] = 1
			if m_out:
				material_flow_status[u_name]["out"] = 1

		for r in routes:
			r_key = (
				normalize_str(r.get("route_master")),
				normalize_str(r.get("activity")),
				normalize_str(r.get("loading")),
				normalize_str(r.get("off_loading")),
			)
			c_list = pwb_containers.get(r.parent, set())
			if c_list:
				for c_no in c_list:
					completed_combos.add((r_key, c_no))
			else:
				completed_combos.add((r_key, None))

	# 2. Parse Sales Order Containers
	raw_containers = so.get("custom_containers") or []
	all_so_containers = []
	for c in raw_containers:
		c_no = normalize_str(c.get("container_no") or c.get("container_number"))
		all_so_containers.append(
			{
				"container_number": c_no,
				"container_type": c.get("container_type") or "20DC",
				"container_weight": cint(c.get("container_weight") or 1000),
				"container_seal": c.get("container_seal"),
			}
		)

	# 3. Parse Sales Order Materials (Pure In/Out Check Status)
	raw_materials = (
		so.get("custom_material_details")
		or so.get("material_details")
		or so.get("booking_material_details")
		or []
	)
	all_so_materials = []
	for m in raw_materials:
		u_name = (m.get("unique_name") or m.get("name") or "").strip()
		if not u_name:
			mat = normalize_str(m.get("material"))
			cust = normalize_str(m.get("customer_name"))
			u_name = f"{mat}::{cust}"

		prior_flows = material_flow_status.get(u_name, {"in": 0, "out": 0})
		already_in = 1 if (cint(m.get("material_in")) or prior_flows["in"]) else 0
		already_out = 1 if (cint(m.get("material_out")) or prior_flows["out"]) else 0
		flow_finished = bool(already_in and already_out)

		all_so_materials.append(
			{
				"key": u_name,
				"unique_name": u_name,
				"material": m.get("material") or "",
				"customer_name": m.get("customer_name") or "",
				"qty": flt(m.get("qty")),
				"pallet_qty": flt(m.get("pallet_qty")),
				"already_in": already_in,
				"already_out": already_out,
				"flow_finished": flow_finished,
			}
		)

	# 4. Parse Pending Routes
	raw_routes = so.get("custom_route_details") or []
	pending_routes = []

	for r in raw_routes:
		r_master = normalize_str(r.get("project_route") or r.get("route_master"))
		r_activity = normalize_str(r.get("activity"))
		r_load = normalize_str(r.get("loading"))
		r_offload = normalize_str(r.get("off_loading"))
		r_key = (r_master, r_activity, r_load, r_offload)

		assigned = [c for c in all_so_containers if c["container_number"]]
		unassigned = [c for c in all_so_containers if not c["container_number"]]

		containers_done = True
		if all_so_containers:
			containers_done = len(unassigned) == 0 and all(
				(r_key, c["container_number"]) in completed_combos for c in assigned
			)
		else:
			if not all_so_materials:
				containers_done = (r_key, None) in completed_combos

		materials_done = True
		if all_so_materials:
			for m in all_so_materials:
				if not m["flow_finished"]:
					materials_done = False
					break

		if not (containers_done and materials_done):
			pending_routes.append(r.as_dict() if hasattr(r, "as_dict") else dict(r))

	# 5. Build Pending Containers
	pending_containers = []
	if all_so_containers and pending_routes:
		for c in all_so_containers:
			c_no = c["container_number"]
			if not c_no:
				pending_containers.append(c)
			else:
				has_pending = False
				for r in pending_routes:
					r_master = normalize_str(r.get("project_route") or r.get("route_master"))
					r_activity = normalize_str(r.get("activity"))
					r_load = normalize_str(r.get("loading"))
					r_offload = normalize_str(r.get("off_loading"))
					r_key = (r_master, r_activity, r_load, r_offload)

					if (r_key, c_no) not in completed_combos:
						has_pending = True
						break
				if has_pending:
					pending_containers.append(c)

	# 6. Build Pending Materials
	pending_materials = []
	if all_so_materials and pending_routes:
		for m in all_so_materials:
			if not m["flow_finished"]:
				default_in = 1 if not m["already_in"] else 0
				default_out = 1 if (m["already_in"] and not m["already_out"]) else 0

				pending_materials.append(
					{
						"unique_name": m["unique_name"],
						"material": m["material"],
						"customer_name": m["customer_name"],
						"qty": m["qty"],
						"pallet_qty": m["pallet_qty"],
						"already_in": m["already_in"],
						"already_out": m["already_out"],
						"material_in": default_in,
						"material_out": default_out,
					}
				)

	return {
		"so": {
			"customer": so.get("customer") or "",
			"company": so.get("company") or "",
			"project": so.get("custom_booking_project") or so.get("project") or "",
			"customer_po": so.get("custom_order_number_or_cro_number") or so.get("po_no") or "",
			"total_trip_km": so.get("custom_total_trip_km") or so.get("total_trip_km") or 0,
			"total_diesel_cost": so.get("custom_total_diesel_cost") or so.get("total_diesel_cost") or 0,
			"total_trip_amount": so.get("custom_total_trip_amount") or so.get("total_trip_amount") or 0,
			"legs": so.get("custom_legs") or so.get("legs") or 0,
			"custom_operation_template": so.get("custom_operation_template") or "",
			"custom_operation_type": so.get("custom_operation_type") or "",
			"custom_remarks": so.get("custom_remarks") or "",
			"custom_to_type": so.get("custom_to_type") or "",
			"custom_shipping_line": so.get("custom_shipping_line") or "",
			"custom_vessel": so.get("custom_vessel") or "",
			"custom_voy": so.get("custom_voy") or "",
			"custom_pol": so.get("custom_pol") or "",
			"custom_plant": so.get("custom_plant") or "",
			"custom_vessel_departure_date": so.get("custom_vessel_departure_date") or "",
			"custom_cro_number": so.get("custom_cro_number") or "",
			"custom_weight": so.get("custom_weight") or 0,
			"custom_material": so.get("custom_material") or "",
			"custom_shipment_type": so.get("custom_shipment_type") or "",
			"custom_trailer_type": so.get("custom_trailer_type") or "",
			"custom_truck_qty": so.get("custom_truck_qty") or 0,
			"custom_delivery_number": so.get("custom_delivery_number") or "",
			"custom_shipment_number": so.get("custom_shipment_number") or "",
		},
		"pending_routes": pending_routes,
		"pending_containers": pending_containers,
		"pending_materials": pending_materials,
		"previous_movement_info": previous_movement_info,
	}


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def get_project_operation_templates(doctype, txt, searchfield, start, page_len, filters):
	project = filters.get("project")
	if not project:
		return []

	return frappe.db.sql(
		"""
		SELECT DISTINCT child.operation_template
		FROM `tabOperations Table` child
		WHERE child.parent = %(project)s
		AND child.parenttype = 'Project'
		AND child.operation_template LIKE %(txt)s
		ORDER BY child.operation_template ASC
		LIMIT %(page_len)s OFFSET %(start)s
	""",
		{"project": project, "txt": f"%{txt}%", "start": start, "page_len": page_len},
	)


@frappe.whitelist()
def flag_submitted_child_records(docname, doctype):
	"""
	Standalone function without 'self'.
	Fetches the doc, flags existing child rows, and saves the flag in the database.
	"""
	if not docname or not doctype:
		frappe.throw(_("Missing required parameters: docname and doctype"))

	doc = frappe.get_doc(doctype, docname)

	if doc.docstatus != 1:
		frappe.throw(_("This action is only allowed on submitted documents."))

	tables = ["containers", "route_details"]

	for table_name in tables:
		child_rows = doc.get(table_name) or []
		for row in child_rows:
			if not row.is_submitted_record:
				# Update DB directly for submitted child records
				frappe.db.set_value(row.doctype, row.name, "is_submitted_record", 1)

	frappe.db.commit()
	return True


@frappe.whitelist()
def unflag_submitted_child_records(docname, doctype):
	if not docname or not doctype:
		frappe.throw(_("Missing required parameters: docname and doctype"))

	doc = frappe.get_doc(doctype, docname)

	if doc.docstatus != 1:
		frappe.throw(_("This action is only allowed on submitted documents."))

	tables = ["containers", "route_details"]

	for table_name in tables:
		child_rows = doc.get(table_name) or []
		for row in child_rows:
			if row.is_submitted_record:
				frappe.db.set_value(row.doctype, row.name, "is_submitted_record", 0, update_modified=False)

	# Touch parent modified timestamp so frm.reload_doc() detects the change
	frappe.db.set_value(doctype, docname, "modified", frappe.utils.now())
	frappe.db.commit()
	return True


# ---------------------------------------------------------------------------
# Outsourced fleet lookup
#   Priority 1: Fleet Outsource Transport Import (imported rows)
#   Priority 2: previous outsourced Project Waybill
#   If both exist the more recent date AND time wins; at the exact same moment the import wins.
# ---------------------------------------------------------------------------
def _to_datetime(date_value, time_value=None):
	"""Combine a Date and an optional Time (str / time / timedelta) into one datetime."""
	day = getdate(date_value)
	clock = get_time(time_value) if time_value else _time.min
	return _datetime.combine(day, clock)


def _get_latest_import_fleet(vehicle=None, driver=None):
	"""Latest row from Fleet Outsource Transport Import (priority 1).

	- only imports with status 'Imported' (dry-run previews are ignored)
	- only rows that have both driver and vehicle and are not errors
	"""
	if vehicle:
		match = "item.vehicle = %(vehicle)s AND IFNULL(item.driver, '') != ''"
	else:
		match = "item.driver = %(driver)s AND IFNULL(item.vehicle, '') != ''"

	rows = frappe.db.sql(
		f"""
		SELECT
			item.vehicle,
			item.driver,
			item.driver_name,
			item.transporter,
			COALESCE(item.imported_date, imp.import_date) AS date,
			COALESCE(item.imported_time, imp.import_time) AS time,
			imp.name AS source_name
		FROM `tabFleet Outsource Transport Import Item` item
		INNER JOIN `tabFleet Outsource Transport Import` imp ON imp.name = item.parent
		WHERE item.parenttype = 'Fleet Outsource Transport Import'
			AND imp.status = 'Imported'
			AND imp.docstatus < 2
			AND IFNULL(item.import_status, '') != 'Error'
			AND IFNULL(item.transporter, '') != ''
			AND {match}
		ORDER BY
			COALESCE(item.imported_date, imp.import_date) DESC,
			COALESCE(item.imported_time, imp.import_time) DESC,
			imp.creation DESC,
			item.idx DESC
		LIMIT 1
		""",
		{"vehicle": vehicle, "driver": driver},
		as_dict=True,
	)
	if not rows:
		return None

	row = rows[0]
	row["moment"] = _to_datetime(row.get("date"), row.get("time"))
	row["source"] = "Fleet Outsource Transport Import"
	return row


def _get_latest_waybill_fleet(vehicle=None, driver=None, current_waybill=None):
	"""Latest outsourced Project Waybill (priority 2)."""
	filters = [
		["outsource_transport", "=", 1],
		["docstatus", "<", 2],
	]

	if current_waybill and frappe.db.exists("Project Waybill", current_waybill):
		filters.append(["name", "!=", current_waybill])

	if vehicle:
		filters.append(["vehicle", "=", vehicle])
	else:
		filters.append(["driver", "=", driver])

	row = frappe.db.get_value(
		"Project Waybill",
		filters=filters,
		fieldname=[
			"name",
			"vehicle",
			"driver",
			"driver_name",
			"transporter",
			"posting_date",
			"posting_time",
			"creation",
		],
		as_dict=True,
		order_by="posting_date desc, posting_time desc, creation desc",
	)
	if not row:
		return None

	if row.get("posting_date"):
		row["moment"] = _to_datetime(row.get("posting_date"), row.get("posting_time"))
	else:
		row["moment"] = get_datetime(row.get("creation"))
	row["source"] = "Project Waybill"
	row["source_name"] = row.pop("name")
	return row


@frappe.whitelist()
def get_previous_outsource_fleet_by_reference(vehicle=None, driver=None, current_waybill=None):
	"""
	Returns driver / vehicle / transporter for an outsourced waybill.

	Priority:
	  1. Fleet Outsource Transport Import (imported rows)
	  2. Previous outsourced Project Waybill
	If both exist, the more recent date AND time wins; at the exact same moment the import wins.
	The result also carries `source`, `source_name` and `date` so the UI can say where it came from.
	"""
	if not vehicle and not driver:
		return {}

	import_row = _get_latest_import_fleet(vehicle, driver)
	waybill_row = _get_latest_waybill_fleet(vehicle, driver, current_waybill)

	if import_row and waybill_row:
		# the waybill only beats the import when it is strictly newer
		chosen = waybill_row if waybill_row["moment"] > import_row["moment"] else import_row
	else:
		chosen = import_row or waybill_row

	if not chosen:
		return {}

	return {
		"vehicle": chosen.get("vehicle"),
		"driver": chosen.get("driver"),
		"driver_name": chosen.get("driver_name"),
		"transporter": chosen.get("transporter"),
		"source": chosen.get("source"),
		"source_name": chosen.get("source_name"),
		"date": str(chosen.get("moment")),
	}


@frappe.whitelist()
def get_or_create_reverse_route(project_name, row_data):
	if isinstance(row_data, str):
		row_data = json.loads(row_data)

	raw_loading = (row_data.get("loading") or "").strip()
	raw_off_loading = (row_data.get("off_loading") or "").strip()

	if not raw_loading or not raw_off_loading:
		frappe.throw(_("Loading and Off Loading are required to process a RoundTrip."))

	reverse_loading = raw_off_loading
	reverse_off_loading = raw_loading

	# 1. Pull metrics from Project master if current row has 0 values
	km = flt(row_data.get("km"))
	fuel_average = flt(row_data.get("fuel_average")) or 2.7
	diesel_price = flt(row_data.get("diesel_price")) or 1.79
	trip_amount = flt(row_data.get("trip_amount"))
	required_time = flt(row_data.get("required_time"))
	revenue = flt(row_data.get("revenue"))
	lolo = flt(row_data.get("lolo"))

	if (not km or not trip_amount) and project_name:
		proj_leg = frappe.db.get_value(
			"Fleet Route",
			{
				"parent": project_name,
				"parentfield": "custom_fleeto_project_routes",
				"loading": raw_loading,
				"off_loading": raw_off_loading,
			},
			["km", "fuel_average", "diesel_price", "trip_amount", "required_time", "revenue", "lolo"],
			as_dict=True,
		)
		if proj_leg:
			km = flt(proj_leg.km) or km
			fuel_average = flt(proj_leg.fuel_average) or fuel_average
			diesel_price = flt(proj_leg.diesel_price) or diesel_price
			trip_amount = flt(proj_leg.trip_amount) or trip_amount
			required_time = flt(proj_leg.required_time) or required_time
			revenue = flt(proj_leg.revenue) or revenue
			lolo = flt(proj_leg.lolo) or lolo

	diesel_liters = round(km / fuel_average, 2) if fuel_average else 0
	diesel_amount = round(diesel_liters * diesel_price, 2)

	# 2. Check or create Transport Route master
	suggested_route_name = f"{reverse_loading.upper()} / {reverse_off_loading.upper()}"
	existing_route = frappe.db.get_value(
		"Transport Route",
		{"loading": reverse_loading.upper(), "off_loading": reverse_off_loading.upper()},
		"name",
	)

	if not existing_route:
		if frappe.db.exists("Transport Route", suggested_route_name):
			existing_route = suggested_route_name
		else:
			new_tr = frappe.get_doc(
				{
					"doctype": "Transport Route",
					"route_name": suggested_route_name,
					"loading": reverse_loading.upper(),
					"off_loading": reverse_off_loading.upper(),
					"route_type": "OneWay",
					"route_region": "Local",
					"activity": row_data.get("activity") or "Empty Collection",
				}
			)
			new_tr.insert(ignore_permissions=True)
			existing_route = new_tr.name

	# 3. Sync to Project (custom_fleeto_project_routes) so waybill_route_query validates it
	if project_name and frappe.db.exists("Project", project_name):
		try:
			project = frappe.get_doc("Project", project_name)
			already_in_project = any(
				(r.loading or "").strip().upper() == reverse_loading.upper()
				and (r.off_loading or "").strip().upper() == reverse_off_loading.upper()
				for r in project.custom_fleeto_project_routes
			)
			if not already_in_project:
				project.append(
					"custom_fleeto_project_routes",
					{
						"transport_route": existing_route,
						"route_name": existing_route,
						"loading": reverse_loading,
						"off_loading": reverse_off_loading,
						"route_type": "OneWay",
						"km": km,
						"fuel_average": fuel_average,
						"diesel_liters": diesel_liters,
						"diesel_price": diesel_price,
						"diesel_amount": diesel_amount,
						"trip_amount": trip_amount,
						"required_time": required_time,
						"revenue": revenue,
						"lolo": lolo,
					},
				)
				project.save(ignore_permissions=True)
		except Exception as e:
			frappe.log_error(f"Error syncing to Project: {e!s}")

	# Return with 'project_route' populated
	return {
		"status": "success",
		"row": {
			"route_master": existing_route,
			"transport_route": existing_route,
			"route_name": existing_route,
			"loading": reverse_loading,
			"off_loading": reverse_off_loading,
			"route_type": "OneWay",
			"km": km,
			"fuel_average": fuel_average,
			"diesel_liters": diesel_liters,
			"diesel_price": diesel_price,
			"diesel_amount": diesel_amount,
			"trip_amount": trip_amount,
			"required_time": required_time,
			"revenue": revenue,
			"lolo": lolo,
		},
	}


def _set_adjustment_posted_by(row):
	if row and row.meta.has_field("posted_by"):
		row.posted_by = frappe.session.user


def _diesel_adjustment_signed_amount(row):
	adjustment_type = (row.adjustment_type or "").strip()
	amount = flt(row.amount)
	if amount <= 0:
		return None
	if adjustment_type in (DIESEL_TRIP_AMOUNT_TYPE, "Diesel Trip Amount", "Extra"):
		return amount
	if adjustment_type == "Deduction":
		return -amount
	return None


def _is_deferred_route_diesel_row(row) -> bool:
	adjustment_type = (getattr(row, "adjustment_type", None) or "").strip()
	if adjustment_type in (DIESEL_TRIP_AMOUNT_TYPE, "Diesel Trip Amount"):
		return True
	remarks = (getattr(row, "remarks", None) or "").strip()
	return remarks.startswith(ROUTE_DIESEL_DEFERRED_REMARK)


def _adjustment_expense_on_petroapp(trip_expense_name: str) -> bool:
	from fleeto.api.trip_expense import get_trip_expense_payable_amount

	trip_expense_name = (trip_expense_name or "").strip()
	if not trip_expense_name or not frappe.db.exists("Fleet Trip Expense", trip_expense_name):
		return False
	expense = frappe.get_doc("Fleet Trip Expense", trip_expense_name)
	if int(expense.docstatus or 0) != 1:
		return False
	payable = get_trip_expense_payable_amount(expense)
	if payable <= 0:
		return False
	return max(payable - flt(expense.paid_amount), 0) <= 0


def _pending_diesel_adjustment_rows(way_bill, *, include_deferred_route=True):
	pending = []
	for row in way_bill.get("diesel_adjustments") or []:
		signed_amount = _diesel_adjustment_signed_amount(row)
		if signed_amount is None:
			continue
		if not include_deferred_route and _is_deferred_route_diesel_row(row):
			continue
		status = (row.status or "Draft").strip() or "Draft"
		if status != "Posted":
			kind = "draft"
			if _is_deferred_route_diesel_row(row):
				kind = "deferred_route"
			pending.append({"row": row, "signed": signed_amount, "kind": kind})
			continue
		expense_name = (row.trip_expense or "").strip()
		if expense_name and not _adjustment_expense_on_petroapp(expense_name):
			pending.append(
				{
					"row": row,
					"signed": signed_amount,
					"kind": "unpaid",
					"expense": expense_name,
				}
			)
	return pending


def _adjustment_waybill(waybill_name, permission="write"):
	waybill_name = (waybill_name or "").strip()
	if not waybill_name or not frappe.db.exists("Project Waybill", waybill_name):
		frappe.throw(_("Project Waybill is required."))
	way_bill = frappe.get_doc("Project Waybill", waybill_name)
	if not way_bill.has_permission(permission):
		if permission == "read":
			frappe.throw(_("You do not have permission to read this Project Waybill."))
		frappe.throw(_("You do not have permission to update this Project Waybill."))
	return way_bill


@frappe.whitelist()
def get_diesel_adjustment_petroapp_pending(waybill_name):
	way_bill = _adjustment_waybill(waybill_name, permission="read")
	pending = _pending_diesel_adjustment_rows(way_bill)
	needs_trip = project_posts_to_petroapp(way_bill.project) and not _petroapp_route_diesel_posted(way_bill)
	count = len(pending)
	if needs_trip and flt(way_bill.total_diesel_cost) > 0:
		count = max(count, 1)
	return {
		"count": count,
		"drafts": sum(1 for item in pending if item["kind"] in ("draft", "deferred_route")),
		"will_create_trip": cint(needs_trip),
	}


@frappe.whitelist()
def get_diesel_adjustment_petroapp_preview(waybill_name):
	way_bill = _adjustment_waybill(waybill_name, permission="read")
	_assert_diesel_petroapp_allowed_after_delivered(way_bill)
	pending = _pending_diesel_adjustment_rows(way_bill)
	extra = flt(
		sum(item["signed"] for item in pending if item["kind"] != "deferred_route" and item["signed"] > 0),
		2,
	)
	deduction = flt(
		sum(-item["signed"] for item in pending if item["kind"] != "deferred_route" and item["signed"] < 0),
		2,
	)
	route_diesel = flt(
		sum(item["signed"] for item in pending if item["kind"] == "deferred_route"),
		2,
	)
	if route_diesel <= 0:
		route_diesel = flt(way_bill.total_diesel_cost)
	change = flt(extra - deduction, 2)
	will_create_trip = project_posts_to_petroapp(way_bill.project) and not _petroapp_route_diesel_posted(
		way_bill
	)
	plate = ""
	if (way_bill.vehicle or "").strip():
		plate = _petroapp_plate(frappe.get_doc("Vehicle", way_bill.vehicle))
	max_amount = None
	consumed = None
	remaining = None
	existing_trip_number = ""
	settings = frappe.get_single("PetroApp Settings")
	if settings.enabled and (way_bill.vehicle or "").strip():
		environment = settings.environment
		reference = {"reference_doctype": "Project Waybill", "reference_name": way_bill.name}
		try:
			if will_create_trip:
				snapshot = _petroapp_vehicle_trip_snapshot(environment, plate, reference)
				existing_trip_number = (snapshot.get("trip_number") or "").strip()
				consumed = flt(snapshot.get("current_consumption"))
			else:
				row = _petroapp_trip_log_row(environment, way_bill.name, reference)
				if row:
					max_amount = _petroapp_amount(row.get("trip_consumption"))
					if max_amount is None:
						max_amount = _petroapp_amount(row.get("trip_consumption_by_rial"))
					consumed = _petroapp_amount(row.get("current_consumption_by_rial"))
					if consumed is None:
						consumed = _petroapp_amount(row.get("consumed"))
					remaining = _petroapp_amount(row.get("remaining_balance"))
					if remaining is None and max_amount is not None and consumed is not None:
						remaining = flt(max_amount - consumed)
					existing_trip_number = way_bill.name
		except Exception:
			frappe.log_error(title="PetroApp diesel adjustment preview", message=frappe.get_traceback())
	new_max = (
		flt(route_diesel + flt(consumed) + change, 2)
		if will_create_trip
		else (flt(max_amount + change, 2) if max_amount is not None else None)
	)
	count = len(pending)
	if will_create_trip and route_diesel > 0:
		count = max(count, 1)
	return {
		"waybill": way_bill.name,
		"vehicle": way_bill.vehicle or "",
		"plate": plate,
		"exists": max_amount is not None,
		"max": max_amount,
		"consumed": consumed,
		"remaining": remaining,
		"existing_trip_number": existing_trip_number,
		"route_diesel": route_diesel,
		"extra": extra,
		"deduction": deduction,
		"change": change,
		"new_max": new_max,
		"count": count,
		"will_create_trip": cint(will_create_trip),
	}


def _mark_deferred_route_rows_posted(way_bill, route_expense_name: str | None):
	route_expense_name = (route_expense_name or "").strip()
	journal_entry = None
	if route_expense_name and frappe.db.exists("Fleet Trip Expense", route_expense_name):
		journal_entry = (
			frappe.db.get_value("Fleet Trip Expense", route_expense_name, "journal_entry") or ""
		).strip() or None
	changed = False
	for row in way_bill.get("diesel_adjustments") or []:
		if not _is_deferred_route_diesel_row(row):
			continue
		if (row.status or "").strip() == "Posted" and (row.trip_expense or "").strip():
			continue
		row.status = "Posted"
		_set_adjustment_posted_by(row)
		if route_expense_name:
			row.trip_expense = route_expense_name
		if journal_entry:
			row.journal_entry = journal_entry
		changed = True
	return changed


@frappe.whitelist()
def queue_deferred_route_diesel(waybill_name, trip_expense_name=None):
	way_bill = _adjustment_waybill(waybill_name)
	diesel_amount = flt(way_bill.total_diesel_cost)
	if diesel_amount <= 0:
		return {"queued": 0, "message": _("No route diesel to defer.")}
	if cint(way_bill.outsource_transport):
		frappe.throw(_("Outsource waybills do not post diesel expenses."))

	trip_expense_name = (trip_expense_name or "").strip() or None
	if trip_expense_name and not frappe.db.exists("Fleet Trip Expense", trip_expense_name):
		frappe.throw(_("Trip Expense {0} not found.").format(trip_expense_name))

	for row in way_bill.get("diesel_adjustments") or []:
		if not _is_deferred_route_diesel_row(row):
			continue
		if (row.status or "Draft").strip() == "Posted" and (row.trip_expense or "").strip():
			continue
		if trip_expense_name and not (row.trip_expense or "").strip():
			row.trip_expense = trip_expense_name
			if row.meta.has_field("journal_amount"):
				row.journal_amount = flt(diesel_amount * DIESEL_JOURNAL_FACTOR, 2)
			way_bill.flags.skip_expense_adjustment = True
			way_bill.flags.skip_diesel_adjustment_sync = True
			way_bill.save(ignore_permissions=True)
			return {
				"queued": 0,
				"linked": 1,
				"name": row.name,
				"message": _("Route diesel in Adjustments linked to {0}.").format(trip_expense_name),
			}
		return {
			"queued": 0,
			"name": row.name,
			"message": _("Route diesel is already waiting in Adjustments."),
		}

	row = way_bill.append("diesel_adjustments", {})
	row.adjustment_type = DIESEL_TRIP_AMOUNT_TYPE
	row.amount = diesel_amount
	row.status = "Draft"
	row.remarks = ROUTE_DIESEL_DEFERRED_REMARK
	row.added_by = frappe.session.user
	if trip_expense_name:
		row.trip_expense = trip_expense_name
	if row.meta.has_field("journal_amount"):
		row.journal_amount = flt(diesel_amount * DIESEL_JOURNAL_FACTOR, 2)
	way_bill.flags.skip_expense_adjustment = True
	if trip_expense_name:
		way_bill.flags.skip_diesel_adjustment_sync = True
	way_bill.save(ignore_permissions=True)
	return {
		"queued": 1,
		"name": row.name,
		"message": _("Route diesel added to Adjustments to post later."),
	}


@frappe.whitelist()
def post_waybill_diesel_adjustments(waybill_name, to_petroapp=0):
	to_petroapp = cint(to_petroapp)
	way_bill = _adjustment_waybill(waybill_name)
	if int(way_bill.docstatus or 0) != 1:
		frappe.throw(_("Project Waybill must be submitted before posting diesel adjustments."))
	if not (way_bill.vehicle or "").strip():
		frappe.throw(
			_("Vehicle is required before posting trip expense journal entries."),
			title=_("Vehicle Required"),
		)

	if project_posts_to_petroapp(way_bill.project):
		to_petroapp = 1
	if to_petroapp:
		_assert_diesel_petroapp_allowed_after_delivered(way_bill)

	pending = _pending_diesel_adjustment_rows(way_bill)
	deferred_route = [item for item in pending if item["kind"] == "deferred_route"]
	drafts = [item for item in pending if item["kind"] == "draft"]
	unpaid = [item for item in pending if item["kind"] == "unpaid"]
	first_route_post = to_petroapp and not _petroapp_route_diesel_posted(way_bill)

	if to_petroapp:
		if not drafts and not unpaid and not deferred_route and not first_route_post:
			frappe.throw(_("No diesel adjustment is waiting for PetroApp."))
		if first_route_post:
			route_amount = _deferred_route_diesel_amount(way_bill)
			if route_amount <= 0 and not drafts and not deferred_route:
				frappe.throw(_("No route diesel or adjustment is waiting for PetroApp."))
			_assert_adjustment_can_post_to_petroapp(way_bill, allow_first_route=True)
			result = allocate_diesel_to_petroapp(way_bill.name)
			way_bill.reload()
			remaining = _pending_diesel_adjustment_rows(way_bill)
			route_expense = _deferred_route_expense_name(way_bill)
			if not route_expense:
				route_doc = _route_diesel_expense(way_bill.name)
				route_expense = route_doc.name if route_doc else None
			route_marked = False
			for item in remaining:
				if item["kind"] != "deferred_route":
					continue
				row = item["row"]
				row.status = "Posted"
				_set_adjustment_posted_by(row)
				if route_expense and not (row.trip_expense or "").strip():
					row.trip_expense = route_expense
				route_marked = True
			if route_marked:
				way_bill.flags.skip_expense_adjustment = True
				way_bill.flags.skip_diesel_adjustment_sync = True
				way_bill.save(ignore_permissions=True)
				way_bill.reload()
				remaining = _pending_diesel_adjustment_rows(way_bill)
			# Route Diesel is already in the new PetroApp trip max; only follow up
			# Extra/Deduction drafts that allocate did not consume.
			drafts = [item for item in remaining if item["kind"] == "draft"]
			unpaid = [item for item in remaining if item["kind"] == "unpaid"]
			deferred_route = []
			if not drafts and not unpaid:
				return {
					"posted": [
						row.name
						for row in (way_bill.get("diesel_adjustments") or [])
						if (row.status or "") == "Posted"
					],
					"petroapp_errors": [],
					"message": result.get("message") or _("Route diesel posted to PetroApp."),
					"allocated": 1,
				}
			to_petroapp = 1
		_assert_adjustment_can_post_to_petroapp(way_bill)
	elif not drafts and not deferred_route:
		frappe.throw(_("Add an extra or deduction row before posting."))

	posted = []
	petroapp_errors = []
	for item in deferred_route + drafts:
		row = item["row"]
		signed_amount = item["signed"]
		expense = _reuse_or_create_adjustment_expense(
			way_bill,
			row,
			signed_amount,
			post_to_petroapp=to_petroapp,
			create_journal=not to_petroapp,
		)
		row.trip_expense = expense.name
		if to_petroapp:
			result = _post_diesel_adjustment_to_petroapp(way_bill, expense.name, signed_amount)
			if result.get("petroapp_ok"):
				row.status = "Posted"
				_set_adjustment_posted_by(row)
				expense.reload()
				row.journal_entry = expense.journal_entry
				way_bill.flags.skip_expense_adjustment = True
				way_bill.flags.skip_diesel_adjustment_sync = True
				way_bill.save(ignore_permissions=True)
				frappe.db.commit()
				way_bill.reload()
				row = next(
					(r for r in (way_bill.get("diesel_adjustments") or []) if r.name == item["row"].name),
					row,
				)
			if result.get("ok"):
				expense.reload()
				row.journal_entry = expense.journal_entry
				if (row.status or "").strip() != "Posted":
					row.status = "Posted"
					_set_adjustment_posted_by(row)
				posted.append(row.name)
			elif result.get("message"):
				petroapp_errors.append(result["message"])
			continue

		row.status = "Posted"
		_set_adjustment_posted_by(row)
		row.journal_entry = expense.journal_entry
		posted.append(row.name)

	if to_petroapp:
		for item in unpaid:
			row = item["row"]
			expense_name = item["expense"]
			je_error = _complete_diesel_adjustment_journal(expense_name)
			if je_error:
				petroapp_errors.append(je_error)
				continue
			expense = frappe.get_doc("Fleet Trip Expense", expense_name)
			row.journal_entry = expense.journal_entry
			posted.append(row.name)

	if deferred_route or drafts or (to_petroapp and unpaid):
		way_bill.flags.skip_expense_adjustment = True
		way_bill.flags.skip_diesel_adjustment_sync = True
		way_bill.save(ignore_permissions=True)

	if petroapp_errors:
		frappe.throw(
			" ".join(petroapp_errors),
			title=_("PetroApp Diesel Post Failed"),
		)

	message = _("Posted {0} diesel adjustment(s).").format(len(posted))
	return {
		"posted": posted,
		"petroapp_errors": [],
		"message": message,
	}


@frappe.whitelist()
def search_sales_orders_for_waybill(search_text=""):
	search_term = f"%{(search_text or '').strip()}%"

	return frappe.db.sql(
		"""
		SELECT
			so.name,
			so.customer,
			so.project,
			so.custom_booking_project,
			so.custom_order_number_or_cro_number,
			so.custom_cro_number,
			so.custom_operation_type,
			GROUP_CONCAT(DISTINCT bc.container_number SEPARATOR ', ') AS container_numbers
		FROM `tabSales Order` so
		LEFT JOIN `tabBooking Container` bc
			ON bc.parent = so.name
			AND bc.parentfield = 'custom_containers'
			AND IFNULL(bc.container_number, '') != ''
		WHERE so.docstatus = 1
		  AND NOT EXISTS (
				SELECT 1 FROM `tabProject` p
				WHERE p.name IN (IFNULL(so.custom_booking_project, ''), IFNULL(so.project, ''))
				  AND p.custom_cstatus = 'Hold'
		  )
		  AND (
				so.name LIKE %(term)s
				OR IFNULL(so.custom_order_number_or_cro_number, '') LIKE %(term)s
				OR IFNULL(so.custom_cro_number, '') LIKE %(term)s
				OR IFNULL(so.customer, '') LIKE %(term)s
				OR IFNULL(so.project, '') LIKE %(term)s
				OR IFNULL(so.custom_booking_project, '') LIKE %(term)s
				OR IFNULL(so.custom_operation_type, '') LIKE %(term)s
				OR IFNULL(bc.container_number, '') LIKE %(term)s
		  )
		GROUP BY so.name
		ORDER BY so.creation DESC
		LIMIT 25
	""",
		{"term": search_term},
		as_dict=True,
	)


# ---------------------------------------------------------------------------
# Booking (Sales Order) route + container helpers
# ---------------------------------------------------------------------------
@frappe.whitelist()
def get_booking_routes(booking_number):
	"""Rows of Sales Order.custom_route_details (used to filter and fill Route Details)."""
	if not booking_number or not frappe.db.exists("Sales Order", booking_number):
		return []

	frappe.has_permission("Sales Order", "read", booking_number, throw=True)

	return frappe.get_all(
		"Booking Route Details",
		filters={
			"parent": booking_number,
			"parenttype": "Sales Order",
			"parentfield": "custom_route_details",
		},
		fields=[
			"name",
			"idx",
			"project_route",
			"route_name",
			"loading",
			"off_loading",
			"activity",
			"route_type",
			"required_time",
			"km",
			"fuel_average",
			"diesel_liters",
			"diesel_price",
			"diesel_amount",
			"trip_amount",
			"is_waybill",
		],
		order_by="idx asc",
	)


@frappe.whitelist()
def update_sales_order_container(booking_number, old_number=None, new_number=None, new_type=None):
	"""
	Renames / retypes a container row on the Sales Order (works on submitted SOs).
	The row is matched by its old container number.
	"""
	if not booking_number or not frappe.db.exists("Sales Order", booking_number):
		frappe.throw(_("Sales Order {0} was not found.").format(booking_number or ""))

	frappe.has_permission("Sales Order", "write", booking_number, throw=True)

	old_number = (old_number or "").strip()
	new_number = (new_number or "").strip()
	new_type = (new_type or "").strip()

	if not new_number:
		frappe.throw(_("Container Number cannot be empty."))

	child_doctype = "Booking Container"
	meta = frappe.get_meta(child_doctype)
	no_field = "container_number" if meta.has_field("container_number") else "container_no"

	rows = frappe.get_all(
		child_doctype,
		filters={
			"parent": booking_number,
			"parenttype": "Sales Order",
			"parentfield": "custom_containers",
		},
		fields=["name", no_field, "container_type"],
		order_by="idx asc",
	)

	def _no(r):
		return (r.get(no_field) or "").strip().upper()

	target = next((r for r in rows if old_number and _no(r) == old_number.upper()), None)
	if not target and not old_number:
		target = next((r for r in rows if not _no(r)), None)
	if not target:
		frappe.throw(
			_("Container {0} was not found on Sales Order {1}.").format(old_number, booking_number),
			title=_("Container Not Found"),
		)

	for r in rows:
		if r.name != target.name and _no(r) == new_number.upper():
			frappe.throw(
				_("Container {0} already exists on Sales Order {1}.").format(new_number, booking_number),
				title=_("Duplicate Container"),
			)

	values = {no_field: new_number}
	if new_type:
		values["container_type"] = new_type

	frappe.db.set_value(child_doctype, target.name, values)
	frappe.db.set_value("Sales Order", booking_number, "modified", frappe.utils.now(), update_modified=False)

	return {"status": "success"}


PETROAPP_POSTED = "Diesel posted to PetroApp"
ROUTE_DIESEL_DEFERRED_REMARK = "Route diesel deferred from Leave"
TRIP_MONEY_DEFERRED_REMARK_PREFIX = "Trip money deferred from"
TRIP_MONEY_DEFERRED_REMARK = "Trip money deferred from Arrive"
DIESEL_TRIP_AMOUNT_TYPE = "Route Diesel"
TRIP_AMOUNT_TYPE = "Route Trip"


def _trip_money_adjustment_signed_amount(row):
	adjustment_type = (row.adjustment_type or "").strip()
	amount = flt(row.amount)
	if amount <= 0:
		return None
	if adjustment_type in (TRIP_AMOUNT_TYPE, "Trip Amount", "Extra"):
		return amount
	if adjustment_type == "Deduction":
		return -amount
	return None


def _is_deferred_trip_money_row(row) -> bool:
	adjustment_type = (getattr(row, "adjustment_type", None) or "").strip()
	if adjustment_type in (TRIP_AMOUNT_TYPE, "Trip Amount"):
		return True
	remarks = (getattr(row, "remarks", None) or "").strip()
	return remarks.startswith(TRIP_MONEY_DEFERRED_REMARK_PREFIX)


def _deferred_trip_money_remark(stage: str | None = None) -> str:
	stage_label = (stage or "").strip() or get_project_trip_money_on(None)
	return f"{TRIP_MONEY_DEFERRED_REMARK_PREFIX} {stage_label}"


def _pending_trip_money_adjustment_rows(way_bill):
	pending = []
	for row in way_bill.get("trip_money_adjustments") or []:
		signed_amount = _trip_money_adjustment_signed_amount(row)
		if signed_amount is None:
			continue
		status = (row.status or "Draft").strip() or "Draft"
		if status == "Posted":
			continue
		kind = "deferred_route" if _is_deferred_trip_money_row(row) else "draft"
		pending.append({"row": row, "signed": signed_amount, "kind": kind})
	return pending


@frappe.whitelist()
def queue_deferred_trip_money(waybill_name, expense_claim_name=None, amount=None, remarks=None):
	way_bill = _adjustment_waybill(waybill_name)
	trip_amount = flt(amount) if amount is not None else flt(way_bill.total_trip_amount)
	if trip_amount <= 0:
		return {"queued": 0, "message": _("No trip money to defer.")}
	if cint(way_bill.outsource_transport):
		frappe.throw(_("Outsource waybills do not post trip money expenses."))

	expense_claim_name = (expense_claim_name or "").strip() or None
	if expense_claim_name and not frappe.db.exists("Expense Claim", expense_claim_name):
		frappe.throw(_("Expense Claim {0} not found.").format(expense_claim_name))

	claim_posted = False
	if expense_claim_name:
		claim_posted = int(frappe.db.get_value("Expense Claim", expense_claim_name, "docstatus") or 0) == 1

	stage = get_project_trip_money_on(way_bill.project)
	row_remarks = (remarks or "").strip() or _deferred_trip_money_remark(stage)

	for row in way_bill.get("trip_money_adjustments") or []:
		if not _is_deferred_trip_money_row(row):
			continue
		if (row.status or "Draft").strip() == "Posted" and (row.expense_claim or "").strip():
			continue
		if expense_claim_name and not (row.expense_claim or "").strip():
			row.expense_claim = expense_claim_name
			row.amount = trip_amount
			row.remarks = row_remarks
			if claim_posted:
				row.status = "Posted"
				_set_adjustment_posted_by(row)
			way_bill.flags.skip_expense_adjustment = True
			way_bill.flags.skip_trip_money_adjustment_sync = True
			way_bill.save(ignore_permissions=True)
			return {
				"queued": 0,
				"linked": 1,
				"name": row.name,
				"message": _("Trip money in Adjustments linked to {0}.").format(expense_claim_name),
			}
		return {
			"queued": 0,
			"name": row.name,
			"message": _("Trip money is already waiting in Adjustments."),
		}

	row = way_bill.append("trip_money_adjustments", {})
	row.adjustment_type = TRIP_AMOUNT_TYPE
	row.amount = trip_amount
	row.status = "Posted" if claim_posted else "Draft"
	row.remarks = row_remarks
	row.added_by = frappe.session.user
	if claim_posted:
		_set_adjustment_posted_by(row)
	if expense_claim_name:
		row.expense_claim = expense_claim_name
	way_bill.flags.skip_expense_adjustment = True
	if expense_claim_name:
		way_bill.flags.skip_trip_money_adjustment_sync = True
	way_bill.save(ignore_permissions=True)
	return {
		"queued": 1,
		"name": row.name,
		"message": (
			_("Trip money added to Adjustments.")
			if claim_posted
			else _("Trip money added to Adjustments to post later.")
		),
	}


@frappe.whitelist()
def post_waybill_trip_money_adjustments(waybill_name):
	way_bill = _adjustment_waybill(waybill_name)
	if int(way_bill.docstatus or 0) != 1:
		frappe.throw(_("Project Waybill must be submitted before posting trip money adjustments."))
	if not (way_bill.driver or "").strip():
		frappe.throw(_("Driver is required before posting trip money adjustments."))

	pending = _pending_trip_money_adjustment_rows(way_bill)
	if not pending:
		frappe.throw(_("Add an extra or deduction row before posting."))

	posted = []
	for item in pending:
		row = item["row"]
		signed_amount = item["signed"]
		remarks = (row.remarks or "").strip()
		if not remarks:
			remarks = _("Extra trip money") if signed_amount > 0 else _("Trip money deduction")
		amount_value = flt(signed_amount)
		claim_name = (row.expense_claim or "").strip()
		if claim_name and frappe.db.exists("Expense Claim", claim_name):
			claim = frappe.get_doc("Expense Claim", claim_name)
			if int(claim.docstatus or 0) == 0:
				if flt(claim.total_claimed_amount or claim.grand_total) != amount_value:
					for detail in claim.get("expenses") or []:
						detail.amount = amount_value
						detail.sanctioned_amount = amount_value
					claim.remark = remarks
					claim.flags.ignore_permissions = True
					claim.save(ignore_permissions=True)
				claim.flags.ignore_permissions = True
				claim.submit()
			elif int(claim.docstatus or 0) == 2:
				claim = create_trip_money_adjustment_claim(
					way_bill,
					amount_value,
					remarks,
					submit=True,
				)
		else:
			claim = create_trip_money_adjustment_claim(
				way_bill,
				amount_value,
				remarks,
				submit=True,
			)
		row.status = "Posted"
		_set_adjustment_posted_by(row)
		row.expense_claim = claim.name
		posted.append(row.name)

	way_bill.flags.skip_expense_adjustment = True
	way_bill.flags.skip_trip_money_adjustment_sync = True
	way_bill.save(ignore_permissions=True)
	return {
		"posted": posted,
		"message": _("Posted {0} trip money adjustment(s).").format(len(posted)),
	}


def project_posts_to_petroapp(project: str | None) -> bool:
	project = (project or "").strip()
	if not project:
		return False
	if not frappe.get_meta("Project").has_field("custom_post_to_petroapp"):
		return False
	return cint(frappe.db.get_value("Project", project, "custom_post_to_petroapp")) == 1


def _petroapp_route_diesel_posted(way_bill) -> bool:
	return bool(
		way_bill.meta.has_field("petroapp_sync_status") and way_bill.petroapp_sync_status == PETROAPP_POSTED
	)


def _assert_diesel_petroapp_allowed_after_delivered(way_bill):
	if (way_bill.status or "").strip() != "Delivered":
		return
	assert_user_can_add_diesel_extra_after_delivered(way_bill.project)


def _assert_adjustment_can_post_to_petroapp(way_bill, *, allow_first_route=False):
	if not project_posts_to_petroapp(way_bill.project):
		frappe.throw(_("Post to PetroApp is not enabled for this project."))
	if not allow_first_route and not _petroapp_route_diesel_posted(way_bill):
		frappe.throw(_("Post the route diesel to PetroApp before sending an adjustment."))
	settings = frappe.get_single("PetroApp Settings")
	if not settings.enabled:
		frappe.throw(_("تكامل PetroApp غير مفعّل في الإعدادات."))


def _diesel_expense_petroapp_undo_info(trip_expense) -> dict:
	from fleeto.api.driver_payment import get_trip_expense_payable_amount
	from fleeto.api.trip_expense import DIESEL_EXPENSE_TYPE, _is_diesel_expense

	empty = {"needs_undo": False}
	if isinstance(trip_expense, str):
		if not trip_expense or not frappe.db.exists("Fleet Trip Expense", trip_expense):
			return empty
		trip_expense = frappe.get_doc("Fleet Trip Expense", trip_expense)

	if not _is_diesel_expense(trip_expense.expense_type or DIESEL_EXPENSE_TYPE):
		return empty

	payable = get_trip_expense_payable_amount(trip_expense)
	outstanding = max(payable - flt(trip_expense.paid_amount), 0)
	was_on_petroapp = (trip_expense.payment_status or "").strip() == "Paid" or (
		payable > 0 and outstanding <= 0 and flt(trip_expense.paid_amount) > 0
	)
	if not was_on_petroapp:
		return empty

	way_bill_name = (trip_expense.way_bill or "").strip()
	if not way_bill_name or not frappe.db.exists("Project Waybill", way_bill_name):
		return empty
	way_bill = frappe.get_doc("Project Waybill", way_bill_name)
	if not project_posts_to_petroapp(way_bill.project):
		return empty

	signed_amount = flt(trip_expense.amount)
	if abs(signed_amount) < 0.005:
		return empty

	is_adjustment = False
	if way_bill.meta.has_field("diesel_adjustments"):
		for row in way_bill.get("diesel_adjustments") or []:
			if (row.trip_expense or "").strip() == trip_expense.name:
				is_adjustment = True
				break

	plate = ""
	if (way_bill.vehicle or "").strip():
		plate = _petroapp_plate(frappe.get_doc("Vehicle", way_bill.vehicle))

	return {
		"needs_undo": True,
		"trip_expense": trip_expense.name,
		"waybill": way_bill.name,
		"vehicle": way_bill.vehicle or "",
		"plate": plate,
		"amount": signed_amount,
		"reverse_amount": flt(-signed_amount),
		"is_adjustment": is_adjustment,
		"journal_entry": (trip_expense.journal_entry or "").strip(),
	}


@frappe.whitelist()
def get_diesel_expense_petroapp_cancel_preview(trip_expense_name):
	trip_expense_name = (trip_expense_name or "").strip()
	if not trip_expense_name:
		return {"needs_undo": False}
	if not frappe.db.exists("Fleet Trip Expense", trip_expense_name):
		frappe.throw(_("Trip Expense {0} not found.").format(trip_expense_name))
	expense = frappe.get_doc("Fleet Trip Expense", trip_expense_name)
	if not expense.has_permission("read"):
		frappe.throw(_("You do not have permission to read this Trip Expense."))
	return _diesel_expense_petroapp_undo_info(expense)


def undo_diesel_expense_on_petroapp(trip_expense) -> None:
	from petroapp.petroapp_integration.client import call

	info = _diesel_expense_petroapp_undo_info(trip_expense)
	if not info.get("needs_undo"):
		return

	if isinstance(trip_expense, str):
		trip_expense = frappe.get_doc("Fleet Trip Expense", trip_expense)

	way_bill = frappe.get_doc("Project Waybill", info["waybill"])
	settings = frappe.get_single("PetroApp Settings")
	if not settings.enabled:
		frappe.throw(_("PetroApp is not enabled. Cannot undo diesel on PetroApp."))

	environment = settings.environment
	reference = {"reference_doctype": "Project Waybill", "reference_name": way_bill.name}
	signed_amount = flt(info["amount"])
	is_adjustment = bool(info.get("is_adjustment"))

	try:
		call(
			environment,
			"update_trip",
			body={
				"current_trip_number": way_bill.name,
				"increase_trip_consumption": flt(-signed_amount),
			},
			**reference,
		)
	except Exception as exc:
		frappe.log_error(title="PetroApp diesel cancel undo", message=frappe.get_traceback())
		frappe.throw(
			_("PetroApp could not undo diesel for {0}: {1}").format(trip_expense.name, exc),
			title=_("PetroApp Undo Failed"),
		)

	if is_adjustment:
		changed = False
		for row in way_bill.get("diesel_adjustments") or []:
			if (row.trip_expense or "").strip() != trip_expense.name:
				continue
			row.status = "Draft"
			if row.meta.has_field("posted_by"):
				row.posted_by = None
			row.journal_entry = None
			row.trip_expense = None
			changed = True
		if changed:
			way_bill.flags.skip_expense_adjustment = True
			way_bill.flags.skip_diesel_adjustment_sync = True
			way_bill.save(ignore_permissions=True)

	way_bill.add_comment(
		"Comment",
		text=_("PetroApp trip consumption reversed by {0} after cancelling {1}.").format(
			flt(-signed_amount), trip_expense.name
		),
	)


def _complete_diesel_adjustment_journal(trip_expense_name: str) -> str | None:
	from fleeto.api.driver_payment import mark_diesel_expense_paid

	trip_expense_name = (trip_expense_name or "").strip()
	if not trip_expense_name:
		return _("Trip Expense is required.")
	try:
		expense = frappe.get_doc("Fleet Trip Expense", trip_expense_name)
		if int(expense.docstatus or 0) == 0 or not (expense.journal_entry or "").strip():
			ensure_diesel_journal_and_submit(trip_expense_name, ignore_diesel_cap=True)
			expense.reload()
	except Exception as exc:
		frappe.log_error(title="Diesel JE after PetroApp adjustment", message=frappe.get_traceback())
		return _("PetroApp accepted {0}, but the journal could not be created: {1}.").format(
			trip_expense_name, exc
		)

	if not mark_diesel_expense_paid(trip_expense_name):
		return _("PetroApp accepted {0}, but the trip expense could not be marked Paid.").format(
			trip_expense_name
		)
	return None


def _post_diesel_adjustment_to_petroapp(way_bill, trip_expense_name: str, signed_amount: float) -> dict:
	from petroapp.petroapp_integration.client import call

	trip_expense_name = (trip_expense_name or "").strip()
	result = {"ok": False, "petroapp_ok": False, "message": None}
	if not trip_expense_name:
		result["message"] = _("Trip Expense is required.")
		return result

	expense = frappe.get_doc("Fleet Trip Expense", trip_expense_name)
	if int(expense.docstatus or 0) == 1 and (expense.journal_entry or "").strip():
		je_error = _complete_diesel_adjustment_journal(trip_expense_name)
		if je_error:
			result["petroapp_ok"] = True
			result["message"] = je_error
			return result
		result["ok"] = True
		result["petroapp_ok"] = True
		return result

	settings = frappe.get_single("PetroApp Settings")
	environment = settings.environment
	reference = {"reference_doctype": "Project Waybill", "reference_name": way_bill.name}
	try:
		call(
			environment,
			"update_trip",
			body={
				"current_trip_number": way_bill.name,
				"increase_trip_consumption": flt(signed_amount),
			},
			**reference,
		)
	except Exception as exc:
		frappe.log_error(title="PetroApp diesel adjustment", message=frappe.get_traceback())
		result["message"] = _(
			"PetroApp was not updated for {0}: {1}. No journal was created."
		).format(trip_expense_name, exc)
		return result

	result["petroapp_ok"] = True
	way_bill.add_comment(
		"Comment",
		text=_("PetroApp trip consumption changed by {0} for {1}.").format(
			flt(signed_amount), trip_expense_name
		),
	)

	je_error = _complete_diesel_adjustment_journal(trip_expense_name)
	if je_error:
		result["message"] = je_error
		return result

	result["ok"] = True
	return result


@frappe.whitelist()
def get_waybill_petroapp_diesel_consumption(waybill_name):
	waybill_name = (waybill_name or "").strip()
	empty = {"exists": False}
	if not waybill_name or not frappe.db.exists("Project Waybill", waybill_name):
		return empty
	way_bill = frappe.get_doc("Project Waybill", waybill_name)
	if not way_bill.has_permission("read"):
		frappe.throw(_("You do not have permission to read this Project Waybill."))
	if not (way_bill.vehicle or "").strip():
		return empty
	settings = frappe.get_single("PetroApp Settings")
	if not settings.enabled:
		return empty
	environment = settings.environment
	reference = {"reference_doctype": "Project Waybill", "reference_name": way_bill.name}
	try:
		row = _petroapp_trip_log_row(environment, way_bill.name, reference)
	except Exception:
		frappe.log_error(title="PetroApp diesel consumption", message=frappe.get_traceback())
		return empty
	if not row:
		return empty
	max_amount = _petroapp_amount(row.get("trip_consumption"))
	if max_amount is None:
		max_amount = _petroapp_amount(row.get("trip_consumption_by_rial"))
	consumed = _petroapp_amount(row.get("current_consumption_by_rial"))
	if consumed is None:
		consumed = _petroapp_amount(row.get("consumed"))
	remaining = _petroapp_amount(row.get("remaining_balance"))
	if remaining is None and max_amount is not None and consumed is not None:
		remaining = flt(max_amount - consumed)
	return {
		"exists": True,
		"trip_number": way_bill.name,
		"max": max_amount,
		"consumed": consumed,
		"remaining": remaining,
	}


def maybe_allocate_diesel_to_petroapp_on_leave(way_bill) -> dict | None:
	if cint(way_bill.get("outsource_transport")):
		return None
	if not project_posts_to_petroapp(way_bill.get("project")):
		return None
	if way_bill.meta.has_field("petroapp_sync_status") and way_bill.petroapp_sync_status == PETROAPP_POSTED:
		return None
	if flt(way_bill.get("total_diesel_cost")) <= 0 or not (way_bill.get("vehicle") or "").strip():
		return None
	return allocate_diesel_to_petroapp(way_bill.name)


def _leave_diesel_adjustment_totals(way_bill):
	pending = [
		item
		for item in _pending_diesel_adjustment_rows(way_bill, include_deferred_route=False)
		if item["kind"] == "draft"
	]
	extra = flt(sum(item["signed"] for item in pending if item["signed"] > 0), 2)
	deduction = flt(sum(-item["signed"] for item in pending if item["signed"] < 0), 2)
	return {
		"pending": pending,
		"extra": extra,
		"deduction": deduction,
		"net_adjustment": flt(extra - deduction, 2),
	}


def _route_diesel_expense(way_bill_name: str):
	from fleeto.api.driver_payment import _diesel_adjustment_expense_names, get_diesel_trip_expenses

	skip = _diesel_adjustment_expense_names(way_bill_name)
	for expense in get_diesel_trip_expenses(way_bill_name):
		if expense.name not in skip:
			return expense
	return None


def _deferred_route_expense_name(way_bill) -> str | None:
	for row in way_bill.get("diesel_adjustments") or []:
		if not _is_deferred_route_diesel_row(row):
			continue
		expense_name = (row.trip_expense or "").strip()
		if expense_name and frappe.db.exists("Fleet Trip Expense", expense_name):
			return expense_name
	return None


def _draft_route_diesel_rows(way_bill):
	rows = []
	for row in way_bill.get("diesel_adjustments") or []:
		if not _is_deferred_route_diesel_row(row):
			continue
		if (row.status or "Draft").strip() == "Posted":
			continue
		if flt(row.amount) <= 0:
			continue
		rows.append(row)
	return rows


def _ensure_leave_diesel_drafts(way_bill):
	batch = []
	route = _route_diesel_expense(way_bill.name)
	diesel_amount = _deferred_route_diesel_amount(way_bill)
	deferred_expense_name = _deferred_route_expense_name(way_bill)
	if deferred_expense_name and (not route or route.name == deferred_expense_name):
		route = frappe.get_doc("Fleet Trip Expense", deferred_expense_name)
	route_expense_name = None
	if diesel_amount > 0:
		if route and int(route.docstatus or 0) == 0 and not (route.journal_entry or "").strip():
			if flt(route.amount) != diesel_amount:
				route.amount = diesel_amount
				route.flags.ignore_permissions = True
				route.flags.ignore_diesel_cap = True
				frappe.flags.ignore_diesel_cap = True
				try:
					route.save(ignore_permissions=True)
				finally:
					frappe.flags.ignore_diesel_cap = False
			route_expense_name = route.name
			batch.append({"expense": route.name, "kind": "route"})
		elif route and int(route.docstatus or 0) == 1:
			route_expense_name = route.name
			batch.append({"expense": route.name, "kind": "route", "already_posted": True})
		elif not route:
			draft = create_diesel_trip_expense_draft(
				way_bill,
				diesel_amount,
				remarks=_("Diesel expense on leave"),
			)
			route_expense_name = draft.name
			batch.append({"expense": draft.name, "kind": "route"})

	route_rows_linked = False
	for row in _draft_route_diesel_rows(way_bill):
		if route_expense_name and (row.trip_expense or "").strip() != route_expense_name:
			row.trip_expense = route_expense_name
			route_rows_linked = True
		if row.meta.has_field("journal_amount"):
			row.journal_amount = flt(flt(row.amount) * DIESEL_JOURNAL_FACTOR, 2)

	adj = _leave_diesel_adjustment_totals(way_bill)
	for item in adj["pending"]:
		row = item["row"]
		signed_amount = item["signed"]
		expense = _reuse_or_create_adjustment_expense(
			way_bill,
			row,
			signed_amount,
			post_to_petroapp=1,
			create_journal=False,
		)
		row.trip_expense = expense.name
		if not (expense.journal_entry or "").strip():
			row.journal_entry = None
		else:
			row.journal_entry = expense.journal_entry
		batch.append(
			{
				"expense": expense.name,
				"kind": "adjustment",
				"row": row.name,
				"signed": signed_amount,
			}
		)

	if adj["pending"] or route_rows_linked or route_expense_name:
		way_bill.flags.skip_expense_adjustment = True
		way_bill.flags.skip_diesel_adjustment_sync = True
		way_bill.save(ignore_permissions=True)

	return batch, adj


def _reuse_or_create_adjustment_expense(
	way_bill, row, signed_amount, *, post_to_petroapp=0, create_journal=False
):
	expense_name = (row.trip_expense or "").strip()
	if expense_name and frappe.db.exists("Fleet Trip Expense", expense_name):
		expense = frappe.get_doc("Fleet Trip Expense", expense_name)
		if int(expense.docstatus or 0) == 0:
			if flt(expense.amount) != flt(signed_amount):
				expense.amount = signed_amount
				expense.flags.ignore_diesel_cap = True
				frappe.flags.ignore_diesel_cap = True
				try:
					expense.save(ignore_permissions=True)
				finally:
					frappe.flags.ignore_diesel_cap = False
			if create_journal:
				return ensure_diesel_journal_and_submit(expense.name, ignore_diesel_cap=True)
			return expense
		if int(expense.docstatus or 0) == 1:
			return expense

	return post_diesel_delta_expense(
		way_bill,
		signed_amount,
		post_to_petroapp=post_to_petroapp,
		added_by=(row.added_by or frappe.session.user or "").strip(),
		create_journal=create_journal,
	)


def _mark_leave_adjustment_rows_posted(way_bill, batch) -> bool:
	changed = False
	for item in batch:
		if item.get("kind") != "adjustment" or not item.get("row"):
			continue
		for row in way_bill.get("diesel_adjustments") or []:
			if row.name != item["row"]:
				continue
			if (row.status or "").strip() != "Posted":
				row.status = "Posted"
				_set_adjustment_posted_by(row)
				changed = True
			if item.get("expense") and (row.trip_expense or "").strip() != item["expense"]:
				row.trip_expense = item["expense"]
				changed = True
			break
	return changed


def _finalize_leave_diesel_journals(way_bill, batch):
	from fleeto.api.driver_payment import mark_diesel_expense_paid

	paid = []
	for item in batch:
		if item.get("already_posted"):
			if mark_diesel_expense_paid(item["expense"]):
				paid.append(item["expense"])
			continue
		expense = ensure_diesel_journal_and_submit(
			item["expense"],
			ignore_diesel_cap=item.get("kind") == "adjustment",
		)
		if item.get("kind") == "adjustment" and item.get("row"):
			for row in way_bill.get("diesel_adjustments") or []:
				if row.name == item["row"]:
					row.status = "Posted"
					_set_adjustment_posted_by(row)
					row.journal_entry = expense.journal_entry
					row.trip_expense = expense.name
					break
		if mark_diesel_expense_paid(expense.name):
			paid.append(expense.name)

	if any(item.get("kind") == "adjustment" for item in batch):
		way_bill.flags.skip_expense_adjustment = True
		way_bill.flags.skip_diesel_adjustment_sync = True
		way_bill.save(ignore_permissions=True)
	return paid


@frappe.whitelist()
def get_petroapp_diesel_allocation_preview(waybill_name):
	wb, settings, plate_formatted, reference = _petroapp_allocation_context(waybill_name)
	snapshot = _petroapp_vehicle_trip_snapshot(settings.environment, plate_formatted, reference)
	diesel_amount = flt(wb.total_diesel_cost)
	current_consumption = flt(snapshot.get("current_consumption"))
	adj = _leave_diesel_adjustment_totals(wb)
	total_amount = flt(diesel_amount + current_consumption + adj["net_adjustment"])
	route = _route_diesel_expense(wb.name)
	return {
		"waybill": wb.name,
		"vehicle": wb.vehicle,
		"plate": plate_formatted,
		"existing_trip_number": snapshot.get("trip_number") or "",
		"current_consumption": current_consumption,
		"diesel_amount": diesel_amount,
		"extra": adj["extra"],
		"deduction": adj["deduction"],
		"net_adjustment": adj["net_adjustment"],
		"total_amount": total_amount,
		"route_diesel_expense": route.name if route else "",
		"route_diesel_posted": bool(route and int(route.docstatus or 0) == 1),
		"pending_adjustment_count": len(adj["pending"]),
	}


@frappe.whitelist()
def _deferred_route_diesel_amount(way_bill) -> float:
	for row in way_bill.get("diesel_adjustments") or []:
		if not _is_deferred_route_diesel_row(row):
			continue
		if (row.status or "Draft").strip() == "Posted":
			continue
		amount = flt(row.amount)
		if amount > 0:
			return amount
	return flt(way_bill.total_diesel_cost)


def allocate_diesel_to_petroapp(waybill_name):
	from petroapp.petroapp_integration.client import call

	wb, settings, plate_formatted, reference = _petroapp_allocation_context(waybill_name)
	snapshot = _petroapp_vehicle_trip_snapshot(settings.environment, plate_formatted, reference)
	diesel_amount = _deferred_route_diesel_amount(wb)
	current_consumption = flt(snapshot.get("current_consumption"))
	batch, adj = _ensure_leave_diesel_drafts(wb)
	wb.reload()
	total_amount = flt(diesel_amount + current_consumption + adj["net_adjustment"])

	start_date = str(wb.posting_date or nowdate())
	if wb.vessel_departure_date:
		end_date = str(wb.vessel_departure_date)
	else:
		end_date = str(add_days(getdate(start_date), 7))

	trip_body = {
		"plate": plate_formatted,
		"trip_number": wb.name,
		"max_trip_consumption_rial": total_amount,
		"start_date": start_date,
		"end_date": end_date,
		"current_consumption": current_consumption,
		"diesel_amount": diesel_amount,
		"extra": adj["extra"],
		"deduction": adj["deduction"],
		"net_adjustment": adj["net_adjustment"],
	}

	try:
		_assert_petroapp_trip_number_free(settings.environment, wb.name, reference)
		response = call(
			settings.environment,
			"insert_trip",
			body={
				"plate": plate_formatted,
				"trip_number": wb.name,
				"max_trip_consumption_rial": total_amount,
				"start_date": start_date,
				"end_date": end_date,
			},
			**reference,
		)
	except Exception as exc:
		_set_petroapp_status(wb, "Failed", str(exc))
		_log_waybill_failure(wb.name, exc, trip_body)
		if not isinstance(exc, frappe.ValidationError):
			frappe.log_error(title="PetroApp Insert Trip", message=frappe.get_traceback())
		raise

	success_msg = response.get("message") or _("Trip has been inserted successfully.")
	_set_petroapp_status(wb, PETROAPP_POSTED, success_msg)
	wb.reload()
	if _mark_leave_adjustment_rows_posted(wb, batch):
		wb.flags.skip_expense_adjustment = True
		wb.flags.skip_diesel_adjustment_sync = True
		wb.save(ignore_permissions=True)
		frappe.db.commit()
		wb.reload()
	try:
		_finalize_leave_diesel_journals(wb, batch)
	except Exception:
		frappe.log_error(title="Failed to post diesel JE after PetroApp", message=frappe.get_traceback())
		frappe.throw(
			_(
				"PetroApp trip was created, but diesel journals could not be posted. "
				"Retry posting journals from Adjustments."
			),
			title=_("Journal After PetroApp Failed"),
		)
	wb.reload()
	route_expense_name = next(
		(item.get("expense") for item in batch if item.get("kind") == "route" and item.get("expense")),
		None,
	)
	if not route_expense_name:
		route_expense_name = _deferred_route_expense_name(wb)
	if _mark_deferred_route_rows_posted(wb, route_expense_name):
		wb.flags.skip_expense_adjustment = True
		wb.flags.skip_diesel_adjustment_sync = True
		wb.save(ignore_permissions=True)
	wb.add_comment(
		"Comment",
		text=(
			f"تم ربط الرحلة بنجاح في PetroApp بمخصص {total_amount} ريال "
			f"(ديزل {diesel_amount} + إضافي {adj['extra']} - خصم {adj['deduction']} "
			f"+ استهلاك سابق {current_consumption}) "
			f"للمركبة {plate_formatted}."
		),
	)
	return {
		"status": "success",
		"message": success_msg,
		"current_consumption": current_consumption,
		"diesel_amount": diesel_amount,
		"extra": adj["extra"],
		"deduction": adj["deduction"],
		"net_adjustment": adj["net_adjustment"],
		"total_amount": total_amount,
	}


def _petroapp_allocation_context(waybill_name, *, require_diesel=True):
	wb = frappe.get_doc("Project Waybill", waybill_name)
	if wb.meta.has_field("petroapp_sync_status") and wb.petroapp_sync_status == PETROAPP_POSTED:
		frappe.throw(_("Diesel posted to PetroApp"))
	if not project_posts_to_petroapp(wb.project):
		frappe.throw(_("Post to PetroApp is not enabled for this project."))
	adj = _leave_diesel_adjustment_totals(wb)
	has_pending_adj = bool(adj["pending"])
	diesel_amount = flt(wb.total_diesel_cost)
	if require_diesel and diesel_amount <= 0 and not has_pending_adj:
		frappe.throw(_("يرجى تحديد قيمة مخصص الديزل (Total Diesel Cost)."))
	if not wb.vehicle:
		frappe.throw(_("يجب تحديد المركبة (Vehicle) في البوليصة أولاً."))

	settings = frappe.get_single("PetroApp Settings")
	if not settings.enabled:
		frappe.throw(_("تكامل PetroApp غير مفعّل في الإعدادات."))

	vehicle_doc = frappe.get_doc("Vehicle", wb.vehicle)
	plate_formatted = _petroapp_plate(vehicle_doc)
	reference = {"reference_doctype": "Project Waybill", "reference_name": wb.name}
	return wb, settings, plate_formatted, reference


def _petroapp_vehicle_trip_snapshot(environment, plate, reference):
	from petroapp.petroapp_integration.client import call

	vehicle = _require_petroapp_vehicle(environment, plate, reference)
	trip_number = _active_trip_number(vehicle)
	if not trip_number:
		return {"trip_number": "", "current_consumption": 0.0, "vehicle": vehicle}

	trip_log = call(
		environment,
		"get_vehicles_trip_log",
		query={"page": 1, "trip_number": trip_number},
		record=False,
		**reference,
	)
	current_consumption = 0.0
	for row in _petroapp_rows(trip_log):
		if str(row.get("trip_number") or "").strip() == trip_number:
			current_consumption = flt(row.get("current_consumption_by_rial"))
			break
	return {
		"trip_number": trip_number,
		"current_consumption": current_consumption,
		"vehicle": vehicle,
	}


def _petroapp_amount(value):
	if value is None or value == "":
		return None
	return flt(value)


def _petroapp_trip_log_row(environment, trip_number, reference):
	from petroapp.petroapp_integration.client import call

	trip_number = str(trip_number or "").strip()
	if not trip_number:
		return None
	trip_log = call(
		environment,
		"get_vehicles_trip_log",
		query={"page": 1, "trip_number": trip_number},
		record=False,
		**reference,
	)
	for row in _petroapp_rows(trip_log):
		if str(row.get("trip_number") or "").strip() == trip_number:
			return row
	return None


def _assert_petroapp_trip_number_free(environment, trip_number, reference):
	if _petroapp_trip_log_row(environment, trip_number, reference):
		frappe.throw(
			_("A PetroApp trip already exists for {0}").format(trip_number),
			exc=frappe.ValidationError,
		)


def _require_petroapp_vehicle(environment, plate, reference):
	from petroapp.petroapp_integration.client import call

	plate = str(plate or "").strip()
	if not plate:
		frappe.throw(_("This vehicle has no plate to look up in PetroApp."), exc=frappe.ValidationError)
	vehicles = call(
		environment,
		"get_vehicles",
		query={"page": 1, "plate": plate},
		record=False,
		**reference,
	)
	wanted = _plate_key(plate)
	for row in _petroapp_rows(vehicles):
		keys = (
			_plate_key(_vehicle_plate(row)),
			_plate_key(row.get("structure_no")),
		)
		if wanted and wanted in keys:
			return row
	frappe.throw(_("Vehicle {0} was not found in PetroApp.").format(plate), exc=frappe.ValidationError)


def _petroapp_plate(vehicle_doc):
	custom = str(getattr(vehicle_doc, "custom_petroapp_plate", None) or "").strip()
	if custom:
		return custom
	return _site_plate_to_petroapp(vehicle_doc.license_plate)


def _site_plate_to_petroapp(license_plate):
	compact = re.sub(r"[\s\-]+", "", str(license_plate or "")).upper()
	match = re.fullmatch(r"(\d+)([A-Z]+)", compact)
	if match:
		compact = match.group(2) + match.group(1)
	return " ".join(compact)


def _log_waybill_failure(waybill_name, exc, body):
	try:
		from petroapp.petroapp_integration.log import record_request

		record_request(
			{
				"status": "Failed",
				"environment": frappe.db.get_value("PetroApp Settings", "PetroApp Settings", "environment")
				or "",
				"operation": "insert_trip",
				"http_method": "POST",
				"endpoint": "insert_trip",
				"error_message": str(exc),
				"reference_doctype": "Project Waybill",
				"reference_name": waybill_name,
				"request_body": {"body": body},
			}
		)
	except Exception:
		frappe.logger("petroapp").exception("PetroApp waybill log failed")


def _vehicle_plate(row):
	parts = [row.get("english_plate_letter"), row.get("english_plate_number")]
	return " ".join(str(part).strip() for part in parts if str(part or "").strip())


def _plate_key(value):
	compact = re.sub(r"[\s\-]+", "", str(value or "")).upper()
	match = re.fullmatch(r"(\d+)([A-Z]+)", compact)
	if match:
		return match.group(2) + match.group(1)
	return compact


def _petroapp_rows(payload):
	data = (payload or {}).get("data")
	if isinstance(data, dict):
		rows = data.get("data")
		return rows if isinstance(rows, list) else []
	if isinstance(data, list):
		return data
	return []


def _active_trip_number(row):
	method = str(row.get("consumption_method") or "").strip().lower()
	trip_number = str(row.get("trip_number") or "").strip()
	if trip_number.lower() in {"", "null", "none"}:
		return ""
	if method == "has a trip":
		return trip_number
	return ""


def _set_petroapp_status(waybill, status, message):
	if not waybill.meta.has_field("petroapp_sync_status"):
		return
	waybill.db_set("petroapp_sync_status", status)
	if waybill.meta.has_field("petroapp_response_message"):
		waybill.db_set("petroapp_response_message", str(message or "")[:500])
	if status == PETROAPP_POSTED and waybill.meta.has_field("petroapp_synced_on"):
		waybill.db_set("petroapp_synced_on", now_datetime())
	frappe.db.commit()
