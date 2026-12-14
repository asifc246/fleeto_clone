const DAMAGE_ACTIVITIES = [
    "",
    "Damage Collection",
    "Damage Delivery",
    "Damage Return",
    "Damage Repair"
];

const STANDARD_ACTIVITIES = [
    "",
    "Empty Collection",
    "Empty Delivery",
    "Full Receive",
    "Full Collection",
    "Full Delivery",
    "Port Shuttling",
    "Pull Out",
    "Live Loading",
    "Backload"
];


const ALL_ACTIVITIES = [
    "",
    "Empty Collection",
    "Empty Delivery",
    "Full Receive",
    "Full Collection",
    "Full Delivery",
    "Port Shuttling",
    "Pull Out",
    "Damage Collection",
    "Damage Delivery",
    "Damage Return",
    "Damage Repair",
    "Live Loading",
    "Backload"
];

const MATERIAL_ACTIVITIES = ["", "Inbound", "Outbound", "Direct"];

frappe.ui.form.on("Sales Order", {
    onload(frm){
        set_fleet_queries(frm);
        apply_project_field_visibility(frm);
        setup_typeahead_datalist(
            frm,
            'custom_material_customer_name',
            'fleeto.api.project_booking.get_previous_material_customer_names'
        );
    },
    setup(frm) {
        frm.set_query("custom_transporter", function () {
            return {
                filters: {
                    is_transporter: 1,
                },
            };
        });

        frm.set_query("custom_booking_project", () => ({
            filters: { custom_cstatus: ["!=", "Hold"] }
        }));
    },

    refresh(frm) {
        if (frm.doc.docstatus === 0) {
            calculate_booking_route_totals(frm);
        }
        render_custom_trip_expenses_html(frm);
        render_activity_details(frm);
        update_activity_options(frm);
        setup_activity_tooltips(frm);

        frm.fields_dict['custom_containers'].grid.wrapper.on(
            'keydown',
            'input[data-fieldname="container_number"]',
            function(e) {
                if (e.key === ' ' || e.code === 'Space' || e.which === 32) {
                    e.preventDefault();
                    return false;
                }
            }
        );


if (frm.doc.docstatus === 1) {
    frm.page.remove_inner_button(__('Project Waybill'), __('Create'));

    frm.add_custom_button(__('Project Waybill'), function () {
        const choice_dialog = new frappe.ui.Dialog({
            title: __('Generate Project Waybill'),
            fields: [
                {
                    fieldtype: 'HTML',
                    fieldname: 'method_selector_html',
                    options: `
                        <style>
                            .pwb-method-grid {
                                display: grid;
                                grid-template-columns: 1fr 1fr;
                                gap: 14px;
                                margin: 5px 0 10px 0;
                            }
                            .pwb-method-card {
                                border: 2px solid var(--border-color, #e2e8f0);
                                border-radius: 8px;
                                padding: 16px 14px;
                                cursor: pointer;
                                transition: all 0.2s ease-in-out;
                                background: var(--card-bg, #ffffff);
                                position: relative;
                                display: flex;
                                flex-direction: column;
                                justify-content: space-between;
                            }
                            .pwb-method-card:hover {
                                border-color: var(--primary, #171717);
                                transform: translateY(-2px);
                                box-shadow: 0 4px 12px rgba(0, 0, 0, 0.05);
                            }
                            .pwb-method-card.active {
                                border-color: var(--primary, #171717);
                                background: var(--control-bg, #f8fafc);
                            }
                            .pwb-method-card .card-badge {
                                position: absolute;
                                top: 12px;
                                right: 12px;
                                width: 18px;
                                height: 18px;
                                border-radius: 50%;
                                border: 2px solid var(--border-color, #cbd5e1);
                                display: flex;
                                align-items: center;
                                justify-content: center;
                                font-size: 10px;
                                color: transparent;
                            }
                            .pwb-method-card.active .card-badge {
                                border-color: var(--primary, #171717);
                                background: var(--primary, #171717);
                                color: #ffffff;
                            }
                            .pwb-card-title {
                                font-size: 14px;
                                font-weight: 600;
                                color: var(--text-color, #1e293b);
                                margin-bottom: 6px;
                                display: flex;
                                align-items: center;
                                gap: 8px;
                            }
                            .pwb-card-desc {
                                font-size: 12px;
                                color: var(--text-muted, #64748b);
                                line-height: 1.45;
                                margin-bottom: 12px;
                            }
                            .pwb-tag {
                                display: inline-block;
                                font-size: 11px;
                                font-weight: 500;
                                padding: 2px 8px;
                                border-radius: 4px;
                                width: fit-content;
                            }
                            .pwb-tag-primary {
                                background: #eff6ff;
                                color: #1d4ed8;
                            }
                            .pwb-tag-secondary {
                                background: #f1f5f9;
                                color: #475569;
                            }
                        </style>

                        <div class="pwb-method-grid">
                            <!-- Option 1: Custom Filter / Selective Mode -->
                            <div class="pwb-method-card active" data-mode="dialog_mode">
                                <div class="card-badge"><i class="fa fa-check"></i></div>
                                <div>
                                    <div class="pwb-card-title">
                                        <i class="fa fa-sliders text-primary"></i>
                                        ${__('Selective Process')}
                                    </div>
                                    <div class="pwb-card-desc">
                                        ${__('Choose specific driver, vehicle, and unallocated routes or containers manually.')}
                                    </div>
                                </div>
                                <span class="pwb-tag pwb-tag-primary">${__('Recommended')}</span>
                            </div>

                            <!-- Option 2: Direct / Fast Convert -->
                            <div class="pwb-method-card" data-mode="direct_mode">
                                <div class="card-badge"><i class="fa fa-check"></i></div>
                                <div>
                                    <div class="pwb-card-title">
                                        <i class="fa fa-bolt text-warning"></i>
                                        ${__('Quick Convert')}
                                    </div>
                                    <div class="pwb-card-desc">
                                        ${__('Directly create waybill with all available pending routes and containers at once.')}
                                    </div>
                                </div>
                                <span class="pwb-tag pwb-tag-secondary">${__('Bulk Transfer')}</span>
                            </div>
                        </div>
                    `
                }
            ],
            primary_action_label: __('Continue'),
            primary_action: function () {
                const selected_mode = choice_dialog.$wrapper.find('.pwb-method-card.active').data('mode') || 'dialog_mode';
                choice_dialog.hide();

                if (locals[frm.doctype] && locals[frm.doctype][frm.doc.name]) {
                    delete locals[frm.doctype][frm.doc.name];
                }

                if (selected_mode === 'direct_mode') {
                    execute_direct_creation(frm);
                } else {
                    execute_dialog_creation(frm);
                }
            }
        });

        // Click selection handler for the custom cards
        choice_dialog.$wrapper.on('click', '.pwb-method-card', function () {
            choice_dialog.$wrapper.find('.pwb-method-card').removeClass('active');$(this).addClass('active');
        });

        choice_dialog.show();
    }, __('Create'));

    setup_container_chargeable_booking_buttons(frm);
}

        setup_cro_search_autocomplete(frm)

        render_waybill_activity_progress(frm);


        if (frm.doc.docstatus === 1) {
            setup_unlock_button(frm)
            apply_grid_controls(frm);
            lock_submitted_child_rows(frm, 'custom_containers');
            lock_submitted_child_rows(frm, 'custom_route_details');
            lock_submitted_child_rows(frm, 'custom_material_details'); // replace with your actual fieldname
        }

        

        apply_project_field_visibility(frm);

        load_activity_descriptions(frm, function () {
            setup_activity_tooltips(frm);
            update_all_row_tooltips(frm);
        });

        frappe.db.get_single_value("Fleeto Settings", "advanced_updation_user_role")
        .then(role => {
            const allowed_role = role || "System Manager";

            const target_fields = [
                "custom_yard", "custom_operation_type", "custom_order_number_or_cro_number",
                "custom_cro_number", "custom_shipment_number", "custom_delivery_number",
                "custom_transporter", "custom_remarks", "custom_container_qty",
                "custom_container_type", "custom_weight", "custom_truck_qty",
                "custom_material", "custom_material_customer_name", "custom_trailer_type",
                "custom_pallet_qty", "custom_shipment_type", "custom_to_type",
                "custom_shipping_line", "custom_vessel", "custom_voy", "custom_pol",
                "custom_plant", "custom_vessel_departure_date", "custom_total_diesel_cost",
                "custom_total_trip_km", "custom_total_trip_amount", "custom_legs"
            ];

            // Filter only the target fields that have allow_on_submit enabled in the DocType
            const eligible_fields = target_fields.filter(fieldname => {
                const df = frappe.meta.get_docfield(frm.doctype, fieldname);
                return df && df.allow_on_submit;
            });

            // Apply permission check to each filtered field
            eligible_fields.forEach(fieldname => {
                setPostSubmitFieldPermission(frm, fieldname, allowed_role);
            });
        });
    },

    custom_operation_template(frm) {
        if (!frm.doc.custom_operation_template) {
            frm.clear_table("custom_route_details");
            frm.refresh_field("custom_route_details");
            calculate_booking_route_totals(frm);
            render_activity_details(frm);
            return;
        }

        const project_val = frm.doc.custom_booking_project || frm.doc.project || "";

        frappe.call({
            method: "fleeto.api.project_booking.get_operation_template_route_details",
            args: {
                operation_template: frm.doc.custom_operation_template,
                project: project_val,
                custom_booking_project: project_val,
            },
            freeze: true,
            freeze_message: __("Loading routes from Operation Template..."),
            callback(r) {
                const routes = r.message || [];
                frm.clear_table("custom_route_details");

                routes.forEach((route) => {
                    const row = frm.add_child("custom_route_details");
                    row.project_route = route.project_route;
                    row.route_name = route.route_name;
                    row.activity = route.activity || "";
                    row.loading = route.loading;
                    row.off_loading = route.off_loading;
                    row.route_type = route.route_type;
                    row.required_time = flt(route.required_time);
                    row.km = flt(route.km);
                    row.fuel_average = flt(route.fuel_average);
                    row.diesel_liters = flt(route.diesel_liters);
                    row.diesel_price = flt(route.diesel_price);
                    row.diesel_amount = flt(route.diesel_amount);
                    row.trip_amount = flt(route.trip_amount);
                });

                frm.refresh_field("custom_route_details");
                calculate_booking_route_totals(frm);
                render_activity_details(frm);
            },
        });
    },

    custom_booking_project(frm) {
        apply_project_field_visibility(frm);
        frm._fleet_op_project = null;          // invalidate cache
        update_activity_options(frm);
        if (frm.doc.custom_booking_project) {
            frappe.db.get_value('Project', frm.doc.custom_booking_project, 'customer')
                .then(r => {
                    if (r.message && r.message.customer) {
                        frm.set_value('customer', r.message.customer);
                    } else {
                        frm.set_value('customer', null);
                    }
                });

            if (frm.doc.custom_operation_template) {
                frm.trigger("custom_operation_template");
            }
        } else {
            frm.set_value('customer', null);
        }
    },

    project(frm) {
        frm._fleet_op_project = null;
        update_activity_options(frm);
        if (frm.doc.custom_operation_template && !frm.doc.custom_booking_project) {
            frm.trigger("custom_operation_template");
        }
    },

    // custom_container_type(frm) {
    //     populate_containers(frm);
    // },

    custom_container_type(frm) {
        if (frm.__is_populating_from_cro) return;
        open_assign_dialog(frm, frm.doc.custom_container_type);
    },

    custom_container_qty(frm) {
        populate_containers(frm);
    },

    custom_route_details_add(frm) {
        calculate_booking_route_totals(frm);
        render_activity_details(frm);
        update_activity_options(frm);
    },

    custom_route_details_remove(frm) {
        calculate_booking_route_totals(frm);
        render_activity_details(frm);
        update_activity_options(frm);
    },

    custom_material_details_add(frm) { 
        update_activity_options(frm); 
    },
    custom_material_details_remove(frm) { 
        update_activity_options(frm); 
    },

    customer: function(frm) {
        if (!frm.doc.customer) {
            frm.clear_table('items');
            frm.refresh_field('items');
            return;
        }

        if (frm.doc.docstatus == 0){

        frappe.call({
            method: 'fleeto.api.project_booking.get_booking_items',
            args: {
                customer: frm.doc.customer
            },
            freeze: true,
            callback: function(r) {
                frm.clear_table('items');

                if (r.message && r.message.length > 0) {
                    r.message.forEach(item => {
                        let row = frm.add_child('items');
                        row.item_code = item.name;
                        row.item_name = item.item_name;
                        row.description = item.description;
                        row.uom = item.stock_uom;
                        row.qty = 1;
                        row.delivery_date = frm.doc.transaction_date;
                    });
                }
                frm.refresh_field('items');
            }
        });
        }
    },
    
    custom_transporter(frm) {
        calculate_booking_route_totals(frm);
    },
    custom_total_routes(frm) {
        render_route_progress_bar(frm);
    },
    
    custom_completed_routes(frm) {
        render_route_progress_bar(frm);
    },
    custom_truck_qty: function(frm) {
        if (frm.doc.docstatus === 0) {
            generate_material_rows(frm);
        }
        update_activity_options(frm);
    },
    custom_weight: function(frm) {
        if (frm.doc.docstatus === 0) {
            generate_material_rows(frm);
        }
    },
    custom_material: function(frm) {
        if (frm.doc.docstatus === 0) {
            generate_material_rows(frm);
        }
    },
    custom_material_customer_name: function(frm) {
        if (frm.doc.docstatus === 0) {
            generate_material_rows(frm);
        }
    },
    custom_pallet_qty:function(frm){
        if (frm.doc.docstatus === 0) {
            generate_material_rows(frm);
        }
    }
});

frappe.ui.form.on("Booking Route Details", {
    project_route(frm, cdt, cdn) {
        let row = locals[cdt][cdn];
        if (!row.project_route) {
            clear_booking_route_row(frm, cdt, cdn);
            return;
        }

        // const project_val = frm.doc.custom_booking_project || frm.doc.project || "";

        // if (project_val) {
        //     frappe.call({
        //         method: "fleeto.api.project_route.get_project_route_rates",
        //         args: {
        //             project: project_val,
        //             transport_route: row.project_route,
        //         },
        //         callback(r) {
        //             const rates = r.message || {};
        //             apply_booking_rates_to_row(frm, cdt, cdn, rates);
        //         },
        //     });
        // } else {
        //     frappe.db.get_value(
        //         "Transport Route",
        //         row.project_route,
        //         ["route_name", "activity", "loading", "off_loading", "route_type"],
        //         (rates) => {
        //             apply_booking_rates_to_row(frm, cdt, cdn, rates || {});
        //         }
        //     );
        // }

        fetch_booking_route_rates(frm, cdt, cdn);
        render_activity_details(frm);
    },

    activity(frm,cdt,cdn) {
        update_activity_options(frm);
        render_activity_details(frm);

        let row = locals[cdt][cdn];
        if (!row) return;

        update_row_tooltip(frm, cdn, row.activity);
        if (row.project_route) {
            fetch_booking_route_rates(frm, cdt, cdn);
        }
    },

    km(frm, cdt, cdn) {
        calculate_booking_row_fuel(frm, cdt, cdn);
    },

    fuel_average(frm, cdt, cdn) {
        calculate_booking_row_fuel(frm, cdt, cdn);
    },

    diesel_price(frm, cdt, cdn) {
        calculate_booking_row_fuel(frm, cdt, cdn);
    },

    trip_amount(frm) {
        calculate_booking_route_totals(frm);
    },
    custom_route_details_remove: function(frm) {
        // Recalculate options if rows are deleted
        update_activity_options(frm);
    },
    // route_type(frm, cdt, cdn) {
    //     // handle_round_trip_route(frm, cdt, cdn);
    //     const row = locals[cdt][cdn];

    //     // Guard: Prevent recursion when reset from RoundTrip -> OneWay
    //     if (row._is_updating_type) {
    //         delete row._is_updating_type;
    //         return;
    //     }

    //     handle_round_trip_route(frm, cdt, cdn);
    // },

    route_type: function(frm, cdt, cdn) {
        const row = locals[cdt][cdn];

        // Guard: Prevent loop when resetting RoundTrip -> OneWay programmatically
        if (row._is_updating_type) {
            delete row._is_updating_type;
            return;
        }

        if (!row || row.route_type !== "RoundTrip") return;

        if (!row.loading || !row.off_loading) {
            row._is_updating_type = true;
            frappe.model.set_value(cdt, cdn, "route_type", "OneWay");
            frappe.msgprint({
                title: __("Missing Locations"),
                indicator: "orange",
                message: __("Please select a route with valid Loading and Off Loading points before choosing RoundTrip.")
            });
            return;
        }

        const return_route = `${row.off_loading} &rarr; ${row.loading}`;

        // Confirmation prompt before proceeding
        frappe.confirm(
            __(
                "You selected <b>RoundTrip</b> for <b>{0} &rarr; {1}</b>.<br><br>" +
                "This will convert this leg to <b>OneWay</b> and create/append the return leg:<br>" +
                "<b style='color: var(--primary);'>{2}</b>.<br><br>" +
                "Do you want to continue?",
                [row.loading, row.off_loading, return_route]
            ),
            // On Confirm:
            function() {
                execute_round_trip_conversion(frm, cdt, cdn, row);
            },
            // On Cancel: Revert selection back to OneWay
            function() {
                row._is_updating_type = true;
                frappe.model.set_value(cdt, cdn, "route_type", "OneWay");
            }
        );
    }
});

frappe.ui.form.on('Booking Container', {
    container_number: function(frm, cdt, cdn) {
        let row = locals[cdt][cdn];
        if (row.container_number && /\s/.test(row.container_number)) {
            // Silently strips all spaces (including spaces from paste)
            frappe.model.set_value(cdt, cdn, 'container_number', row.container_number.replace(/\s+/g, ''));
        }
    }
});

frappe.ui.form.on("Booking Material Details",{
    custom_material_details_add: function(frm) {
        update_activity_options(frm);

    },
    custom_material_details_remove: function(frm) {
        update_activity_options(frm);
    }
})

// function update_activity_options(frm) {
//     let rows = frm.doc.custom_route_details || [];
//     let material_rows = frm.doc.custom_material_details || [];
//     let has_materials = material_rows.length > 0;

