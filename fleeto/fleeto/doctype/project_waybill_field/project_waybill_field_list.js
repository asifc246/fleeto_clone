frappe.listview_settings['Project Waybill Field'] = {
    onload: function(listview) {
        listview.page.add_inner_button(__('Sync Waybill Fields'), function() {
            frappe.confirm(
                __('Are you sure you want to scan and populate all fields from Project Waybill?'),
                function() {
                    frappe.call({
                        method: 'fleeto.fleeto.doctype.project_waybill_field.project_waybill_field.sync_project_waybill_fields',
                        freeze: true,
                        freeze_message: __('Syncing fields...'),
                        callback: function(r) {
                            if (!r.exc) {
                                frappe.msgprint(__('Fields synced successfully!'));
                                listview.refresh();
                            }
                        }
                    });
                }
            );
        });
    }
};