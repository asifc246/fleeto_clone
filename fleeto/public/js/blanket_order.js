frappe.ui.form.on('Blanket Order', {
    setup(frm) {
        frm.set_query('custom_project', function(doc) {
            return {
                filters: {
                    customer: doc.customer || ' '
                }
            };
        });

        frm.set_query('custom_operation_price_rule_template', 'items', function(doc, cdt, cdn) {
        return {
            filters: {
                project: doc.custom_project || ' '
            }
        };
    });
    },

    customer(frm) {
        if (frm.doc.custom_project) {
            frm.set_value('custom_project', '');
        }
    },

    refresh: function(frm) {
        if (!frm.is_new() && frm.doc.docstatus === 0 && frm.doc.blanket_order_type === 'Selling') {
            frm.add_custom_button(__('Project Waybill'), () => {
                if (!frm.doc.customer || !frm.doc.custom_project) {
                    frappe.msgprint(__('Please ensure Customer and Project are selected.'));
                    return;
                }

                const has_templates = (frm.doc.items || []).some(
                    row => Boolean(row.custom_operation_price_rule_template)
                );

                if (!has_templates) {
                    frappe.msgprint(__('Please select at least one Operation Pricing Rule Template in the Items table first.'));
                    return;
                }

                show_waybill_selector_dialog(frm);
            }, __('Get Items From'));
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

        frappe.db.get_doc('Operation Pricing Rule Template', row.custom_operation_price_rule_template)
            .then(template => {
                frappe.model.set_value(cdt, cdn, {
                    item_code: template.item_code,
                    rate: template.rate,
                    custom_uom: template.uom
                });
                render_pricing_html(frm);
            });
    },

    items_remove(frm) {
        render_pricing_html(frm);
    }
});


function show_waybill_selector_dialog(frm) {
    let d = new frappe.ui.Dialog({
        title: __('Select Project Waybill'),
        size: 'large',
        fields: [
            {
                fieldname: 'customer',
                label: __('Customer'),
                fieldtype: 'Link',
                options: 'Customer',
                default: frm.doc.customer,
                read_only: 1
            },
            {
                fieldname: 'project',
                label: __('Project'),
                fieldtype: 'Link',
                options: 'Project',
                default: frm.doc.custom_project,
                read_only: 1
            },
            {
                fieldname: 'col_break_1',
                fieldtype: 'Column Break'
            },
            {
                fieldname: 'from_date',
                label: __('From Date'),
                fieldtype: 'Date',
                default: frm.doc.from_date || '',
                onchange: () => load_waybills()
            },
            {
                fieldname: 'to_date',
                label: __('To Date'),
                fieldtype: 'Date',
                default: frm.doc.to_date || '',
                onchange: () => load_waybills()
            },
            {
                fieldname: 'sec_break_options',
                fieldtype: 'Section Break'
            },
            {
                fieldname: 'fetch_automatically',
                label: __('Fetch Automatically'),
                fieldtype: 'Check',
                default: 0,
                onchange: function() {
                    let auto = d.get_value('fetch_automatically');
                    d.get_field('waybills_html').$wrapper.toggle(!auto);
                    d.get_field('search_term').$wrapper.toggle(!auto);
                }
            },
            {
                fieldname: 'include_non_delivered',
                label: __('Include Project Waybill status other than Delivered'),
                fieldtype: 'Check',
                default: 0,
                onchange: () => load_waybills()
            },
            {
                fieldname: 'sec_break_list',
                fieldtype: 'Section Break',
                label: __('Matched Project Waybills')
            },
            {
                fieldname: 'search_term',
                label: __('Search'),
                fieldtype: 'Data',
                placeholder: __('Search Waybill name or operation...'),
                onchange: () => filter_table()
            },
            {
                fieldname: 'waybills_html',
                fieldtype: 'HTML'
            }
        ],
        primary_action_label: __('Get Items'),
        primary_action(values) {
            let selected_waybills = [];

            if (!values.fetch_automatically) {
                d.$wrapper.find('.waybill-check:checked').each(function() {
                    selected_waybills.push($(this).data('name'));
                });

                if (selected_waybills.length === 0) {
                    frappe.msgprint(__('Please select at least one Project Waybill or enable "Fetch Automatically".'));
                    return;
                }
            }

            frappe.call({
                method: 'fleeto.api.blanket_order.get_waybill_items_for_blanket_order',
                args: {
                    blanket_order: frm.doc.name,
                    customer: values.customer,
                    project: values.project,
                    from_date: values.from_date,
                    to_date: values.to_date,
                    waybills: selected_waybills,
                    fetch_automatically: values.fetch_automatically ? 1 : 0,
                    include_non_delivered: values.include_non_delivered ? 1 : 0
                },
                freeze: true,
                freeze_message: __('Generating Items from Waybills...'),
                callback: function(r) {
                    if (r.message && r.message.status === 'success') {
                        d.hide();
                        frm.reload_doc();
                        frappe.show_alert({
                            message: __('{0} Items updated from waybills.', [r.message.rows_added || 0]),
                            indicator: 'green'
                        });
                    }
                }
            });
        }
    });

    let waybill_records = [];

    function load_waybills() {
        d.fields_dict.waybills_html.$wrapper.html(
            '<div class="text-center text-muted p-3"><i class="fa fa-spinner fa-spin"></i> Finding matching Project Waybills...</div>'
        );

        frappe.call({
            method: 'fleeto.api.blanket_order.get_waybills_for_dialog',
            args: {
                blanket_order: frm.doc.name,
                customer: frm.doc.customer,
                project: frm.doc.custom_project,
                from_date: d.get_value('from_date'),
                to_date: d.get_value('to_date'),
                include_non_delivered: d.get_value('include_non_delivered') ? 1 : 0
            },
            callback: function(r) {
                waybill_records = r.message || [];
                render_table(waybill_records);
            }
        });
    }

    function render_table(list) {
        let html = `
            <div style="max-height: 260px; overflow-y: auto; border: 1px solid var(--border-color, #d1d8dd); border-radius: 4px;">
                <table class="table table-bordered table-hover table-sm" style="margin-bottom: 0;">
                    <thead style="position: sticky; top: 0; background: var(--bg-light-gray, #f8f9fa); z-index: 1;">
                        <tr>
                            <th width="40px" class="text-center"><input type="checkbox" id="select-all-waybills"></th>
                            <th>${__('Waybill')}</th>
                            <th>${__('Posting Date')}</th>
                            <th>${__('Operation Type')}</th>
                            <th>${__('Status')}</th>
                        </tr>
                    </thead>
                    <tbody>
        `;

        if (!list.length) {
            html += `<tr><td colspan="5" class="text-center text-muted p-3">${__('No Project Waybills matched the selected items templates')}</td></tr>`;
        } else {
            list.forEach(row => {
                let status_class = row.status === 'Delivered' ? 'green' : 'orange';
                html += `
                    <tr>
                        <td class="text-center">
                            <input type="checkbox" class="waybill-check" data-name="${frappe.utils.escape_html(row.name)}">
                        </td>
                        <td><strong>${frappe.utils.escape_html(row.name)}</strong></td>
                        <td>${frappe.datetime.str_to_user(row.posting_date) || ''}</td>
                        <td>${frappe.utils.escape_html(row.operation_type || '')}</td>
                        <td><span class="indicator-pill ${status_class}">${frappe.utils.escape_html(row.status || '')}</span></td>
                    </tr>
                `;
            });
        }

        html += `</tbody></table></div>`;
        d.fields_dict.waybills_html.$wrapper.html(html);

        d.$wrapper.find('#select-all-waybills').on('change', function() {
            d.$wrapper.find('.waybill-check').prop('checked', $(this).is(':checked'));
        });
    }

    function filter_table() {
        let term = (d.get_value('search_term') || '').toLowerCase().trim();
        if (!term) {
            render_table(waybill_records);
            return;
        }
        let filtered = waybill_records.filter(w => 
            (w.name && w.name.toLowerCase().includes(term)) ||
            (w.operation_type && w.operation_type.toLowerCase().includes(term))
        );
        render_table(filtered);
    }

    d.show();
    load_waybills();
}


function render_pricing_html(frm) {
    const templates = (frm.doc.items || [])
        .map(row => row.custom_operation_price_rule_template)
        .filter(Boolean);

    if (!templates.length) {
        frm.fields_dict.custom_operation_pricing_html && 
        frm.fields_dict.custom_operation_pricing_html.$wrapper.html(
            '<div class="text-muted text-center p-2">No Operation Pricing Rule Template selected.</div>'
        );
        return;
    }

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