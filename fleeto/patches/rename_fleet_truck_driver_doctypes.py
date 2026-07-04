import frappe

RENAMES = (
	("Truck Driver Assignment Item", "Fleet Truck Driver Assignment Item"),
	("Truck Driver Assign", "Fleet Truck Driver Assign"),
	("Route", "Fleet Route"),
)


def execute():
	for old_name, new_name in RENAMES:
		if not frappe.db.exists("DocType", old_name):
			continue
		if frappe.db.get_value("DocType", old_name, "module") != "fleeto":
			continue
		frappe.rename_doc("DocType", old_name, new_name, force=True)

	if frappe.db.table_exists("Fleet Truck Driver Assignment Item"):
		frappe.db.sql(
			"""
			UPDATE `tabFleet Truck Driver Assignment Item`
			SET parenttype = 'Fleet Truck Driver Assign'
			WHERE parenttype = 'Truck Driver Assign'
			"""
		)
