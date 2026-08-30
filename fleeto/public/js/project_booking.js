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
            // Clear cached copy in locals to guarantee fresh server data
            if (locals[frm.doctype] && locals[frm.doctype][frm.doc.name]) {
                delete locals[frm.doctype][frm.doc.name];
            }

            // Fetch fresh document state directly from the database
            frappe.db.get_doc(frm.doctype, frm.doc.name).then(fresh_doc => {
                // 1. Filter out routes where is_waybill is checked
                const raw_route_rows = fresh_doc.custom_route_details || [];
                const route_rows = raw_route_rows.filter(r => !cint(r.is_waybill || r.custom_is_waybill));

                // Guard: Stop execution if all routes are already converted
                if (raw_route_rows.length > 0 && route_rows.length === 0) {
                    frappe.msgprint({
                        title: __('Cannot Create Waybill'),
                        indicator: 'orange',
                        message: __('All route details in this document have already been converted to Waybills.')
                    });
                    return;
                }

                frappe.model.with_doctype('Project Waybill', function () {
                    let waybill = frappe.model.get_new_doc('Project Waybill');

                    // 2. Map Parent Fields from fresh_doc
                    waybill.customer = fresh_doc.customer;
                    waybill.company = fresh_doc.company;
                    waybill.project = fresh_doc.custom_booking_project || fresh_doc.project || "";
                    waybill.customer_po = fresh_doc.custom_order_number_or_cro_number || fresh_doc.po_no || "";
                    waybill.posting_date = fresh_doc.transaction_date || frappe.datetime.now_date();
                    waybill.booking_number = fresh_doc.name;
                    waybill.operation_type = fresh_doc.custom_operation_type ? fresh_doc.custom_operation_type.toUpperCase() : null;

                    // Totals
                    waybill.container_qty = cint(fresh_doc.custom_container_qty || fresh_doc.container_qty || 0);
                    waybill.total_trip_km = flt(fresh_doc.custom_total_trip_km || fresh_doc.total_trip_km || 0);
                    waybill.total_diesel_cost = flt(fresh_doc.custom_total_diesel_cost || fresh_doc.total_diesel_cost || 0);
                    waybill.total_trip_amount = flt(fresh_doc.custom_total_trip_amount || fresh_doc.total_trip_amount || 0);
                    waybill.legs = flt(fresh_doc.custom_legs || fresh_doc.legs || 0);

                    // 3. Map Route Details Child Table (Filtered)
                    waybill.route_details = [];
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
                        });
                    } else {
                        waybill.loading_location = "";
                        waybill.delivery_location = "";
                    }

                    // 4. Map Containers Child Table (Filtered)
                    const raw_container_rows = fresh_doc.custom_containers || [];
                    const container_rows = raw_container_rows.filter(c => !cint(c.is_waybill || c.custom_is_waybill));
                    
                    waybill.containers = [];
                    if (container_rows.length > 0) {
                        container_rows.forEach(c => {
                            let child = frappe.model.add_child(waybill, 'Waybill Container', 'containers');
                            child.container_number = c.container_no || c.container_number || "";
                            child.container_type = c.container_type || "20DC";
                            child.container_weight = cint(c.container_weight || 1000);
                        });
                    }

                    // 5. Map Operations Table
                    if (fresh_doc.custom_operation_template) {
                        let child = frappe.model.add_child(waybill, 'Operations Table', 'operations');
                        child.operation_template = fresh_doc.custom_operation_template || "";
                    }

                    frappe.set_route('Form', 'Project Waybill', waybill.name);
                });
            });
        }, __('Create'));
    }

        setup_cro_search_autocomplete(frm)

        render_waybill_activity_progress(frm);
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
    custom_total_routes(frm) {
        render_route_progress_bar(frm);
    },
    
    custom_completed_routes(frm) {
        render_route_progress_bar(frm);
    }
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

// async function render_waybill_activity_progress(frm) {
//     const booking_no = frm.doc.booking_number || frm.doc.name;
//     const route_details = frm.doc.custom_route_details || [];

