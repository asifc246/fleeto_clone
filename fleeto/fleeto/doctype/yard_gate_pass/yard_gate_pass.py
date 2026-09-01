# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

class YardGatePass(Document):
    
    def before_submit(self):
        """التحقق من حالة الحاوية في الساحة قبل السماح بالاعتماد"""
        self.validate_and_prepare_container()

    def on_submit(self):
        """إنشاء واعتماد حركة مخزنية عند اعتماد تصريح الساحة."""
        self.create_stock_entry()

    def on_cancel(self):
        """إلغاء الحركة المخزنية عند إلغاء تصريح الساحة."""
        self.cancel_stock_entry()

    def validate_and_prepare_container(self):
        if not self.container_type:
            frappe.throw("يرجى تحديد 'نوع الحاوية' (Container Type) أولاً.")

        serial_doc = frappe.db.get_value(
            "Serial No",
            self.container_number,
            ["name", "warehouse", "status", "item_code"],
            as_dict=True
        )

        # تطابق إجباري للنوع في الدخول والخروج
        if serial_doc and serial_doc.item_code != self.container_type:
            frappe.throw(
                f"الحاوية رقم <b>{self.container_number}</b> مسجلة مسبقاً في النظام كـ "
                f"<b>{serial_doc.item_code}</b>. يرجى تصحيح 'نوع الحاوية' ليتطابق مع النظام."
            )

        if self.gate_pass_type == 'Entry':
            if serial_doc:
                if serial_doc.warehouse:
                    frappe.throw(
                        f"عفواً، الحاوية رقم <b>{self.container_number}</b> "
                        f"تم استلامها مسبقاً وموجودة حالياً في الساحة: <b>{serial_doc.warehouse}</b>. "
                        "يجب تسجيل خروجها أولاً."
                    )
            else:
                self.create_new_serial_number()
                
        elif self.gate_pass_type == 'Exit':
            if not serial_doc or not serial_doc.warehouse:
                frappe.throw(
                    f"عفواً، لا يمكن تسجيل خروج للحاوية رقم <b>{self.container_number}</b> "
                    "لأنها غير موجودة في أي ساحة حالياً."
                )
            if serial_doc.warehouse != self.yard:
                frappe.throw(
                    f"عفواً، الحاوية موجودة في ساحة <b>{serial_doc.warehouse}</b> "
                    f"وليس في الساحة المحددة <b>{self.yard}</b>."
                )

    def create_new_serial_number(self):
        """دالة مساعدة لإنشاء رقم تسلسلي جديد للحاوية بناءً على نوعها"""
        container_item_code = self.container_type 
        
        if not frappe.db.exists("Item", container_item_code):
            frappe.throw(
                f"الصنف <b>{container_item_code}</b> غير موجود في النظام. "
                "يرجى التأكد من إضافة الأصناف (20DC, 40DC, 20HC, 40HC)."
            )

        new_serial = frappe.new_doc("Serial No")
        new_serial.item_code = container_item_code
        new_serial.serial_no = self.container_number
        new_serial.company = self.get("company") or frappe.defaults.get_user_default("Company")
        
        new_serial.flags.ignore_permissions = True
        new_serial.insert()
        
        frappe.msgprint(
            f"تم تعريف الحاوية الجديدة <b>{self.container_number}</b> كـ <b>{container_item_code}</b> "
            "في النظام تلقائياً."
        )

    def create_stock_entry(self):
        if self.stock_entry_ref:
            frappe.throw(
                f"تم إنشاء حركة مخزنية لهذا التصريح مسبقاً: "
                f"<b>{self.stock_entry_ref}</b>"
            )

        if self.gate_pass_type not in ("Entry", "Exit"):
            frappe.throw("نوع تصريح البوابة يجب أن يكون Entry أو Exit.")

        if not self.container_number or not self.yard:
            frappe.throw("يرجى تحديد رقم الحاوية ومستودع الساحة.")

        # جلب تفاصيل الشركة من الرقم التسلسلي إن وجدت
        serial_company = frappe.db.get_value("Serial No", self.container_number, "company")
        company = serial_company or self.get("company") or frappe.defaults.get_user_default("Company")
        
        stock_type = "Material Receipt" if self.gate_pass_type == "Entry" else "Material Issue"

        # إنشاء حزمة الأرقام (Serial and Batch Bundle) للإصدار 15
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
            frappe.throw(f"حدث خطأ أثناء إنشاء حزمة الأرقام التسلسلية: {str(e)}")


        # إنشاء الحركة المخزنية وربطها بالحزمة
        stock_entry = frappe.new_doc("Stock Entry")
        stock_entry.company = company
        stock_entry.stock_entry_type = stock_type
        stock_entry.remarks = f"تم الإنشاء آلياً من تصريح الساحة {self.name} - بوليصة {self.project_waybill or '-'}"

        item_row = stock_entry.append("items", {})
        
        item_row.item_code = self.container_type
        item_row.qty = 1
        item_row.allow_zero_valuation_rate = 1
        
        # 🌟 التعديل الجديد لضمان ظهور الرقم في التقارير 🌟
        item_row.use_serial_batch_fields = 1       # تفعيل خيار Use Serial No / Batch Fields
        item_row.serial_no = self.container_number # تعبئة حقل الرقم التسلسلي المباشر ليظهر في التقرير
        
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
            frappe.throw(f"حدث خطأ أثناء إنشاء الحركة المخزنية: {str(e)}")

        self.db_set("stock_entry_ref", stock_entry.name, update_modified=False)
        
        frappe.msgprint(
            f"تم إنشاء واعتماد الحركة المخزنية رقم <b>{stock_entry.name}</b> بنجاح للصنف <b>{self.container_type}</b>.", 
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
            stock_entry.cancel() # هذا الإجراء سيقوم تلقائياً بإلغاء الـ Bundle المرتبط
            frappe.msgprint(f"تم إلغاء الحركة المخزنية <b>{stock_entry.name}</b> تلقائياً.", alert=True)