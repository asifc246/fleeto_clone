import frappe


def execute():
	if not frappe.db.exists("DocType", "Way Bill"):
		return
	if frappe.db.get_value("DocType", "Way Bill", "module") != "fleeto":
		return
	frappe.rename_doc("DocType", "Way Bill", "Project Waybill", force=True)
