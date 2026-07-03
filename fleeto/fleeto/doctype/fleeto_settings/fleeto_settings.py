# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class FleetoSettings(Document):
	def validate(self):
		self._validate_expense_accrual_mappings()

	def _validate_expense_accrual_mappings(self):
		seen = set()
		for row in self.get("expense_accrual_mappings") or []:
			company = (row.company or "").strip()
			expense_type = (row.expense_type or "").strip()
			if not company or not expense_type:
				continue
			key = (company, expense_type.lower())
			if key in seen:
				frappe.throw(
					_("Duplicate Expense Accrual mapping for {0} / {1}.").format(company, expense_type),
					title=_("Duplicate Mapping"),
				)
			seen.add(key)
