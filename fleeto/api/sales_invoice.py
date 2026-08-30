import frappe

def on_submit_sales_invoice(doc, method=None):
    """Link Sales Invoice and set invoicing_status to 'Invoiced' on submitted Project Waybills."""
    waybill_names = get_linked_waybills(doc)
    if not waybill_names:
        return

    for wb_name in waybill_names:
        wb_data = frappe.db.get_value(
            "Project Waybill",
            wb_name,
            ["docstatus", "status"],
            as_dict=True
        )

        if not wb_data:
            continue

        # Check docstatus (and optionally ensure it is in a valid state like 'Delivered')
        if wb_data.docstatus == 1:
            frappe.db.set_value(
                "Project Waybill",
                wb_name,
                {
                    "invoicing_status": "Invoiced",  # Use custom_invoicing_status if added via UI
                    "sales_invoice": doc.name
                },
                update_modified=True
            )


def on_cancel_sales_invoice(doc, method=None):
    """Clear Sales Invoice link and reset invoicing_status upon cancellation."""
    waybill_names = get_linked_waybills(doc)
    if not waybill_names:
        return

    for wb_name in waybill_names:
        wb_data = frappe.db.get_value(
            "Project Waybill",
            wb_name,
            ["invoicing_status", "sales_invoice"],
            as_dict=True
        )

        if not wb_data:
            continue

        # Revert only if linked to this specific cancelled invoice
        if wb_data.sales_invoice == doc.name:
            frappe.db.set_value(
                "Project Waybill",
                wb_name,
                {
                    "invoicing_status": "Uninvoiced",  # or None / "Pending" based on your options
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