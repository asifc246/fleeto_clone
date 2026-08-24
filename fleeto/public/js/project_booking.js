frappe.ui.form.on("Sales Order", {
    onload(frm){
        set_fleet_queries(frm);
    },
    setup(frm) {
        frm.set_query("custom_transporter", function () {
            return {
                filters: {
                    is_transporter: 1,
                },
            };
        });
    },

    refresh(frm) {
        if (frm.doc.docstatus === 0) {
            calculate_booking_route_totals(frm);
        }
        render_custom_trip_expenses_html(frm);
        render_activity_details(frm);

        if (frm.doc.docstatus === 1) {
            // Remove any standard or previously rendered button under the 'Create' menu
            frm.page.remove_inner_button(__('Project Waybill'), __('Create'));

            frm.add_custom_button(__('Project Waybill'), function () {
                frappe.model.with_doctype('Project Waybill', function () {
                    let waybill = frappe.model.get_new_doc('Project Waybill');

                    // 1. Map Parent Fields
                    waybill.customer = frm.doc.customer;
                    waybill.company = frm.doc.company;
                    waybill.project = frm.doc.custom_booking_project || frm.doc.project || "";
                    waybill.customer_po = frm.doc.custom_order_number_or_cro_number || frm.doc.po_no || "";
                    waybill.posting_date = frm.doc.transaction_date || frappe.datetime.now_date();
                    waybill.booking_number = frm.doc.name

                    // Totals
                    waybill.container_qty = cint(frm.doc.custom_container_qty || frm.doc.container_qty || 0);
                    waybill.total_trip_km = flt(frm.doc.custom_total_trip_km || frm.doc.total_trip_km || 0);
                    waybill.total_diesel_cost = flt(frm.doc.custom_total_diesel_cost || frm.doc.total_diesel_cost || 0);
                    waybill.total_trip_amount = flt(frm.doc.custom_total_trip_amount || frm.doc.total_trip_amount || 0);
                    waybill.legs = flt(frm.doc.custom_legs || frm.doc.legs || 0);

                    // 2. Map Route Details Child Table
                    const route_rows = frm.doc.custom_route_details || [];
                    if (route_rows.length > 0) {
                        waybill.loading_location = route_rows[0].loading || "";
                        waybill.delivery_location = route_rows[route_rows.length - 1].off_loading || "";

                        waybill.route_details = [];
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
                        });
                    }

                    // 3. Map Containers Child Table
                    const container_rows = frm.doc.custom_containers || [];
                    if (container_rows.length > 0) {
                        waybill.containers = [];
                        container_rows.forEach(c => {
                            let child = frappe.model.add_child(waybill, 'Waybill Container', 'containers');
                            child.container_number = c.container_no || c.container_number || "";
                            child.container_type = c.container_type || "20DC";
                            child.container_weight = cint(c.container_weight || 1000);
                        });
                    }

                    if (frm.doc.custom_operation_template) {
                        
                            let child = frappe.model.add_child(waybill, 'Operations Table', 'operations');
                            child.operation_template = frm.doc.custom_operation_template || "";
                    }

                    frappe.set_route('Form', 'Project Waybill', waybill.name);
                });
            }, __('Create'));
        }

        if (frm.doc.docstatus === 0) {
            let html_field_name = 'custom_order_number';
            if (!frm.fields_dict[html_field_name]) return;

            let field_wrapper = frm.fields_dict[html_field_name].$wrapper;
            field_wrapper.empty();

            let html = `
                <div class="frappe-control" style="position: relative;">
                    <div class="form-group">
                        <div class="clearfix">
                            <label class="control-label text-muted small">Previous Order / CRO Numbers</label>
                        </div>
                        <div class="control-input-wrapper">
                            <div class="control-input position-relative">
                                <input type="text" id="cro_search_input" class="form-control font-size-sm" placeholder="Type or click to select Order / CRO number..." autocomplete="off">
                                <ul id="cro_suggestions" class="dropdown-menu shadow-sm" style="width: 100%; max-height: 220px; overflow-y: auto; display: none; position: absolute; z-index: 1000;"></ul>
                            </div>
                        </div>
                    </div>
                </div>
            `;
            field_wrapper.html(html);

            let $input = field_wrapper.find('#cro_search_input');
            let $list = field_wrapper.find('#cro_suggestions');

            frappe.db.get_list('Sales Order', {
                fields: ['name', 'custom_order_number_or_cro_number'],
                filters: [
                    ['name', '!=', frm.doc.name || ''],
                    ['custom_order_number_or_cro_number', 'is', 'set']
                ],
                order_by: 'creation desc',
                limit: 50
            }).then(records => {
                function renderList(query = '') {
                    $list.empty();

                    let filtered = records.filter(r => {
                        let val = (r.custom_order_number_or_cro_number || '').toLowerCase();
                        let name = (r.name || '').toLowerCase();
                        return val.includes(query.toLowerCase()) || name.includes(query.toLowerCase());
                    });

                    if (!filtered.length) {
                        $list.append('<li class="dropdown-item text-muted disabled">No matching Order/CRO records</li>');
                    } else {
                        filtered.forEach(r => {
                            $list.append(`
                                <li>
                                    <a class="dropdown-item py-1" href="javascript:void(0);" data-val="${r.custom_order_number_or_cro_number}" data-name="${r.name}" style="display: flex; justify-content: space-between; align-items: center;">
                                        <span><strong>Order Number:</strong> ${r.custom_order_number_or_cro_number}</span>
                                        <span class="text-muted small">(${r.name})</span>
                                    </a>
                                </li>
                            `);
                        });
                    }
                    $list.show();
                }

                $input.on('focus click', function() {
                    renderList($(this).val());
                });

                $input.on('input', function() {
                    renderList($(this).val());
                });

                // On selection, populate all matching values from the selected Sales Order
                $list.on('click', 'a.dropdown-item:not(.disabled)', function(e) {
                    e.preventDefault();
                    let selectedVal = $(this).data('val');
                    let selectedDocName = $(this).data('name');

                    $input.val(selectedVal);
                    $list.hide();

                    frappe.model.with_doc('Sales Order', selectedDocName, function() {
                        let source_doc = frappe.get_doc('Sales Order', selectedDocName);

                        // 1. Set Parent Field Values
                        frm.set_value({
                            'custom_order_number_or_cro_number': source_doc.custom_order_number_or_cro_number,
                            'customer': source_doc.customer,
                            'custom_booking_project': source_doc.custom_booking_project || source_doc.project,
                            'custom_operation_template': source_doc.custom_operation_template,
                            'custom_container_type': source_doc.custom_container_type,
                            'custom_container_qty': source_doc.custom_container_qty,
                            'custom_transporter': source_doc.custom_transporter
                        });

                        // 2. Populate Route Details Child Table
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
                            calculate_booking_route_totals(frm);
                        }

                        // 3. Populate Items Child Table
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

                        // 4. Populate Container Child Table
                        if (source_doc.custom_containers && source_doc.custom_containers.length > 0) {
                            frm.clear_table("custom_containers");
                            source_doc.custom_containers.forEach(c => {
                                let row = frm.add_child("custom_containers");
                                row.container_type = c.container_type;
                                row.container_no = c.container_no;
                            });
                            frm.refresh_field("custom_containers");
                        }

                        frappe.show_alert({
                            message: __("Values populated from Sales Order {0}", [selectedDocName]),
                            indicator: "green"
                        });
                    });
                });

                $(document).on('click', function(e) {
                    if (!$(e.target).closest(field_wrapper).length) {
                        $list.hide();
                    }
                });
            });
        }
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
        if (frm.doc.custom_operation_template && !frm.doc.custom_booking_project) {
            frm.trigger("custom_operation_template");
        }
    },

    custom_container_type(frm) {
        populate_containers(frm);
    },

    custom_container_qty(frm) {
        populate_containers(frm);
    },

    custom_route_details_add(frm) {
        calculate_booking_route_totals(frm);
        render_activity_details(frm);
    },

    custom_route_details_remove(frm) {
        calculate_booking_route_totals(frm);
        render_activity_details(frm);
    },

    customer: function(frm) {
        if (!frm.doc.customer) {
            frm.clear_table('items');
            frm.refresh_field('items');
            return;
        }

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
    },
    
    custom_transporter(frm) {
        calculate_booking_route_totals(frm);
    },
});

