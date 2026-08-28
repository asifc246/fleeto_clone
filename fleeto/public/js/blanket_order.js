frappe.ui.form.on('Blanket Order', {
    setup(frm) {
        // Set the filter on the custom_project Link field
        frm.set_query('custom_project', function(doc) {
            return {
                filters: {
                    customer: doc.customer || ' '
                }
            };
        });
    },

    customer(frm) {
        // Clear custom_project if the customer changes to prevent invalid selection
        if (frm.doc.custom_project) {
            frm.set_value('custom_project', '');
        }
    },

    refresh: function(frm) {
        
        if (!frm.is_new() && frm.doc.docstatus === 0 && frm.doc.blanket_order_type === 'Selling') {
            frm.add_custom_button(__('Get Items From Waybill'), () => {
                if (!frm.doc.customer || !frm.doc.custom_project || !frm.doc.from_date || !frm.doc.to_date) {
                    frappe.msgprint(__('Please ensure Customer, Project, From Date, and To Date are populated.'));
                    return;
                }

                frappe.call({
                    method: 'fleeto.api.blanket_order.get_waybill_items_for_blanket_order',
                    args: {
                        customer: frm.doc.customer,
                        project: frm.doc.custom_project,
                        from_date: frm.doc.from_date,
                        to_date: frm.doc.to_date,
                        blanket_order: frm.doc.name
                    },
                    freeze: true,
                    freeze_message: __('Scanning Waybill Routes and Matching Templates...'),
                    callback: function(r) {
                        if (r.message && r.message.status === 'success') {
                            frm.reload_doc();
                            frappe.show_alert({
                                message: __('{0} Items generated from waybills.', [r.message.rows_added]),
                                indicator: 'green'
                            });
                        }
                    }
                });
            }, __('Get Items'));
        }

        if (frm.doc.docstatus === 1 && frm.doc.blanket_order_type === 'Selling') {
            frm.add_custom_button(__('Sales Invoice'), () => {
                frappe.model.open_mapped_doc({
                    method: 'fleeto.api.blanket_order.make_sales_invoice',
                    frm: frm
                });
            }, __('Create'));
        }

        render_pricing_html(frm);
    }
});


frappe.ui.form.on('Blanket Order Item', {
    custom_operation_price_rule_template(frm, cdt, cdn) {
        const row = locals[cdt][cdn];

        if (!row.custom_operation_price_rule_template) {
            render_pricing_html(frm);
            return;
        }

        // Fetch template and child table records
        frappe.db.get_doc('Operation Pricing Rule Template', row.custom_operation_price_rule_template)
            .then(template => {
                // 1. Update the row values
                frappe.model.set_value(cdt, cdn, {
                    item_code: template.item_code,
                    rate: template.rate,
                    custom_uom: template.uom
                });

                // 2. Re-render the HTML field
                render_pricing_html(frm);
            });
    },

    items_remove(frm) {
        render_pricing_html(frm);
    }
});

// Helper function to build and render the HTML table
function render_pricing_html(frm) {
    const templates = (frm.doc.items || [])
        .map(row => row.custom_operation_price_rule_template)
        .filter(Boolean);

    // Clear HTML if no templates are linked
    if (!templates.length) {
        frm.fields_dict.custom_operation_pricing_html && 
        frm.fields_dict.custom_operation_pricing_html.$wrapper.html(
            '<div class="text-muted text-center p-2">No Operation Pricing Rule Template selected.</div>'
        );
        return;
    }

    // Fetch details for all linked templates
    Promise.all(templates.map(tpl => frappe.db.get_doc('Operation Pricing Rule Template', tpl)))
        .then(docs => {
            let html = `
                <div class="operation-pricing-wrapper" style="margin-top: 10px;">
                    <table class="table table-bordered table-sm" style="font-size: 12px;">
                        <thead style="background-color: var(--bg-light-gray, #f4f5f7);">
                            <tr>
                                <th>Template</th>
                                <th>Leg</th>
                                <th>Loading</th>
                                <th>Off Loading</th>
                                <th>Operation Type</th>
                                <th>Activity</th>
                            </tr>
                        </thead>
                        <tbody>
            `;

            docs.forEach(doc => {
                const child_rows = doc.leg_details || [];
                if (child_rows.length === 0) {
                    html += `
                        <tr>
                            <td><strong>${frappe.utils.escape_html(doc.name)}</strong></td>
                            <td colspan="5" class="text-muted text-center">No legs/operations configured</td>
                        </tr>
                    `;
                } else {
                    child_rows.forEach((r, idx) => {
                        html += `
                            <tr>
                                ${idx === 0 ? `<td rowspan="${child_rows.length}"><strong>${frappe.utils.escape_html(doc.name)}</strong></td>` : ''}
                                <td>${frappe.utils.escape_html(r.leg || '')}</td>
                                <td>${frappe.utils.escape_html(r.loading || '')}</td>
                                <td>${frappe.utils.escape_html(r.off_loading || '')}</td>
                                <td>${frappe.utils.escape_html(r.operation_type || '')}</td>
                                <td>${frappe.utils.escape_html(r.activity || '')}</td>
                            </tr>
                        `;
                    });
                }
            });

            html += `
                        </tbody>
                    </table>
                </div>
            `;

            frm.fields_dict.custom_operation_pricing_html && 
            frm.fields_dict.custom_operation_pricing_html.$wrapper.html(html);
        });
}