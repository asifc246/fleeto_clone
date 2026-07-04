import frappe

PROJECT_ROUTE_FIELD = "Project-custom_route_type_list"
FLEET_ROUTE_DOCTYPE = "Fleet Route"


def execute():
	_fix_project_route_child_options()
	frappe.clear_cache(doctype="Project")


def _fix_project_route_child_options():
	"""Point Project route child table at Fleet Route, not WOM/master Route."""
	if not frappe.db.exists("Custom Field", PROJECT_ROUTE_FIELD):
		return

	options = (frappe.db.get_value("Custom Field", PROJECT_ROUTE_FIELD, "options") or "").strip()
	if options == FLEET_ROUTE_DOCTYPE:
		return

	if options in ("Route", ""):
		frappe.db.set_value("Custom Field", PROJECT_ROUTE_FIELD, "options", FLEET_ROUTE_DOCTYPE)
		return

	if not frappe.db.exists("DocType", FLEET_ROUTE_DOCTYPE):
		return

	frappe.db.set_value("Custom Field", PROJECT_ROUTE_FIELD, "options", FLEET_ROUTE_DOCTYPE)