frappe.ui.form.on("Booking Route Details", {
    project_route(frm, cdt, cdn) {
        let row = locals[cdt][cdn];
        if (!row.project_route) {
            clear_booking_route_row(frm, cdt, cdn);
            return;
        }

        const project_val = frm.doc.custom_booking_project || frm.doc.project || "";

        if (project_val) {
            frappe.call({
                method: "fleeto.api.project_route.get_project_route_rates",
                args: {
                    project: project_val,
                    transport_route: row.project_route,
                },
                callback(r) {
                    const rates = r.message || {};
                    apply_booking_rates_to_row(frm, cdt, cdn, rates);
                },
            });
        } else {
            frappe.db.get_value(
                "Transport Route",
                row.project_route,
                ["route_name", "activity", "loading", "off_loading", "route_type"],
                (rates) => {
                    apply_booking_rates_to_row(frm, cdt, cdn, rates || {});
                }
            );
        }

        render_activity_details(frm);
    },

    activity(frm) {
        render_activity_details(frm);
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
});

function apply_booking_rates_to_row(frm, cdt, cdn, rates) {
    let row = locals[cdt][cdn];
    row.route_name = rates.route_name || "";
    row.activity = rates.activity || "";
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

function populate_containers(frm) {
    const type = frm.doc.custom_container_type;
    const qty = parseInt(frm.doc.custom_container_qty, 10);

    if (type && qty > 0) {
        frm.clear_table("custom_containers");

        for (let i = 0; i < qty; i++) {
            let row = frm.add_child("custom_containers");
            row.container_type = type;
        }

        frm.refresh_field("custom_containers");
    }
}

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
	if (frm.doc.docstatus === 1) {
		return;
	}

	frm.set_query("project_route", "custom_route_details", () => {
		if (!frm.doc.custom_booking_project) {
			return { filters: { name: ["in", []] } };
		}
		return {
			query: "fleeto.api.project_route.waybill_route_query",
			filters: { project: frm.doc.custom_booking_project },
		};
	});
}