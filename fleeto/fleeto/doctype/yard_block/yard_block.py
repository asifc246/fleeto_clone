# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint


class YardBlock(Document):
	def validate(self):
		self.block_code = (self.block_code or "").strip()
		for fieldname in ("row_count", "bay_count", "max_tier"):
			if cint(self.get(fieldname)) < 1:
				frappe.throw(_("{0} must be at least 1.").format(self.meta.get_label(fieldname)))
