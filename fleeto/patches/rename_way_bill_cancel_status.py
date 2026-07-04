import frappe


def execute():
	frappe.db.sql(
		"""
		UPDATE `tabProject Waybill`
		SET status = 'Canceled'
		WHERE status = 'Cancel'
		"""
	)