//     // Base items from the child table
//     const items = route_details
//         .filter(r => r.project_route || r.route_name || r.activity)
//         .map(r => ({
//             route: r.route_name || r.project_route || '-',
//             activity: r.activity || '-',
//             waybill_id: null,
//             status: 'Pending',
//             docstatus: 0,
//             driver_name: '-',
//             vehicle: '-',
//             transporter: '-',
//             container_qty: 0,
//             containers: []
//         }));

//     let waybills = [];

//     // 1. Fetch non-cancelled Waybills via Python API (bypasses permission locks)
//     if (!frm.is_new() && booking_no) {
//         try {
//             const response = await frappe.call({
//                 method: 'fleeto.api.project_booking.get_waybill_progress_details', // <-- UPDATE YOUR PYTHON PATH HERE
//                 args: {
//                     booking_number: booking_no
//                 }
//             });

//             waybills = response.message || [];

//             // 2. Map fetched waybills to child table rows by sequence
//             items.forEach((item, idx) => {
//                 const matchedWb = waybills[idx];
//                 if (matchedWb) {
//                     item.waybill_id = matchedWb.name;
//                     item.status = matchedWb.status || (matchedWb.docstatus === 1 ? 'Submitted' : 'Draft');
//                     item.docstatus = matchedWb.docstatus;
//                     item.driver_name = matchedWb.driver_name || '-';
//                     item.vehicle = matchedWb.vehicle || '-';
//                     item.transporter = matchedWb.transporter || '-';
//                     item.container_qty = matchedWb.container_qty || 0;
//                     item.containers = matchedWb.containers || [];
//                 }
//             });
//         } catch (e) {
//             console.error('Error fetching Project Waybills:', e);
//         }
//     }

//     // 3. Count completion ONLY when status is explicitly 'Delivered'
//     const total = items.length;
//     const completed = items.filter(item => {
//         const st = (item.status || '').trim().toLowerCase();
//         return st === 'delivered';
//     }).length;

//     let percent = 0;
//     if (total > 0) {
//         percent = Math.min(100, Math.round((completed / total) * 100));
//     }

//     // 4. Determine overall status matching backend logic
//     let barColor = "#8d99a6"; // Default Pending (Grey)
//     let statusLabel = "Pending";

//     if (total > 0 && completed >= total) {
//         barColor = "#28a745"; // Delivered / Completed (Green)
//         statusLabel = "Delivered";
//     } else if (waybills.length > 0 || completed > 0) {
//         barColor = "#ffa00a"; // Work In Progress (Orange)
//         statusLabel = "Work In Progress";
//     }

//     // Status badge styling helper
//     const getBadgeStyle = (status) => {
//         const st = (status || '').toLowerCase();
//         if (st === 'delivered') {
//             return { bg: '#eaf7ed', color: '#28a745', border: '#c3e6cb' }; // Green
//         } else if (['in transit', 'wip', 'work in progress', 'open', 'submitted'].includes(st)) {
//             return { bg: '#fff8e6', color: '#ffa00a', border: '#ffeeba' }; // Orange
//         } else if (['cancelled', 'rejected'].includes(st)) {
//             return { bg: '#fde8e8', color: '#e24c4c', border: '#f5c6cb' }; // Red
//         }
//         return { bg: '#f0f4f8', color: '#6c757d', border: '#d1d8dd' }; // Neutral / Draft / Pending
//     };

//     // 5. Build HTML table rows
//     let rowsHtml = items.map((item, idx) => {
//         const badge = getBadgeStyle(item.status);
//         const waybillCell = item.waybill_id
//             ? `<a href="/app/project-waybill/${encodeURIComponent(item.waybill_id)}" style="font-weight: 600; text-decoration: none;">${frappe.utils.escape_html(item.waybill_id)}</a>`
//             : `<span style="color: var(--text-muted); font-style: italic;">Not Generated</span>`;

//         // Render Container Badges (Number + Type)
//         const containersHtml = item.containers.length > 0
//             ? item.containers.map(c => {
//                 const label = c.type ? `${c.number} (${c.type})` : c.number;
//                 return `<span style="display: inline-block; font-size: 10px; margin: 1px 2px; padding: 2px 6px; border-radius: 3px; background: #eef2f7; border: 1px solid #d8e2ec; white-space: nowrap;">${frappe.utils.escape_html(label)}</span>`;
//             }).join(' ')
//             : '<span style="color: var(--text-muted);">-</span>';

