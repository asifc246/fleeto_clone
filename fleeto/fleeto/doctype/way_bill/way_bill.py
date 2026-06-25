# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe.utils import flt

from fleeto.api.trip_expense import fetch_trip_expenses_for_way_bill


class WayBill(Document):
	def validate(self):
		self._set_default_company()

	def _set_default_company(self):
		if self.company:
			return
		default_company = frappe.defaults.get_user_default("Company")
		if default_company:
			self.company = default_company

	@frappe.whitelist()
	def get_trip_expenses_html(self):
		expenses = fetch_trip_expenses_for_way_bill(self.name)
		total_amount = sum(flt(row.amount) for row in expenses if (row.status or "").strip() == "Posted")
		currency = frappe.db.get_value("Company", self.company, "default_currency") if self.company else None

		return frappe.render_template(
			"fleeto/fleeto/doctype/way_bill/trip_expenses.html",
			{
				"expenses": expenses,
				"total_amount": total_amount,
				"currency": currency,
			},
		)
