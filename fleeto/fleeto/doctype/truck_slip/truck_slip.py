# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import json
import frappe
from frappe import _
from frappe.model.document import Document
from frappe.model.mapper import get_mapped_doc
from frappe.utils import flt, money_in_words


class TruckSlip(Document):
    def validate(self):
        self.validate_dates()
        self.check_duplicate()
        self.calculate_all()

    def on_submit(self):
        self.update_waybill_status(status="Submitted", truck_slip=self.name)

    def on_cancel(self):
        self.update_waybill_status(status="Unbilled", truck_slip=None)

    def validate_dates(self):
        if self.start_date and self.end_date and self.start_date > self.end_date:
            frappe.throw(_("End Date cannot be before Start Date"))

    def check_duplicate(self):
        existing = frappe.db.exists(
            "Truck Slip",
            {
                "name": ["!=", self.name],
                "vehicle": self.vehicle,
                "project": self.project,
                "docstatus": ["!=", 2],
                "start_date": self.start_date,
                "end_date": self.end_date,
            },
        )
        if existing:
            frappe.throw(
                _(
                    "A Truck Slip {0} already exists for Vehicle {1} in this period."
                ).format(existing, self.vehicle)
            )

    @frappe.whitelist()
    def get_waybills(self):
        """جلب بوالص الشحن المعتمدة مع مبالغ الرحلات وتكاليف الديزل"""
        if not self.vehicle or not self.start_date or not self.end_date:
            frappe.throw(
                _("Please select Vehicle, Start Date, and End Date first.")
            )

        filters = {
            "vehicle": self.vehicle,
            "project": self.project,
            "docstatus": 1,
            "posting_date": ["between", [self.start_date, self.end_date]],
        }

        # جلب الحقول المتطابقة تماماً مع أعمدة Project Waybill
        fields_to_fetch = [
            "name",
            "posting_date",
            "driver",
            "driver_name",
            "loading_location",
            "delivery_location",
            "total_trip_amount",
            "total_diesel_cost",
        ]

        waybills = frappe.get_all(
            "Project Waybill",
            filters=filters,
            fields=fields_to_fetch,
            order_by="posting_date asc",
        )

        self.set("waybills", [])
        unique_dates = set()

        for wb in waybills:
            self.append(
                "waybills",
                {
                    "waybill": wb.name,
                    "posting_date": wb.posting_date,
                    "driver": wb.driver or wb.driver_name,
                    "source_location": wb.loading_location or "",
                    "destination_location": wb.delivery_location or "",
                    "amount": flt(wb.total_trip_amount),
                    "diesel_cost": flt(wb.total_diesel_cost),
                },
            )
            if wb.posting_date:
                unique_dates.add(wb.posting_date)

        # تحديث عدادات العمليات
        self.total_trips = len(self.waybills)
        if not self.total_working_days:
            self.total_working_days = len(unique_dates)

        # احتساب وتحديث الإجماليات
        self.calculate_all()
        return len(self.waybills)

    def calculate_all(self):
        """حساب إجمالي الديزل ومبالغ الرحلات والإضافات والخصومات والصافي"""
        # 1. حساب إجماليات جدول البوالص (الرحلات والديزل)
        total_trip_amount = 0.0
        total_diesel_cost = 0.0
        for wb in self.get("waybills", []):
            total_trip_amount += flt(wb.amount)
            total_diesel_cost += flt(wb.diesel_cost)

        self.total_trip_amount = total_trip_amount
        self.total_diesel_cost = total_diesel_cost

        # 2. حساب إجمالي الإضافات
        total_addition = 0.0
        for item in self.get("earnings", []):
            total_addition += flt(item.amount)
        self.total_addition = total_addition

        # 3. حساب إجمالي الخصومات
        total_deduction = 0.0
        for item in self.get("deductions", []):
            total_deduction += flt(item.amount)
        self.total_deduction = total_deduction

        # 4. إجمالي المبلغ الخام (الإيجار الأساسي + الإضافات)
        base_rent = flt(self.base_monthly_rent)
        self.gross_amount = base_rent + self.total_addition

        # 5. صافي المطالبة
        self.net_amount = self.gross_amount - self.total_deduction

        # 6. التفقيط اللغوي للمبلغ
        currency = self.currency or "SAR"
        self.total_in_words = money_in_words(self.net_amount, currency)

    def update_waybill_status(self, status, truck_slip):
        """تحديث حالة البوالص في Project Waybill"""
        waybill_names = [
            d.waybill for d in self.get("waybills", []) if d.waybill
        ]

        if not waybill_names:
            return

        values_to_update = {
            "invoicing_status": status
        }

        # التحديث فقط إذا كان الحقل موجوداً في قاعدة البيانات
        if frappe.db.has_column("Project Waybill", "truck_slip"):
            values_to_update["truck_slip"] = truck_slip

        frappe.db.set_value(
            "Project Waybill",
            {"name": ["in", waybill_names]},
            values_to_update,
            update_modified=False,
        )


