import frappe


def execute():
	if not frappe.db.exists("DocType", "Trip Expense"):
		return
	if frappe.db.get_value("DocType", "Trip Expense", "module") != "fleeto":
		return
	frappe.rename_doc("DocType", "Trip Expense", "Fleet Trip Expense", force=True)
