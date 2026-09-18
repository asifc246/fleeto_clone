frappe.ui.form.on('Sales Invoice', {
    setup(frm) {
        frm.set_query('project', function(doc) {
            return {
                filters: {
                    customer: doc.customer || ' '
                }
            };
        });
    },

    customer(frm) {
        if (frm.doc.project) {
            frm.set_value('project', '');
            frm.trip_rules_data = { round_trips: [], per_legs: [] };
            frm.set_value('custom_trip_rules_json', '');
            render_sales_invoice_pricing_ui(frm);
            render_waybill_details_html(frm);
        }
    },

    project(frm) {
        if (frm.doc.project) {
            pull_project_records(frm);
        } else {
            frm.trip_rules_data = { round_trips: [], per_legs: [] };
            frm.set_value('custom_trip_rules_json', '');
            render_sales_invoice_pricing_ui(frm);
            render_waybill_details_html(frm);
        }
    },

    refresh(frm) {
        init_trip_state_from_invoice(frm);
        render_sales_invoice_pricing_ui(frm);
        render_waybill_details_html(frm);

        if (frm.doc.docstatus === 0) {
            frm.add_custom_button(__('Pull Record'), () => {
                if (!frm.doc.project) {
                    frappe.msgprint(__('Please select a Project first.'));
                    return;
                }
                pull_project_records(frm);
            }, __('Project Rates'));

            frm.add_custom_button(__('Project Waybill'), () => {
                if (!frm.doc.customer || !frm.doc.project) {
                    frappe.msgprint(__('Please select Customer and Project first.'));
                    return;
                }

                let has_rt = frm.trip_rules_data && frm.trip_rules_data.round_trips && frm.trip_rules_data.round_trips.length;
                let has_pl = frm.trip_rules_data && frm.trip_rules_data.per_legs && frm.trip_rules_data.per_legs.length;

                if (!has_rt && !has_pl) {
                    frappe.msgprint(__('No Round Trip or Per Leg rules available. Please pull or configure rules first.'));
                    return;
                }

                show_waybill_selector_dialog(frm);
            }, __('Get Items From'));
        }
    },

    before_save(frm) {
        if (frm.trip_rules_data) {
            frm.set_value('custom_trip_rules_json', JSON.stringify(frm.trip_rules_data));
        }
    }
});

// Watch child table changes to re-render waybill HTML breakdown dynamically
frappe.ui.form.on('Sales Invoice Item', {
    custom_waybills(frm) {
        render_waybill_details_html(frm);
    },
    items_remove(frm) {
        render_waybill_details_html(frm);
    }
});

function init_trip_state_from_invoice(frm) {
    let saved = frm.doc.custom_trip_rules_json;
    if (saved) {
        try {
            frm.trip_rules_data = typeof saved === 'string' ? JSON.parse(saved) : saved;
        } catch (e) {
            frm.trip_rules_data = { round_trips: [], per_legs: [] };
        }
    } else {
        frm.trip_rules_data = { round_trips: [], per_legs: [] };
    }
}

function sync_trip_rules_to_field(frm) {
    frm.set_value('custom_trip_rules_json', JSON.stringify(frm.trip_rules_data));
}

function get_random_id() {
    return Math.floor(1000 + Math.random() * 9000);
}

function clean_token(val, fallback = '') {
    let str = (val || fallback).toString().trim();
    return str.replace(/\s+/g, '_');
}

function generate_single_leg_name(leg_obj, frm) {
    let rand = get_random_id();
    let p = clean_token(frm.doc.project_name || frm.doc.project, 'PROJECT');

    let loading = clean_token(leg_obj.loading);
    let offloading = clean_token(leg_obj.off_loading || leg_obj.offloading);
    let route_str = (loading && offloading) ? `${loading}-${offloading}` : clean_token(leg_obj.leg, 'Leg');

    let op = clean_token(leg_obj.operation_type, 'Full_Container');
    let ctype = clean_token(leg_obj.container_type, 'ALL');

    return `${route_str}-${op}-${ctype}-${p}-${rand}`;
}

function generate_round_trip_name(legs, frm) {
    let rand = get_random_id();
    let p = clean_token(frm.doc.project_name || frm.doc.project, 'PROJECT');

    if (!legs || legs.length === 0) {
        return `Round_Trip-${p}-${rand}`;
    }

    let locations = [];

    if (legs.length === 1) {
        let load = clean_token(legs[0].loading);
        let offload = clean_token(legs[0].off_loading || legs[0].offloading);
        if (load) locations.push(load);
        if (offload) locations.push(offload);
    } else if (legs.length === 2) {
        let load1 = clean_token(legs[0].loading);
        let offload2 = clean_token(legs[1].off_loading || legs[1].offloading);
        if (load1) locations.push(load1);
        if (offload2) locations.push(offload2);
    } else {
        let load1 = clean_token(legs[0].loading);
        let load2 = clean_token(legs[1].loading);
        let last_offload = clean_token(legs[legs.length - 1].off_loading || legs[legs.length - 1].offloading);

        if (load1) locations.push(load1);
        if (load2) locations.push(load2);
        if (last_offload) locations.push(last_offload);
    }

    let route_str = locations.length ? locations.join('-') : 'Round_Trip';
    let op = clean_token(legs[0].operation_type, 'Full_Container');
    let ctype = clean_token(legs[0].container_type, 'ALL');

    return `${route_str}-${op}-${ctype}-Round_Trip-${p}-${rand}`;
}