@frappe.whitelist()
def make_sales_invoice(source_name, target_doc=None):
    """تحويل مستند Truck Slip فردي إلى مسودة Sales Invoice مطابقة لنموذج بيرين وتعبئة البعد المحاسبي"""

    def set_missing_values(source, target):
        target.is_pos = 0
        target.project = source.project

        # جلب الحسابات الافتراضية
        income_account = frappe.get_cached_value(
            "Company", source.company, "default_income_account"
        ) or frappe.db.get_value(
            "Account",
            {"company": source.company, "root_type": "Income", "is_group": 0},
            "name",
        )
        cost_center = frappe.get_cached_value("Company", source.company, "cost_center")

        days_count = flt(source.total_working_days) if flt(source.total_working_days) > 0 else 30.0
        truck_label = source.license_plate or source.vehicle

        if days_count == 30.0:
            daily_rate = flt(flt(source.net_amount) / 30.0, 2)
            item_amount = flt(source.net_amount)
        else:
            daily_rate = flt(flt(source.net_amount) / days_count, 2)
            item_amount = flt(source.net_amount)

        item_row = {
            "item_name": "اجور نقل شهري",
            "description": (
                f"اجور نقل شهري - شاحنة رقم: {truck_label}\n"
                f"المشروع: {source.project} عن الفترة من {source.start_date} إلى {source.end_date}"
            ),
            "qty": days_count,
            "rate": daily_rate,
            "amount": item_amount,
            "income_account": income_account,
            "cost_center": cost_center,
            "vehicle": source.vehicle,  # تعبئة البعد المحاسبي للمركبة
        }

        if frappe.db.has_column("Sales Invoice Item", "custom_truck_no"):
            item_row["custom_truck_no"] = truck_label

        target.append("items", item_row)

        # إضافة ضريبة القيمة المضافة 15% تلقائياً
        vat_account = frappe.db.get_value(
            "Account",
            {"company": source.company, "account_type": "Tax", "account_name": ["like", "%ضريبة%"]},
            "name",
        )
        if vat_account:
            target.append(
                "taxes",
                {
                    "charge_type": "On Net Total",
                    "account_head": vat_account,
                    "description": "ضريبة القيمة المضافة 15%",
                    "rate": 15.0,
                },
            )

    doclist = get_mapped_doc(
        "Truck Slip",
        source_name,
        {
            "Truck Slip": {
                "doctype": "Sales Invoice",
                "field_map": {
                    "customer": "customer",
                    "company": "company",
                    "posting_date": "posting_date",
                    "currency": "currency",
                },
                "validation": {"docstatus": ["=", 1]},
            }
        },
        target_doc,
        set_missing_values,
    )

    return doclist


