// Copyright (c) 2026, fleeto and contributors
// For license information, please see license.txt

frappe.ui.form.on('Truck Slip', {
    setup: function(frm) {
        // فلترة بوالص الشحن في الجدول الفرعي لتقبل فقط بوالص نفس المركبة والمشروع
        frm.set_query('waybill', 'waybills', function(doc) {
            return {
                filters: {
                    vehicle: doc.vehicle,
                    project: doc.project,
                    docstatus: 1
                }
            };
        });
    },

    refresh: function(frm) {
        // إضافة زر جلب الرحلات في حالة المسودة فقط
        if (frm.doc.docstatus === 0) {
            frm.add_custom_button(__('Get Waybills'), function() {
                fetch_waybills(frm);
            }, __('Actions'));

            if (!frm.doc.waybills || frm.doc.waybills.length === 0) {
                frm.page.set_inner_btn_group_as_primary(__('Actions'));
            }
        }

        // إضافة زر توليد فاتورة مبيعات عند اعتماد المستند وعدم فوترته بعد
        if (frm.doc.docstatus === 1 && !frm.doc.sales_invoice) {
            frm.add_custom_button(__('Create Sales Invoice'), function() {
                make_sales_invoice(frm);
            }).addClass('btn-primary');
        }
    },

    vehicle: function(frm) {
        // جلب الإيجار الشهري الافتراضي للمركبة إذا كان مسجلاً في بطاقة الشاحنة
        if (frm.doc.vehicle) {
            frappe.db.get_value('Vehicle', frm.doc.vehicle, 'custom_monthly_rate', function(r) {
                if (r && r.custom_monthly_rate) {
                    frm.set_value('base_monthly_rent', r.custom_monthly_rate);
                }
            });
        }
    },

    base_monthly_rent: function(frm) {
        calculate_totals(frm);
    },

    start_date: function(frm) {
        prompt_fetch_waybills(frm);
    },

    end_date: function(frm) {
        prompt_fetch_waybills(frm);
    }
});

// التعامل مع أحداث جدول بوالص الرحلات (Waybills)
frappe.ui.form.on('Truck Slip Waybill', {
    amount: function(frm) {
        calculate_totals(frm);
    },
    diesel_cost: function(frm) {
        calculate_totals(frm);
    },
    waybills_remove: function(frm) {
        calculate_totals(frm);
    }
});

// التعامل مع أحداث جدول الإضافات والخصومات
frappe.ui.form.on('Truck Slip Detail', {
    amount: function(frm) {
        calculate_totals(frm);
    },
    earnings_remove: function(frm) {
        calculate_totals(frm);
    },
    deductions_remove: function(frm) {
        calculate_totals(frm);
    }
});

// دالة تنبيه المستخدم لجلب الرحلات عند ضبط التواريخ والمركبة
function prompt_fetch_waybills(frm) {
    if (frm.doc.vehicle && frm.doc.start_date && frm.doc.end_date && frm.doc.docstatus === 0) {
        fetch_waybills(frm);
    }
}

// استدعاء دالة بايثون get_waybills
function fetch_waybills(frm) {
    if (!frm.doc.vehicle || !frm.doc.start_date || !frm.doc.end_date) {
        frappe.msgprint(__('Please set Vehicle, Start Date, and End Date before fetching waybills.'));
        return;
    }

    frappe.call({
        method: 'get_waybills',
        doc: frm.doc,
        freeze: true,
        freeze_message: __('Fetching Trips & Recalculating...'),
        callback: function(r) {
            frm.refresh_fields();
            calculate_totals(frm);
            frappe.show_alert({
                message: __('Successfully fetched {0} waybill(s).', [r.message || 0]),
                indicator: 'green'
            });
        }
    });
}

// احتساب الإجماليات فورياً على واجهة المستخدم
function calculate_totals(frm) {
    let total_trip_amount = 0.0;
    let total_diesel_cost = 0.0;
    let total_addition = 0.0;
    let total_deduction = 0.0;

    // 1. حساب إجماليات جدول البوالص (الرحلات والديزل)
    (frm.doc.waybills || []).forEach(row => {
        total_trip_amount += flt(row.amount);
        total_diesel_cost += flt(row.diesel_cost);
    });

    // 2. حساب جدول الإضافات
    (frm.doc.earnings || []).forEach(row => {
        total_addition += flt(row.amount);
    });

    // 3. حساب جدول الخصومات
    (frm.doc.deductions || []).forEach(row => {
        total_deduction += flt(row.amount);
    });

    let base_rent = flt(frm.doc.base_monthly_rent);
    let gross_amount = base_rent + total_addition;
    let net_amount = gross_amount - total_deduction;

    // تحديث حقول إجماليات البوالص
    frm.set_value('total_trip_amount', total_trip_amount);
    frm.set_value('total_diesel_cost', total_diesel_cost);

    // تحديث إجماليات المسير
    frm.set_value('total_addition', total_addition);
    frm.set_value('total_deduction', total_deduction);
    frm.set_value('gross_amount', gross_amount);
    frm.set_value('net_amount', net_amount);
}

// تحويل مستند Truck Slip إلى مسودة Sales Invoice
function make_sales_invoice(frm) {
    frappe.model.open_mapped_doc({
        method: 'fleeto.fleeto.doctype.truck_slip.truck_slip.make_sales_invoice',
        frm: frm
    });
}