async function get_routes_for_project(project) {
    if (!project) return [];
    return new Promise(resolve => {
        frappe.call({
            method: 'fleeto.api.sales_invoice.get_project_routes',
            args: { project: project },
            callback: (r) => resolve(r.message || [])
        });
    });
}

function pull_project_records(frm) {
    frappe.call({
        method: 'fleeto.api.sales_invoice.get_project_trip_rules',
        args: { project: frm.doc.project },
        freeze: true,
        freeze_message: __('Pulling configured combinations from Project...'),
        callback: function(r) {
            let rules = r.message || { round_trips: [], per_legs: [] };
            frm.trip_rules_data = rules;
            sync_trip_rules_to_field(frm);
            render_sales_invoice_pricing_ui(frm);

            let rt_count = (rules.round_trips || []).length;
            let pl_count = (rules.per_legs || []).length;

            frappe.show_alert({
                message: __('Pulled {0} Round Trips & {1} Per Leg combinations from Project.', [rt_count, pl_count]),
                indicator: 'green'
            });
        }
    });
}

async function render_sales_invoice_pricing_ui(frm) {
    let field = frm.fields_dict.custom_trip_config_html;
    if (!field) return;

    if (!frm.doc.project && !frm.doc.customer) {
        field.$wrapper.html(`
            <div class="alert alert-warning mb-0 text-center font-weight-bold" style="border:1px solid #ffeeba; background-color:#fff3cd; color:#856404; border-radius:8px;">
                <i class="fa fa-info-circle mr-1"></i> Please select a <strong>Project</strong> / <strong>Customer</strong> above to view and configure transport rates.
            </div>
        `);
        return;
    }

    if (!frm.doc.project_name && frm.doc.project) {
        await new Promise(resolve => {
            frappe.db.get_value('Project', frm.doc.project, 'project_name', (r) => {
                if (r && r.project_name) {
                    frm.doc.project_name = r.project_name;
                }
                resolve();
            });
        });
    }

    // let routes = await get_routes_for_project(frm.doc.project);

    let routes = await get_routes_for_project(frm.doc.project || frm.doc.customer);

    // let routes = [];

    // if (frm.doc.project) {
    // routes = await get_routes_for_project(frm.doc.project);
    // }

    // if ((!routes || routes.length === 0) && frm.doc.customer) {
    // routes = await get_routes_for_customer(frm.doc.customer);
    // }

    let route_options = `<option value="">Select Route Leg (${routes.length} found)...</option>` +
        routes.map(r => `<option value="${frappe.utils.escape_html(r.name)}" data-loading="${frappe.utils.escape_html(r.loading || '')}" data-offloading="${frappe.utils.escape_html(r.off_loading || '')}">${frappe.utils.escape_html(r.route_name || r.name)}</option>`).join('');

    const op_options = ['Full Container', 'Empty Container'].map(o => `<option value="${o}">${o}</option>`).join('');
    const act_options = ['Empty Collection', 'Empty Delivery', 'Full Receive', 'Full Collection', 'Full Delivery', 'Port Shuttling', 'Pull Out','Damage Collection','Damage Delivery','Damage Return','Damage Repair','Live Loading'].map(a => `<option value="${a}">${a}</option>`).join('');
    const ctype_options = ['ALL', '20DC', '40DC', '20HC', '40HC'].map(c => `<option value="${c}">${c === 'ALL' ? 'All Types' : c}</option>`).join('');

    let rules = frm.trip_rules_data || { round_trips: [], per_legs: [] };

    // SECTION 1: ROUND TRIPS
    let round_trip_cards = (rules.round_trips || []).map((rule, r_idx) => {
        let leg_chips = (rule.legs || []).map((l, l_idx) => `
            <div class="d-inline-flex align-items-center m-1 px-2 py-1 rounded" style="background:#ffffff; border:1px solid #cbd5e1; box-shadow:0 1px 2px rgba(0,0,0,0.05);">
                <div style="font-size:12px;">
                    <span class="badge badge-primary mr-1" style="background-color:#2563eb;">${frappe.utils.escape_html(l.leg)}</span>
                    <span class="badge badge-warning mr-1" style="background-color:#fef3c7; color:#92400e; border:1px solid #fde68a;">${frappe.utils.escape_html(l.container_type || 'ALL')}</span>
                    <span class="badge badge-secondary mr-1" style="background-color:#f1f5f9; color:#334155; border:1px solid #cbd5e1;">${frappe.utils.escape_html(l.operation_type || 'Full Container')}</span>
                    <span class="badge badge-info" style="background-color:#e0f2fe; color:#0369a1; border:1px solid #bae6fd;">${frappe.utils.escape_html(l.activity || 'Activity')}</span>
                </div>
                <a href="javascript:void(0)" class="remove-rt-leg-btn text-danger ml-2 font-weight-bold" data-rule="${r_idx}" data-leg="${l_idx}" style="font-size:16px; text-decoration:none;">&times;</a>
            </div>
        `).join('<span class="text-secondary mx-1 align-self-center font-weight-bold">&rarr;</span>');

        return `
            <div class="trip-card p-3 mb-3" style="background:#ffffff; border:1px solid #cbd5e1; border-radius:8px; box-shadow:0 1px 3px rgba(0,0,0,0.08);">
                <div class="d-flex justify-content-between align-items-center mb-2 pb-2" style="border-bottom:1px solid #f1f5f9;">
                    <span class="badge badge-pill badge-primary" style="font-size:11px; font-weight:600; background-color:#eff6ff; color:#1d4ed8; border:1px solid #dbeafe;">Round Trip #${r_idx + 1}</span>
                    <button type="button" class="btn btn-xs btn-outline-danger delete-rt-btn" data-rule="${r_idx}"><i class="fa fa-trash"></i> Remove</button>
                </div>

                <div class="mb-3">
                    <label class="text-muted mb-1 font-weight-bold" style="font-size:11px; letter-spacing:0.4px;">SEQUENCE LEGS</label>
                    <div class="d-flex flex-wrap align-items-center p-2 mb-2 rounded" style="background:#f8fafc; border:1px dashed #cbd5e1; min-height:48px;">
                        ${leg_chips || '<span class="text-muted small">No legs added yet. Choose route, container, operation, and activity below.</span>'}
                    </div>

                    <div class="form-row align-items-center p-2 rounded" style="background:#f1f5f9; border:1px solid #e2e8f0;">
                        <div class="col-sm-3">
                            <label class="text-muted mb-1 font-weight-bold" style="font-size:11px;">Route Leg</label>
                            <select class="form-control form-control-sm select-rt-route-picker" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border-color:#cbd5e1;">${route_options}</select>
                        </div>
                        <div class="col-sm-2">
                            <label class="text-muted mb-1 font-weight-bold" style="font-size:11px;">Container Type</label>
                            <select class="form-control form-control-sm select-rt-ctype-picker" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border-color:#cbd5e1;">${ctype_options}</select>
                        </div>
                        <div class="col-sm-3">
                            <label class="text-muted mb-1 font-weight-bold" style="font-size:11px;">Operation Type</label>
                            <select class="form-control form-control-sm select-rt-op-picker" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border-color:#cbd5e1;">${op_options}</select>
                        </div>
                        <div class="col-sm-2">
                            <label class="text-muted mb-1 font-weight-bold" style="font-size:11px;">Activity</label>
                            <select class="form-control form-control-sm select-rt-act-picker" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border-color:#cbd5e1;">${act_options}</select>
                        </div>
                        <div class="col-sm-2 text-right" style="margin-top:22px;">
                            <button type="button" class="btn btn-sm btn-primary btn-block add-leg-to-rt-btn font-weight-bold" data-rule="${r_idx}">+ Add Leg</button>
                        </div>
                    </div>
                </div>

                <div class="row">
                    <div class="col-sm-6">
                        <label class="text-muted mb-1 font-weight-bold" style="font-size:11px;">Generated Item Name</label>
                        <input type="text" class="form-control form-control-sm rt-name-input" data-rule="${r_idx}" value="${frappe.utils.escape_html(rule.trip_name || '')}" style="background:#ffffff; color:#0f172a; border-color:#cbd5e1;">
                    </div>
                    <div class="col-sm-3">
                        <label class="text-muted mb-1 font-weight-bold" style="font-size:11px;">Rate (SAR)</label>
                        <input type="number" step="0.01" class="form-control form-control-sm rt-rate-input text-right font-weight-bold" data-rule="${r_idx}" value="${rule.rate || 0}" style="background:#ffffff; color:#047857; border-color:#cbd5e1;">
                    </div>
                    <div class="col-sm-3">
                        <label class="text-muted mb-1 font-weight-bold" style="font-size:11px;">UOM</label>
                        <input type="text" class="form-control form-control-sm rt-uom-input" data-rule="${r_idx}" value="${frappe.utils.escape_html(rule.uom || 'Nos')}" style="background:#ffffff; color:#0f172a; border-color:#cbd5e1;">
                    </div>
                </div>
            </div>
        `;
    }).join('');

    // SECTION 2: PER LEG
    let per_leg_rows = (rules.per_legs || []).map((rule, r_idx) => {
        let route_select_options = routes.map(r => 
            `<option value="${frappe.utils.escape_html(r.name)}" data-loading="${frappe.utils.escape_html(r.loading || '')}" data-offloading="${frappe.utils.escape_html(r.off_loading || '')}" ${r.name === rule.leg ? 'selected' : ''}>${frappe.utils.escape_html(r.route_name || r.name)}</option>`
        ).join('');

        if (!routes.some(r => r.name === rule.leg) && rule.leg) {
            route_select_options = `<option value="${frappe.utils.escape_html(rule.leg)}" data-loading="${frappe.utils.escape_html(rule.loading || '')}" data-offloading="${frappe.utils.escape_html(rule.off_loading || '')}" selected>${frappe.utils.escape_html(rule.leg)}</option>` + route_select_options;
        }

        return `
            <tr style="border-bottom:1px solid #e2e8f0; background:#ffffff;">
                <td width="22%" style="vertical-align:middle; padding:8px;">
                    <select class="form-control form-control-sm pl-route-select" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border-color:#cbd5e1;">
                        ${route_select_options}
                    </select>
                </td>
                <td width="13%" style="vertical-align:middle; padding:8px;">
                    <select class="form-control form-control-sm pl-ctype-select" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border-color:#cbd5e1;">
                        ${['ALL', '20DC', '40DC', '20HC', '40HC'].map(c => `<option value="${c}" ${(rule.container_type || 'ALL') === c ? 'selected' : ''}>${c === 'ALL' ? 'All Types' : c}</option>`).join('')}
                    </select>
                </td>
                <td width="15%" style="vertical-align:middle; padding:8px;">
                    <select class="form-control form-control-sm pl-op-select" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border-color:#cbd5e1;">
                        ${['Full Container', 'Empty Container'].map(o => `<option value="${o}" ${rule.operation_type === o ? 'selected' : ''}>${o}</option>`).join('')}
                    </select>
                </td>
                <td width="15%" style="vertical-align:middle; padding:8px;">
                    <select class="form-control form-control-sm pl-act-select" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border-color:#cbd5e1;">
                        ${['Empty Collection', 'Empty Delivery', 'Full Receive', 'Full Collection', 'Full Delivery', 'Port Shuttling', 'Pull Out','Damage Collection','Damage Delivery','Damage Return','Damage Repair','Live Loading'].map(a => `<option value="${a}" ${rule.activity === a ? 'selected' : ''}>${a}</option>`).join('')}
                    </select>
                </td>
                <td style="vertical-align:middle; padding:8px;">
                    <input type="text" class="form-control form-control-sm pl-name-input" data-rule="${r_idx}" value="${frappe.utils.escape_html(rule.trip_name || '')}" style="background:#ffffff; color:#0f172a; border-color:#cbd5e1;">
                </td>
                <td width="10%" style="vertical-align:middle; padding:8px;">
                    <input type="number" step="0.01" class="form-control form-control-sm pl-rate-input text-right font-weight-bold" data-rule="${r_idx}" value="${rule.rate || 0}" style="background:#ffffff; color:#047857; border-color:#cbd5e1;">
                </td>
                <td width="7%" style="vertical-align:middle; padding:8px;">
                    <input type="text" class="form-control form-control-sm pl-uom-input" data-rule="${r_idx}" value="${frappe.utils.escape_html(rule.uom || 'Nos')}" style="background:#ffffff; color:#0f172a; border-color:#cbd5e1;">
                </td>
                <td width="4%" class="text-center" style="vertical-align:middle; padding:8px;">
                    <button type="button" class="btn btn-xs btn-outline-danger delete-pl-btn" data-rule="${r_idx}"><i class="fa fa-trash"></i></button>
                </td>
            </tr>
        `;
    }).join('');

    let display_project_title = frm.doc.project_name ? `${frm.doc.project_name} (${frm.doc.project})` : frm.doc.project;

    let wrapper_html = `
        <div style="background:#007fff; border:1px solid #0066cc; border-radius:10px; padding:18px; color:#ffffff;">
            <!-- TOOLBAR -->
            <div class="d-flex justify-content-between align-items-center mb-3 pb-2" style="border-bottom:1px solid rgba(255, 255, 255, 0.25);">
                <div>
                    <h6 class="mb-0 font-weight-bold" style="color:#ffffff;">
                        <i class="fa fa-sliders mr-1"></i> Transport Pricing Rules &bull; Project: <span>${frappe.utils.escape_html(display_project_title)}</span>
                    </h6>
                    <small style="color:#e0f2fe;">Pull from project or customize rules directly for this invoice</small>
                </div>
                <div>
                    <button type="button" class="btn btn-sm btn-light font-weight-bold" id="ui-btn-pull-record" style="color:#007fff;">
                        <i class="fa fa-refresh mr-1"></i> Pull Record
                    </button>
                </div>
            </div>

            <!-- SECTION 1: ROUND TRIPS -->
            <div class="mb-4">
                <div class="d-flex justify-content-between align-items-center mb-2 pb-1" style="border-bottom:1px solid rgba(255, 255, 255, 0.25);">
                    <span class="font-weight-bold text-uppercase" style="font-size:12px; color:#ffffff; letter-spacing:0.5px;">1. Round Trip Combinations (Priority 1)</span>
                    <button type="button" class="btn btn-xs btn-light font-weight-bold" id="ui-btn-add-rt" style="color:#007fff;">
                        <i class="fa fa-plus"></i> Add Round Trip
                    </button>
                </div>
                <div style="max-height:380px; overflow-y:auto; padding-right:4px;">
                    ${round_trip_cards || '<div class="small p-3 rounded text-center" style="background:#ffffff; color:#475569; border:1px dashed #cbd5e1;">No Round Trip rules configured for this invoice.</div>'}
                </div>
            </div>

            <!-- SECTION 2: PER LEG -->
            <div>
                <div class="d-flex justify-content-between align-items-center mb-2 pb-1" style="border-bottom:1px solid rgba(255, 255, 255, 0.25);">
                    <span class="font-weight-bold text-uppercase" style="font-size:12px; color:#ffffff; letter-spacing:0.5px;">2. Per Leg Rates (Priority 2 - Fallback)</span>
                    <button type="button" class="btn btn-xs btn-light font-weight-bold" id="ui-btn-add-pl" style="color:#007fff;">
                        <i class="fa fa-plus"></i> Add Per Leg
                    </button>
                </div>
                ${per_leg_rows ? `
                    <div style="background:#ffffff; border:1px solid #e2e8f0; border-radius:8px; overflow:hidden; max-height:380px; overflow-y:auto; box-shadow:0 1px 3px rgba(0,0,0,0.1);">
                        <table class="table table-sm mb-0" style="color:#0f172a;">
                            <thead style="background:#f1f5f9; color:#475569; font-size:11px; text-transform:uppercase; position:sticky; top:0; z-index:2;">
                                <tr>
                                    <th style="border-top:none; padding:10px 8px;">Route Leg</th>
                                    <th style="border-top:none; padding:10px 8px;">Container Type</th>
                                    <th style="border-top:none; padding:10px 8px;">Operation</th>
                                    <th style="border-top:none; padding:10px 8px;">Activity</th>
                                    <th style="border-top:none; padding:10px 8px;">Item Name</th>
                                    <th class="text-right" style="border-top:none; padding:10px 8px;">Rate</th>
                                    <th style="border-top:none; padding:10px 8px;">UOM</th>
                                    <th style="border-top:none; padding:10px 8px;"></th>
                                </tr>
                            </thead>
                            <tbody>${per_leg_rows}</tbody>
                        </table>
                    </div>
                ` : '<div class="small p-3 rounded text-center" style="background:#ffffff; color:#475569; border:1px dashed #cbd5e1;">No Per Leg rules configured for this invoice.</div>'}
            </div>
        </div>
    `;

    field.$wrapper.html(wrapper_html);

    field.$wrapper.find('#ui-btn-pull-record').on('click', () => {
        pull_project_records(frm);
    });

    field.$wrapper.find('#ui-btn-add-rt').on('click', () => {
        frm.trip_rules_data.round_trips.push({
            trip_name: generate_round_trip_name([], frm),
            rate: 1000,
            uom: 'Nos',
            legs: []
        });
        sync_trip_rules_to_field(frm);
        render_sales_invoice_pricing_ui(frm);
    });

    field.$wrapper.find('.delete-rt-btn').on('click', function() {
        let idx = parseInt($(this).data('rule'));
        frm.trip_rules_data.round_trips.splice(idx, 1);
        sync_trip_rules_to_field(frm);
        render_sales_invoice_pricing_ui(frm);
    });

    field.$wrapper.find('.add-leg-to-rt-btn').on('click', function() {
        let r_idx = parseInt($(this).data('rule'));
        let sel_route = field.$wrapper.find(`.select-rt-route-picker[data-rule="${r_idx}"]`);
        let val = sel_route.val();
        if (!val) {
            frappe.msgprint(__('Please choose a Route Leg first.'));
            return;
        }
        let opt = sel_route.find('option:selected');
        let rule = frm.trip_rules_data.round_trips[r_idx];

        rule.legs.push({
            leg: val,
            loading: opt.data('loading') || '',
            off_loading: opt.data('offloading') || '',
            container_type: field.$wrapper.find(`.select-rt-ctype-picker[data-rule="${r_idx}"]`).val() || 'ALL',
            operation_type: field.$wrapper.find(`.select-rt-op-picker[data-rule="${r_idx}"]`).val(),
            activity: field.$wrapper.find(`.select-rt-act-picker[data-rule="${r_idx}"]`).val()
        });

        rule.trip_name = generate_round_trip_name(rule.legs, frm);
        sync_trip_rules_to_field(frm);
        render_sales_invoice_pricing_ui(frm);
    });

    field.$wrapper.find('.remove-rt-leg-btn').on('click', function() {
        let r_idx = parseInt($(this).data('rule'));
        let l_idx = parseInt($(this).data('leg'));
        let rule = frm.trip_rules_data.round_trips[r_idx];

        rule.legs.splice(l_idx, 1);
        rule.trip_name = generate_round_trip_name(rule.legs, frm);

        sync_trip_rules_to_field(frm);
        render_sales_invoice_pricing_ui(frm);
    });

    field.$wrapper.find('.rt-name-input').on('change', function() {
        frm.trip_rules_data.round_trips[parseInt($(this).data('rule'))].trip_name = $(this).val();
        sync_trip_rules_to_field(frm);
    });
    field.$wrapper.find('.rt-rate-input').on('change', function() {
        frm.trip_rules_data.round_trips[parseInt($(this).data('rule'))].rate = flt($(this).val());
        sync_trip_rules_to_field(frm);
    });
    field.$wrapper.find('.rt-uom-input').on('change', function() {
        frm.trip_rules_data.round_trips[parseInt($(this).data('rule'))].uom = $(this).val();
        sync_trip_rules_to_field(frm);
    });

    field.$wrapper.find('#ui-btn-add-pl').on('click', () => {
        let first_route = routes.length ? routes[0] : null;
        let new_leg = {
            leg: first_route ? first_route.name : '',
            loading: first_route ? (first_route.loading || '') : '',
            off_loading: first_route ? (first_route.off_loading || '') : '',
            container_type: 'ALL',
            operation_type: 'Full Container',
            activity: 'Empty Collection',
            rate: 500,
            uom: 'Nos'
        };
        new_leg.trip_name = generate_single_leg_name(new_leg, frm);

        frm.trip_rules_data.per_legs.push(new_leg);
        sync_trip_rules_to_field(frm);
        render_sales_invoice_pricing_ui(frm);
    });

    field.$wrapper.find('.delete-pl-btn').on('click', function() {
        let idx = parseInt($(this).data('rule'));
        frm.trip_rules_data.per_legs.splice(idx, 1);
        sync_trip_rules_to_field(frm);
        render_sales_invoice_pricing_ui(frm);
    });

    field.$wrapper.find('.pl-route-select').on('change', function() {
        let idx = parseInt($(this).data('rule'));
        let val = $(this).val();
        let opt = $(this).find('option:selected');
        let leg_row = frm.trip_rules_data.per_legs[idx];

        leg_row.leg = val;
        leg_row.loading = opt.data('loading') || '';
        leg_row.off_loading = opt.data('offloading') || '';
        leg_row.trip_name = generate_single_leg_name(leg_row, frm);

        sync_trip_rules_to_field(frm);
        render_sales_invoice_pricing_ui(frm);
    });

    field.$wrapper.find('.pl-ctype-select').on('change', function() {
        let idx = parseInt($(this).data('rule'));
        let leg_row = frm.trip_rules_data.per_legs[idx];
        leg_row.container_type = $(this).val();
        leg_row.trip_name = generate_single_leg_name(leg_row, frm);

        sync_trip_rules_to_field(frm);
        render_sales_invoice_pricing_ui(frm);
    });

    field.$wrapper.find('.pl-op-select').on('change', function() {
        let idx = parseInt($(this).data('rule'));
        let leg_row = frm.trip_rules_data.per_legs[idx];
        leg_row.operation_type = $(this).val();
        leg_row.trip_name = generate_single_leg_name(leg_row, frm);

        sync_trip_rules_to_field(frm);
        render_sales_invoice_pricing_ui(frm);
    });

    field.$wrapper.find('.pl-act-select').on('change', function() {
        frm.trip_rules_data.per_legs[parseInt($(this).data('rule'))].activity = $(this).val();
        sync_trip_rules_to_field(frm);
    });

    field.$wrapper.find('.pl-name-input').on('change', function() {
        frm.trip_rules_data.per_legs[parseInt($(this).data('rule'))].trip_name = $(this).val();
        sync_trip_rules_to_field(frm);
    });

    field.$wrapper.find('.pl-rate-input').on('change', function() {
        frm.trip_rules_data.per_legs[parseInt($(this).data('rule'))].rate = flt($(this).val());
        sync_trip_rules_to_field(frm);
    });

    field.$wrapper.find('.pl-uom-input').on('change', function() {
        frm.trip_rules_data.per_legs[parseInt($(this).data('rule'))].uom = $(this).val();
        sync_trip_rules_to_field(frm);
    });
}