@frappe.whitelist()
def create_bulk_sales_invoice(truck_slips):
    """توليد فاتورة المبيعات الضريبية المجمعة مطابقة لنموذج بيرين مع البعد المحاسبي وضريبة 15%"""
    if isinstance(truck_slips, str):
        truck_slips = json.loads(truck_slips)

    if not truck_slips:
        frappe.throw(_("يرجى تحديد مسير شاحنة واحد على الأقل."))

    slips = frappe.get_all(
        "Truck Slip",
        filters={"name": ["in", truck_slips], "docstatus": 1},
        fields=[
            "name",
            "vehicle",
            "license_plate",
            "project",
            "customer",
            "company",
            "currency",
            "net_amount",
            "base_monthly_rent",
            "total_working_days",
            "start_date",
            "end_date",
            "sales_invoice",
        ],
    )

    if not slips:
        frappe.throw(_("لم يتم العثور على مسيرات معتمدة صالحة للفوترة."))

    first_slip = slips[0]
    customer = first_slip.customer
    company = first_slip.company
    currency = first_slip.currency or "SAR"
    project = first_slip.project

    # جلب الحسابات الافتراضية للشركة
    income_account = frappe.get_cached_value("Company", company, "default_income_account") or frappe.db.get_value(
        "Account", {"company": company, "root_type": "Income", "is_group": 0}, "name"
    )
    cost_center = frappe.get_cached_value("Company", company, "cost_center")

    invoice = frappe.new_doc("Sales Invoice")
    invoice.customer = customer
    invoice.company = company
    invoice.currency = currency
    invoice.project = project
    invoice.posting_date = first_slip.end_date or frappe.utils.today()
    invoice.remarks = f"اجور نقل شهري للمشروع {project} عن الفترة {first_slip.start_date} إلى {first_slip.end_date}"

    has_custom_truck_col = frappe.db.has_column("Sales Invoice Item", "custom_truck_no")

    # إضافة كل شاحنة كبند منفصل في الفاتورة بنفس صياغة الفاتورة المرفقة
    for s in slips:
        days_count = flt(s.total_working_days) if flt(s.total_working_days) > 0 else 30.0

        if days_count == 30.0:
            daily_rate = flt(flt(s.base_monthly_rent) / 30.0, 2)
            item_amount = flt(s.base_monthly_rent)
        else:
            daily_rate = flt(flt(s.base_monthly_rent) / 30.0, 2)
            item_amount = flt(daily_rate * days_count, 2)

        truck_label = s.license_plate or s.vehicle

        item_data = {
            "item_name": "اجور نقل شهري",
            "description": f"اجور نقل شهري - شاحنة رقم: {truck_label}",
            "qty": days_count,
            "rate": daily_rate,
            "amount": item_amount,
            "income_account": income_account,
            "cost_center": cost_center,
            "vehicle": s.vehicle,  # تعبئة البعد المحاسبي للشاحنة
        }

        if has_custom_truck_col:
            item_data["custom_truck_no"] = truck_label

        invoice.append("items", item_data)

    # إضافة ضريبة القيمة المضافة 15% تلقائياً
    vat_account = frappe.db.get_value(
        "Account",
        {"company": company, "account_type": "Tax", "account_name": ["like", "%ضريبة%"]},
        "name",
    )
    if vat_account:
        invoice.append(
            "taxes",
            {
                "charge_type": "On Net Total",
                "account_head": vat_account,
                "description": "ضريبة القيمة المضافة 15%",
                "rate": 15.0,
            },
        )

    invoice.set_missing_values()
    invoice.calculate_taxes_and_totals()
    invoice.insert()

    # تحديث المسيرات برقم الفاتورة وحالتها
    slip_names = [s.name for s in slips]
    frappe.db.set_value(
        "Truck Slip",
        {"name": ["in", slip_names]},
        {"sales_invoice": invoice.name, "status": "Billed"},
        update_modified=False,
    )

    return invoice.name