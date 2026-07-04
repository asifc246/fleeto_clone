import json

import frappe

FIELDS_TO_REMOVE = (
	"Project-custom_route_type_list",
	"Project-custom_route",
)


def execute():
	_log_orphaned_fleet_route_rows()

	for name in FIELDS_TO_REMOVE:
		if frappe.db.exists("Custom Field", name):
			frappe.delete_doc("Custom Field", name, force=1, ignore_permissions=True)

	_update_project_field_order()
	frappe.clear_cache(doctype="Project")
	frappe.clear_cache(doctype="Custom Field")


def _log_orphaned_fleet_route_rows():
	if not frappe.db.table_exists("tabFleet Route"):
		return
	if not frappe.db.has_column("tabFleet Route", "parenttype"):
		return

	count = frappe.db.count("Fleet Route", {"parenttype": "Project"})
	if count:
		frappe.log_error(
			title="Removed unused Project route child fields",
			message=(
				f"Deleted Project-custom_route_type_list and Project-custom_route. "
				f"{count} Fleet Route child row(s) on Project are now orphaned (unused)."
			),
		)


def _update_project_field_order():
	property_setter_name = "Project-main-field_order"
	if not frappe.db.exists("Property Setter", property_setter_name):
		return

	value = frappe.db.get_value("Property Setter", property_setter_name, "value")
	if not value:
		return

	try:
		field_order = json.loads(value)
	except (TypeError, ValueError):
		return

	removed = {"custom_route", "custom_route_type_list"}
	updated = [fieldname for fieldname in field_order if fieldname not in removed]
	if updated == field_order:
		return

	frappe.db.set_value("Property Setter", property_setter_name, "value", json.dumps(updated))
