# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

# import frappe
from frappe.model.document import Document


class ActivityDescription(Document):
	def before_insert(self):
		if not self.activity_name and self.activity:
			self.activity_name = self.activity