function show_waybill_selector_dialog(frm) {
    let default_from = frm.doc.custom_from_date_search || frm.doc.posting_date || frappe.datetime.get_today();
    let default_to = frm.doc.custom_to_date_search || frm.doc.posting_date || frappe.datetime.get_today();
    let default_vessel_from = frm.doc.custom_vessel_departure_from_date || '';
    let default_vessel_to = frm.doc.custom_vessel_departure_to_date || '';

    let d = new frappe.ui.Dialog({
        title: __('Select Project Waybills'),
        size: 'large',
        fields: [
            { fieldname: 'customer', label: __('Customer'), fieldtype: 'Link', options: 'Customer', default: frm.doc.customer, read_only: 1 },
            { fieldname: 'project', label: __('Project'), fieldtype: 'Link', options: 'Project', default: frm.doc.project, read_only: 1 },
            { fieldname: 'cb1', fieldtype: 'Column Break' },
            { fieldname: 'from_date', label: __('Posting From Date'), fieldtype: 'Date', default: default_from, onchange: () => load_waybills() },
            { fieldname: 'to_date', label: __('Posting To Date'), fieldtype: 'Date', default: default_to, onchange: () => load_waybills() },
            { fieldname: 'sb_vessel', fieldtype: 'Section Break', label: __('Vessel Departure Date Filter (Optional)') },
            { fieldname: 'vessel_departure_from_date', label: __('Vessel Departure From Date'), fieldtype: 'Date', default: default_vessel_from, onchange: () => load_waybills() },
            { fieldname: 'cb2', fieldtype: 'Column Break' },
            { fieldname: 'vessel_departure_to_date', label: __('Vessel Departure To Date'), fieldtype: 'Date', default: default_vessel_to, onchange: () => load_waybills() },
            { fieldname: 'sb_opt', fieldtype: 'Section Break' },
            { fieldname: 'fetch_automatically', label: __('Fetch Automatically'), fieldtype: 'Check', default: 0 },
            { fieldname: 'include_non_delivered', label: __('Include Status other than Delivered'), fieldtype: 'Check', default: 0, onchange: () => load_waybills() },
            { fieldname: 'sb_list', fieldtype: 'Section Break', label: __('Available Waybills') },
            { fieldname: 'search_term', label: __('Search'), fieldtype: 'Data', placeholder: __('Filter Waybills...'), onchange: () => filter_table() },
            { fieldname: 'waybills_html', fieldtype: 'HTML' }
        ],
        primary_action_label: __('Get Items'),
        primary_action(values) {
            let selected_waybills = [];
            if (!values.fetch_automatically) {
                d.$wrapper.find('.wb-select:checked').each(function() {
                    selected_waybills.push($(this).data('name'));
                });
                if (!selected_waybills.length) {
                    frappe.msgprint(__('Select at least one Project Waybill or enable Fetch Automatically.'));
                    return;
                }
            }

            frappe.call({
                method: 'fleeto.api.sales_invoice.get_items_from_waybills_ui',
                args: {
                    customer: values.customer,
                    project: values.project,
                    from_date: values.from_date,
                    to_date: values.to_date,
                    vessel_departure_from_date: values.vessel_departure_from_date,
                    vessel_departure_to_date: values.vessel_departure_to_date,
                    waybills: selected_waybills,
                    fetch_automatically: values.fetch_automatically ? 1 : 0,
                    include_non_delivered: values.include_non_delivered ? 1 : 0,
                    trip_config: frm.trip_rules_data || { round_trips: [], per_legs: [] }
                },
                freeze: true,
                freeze_message: __('Processing journeys and populating invoice items...'),
                callback: async function(r) {
                    if (r.message && r.message.status === 'success') {
                        let items = r.message.items || [];

                        if (!items.length) {
                            frappe.msgprint(__('No items matched the selected waybills with your configured criteria.'));
                            return;
                        }

                        frm.clear_table('items');

                        for (let row of items) {
                            let child = frm.add_child('items');

                            await frappe.model.set_value(child.doctype, child.name, 'item_code', row.item_code);
                            await frappe.model.set_value(child.doctype, child.name, 'qty', row.qty);
                            await frappe.model.set_value(child.doctype, child.name, 'rate', row.rate);
                            await frappe.model.set_value(child.doctype, child.name, 'price_list_rate', row.rate);
                            await frappe.model.set_value(child.doctype, child.name, 'amount', flt(row.qty) * flt(row.rate));

                            if (row.uom) {
                                await frappe.model.set_value(child.doctype, child.name, 'uom', row.uom);
                            }
                            if (row.custom_waybills) {
                                await frappe.model.set_value(child.doctype, child.name, 'custom_waybills', row.custom_waybills);
                            }
                        }

                        frm.refresh_field('items');
                        d.hide();

                        // Cache fetched waybill details on the form object for HTML renderer
                        frm._waybill_details_cache = r.message.waybill_details || {};
                        render_waybill_details_html(frm);

                        frappe.show_alert({
                            message: __('{0} Items populated with custom rates.', [items.length]),
                            indicator: 'green'
                        });
                    }
                }
            });
        }
    });

    let records = [];

    function load_waybills() {
        d.fields_dict.waybills_html.$wrapper.html(
            '<div class="text-center p-3 text-muted"><i class="fa fa-spinner fa-spin"></i> Finding Project Waybills...</div>'
        );
        frappe.call({
            method: 'fleeto.api.sales_invoice.get_waybills_for_invoice_dialog_ui',
            args: {
                customer: frm.doc.customer,
                project: frm.doc.project,
                from_date: d.get_value('from_date'),
                to_date: d.get_value('to_date'),
                vessel_departure_from_date: d.get_value('vessel_departure_from_date'),
                vessel_departure_to_date: d.get_value('vessel_departure_to_date'),
                include_non_delivered: d.get_value('include_non_delivered') ? 1 : 0,
                trip_config: frm.trip_rules_data || { round_trips: [], per_legs: [] }
            },
            callback: function(r) {
                records = r.message || [];
                render_table(records);
            }
        });
    }

    function render_table(list) {
        let html = `
            <div style="max-height: 250px; overflow-y: auto; border: 1px solid var(--border-color, #d1d8dd); border-radius: 4px;">
                <table class="table table-bordered table-sm table-hover mb-0">
                    <thead style="position: sticky; top: 0; background: var(--bg-light-gray, #f8f9fa); z-index: 1;">
                        <tr>
                            <th width="35" class="text-center"><input type="checkbox" id="check-all-wbs"></th>
                            <th>${__('Waybill')}</th>
                            <th>${__('Booking No')}</th>
                            <th>${__('Posting Date')}</th>
                            <th>${__('Operation Type')}</th>
                            <th>${__('Status')}</th>
                        </tr>
                    </thead>
                    <tbody>
        `;
        if (!list.length) {
            html += `<tr><td colspan="6" class="text-center text-muted p-2">${__('No Project Waybills matched the filters/configured criteria')}</td></tr>`;
        } else {
            list.forEach(row => {
                let pill = row.status === 'Delivered' ? 'green' : 'orange';
                html += `
                    <tr>
                        <td class="text-center"><input type="checkbox" class="wb-select" data-name="${frappe.utils.escape_html(row.name)}"></td>
                        <td><strong>${frappe.utils.escape_html(row.name)}</strong></td>
                        <td>${frappe.utils.escape_html(row.booking_number || '-')}</td>
                        <td>${frappe.datetime.str_to_user(row.posting_date) || '-'}</td>
                        <td>${frappe.utils.escape_html(row.operation_type || '')}</td>
                        <td><span class="indicator-pill ${pill}">${frappe.utils.escape_html(row.status || '')}</span></td>
                    </tr>
                `;
            });
        }
        html += `</tbody></table></div>`;
        d.fields_dict.waybills_html.$wrapper.html(html);

        d.$wrapper.find('#check-all-wbs').on('change', function() {
            d.$wrapper.find('.wb-select').prop('checked', $(this).is(':checked'));
        });
    }

    function filter_table() {
        let term = (d.get_value('search_term') || '').toLowerCase().trim();
        let filtered = !term ? records : records.filter(w =>
            (w.name && w.name.toLowerCase().includes(term)) ||
            (w.booking_number && w.booking_number.toLowerCase().includes(term)) ||
            (w.operation_type && w.operation_type.toLowerCase().includes(term))
        );
        render_table(filtered);
    }

    d.show();
    load_waybills();
}

