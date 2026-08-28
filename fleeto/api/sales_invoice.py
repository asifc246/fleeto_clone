import frappe

def on_submit_sales_invoice(doc, method=None):
    """Link Sales Invoice and update status to 'Invoiced' on submitted Project Waybills."""
    waybill_names = get_linked_waybills(doc)
    if not waybill_names:
        return

    for wb_name in waybill_names:
        wb_data = frappe.db.get_value(
            "Project Waybill",
            wb_name,
            ["status", "docstatus"],
            as_dict=True
        )

        if not wb_data:
            continue

        # Only update submitted and delivered waybills
        if wb_data.docstatus == 1 and wb_data.status == "Delivered":
            frappe.db.set_value(
                "Project Waybill",
                wb_name,
                {
                    "status": "Invoiced",
                    "sales_invoice": doc.name  # Use custom_sales_invoice if created via Customize Form
                },
                update_modified=True
            )


def on_cancel_sales_invoice(doc, method=None):
    """Clear Sales Invoice link and revert status to 'Delivered' upon cancellation."""
    waybill_names = get_linked_waybills(doc)
    if not waybill_names:
        return

    for wb_name in waybill_names:
        wb_data = frappe.db.get_value(
            "Project Waybill",
            wb_name,
            ["status", "sales_invoice"],
            as_dict=True
        )

        if not wb_data:
            continue

        # Revert only if it is linked to this specific cancelled invoice
        if wb_data.status == "Invoiced" and wb_data.sales_invoice == doc.name:
            frappe.db.set_value(
                "Project Waybill",
                wb_name,
                {
                    "status": "Delivered",
                    "sales_invoice": None
                },
                update_modified=True
            )


def get_linked_waybills(doc):
    """Collect and deduplicate waybill names from child table items."""
    waybills = set()
    for row in doc.get("items", []):
        if getattr(row, "custom_waybills", None):
            wb_list = [wb.strip() for wb in row.custom_waybills.split(",") if wb.strip()]
            waybills.update(wb_list)
    return list(waybills)