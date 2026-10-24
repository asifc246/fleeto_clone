frappe.listview_settings['Truck Slip'] = {
    onload: function(listview) {
        listview.page.add_action_item(__('Create Bulk Sales Invoice'), function() {
            let selected = listview.get_checked_items();
            if (selected.length === 0) {
                frappe.msgprint(__('يرجى تحديد مسير واحد على الأقل من القائمة.'));
                return;
            }

            let slip_names = selected.map(doc => doc.name);

            frappe.confirm(
                __('هل أنت متأكد من إنشاء فاتورة مبيعات مجمعة لـ {0} مسير شاحنة؟', [slip_names.length]),
                function() {
                    frappe.call({
                        method: 'fleeto.fleeto.doctype.truck_slip.truck_slip.create_bulk_sales_invoice',
                        args: {
                            truck_slips: slip_names
                        },
                        freeze: true,
                        freeze_message: __('جاري إنشاء فاتورة المبيعات المجمعة...'),
                        callback: function(r) {
                            if (r.message) {
                                frappe.msgprint({
                                    title: __('نجاح'),
                                    indicator: 'green',
                                    message: __('تم إنشاء الفاتورة: <a href="/app/sales-invoice/{0}"><b>{0}</b></a>', [r.message])
                                });
                                listview.refresh();
                            }
                        }
                    });
                }
            );
        });
    }
};