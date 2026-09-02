# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class ProjectSalesOrderField(Document):
	pass

@frappe.whitelist()
def sync_sales_order_fields():
    excluded_fields = {"naming_series", "amended_from", "docstatus"}
    excluded_types = {"Column Break"}
    
    # Track existing fields to prevent duplicate inserts
    existing_items = frappe.get_all(
        "Project Sales Order Field",
        pluck="name"
    )
    existing_set = set(existing_items)

    count = 0

    # 1. Grab all fields from Meta (includes standard + active custom fields)
    meta = frappe.get_meta("Sales Order")
    for df in meta.fields:
        fieldname = df.fieldname
        if not fieldname or fieldname in excluded_fields or df.fieldtype in excluded_types:
            continue

        label_prefix = ""
        if df.fieldtype in ["Section Break", "Tab Break", "Table"]:
            label_prefix = f"[{df.fieldtype}] "

        display_label = f"{label_prefix}{df.label or fieldname} ({fieldname})"

        if fieldname not in existing_set:
            doc = frappe.get_doc({
                "doctype": "Project Sales Order Field",
                "field_name": fieldname,
                "field_label": display_label
            })
            doc.insert(ignore_permissions=True)
            existing_set.add(fieldname)
            count += 1
        else:
            # Update label in case it changed
            frappe.db.set_value("Project Sales Order Field", fieldname, "field_label", display_label)

    # 2. Explicitly query Custom Field records for Sales Order
    custom_fields = frappe.get_all(
        "Custom Field",
        filters={"dt": "Sales Order"},
        fields=["fieldname", "label", "fieldtype"]
    )

    for cf in custom_fields:
        fieldname = cf.fieldname
        if not fieldname or fieldname in excluded_fields or cf.fieldtype in excluded_types:
            continue

        label_prefix = "[Custom] "
        if cf.fieldtype in ["Section Break", "Tab Break", "Table"]:
            label_prefix = f"[Custom {cf.fieldtype}] "

        display_label = f"{label_prefix}{cf.label or fieldname} ({fieldname})"

        if fieldname not in existing_set:
            doc = frappe.get_doc({
                "doctype": "Project Sales Order Field",
                "field_name": fieldname,
                "field_label": display_label
            })
            doc.insert(ignore_permissions=True)
            existing_set.add(fieldname)
            count += 1
        else:
            # Update existing with explicit [Custom] prefix
            frappe.db.set_value("Project Sales Order Field", fieldname, "field_label", display_label)

    frappe.db.commit()
    return {"message": f"Successfully synced {count} new fields."}