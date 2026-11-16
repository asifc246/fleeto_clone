import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from fleeto.api.trip_expense import DIESEL_JOURNAL_FACTOR

DIESEL_TRIP_AMOUNT_TYPE = "Route Diesel"
ROUTE_DIESEL_DEFERRED_REMARK = "Route diesel deferred from Leave"
MANUAL_TYPES = {"Extra", "Deduction"}


class WaybillDieselAdjustment(Document):
	def validate(self):
		amount = flt(self.amount)
		if amount > 0:
			self.journal_amount = flt(amount * DIESEL_JOURNAL_FACTOR, 2)
		else:
			self.journal_amount = 0

		adjustment_type = (self.adjustment_type or "").strip()
		remarks = (self.remarks or "").strip()
		if adjustment_type == DIESEL_TRIP_AMOUNT_TYPE:
			if not remarks.startswith(ROUTE_DIESEL_DEFERRED_REMARK):
				frappe.throw(
					_("Route Diesel is set automatically when Leave diesel is deferred."),
					title=_("Invalid Type"),
				)
		elif adjustment_type and adjustment_type not in MANUAL_TYPES:
			frappe.throw(
				_("Type must be Extra or Deduction."),
				title=_("Invalid Type"),
			)
