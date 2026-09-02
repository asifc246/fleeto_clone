frappe.ui.form.on('Forklift', {
    refresh: function(frm) {
        // Only show actions for saved documents
        if (frm.is_new()) return;

        // Button 1: Create Linked Asset if not already linked
        if (!frm.doc.asset) {
            frm.add_custom_button(__('Create Asset'), function() {
                frappe.model.open_mapped_doc({
                    method: "fleeto.fleeto.doctype.forklift.forklift.make_asset",
                    frm: frm
                });
            }, __('Create'));
        }

    }
});