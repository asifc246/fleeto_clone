import frappe
from frappe import _
from frappe.utils import cint

from fleeto.fleeto.doctype.eir.eir import _next_out_match_sql, bay_span


@frappe.whitelist()
def get_yard_map(yard=None):
	if not frappe.has_permission("EIR", "read"):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	yard = (yard or "").strip()
	if not yard or not frappe.db.exists("DocType", "Yard Block"):
		return {"blocks": [], "occupied": [], "unslotted": []}
	if not frappe.db.has_column("Yard Block", "row_count"):
		return {"blocks": [], "occupied": [], "unslotted": []}

	blocks = frappe.get_all(
		"Yard Block",
		filters={"yard": yard},
		fields=["name", "block_code", "row_count", "bay_count", "max_tier"],
		order_by="block_code asc",
	)
	occupied = []
	unslotted = []
	if frappe.db.has_column("EIR", "yard_row"):
		rows = frappe.db.sql(
			f"""
			select
				e.name,
				e.container_number,
				e.customer,
				e.container_type,
				e.yard_location,
				e.yard_block,
				e.yard_row,
				e.yard_bay,
				e.yard_tier
			from `tabEIR` e
			where e.yard = %(yard)s
				and e.gate_pass_type = 'IN'
				and e.docstatus = 1
				and not exists (
					select 1
					from `tabEIR` o
					where {_next_out_match_sql("e", "o")}
				)
			order by e.yard_block asc, e.yard_row asc, e.yard_bay asc, e.yard_tier asc
			""",
			{"yard": yard},
			as_dict=True,
		)
		for row in rows:
			row.bay_span = bay_span(row.container_type)
			if row.yard_block and cint(row.yard_row) and cint(row.yard_bay) and cint(row.yard_tier):
				occupied.append(row)
			else:
				unslotted.append(row)
	return {"blocks": blocks, "occupied": occupied, "unslotted": unslotted}
