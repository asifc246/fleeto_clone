// Copyright (c) 2026, fleeto and contributors
// For license information, please see license.txt

frappe.ui.form.on('Truck Slip Entry', {
    refresh: function(frm) {
        setup_action_buttons(frm);
    },

    project: function(frm) {
        if (frm.doc.project) {
            frm.clear_table('dedicated_vehicles');
            frm.clear_table('internal_support_vehicles');
            frm.clear_table('outsource_vehicles');
            frm.refresh_fields();
            setup_action_buttons(frm);
        }
    },

    // زر تطبيق السعر الموحد على الجداول
    apply_rates_btn: function(frm) {
        apply_uniform_rate_action(frm);
    }
});

// إعداد وإدارة أزرار الإجراءات (Actions)
function setup_action_buttons(frm) {
    if (frm.doc.docstatus !== 0) return;

    frm.clear_custom_buttons();

    // 1. زر جلب الشاحنات
    frm.add_custom_button(__('Get Vehicles'), function() {
        if (!frm.doc.project || !frm.doc.start_date || !frm.doc.end_date) {
            frappe.msgprint(__('يرجى تحديد المشروع وتاريخ البداية وتاريخ النهاية أولاً.'));
            return;
        }

        if (frm.is_new()) {
            frm.save('Save', function() {
                execute_fetch_vehicles(frm);
            });
        } else {
            execute_fetch_vehicles(frm);
        }
    }, __('Actions'));

    // 2. فحص إجمالي عدد الشاحنات في الجداول الثلاثة
    let dedicated_count = (frm.doc.dedicated_vehicles || []).length;
    let internal_count = (frm.doc.internal_support_vehicles || []).length;
    let outsource_count = (frm.doc.outsource_vehicles || []).length;
    let total_vehicles_count = dedicated_count + internal_count + outsource_count;

    if (total_vehicles_count > 0) {
        // إضافة زر تطبيق السعر الموحد ضمن Actions لسهولة الوصول
        if (frm.doc.pricing_rule === 'Uniform Rate for All' && flt(frm.doc.uniform_monthly_rate) > 0) {
            frm.add_custom_button(__('Apply Uniform Rate'), function() {
                apply_uniform_rate_action(frm);
            }, __('Actions'));
        }

        // زر إنشاء المسيرات
        frm.add_custom_button(__('Create Truck Slips'), function() {
            frappe.confirm(
                __('هل أنت متأكد من إنشاء مسيرات لجميع المركبات (مخصصة: {0} | فزعة: {1} | خارجي: {2})؟', [
                    dedicated_count,
                    internal_count,
                    outsource_count
                ]),
                function() {
                    frm.call({
                        method: 'create_truck_slips',
                        doc: frm.doc,
                        freeze: true,
                        freeze_message: __('جاري إنشاء مسيرات الشاحنات وحساب الرحلات والديزل...'),
                        callback: function(r) {
                            frm.refresh_fields();
                            setup_action_buttons(frm);
                            frappe.msgprint({
                                title: __('نجاح العملية'),
                                indicator: 'green',
                                message: __('تم إنشاء وتحديث {0} مسير شاحنة بنجاح.', [r.message || 0])
                            });
                        }
                    });
                }
            );
        }, __('Actions')).addClass('btn-primary');
    } else {
        frm.page.set_inner_btn_group_as_primary(__('Actions'));
    }
}

// تنفيذ استدعاء جلب وتصنيف الشاحنات
function execute_fetch_vehicles(frm) {
    frm.call({
        method: 'get_vehicles',
        doc: frm.doc,
        freeze: true,
        freeze_message: __('جاري فحص بوالص الشحن وفرز الجداول الثلاثة...'),
        callback: function(r) {
            frm.refresh_fields();
            setup_action_buttons(frm);
            frm.dirty();
            frm.save();
        }
    });
}

// تنفيذ تطبيق السعر الموحد على الجداول
function apply_uniform_rate_action(frm) {
    let rate = flt(frm.doc.uniform_monthly_rate);
    if (rate <= 0) {
        frappe.msgprint(__('يرجى إدخال قيمة إيجار شهري موحد أكبر من صفر.'));
        return;
    }

    frappe.confirm(
        __('هل تريد تطبيق الإيجار الموحد ({0}) على جميع الشاحنات المدرجة في الجداول الثلاثة؟', [rate]),
        function() {
            frm.call({
                method: 'apply_uniform_rate',
                doc: frm.doc,
                freeze: true,
                freeze_message: __('جاري تحديث أسعار الإيجار في الجداول...'),
                callback: function() {
                    frm.refresh_fields();
                }
            });
        }
    );
}