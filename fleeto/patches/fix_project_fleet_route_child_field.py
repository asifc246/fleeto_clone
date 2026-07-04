import frappe

PROJECT_ROUTE_FIELD = "Project-custom_route_type_list"
FLEET_ROUTE_DOCTYPE = "Fleet Route"
LEGACY_ROUTE_DOCTYPE = "Route"


def execute():
	if not _fix_project_route_child_options():
		return

	frappe.clear_cache(doctype="Project")
	frappe.clear_cache(doctype="Custom Field")


def _fix_project_route_child_options() -> bool:
	"""Point Project route child table at Fleet Route, not WOM/master Route."""
	if not frappe.db.exists("Custom Field", PROJECT_ROUTE_FIELD):
		return False

	if not frappe.db.exists("DocType", FLEET_ROUTE_DOCTYPE):
		frappe.log_error(
			title="Fleet Route DocType missing",
			message="Cannot fix Project-custom_route_type_list because Fleet Route is not installed.",
		)
		return False

	options = (frappe.db.get_value("Custom Field", PROJECT_ROUTE_FIELD, "options") or "").strip()
	if options == FLEET_ROUTE_DOCTYPE:
		return False

	frappe.db.set_value("Custom Field", PROJECT_ROUTE_FIELD, "options", FLEET_ROUTE_DOCTYPE)

	if options == LEGACY_ROUTE_DOCTYPE:
		frappe.log_error(
			title="Fixed Project route child field",
			message=(
				"Updated Project-custom_route_type_list from Route to Fleet Route. "
				"WOM Route is a master DocType and cannot be used as a Project child table."
			),
		)

	return True