//     let allowed_options;

//     if (has_materials) {
//         // Condition: When custom_material_details is not empty
//         allowed_options = ["", "Inbound", "Outbound","Direct"];
//     } else {
//         // Fallback to your existing logic when material table is empty
//         let first_selected = rows.find(r => r.activity);
//         if (first_selected) {
//             let is_damage = first_selected.activity.trim().startsWith("Damage");
//             allowed_options = is_damage ? DAMAGE_ACTIVITIES : STANDARD_ACTIVITIES;
//         } else {
//             allowed_options = ALL_ACTIVITIES;
//         }
//     }

//     // Set options on the child table field definition
//     frm.set_df_property("custom_route_details", "options", allowed_options.join("\n"), frm.doc.name, "activity");
//     frm.refresh_field("custom_route_details");
// }

// Reads Project.custom_fleet_operation_type (cached per project)
function get_fleet_operation_type(frm) {
    const project = frm.doc.custom_booking_project || frm.doc.project;
    if (!project) {
        frm._fleet_op_project = "";
        frm._fleet_op_type = "";
        return Promise.resolve("");
    }
    if (frm._fleet_op_project === project && frm._fleet_op_type !== undefined) {
        return Promise.resolve(frm._fleet_op_type);
    }
    return frappe.db
        .get_value("Project", project, "custom_fleet_operation_type")
        .then(r => {
            frm._fleet_op_project = project;
            frm._fleet_op_type = (r.message && r.message.custom_fleet_operation_type) || "";
            return frm._fleet_op_type;
        });
}

async function update_activity_options(frm) {
    const grid = frm.fields_dict.custom_route_details?.grid;
    if (!grid) return;

    const fleet_type = await get_fleet_operation_type(frm);
    const rows = frm.doc.custom_route_details || [];

    let allowed_options;
    if (fleet_type === "Material") {
        allowed_options = MATERIAL_ACTIVITIES;
    } else {
        const first_selected = rows.find(r => r.activity);
        if (first_selected) {
            const is_damage = first_selected.activity.trim().startsWith("Damage");
            allowed_options = is_damage ? DAMAGE_ACTIVITIES : STANDARD_ACTIVITIES;
        } else {
            allowed_options = ALL_ACTIVITIES;
        }
    }

    const opts = allowed_options.join("\n");
    const df = grid.get_docfield("activity");
    if (df && df.options === opts) return; // nothing changed, avoid re-render/focus loss

    grid.update_docfield_property("activity", "options", opts);
    grid.refresh();
}

// Blank out an activity that isn't valid for the current project type
function sanitize_activity(frm, activity) {
    if (frm._fleet_op_type === "Material") {
        return MATERIAL_ACTIVITIES.includes(activity) ? activity : "";
    }
    return activity || "";
}

function check_master_flags(frm) {
    let allow_all_routes = false;
    let allow_all_driver_vehicle = false;

    if (frm.doc.project) {
        frappe.call({
            method: "frappe.client.get_value",
            args: {
                doctype: "Project",
                filters: { name: frm.doc.project },
                fieldname: ["custom_allow_all_routes", "custom_allow_all_driver_and_vehicle"],
            },
            async: false,
            callback: function (r) {
                if (r.message) {
                    allow_all_routes = Boolean(r.message.custom_allow_all_routes);
                    allow_all_driver_vehicle = Boolean(r.message.custom_allow_all_driver_and_vehicle);
                }
            },
        });
    } else if (frm.doc.customer) {
        frappe.call({
            method: "frappe.client.get_value",
            args: {
                doctype: "Customer",
                filters: { name: frm.doc.customer },
                fieldname: ["custom_allow_all_routes", "custom_allow_all_driver_and_vehicle"],
            },
            async: false,
            callback: function (r) {
                if (r.message) {
                    allow_all_routes = Boolean(r.message.custom_allow_all_routes);
                    allow_all_driver_vehicle = Boolean(r.message.custom_allow_all_driver_and_vehicle);
                }
            },
        });
    }

    return { allow_all_routes, allow_all_driver_vehicle };
}

// Fetch and cache descriptions from 'Activity Description' DocType
function load_activity_descriptions(frm, callback) {
    if (frm._activity_descriptions) {
        if (callback) callback();
        return;
    }

    frappe.db.get_list("Activity Description", {
        fields: ["activity", "description"],
        limit: 0
    }).then((records) => {
        frm._activity_descriptions = {};
        (records || []).forEach((item) => {
            if (item.activity && item.description) {
                frm._activity_descriptions[item.activity] = item.description;
            }
        });

        if (callback) callback();
    });
}

// Bind hover listeners for select dropdown options and static grid cells
function setup_activity_tooltips(frm) {
    const table_field = "custom_route_details";
    const $grid = frm.fields_dict[table_field]?.$wrapper;
    if (!$grid) return;

    // 1. Tooltips inside dropdown options
    $grid.off("mouseenter focus", 'select[data-fieldname="activity"]').on(
        "mouseenter focus",
        'select[data-fieldname="activity"]',
        function () {
            const descriptions = frm._activity_descriptions || {};
            $(this).find("option").each(function () {
                const val = $(this).val();
                if (val && descriptions[val]) {
                    $(this).attr("title", descriptions[val]);
                }
            });
        }
    );

    // 2. Tooltips on static grid cells during hover
    $grid.off("mouseenter", 'div[data-fieldname="activity"]').on(
        "mouseenter",
        'div[data-fieldname="activity"]',
        function () {
            const descriptions = frm._activity_descriptions || {};
            const current_text = $(this).text().trim();
            if (current_text && descriptions[current_text]) {
                $(this).attr("title", descriptions[current_text]);
            }
        }
    );
}

// Update title attribute for a specific grid row
function update_row_tooltip(frm, cdn, activity_value) {
    const descriptions = frm._activity_descriptions || {};
    const grid_row = frm.fields_dict.custom_route_details?.grid?.get_row(cdn);

    if (grid_row) {
        const desc = descriptions[activity_value] || "";
        $(grid_row.row).find('[data-fieldname="activity"]').attr("title", desc);
    }
}

// Initialize tooltips for all existing rows on load
function update_all_row_tooltips(frm) {
    const rows = frm.doc.custom_route_details || [];
    rows.forEach((row) => {
        update_row_tooltip(frm, row.name, row.activity);
    });
}

function fetch_booking_route_rates(frm, cdt, cdn) {
    const row = locals[cdt][cdn];
    if (!row || !row.project_route) {
        return;
    }

    const flags = check_master_flags(frm);
    const project_val = frm.doc.custom_booking_project || frm.doc.project || "";
    const operation_type = (frm.doc.custom_operation_type || "").trim();
    const operation_subtype = (row.activity || "").trim();

    if (project_val && !flags.allow_all_routes) {
        frappe.call({
            method: "fleeto.api.project_route.get_project_route_rates",
            args: {
                project: project_val,
                transport_route: row.project_route,
                operation_type: operation_type,
                operation_subtype: operation_subtype,
            },
            callback(r) {
                const rates = r.message || {};
                apply_booking_rates_to_row(frm, cdt, cdn, rates);
            },
        });
        return;
    }

    frappe.db.get_value(
        "Transport Route",
        row.project_route,
        ["route_name", "activity", "loading", "off_loading", "route_type"],
        (rates) => {
            apply_booking_rates_to_row(frm, cdt, cdn, rates || {});
        }
    );
}

function apply_booking_rates_to_row(frm, cdt, cdn, rates) {
    let row = locals[cdt][cdn];
    row.route_name = rates.route_name || "";
    const matched_activity = rates.activity || rates.operation_subtype || "";
    if (!row.activity && matched_activity) {
        row.activity = matched_activity;
    }
    row.loading = rates.loading || "";
    row.off_loading = rates.off_loading || "";
    row.route_type = rates.route_type || "";
    row.required_time = flt(rates.required_time);
    row.km = flt(rates.km);
    row.fuel_average = flt(rates.fuel_average);
    row.diesel_price = flt(rates.diesel_price);
    row.trip_amount = flt(rates.trip_amount);

    calculate_booking_row_fuel(frm, cdt, cdn);
}

function calculate_booking_row_fuel(frm, cdt, cdn) {
    let row = locals[cdt][cdn];
    const km = flt(row.km);
    const avg = flt(row.fuel_average);
    const price = flt(row.diesel_price);

    row.diesel_liters = avg > 0 ? flt(km / avg, 2) : 0;
    row.diesel_amount = flt(row.diesel_liters * price, 2);

    frm.refresh_field("custom_route_details");
    calculate_booking_route_totals(frm);
}

function clear_booking_route_row(frm, cdt, cdn) {
    let row = locals[cdt][cdn];
    row.route_name = "";
    row.activity = "";
    row.loading = "";
    row.off_loading = "";
    row.route_type = "";
    row.required_time = 0;
    row.km = 0;
    row.fuel_average = 0;
    row.diesel_liters = 0;
    row.diesel_price = 0;
    row.diesel_amount = 0;
    row.trip_amount = 0;

    frm.refresh_field("custom_route_details");
    calculate_booking_route_totals(frm);
}

function calculate_booking_route_totals(frm) {
    const set_field_value = (fieldname, value) => {
        if (frm.fields_dict[fieldname]) {
            frm.set_value(fieldname, value);
        }
    };

    if (frm.doc.custom_transporter) {
        set_field_value("custom_total_trip_km", 0);
        set_field_value("total_trip_km", 0);

        set_field_value("custom_total_diesel_cost", 0);
        set_field_value("total_diesel_cost", 0);

        set_field_value("custom_total_trip_amount", 0);
        set_field_value("total_trip_amount", 0);

        set_field_value("custom_legs", 0);
        set_field_value("legs", 0);
        return;
    }

    let total_km = 0;
    let total_diesel_amount = 0;
    let total_trip_sum = 0;
    const rows = frm.doc.custom_route_details || [];

    rows.forEach((row, index) => {
        row.idx = index + 1;
        total_km += flt(row.km);
        total_diesel_amount += flt(row.diesel_amount);
        total_trip_sum += flt(row.trip_amount);
    });

    frm.refresh_field("custom_route_details");

    set_field_value("custom_total_trip_km", total_km);
    set_field_value("total_trip_km", total_km);

    set_field_value("custom_total_diesel_cost", flt(total_diesel_amount, 2));
    set_field_value("total_diesel_cost", flt(total_diesel_amount, 2));

    set_field_value("custom_total_trip_amount", flt(total_trip_sum, 2));
    set_field_value("total_trip_amount", flt(total_trip_sum, 2));

    set_field_value("custom_legs", rows.length);
    set_field_value("legs", rows.length);
}

function render_custom_trip_expenses_html(frm) {
    const html_field = frm.get_field("custom_trip_expenses") || frm.get_field("trip_expenses_html");
    if (!html_field) return;

    if (frm.is_new()) {
        html_field.$wrapper.html(
            `<p class="text-muted">${__("Save the document to view trip expenses.")}</p>`
        );
        return;
    }

    frappe.call({
        method: "fleeto.api.trip_expense.get_trip_expenses_html",
        args: {
            way_bill_name: frm.doc.name,
        },
        callback(r) {
            html_field.$wrapper.html(r.message || "");
            html_field.$wrapper.find(".fleeto-unpaid-link").on("click", function (e) {
                e.preventDefault();
                const route = $(this).data("route");
                if (!route) return;
                if (route.type === "form") {
                    frappe.set_route("Form", route.doctype, route.name);
                } else if (route.type === "list") {
                    frappe.set_route("List", route.doctype, route.filters || {});
                }
            });
        },
    });
}

// function populate_containers(frm) {
//     const type = frm.doc.custom_container_type;
//     const qty = parseInt(frm.doc.custom_container_qty, 10);

//     if (type && qty > 0) {
//         frm.clear_table("custom_containers");

//         for (let i = 0; i < qty; i++) {
//             let row = frm.add_child("custom_containers");
//             row.container_type = type;
//         }

//         frm.refresh_field("custom_containers");
//     }
// }

async function render_activity_details(frm) {
    const route_details = frm.doc.custom_route_details || [];
    let items = [];

    try {
        if (route_details.length) {
            items = route_details
                .filter(r => r.project_route || r.route_name)
                .map(r => ({
                    route: r.route_name || r.project_route,
                    activity: r.activity || '-'
                }));
        }

        if (!items.length) {
            if (frm.get_field('custom_activity_details')) {
                frm.get_field('custom_activity_details').$wrapper.html('');
            }
            return;
        }

        let rows = items.map((item, idx) => `
            <tr style="border-bottom: 1px solid var(--border-color, #ebeff2);">
                <td style="padding: 2px 6px; text-align: center; color: var(--text-muted); width: 25px;">${idx + 1}</td>
                <td style="padding: 2px 8px; font-weight: 500;">${frappe.utils.escape_html(item.route || '-')}</td>
                <td style="padding: 2px 8px; width: 140px;">
                    <span style="display: inline-block; font-size: 11px; padding: 1px 6px; border-radius: 3px; background: var(--bg-light-gray, #f0f4f8); border: 1px solid var(--border-color, #d1d8dd); color: var(--text-color);">
                        ${frappe.utils.escape_html(item.activity || '-')}
                    </span>
                </td>
            </tr>
        `).join('');

        let html = `
            <div style="margin: 2px 0 6px 0; max-height: 160px; overflow-y: auto; border: 1px solid var(--border-color, #d1d8dd); border-radius: 4px;">
                <table style="width: 100%; font-size: 12px; border-collapse: collapse;">
                    <thead style="background: var(--table-header-bg, #f8f9fa); position: sticky; top: 0; z-index: 1;">
                        <tr style="border-bottom: 1px solid var(--border-color, #d1d8dd);">
                            <th style="padding: 3px 6px; text-align: center; width: 25px;">#</th>
                            <th style="padding: 3px 8px; text-align: left;">Route</th>
                            <th style="padding: 3px 8px; text-align: left; width: 140px;">Activity</th>
                        </tr>
                    </thead>
                    <tbody>${rows}</tbody>
                </table>
            </div>
        `;

        if (frm.get_field('custom_activity_details')) {
            frm.get_field('custom_activity_details').$wrapper.html(html);
        }
    } catch (err) {
        console.error('Error rendering activity details:', err);
        if (frm.get_field('custom_activity_details')) {
            frm.get_field('custom_activity_details').$wrapper.html('');
        }
    }
}


function set_fleet_queries(frm) {
    frm.set_query("project_route", "custom_route_details", () => {
        const project = frm.doc.custom_booking_project;
        const customer = frm.doc.customer;

        let allow_all = false;

        // 1. Priority check: If Project exists, ONLY check the Project
        if (project) {
            frappe.call({
                method: "frappe.client.get_value",
                args: {
                    doctype: "Project",
                    filters: { name: project },
                    fieldname: "custom_allow_all_routes"
                },
                async: false,
                callback: function(r) {
                    if (r.message && r.message.custom_allow_all_routes) {
                        allow_all = true;
                    }
                }
            });
        } 
        // 2. Fallback: Only check Customer if Project is NOT given
        else if (customer) {
            frappe.call({
                method: "frappe.client.get_value",
                args: {
                    doctype: "Customer",
                    filters: { name: customer },
                    fieldname: "custom_allow_all_routes"
                },
                async: false,
                callback: function(r) {
                    if (r.message && r.message.custom_allow_all_routes) {
                        allow_all = true;
                    }
                }
            });
        }

        // If allow_all is checked on the prioritized record, show all routes
        if (allow_all) {
            return {};
        }

        // If neither project nor customer is chosen, return no routes
        if (!project && !customer) {
            return {
                filters: {
                    name: ["in", []],
                },
            };
        }

        // Standard filter query: pass project if present, otherwise pass customer
        return {
            query: "fleeto.api.project_route.waybill_route_query",
            filters: {
                project: project || "",
                customer: project ? "" : (customer || ""),
            },
        };
    });

    frm.set_query("custom_operation_template", () => {
        if (!frm.doc.custom_booking_project) {
            return { filters: { name: ["in", []] } };
        }
        return {
            query: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_project_operation_templates",
            filters: { project: frm.doc.custom_booking_project },
        };
    });
}