//         return `
//             <tr style="border-bottom: 1px solid var(--border-color, #ebeff2);">
//                 <td style="padding: 6px 8px; text-align: center; color: var(--text-muted); width: 30px;">${idx + 1}</td>
//                 <td style="padding: 6px 8px; font-weight: 500;">${frappe.utils.escape_html(item.route)}</td>
//                 <td style="padding: 6px 8px; color: var(--text-color); font-weight: 500;">
//                     <span style="display: inline-block; font-size: 11px; padding: 2px 8px; border-radius: 3px; background: var(--bg-light-gray, #f0f4f8); border: 1px solid var(--border-color, #d1d8dd);">
//                         ${frappe.utils.escape_html(item.activity)}
//                     </span>
//                 </td>
//                 <td style="padding: 6px 8px;">${waybillCell}</td>
//                 <td style="padding: 6px 8px;">${frappe.utils.escape_html(item.driver_name)}</td>
//                 <td style="padding: 6px 8px;">${frappe.utils.escape_html(item.vehicle)}</td>
//                 <td style="padding: 6px 8px;">${frappe.utils.escape_html(item.transporter)}</td>
//                 <td style="padding: 6px 8px; text-align: center; width: 60px;">${item.waybill_id ? item.container_qty : '-'}</td>
//                 <td style="padding: 6px 8px; max-width: 180px;">${containersHtml}</td>
//                 <td style="padding: 6px 8px; width: 110px;">
//                     <span style="display: inline-block; font-size: 11px; padding: 2px 8px; border-radius: 4px; background: ${badge.bg}; color: ${badge.color}; border: 1px solid ${badge.border}; font-weight: 600;">
//                         ${frappe.utils.escape_html(item.status)}
//                     </span>
//                 </td>
//             </tr>
//         `;
//     }).join('');

//     // 6. Render Full Component
//     const html = `
//         <div style="margin: 8px 0; font-family: inherit;">
//             <!-- Progress Bar -->
//             <div style="display: flex; justify-content: space-between; margin-bottom: 6px; font-weight: 500; font-size: 13px;">
//                 <span>Activity Progress: <b>${completed}</b> / <b>${total}</b> Delivered</span>
//                 <span style="color: ${barColor}; font-weight: 600;">${percent}% (${statusLabel})</span>
//             </div>
//             <div style="background-color: #ebf0f5; border-radius: 6px; height: 10px; width: 100%; overflow: hidden; box-shadow: inset 0 1px 2px rgba(0,0,0,0.05); margin-bottom: 10px;">
//                 <div style="background-color: ${barColor}; width: ${percent}%; height: 100%; transition: width 0.4s ease; border-radius: 6px;"></div>
//             </div>

//             <!-- Table -->
//             ${items.length ? `
//                 <div style="max-height: 260px; overflow-y: auto; overflow-x: auto; border: 1px solid var(--border-color, #d1d8dd); border-radius: 6px;">
//                     <table style="width: 100%; min-width: 900px; font-size: 12px; border-collapse: collapse;">
//                         <thead style="background: var(--table-header-bg, #f8f9fa); position: sticky; top: 0; z-index: 1;">
//                             <tr style="border-bottom: 1px solid var(--border-color, #d1d8dd);">
//                                 <th style="padding: 6px 8px; text-align: center; width: 30px;">#</th>
//                                 <th style="padding: 6px 8px; text-align: left;">Route</th>
//                                 <th style="padding: 6px 8px; text-align: left;">Activity</th>
//                                 <th style="padding: 6px 8px; text-align: left;">Project Waybill ID</th>
//                                 <th style="padding: 6px 8px; text-align: left;">Driver</th>
//                                 <th style="padding: 6px 8px; text-align: left;">Vehicle</th>
//                                 <th style="padding: 6px 8px; text-align: left;">Transporter</th>
//                                 <th style="padding: 6px 8px; text-align: center; width: 60px;">Qty</th>
//                                 <th style="padding: 6px 8px; text-align: left;">Containers (Type)</th>
//                                 <th style="padding: 6px 8px; text-align: left; width: 110px;">Status</th>
//                             </tr>
//                         </thead>
//                         <tbody>${rowsHtml}</tbody>
//                     </table>
//                 </div>
//             ` : `
//                 <div style="padding: 8px; text-align: center; color: var(--text-muted); font-size: 12px; border: 1px dashed var(--border-color, #d1d8dd); border-radius: 4px;">
//                     No routes found in Route Details.
//                 </div>
//             `}
//         </div>
//     `;

