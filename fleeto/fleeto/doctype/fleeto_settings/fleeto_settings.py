# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class FleetoSettings(Document):
	def validate(self):
		self._validate_expense_accrual_mappings()
		self._validate_customer_invoice_account_mappings()

	def _validate_customer_invoice_account_mappings(self):
		seen = set()
		for row in self.get("customer_invoice_account_mappings") or []:
			company = (row.company or "").strip()
			if not company:
				continue
			if company in seen:
				frappe.throw(
					_("Duplicate Customer Invoice account mapping for company {0}.").format(company),
					title=_("Duplicate Mapping"),
				)
			seen.add(company)
			self._validate_account_belongs_to_company(
				row.debit_account, company, _("Invalid Debit Account")
			)
			self._validate_account_belongs_to_company(
				row.credit_account, company, _("Invalid Credit Account")
			)

	def _validate_account_belongs_to_company(self, account, company, title):
		account = (account or "").strip()
		company = (company or "").strip()
		if not account:
			return

		account_company = frappe.db.get_value("Account", account, "company")
		if account_company != company:
			frappe.throw(
				_("Account {0} does not belong to company {1}.").format(account, company),
				title=title,
			)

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