async function render_waybill_activity_progress(frm) {
    const booking_no = frm.doc.booking_number || frm.doc.name;
    let waybills = [];

    // 1. Fetch all linked Waybills
    if (!frm.is_new() && booking_no) {
        try {
            const response = await frappe.call({
                method: 'fleeto.api.project_booking.get_waybill_progress_details',
                args: { booking_number: booking_no }
            });
            waybills = response.message || [];
        } catch (e) {
            console.error('Error fetching Project Waybills:', e);
        }
    }

    // 2. Compute Progress Statistics
    const total = waybills.length;
    const completed = waybills.filter(wb => (wb.status || '').trim().toLowerCase() === 'delivered').length;
    const percent = total > 0 ? Math.min(100, Math.round((completed / total) * 100)) : 0;

    let barColor = "#8d99a6";
    let statusLabel = "No Waybills";

    if (total > 0 && completed >= total) {
        barColor = "#28a745";
        statusLabel = "Delivered";
    } else if (total > 0) {
        barColor = "#ffa00a";
        statusLabel = "Work In Progress";
    }

    // Status Badge Helpers
    const getBadgeStyle = (status) => {
        const st = (status || '').toLowerCase();
        if (st === 'delivered' || st === 'completed') return { bg: '#eaf7ed', color: '#28a745', border: '#c3e6cb' };
        if (['in transit', 'wip', 'work in progress', 'open', 'submitted'].includes(st)) return { bg: '#fff8e6', color: '#ffa00a', border: '#ffeeba' };
        if (['cancelled', 'rejected'].includes(st)) return { bg: '#fde8e8', color: '#e24c4c', border: '#f5c6cb' };
        return { bg: '#f0f4f8', color: '#6c757d', border: '#d1d8dd' };
    };

    const getInvoiceBadgeStyle = (invStatus) => {
        const st = (invStatus || '').toLowerCase();
        if (['invoiced', 'paid', 'billed'].includes(st)) return { bg: '#eaf7ed', color: '#28a745', border: '#c3e6cb' }; // Green
        if (['partially invoiced', 'partly invoiced', 'pending approval'].includes(st)) return { bg: '#e8f4fd', color: '#17a2b8', border: '#bee5eb' }; // Blue
        if (['unpaid', 'to invoice', 'pending'].includes(st)) return { bg: '#fff8e6', color: '#ffa00a', border: '#ffeeba' }; // Orange
        return { bg: '#f0f4f8', color: '#6c757d', border: '#d1d8dd' }; // Neutral / Not Invoiced
    };

    // 3. Build Table Rows
    const rowsHtml = waybills.map((wb, idx) => {
        const status = wb.status || (wb.docstatus === 1 ? 'Submitted' : 'Draft');
        const invStatus = wb.invoicing_status || 'Unbilled';
        
        const badge = getBadgeStyle(status);
        const invBadge = getInvoiceBadgeStyle(invStatus);

        // Format Route & Locations
        const routesHtml = wb.routes && wb.routes.length > 0
            ? wb.routes.map(r => {
                const name = r.route_name || r.route_master || '-';
                const leg = (r.loading || r.off_loading) 
                    ? `<div style="font-size: 10px; color: var(--text-muted);">${frappe.utils.escape_html(r.loading || '-')} &rarr; ${frappe.utils.escape_html(r.off_loading || '-')}</div>`
                    : '';
                return `<div><b>${frappe.utils.escape_html(name)}</b>${leg}</div>`;
            }).join('<hr style="margin: 4px 0; border: 0; border-top: 1px dashed var(--border-color, #e0e6ed);"/>')
            : '<span style="color: var(--text-muted);">-</span>';

        // Format Activity Tags
        const activitiesHtml = wb.routes && wb.routes.length > 0
            ? wb.routes.map(r => r.activity ? `
                <span style="display: inline-block; font-size: 11px; padding: 2px 6px; margin: 1px; border-radius: 3px; background: var(--bg-light-gray, #f0f4f8); border: 1px solid var(--border-color, #d1d8dd); font-weight: 500;">
                    ${frappe.utils.escape_html(r.activity)}
                </span>
            ` : '').join('')
            : '<span style="color: var(--text-muted);">-</span>';

        // Format Containers
        const containersHtml = wb.containers && wb.containers.length > 0
            ? wb.containers.map(c => {
                const label = c.type ? `${c.number} (${c.type})` : c.number;
                return `<span style="display: inline-block; font-size: 10px; margin: 1px 2px; padding: 2px 6px; border-radius: 3px; background: #eef2f7; border: 1px solid #d8e2ec; white-space: nowrap;">${frappe.utils.escape_html(label)}</span>`;
            }).join(' ')
            : '<span style="color: var(--text-muted);">-</span>';

        return `
            <tr style="border-bottom: 1px solid var(--border-color, #ebeff2);">
                <td style="padding: 8px; text-align: center; color: var(--text-muted); width: 30px;">${idx + 1}</td>
                <td style="padding: 8px;">
                    <a href="/app/project-waybill/${encodeURIComponent(wb.name)}" style="font-weight: 600; text-decoration: none;">
                        ${frappe.utils.escape_html(wb.name)}
                    </a>
                </td>
                <td style="padding: 8px; min-width: 130px;">${routesHtml}</td>
                <td style="padding: 8px;">${activitiesHtml}</td>
                <td style="padding: 8px;">${frappe.utils.escape_html(wb.driver_name || '-')}</td>
                <td style="padding: 8px;">${frappe.utils.escape_html(wb.vehicle || '-')}</td>
                <td style="padding: 8px;">${frappe.utils.escape_html(wb.transporter || '-')}</td>
                <td style="padding: 8px; text-align: center; width: 45px;">${wb.container_qty || (wb.containers ? wb.containers.length : 0)}</td>
                <td style="padding: 8px; max-width: 170px;">${containersHtml}</td>
                <td style="padding: 8px; width: 105px;">
                    <span style="display: inline-block; font-size: 11px; padding: 3px 8px; border-radius: 4px; background: ${badge.bg}; color: ${badge.color}; border: 1px solid ${badge.border}; font-weight: 600;">
                        ${frappe.utils.escape_html(status)}
                    </span>
                </td>
                <td style="padding: 8px; width: 105px;">
                    <span style="display: inline-block; font-size: 11px; padding: 3px 8px; border-radius: 4px; background: ${invBadge.bg}; color: ${invBadge.color}; border: 1px solid ${invBadge.border}; font-weight: 600;">
                        ${frappe.utils.escape_html(invStatus)}
                    </span>
                </td>
            </tr>
        `;
    }).join('');

    // 4. Render Layout
    const html = `
        <div style="margin: 8px 0; font-family: inherit;">
            <div style="display: flex; justify-content: space-between; margin-bottom: 6px; font-weight: 500; font-size: 13px;">
                <span>Total Linked Waybills: <b>${total}</b> (<b>${completed}</b> Delivered)</span>
                <span style="color: ${barColor}; font-weight: 600;">${percent}% (${statusLabel})</span>
            </div>
            <div style="background-color: #ebf0f5; border-radius: 6px; height: 10px; width: 100%; overflow: hidden; box-shadow: inset 0 1px 2px rgba(0,0,0,0.05); margin-bottom: 10px;">
                <div style="background-color: ${barColor}; width: ${percent}%; height: 100%; transition: width 0.4s ease; border-radius: 6px;"></div>
            </div>

            ${waybills.length ? `
                <div style="max-height: 320px; overflow-y: auto; overflow-x: auto; border: 1px solid var(--border-color, #d1d8dd); border-radius: 6px;">
                    <table style="width: 100%; min-width: 1050px; font-size: 12px; border-collapse: collapse;">
                        <thead style="background: var(--table-header-bg, #f8f9fa); position: sticky; top: 0; z-index: 1;">
                            <tr style="border-bottom: 1px solid var(--border-color, #d1d8dd);">
                                <th style="padding: 8px; text-align: center; width: 30px;">#</th>
                                <th style="padding: 8px; text-align: left;">Waybill ID</th>
                                <th style="padding: 8px; text-align: left;">Route</th>
                                <th style="padding: 8px; text-align: left;">Activity</th>
                                <th style="padding: 8px; text-align: left;">Driver</th>
                                <th style="padding: 8px; text-align: left;">Vehicle</th>
                                <th style="padding: 8px; text-align: left;">Transporter</th>
                                <th style="padding: 8px; text-align: center; width: 45px;">Qty</th>
                                <th style="padding: 8px; text-align: left;">Containers (Type)</th>
                                <th style="padding: 8px; text-align: left; width: 105px;">Status</th>
                                <th style="padding: 8px; text-align: left; width: 105px;">Invoicing</th>
                            </tr>
                        </thead>
                        <tbody>${rowsHtml}</tbody>
                    </table>
                </div>
            ` : `
                <div style="padding: 16px; text-align: center; color: var(--text-muted); font-size: 12px; border: 1px dashed var(--border-color, #d1d8dd); border-radius: 4px;">
                    No Project Waybills generated for this Booking.
                </div>
            `}
        </div>
    `;

    const htmlField = frm.get_field('custom_route_progress_html') || frm.get_field('custom_activity_details');
    if (htmlField) {
        htmlField.$wrapper.html(html);
    }

    // 5. Update Headline
    frm.dashboard.clear_headline();
    if (total > 0) {
        const indicatorColor = (completed >= total) ? "green" : "orange";
        frm.dashboard.set_headline(
            `<b>Waybills:</b> ${completed}/${total} delivered &bull; ${total} linked`,
            indicatorColor
        );
    }
}

function setup_cro_search_autocomplete(frm) {
    if (frm.doc.docstatus !== 0) {
        frm.page.page_actions.find('.cro-header-search-container').remove();
        return;
    }

    if (frm.fields_dict['custom_order_number']) {
        frm.toggle_display('custom_order_number', false);
    }

    frm.page.page_actions.find('.cro-header-search-container').remove();

    let header_widget = $(`
        <div class="cro-header-search-container" style="display: inline-flex; align-items: center; position: relative; margin-right: 8px;">
            <input type="text" 
                   id="cro_header_search_input" 
                   class="form-control" 
                   placeholder="Search Order / CRO / Container..." 
                   autocomplete="off"
                   style="height: 28px; width: 230px; font-size: 12px; padding: 4px 8px; border-radius: 4px;">
            <ul id="cro_header_suggestions" class="dropdown-menu shadow" 
                style="width: 520px; max-height: 320px; overflow-y: auto; overflow-x: hidden; display: none; position: absolute; top: 100%; right: 0; left: auto; z-index: 1050; margin-top: 4px; padding: 0;">
            </ul>
        </div>
    `);

    frm.page.page_actions.prepend(header_widget);

    let $input = header_widget.find('#cro_header_search_input');
    let $list = header_widget.find('#cro_header_suggestions');
    let currentFocus = -1;
    let searchTimeout = null;

    // Populates fields from source Sales Order
    function populate_cro_from_so(selectedDocName, selectedVal) {
        if (selectedVal) $input.val(selectedVal);$list.hide();

        frappe.model.with_doc('Sales Order', selectedDocName, async function() {
            let source_doc = frappe.get_doc('Sales Order', selectedDocName);

            frm.__is_populating_from_cro = true;

            try {
                await frm.set_value({
                    'custom_order_number_or_cro_number': source_doc.custom_order_number_or_cro_number,
                    'customer': source_doc.customer,
                    'custom_booking_project': source_doc.custom_booking_project || source_doc.project,
                    'custom_operation_template': source_doc.custom_operation_template,
                    'custom_operation_type': source_doc.custom_operation_type,
                    'custom_container_type': source_doc.custom_container_type,
                    'custom_container_qty': source_doc.custom_container_qty,
                    'custom_transporter': source_doc.custom_transporter,
                    'custom_remarks': source_doc.custom_remarks,
                    'custom_to_type': source_doc.custom_to_type,
                    'shipping_line': source_doc.custom_shipping_line || source_doc.shipping_line,
                    'custom_shipping_line': source_doc.custom_shipping_line || source_doc.shipping_line,
                    'custom_vessel': source_doc.custom_vessel,
                    'custom_voy': source_doc.custom_voy,
                    'custom_pol': source_doc.custom_pol,
                    'custom_plant': source_doc.custom_plant,
                    'custom_vessel_departure_date': source_doc.custom_vessel_departure_date,
                    'custom_cro_number': source_doc.custom_cro_number,
                    'custom_weight': source_doc.custom_weight,
                    'custom_material': source_doc.custom_material,
                    'custom_shipment_type': source_doc.custom_shipment_type,
                    'custom_trailer_type': source_doc.custom_trailer_type,
                    'custom_truck_qty': source_doc.custom_truck_qty,
                    'delivery_number': source_doc.custom_delivery_number,
                    'custom_delivery_number': source_doc.custom_delivery_number,
                    'shipment_number': source_doc.custom_shipment_number,
                    'custom_shipment_number': source_doc.custom_shipment_number,
                    'custom_yard': source_doc.custom_yard
                });

                if (source_doc.custom_route_details && source_doc.custom_route_details.length > 0) {
                    frm.clear_table("custom_route_details");
                    source_doc.custom_route_details.forEach(route => {
                        let row = frm.add_child("custom_route_details");
                        row.project_route = route.project_route;
                        row.route_name = route.route_name;
                        row.activity = route.activity;
                        row.loading = route.loading;
                        row.off_loading = route.off_loading;
                        row.route_type = route.route_type;
                        row.required_time = flt(route.required_time);
                        row.km = flt(route.km);
                        row.fuel_average = flt(route.fuel_average);
                        row.diesel_liters = flt(route.diesel_liters);
                        row.diesel_price = flt(route.diesel_price);
                        row.diesel_amount = flt(route.diesel_amount);
                        row.trip_amount = flt(route.trip_amount);
                    });
                    frm.refresh_field("custom_route_details");
                    if (typeof calculate_booking_route_totals === 'function') {
                        calculate_booking_route_totals(frm);
                    }
                }

                if (source_doc.items && source_doc.items.length > 0) {
                    frm.clear_table("items");
                    source_doc.items.forEach(item => {
                        let row = frm.add_child("items");
                        row.item_code = item.item_code;
                        row.item_name = item.item_name;
                        row.description = item.description;
                        row.uom = item.stock_uom;
                        row.qty = item.qty || 1;
                        row.rate = item.rate || 0;
                        row.delivery_date = frm.doc.transaction_date;
                    });
                    frm.refresh_field("items");
                }

                if (source_doc.custom_containers && source_doc.custom_containers.length > 0) {
                    frm.clear_table("custom_containers");
                    source_doc.custom_containers.forEach(c => {
                        let row = frm.add_child("custom_containers");
                        let container_val = c.container_number || c.container_no || '';
                        row.container_type = c.container_type;
                        row.container_number = container_val;
                        row.container_no = container_val;
                        row.container_seal = c.container_seal || '';
                    });
                    frm.refresh_field("custom_containers");
                }

                if (source_doc.custom_material_details && source_doc.custom_material_details.length > 0) {
                    frm.clear_table("custom_material_details");
                    source_doc.custom_material_details.forEach(c => {
                        let row = frm.add_child("custom_material_details");
                        row.material = c.material;
                        row.customer_name = c.customer_name;
                        row.qty = c.qty;
                        row.pallet_qty = c.pallet_qty;
                        row.unique_name = c.unique_name;
                    });
                    frm.refresh_field("custom_material_details");
                }

                frappe.show_alert({
                    message: __("Values populated from Sales Order {0}", [selectedDocName]),
                    indicator: "green"
                });
            } finally {
                frm.__is_populating_from_cro = false;
            }
        });
    }

    function renderList(records, query = '') {
        $list.empty();
        currentFocus = -1;
        let q = (query || '').toLowerCase().trim();

        if (!records || !records.length) {
            $list.append('<li class="p-3 text-muted text-center" style="font-size: 12px;">No matching Order/CRO/Container records</li>');
        } else {
            records.forEach(r => {
                const containers = r.container_numbers ? r.container_numbers.split(', ').map(c => c.trim()) : [];
                let orderNumber = r.custom_order_number_or_cro_number || '-';
                let croNumber = r.custom_cro_number || '-';
                let displayVal = r.custom_order_number_or_cro_number || r.custom_cro_number || r.name;
                let custTag = r.customer ? `<span class="text-muted small" style="white-space: nowrap; margin-left: 8px;">(${frappe.utils.escape_html(r.customer)})</span>` : '';

                let opBadge = r.custom_operation_type 
                    ? `<span class="badge" style="font-size: 10px; font-weight: 600; background-color: #ebf5fa; color: #17548d; border: 1px solid rgba(23,84,141,0.15); margin-right: 6px; padding: 2px 5px; border-radius: 3px; white-space: nowrap;">${frappe.utils.escape_html(r.custom_operation_type)}</span>` 
                    : '';

                let container_tags = '';
                if (containers.length) {
                    let matched = q.length >= 2 
                        ? containers.filter(c => c.toLowerCase().includes(q))
                        : [];

                    if (matched.length) {
                        let displayed_matches = matched.slice(0, 5).join(', ') + (matched.length > 5 ? ` +${matched.length - 5} more` : '');
                        container_tags = `<div class="text-muted mt-1 text-truncate" style="font-size: 11px;">Matched: <span style="color: #0070e0; font-weight: 600;">${frappe.utils.escape_html(displayed_matches)}</span></div>`;
                    } else {
                        let displayed_all = containers.slice(0, 3).join(', ') + (containers.length > 3 ? ` +${containers.length - 3} more` : '');
                        container_tags = `<div class="text-muted mt-1 text-truncate" style="font-size: 10.5px; opacity: 0.85;">Containers: ${frappe.utils.escape_html(displayed_all)}</div>`;
                    }
                }

                $list.append(`
                    <li style="border-bottom: 1px solid #f0f0f0;">
                        <div class="dropdown-item py-2 px-3 d-flex align-items-center justify-content-between cro-search-row" 
                             data-val="${frappe.utils.escape_html(displayVal)}" 
                             data-name="${frappe.utils.escape_html(r.name)}" 
                             style="cursor: pointer; width: 100%;">
                            <div style="flex: 1 1 auto; min-width: 0; padding-right: 12px;">
                                <div style="display: flex; justify-content: space-between; align-items: center; width: 100%;">
                                    <div class="text-truncate" style="font-size: 12px; flex: 1 1 auto; min-width: 0;">
                                        ${opBadge}
                                        <strong>Order:</strong> ${frappe.utils.escape_html(orderNumber)} | <strong>CRO:</strong> ${frappe.utils.escape_html(croNumber)}
                                    </div>
                                    ${custTag}
                                </div>
                                ${container_tags}
                            </div>
                            <button class="btn btn-xs btn-default btn-view-cro-modal flex-shrink-0" 
                                    data-name="${frappe.utils.escape_html(r.name)}" 
                                    title="View details popup"
                                    style="padding: 2px 8px; font-size: 11px; white-space: nowrap;">
                                <i class="fa fa-eye"></i> View
                            </button>
                        </div>
                    </li>
                `);
            });
        }
        $list.show();
    }

    function fetchAndRender(query = '') {
        frappe.call({
            method: "fleeto.api.project_booking.search_sales_orders_for_cro",
            args: {
                search_text: query,
                exclude_name: frm.doc.name || null
            },
            callback: function(res) {
                renderList(res.message || [], query);
            }
        });
    }

    function setActiveItem(items) {
        items.removeClass('active');
        if (currentFocus >= 0 && currentFocus < items.length) {
            let activeItem = $(items[currentFocus]);
            activeItem.addClass('active');

            let container = $list[0];
            let elem = activeItem[0];
            let offsetTop = elem.offsetTop;
            let elemHeight = elem.offsetHeight;
            let containerHeight = container.clientHeight;

            if (offsetTop < container.scrollTop) {
                container.scrollTop = offsetTop;
            } else if (offsetTop + elemHeight > container.scrollTop + containerHeight) {
                container.scrollTop = offsetTop + elemHeight - containerHeight;
            }
        }
    }

    $input.off('click input keydown')
        .on('click', function() {
            fetchAndRender($(this).val().trim());
        })
        .on('input', function() {
            clearTimeout(searchTimeout);
            let val = $(this).val().trim();
            if (val.length > 0) {
                searchTimeout = setTimeout(() => {
                    fetchAndRender(val);
                }, 250);
            } else {
                $list.hide();
            }
        })
        .on('keydown', function(e) {
            let items = $list.find('.cro-search-row');

            if ($list.is(':visible') && items.length > 0) {
                if (e.key === 'ArrowDown' || e.keyCode === 40) {
                    e.preventDefault();
                    currentFocus++;
                    if (currentFocus >= items.length) currentFocus = 0;
                    setActiveItem(items);
                    return;
                } else if (e.key === 'ArrowUp' || e.keyCode === 38) {
                    e.preventDefault();
                    currentFocus--;
                    if (currentFocus < 0) currentFocus = items.length - 1;
                    setActiveItem(items);
                    return;
                } else if (e.key === 'Enter' || e.keyCode === 13) {
                    if (currentFocus > -1 && items[currentFocus]) {
                        e.preventDefault();
                        $(items[currentFocus]).trigger('click');
                        return;
                    }
                }
            }

            if (e.key === 'Tab' || e.keyCode === 9 || e.key === 'Escape' || e.keyCode === 27) {
                $list.hide();
            }
        });

    $list.off('mouseenter', '.cro-search-row').on('mouseenter', '.cro-search-row', function() {
        let items = $list.find('.cro-search-row');
        items.removeClass('active');
        currentFocus = items.index(this);
        $(this).addClass('active');
    });

    $list.off('click', '.btn-view-cro-modal').on('click', '.btn-view-cro-modal', function(e) {
        e.preventDefault();
        e.stopPropagation();
        let doc_name = $(this).data('name');$list.hide();
        show_so_details_modal(frm, doc_name, function(selected_so, selected_cro) {
            populate_cro_from_so(selected_so, selected_cro);
        });
    });

    $list.off('click', '.cro-search-row').on('click', '.cro-search-row', function(e) {
        e.preventDefault();
        let selectedVal = $(this).data('val');
        let selectedDocName = $(this).data('name');
        populate_cro_from_so(selectedDocName, selectedVal);
    });

    $(document).off('click.cro_header_search').on('click.cro_header_search', function(e) {
        if (!$(e.target).closest(header_widget).length) {$list.hide();
        }
    });
}

