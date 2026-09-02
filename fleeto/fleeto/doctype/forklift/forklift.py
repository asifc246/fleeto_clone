import frappe
from frappe.model.document import Document
from frappe.model.mapper import get_mapped_doc

class Forklift(Document):
    pass


@frappe.whitelist()
def make_asset(source_name, target_doc=None):
    def set_missing_values(source, target):
        target.custom_forklift_id = source.name
        # Set a fallback item code configured for machinery assets
        if not target.item_code:
            target.item_code = "FORKLIFT-EQUIPMENT"

    doclist = get_mapped_doc(
        "Forklift",
        source_name,
        {
            "Forklift": {
                "doctype": "Asset",
                "field_map": {
                    "forklift_name": "asset_name",
                    "operator": "custodian",
                    "warehouse": "location",
                    "purchase_date": "purchase_date",
                    "supplier": "supplier"
                }
            }
        },
        target_doc,
        set_missing_values
    )
    return doclist