# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class FleetoSettings(Document):
	def validate(self):
		self._validate_driver_payment_accounts()

	def _validate_driver_payment_accounts(self):
		seen = set()
		for row in self.get("driver_bank_mappings") or []:
			company = (row.company or "").strip()
			project = (row.project or "").strip()
			if not company:
				continue
			key = (company, project)
			if key in seen:
				label = f"{company} / {project}" if project else company
				frappe.throw(
					_("Duplicate Driver Payment Account mapping for {0}.").format(label),
					title=_("Duplicate Mapping"),
				)
			seen.add(key)