// function populate_containers(frm) {
//     if (frm.__is_populating_from_cro) return;

//     const type = frm.doc.custom_container_type || '';
//     const qty = cint(frm.doc.custom_container_qty);
//     const table_field = "custom_containers";
//     let rows = frm.doc[table_field] || [];

//     // 1. Shrink: Remove excess rows using Frappe's clear/splice methods
//     while (rows.length > qty) {
//         let last_row = rows[rows.length - 1];
//         frappe.model.clear_doc(last_row.doctype, last_row.name);
//         rows.pop();
//     }

//     // 2. Expand: Add missing rows
//     while (rows.length < qty) {
//         let row = frm.add_child(table_field);
//         row.container_type = type;
//     }

//     // 3. Sync type across all rows when container_type changes
//     (frm.doc[table_field] || []).forEach(row => {
//         frappe.model.set_value(row.doctype, row.name, "container_type", type);
//     });

//     frm.refresh_field(table_field);
// }

function populate_containers(frm) {
    if (frm.__is_populating_from_cro) return;

    const qty = cint(frm.doc.custom_container_qty);
    const table_field = "custom_containers";
    let rows = frm.doc[table_field] || [];
    const before = rows.length;

    // Shrink: remove blank rows first, then from the end
    while (rows.length > qty) {
        let idx = rows.map(r => !r.container_type).lastIndexOf(true);
        if (idx === -1) idx = rows.length - 1;
        frappe.model.clear_doc(rows[idx].doctype, rows[idx].name);
        rows.splice(idx, 1);
    }

    // Expand: blank rows
    while (rows.length < qty) {
        let row = frm.add_child(table_field);
        row.container_type = '';
    }

    frm.refresh_field(table_field);
    // update_type_summary(frm);

    // New rows added: ask which type they get
    if (qty > before) {
        open_assign_dialog(frm, frm.doc.custom_container_type);
    }
}

function open_assign_dialog(frm, preset_type) {
    const rows = frm.doc.custom_containers || [];
    if (!rows.length || frm.__is_populating_from_cro) return;

    const unassigned = rows.filter(r => !r.container_type);
    const type_df = frm.fields_dict.custom_container_type.df;

    const d = new frappe.ui.Dialog({
        title: __('Assign Container Type'),
        fields: [
            {
                fieldtype: 'HTML',
                options: `<div class="text-muted" style="margin-bottom:10px">
                    ${__('Total rows')}: <b>${rows.length}</b> &nbsp;|&nbsp;
                    ${__('Not yet assigned')}: <b>${unassigned.length}</b></div>`
            },
            {
                fieldname: 'container_type',
                fieldtype: type_df.fieldtype,
                options: type_df.options,
                label: __('Container Type'),
                default: preset_type,
                reqd: 1
            },
            {
                fieldname: 'apply_to',
                fieldtype: 'Select',
                label: __('Apply To'),
                options: 'Specific Number of Rows\nAll Rows',
                default: 'Specific Number of Rows'
            },
            {
                fieldname: 'row_count',
                fieldtype: 'Int',
                label: __('Number of Rows'),
                default: unassigned.length || 1,
                depends_on: "eval:doc.apply_to=='Specific Number of Rows'",
                mandatory_depends_on: "eval:doc.apply_to=='Specific Number of Rows'"
            },
            {
                fieldname: 'only_unassigned',
                fieldtype: 'Check',
                label: __('Use only rows without a type'),
                default: unassigned.length ? 1 : 0,
                depends_on: "eval:doc.apply_to=='Specific Number of Rows'"
            }
        ],
        primary_action_label: __('Apply'),
        primary_action(values) {
            let targets;
            if (values.apply_to === 'All Rows') {
                targets = rows;
            } else {
                const pool = values.only_unassigned ? unassigned : rows;
                const n = cint(values.row_count);
                if (n < 1 || n > pool.length) {
                    frappe.msgprint(__('Enter a number between 1 and {0}', [pool.length]));
                    return;
                }
                targets = pool.slice(0, n);
            }

            targets.forEach(r => { r.container_type = values.container_type; });

            frm.doc.custom_container_type = values.container_type;
            frm.refresh_field('custom_container_type');
            frm.dirty();
            frm.refresh_field('custom_containers');
            // update_type_summary(frm);
            d.hide();
        }
    });
    d.show();
}

// function update_type_summary(frm) {
//     const counts = {};
//     (frm.doc.custom_containers || []).forEach(r => {
//         const t = r.container_type || 'Not set';
//         counts[t] = (counts[t] || 0) + 1;
//     });
//     const summary = Object.entries(counts).map(([t, c]) => `${c} x ${t}`).join(', ');
//     frm.set_df_property('custom_container_type', 'description', summary);
// }

// function apply_project_field_visibility(frm) {
//     reset_sales_order_fields(frm);

//     if (!frm.doc.custom_booking_project) return;

//     frappe.db.get_doc('Project', frm.doc.custom_booking_project).then(project_doc => {
//         const rows = project_doc.custom_hidden_sales_order_fields || [];
//         if (rows.length === 0) return;

//         rows.forEach(row => {
//             const target_field = row.field;
//             if (frm.fields_dict[target_field]) {
//                 frm.set_df_property(target_field, 'hidden', 1);
//             }
//         });
//     });
// }

// function reset_sales_order_fields(frm) {
//     const meta = frappe.get_meta('Sales Order');
//     meta.fields.forEach(df => {
//         if (!df.hidden) {
//             frm.set_df_property(df.fieldname, 'hidden', 0);
//         }
//     });
// }

function apply_project_field_visibility(frm) {
    reset_sales_order_fields(frm);

    if (!frm.doc.custom_booking_project) return;

    frappe.db.get_doc('Project', frm.doc.custom_booking_project).then(project_doc => {
        // 1. Handle Hidden Fields (Child Table)
        const hidden_rows = project_doc.custom_hidden_sales_order_fields || [];
        hidden_rows.forEach(row => {
            const target_field = row.field;
            if (frm.fields_dict[target_field]) {
                frm.set_df_property(target_field, 'hidden', 1);
            }
        });

        // 2. Handle Mandatory Sales Order Fields (MultiSelect)
        const mandatory_so_fields = parse_multiselect_fields(project_doc.custom_mandatory_sales_order_fields);
        mandatory_so_fields.forEach(fieldname => {
            if (frm.fields_dict[fieldname]) {
                frm.set_df_property(fieldname, 'reqd', 1);
            }
        });

        // 3. Handle Mandatory Waybill Fields (if on the same form or child table)
        // If Waybill fields exist directly on this Sales Order:
        const mandatory_waybill_fields = parse_multiselect_fields(project_doc.custom_mandatory_waybill_fields);
        mandatory_waybill_fields.forEach(fieldname => {
            if (frm.fields_dict[fieldname]) {
                frm.set_df_property(fieldname, 'reqd', 1);
            }
        });
    });
}

function reset_sales_order_fields(frm) {
    const meta = frappe.get_meta('Sales Order');
    meta.fields.forEach(df => {
        // Reset hidden to standard meta state
        if (!df.hidden) {
            frm.set_df_property(df.fieldname, 'hidden', 0);
        }
        // Reset mandatory state to standard meta state
        frm.set_df_property(df.fieldname, 'reqd', df.reqd || 0);
    });
}

/**
 * Helper to normalize standard MultiSelect (comma-separated string) 
 * or Table MultiSelect (array of rows) into an array of fieldnames.
 */
function parse_multiselect_fields(value) {
    if (!value) return [];

    // Case 1: Standard MultiSelect field (comma-delimited string)
    if (typeof value === 'string') {
        return value.split(',').map(f => f.trim()).filter(Boolean);
    }

    // Case 2: Table MultiSelect (Array of rows)
    if (Array.isArray(value)) {
        return value.map(row => row.field || row.value || row.fieldname).filter(Boolean);
    }

    return [];
}

function setup_unlock_button(frm) {
    if (frm.doc.docstatus !== 1) return;

    frm.add_custom_button(__('Update and Lock Tables'), () => {
        frappe.confirm(__('Lock existing rows and allow adding new rows?'), () => {
            frappe.call({
                method: 'fleeto.api.project_booking.flag_submitted_child_records',
                args: {
                    docname: frm.doc.name,
                    doctype: frm.doc.doctype
                },
                freeze: true,
                freeze_message: __('Locking existing records...'),
                callback: function (r) {
                    if (r.message) {
                        frm.custom_tables_unlocked = true;
                        frm.reload_doc().then(() => {
                            apply_grid_controls(frm);
                            frappe.show_alert({
                                message: __('Existing rows locked. Adding new rows enabled.'),
                                indicator: 'green'
                            });
                        });
                    }
                }
            });
        });
    }, __('Actions'));

    frm.add_custom_button(__('Unlock Tables'), () => {
        frappe.confirm(__('Are you sure you want to unlock all existing rows?'), () => {
            frappe.call({
                method: 'fleeto.api.project_booking.unflag_submitted_child_records',
                args: {
                    docname: frm.doc.name,
                    doctype: frm.doc.doctype
                },
                freeze: true,
                freeze_message: __('Unlocking records...'),
                callback: function (r) {
                    if (r.message) {
                        const tables = ['custom_containers', 'custom_route_details','custom_material_details'];
                        frm.custom_tables_unlocked = true;

                        tables.forEach((fieldname) => {
                            (frm.doc[fieldname] || []).forEach((row) => {
                                row.is_submitted_record = 0;
                            });
                        });

                        apply_grid_controls(frm);

                        frappe.show_alert({
                            message: __('Child rows unlocked successfully.'),
                            indicator: 'green'
                        });
                    }
                }
            });
        });
    }, __('Actions'));
}

function apply_grid_controls(frm) {
    const tables = ['custom_containers', 'custom_route_details','custom_material_details'];

    tables.forEach((fieldname) => {
        const field = frm.get_field(fieldname);
        if (!field || !field.grid) return;

        const grid = field.grid;

        // Allow appending new rows while preserving general interaction
        grid.cannot_add_rows = false;
        grid.cannot_delete_rows = false;
        grid.static_rows = false;

        // Ensure "Add Row" button is visible
        grid.wrapper.find('.grid-add-row').removeClass('hidden').show();

        // 1. Lock individual rows in the inline grid view
        (grid.grid_rows || []).forEach((grid_row) => {
            const is_locked = Boolean(grid_row.doc.is_submitted_record);

            (grid.docfields || []).forEach((df) => {
                if (df.fieldname !== 'is_submitted_record') {
                    grid_row.toggle_editable(df.fieldname, !is_locked);
                }
            });

            // Prevent selecting/deleting locked rows via checkbox
            if (is_locked && grid_row.wrapper) {
                grid_row.wrapper.find('.grid-row-check input').prop('disabled', true);
            }

            // 2. Lock fields inside the modal form if it is already open
            if (grid_row.grid_form && grid_row.grid_form.set_df_property) {
                (grid.docfields || []).forEach((df) => {
                    if (df.fieldname !== 'is_submitted_record') {
                        grid_row.grid_form.set_df_property(df.fieldname, 'read_only', is_locked ? 1 : 0);
                    }
                });
            }
        });

        // 3. Hook into child row modal opens so newly expanded rows lock correctly
        if (!grid._row_open_hooked) {
            grid._row_open_hooked = true;
            grid.wrapper.on('click', '.grid-row-open', function () {
                const docname = $(this).closest('.grid-row').attr('data-name');
                const row = grid.get_row(docname);
                if (!row || !row.grid_form) return;

                const is_locked = Boolean(row.doc.is_submitted_record);
                (grid.docfields || []).forEach((df) => {
                    if (df.fieldname !== 'is_submitted_record') {
                        row.grid_form.set_df_property(df.fieldname, 'read_only', is_locked ? 1 : 0);
                    }
                });
                row.grid_form.refresh();
            });
        }

        grid.refresh();
    });
}

function lock_submitted_child_rows(frm, table_fieldname) {
    const grid = frm.fields_dict[table_fieldname]?.grid;
    if (!grid) return;

    function enforce_lock() {
        grid.grid_rows.forEach(row => {
            if (row.doc && cint(row.doc.is_submitted_record)) {
                // 1. Permanently override the row's select method
                row.select = function() {
                    this.wrapper.removeClass('grid-row-selected');
                    this.row.find('.grid-row-check').prop('checked', false);
                    return false;
                };

                // 2. Uncheck and disable the UI element
                const $check = row.row.find('.grid-row-check');
                $check.prop('checked', false);
                $check.prop('disabled', true);
                $check.css({
                    'pointer-events': 'none',
                    'opacity': '0.3',
                    'cursor': 'not-allowed'
                });
                row.wrapper.removeClass('grid-row-selected');
            }
        });

        // 3. Keep Delete button hidden if no editable rows are selected
        const valid_checked = grid.wrapper.find('.grid-row-check:checked:not(:disabled)').length;
        if (valid_checked === 0) {
            grid.wrapper.find('.grid-delete-row').hide();
        }
    }

    // Intercept the Header "Select All" checkbox
    grid.wrapper.off('change.lock_header').on('change.lock_header', '.grid-header .grid-row-check', function() {
        setTimeout(enforce_lock, 0);
    });

    // Run whenever the grid re-renders rows
    const original_refresh = grid.refresh.bind(grid);
    grid.refresh = function() {
        original_refresh();
        enforce_lock();
    };

    enforce_lock();
}


async function generate_material_rows(frm) {
    const truck_qty = flt(frm.doc.custom_truck_qty);
    const total_weight = flt(frm.doc.custom_weight);
    const material = frm.doc.custom_material;
    const customer_name = frm.doc.custom_material_customer_name;
    const pallet_qty = frm.doc.custom_pallet_qty;

    // Run only when valid positive truck qty is provided
    if (truck_qty <= 0) return;

    // Check the setting: only distribute weight into qty when enabled
    const distribute_weight = cint(
        await frappe.db.get_single_value('Fleeto Settings', 'material_weight_qty_distribution')
    );

    // Clear existing rows to avoid duplicate appending
    frm.clear_table('custom_material_details');

    const split_weight = distribute_weight && total_weight ? (total_weight / truck_qty) : 0;

    for (let i = 0; i < truck_qty; i++) {
        let row = frm.add_child('custom_material_details');
        row.material = material;
        row.pallet_qty = pallet_qty;
        if (distribute_weight) {
            row.qty = flt(split_weight, 2); // rounded to 2 decimal places
        }
        if (customer_name) {
            row.customer_name = customer_name;
        }
    }

    frm.refresh_field('custom_material_details');
}



function execute_round_trip_conversion(frm, cdt, cdn, row) {
    frappe.call({
        method: "fleeto.api.project_booking.get_or_create_reverse_route",
        args: {
            project_name: frm.doc.custom_booking_project || frm.doc.project,
            row_data: row
        },
        freeze: true,
        freeze_message: __("Setting up return route..."),
        callback: function(r) {
            if (!r.exc && r.message && r.message.status === "success") {
                const row_payload = r.message.row;
                const table_field = row.parentfield || "custom_route_details";

                // 1. Reset current row from RoundTrip -> OneWay
                row._is_updating_type = true;
                frappe.model.set_value(cdt, cdn, "route_type", "OneWay");

                // 2. Backfill metrics if original row was missing them
                if (!row.km && row_payload.km) {
                    frappe.model.set_value(cdt, cdn, "km", row_payload.km);
                    frappe.model.set_value(cdt, cdn, "fuel_average", row_payload.fuel_average);
                    frappe.model.set_value(cdt, cdn, "diesel_liters", row_payload.diesel_liters);
                    frappe.model.set_value(cdt, cdn, "diesel_price", row_payload.diesel_price);
                    frappe.model.set_value(cdt, cdn, "diesel_amount", row_payload.diesel_amount);
                    frappe.model.set_value(cdt, cdn, "trip_amount", row_payload.trip_amount);
                    frappe.model.set_value(cdt, cdn, "required_time", row_payload.required_time);
                }

                // 3. Append the return leg directly into custom_route_details
                frm.add_child(table_field, row_payload);

                // 4. Refresh grid and mark document dirty
                frm.refresh_field(table_field);
                frm.dirty();

                // 5. Navigate to the last page so the new row is visible
                const grid = frm.fields_dict[table_field]?.grid;
                if (grid && grid.grid_pagination) {
                    grid.grid_pagination.go_to_last_page_to_show_new_row();
                }

                frappe.show_alert({
                    message: __("Added return leg: <b>{0}</b>", [row_payload.project_route]),
                    indicator: "green"
                }, 4);
            } else {
                // If call failed, revert back to OneWay
                row._is_updating_type = true;
                frappe.model.set_value(cdt, cdn, "route_type", "OneWay");
            }
        }
    });
}