//     const htmlField = frm.get_field('custom_route_progress_html') || frm.get_field('custom_activity_details');
//     if (htmlField) {
//         htmlField.$wrapper.html(html);
//     }

//     // 7. Update Dashboard Headline
//     frm.dashboard.clear_headline();
//     if (total > 0) {
//         const indicatorColor = (completed >= total) ? "green" : (waybills.length > 0 ? "orange" : "gray");
//         frm.dashboard.set_headline(
//             `<b>Activity Progress:</b> ${completed}/${total} delivered (${percent}%)`,
//             indicatorColor
//         );
//     }
// }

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

frappe.ui.form.on('Sales Order', {
    refresh(frm) {
        setup_cro_search_autocomplete(frm);
    },

    custom_container_qty(frm) {
        populate_containers(frm);
    },

    custom_container_type(frm) {
        populate_containers(frm);
    }
});

// 1. CRO Autocomplete & Document Populate Function
function setup_cro_search_autocomplete(frm) {
    if (frm.doc.docstatus !== 0) return;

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

        // On dropdown item click
        $list.on('click', 'a.dropdown-item:not(.disabled)', function(e) {
            e.preventDefault();
            let selectedVal = $(this).data('val');
            let selectedDocName = $(this).data('name');

            $input.val(selectedVal);
            $list.hide();

            frappe.model.with_doc('Sales Order', selectedDocName, async function() {
                let source_doc = frappe.get_doc('Sales Order', selectedDocName);

                // Set flag to prevent populate_containers from wiping rows during set_value
                frm.__is_populating_from_cro = true;

                try {
                    // 1. Set Parent Field Values
                    await frm.set_value({
                        'custom_order_number_or_cro_number': source_doc.custom_order_number_or_cro_number,
                        'customer': source_doc.customer,
                        'custom_booking_project': source_doc.custom_booking_project || source_doc.project,
                        'custom_operation_template': source_doc.custom_operation_template,
                        'custom_operation_type': source_doc.custom_operation_type,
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
                        if (typeof calculate_booking_route_totals === 'function') {
                            calculate_booking_route_totals(frm);
                        }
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
                            let container_val = c.container_number || c.container_no || '';
                            row.container_type = c.container_type;
                            row.container_number = container_val;
                            row.container_no = container_val;
                        });
                        frm.refresh_field("custom_containers");
                    }

                    frappe.show_alert({
                        message: __("Values populated from Sales Order {0}", [selectedDocName]),
                        indicator: "green"
                    });
                } finally {
                    frm.__is_populating_from_cro = false;
                }
            });
        });

        $(document).on('click', function(e) {
            if (!$(e.target).closest(field_wrapper).length) {
                $list.hide();
            }
        });
    });
}

// 2. Dynamic Container Table Handler
function populate_containers(frm) {
    if (frm.__is_populating_from_cro) return;

    const type = frm.doc.custom_container_type;
    const qty = cint(frm.doc.custom_container_qty);
    const current_rows = frm.doc.custom_containers || [];

    if (qty > current_rows.length) {
        for (let i = current_rows.length; i < qty; i++) {
            let row = frm.add_child("custom_containers");
            row.container_type = type || '';
        }
    } else if (qty < current_rows.length) {
        frm.doc.custom_containers = current_rows.slice(0, qty);
    }

    // Assign container_type to existing rows that lack one
    (frm.doc.custom_containers || []).forEach(row => {
        if (!row.container_type && type) {
            row.container_type = type;
        }
    });

    frm.refresh_field("custom_containers");
}