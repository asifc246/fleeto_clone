import frappe


def execute():
	frappe.db.sql(
		"""
		UPDATE `tabWay Bill`
		SET status = 'Canceled'
		WHERE status = 'Cancel'
		"""
	)