// Renders items-wise summary and custom_waybills breakdown inside custom_waybill_details HTML field
function render_waybill_details_html(frm) {
    let field = frm.fields_dict.custom_waybill_details;
    if (!field) return;

    let items = (frm.doc.items || []).filter(it => it.custom_waybills);

    if (!items.length) {
        field.$wrapper.html(`
            <div class="py-1 px-2 text-muted small text-center" style="background:#f8fafc; border:1px dashed #cbd5e1; border-radius:4px; font-size:11px;">
                <i class="fa fa-info-circle mr-1"></i> No waybills linked to invoice items.
            </div>
        `);
        return;
    }

    let cache = frm._waybill_details_cache || {};

    let combined_rows = items.map((it, idx) => {
        let raw_tokens = (it.custom_waybills || '').split(',').map(t => t.trim()).filter(Boolean);

        let waybill_links = [];
        let booking_links = [];
        let seen_bookings = new Set();

        raw_tokens.forEach(token => {
            // Extract pure Waybill ID without parentheses
            let bare_wb = token.replace(/\s*\(.*?\)/, '').trim();

            // Extract booking number from string or backend cache
            let booking_match = token.match(/\((.*?)\)/);
            let booking_no = booking_match ? booking_match[1].trim() : '';

            if (!booking_no && cache[bare_wb] && cache[bare_wb].booking_number) {
                booking_no = cache[bare_wb].booking_number;
            }

            if (bare_wb) {
                waybill_links.push(`
                    <a href="/app/project-waybill/${encodeURIComponent(bare_wb)}" 
                       target="_blank" 
                       class="badge badge-light border text-monospace mr-1" 
                       style="font-size:10px; padding:3px 6px; background:#f1f5f9; color:#2563eb; text-decoration:none; font-weight:600;">
                       ${frappe.utils.escape_html(bare_wb)}
                    </a>
                `);
            }

            if (booking_no && !seen_bookings.has(booking_no)) {
                seen_bookings.add(booking_no);
                // Determines doc link based on standard prefix (e.g. Sales Order vs generic booking)
                let booking_route = booking_no.startsWith('SAL-ORD') 
                    ? `/app/sales-order/${encodeURIComponent(booking_no)}` 
                    : `/app/booking/${encodeURIComponent(booking_no)}`;

                booking_links.push(`
                    <a href="${booking_route}" 
                       target="_blank" 
                       class="badge badge-light border text-monospace mr-1" 
                       style="font-size:10px; padding:3px 6px; background:#f8fafc; color:#0f766e; text-decoration:none; font-weight:600;">
                       ${frappe.utils.escape_html(booking_no)}
                    </a>
                `);
            }
        });

        let title = it.item_name && it.item_name !== it.item_code 
            ? `${frappe.utils.escape_html(it.item_code)} <span class="text-muted">(${frappe.utils.escape_html(it.item_name)})</span>` 
            : frappe.utils.escape_html(it.item_code);

        return `
            <tr style="line-height:1.3; font-size:11px;">
                <td class="text-muted text-center" style="padding:5px 8px; width:35px; vertical-align:middle;">${idx + 1}</td>
                <td class="text-truncate" style="padding:5px 8px; width:35%; vertical-align:middle;" title="${frappe.utils.escape_html(it.item_code)}">
                    <strong>${title}</strong>
                </td>
                <td style="padding:5px 8px; width:30%; vertical-align:middle; white-space:normal;">
                    ${waybill_links.join('') || '-'}
                </td>
                <td style="padding:5px 8px; width:30%; vertical-align:middle; white-space:normal;">
                    ${booking_links.join('') || '-'}
                </td>
            </tr>
        `;
    }).join('');

    let wrapper_html = `
        <div style="background:#ffffff; border:1px solid #e2e8f0; border-radius:6px; padding:6px; font-size:11px;">
            <div class="table-responsive" style="border:1px solid #e2e8f0; border-radius:4px; max-height:220px; overflow-y:auto;">
                <table class="table table-sm table-hover mb-0" style="table-layout:fixed; width:100%;">
                    <thead class="thead-light" style="position:sticky; top:0; z-index:1; font-size:10px; text-transform:uppercase;">
                        <tr>
                            <th class="text-center" style="padding:6px 8px; width:35px;">#</th>
                            <th style="padding:6px 8px; width:35%;">Item</th>
                            <th style="padding:6px 8px; width:30%;">Waybill</th>
                            <th style="padding:6px 8px; width:30%;">Booking No</th>
                        </tr>
                    </thead>
                    <tbody>${combined_rows}</tbody>
                </table>
            </div>
        </div>
    `;

    field.$wrapper.html(wrapper_html);
}