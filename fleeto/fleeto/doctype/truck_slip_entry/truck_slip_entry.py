# Copyright (c) 2026, fleeto and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class TruckSlipEntry(Document):
    def validate(self):
        if self.start_date and self.end_date and self.start_date > self.end_date:
            frappe.throw(_("End Date cannot be before Start Date"))

    @frappe.whitelist()
    def get_vehicles(self):
        """فصل الشاحنات وتحديد أيام العمل: 30 يوماً للمخصصة، والأيام الفعلية للمؤقتة والخارجية"""
        if not self.project or not self.start_date or not self.end_date:
            frappe.throw(_("Please select Project, Start Date, and End Date first."))

        # 1. جلب سيارات المشروع الرسمية من جدول Assigned Trucks
        proj_doc = frappe.get_doc("Project", self.project)
        assigned_table_field = None
        for f in proj_doc.meta.fields:
            if f.fieldtype == "Table" and "truck" in f.fieldname.lower():
                assigned_table_field = f.fieldname
                break

        dedicated_vehicles_list = []
        if assigned_table_field:
            dedicated_vehicles_list = [
                row.vehicle for row in proj_doc.get(assigned_table_field, []) if row.vehicle
            ]

        # 2. الاستعلام عن حركة جميع الشاحنات من بوالص Project Waybill
        trip_stats = frappe.db.sql(
            """
            SELECT 
                vehicle,
                MAX(outsource_transport) as is_outsource,
                COUNT(name) as total_trips,
                COUNT(DISTINCT posting_date) as working_days
            FROM `tabProject Waybill`
            WHERE docstatus = 1
              AND project = %(project)s
              AND posting_date BETWEEN %(start_date)s AND %(end_date)s
              AND vehicle IS NOT NULL AND vehicle != ''
            GROUP BY vehicle
            """,
            {
                "project": self.project,
                "start_date": self.start_date,
                "end_date": self.end_date,
            },
            as_dict=True,
        )

        if not trip_stats:
            frappe.msgprint(_("No approved trips found for this project in the selected period."))
            return

        self.set("dedicated_vehicles", [])
        self.set("internal_support_vehicles", [])
        self.set("outsource_vehicles", [])

        added_vehicles = set()
        uniform_rate = flt(getattr(self, "uniform_monthly_rate", 0))
        pricing_rule = getattr(self, "pricing_rule", "From Vehicle Master")

        for stat in trip_stats:
            veh = stat.vehicle
            if veh in added_vehicles:
                continue

            slip_exists = frappe.db.exists(
                "Truck Slip",
                {
                    "vehicle": veh,
                    "project": self.project,
                    "docstatus": ["!=", 2],
                    "start_date": self.start_date,
                    "end_date": self.end_date,
                },
            )

            veh_info = frappe.get_cached_value(
                "Vehicle", veh, ["license_plate", "custom_monthly_rate"], as_dict=True
            ) or {}
            license_plate = veh_info.get("license_plate") or veh

            # الإيجار الأساسي الكامل
            if pricing_rule == "Uniform Rate for All" and uniform_rate > 0:
                full_monthly_rate = uniform_rate
            else:
                full_monthly_rate = flt(veh_info.get("custom_monthly_rate"))

            # التعديل الجوهري: تحديد أيام العمل وحساب الإيجار النسبي
            # أ) إذا كانت سيارة نقل خارجي Outsource
            if stat.is_outsource == 1:
                active_days = stat.working_days
                calculated_rent = flt((full_monthly_rate / 30.0) * active_days, 2) if full_monthly_rate else 0.0

                self.append("outsource_vehicles", {
                    "vehicle": veh,
                    "license_plate": license_plate,
                    "working_days": active_days,
                    "total_trips": stat.total_trips,
                    "base_monthly_rent": calculated_rent,
                    "is_external": 1,
                    "truck_slip": slip_exists or None,
                })

            # ب) إذا كانت مخصصة للمشروع (Dedicated) -> شهر كامل 30 يوماً
            elif veh in dedicated_vehicles_list:
                active_days = 30
                calculated_rent = full_monthly_rate

                self.append("dedicated_vehicles", {
                    "vehicle": veh,
                    "license_plate": license_plate,
                    "working_days": active_days,
                    "total_trips": stat.total_trips,
                    "base_monthly_rent": calculated_rent,
                    "is_external": 0,
                    "truck_slip": slip_exists or None,
                })

            # ج) سيارة داخلية فزعة / مؤقتة -> حسب أيام التشغيل الفعلية
            else:
                active_days = stat.working_days
                calculated_rent = flt((full_monthly_rate / 30.0) * active_days, 2) if full_monthly_rate else 0.0

                self.append("internal_support_vehicles", {
                    "vehicle": veh,
                    "license_plate": license_plate,
                    "working_days": active_days,
                    "total_trips": stat.total_trips,
                    "base_monthly_rent": calculated_rent,
                    "is_external": 1,
                    "truck_slip": slip_exists or None,
                })

            added_vehicles.add(veh)

        if not self.is_new():
            self.save()

        frappe.msgprint(
            _("Found: {0} Dedicated (30 days), {1} Internal Support, and {2} Outsource vehicles.").format(
                len(self.dedicated_vehicles),
                len(self.internal_support_vehicles),
                len(self.outsource_vehicles),
            )
        )

    @frappe.whitelist()
    def apply_uniform_rate(self):
        """تطبيق السعر الموحد وإعادة احتساب النسب حسب أيام كل شاحنة"""
        rate = flt(getattr(self, "uniform_monthly_rate", 0))
        if rate <= 0:
            frappe.throw(_("Please enter a valid Uniform Monthly Rate greater than zero."))

        # 1. المخصصة تأخذ السعر كاملاً (30 يوماً)
        for row in self.get("dedicated_vehicles", []):
            row.base_monthly_rent = rate
            row.working_days = 30

        # 2. الفزعة والخارجية تأخذ السعر بالنسبة والتناسب مع أيام عملها
        for table_field in ["internal_support_vehicles", "outsource_vehicles"]:
            for row in self.get(table_field, []):
                days = flt(row.working_days) or 1.0
                row.base_monthly_rent = flt((rate / 30.0) * days, 2)

        self.save()
        frappe.msgprint(_("Applied rate {0} proportionally across all tables.").format(rate))

    @frappe.whitelist()
    def create_truck_slips(self):
        """إنشاء مسيرات الشاحنات وتمرير أيام العمل والإيجار المحسوب لكل مسير"""
        if self.is_new():
            self.insert()

        all_rows = (
            (self.get("dedicated_vehicles") or [])
            + (self.get("internal_support_vehicles") or [])
            + (self.get("outsource_vehicles") or [])
        )

        if not all_rows:
            frappe.throw(_("Vehicle tables are empty. Please fetch vehicles first."))

        created_count = 0
        company = self.company or frappe.defaults.get_user_default("Company")
        customer = self.customer or frappe.db.get_value("Project", self.project, "customer")

        for row in all_rows:
            if row.truck_slip:
                continue

            try:
                slip = frappe.new_doc("Truck Slip")
                slip.company = company
                slip.project = self.project
                slip.vehicle = row.vehicle
                slip.license_plate = row.license_plate
                slip.customer = customer
                slip.start_date = self.start_date
                slip.end_date = self.end_date
                slip.posting_date = self.posting_date or frappe.utils.today()
                
                # تمرير الإيجار المحسوب وأيام العمل المعتمدة
                slip.base_monthly_rent = flt(row.base_monthly_rent)
                slip.total_working_days = row.working_days or 30

                slip.insert(ignore_permissions=True)
                slip.get_waybills()
                
                # تثبيت أيام العمل والإيجار بعد جلب البوالص
                slip.total_working_days = row.working_days or 30
                slip.base_monthly_rent = flt(row.base_monthly_rent)
                slip.calculate_all()
                slip.save(ignore_permissions=True)

                row.truck_slip = slip.name
                created_count += 1
            except Exception as e:
                frappe.log_error(f"Error creating Truck Slip for {row.vehicle}: {str(e)}")

        self.save()
        return created_count