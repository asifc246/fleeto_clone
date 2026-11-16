# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, now_datetime

from fleeto.api.driver_payment import get_payment_entry_for_trip_expense, validate_trip_expense_cap
from fleeto.api.trip_expense import assert_waybill_allows_trip_expenses, get_expense_accrual_accounts


class FleetTripExpense(Document):
	def validate(self):
		self._validate_amount()
		self._sync_from_way_bill()
		self._validate_outsource_transport()
		self._validate_expense_type_mapping()
		self._validate_trip_expense_cap()
		self._sync_payment_amounts()
		self._sync_status_from_docstatus()
		self._validate_no_edit_after_submit()

	def before_insert(self):
		if not (self.made_by or "").strip():
			self.made_by = frappe.session.user
		if not self.made_on:
			self.made_on = now_datetime()

	def on_submit(self):
		self._validate_journal_entry_exists_for_submit()
		self.db_set("status", "Posted", update_modified=False)

	def before_cancel(self):
		self._validate_no_submitted_payment_entry()
		self._undo_petroapp_diesel_post()

	def on_cancel(self):
		self._cancel_linked_journal_entry()
		self.db_set(
			{
				"status": "Cancelled",
				"outstanding_amount": 0,
				"payment_entry": None,
				"cancelled_by": frappe.session.user,
				"cancelled_on": now_datetime(),
			},
			update_modified=False,
		)

	def _undo_petroapp_diesel_post(self):
		if (self.expense_type or "").strip() != "Diesel":
			return
		from fleeto.fleeto.doctype.project_waybill.project_waybill import (
			undo_diesel_expense_on_petroapp,
		)

		undo_diesel_expense_on_petroapp(self)

	def _validate_amount(self):
		amount = flt(self.amount)
		expense_type = (self.expense_type or "").strip()
		allows_negative = expense_type in ("Diesel", "Trip Money")
		if amount == 0 or (amount < 0 and not allows_negative):
			frappe.throw(_("Trip Expense amount must be greater than zero."))

	def _sync_from_way_bill(self):
		if not self.way_bill:
			return
		if not frappe.db.exists("Project Waybill", self.way_bill):
			frappe.throw(_("Project Waybill {0} not found.").format(self.way_bill))

		way_bill = frappe.get_doc("Project Waybill", self.way_bill)
		self.company = self.company or way_bill.company
		self.currency = self.currency or frappe.db.get_value("Company", self.company, "default_currency")
		self.driver = way_bill.driver
		self.vehicle = way_bill.vehicle
		self.project = way_bill.project

	def _validate_outsource_transport(self):
		if not self.way_bill:
			return
		assert_waybill_allows_trip_expenses(
			frappe._dict(
				name=self.way_bill,
				outsource_transport=cint(
					frappe.db.get_value("Project Waybill", self.way_bill, "outsource_transport")
				),
			)
		)

	def _validate_expense_type_mapping(self):
		if not (self.company or "").strip():
			frappe.throw(_("Company is required."))
		get_expense_accrual_accounts(self.company, self.expense_type)

	def _validate_trip_expense_cap(self):
		if not self.way_bill or self.flags.get("ignore_diesel_cap") or frappe.flags.get("ignore_diesel_cap"):
			return
		validate_trip_expense_cap(
			self.way_bill,
			self.amount,
			self.expense_type,
			exclude_name=None if self.is_new() else self.name,
		)

	def _sync_payment_amounts(self):
		from fleeto.api.trip_expense import payment_status_for_expense_type

		self.outstanding_amount = max(flt(self.amount) - flt(self.paid_amount), 0)
		self.payment_status = payment_status_for_expense_type(
			self.expense_type, self.paid_amount, self.outstanding_amount
		)

	def _sync_status_from_docstatus(self):
		status_by_docstatus = {0: "Draft", 1: "Posted", 2: "Cancelled"}
		self.status = status_by_docstatus.get(int(self.docstatus or 0), self.status or "Draft")

	def _validate_no_edit_after_submit(self):
		if self.is_new():
			return
		previous_doc = self.get_doc_before_save()
		if not previous_doc or int(previous_doc.docstatus or 0) != 1:
			return
		if int(self.docstatus or 0) == 2:
			return
		frappe.throw(
			_("Trip Expense cannot be edited after submission."),
			title=_("Read Only Document"),
		)

	def _cancel_linked_journal_entry(self):
		journal_entry_name = (self.journal_entry or "").strip()
		if not journal_entry_name or not frappe.db.exists("Journal Entry", journal_entry_name):
			return

		from fleeto.api.trip_expense import unlink_diesel_adjustment_refs

		unlink_diesel_adjustment_refs(trip_expense_name=self.name, journal_entry=journal_entry_name)
		self.db_set("journal_entry", None, update_modified=False)

		journal_entry = frappe.get_doc("Journal Entry", journal_entry_name)
		journal_entry.flags.ignore_permissions = True
		if int(journal_entry.docstatus or 0) == 1:
			journal_entry.cancel()
		elif int(journal_entry.docstatus or 0) == 0:
			journal_entry.delete()

	def _validate_no_submitted_payment_entry(self):
		payment_entry_name = get_payment_entry_for_trip_expense(self.name)
		if not payment_entry_name:
			return
		if int(frappe.db.get_value("Payment Entry", payment_entry_name, "docstatus") or 0) == 1:
			frappe.throw(
				_("Cancel Payment Entry {0} from this Trip Expense before cancelling the expense.").format(
					payment_entry_name
				),
				title=_("Payment Entry Linked"),
			)

	def _validate_journal_entry_exists_for_submit(self):
		way_bill_name = (self.way_bill or "").strip()
		if not way_bill_name:
			frappe.throw(_("Project Waybill is required before submitting Trip Expense."))

		way_bill_docstatus = int(frappe.db.get_value("Project Waybill", way_bill_name, "docstatus") or 0)
		if way_bill_docstatus != 1:
			frappe.throw(_("Trip Expense cannot be submitted unless linked Project Waybill is submitted."))

		journal_entry_name = (self.journal_entry or "").strip()
		if not journal_entry_name:
			frappe.throw(
				_("Trip Expense cannot be submitted unless a Journal Entry is created and submitted."),
				title=_("Journal Entry Required"),
			)
		if not frappe.db.exists("Journal Entry", journal_entry_name):
			frappe.throw(
				_("Linked Journal Entry {0} was not found.").format(journal_entry_name),
				title=_("Journal Entry Required"),
			)
		if int(frappe.db.get_value("Journal Entry", journal_entry_name, "docstatus") or 0) != 1:
			frappe.throw(
				_("Trip Expense cannot be submitted unless linked Journal Entry is submitted."),
				title=_("Journal Entry Required"),
			)
