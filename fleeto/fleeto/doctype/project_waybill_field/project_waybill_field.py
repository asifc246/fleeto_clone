# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class ProjectWaybillField(Document):
	pass

@frappe.whitelist()
def sync_project_waybill_fields():
    meta = frappe.get_meta("Project Waybill")
    
    # Exclude system and layout-only breaks
    excluded_fields = {"naming_series", "amended_from"}
    excluded_types = {"Column Break"}

    count = 0
    for df in meta.fields:
        if not df.fieldname or df.fieldname in excluded_fields or df.fieldtype in excluded_types:
            continue

        label_prefix = f"[{df.fieldtype}] " if df.fieldtype in ["Section Break", "Tab Break", "Table"] else ""
        display_label = f"{label_prefix}{df.label or df.fieldname} ({df.fieldname})"

        if not frappe.db.exists("Project Waybill Field", df.fieldname):
            doc = frappe.get_doc({
                "doctype": "Project Waybill Field",
                "field_name": df.fieldname,
                "field_label": display_label
            })
            doc.insert(ignore_permissions=True)
            count += 1

    frappe.db.commit()
    return count