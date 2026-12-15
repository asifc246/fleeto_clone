import frappe
from frappe import _
from frappe.model.document import Document

TRIP_AMOUNT_TYPE = "Route Trip"
TRIP_MONEY_DEFERRED_REMARK_PREFIX = "Trip money deferred from"
TRIP_MONEY_DEFERRED_REMARK = "Trip money deferred from Arrive"
MANUAL_TYPES = {"Extra", "Deduction"}


class WaybillTripMoneyAdjustment(Document):
	def validate(self):
		adjustment_type = (self.adjustment_type or "").strip()
		remarks = (self.remarks or "").strip()
		if adjustment_type == TRIP_AMOUNT_TYPE:
			if not remarks.startswith(TRIP_MONEY_DEFERRED_REMARK_PREFIX):
				frappe.throw(
					_("Route Trip is set automatically when trip money is deferred."),
					title=_("Invalid Type"),
				)
		elif adjustment_type and adjustment_type not in MANUAL_TYPES:
			frappe.throw(
				_("Type must be Extra or Deduction."),
				title=_("Invalid Type"),
			)
