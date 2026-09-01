# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

class YardGatePass(Document):
    
    def before_submit(self):
        """Validate container status in the yard before allowing submission."""
        self.validate_and_prepare_container()

    def on_submit(self):
        """Create and submit a Stock Entry upon Yard Gate Pass submission."""
        self.create_stock_entry()

    def on_cancel(self):
        """Cancel the associated Stock Entry upon Yard Gate Pass cancellation."""
        self.cancel_stock_entry()

    def validate_and_prepare_container(self):
        if not self.container_type:
            frappe.throw("Please select the 'Container Type' first.")

        serial_doc = frappe.db.get_value(
            "Serial No",
            self.container_number,
            ["name", "warehouse", "status", "item_code"],
            as_dict=True
        )

        # 🌟 Mandatory type matching for both Entry and Exit 🌟
        if serial_doc and serial_doc.item_code != self.container_type:
            frappe.throw(
                f"Container number <b>{self.container_number}</b> is already registered in the system as "
                f"<b>{serial_doc.item_code}</b>. Please correct the 'Container Type' to match the system record."
            )

        if self.gate_pass_type == 'Entry':
            if serial_doc:
                if serial_doc.warehouse:
                    frappe.throw(
                        f"Sorry, container number <b>{self.container_number}</b> "
                        f"has already been received and is currently in yard: <b>{serial_doc.warehouse}</b>. "
                        "An Exit pass must be registered first."
                    )
            else:
                self.create_new_serial_number()
                
        elif self.gate_pass_type == 'Exit':
            if not serial_doc or not serial_doc.warehouse:
                frappe.throw(
                    f"Sorry, an Exit pass cannot be created for container number <b>{self.container_number}</b> "
                    "because it is not currently located in any yard."
                )
            if serial_doc.warehouse != self.yard:
                frappe.throw(
                    f"Sorry, the container is located in yard <b>{serial_doc.warehouse}</b>, "
                    f"not in the selected yard <b>{self.yard}</b>."
                )

    def create_new_serial_number(self):
        """Helper method to create a new serial number for the container based on its type."""
        container_item_code = self.container_type 
        
        if not frappe.db.exists("Item", container_item_code):
            frappe.throw(
                f"The Item <b>{container_item_code}</b> does not exist in the system. "
                "Please ensure the Items (20DC, 40DC, 20HC, 40HC) are created."
            )

        new_serial = frappe.new_doc("Serial No")
        new_serial.item_code = container_item_code
        new_serial.serial_no = self.container_number
        new_serial.company = self.get("company") or frappe.defaults.get_user_default("Company")
        
        new_serial.flags.ignore_permissions = True
        new_serial.insert()
        
        frappe.msgprint(
            f"The new container <b>{self.container_number}</b> has been automatically registered as "
            f"<b>{container_item_code}</b> in the system."
        )

    def create_stock_entry(self):
        if self.stock_entry_ref:
            frappe.throw(
                f"A Stock Entry has already been created for this gate pass: "
                f"<b>{self.stock_entry_ref}</b>"
            )

        if self.gate_pass_type not in ("Entry", "Exit"):
            frappe.throw("Gate Pass Type must be either Entry or Exit.")

        if not self.container_number or not self.yard:
            frappe.throw("Please specify both the Container Number and the Yard warehouse.")

        # Fetch company details from the Serial No if available
        serial_company = frappe.db.get_value("Serial No", self.container_number, "company")
        company = serial_company or self.get("company") or frappe.defaults.get_user_default("Company")
        
        stock_type = "Material Receipt" if self.gate_pass_type == "Entry" else "Material Issue"

        # 🌟 Create Serial and Batch Bundle for v15 compatibility 🌟
        bundle_type = "Inward" if self.gate_pass_type == "Entry" else "Outward"
        bundle_qty = 1 if self.gate_pass_type == "Entry" else -1

        try:
            bundle = frappe.get_doc({
                "doctype": "Serial and Batch Bundle",
                "item_code": self.container_type,
                "warehouse": self.yard,
                "type_of_transaction": bundle_type,
                "voucher_type": "Stock Entry",
                "has_serial_no": 1,
                "has_batch_no": 0,
                "company": company,
                "entries": [
                    {
                        "serial_no": self.container_number,
                        "qty": bundle_qty,
                        "warehouse": self.yard
                    }
                ]
            })
            bundle.flags.ignore_permissions = True
            bundle.insert() 
        except Exception as e:
            frappe.throw(f"An error occurred while creating the Serial and Batch Bundle: {str(e)}")

        # Create the Stock Entry and link it with the bundle
        stock_entry = frappe.new_doc("Stock Entry")
        stock_entry.company = company
        stock_entry.stock_entry_type = stock_type
        stock_entry.remarks = f"Automatically created from Yard Gate Pass {self.name} - Waybill {self.project_waybill or '-'}"

        item_row = stock_entry.append("items", {})
        
        item_row.item_code = self.container_type
        item_row.qty = 1
        item_row.allow_zero_valuation_rate = 1
        
        # 🌟 New modification to ensure the Serial Number appears in reports 🌟
        item_row.use_serial_batch_fields = 1       # Enable Use Serial No / Batch Fields
        item_row.serial_no = self.container_number # Populate the direct Serial Number field to display in reports
        
        item_row.serial_and_batch_bundle = bundle.name

        if self.gate_pass_type == "Entry":
            item_row.t_warehouse = self.yard
        else:
            item_row.s_warehouse = self.yard

        stock_entry.flags.ignore_permissions = True
        
        try:
            stock_entry.insert()
            stock_entry.submit() 
        except Exception as e:
            frappe.throw(f"An error occurred while creating the Stock Entry: {str(e)}")

        self.db_set("stock_entry_ref", stock_entry.name, update_modified=False)
        
        frappe.msgprint(
            f"Stock Entry <b>{stock_entry.name}</b> has been successfully created and submitted for Item <b>{self.container_type}</b>.", 
            alert=True
        )

    def cancel_stock_entry(self):
        if not self.stock_entry_ref:
            return

        if not frappe.db.exists("Stock Entry", self.stock_entry_ref):
            return

        stock_entry = frappe.get_doc("Stock Entry", self.stock_entry_ref)

        if stock_entry.docstatus == 1:
            stock_entry.flags.ignore_permissions = True
            stock_entry.cancel() # This action will automatically cancel the associated Bundle
            frappe.msgprint(f"Associated Stock Entry <b>{stock_entry.name}</b> has been automatically cancelled.", alert=True)