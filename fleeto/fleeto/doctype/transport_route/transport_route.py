import re

import frappe
from frappe import _
from frappe.model.document import Document

ROUTE_NAME_PATTERN = re.compile(r"^[A-Z0-9]+(?:[ -][A-Z0-9]+)*(?: / [A-Z0-9]+(?:[ -][A-Z0-9]+)*)+$")


class TransportRoute(Document):
	def validate(self):
		self.route_name = (self.route_name or "").strip()
		if not self.route_name:
			frappe.throw(_("Route Name is required."))
		if not ROUTE_NAME_PATTERN.fullmatch(self.route_name):
			frappe.throw(
				_(
					"Route Name must be like {0} "
					"(uppercase letters, numbers, spaces, or hyphens in each leg, "
					"joined by space-slash-space; two or more legs)."
				).format("JEDDAH / TAIF / RIYADH"),
				title=_("Invalid Route Name"),
			)

		if self.name != self.route_name and frappe.db.exists("Transport Route", self.route_name):
			frappe.throw(_("Route {0} already exists.").format(self.route_name))

		if frappe.db.exists(
			"Transport Route",
			{"route_name": self.route_name, "name": ["not in", [self.name, self.route_name]]},
		):
			frappe.throw(_("Route {0} already exists.").format(self.route_name))

		self.loading = (self.loading or "").strip()
		self.off_loading = (self.off_loading or "").strip()