function pwb_get_route_key(r) {
    return [
        String(r.route_master || r.project_route || '').trim().toUpperCase(),
        String(r.activity || '').trim().toUpperCase(),
        String(r.loading || '').trim().toUpperCase(),
        String(r.off_loading || '').trim().toUpperCase()
    ].join('::');
}

function pwb_get_container_key(c) {
    return String(c.container_number || c.container_no || '').trim().toUpperCase();
}

function pwb_get_material_key(m) {
    let u_name = String(m.unique_name || '').trim();
    if (u_name) return u_name;
    let mat = String(m.material || '').trim().toUpperCase();
    let cust = String(m.customer_name || '').trim().toUpperCase();
    return `${mat}::${cust}`;
}

async function pwb_get_completed_pairs_for_booking(booking_number) {
    let container_pairs = new Map();
    let material_pairs = new Map();
    if (!booking_number) return { container_pairs, material_pairs };

    let waybills = await frappe.db.get_list('Project Waybill', {
        filters: { booking_number: booking_number, docstatus: ['!=', 2] },
        fields: ['name']
    });

    for (let wb of waybills) {
        let doc = await frappe.db.get_doc('Project Waybill', wb.name);
        let c_list = (doc.containers || []).map(c => pwb_get_container_key(c)).filter(Boolean);
        let m_list = (doc.material_details || []).map(m => pwb_get_material_key(m)).filter(m => m !== '::' && m !== '');

        (doc.route_details || []).forEach(r => {
            let r_key = pwb_get_route_key(r);
            if (!r_key) return;

            if (c_list.length > 0) {
                c_list.forEach(c_no => container_pairs.set(`${r_key}||${c_no}`, wb.name));
            } else {
                container_pairs.set(`${r_key}||__NO_CONTAINER__`, wb.name);
            }

            if (m_list.length > 0) {
                m_list.forEach(m_key => material_pairs.set(`${r_key}||${m_key}`, wb.name));
            }
        });
    }

    return { container_pairs, material_pairs };
}

async function pwb_check_master_flags(project, customer) {
    let allow_all_routes = false;
    let allow_all_driver_vehicle = false;

    if (project) {
        let r = await frappe.db.get_value('Project', project, ['custom_allow_all_routes', 'custom_allow_all_driver_and_vehicle']);
        if (r && r.message) {
            allow_all_routes = Boolean(r.message.custom_allow_all_routes);
            allow_all_driver_vehicle = Boolean(r.message.custom_allow_all_driver_and_vehicle);
        }
    } else if (customer) {
        let r = await frappe.db.get_value('Customer', customer, ['custom_allow_all_routes', 'custom_allow_all_driver_and_vehicle']);
        if (r && r.message) {
            allow_all_routes = Boolean(r.message.custom_allow_all_routes);
            allow_all_driver_vehicle = Boolean(r.message.custom_allow_all_driver_and_vehicle);
        }
    }

    return { allow_all_routes, allow_all_driver_vehicle };
}

function pwb_container_numbers_from_rows(rows) {
    const out = [];
    const seen = {};
    (rows || []).forEach((c) => {
        const number = String(c.container_no || c.container_number || "").trim();
        const key = number.toUpperCase();
        if (!number || seen[key]) return;
        seen[key] = true;
        out.push(number);
    });
    return out;
}

function pwb_ensure_open_chargeables_for_containers(project, containers, done) {
    const numbers = pwb_container_numbers_from_rows(
        (containers || []).map((c) =>
            typeof c === "string" ? { container_number: c } : c,
        ),
    );
    if (!project || !numbers.length) {
        done();
        return;
    }
    frappe.call({
        method: "fleeto.api.monthly_chargeable.check_containers_have_open_chargeable",
        args: { project, containers: numbers },
        callback(res) {
            const out = res.message || {};
            const missing = out.missing || [];
            if (!out.required || !missing.length) {
                done();
                return;
            }
            frappe.msgprint({
                title: __("Chargeable Required"),
                indicator: "orange",
                message: __(
                    "Create an open Chargeable Project Waybill first for: {0}. Use Create → Chargeable Waybill on this booking.",
                    [frappe.utils.escape_html(missing.join(", "))],
                ),
            });
        },
    });
}

// ==========================================
// Mode 1: Direct / Quick Convert
// ==========================================
function execute_direct_creation(frm) {
    frappe.db.get_doc(frm.doctype, frm.doc.name).then(fresh_doc => {
        const raw_route_rows = fresh_doc.custom_route_details || [];
        const route_rows = raw_route_rows.filter(r => !cint(r.is_waybill || r.custom_is_waybill));

        if (raw_route_rows.length > 0 && route_rows.length === 0) {
            frappe.msgprint({
                title: __('Cannot Create Waybill'),
                indicator: 'orange',
                message: __('All route details in this document have already been converted to Waybills.')
            });
            return;
        }

        const raw_container_rows = fresh_doc.custom_containers || [];
        const pending_containers = raw_container_rows.filter(c => !cint(c.is_waybill || c.custom_is_waybill));
        const project_name = fresh_doc.custom_booking_project || fresh_doc.project || "";

        pwb_ensure_open_chargeables_for_containers(project_name, pending_containers, () => {
        frappe.model.with_doctype('Project Waybill', function () {
            let waybill = frappe.model.get_new_doc('Project Waybill');

            // Map Parent Fields
            waybill.customer = fresh_doc.customer;
            waybill.company = fresh_doc.company;
            waybill.project = fresh_doc.custom_booking_project || fresh_doc.project || "";
            waybill.customer_po = fresh_doc.custom_order_number_or_cro_number || fresh_doc.po_no || "";
            waybill.posting_date = fresh_doc.transaction_date || frappe.datetime.now_date();
            waybill.booking_number = fresh_doc.name;
            waybill.operation_type = fresh_doc.custom_operation_type ? fresh_doc.custom_operation_type.toUpperCase() : null;
            waybill.remarks = fresh_doc.custom_remarks;
            waybill.to_type = fresh_doc.custom_to_type;
            waybill.shipping_line = fresh_doc.custom_shipping_line;
            waybill.vessel = fresh_doc.custom_vessel;
            waybill.voy = fresh_doc.custom_voy;
            waybill.pol = fresh_doc.custom_pol;
            waybill.plant = fresh_doc.custom_plant;
            waybill.vessel_departure_date = fresh_doc.custom_vessel_departure_date;
            waybill.cro_number = fresh_doc.custom_cro_number;
            waybill.weight = fresh_doc.custom_weight;
            waybill.material = fresh_doc.custom_material;
            waybill.shipment_type = fresh_doc.custom_shipment_type;
            waybill.trailer_type = fresh_doc.custom_trailer_type;
            waybill.truck_qty = fresh_doc.custom_truck_qty;
            waybill.delivery_number = fresh_doc.custom_delivery_number;
            waybill.shipment_number = fresh_doc.custom_shipment_number;

            // Map Routes
            waybill.route_details = [];
            let calc_km = 0, calc_diesel = 0, calc_trip_amount = 0;

            if (route_rows.length > 0) {
                waybill.loading_location = route_rows[0].loading || "";
                waybill.delivery_location = route_rows[route_rows.length - 1].off_loading || "";

                route_rows.forEach(r => {
                    let child = frappe.model.add_child(waybill, 'Route Details', 'route_details');
                    child.route_master = r.project_route || r.route_master;
                    child.route_name = r.route_name || "";
                    child.activity = r.activity || "";
                    child.loading = r.loading || "";
                    child.off_loading = r.off_loading || "";
                    child.route_type = r.route_type || "";
                    child.required_time = flt(r.required_time);
                    child.km = flt(r.km);
                    child.fuel_average = flt(r.fuel_average);
                    child.diesel_liters = flt(r.diesel_liters);
                    child.diesel_price = flt(r.diesel_price);
                    child.diesel_amount = flt(r.diesel_amount);
                    child.trip_amount = flt(r.trip_amount);
                    child.shipment_number = r.shipment_number || "";

                    calc_km += flt(r.km);
                    calc_diesel += flt(r.diesel_amount);
                    calc_trip_amount += flt(r.trip_amount);
                });
            }

            waybill.total_trip_km = calc_km;
            waybill.total_diesel_cost = calc_diesel;
            waybill.total_trip_amount = calc_trip_amount;
            waybill.legs = route_rows.length;

            // Map Containers
            const raw_container_rows = fresh_doc.custom_containers || [];
            const container_rows = raw_container_rows.filter(c => !cint(c.is_waybill || c.custom_is_waybill));
            waybill.containers = [];
            container_rows.forEach(c => {
                let child = frappe.model.add_child(waybill, 'Waybill Container', 'containers');
                child.container_number = c.container_no || c.container_number || "";
                child.container_type = c.container_type || "20DC";
                child.container_weight = cint(c.container_weight || 1000);
                child.container_seal = c.container_seal || '';
            });
            waybill.container_qty = container_rows.length;

            // Map Materials
            const raw_material_rows = fresh_doc.custom_material_details || [];
            const material_rows = raw_material_rows.filter(m => !cint(m.is_waybill || m.custom_is_waybill));
            waybill.material_details = [];
            material_rows.forEach(m => {
                let child = frappe.model.add_child(waybill, 'Waybill Material Details', 'material_details');
                child.material = m.material || "";
                child.customer_name = m.customer_name || "";
                child.qty = m.qty || "";
                child.pallet_qty = m.pallet_qty || "";
                child.unique_name = m.unique_name || m.name || "";
            });

            // Map Operations Table
            if (fresh_doc.custom_operation_template) {
                let op = frappe.model.add_child(waybill, 'Operations Table', 'operations');
                op.operation_template = fresh_doc.custom_operation_template || "";
            }

            frappe.set_route('Form', 'Project Waybill', waybill.name);
        });
        });
    });
}

