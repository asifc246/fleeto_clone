import frappe
from frappe import _
from frappe.model.document import Document


class TransportRoute(Document):
	def validate(self):
		self.route_name = (self.route_name or "").strip()
		if not self.route_name:
			frappe.throw(_("Route Name is required."))

		if self.name != self.route_name and frappe.db.exists("Transport Route", self.route_name):
			frappe.throw(_("Route {0} already exists.").format(self.route_name))

		if frappe.db.exists(
			"Transport Route",
			{"route_name": self.route_name, "name": ["not in", [self.name, self.route_name]]},
		):
			frappe.throw(_("Route {0} already exists.").format(self.route_name))
