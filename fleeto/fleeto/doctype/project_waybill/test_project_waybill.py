# Copyright (c) 2026, atta and Contributors
# See license.txt

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from fleeto.api.project_waybill import (
	WAY_BILL_CANCELED_STATUS,
	get_allowed_way_bill_statuses,
	get_next_way_bill_status,
	is_terminal_way_bill_status,
	validate_way_bill_status_transition,
)
from fleeto.api.truck_driver_assign import (
	_get_assigned_driver_ids,
	_way_bill_has_fleet_scope,
	get_way_bill_scope_from_customer,
	get_way_bill_scope_from_project,
)


class TestWayBill(FrappeTestCase):
	def test_next_status_from_create(self):
		self.assertEqual(get_next_way_bill_status("Create"), "Loading")

	def test_next_status_from_leave(self):
		self.assertEqual(get_next_way_bill_status("Leave"), "Arrive")
		self.assertEqual(get_next_way_bill_status("Arrive"), "Delivered")

	def test_terminal_status_has_no_next(self):
		self.assertIsNone(get_next_way_bill_status("Delivered"))
		self.assertIsNone(get_next_way_bill_status("Canceled"))

	def test_allowed_statuses_from_create(self):
		self.assertEqual(get_allowed_way_bill_statuses("Create"), ["Create", "Loading"])

	def test_allowed_statuses_from_delivered(self):
		self.assertEqual(get_allowed_way_bill_statuses("Delivered"), ["Delivered"])

	def test_draft_status_is_forced_to_create(self):
		way_bill = frappe._dict({"is_new": lambda: False, "status": "Leave", "docstatus": 0})
		validate_way_bill_status_transition(way_bill)
		self.assertEqual(way_bill.status, "Create")

	def test_cancelled_doc_status_is_forced_to_canceled(self):
		way_bill = frappe._dict({"is_new": lambda: False, "status": "Leave", "docstatus": 2})
		validate_way_bill_status_transition(way_bill)
		self.assertEqual(way_bill.status, WAY_BILL_CANCELED_STATUS)

	def test_blocks_skip_forward_transition(self):
		way_bill = frappe._dict({"is_new": lambda: False, "status": "Leave", "docstatus": 1})
		previous = frappe._dict({"status": "Create"})
		way_bill.get_doc_before_save = lambda: previous

		with self.assertRaises(frappe.ValidationError):
			validate_way_bill_status_transition(way_bill)

	def test_allows_forward_transition(self):
		way_bill = frappe._dict({"is_new": lambda: False, "status": "Loading", "docstatus": 1})
		previous = frappe._dict({"status": "Create"})
		way_bill.get_doc_before_save = lambda: previous

		validate_way_bill_status_transition(way_bill)

	def test_blocks_backward_transition(self):
		way_bill = frappe._dict({"is_new": lambda: False, "status": "Create", "docstatus": 1})
		previous = frappe._dict({"status": "Loading"})
		way_bill.get_doc_before_save = lambda: previous

		with self.assertRaises(frappe.ValidationError):
			validate_way_bill_status_transition(way_bill)

	def test_legacy_cancel_is_terminal(self):
		self.assertTrue(is_terminal_way_bill_status("Cancel"))
		self.assertTrue(is_terminal_way_bill_status("Canceled"))

	def test_legacy_cancel_normalizes_to_canceled(self):
		self.assertIsNone(get_next_way_bill_status("Cancel"))

	def test_way_bill_fleet_scope_requires_project_and_customer(self):
		self.assertFalse(_way_bill_has_fleet_scope(project="PROJ-1"))
		self.assertFalse(_way_bill_has_fleet_scope(customer="CUST-1"))
		self.assertTrue(_way_bill_has_fleet_scope(project="PROJ-1", customer="CUST-1"))

	def test_get_way_bill_scope_from_project(self):
		with patch.object(
			frappe,
			"get_all",
			return_value=[frappe._dict(customer="CUST-1", company="Test Company")],
		):
			result = get_way_bill_scope_from_project("PROJ-1")

		self.assertEqual(result["customer"], "CUST-1")
		self.assertEqual(result["company"], "Test Company")

	def test_get_way_bill_scope_from_customer(self):
		with patch.object(
			frappe,
			"get_all",
			return_value=[frappe._dict(project="PROJ-1", company="Test Company")],
		):
			result = get_way_bill_scope_from_customer("CUST-1")

		self.assertEqual(result["project"], "PROJ-1")
		self.assertEqual(result["company"], "Test Company")

	def test_assigned_drivers_empty_without_project_and_customer(self):
		self.assertEqual(_get_assigned_driver_ids(project="PROJ-1"), [])
		self.assertEqual(_get_assigned_driver_ids(customer="CUST-1"), [])