// ==========================================
// Mode 2: Custom Selection / Dialog Mode
// ==========================================
function execute_dialog_creation(frm) {
    frappe.db.get_doc(frm.doctype, frm.doc.name).then(async (fresh_doc) => {
        const raw_routes = fresh_doc.custom_route_details || [];
        let routes = raw_routes.filter(r => !cint(r.is_waybill || r.custom_is_waybill));

        if (raw_routes.length > 0 && routes.length === 0) {
            frappe.msgprint({
                title: __('Cannot Create Waybill'),
                indicator: 'orange',
                message: __('All route details in this document have already been converted to Waybills.')
            });
            return;
        }

        const raw_containers = fresh_doc.custom_containers || [];
        let containers = raw_containers.filter(c => !cint(c.is_waybill || c.custom_is_waybill));

        const raw_materials = fresh_doc.custom_material_details || [];
        let materials = raw_materials.filter(m => !cint(m.is_waybill || m.custom_is_waybill));

        const mode = containers.length > 0 ? 'container' : (materials.length > 0 ? 'material' : 'route_only');

        const { container_pairs, material_pairs } = await pwb_get_completed_pairs_for_booking(fresh_doc.name);
        const flags = await pwb_check_master_flags(fresh_doc.custom_booking_project || fresh_doc.project, fresh_doc.customer);

        const is_material_mode = (mode === 'material');
        const secondary_title = is_material_mode ? __('Materials') : __('Containers');
        const has_secondary = is_material_mode ? materials.length > 0 : containers.length > 0;
        const project_name = fresh_doc.custom_booking_project || fresh_doc.project || fresh_doc.customer || '-';

        const html_content = `
            <style>
                .pwb-modal-wrapper {
                    font-size: 13px;
                }
                .pwb-header-meta {
                    background: var(--fg-color, #f8fafc);
                    border: 1px solid var(--border-color, #e2e8f0);
                    border-radius: 8px;
                    padding: 10px 16px;
                    display: flex;
                    align-items: center;
                    justify-content: space-between;
                    margin-bottom: 16px;
                }
                .pwb-header-meta .meta-item {
                    display: flex;
                    align-items: center;
                    gap: 8px;
                }
                .pwb-header-meta .meta-label {
                    font-size: 11px;
                    text-transform: uppercase;
                    color: var(--text-muted, #64748b);
                    font-weight: 600;
                    letter-spacing: 0.5px;
                }
                .pwb-header-meta .meta-value {
                    font-size: 13px;
                    font-weight: 600;
                    color: var(--text-color, #1e293b);
                }
                .pwb-section-card {
                    background: var(--card-bg, #ffffff);
                    border: 1px solid var(--border-color, #e2e8f0);
                    border-radius: 8px;
                    padding: 16px;
                    margin-bottom: 16px;
                    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.03);
                }
                .pwb-section-card-title {
                    font-size: 13px;
                    font-weight: 700;
                    color: var(--text-color, #0f172a);
                    display: flex;
                    align-items: center;
                    gap: 8px;
                    margin-bottom: 14px;
                    padding-bottom: 8px;
                    border-bottom: 1px solid var(--border-color, #f1f5f9);
                }
                .pwb-table-box {
                    border: 1px solid var(--border-color, #e2e8f0);
                    border-radius: 8px;
                    overflow: hidden;
                    background: var(--card-bg, #ffffff);
                }
                .pwb-table-box table {
                    margin-bottom: 0 !important;
                    font-size: 12px;
                }
                .pwb-table-box thead th {
                    background: var(--fg-color, #f8fafc) !important;
                    color: var(--text-muted, #475569) !important;
                    font-weight: 600;
                    border-bottom: 1px solid var(--border-color, #e2e8f0) !important;
                    text-transform: uppercase;
                    font-size: 11px;
                    letter-spacing: 0.3px;
                    padding: 9px 10px !important;
                }
                .pwb-table-box tbody td {
                    padding: 8px 10px !important;
                    vertical-align: middle !important;
                    border-top: 1px solid var(--border-color, #f1f5f9) !important;
                    transition: background 0.15s ease;
                }
                .pwb-table-box tbody tr:hover td {
                    background: var(--control-bg, #f8fafc) !important;
                }
                .pwb-table-box tbody tr.row-selected td {
                    background: #f0f7ff !important;
                }
                .pwb-badge {
                    display: inline-block;
                    padding: 2px 8px;
                    border-radius: 12px;
                    font-size: 11px;
                    font-weight: 500;
                    background: #e2e8f0;
                    color: #334155;
                }
                .pwb-search-bar {
                    height: 28px !important;
                    font-size: 12px !important;
                    border-radius: 6px !important;
                    border: 1px solid var(--border-color, #cbd5e1) !important;
                    padding-left: 10px !important;
                }
            </style>

            <div class="pwb-modal-wrapper">
                <!-- Top Summary Strip -->
                <div class="pwb-header-meta">
                    <div class="meta-item">
                        <i class="fa fa-file-text-o text-primary"></i>
                        <div>
                            <div class="meta-label">${__('Booking Document')}</div>
                            <div class="meta-value">${frappe.utils.escape_html(fresh_doc.name)}</div>
                        </div>
                    </div>
                    <div class="meta-item">
                        <i class="fa fa-briefcase text-info"></i>
                        <div>
                            <div class="meta-label">${__('Project / Customer')}</div>
                            <div class="meta-value">${frappe.utils.escape_html(project_name)}</div>
                        </div>
                    </div>
                    <div class="meta-item">
                        <span class="badge badge-primary px-3 py-1 font-weight-normal" style="font-size: 12px;">
                            <span id="pwb_selected_routes_badge">0</span> ${__('Routes Selected')}
                        </span>
                    </div>
                </div>

                <!-- Fleet Section -->
                <div class="pwb-section-card">
                    <div class="pwb-section-card-title">
                        <i class="fa fa-truck text-muted"></i>
                        ${__('Fleet & Assignment Parameters')}
                    </div>
                    <div class="row">
                        <div class="col-md-6 mb-2">
                            <label class="control-label text-muted small mb-1">${__('Vehicle')}</label>
                            <div class="pwb-vehicle-field"></div>
                        </div>
                        <div class="col-md-6 mb-2">
                            <label class="control-label text-muted small mb-1">${__('Driver')}</label>
                            <div class="pwb-driver-field"></div>
                        </div>
                        <div class="col-md-6 mt-1">
                            <div class="pwb-outsource-field"></div>
                        </div>
                        <div class="col-md-6 mt-1">
                            <div class="pwb-transporter-wrapper" style="display: none;">
                                <label class="control-label text-muted small mb-1">${__('Transporter')}</label>
                                <div class="pwb-transporter-field"></div>
                            </div>
                        </div>
                    </div>
                </div>

                <!-- Routes Table -->
                <div class="pwb-section-card">
                    <div class="d-flex justify-content-between align-items-center mb-2">
                        <div class="pwb-section-card-title mb-0 border-0 p-0">
                            <i class="fa fa-map-signs text-muted"></i>
                            ${__('Route Segments')} 
                            <span class="pwb-badge ml-1"><span id="pwb_dlg_route_count">${routes.length}</span></span>
                        </div>
                        <div class="d-flex align-items-center" style="gap: 8px;">
                            <input type="text" id="pwb_dlg_route_search" class="form-control pwb-search-bar" placeholder="${__('Search routes...')}" style="width: 190px;">
                            ${has_secondary ? `
                                <button type="button" class="btn btn-default btn-xs text-danger border" id="pwb_btn_filter_secondary_by_routes" title="${__('Remove rows already processed for selected routes')}">
                                    <i class="fa fa-filter"></i> ${is_material_mode ? __('Clean Materials') : __('Clean Containers')}
                                </button>
                            ` : ''}
                        </div>
                    </div>

                    <div class="pwb-table-box" style="max-height: 200px; overflow-y: auto;">
                        <table class="table table-sm">
                            <thead style="position: sticky; top: 0; z-index: 2;">
                                <tr>
                                    <th style="width: 40px; text-align: center;"><input type="checkbox" id="pwb_select_all_routes" style="cursor: pointer;"></th>
                                    <th style="width: 35px; text-align: center;">#</th>
                                    <th>${__('Route Name')}</th>
                                    <th>${__('Path (From ➔ To)')}</th>
                                    <th style="width: 120px;">${__('Activity')}</th>
                                    <th style="width: 100px; text-align: right;">${__('Diesel Amt')}</th>
                                    <th style="width: 100px; text-align: right;">${__('Trip Amt')}</th>
                                </tr>
                            </thead>
                            <tbody id="pwb_dlg_routes_body">
                                ${routes.map((r, idx) => {
                                    const row_id = r.name || String(idx);
                                    const search_text = `${r.route_name || ''} ${r.loading || ''} ${r.off_loading || ''} ${r.activity || ''}`.toLowerCase();
                                    return `
                                        <tr class="pwb-route-row" data-id="${row_id}" data-search="${search_text}">
                                            <td style="text-align: center;">
                                                <input type="checkbox" class="pwb-route-chk" data-id="${row_id}" style="cursor: pointer;">
                                            </td>
                                            <td class="pwb-route-idx text-center text-muted">${idx + 1}</td>
                                            <td class="font-weight-bold">${frappe.utils.escape_html(r.route_name || r.project_route || r.route_master || '')}</td>
                                            <td>${frappe.utils.escape_html(r.loading || '-')} <i class="fa fa-arrow-right text-muted small mx-1"></i> ${frappe.utils.escape_html(r.off_loading || '-')}</td>
                                            <td><span class="pwb-badge">${frappe.utils.escape_html(r.activity || '-')}</span></td>
                                            <td style="text-align: right;">${format_currency(flt(r.diesel_amount))}</td>
                                            <td style="text-align: right; font-weight: 600;">${format_currency(flt(r.trip_amount))}</td>
                                        </tr>
                                    `;
                                }).join('')}
                            </tbody>
                        </table>
                    </div>
                </div>

                <!-- Secondary Table (Containers or Materials) -->
                ${has_secondary ? `
                    <div class="pwb-section-card mb-0">
                        <div class="d-flex justify-content-between align-items-center mb-2">
                            <div class="pwb-section-card-title mb-0 border-0 p-0">
                                <i class="fa fa-cubes text-muted"></i>
                                ${secondary_title}
                                <span class="pwb-badge ml-1"><span id="pwb_dlg_sec_count">${is_material_mode ? materials.length : containers.length}</span></span>
                            </div>
                            <div class="d-flex align-items-center" style="gap: 8px;">
                                <input type="text" id="pwb_dlg_sec_search" class="form-control pwb-search-bar" placeholder="${is_material_mode ? __('Search materials...') : __('Search container...')}" style="width: 190px;">
                                <button type="button" class="btn btn-default btn-xs text-danger border" id="pwb_btn_filter_routes_by_secondary" title="${__('Remove routes already processed for selected items')}">
                                    <i class="fa fa-filter"></i> ${__('Clean Routes')}
                                </button>
                            </div>
                        </div>

                        <div class="pwb-table-box" style="max-height: 180px; overflow-y: auto;">
                            <table class="table table-sm">
                                <thead style="position: sticky; top: 0; z-index: 2;">
                                    ${is_material_mode ? `
                                        <tr>
                                            <th style="width: 40px; text-align: center;"><input type="checkbox" id="pwb_select_all_sec" style="cursor: pointer;"></th>
                                            <th style="width: 35px; text-align: center;">#</th>
                                            <th>${__('Material')}</th>
                                            <th>${__('Customer Name')}</th>
                                            <th style="width: 100px; text-align: right;">${__('Qty')}</th>
                                            <th style="width: 100px; text-align: right;">${__('Pallet Qty')}</th>
                                        </tr>
                                    ` : `
                                        <tr>
                                            <th style="width: 40px; text-align: center;"><input type="checkbox" id="pwb_select_all_sec" style="cursor: pointer;"></th>
                                            <th style="width: 35px; text-align: center;">#</th>
                                            <th style="width: 220px;">${__('Container Number')}</th>
                                            <th>${__('Type')}</th>
                                            <th style="width: 110px; text-align: right;">${__('Weight')}</th>
                                            <th>${__('Seal')}</th>
                                        </tr>
                                    `}
                                </thead>
                                <tbody id="pwb_dlg_sec_body">
                                    ${is_material_mode ? materials.map((m, idx) => {
                                        const row_id = m.unique_name || m.name || String(idx);
                                        const search_text = `${m.material || ''} ${m.customer_name || ''} ${m.unique_name || ''}`.toLowerCase();
                                        return `
                                            <tr class="pwb-sec-row" data-id="${row_id}" data-search="${search_text}">
                                                <td style="text-align: center;">
                                                    <input type="checkbox" class="pwb-sec-chk" data-id="${row_id}" style="cursor: pointer;">
                                                </td>
                                                <td class="pwb-sec-idx text-center text-muted">${idx + 1}</td>
                                                <td class="font-weight-bold">
                                                    ${frappe.utils.escape_html(m.material || '-')}
                                                    ${m.unique_name ? `<br><small class="text-muted">#${frappe.utils.escape_html(m.unique_name)}</small>` : ''}
                                                </td>
                                                <td>${frappe.utils.escape_html(m.customer_name || '-')}</td>
                                                <td style="text-align: right;">${flt(m.qty)}</td>
                                                <td style="text-align: right;">${flt(m.pallet_qty)}</td>
                                            </tr>
                                        `;
                                    }).join('') : containers.map((c, idx) => {
                                        const row_id = c.name || String(idx);
                                        const c_no = frappe.utils.escape_html(c.container_no || c.container_number || '');
                                        const search_text = `${c_no} ${c.container_type || ''}`.toLowerCase();
                                        return `
                                            <tr class="pwb-sec-row" data-id="${row_id}" data-search="${search_text}">
                                                <td style="text-align: center;">
                                                    <input type="checkbox" class="pwb-sec-chk" data-id="${row_id}" style="cursor: pointer;">
                                                </td>
                                                <td class="pwb-sec-idx text-center text-muted">${idx + 1}</td>
                                                <td>
                                                    <input type="text" class="form-control form-control-xs pwb-container-input" data-id="${row_id}" value="${c_no}" placeholder="${__('Container No')}" style="height: 26px; font-size: 12px; font-family: monospace;">
                                                </td>
                                                <td><span class="pwb-badge">${frappe.utils.escape_html(c.container_type || '-')}</span></td>
                                                <td style="text-align: right;">${cint(c.container_weight || 0)} KG</td>
                                                <td>${frappe.utils.escape_html(c.container_seal || '-')}</td>
                                            </tr>
                                        `;
                                    }).join('')}
                                </tbody>
                            </table>
                        </div>
                    </div>
                ` : ''}
            </div>
        `;

        const d = new frappe.ui.Dialog({
            title: __('Generate Project Waybill'),
            size: 'large',
            fields: [
                {
                    fieldtype: 'HTML',
                    fieldname: 'pwb_modal_content',
                    options: html_content
                }
            ],
            primary_action_label: __('Generate Waybill'),
            primary_action: async function () {
                const selected_route_ids = [];
                d.$wrapper.find('.pwb-route-chk:checked').each(function () {
                    selected_route_ids.push(String($(this).data('id')));
                });

                if (!selected_route_ids.length) {
                    frappe.msgprint(__('Please check at least one route.'));
                    return;
                }

                const selected_sec_ids = [];
                d.$wrapper.find('.pwb-sec-chk:checked').each(function () {
                    selected_sec_ids.push(String($(this).data('id')));
                });

                if (has_secondary && !selected_sec_ids.length) {
                    frappe.msgprint(is_material_mode ? __('Please check at least one material.') : __('Please check at least one container.'));
                    return;
                }

                if (!is_material_mode && containers.length > 0) {
                    let val_error = null;
                    d.$wrapper.find('.pwb-sec-row').each(function () {
                        const is_chk = $(this).find('.pwb-sec-chk').is(':checked');
                        const val = ($(this).find('.pwb-container-input').val() || '').trim();
                        const cid = String($(this).find('.pwb-sec-chk').data('id'));

                        if (is_chk) {
                            if (!val) {
                                val_error = __('Container Number cannot be empty for selected rows.');
                                return false;
                            }
                            if (/\s/.test(val)) {
                                val_error = __('Spaces are not allowed in Container Number: {0}', [val]);
                                return false;
                            }
                        }
                        const match = containers.find((c, i) => String(c.name || i) === cid);
                        if (match) {
                            match.container_number = val;
                            match.container_no = val;
                        }
                    });

                    if (val_error) {
                        frappe.msgprint({ title: __('Validation Error'), indicator: 'red', message: val_error });
                        return;
                    }
                }

                const kept_routes = routes.filter((r, idx) => selected_route_ids.includes(String(r.name || idx)));
                const kept_containers = !is_material_mode ? containers.filter((c, idx) => selected_sec_ids.includes(String(c.name || idx))) : [];
                const kept_materials = is_material_mode ? materials.filter((m, idx) => selected_sec_ids.includes(String(m.unique_name || m.name || idx))) : [];

                const seen_activity = new Set();
                for (let r of kept_routes) {
                    const r_key = pwb_get_route_key(r);
                    if (seen_activity.has(r_key)) {
                        frappe.msgprint({
                            title: __('Duplicate Route Activity'),
                            indicator: 'red',
                            message: __('Route {0} with Activity {1} is selected multiple times in this selection.', [
                                r.route_name || r.route_master,
                                r.activity || ''
                            ])
                        });
                        return;
                    }
                    seen_activity.add(r_key);
                }

                for (let r of kept_routes) {
                    const r_key = pwb_get_route_key(r);
                    const r_title = r.route_name || r.route_master || r.project_route;

                    if (is_material_mode) {
                        for (let m of kept_materials) {
                            const m_key = pwb_get_material_key(m);
                            const pair_key = `${r_key}||${m_key}`;
                            if (material_pairs.has(pair_key)) {
                                frappe.msgprint({
                                    title: __('Duplicate Route Activity'),
                                    indicator: 'red',
                                    message: __('Route <b>{0}</b> ({1}) for Material <b>{2}</b> is already billed in Waybill <a href="/app/project-waybill/{3}" target="_blank"><b>{3}</b></a>.', [
                                        r_title, r.activity || '', m.material || '-', material_pairs.get(pair_key)
                                    ])
                                });
                                return;
                            }
                        }
                    } else if (kept_containers.length > 0) {
                        for (let c of kept_containers) {
                            const c_no = pwb_get_container_key(c);
                            const pair_key = `${r_key}||${c_no}`;
                            if (container_pairs.has(pair_key)) {
                                frappe.msgprint({
                                    title: __('Duplicate Route Activity'),
                                    indicator: 'red',
                                    message: __('Route <b>{0}</b> ({1}) for Container <b>{2}</b> is already billed in Waybill <a href="/app/project-waybill/{3}" target="_blank"><b>{3}</b></a>.', [
                                        r_title, r.activity || '', c_no, container_pairs.get(pair_key)
                                    ])
                                });
                                return;
                            }
                        }
                    } else {
                        const pair_key = `${r_key}||__NO_CONTAINER__`;
                        if (container_pairs.has(pair_key)) {
                            frappe.msgprint({
                                title: __('Duplicate Route Activity'),
                                indicator: 'red',
                                message: __('Route <b>{0}</b> ({1}) has already been processed in Waybill <a href="/app/project-waybill/{2}" target="_blank"><b>{2}</b></a>.', [
                                    r_title, r.activity || '', container_pairs.get(pair_key)
                                ])
                            });
                            return;
                        }
                    }
                }

                const vehicle_val = vehicle_field.get_value();
                const driver_val = driver_field.get_value();
                const outsource_val = cint(outsource_field.get_value());
                const transporter_val = transporter_field.get_value();

                if (!vehicle_val) {
                    frappe.msgprint(__('Vehicle is required.'));
                    return;
                }
                if (!driver_val) {
                    frappe.msgprint(__('Driver is required.'));
                    return;
                }
                if (outsource_val && !transporter_val) {
                    frappe.msgprint(__('Transporter is required when Outsource Transport is checked.'));
                    return;
                }

                const booking_project = fresh_doc.custom_booking_project || fresh_doc.project || '';
                pwb_ensure_open_chargeables_for_containers(booking_project, kept_containers, () => {
                d.hide();

                frappe.model.with_doctype('Project Waybill', function () {
                    let waybill = frappe.model.get_new_doc('Project Waybill');

                    waybill.vehicle = vehicle_val;
                    waybill.driver = driver_val;
                    waybill.outsource_transport = outsource_val;
                    waybill.transporter = transporter_val || '';

                    waybill.customer = fresh_doc.customer;
                    waybill.company = fresh_doc.company;
                    waybill.project = fresh_doc.custom_booking_project || fresh_doc.project || '';
                    waybill.customer_po = fresh_doc.custom_order_number_or_cro_number || fresh_doc.po_no || '';
                    waybill.posting_date = fresh_doc.transaction_date || frappe.datetime.now_date();
                    waybill.booking_number = fresh_doc.name;
                    waybill.operation_type = fresh_doc.custom_operation_type ? fresh_doc.custom_operation_type.toUpperCase() : null;
                    waybill.remarks = fresh_doc.custom_remarks;
                    waybill.to_type = fresh_doc.custom_to_type;
                    waybill.shipping_line = fresh_doc.custom_shipping_line;
                    waybill.vessel = fresh_doc.custom_vessel;
                    waybill.voy = fresh_doc.custom_voy;
                    waybill.pol = fresh_doc.custom_pol;
                    waybill.plant = fresh_doc.custom_plant;
                    waybill.vessel_departure_date = fresh_doc.custom_vessel_departure_date;
                    waybill.cro_number = fresh_doc.custom_cro_number;
                    waybill.weight = fresh_doc.custom_weight;
                    waybill.material = fresh_doc.custom_material;
                    waybill.shipment_type = fresh_doc.custom_shipment_type;
                    waybill.trailer_type = fresh_doc.custom_trailer_type;
                    waybill.truck_qty = fresh_doc.custom_truck_qty;
                    waybill.delivery_number = fresh_doc.custom_delivery_number;
                    waybill.shipment_number = fresh_doc.custom_shipment_number;

                    waybill.route_details = [];
                    let calc_km = 0, calc_diesel = 0, calc_trip_amount = 0;

                    kept_routes.forEach(r => {
                        let child = frappe.model.add_child(waybill, 'Route Details', 'route_details');
                        child.route_master = r.project_route || r.route_master;
                        child.route_name = r.route_name || '';
                        child.activity = r.activity || '';
                        child.loading = r.loading || '';
                        child.off_loading = r.off_loading || '';
                        child.route_type = r.route_type || '';
                        child.required_time = flt(r.required_time);
                        child.km = flt(r.km);
                        child.fuel_average = flt(r.fuel_average);
                        child.diesel_liters = flt(r.diesel_liters);
                        child.diesel_price = flt(r.diesel_price);
                        child.diesel_amount = flt(r.diesel_amount);
                        child.trip_amount = flt(r.trip_amount);
                        child.shipment_number = r.shipment_number || '';

                        calc_km += flt(r.km);
                        calc_diesel += flt(r.diesel_amount);
                        calc_trip_amount += flt(r.trip_amount);
                    });

                    waybill.loading_location = kept_routes.length ? (kept_routes[0].loading || '') : '';
                    waybill.delivery_location = kept_routes.length ? (kept_routes[kept_routes.length - 1].off_loading || '') : '';
                    waybill.total_trip_km = calc_km;
                    waybill.total_diesel_cost = calc_diesel;
                    waybill.total_trip_amount = calc_trip_amount;
                    waybill.legs = kept_routes.length;

                    waybill.containers = [];
                    kept_containers.forEach(c => {
                        let child = frappe.model.add_child(waybill, 'Waybill Container', 'containers');
                        child.container_number = c.container_no || c.container_number || '';
                        child.container_type = c.container_type || '20DC';
                        child.container_weight = cint(c.container_weight || 1000);
                        child.container_seal = c.container_seal || '';
                    });
                    waybill.container_qty = kept_containers.length;

                    waybill.material_details = [];
                    kept_materials.forEach(m => {
                        let child = frappe.model.add_child(waybill, 'Waybill Material Details', 'material_details');
                        child.unique_name = m.unique_name || m.name || '';
                        child.material = m.material || '';
                        child.customer_name = m.customer_name || '';
                        child.qty = flt(m.qty);
                        child.pallet_qty = flt(m.pallet_qty);
                    });

                    if (fresh_doc.custom_operation_template) {
                        let op = frappe.model.add_child(waybill, 'Operations Table', 'operations');
                        op.operation_template = fresh_doc.custom_operation_template;
                    }

                    frappe.set_route('Form', 'Project Waybill', waybill.name);
                });
                });
            }
        });

        const proj_val = fresh_doc.custom_booking_project || fresh_doc.project || '';
        const cust_val = fresh_doc.customer || '';
        const comp_val = fresh_doc.company || '';

        const vehicle_field = frappe.ui.form.make_control({
            df: {
                fieldtype: 'Link',
                fieldname: 'vehicle',
                options: 'Vehicle',
                reqd: 1,
                get_query: () => {
                    if (cint(outsource_field?.get_value())) {
                        return {
                            query: 'fleeto.api.truck_driver_assign.vehicle_query_for_way_bill',
                            filters: { outsource_transport: 1 }
                        };
                    }
                    if (flags.allow_all_driver_vehicle) {
                        return {
                            filters: { custom_allocation_status: ['in', ['Available', '']] }
                        };
                    }
                    return {
                        query: 'fleeto.api.truck_driver_assign.vehicle_query_for_way_bill',
                        filters: {
                            project: proj_val,
                            customer: proj_val ? '' : cust_val,
                            company: comp_val
                        }
                    };
                },
                onchange: function () {
                    const veh = this.get_value();
                    if (!veh || cint(outsource_field?.get_value())) return;
                    frappe.call({
                        method: 'fleeto.api.truck_driver_assign.get_fleet_details_for_vehicle',
                        args: {
                            vehicle: veh,
                            project: proj_val,
                            customer: cust_val,
                            company: comp_val,
                            outsource_transport: 0
                        },
                        callback: (r) => {
                            const data = r.message || {};
                            if (data.driver && !driver_field.get_value()) {
                                driver_field.set_value(data.driver);
                            }
                        }
                    });
                }
            },
            parent: d.$wrapper.find('.pwb-vehicle-field'),
            render_input: true
        });

        const driver_field = frappe.ui.form.make_control({
            df: {
                fieldtype: 'Link',
                fieldname: 'driver',
                options: 'Driver',
                reqd: 1,
                get_query: () => {
                    if (cint(outsource_field?.get_value())) {
                        return { filters: { custom_driver_type: 'Hired Employee' } };
                    }
                    if (flags.allow_all_driver_vehicle) {
                        return {
                            filters: { custom_allocation_status: ['in', ['Available', '']] }
                        };
                    }
                    return {
                        query: 'fleeto.api.truck_driver_assign.driver_query_for_way_bill',
                        filters: {
                            project: proj_val,
                            customer: proj_val ? '' : cust_val,
                            company: comp_val
                        }
                    };
                },
                onchange: function () {
                    const drv = this.get_value();
                    if (!drv || cint(outsource_field?.get_value())) return;
                    frappe.call({
                        method: 'fleeto.api.truck_driver_assign.get_fleet_details_for_driver',
                        args: {
                            driver: drv,
                            project: proj_val,
                            customer: cust_val,
                            company: comp_val
                        },
                        callback: (r) => {
                            const data = r.message || {};
                            if (data.vehicle && !vehicle_field.get_value()) {
                                vehicle_field.set_value(data.vehicle);
                            }
                        }
                    });
                }
            },
            parent: d.$wrapper.find('.pwb-driver-field'),
            render_input: true
        });

        const outsource_field = frappe.ui.form.make_control({
            df: {
                fieldtype: 'Check',
                fieldname: 'outsource_transport',
                label: __('Outsource Transport'),
                default: 0,
                onchange: function () {
                    const is_outsource = cint(this.get_value());
                    d.$wrapper.find('.pwb-transporter-wrapper').toggle(Boolean(is_outsource));
                    vehicle_field.set_value('');
                    driver_field.set_value('');
                }
            },
            parent: d.$wrapper.find('.pwb-outsource-field'),
            render_input: true
        });

        const transporter_field = frappe.ui.form.make_control({
            df: {
                fieldtype: 'Link',
                fieldname: 'transporter',
                options: 'Supplier',
                get_query: () => ({ filters: { is_transporter: 1 } })
            },
            parent: d.$wrapper.find('.pwb-transporter-field'),
            render_input: true
        });

        function refresh_indices() {
            d.$wrapper.find('.pwb-route-row:visible').each(function (i) {$(this).find('.pwb-route-idx').text(i + 1);
            });
            d.$wrapper.find('#pwb_dlg_route_count').text(d.$wrapper.find('.pwb-route-row:visible').length);

            d.$wrapper.find('.pwb-sec-row:visible').each(function (i) {$(this).find('.pwb-sec-idx').text(i + 1);
            });
            d.$wrapper.find('#pwb_dlg_sec_count').text(d.$wrapper.find('.pwb-sec-row:visible').length);

            const active_route_count = d.$wrapper.find('.pwb-route-chk:checked').length;
            d.$wrapper.find('#pwb_selected_routes_badge').text(active_route_count);
        }

        // Live Row Highlight on Checkbox Toggle
        d.$wrapper.on('change', '.pwb-route-chk, .pwb-sec-chk', function () {
            $(this).closest('tr').toggleClass('row-selected',$(this).is(':checked'));
            refresh_indices();
        });

        d.$wrapper.on('input', '.pwb-container-input', function () {
            let v = $(this).val();
            if (/\s/.test(v)) $(this).val(v.replace(/\s+/g, ''));
            const $row =$(this).closest('.pwb-sec-row');
            const t = $row.find('td:nth-child(4)').text().trim();$row.attr('data-search', `${$(this).val()} ${t}`.toLowerCase());
        });

        d.$wrapper.on('input', '#pwb_dlg_route_search', function () {
    const q = ($(this).val() || '').toLowerCase().trim();
    d.$wrapper.find('.pwb-route-row').each(function () {
        const searchVal = String($(this).data('search') || '');
        $(this).toggle(!q || searchVal.includes(q));
    });
    refresh_indices();
});

d.$wrapper.on('input', '#pwb_dlg_sec_search', function () {
    const q = ($(this).val() || '').toLowerCase().trim();
    d.$wrapper.find('.pwb-sec-row').each(function () {
        const searchVal = String($(this).attr('data-search') || '');
        $(this).toggle(!q || searchVal.includes(q));
    });
    refresh_indices();
});

        d.$wrapper.on('change', '#pwb_select_all_routes', function () {
            const is_checked = $(this).is(':checked');
            d.$wrapper.find('.pwb-route-row:visible .pwb-route-chk').prop('checked', is_checked);
            d.$wrapper.find('.pwb-route-row:visible').toggleClass('row-selected', is_checked);
            refresh_indices();
        });

        d.$wrapper.on('change', '#pwb_select_all_sec', function () {
            const is_checked = $(this).is(':checked');
            d.$wrapper.find('.pwb-sec-row:visible .pwb-sec-chk').prop('checked', is_checked);
            d.$wrapper.find('.pwb-sec-row:visible').toggleClass('row-selected', is_checked);
            refresh_indices();
        });

        function is_item_pair_billed(r, item) {
            if (is_material_mode) {
                const m_key = item ? pwb_get_material_key(item) : '__NO_MATERIAL__';
                return material_pairs.has(`${pwb_get_route_key(r)}||${m_key}`);
            } else {
                const c_key = item ? pwb_get_container_key(item) : '__NO_CONTAINER__';
                return container_pairs.has(`${pwb_get_route_key(r)}||${c_key}`);
            }
        }

        d.$wrapper.on('click', '#pwb_btn_filter_secondary_by_routes', function () {
            const sel_r_ids = [];
            d.$wrapper.find('.pwb-route-chk:checked').each(function () {
                sel_r_ids.push(String($(this).data('id')));
            });
            if (!sel_r_ids.length) {
                frappe.msgprint(__('Please check at least one route first.'));
                return;
            }
            const active_routes = routes.filter((r, idx) => sel_r_ids.includes(String(r.name || idx)));
            let removed = 0;

            d.$wrapper.find('.pwb-sec-row').each(function () {
                const $row =$(this);
                const item_id = String($row.find('.pwb-sec-chk').data('id'));
                const item = is_material_mode
                    ? materials.find((m, idx) => String(m.unique_name || m.name || idx) === item_id)
                    : containers.find((c, idx) => String(c.name || idx) === item_id);

                if (item && active_routes.every(r => is_item_pair_billed(r, item))) {
                    $row.remove();
                    if (is_material_mode) {
                        materials = materials.filter(m => pwb_get_material_key(m) !== pwb_get_material_key(item));
                    } else {
                        containers = containers.filter(c => pwb_get_container_key(c) !== pwb_get_container_key(item));
                    }
                    removed++;
                }
            });

            refresh_indices();
            frappe.show_alert({
                message: __(`Removed ${removed} item(s) already billed for selected routes`),
                indicator: removed ? 'orange' : 'green'
            }, 3);
        });

        d.$wrapper.on('click', '#pwb_btn_filter_routes_by_secondary', function () {
            const sel_sec_ids = [];
            d.$wrapper.find('.pwb-sec-chk:checked').each(function () {
                sel_sec_ids.push(String($(this).data('id')));
            });
            if (!sel_sec_ids.length) {
                frappe.msgprint(is_material_mode ? __('Please check at least one material first.') : __('Please check at least one container first.'));
                return;
            }
            const active_items = is_material_mode
                ? materials.filter((m, idx) => sel_sec_ids.includes(String(m.unique_name || m.name || idx)))
                : containers.filter((c, idx) => sel_sec_ids.includes(String(c.name || idx)));
            let removed = 0;

            d.$wrapper.find('.pwb-route-row').each(function () {
                const $row =$(this);
                const r_id = String($row.find('.pwb-route-chk').data('id'));
                const route = routes.find((r, idx) => String(r.name || idx) === r_id);

                if (route && active_items.every(item => is_item_pair_billed(route, item))) {
                    $row.remove();
                    routes = routes.filter(r => pwb_get_route_key(r) !== pwb_get_route_key(route));
                    removed++;
                }
            });

            refresh_indices();
            frappe.show_alert({
                message: __(`Removed ${removed} route(s) already billed for selected items`),
                indicator: removed ? 'orange' : 'green'
            }, 3);
        });

        d.show();
    });
}

function show_so_details_modal(frm, so_name, on_select_callback) {
    frappe.model.with_doc('Sales Order', so_name, function() {
        let so = frappe.get_doc('Sales Order', so_name);
        if (!so) return;

        // Container rows
        let containers_html = (so.custom_containers || []).map((c, i) => `
            <tr>
                <td style="padding: 4px 8px;">${i + 1}</td>
                <td style="padding: 4px 8px;"><strong>${c.container_number || '-'}</strong></td>
                <td style="padding: 4px 8px;">${c.container_type || '-'}</td>
                <td style="padding: 4px 8px;">${c.container_seal || '-'}</td>
                <td style="padding: 4px 8px;">${c.container_weight || 0} kg</td>
            </tr>
        `).join('') || '<tr><td colspan="5" class="text-muted text-center py-2">No Containers</td></tr>';

        // Route rows
        let routes_html = (so.custom_route_details || []).map((r, i) => `
            <tr>
                <td style="padding: 4px 8px;">${i + 1}</td>
                <td style="padding: 4px 8px;">${r.activity || '-'}</td>
                <td style="padding: 4px 8px;">${r.loading || '-'} &rarr; ${r.off_loading || '-'}</td>
                <td style="padding: 4px 8px;">${r.route_type || '-'}</td>
                <td style="padding: 4px 8px; text-align: right;">${format_currency(r.trip_amount || 0)}</td>
            </tr>
        `).join('') || '<tr><td colspan="5" class="text-muted text-center py-2">No Routes</td></tr>';

        let content = `
            <div style="font-size: 12.5px;">
                <div class="row" style="margin-bottom: 12px;">
                    <div class="col-xs-6 col-sm-4"><strong>Customer:</strong> ${frappe.utils.escape_html(so.customer || '-')}</div>
                    <div class="col-xs-6 col-sm-4"><strong>Project:</strong> ${frappe.utils.escape_html(so.custom_project_name ||so.custom_booking_project || so.project || '-')}</div>
                    <div class="col-xs-6 col-sm-4"><strong>Operation:</strong> <span class="badge badge-info">${frappe.utils.escape_html(so.custom_operation_type || '-')}</span></div>
                    <div class="col-xs-6 col-sm-4 mt-2"><strong>Booking / Order:</strong> ${frappe.utils.escape_html(so.custom_order_number_or_cro_number || '-')}</div>
                    <div class="col-xs-6 col-sm-4 mt-2"><strong>CRO Number:</strong> ${frappe.utils.escape_html(so.custom_cro_number || '-')}</div>
                </div>

                <h6 class="text-muted font-weight-bold" style="margin-top: 15px; margin-bottom: 6px;">CONTAINERS (${(so.custom_containers || []).length})</h6>
                <div style="max-height: 140px; overflow-y: auto; border: 1px solid var(--border-color, #e2e8f0); border-radius: 4px;">
                    <table class="table table-bordered table-condensed table-striped" style="margin-bottom: 0; font-size: 11.5px;">
                        <thead>
                            <tr class="text-muted">
                                <th style="width: 30px; padding: 4px 8px;">#</th>
                                <th style="padding: 4px 8px;">Container No</th>
                                <th style="padding: 4px 8px;">Type</th>
                                <th style="padding: 4px 8px;">Seal</th>
                                <th style="padding: 4px 8px;">Weight</th>
                            </tr>
                        </thead>
                        <tbody>${containers_html}</tbody>
                    </table>
                </div>

                <h6 class="text-muted font-weight-bold" style="margin-top: 15px; margin-bottom: 6px;">ROUTES (${(so.custom_route_details || []).length})</h6>
                <div style="max-height: 140px; overflow-y: auto; border: 1px solid var(--border-color, #e2e8f0); border-radius: 4px;">
                    <table class="table table-bordered table-condensed table-striped" style="margin-bottom: 0; font-size: 11.5px;">
                        <thead>
                            <tr class="text-muted">
                                <th style="width: 30px; padding: 4px 8px;">#</th>
                                <th style="padding: 4px 8px;">Activity</th>
                                <th style="padding: 4px 8px;">Route</th>
                                <th style="padding: 4px 8px;">Type</th>
                                <th style="padding: 4px 8px; text-align: right;">Amount</th>
                            </tr>
                        </thead>
                        <tbody>${routes_html}</tbody>
                    </table>
                </div>
            </div>
        `;

        let dialog = new frappe.ui.Dialog({
            title: __('Project Booking Details: {0}', [so_name]),
            fields: [{ fieldtype: 'HTML', fieldname: 'details_html', options: content }],
            primary_action_label: __('Load into Form'),
            primary_action: function() {
                dialog.hide();
                if (typeof on_select_callback === 'function') {
                    on_select_callback(so_name, so.custom_order_number_or_cro_number);
                }
            }
        });

        dialog.show();
    });
}

function setup_typeahead_datalist(frm, fieldname, api_method) {
    const field = frm.get_field(fieldname);
    if (!field || !field.$input) return;

    frappe.call({
        method: api_method,
        callback: function(r) {
            if (!r.message || !r.message.length) return;

            const listId = `${fieldname}_datalist`;

            // Create or reuse datalist element
            let $datalist =$(`#${listId}`);
            if (!$datalist.length) {
                $datalist =$(`<datalist id="${listId}"></datalist>`);
                $('body').append($datalist);
            }

            // Populate unique options
            $datalist.empty();
            const uniqueOptions = [...new Set(r.message.map(v => (v || '').trim()))].filter(Boolean);
            uniqueOptions.forEach(val => {
                $datalist.append(`<option value="${frappe.utils.escape_html(val)}">`);
            });

            // Prevent initial popup on empty focus
            field.$input.removeAttr('list');

            // Attach datalist only when user types at least 1 character
            field.$input.off('input.datalist_toggle blur.datalist_toggle');

            field.$input.on('input.datalist_toggle', function() {
                const val = $(this).val().trim();
                if (val.length > 0) {
                    $(this).attr('list', listId);
                } else {
                    $(this).removeAttr('list');
                }
            });

            // Detach on blur so clicking into an empty field doesn't trigger the list
            field.$input.on('blur.datalist_toggle', function() {$(this).removeAttr('list');
            });
        }
    });
}

function setPostSubmitFieldPermission(frm, fieldname, allowedRole) {
	if (frm.doc.docstatus === 1) {
		const canEdit = frappe.user.has_role(allowedRole);
		frm.set_df_property(fieldname, "read_only", canEdit ? 0 : 1);
		frm.refresh_field(fieldname);
	}
}

function setup_container_chargeable_booking_buttons(frm) {
    frm.page.remove_inner_button(__("Chargeable Waybill"), __("Create"));
    frm.page.remove_inner_button(__("Bulk Chargeable Waybills"), __("Create"));

    const project = (frm.doc.custom_booking_project || frm.doc.project || "").trim();
    if (!project) return;

    frappe.db.get_value("Project", project, "custom_transportation_system", (r) => {
        const system = (r && r.custom_transportation_system) || "";
        if ((system || "").trim() !== "Container Movement") return;

        frm.add_custom_button(
            __("Chargeable Waybill"),
            () => open_container_chargeable_create_dialog(frm),
            __("Create"),
        );
    });
}

function pwb_chargeable_method_styles() {
    return `
        <style>
            .pwb-method-grid {
                display: grid;
                grid-template-columns: 1fr 1fr;
                gap: 14px;
                margin: 5px 0 10px 0;
            }
            .pwb-method-card {
                border: 2px solid var(--border-color, #e2e8f0);
                border-radius: 8px;
                padding: 16px 14px;
                cursor: pointer;
                transition: all 0.2s ease-in-out;
                background: var(--card-bg, #ffffff);
                position: relative;
                display: flex;
                flex-direction: column;
                justify-content: space-between;
            }
            .pwb-method-card:hover {
                border-color: var(--primary, #171717);
                transform: translateY(-2px);
                box-shadow: 0 4px 12px rgba(0, 0, 0, 0.05);
            }
            .pwb-method-card.active {
                border-color: var(--primary, #171717);
                background: var(--control-bg, #f8fafc);
            }
            .pwb-method-card .card-badge {
                position: absolute;
                top: 12px;
                right: 12px;
                width: 18px;
                height: 18px;
                border-radius: 50%;
                border: 2px solid var(--border-color, #cbd5e1);
                display: flex;
                align-items: center;
                justify-content: center;
                font-size: 10px;
                color: transparent;
            }
            .pwb-method-card.active .card-badge {
                border-color: var(--primary, #171717);
                background: var(--primary, #171717);
                color: #ffffff;
            }
            .pwb-card-title {
                font-size: 14px;
                font-weight: 600;
                color: var(--text-color, #1e293b);
                margin-bottom: 6px;
                display: flex;
                align-items: center;
                gap: 8px;
            }
            .pwb-card-desc {
                font-size: 12px;
                color: var(--text-muted, #64748b);
                line-height: 1.45;
                margin-bottom: 12px;
            }
            .pwb-tag {
                display: inline-block;
                font-size: 11px;
                font-weight: 500;
                padding: 2px 8px;
                border-radius: 4px;
                width: fit-content;
            }
            .pwb-tag-primary {
                background: #eff6ff;
                color: #1d4ed8;
            }
            .pwb-tag-secondary {
                background: #f1f5f9;
                color: #475569;
            }
            .pwb-container-grid {
                display: grid;
                grid-template-columns: 1fr 1fr;
                gap: 10px;
                max-height: 320px;
                overflow: auto;
                margin-top: 8px;
            }
            .pwb-container-card {
                border: 1.5px solid #e2e8f0;
                border-radius: 8px;
                padding: 12px;
                cursor: pointer;
                background: #fff;
                transition: all 0.15s ease;
            }
            .pwb-container-card:hover {
                border-color: #94a3b8;
            }
            .pwb-container-card.active {
                border-color: #171717;
                background: #f8fafc;
            }
            .pwb-container-card .cc-title {
                font-weight: 700;
                font-size: 13px;
                color: #0f172a;
            }
            .pwb-container-card .cc-meta {
                font-size: 11px;
                color: #64748b;
                margin-top: 4px;
            }
        </style>`;
}

function open_container_chargeable_create_dialog(frm) {
    frappe.call({
        method: "fleeto.api.monthly_chargeable.get_container_chargeable_create_context",
        args: { sales_order: frm.doc.name },
        freeze: true,
        callback(r) {
            const ctx = r.message || {};
            const containers = ctx.containers || [];
            const city_paths = ctx.city_paths || [];
            if (!containers.length) {
                frappe.msgprint(__("Add containers on this booking first."));
                return;
            }
            if (!city_paths.length) {
                frappe.msgprint(
                    __(
                        "No city rates found. Add Container Movement city rates on the Project Contract tab.",
                    ),
                );
                return;
            }
            open_container_chargeable_city_path_dialog(frm, ctx);
        },
    });
}

function open_container_chargeable_city_path_dialog(frm, ctx) {
    const city_paths = ctx.city_paths || [];
    const city_by_label = {};
    city_paths.forEach((opt) => {
        city_by_label[opt.label] = opt;
    });

    const path_dialog = new frappe.ui.Dialog({
        title: __("Select City Path"),
        fields: [
            {
                fieldname: "city_path",
                label: __("City Path (Contract)"),
                fieldtype: "Select",
                options: [""].concat(city_paths.map((opt) => opt.label)),
                reqd: 1,
            },
            {
                fieldtype: "HTML",
                fieldname: "hint",
                options: `<div class="text-muted small">${__(
                    "Pick the contract city path first. Next you choose containers.",
                )}</div>`,
            },
        ],
        primary_action_label: __("Next"),
        primary_action(values) {
            const city_label = (values.city_path || "").trim();
            const city_opt = city_by_label[city_label];
            if (!city_opt || !(city_opt.route || "").trim()) {
                frappe.msgprint(__("Select a city path from the contract."));
                return;
            }
            path_dialog.hide();
            load_container_chargeable_for_city_path(frm, ctx, city_opt);
        },
    });
    path_dialog.show();
    if (city_paths.length === 1) {
        path_dialog.set_value("city_path", city_paths[0].label);
    }
}

function load_container_chargeable_for_city_path(frm, base_ctx, city_opt) {
    frappe.call({
        method: "fleeto.api.monthly_chargeable.get_container_chargeable_create_context",
        args: {
            sales_order: frm.doc.name,
            city_path: city_opt.route,
            trip_category: city_opt.trip_category,
            operation_type: city_opt.operation_type,
        },
        freeze: true,
        callback(r) {
            const ctx = r.message || base_ctx || {};
            const containers = ctx.containers || [];
            const rated_types = ctx.rated_types || [];
            open_container_chargeable_method_dialog(frm, ctx, city_opt);
        },
    });
}

function open_container_chargeable_method_dialog(frm, ctx, city_opt) {
    const containers = ctx.containers || [];
    const rated_types = ctx.rated_types || [];
    const booking_route_rows = ctx.booking_route_rows || [];
    const skipped_open = cint(ctx.skipped_open_chargeable);
    const priced_label = rated_types.length ? rated_types.join(", ") : __("None");
    const ready_count = containers.filter((c) => c.has_rate).length;
    const path_bits = [
        city_opt.route,
        city_opt.trip_category,
        city_opt.operation_type || __("Any"),
    ]
        .filter(Boolean)
        .join(" · ");

    if (!containers.length) {
        frappe.msgprint(
            skipped_open
                ? __(
                      "No containers left to create. Containers that already have an open chargeable are hidden.",
                  )
                : __("No containers found on this booking."),
        );
        return;
    }

    const skipped_note = skipped_open
        ? `<div class="text-muted small mt-2">${__(
              "{0} container(s) already have an open chargeable and are hidden.",
              [skipped_open],
          )}</div>`
        : "";

    const choice_dialog = new frappe.ui.Dialog({
        title: __("Generate Chargeable Waybill"),
        fields: [
            {
                fieldtype: "HTML",
                fieldname: "method_selector_html",
                options: `
                    ${pwb_chargeable_method_styles()}
                    <div class="mb-2 p-2 rounded" style="background:#eff6ff; border:1px solid #bfdbfe;">
                        <div class="text-muted text-uppercase" style="font-size:10px; font-weight:700;">${__(
                            "City path",
                        )}</div>
                        <div style="font-weight:800; color:#0f172a;">${frappe.utils.escape_html(path_bits)}</div>
                    </div>
                    <div class="mb-2 p-2 rounded" style="background:#f8fafc; border:1px solid #e2e8f0;">
                        <div class="d-flex justify-content-between gap-3 flex-wrap">
                            <div>
                                <div class="text-muted text-uppercase" style="font-size:10px; font-weight:700;">${__(
                                    "Contract priced types",
                                )}</div>
                                <div style="font-weight:700;">${frappe.utils.escape_html(priced_label)}</div>
                            </div>
                            <div>
                                <div class="text-muted text-uppercase" style="font-size:10px; font-weight:700;">${__(
                                    "Ready",
                                )}</div>
                                <div style="font-weight:700;">${ready_count}/${containers.length}</div>
                            </div>
                        </div>
                        ${skipped_note}
                    </div>
                    <div class="pwb-method-grid">
                        <div class="pwb-method-card active" data-mode="selective">
                            <div class="card-badge"><i class="fa fa-check"></i></div>
                            <div>
                                <div class="pwb-card-title">
                                    <i class="fa fa-sliders text-primary"></i>
                                    ${__("Selective Process")}
                                </div>
                                <div class="pwb-card-desc">
                                    ${__(
                                        "Choose containers for this city path. Routes sync from submitted trip Project Waybills.",
                                    )}
                                </div>
                            </div>
                            <span class="pwb-tag pwb-tag-primary">${__("Recommended")}</span>
                        </div>
                        <div class="pwb-method-card" data-mode="all">
                            <div class="card-badge"><i class="fa fa-check"></i></div>
                            <div>
                                <div class="pwb-card-title">
                                    <i class="fa fa-bolt text-warning"></i>
                                    ${__("Create All")}
                                </div>
                                <div class="pwb-card-desc">
                                    ${__(
                                        "Create chargeable waybills for every container with a matching contract rate. Routes sync from submitted trip Project Waybills.",
                                    )}
                                </div>
                            </div>
                            <span class="pwb-tag pwb-tag-secondary">${__("Bulk")}</span>
                        </div>
                    </div>
                `,
            },
        ],
        primary_action_label: __("Continue"),
        secondary_action_label: __("Back"),
        secondary_action() {
            choice_dialog.hide();
            open_container_chargeable_city_path_dialog(frm, ctx);
        },
        primary_action() {
            const mode =
                choice_dialog.$wrapper.find(".pwb-method-card.active").data("mode") ||
                "selective";
            choice_dialog.hide();
            if (mode === "all") {
                const ready_rows = containers.filter((c) => c.has_rate);
                const ready = ready_rows.map((c) => c.container_number);
                if (!ready.length) {
                    const skipped_open = cint(ctx.skipped_open_chargeable);
                    frappe.msgprint(
                        skipped_open
                            ? __(
                                  "No containers left to create. Containers that already have an open chargeable are hidden.",
                              )
                            : __(
                                  "No containers match this city path rate. Price the container type on the Project Contract tab, then try again.",
                              ),
                    );
                    return;
                }
                confirm_container_chargeable_create(frm, ready, 0, city_opt, []);
                return;
            }
            open_container_chargeable_select_dialog(frm, ctx, city_opt);
        },
    });

    choice_dialog.$wrapper.on("click", ".pwb-method-card", function () {
        choice_dialog.$wrapper.find(".pwb-method-card").removeClass("active");
        $(this).addClass("active");
    });
    choice_dialog.show();
}

function open_container_chargeable_select_dialog(frm, ctx, city_opt) {
    const containers = ctx.containers || [];
    const rated_types = ctx.rated_types || [];
    const skipped_open = cint(ctx.skipped_open_chargeable);
    const path_bits = [
        city_opt && city_opt.route,
        city_opt && city_opt.trip_category,
        (city_opt && city_opt.operation_type) || __("Any"),
    ]
        .filter(Boolean)
        .join(" · ");

    if (!containers.length) {
        frappe.msgprint(
            skipped_open
                ? __(
                      "No containers left to create. Containers that already have an open chargeable are hidden.",
                  )
                : __("No containers found on this booking."),
        );
        return;
    }

    const cards = containers
        .map((c) => {
            const ready = !!c.has_rate;
            return `
            <div class="pwb-container-card ${ready ? "" : "is-norate"}" data-container="${frappe.utils.escape_html(
                c.container_number,
            )}" data-has-rate="${ready ? 1 : 0}">
                <div class="cc-title">${frappe.utils.escape_html(c.container_number)}</div>
                <div class="cc-meta">${__("Type")}: ${frappe.utils.escape_html(c.container_type || "-")}</div>
                <div class="cc-meta ${ready ? "text-success" : "text-danger"}">${
                    ready
                        ? __("Rate {0}", [flt(c.matched_rate)])
                        : __("No rate for {0}", [c.container_type || "-"])
                }</div>
            </div>`;
        })
        .join("");

    const dialog = new frappe.ui.Dialog({
        title: __("Select Containers"),
        size: "large",
        fields: [
            {
                fieldtype: "HTML",
                fieldname: "container_picker_html",
                options: `
                    ${pwb_chargeable_method_styles()}
                    <style>
                        .pwb-container-card.is-norate { opacity: 0.55; border-style: dashed; }
                        .pwb-container-card.is-norate.active { border-color: #b91c1c; background: #fef2f2; }
                        .pwb-container-card.is-filtered-out { display: none !important; }
                        .cc-search-wrap { margin-bottom: 8px; }
                        .cc-search-wrap input {
                            width: 100%;
                            height: 32px;
                            border: 1px solid #cbd5e1;
                            border-radius: 6px;
                            padding: 4px 10px;
                            font-size: 13px;
                        }
                        .cc-empty-filter {
                            display: none;
                            text-align: center;
                            color: #64748b;
                            padding: 18px 8px;
                            font-size: 12px;
                        }
                    </style>
                    <div class="mb-2 p-2 rounded" style="background:#eff6ff; border:1px solid #bfdbfe;">
                        <div class="text-muted text-uppercase" style="font-size:10px; font-weight:700;">${__(
                            "City path",
                        )}</div>
                        <div style="font-weight:800; color:#0f172a;">${frappe.utils.escape_html(path_bits)}</div>
                        <div class="text-muted small mt-1">${__(
                            "Pick containers only. Routes sync from submitted trip Project Waybills for each container. Contract priced: {0}",
                            [(rated_types || []).join(", ") || "-"],
                        )}</div>
                    </div>
                    <div class="cc-search-wrap">
                        <input type="text" class="cc-search form-control" placeholder="${__(
                            "Search container number",
                        )}" autocomplete="off" />
                    </div>
                    <div class="d-flex justify-content-between align-items-center mb-2">
                        <div class="text-muted small">${__(
                            "One chargeable waybill per container (or update open chargeable).",
                        )}</div>
                        <div>
                            <button type="button" class="btn btn-xs btn-default cc-select-ready">${__(
                                "Select Ready",
                            )}</button>
                            <button type="button" class="btn btn-xs btn-default cc-select-all">${__(
                                "Select All",
                            )}</button>
                            <button type="button" class="btn btn-xs btn-default cc-clear">${__(
                                "Clear",
                            )}</button>
                        </div>
                    </div>
                    <div class="pwb-container-grid">${cards}</div>
                    <div class="cc-empty-filter">${__("No containers match this search.")}</div>
                    <div class="mt-3">
                        <label class="checkbox">
                            <input type="checkbox" class="cc-submit" />
                            ${__("Submit after create")}
                        </label>
                    </div>
                `,
            },
        ],
        primary_action_label: __("Create"),
        secondary_action_label: __("Back"),
        secondary_action() {
            dialog.hide();
            open_container_chargeable_method_dialog(frm, ctx, city_opt);
        },
        primary_action() {
            const selected_containers = [];
            dialog.$wrapper.find(".pwb-container-card.active").each(function () {
                const value = ($(this).attr("data-container") || "").trim();
                if (!value) return;
                selected_containers.push(value);
            });
            if (!selected_containers.length) {
                frappe.msgprint(__("Select at least one container."));
                return;
            }
            const do_submit = dialog.$wrapper.find(".cc-submit").is(":checked") ? 1 : 0;
            dialog.hide();
            confirm_container_chargeable_create(
                frm,
                selected_containers,
                do_submit,
                city_opt,
                [],
            );
        },
    });

    function visible_container_cards() {
        return dialog.$wrapper.find(".pwb-container-card").not(".is-filtered-out");
    }

    function apply_container_search() {
        const q = (dialog.$wrapper.find(".cc-search").val() || "").trim().toUpperCase();
        let visible = 0;
        dialog.$wrapper.find(".pwb-container-card").each(function () {
            const number = (($(this).attr("data-container") || "") + "").toUpperCase();
            const match = !q || number.indexOf(q) !== -1;
            $(this).toggleClass("is-filtered-out", !match);
            if (match) visible += 1;
        });
        dialog.$wrapper.find(".cc-empty-filter").toggle(visible === 0);
        dialog.$wrapper.find(".pwb-container-grid").toggle(visible > 0);
    }

    dialog.$wrapper.on("click", ".pwb-container-card", function () {
        $(this).toggleClass("active");
    });
    dialog.$wrapper.on("input", ".cc-search", apply_container_search);
    dialog.$wrapper.on("click", ".cc-select-ready", function () {
        visible_container_cards().removeClass("active");
        visible_container_cards().filter('[data-has-rate="1"]').addClass("active");
    });
    dialog.$wrapper.on("click", ".cc-select-all", function () {
        visible_container_cards().addClass("active");
    });
    dialog.$wrapper.on("click", ".cc-clear", function () {
        visible_container_cards().removeClass("active");
    });
    dialog.show();
    setTimeout(() => {
        dialog.$wrapper.find(".cc-search").trigger("focus");
    }, 200);
}

function format_container_chargeable_skip(s) {
    const container = frappe.utils.escape_html(s.container || "");
    const reason = (s.reason || "").trim();
    if ((reason === "open" || reason === "already_open") && s.waybill) {
        const link = frappe.utils.get_form_link("Project Waybill", s.waybill, true);
        return `${container} (${__("already open")}: ${link})`;
    }
    return `${container} (${frappe.utils.escape_html(reason || "")})`;
}

function format_container_chargeable_updated(row) {
    const container = frappe.utils.escape_html(row.container || "");
    const link = row.waybill
        ? frappe.utils.get_form_link("Project Waybill", row.waybill, true)
        : "-";
    const added = cint(row.routes_added);
    const price = row.path_price_updated ? ` · ${__("path/price updated")}` : "";
    return `${container} → ${link} (+${added} ${__("routes")}${price})`;
}

function confirm_container_chargeable_create(frm, containers, submit, city_opt, open_updates) {
    const updates = open_updates || [];
    if (!updates.length) {
        run_container_chargeable_create(frm, containers, submit, city_opt, 0);
        return;
    }

    const lines = updates
        .map((row) => {
            const wb = frappe.utils.escape_html(row.waybill || "");
            const booking = row.booking
                ? ` (${frappe.utils.escape_html(row.booking)})`
                : "";
            return `<li><b>${frappe.utils.escape_html(row.container || "")}</b> → ${wb}${booking}</li>`;
        })
        .join("");

    const confirm_dialog = new frappe.ui.Dialog({
        title: __("Open Chargeable Will Be Updated"),
        fields: [
            {
                fieldtype: "HTML",
                fieldname: "msg",
                options: `
                    <div class="mb-2">
                        ${__(
                            "These containers already have an open chargeable waybill. Continuing will merge routes from submitted trip Project Waybills for this booking into that waybill instead of creating a new one.",
                        )}
                    </div>
                    <ul class="mb-3 pl-3">${lines}</ul>
                `,
            },
            {
                fieldname: "update_path_price",
                label: __("Also update city path / price on the open chargeable"),
                fieldtype: "Check",
                default: 0,
            },
        ],
        primary_action_label: __("Update Open Chargeable"),
        primary_action(values) {
            confirm_dialog.hide();
            run_container_chargeable_create(
                frm,
                containers,
                submit,
                city_opt,
                cint(values.update_path_price),
            );
        },
        secondary_action_label: __("Cancel"),
        secondary_action() {
            confirm_dialog.hide();
        },
    });
    confirm_dialog.show();
}

function run_container_chargeable_create(frm, containers, submit, city_opt, update_path_price) {
    if (!city_opt || !(city_opt.route || "").trim()) {
        frappe.msgprint(__("Select a city path from the contract."));
        return;
    }
    frappe.call({
        method: "fleeto.api.monthly_chargeable.create_container_chargeable_waybills",
        args: {
            sales_order: frm.doc.name,
            city_path: city_opt.route,
            trip_category: city_opt.trip_category,
            operation_type: city_opt.operation_type,
            containers,
            submit: cint(submit),
            update_path_price: cint(update_path_price),
        },
        freeze: true,
        freeze_message: __("Creating / updating chargeable waybills..."),
        callback(res) {
            const out = res.message || {};
            const created = out.created || [];
            const updated = out.updated || [];
            const skipped = out.skipped || [];
            const parts = [];
            if (created.length) {
                parts.push(__("Created {0} chargeable waybill(s).", [created.length]));
            }
            if (updated.length) {
                parts.push(
                    __("Updated {0}: {1}", [
                        updated.length,
                        updated.map(format_container_chargeable_updated).join(", "),
                    ]),
                );
            }
            if (skipped.length) {
                parts.push(
                    __("Skipped {0}: {1}", [
                        skipped.length,
                        skipped.map(format_container_chargeable_skip).join(", "),
                    ]),
                );
            }
            if (!parts.length) {
                parts.push(__("No chargeable waybills were created or updated."));
            }
            frappe.msgprint({
                title: __("Container Chargeable"),
                indicator: created.length || updated.length ? "green" : "orange",
                message: parts.join("<br>"),
            });
            if (updated.length === 1 && !created.length) {
                frappe.set_route("Form", "Project Waybill", updated[0].waybill);
            } else if (created.length === 1 && !updated.length) {
                frappe.set_route("Form", "Project Waybill", created[0]);
            } else if (created.length + updated.length > 1) {
                frappe.route_options = {
                    project: frm.doc.custom_booking_project || frm.doc.project,
                    waybill_type: "Chargeable",
                };
                frappe.set_route("List", "Project Waybill");
            }
        },
    });
}
