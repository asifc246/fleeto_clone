import frappe


def after_migrate():
	_rename_eir_gate_in_time()


def _rename_eir_gate_in_time():
	if not frappe.db.exists("DocType", "EIR"):
		return
	if not frappe.db.has_column("EIR", "date_and_time"):
		return
	if frappe.db.has_column("EIR", "gate_in_time"):
		frappe.db.sql(
			"""
			update `tabEIR`
			set gate_in_time = date_and_time
			where ifnull(gate_in_time, '') = '' and ifnull(date_and_time, '') != ''
			"""
		)
		return

	from frappe.model.utils.rename_field import rename_field

	frappe.reload_doc("fleeto", "doctype", "eir", force=True)
	rename_field("EIR", "date_and_time", "gate_in_time")
