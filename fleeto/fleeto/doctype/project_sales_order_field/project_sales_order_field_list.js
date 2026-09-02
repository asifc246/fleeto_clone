frappe.listview_settings['Project Sales Order Field'] = {
    onload: function(listview) {
        listview.page.add_inner_button(__('Sync Sales Order Fields'), function() {
            frappe.confirm(
                __('Scan and load all standard & custom fields from Sales Order?'),
                function() {
                    frappe.call({
                        // Change 'fleeto.api' to match the python file path where you put the function
                        method: 'fleeto.fleeto.doctype.project_sales_order_field.project_sales_order_field.sync_sales_order_fields',
                        freeze: true,
                        freeze_message: __('Syncing fields...'),
                        callback: function(r) {
                            if (!r.exc) {
                                frappe.msgprint(r.message ? r.message.message : __('Fields synced successfully!'));
                                listview.refresh();
                            }
                        }
                    });
                }
            );
        });
    }
};