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
    """تحويل مستند Truck Slip فردي إلى مسودة Sales Invoice"""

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

        target.append(
            "items",
            {
                "item_name": f"إيجار وتشغيل الشاحنة {source.vehicle}",
                "description": (
                    f"مستحقات الشاحنة {source.vehicle} للمشروع {source.project} "
                    f"عن الفترة من {source.start_date} إلى {source.end_date}\n"
                    f"الإيجار الأساسي: {source.base_monthly_rent} | الإضافات: {source.total_addition} | الخصومات: {source.total_deduction}"
                ),
                "qty": 1,
                "rate": source.net_amount,
                "amount": source.net_amount,
                "income_account": income_account,
                "cost_center": cost_center,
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
    """إنشاء فاتورة مبيعات مجمعة لعدة Truck Slips معتمدة مع ضبط الحسابات الافتراضية"""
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
            "total_addition",
            "total_deduction",
            "start_date",
            "end_date",
            "sales_invoice",
        ],
    )

    if not slips:
        frappe.throw(_("لم يتم العثور على مسيرات معتمدة صالحة للفوترة."))

    already_billed = [s.name for s in slips if s.sales_invoice]
    if already_billed:
        frappe.throw(
            _("المسيرات التالية تم ربطها بفواتير مسبقاً: {0}").format(
                ", ".join(already_billed)
            )
        )

    first_slip = slips[0]
    customer = first_slip.customer
    company = first_slip.company
    currency = first_slip.currency
    project = first_slip.project

    for s in slips:
        if s.customer != customer:
            frappe.throw(
                _("يجب أن تتبع جميع المسيرات المحددة نفس العميل ({0})").format(
                    customer
                )
            )
        if s.company != company:
            frappe.throw(
                _("يجب أن تتبع جميع المسيرات نفس الشركة ({0})").format(
                    company
                )
            )

    # جلب الحسابات الافتراضية للشركة
    default_income_account = frappe.get_cached_value(
        "Company", company, "default_income_account"
    )
    default_cost_center = frappe.get_cached_value("Company", company, "cost_center")

    if not default_income_account:
        default_income_account = frappe.db.get_value(
            "Account",
            {"company": company, "root_type": "Income", "is_group": 0},
            "name",
        )
        if not default_income_account:
            frappe.throw(
                _(
                    "يرجى تحديد حساب الإيرادات الافتراضي (Default Income Account) في بطاقة الشركة {0}"
                ).format(company)
            )

    invoice = frappe.new_doc("Sales Invoice")
    invoice.customer = customer
    invoice.company = company
    invoice.currency = currency
    invoice.project = project
    invoice.posting_date = first_slip.end_date or frappe.utils.today()
    invoice.remarks = (
        f"فاتورة مجمعة لمسيرات الشاحنات للمشروع {project} "
        f"عن الفترة {first_slip.start_date} إلى {first_slip.end_date}"
    )

    for s in slips:
        vehicle_display = (
            f"{s.vehicle} ({s.license_plate})"
            if s.license_plate
            else s.vehicle
        )
        desc = (
            f"مستحقات الشاحنة: {vehicle_display}\n"
            f"المسير: {s.name}\n"
            f"الإيجار الأساسي: {s.base_monthly_rent} | إضافات: {s.total_addition} | خصومات: {s.total_deduction}"
        )
        invoice.append(
            "items",
            {
                "item_name": f"إيجار وتشغيل الشاحنة {vehicle_display}",
                "description": desc,
                "qty": 1,
                "rate": s.net_amount,
                "amount": s.net_amount,
                "income_account": default_income_account,
                "cost_center": default_cost_center,
            },
        )

    invoice.set_missing_values()
    invoice.insert()

    slip_names = [s.name for s in slips]
    frappe.db.set_value(
        "Truck Slip",
        {"name": ["in", slip_names]},
        {"sales_invoice": invoice.name, "status": "Billed"},
        update_modified=False,
    )

    # تحديث حقول البوالص المرتبطة
    waybills = frappe.get_all(
        "Truck Slip Waybill", filters={"parent": ["in", slip_names]}, pluck="waybill"
    )
    if waybills:
        frappe.db.set_value(
            "Project Waybill",
            {"name": ["in", waybills]},
            {
                "invoicing_status": "Billed",
                "sales_invoice": invoice.name,
            },
            update_modified=False,
        )

    return invoice.name