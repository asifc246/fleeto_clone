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
    "Live Loading"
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
    "Live Loading"
];


	
	frappe.ui.form.on("Project Waybill", {
		onload(frm) {
			// ONLY auto-populate defaults and sync scope on BRAND NEW docs.
			// Running these on existing docs fires async DB calls that overwrite values post-save.
			if (frm.is_new()) {
				if (!frm.doc.company) {
					frm.set_value("company", frappe.defaults.get_user_default("Company"));
				}
				if (frm.doc.project) {
					sync_customer_from_assignment(frm);
				} else if (frm.doc.customer) {
					sync_project_from_assignment(frm);
				}
				if (frm.doc.vehicle && !frm.doc.driver) {
					set_driver_from_vehicle(frm);
				} else if (frm.doc.driver && !frm.doc.vehicle) {
					set_vehicle_from_driver(frm);
				}
				if (frm.doc.project) {
					sync_allow_branch_deliveries_from_project(frm);
					sync_custom_calculation_from_project(frm);
					sync_invoicing_status_from_project(frm);
				}
			} else {
				// For existing docs, just load the calculation setting into memory without touching fields
				sync_custom_calculation_from_project(frm);
			}

			set_fleet_queries(frm);
			apply_project_field_visibility(frm);

			if (frm.doc.docstatus === 1) {
            setup_unlock_button(frm)
            apply_grid_controls(frm);
            lock_submitted_child_rows(frm, 'containers');
            lock_submitted_child_rows(frm, 'route_details'); // replace with your actual fieldname
        }
		},

		setup(frm) {
			frm.flags = frm.flags || {};
			frm.flags.route_validation_done = false;
			frm.flags.container_validation_done = false;
			frm.flags.route_validation_in_progress = false;
		},

		refresh(frm) {
			if (frm.doc.docstatus === 0 && (frm.doc.status || "").trim() !== "Create") {
				silent_set_value(frm, "status", "Create");
			}

			// Only recalculate totals quietly if doc is editable
			if (frm.doc.docstatus === 0) {
				calculate_trip_totals_silent(frm);
			}

			setup_trip_expense_actions(frm);
			set_fleet_queries(frm);
			setup_way_bill_status_ui(frm);
			setup_waybill_cancel_ui(frm);
			fleeto.way_bill.set_form_indicator(frm);
			frm.toggle_display("truck_driver_assign", frm.doc.docstatus === 1);
			render_trip_expenses_html(frm);
			update_activity_options(frm);
			setup_activity_tooltips(frm);
			load_activity_descriptions(frm, function () {
            setup_activity_tooltips(frm);
            update_all_row_tooltips(frm);
        });

			frm.flags = frm.flags || {};
			frm.flags.route_validation_done = false;
			frm.flags.container_validation_done = false;
			frm.flags.route_validation_in_progress = false;

			if (frm.doc.docstatus === 0) {
				setup_sales_order_search(frm);
			}
			apply_project_field_visibility(frm);

			// Guarantee the form remains clean on refresh for saved documents
			if (!frm.is_new()) {
				frm.doc.__unsaved = 0;
				frm.page.clear_indicator();
			}

			frm.fields_dict['containers'].grid.wrapper.on(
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
            setup_unlock_button(frm)
            apply_grid_controls(frm);
            lock_submitted_child_rows(frm, 'containers');
            lock_submitted_child_rows(frm, 'route_details'); // replace with your actual fieldname
        }
		},

		validate(frm) {
			if (frm.doc.docstatus > 0 || frm.is_submitting || frm.flags.route_validation_done) {
				return;
			}

			return new Promise(async (resolve, reject) => {
				try {
					let is_enabled = await frappe.db.get_single_value('Fleeto Settings', 'waybill_route_container_filter');
					if (!cint(is_enabled)) {
						frm.flags.route_validation_done = true;
						return resolve();
					}

					let routes = frm.doc.route_details || [];
					let containers = frm.doc.containers || [];
					const outcome = await handle_route_and_container_filtering(frm, routes, containers);

					if (outcome === 'blocked') {
						frappe.validated = false;
						return reject();
					}

					frm.flags.route_validation_done = true;
					resolve();
				} catch (err) {
					console.error("Error in route/container validation:", err);
					frm.flags.route_validation_done = true;
					resolve();
				}
			});
		},

		before_submit(frm) {
			frm.flags = frm.flags || {};
			frm.flags.route_validation_done = true;
			frm.flags.container_validation_done = true;
		},

		before_cancel(frm) {
			if ((frm.doc.cancel_reason || "").trim()) {
				if (
					(frm.doc.cancel_reason || "").trim() === "Other" &&
					!(frm.doc.cancel_reason_detail || "").trim()
				) {
					frappe.throw(__("Please specify the cancel reason detail."));
				}
				return;
			}

			return new Promise((resolve, reject) => {
				prompt_waybill_cancel_reason(frm)
					.then(() => resolve())
					.catch(() => reject(__("Cancellation cancelled.")));
			});
		},

		route_details_add(frm) {
			if (frm.doc.docstatus === 0) {
				calculate_trip_totals_silent(frm, true);
			}
		},

		route_details_remove(frm) {
			if (frm.doc.docstatus === 0) {
				calculate_trip_totals_silent(frm, true);
			}
		},

		containers_add(frm) {
			update_container_qty(frm);
		},

		containers_remove(frm) {
			update_container_qty(frm);
		},

		route_branch_details_add(frm) {
			if (frm.doc.docstatus === 0) {
				calculate_trip_totals_silent(frm, true);
			}
		},

		route_branch_details_remove(frm) {
			if (frm.doc.docstatus === 0) {
				calculate_trip_totals_silent(frm, true);
			}
		},

		allow_branch_deliveries(frm) {
			clear_branch_deliveries_if_disabled(frm);
		},

		driver(frm) {
			if (frm._fleeto_syncing_fleet) return;
			if (cint(frm.doc.outsource_transport)) {
				set_fleet_queries(frm);
				return;
			}
			set_vehicle_from_driver(frm);
		},

		vehicle(frm) {
			if (frm._fleeto_syncing_fleet) return;
			if (!cint(frm.doc.outsource_transport)) {
				set_driver_from_vehicle(frm);
			} else {
				set_fleet_queries(frm);
			}

			if (frm.doc.vehicle && !frm.doc.transporter) {
				frappe.db.get_value('Vehicle', frm.doc.vehicle, 'custom_transporter')
					.then(r => {
						if (r && r.message && r.message.custom_transporter && frm.doc.transporter !== r.message.custom_transporter) {
							silent_set_value(frm, 'transporter', r.message.custom_transporter);
						}
					});
			}
		},

		outsource_transport(frm) {
			frm._fleeto_syncing_fleet = true;
			frm.set_value("vehicle", "");
			if (cint(frm.doc.outsource_transport)) {
				frm.set_value("truck_driver_assign", "");
			}
			frm._fleeto_syncing_fleet = false;
			set_fleet_queries(frm);
		},

		project(frm) {
			sync_customer_from_assignment(frm, () => {
				if (frm.doc.vehicle) {
					set_driver_from_vehicle(frm);
				} else if (frm.doc.driver) {
					set_vehicle_from_driver(frm);
				}
				set_fleet_queries(frm);
				clear_invalid_project_routes(frm);
				sync_allow_branch_deliveries_from_project(frm);
				sync_custom_calculation_from_project(frm);
				sync_invoicing_status_from_project(frm);
			});

			apply_project_field_visibility(frm);
		},

		customer(frm) {
			if (frm._fleeto_syncing_scope) return;
			sync_project_from_assignment(frm, () => {
				if (frm.doc.vehicle) {
					set_driver_from_vehicle(frm);
				} else if (frm.doc.driver) {
					set_vehicle_from_driver(frm);
				}
				set_fleet_queries(frm);
				sync_custom_calculation_from_project(frm);
				sync_invoicing_status_from_project(frm);
			});
		},

		company(frm) {
			if (frm.doc.project) {
				sync_customer_from_assignment(frm, () => {
					set_fleet_queries(frm);
				});
				return;
			}
			if (frm.doc.customer) {
				sync_project_from_assignment(frm, () => {
					set_fleet_queries(frm);
				});
				return;
			}
			clear_fleet_if_scope_incomplete(frm);
			if (frm.doc.vehicle) {
				set_driver_from_vehicle(frm);
			} else if (frm.doc.driver) {
				set_vehicle_from_driver(frm);
			}
			set_fleet_queries(frm);
		},

		operation_template(frm) {
			if (!frm.doc.operation_template) {
				frm.clear_table("route_details");
				frm.refresh_field("route_details");
				calculate_booking_route_totals(frm);
				return;
			}

			const project_val = frm.doc.custom_booking_project || frm.doc.project || "";

			frappe.call({
				method: "fleeto.api.project_booking.get_operation_template_route_details",
				args: {
					operation_template: frm.doc.operation_template,
					project: project_val,
					custom_booking_project: project_val,
				},
				freeze: true,
				freeze_message: __("Loading routes from Operation Template..."),
				callback(r) {
					const routes = r.message || [];
					frm.clear_table("route_details");

					routes.forEach((route) => {
						const row = frm.add_child("route_details");
						row.route_master = route.project_route;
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

					frm.refresh_field("route_details");
					calculate_booking_route_totals(frm);
				},
			});
		},
		truck_qty: function(frm) {
        	generate_material_rows(frm);
    	},
		weight: function(frm) {
			generate_material_rows(frm);
		},
		material: function(frm) {
			generate_material_rows(frm);
		}
	});

	frappe.ui.form.on("Route Details", {
		// route_master(frm, cdt, cdn) {
		// 	let row = locals[cdt][cdn];

		// 	if (!frm.doc.project) {
		// 		frappe.msgprint(__("Select a Project before choosing a route."));
		// 		frappe.model.set_value(cdt, cdn, "route_master", "");
		// 		return;
		// 	}

		// 	if (row.route_master) {
		// 		frappe.call({
		// 			method: "fleeto.api.project_route.get_project_route_rates",
		// 			args: {
		// 				project: frm.doc.project,
		// 				transport_route: row.route_master,
		// 			},
		// 			callback(r) {
		// 				const rates = r.message || {};
		// 				if (!rates.transport_route) {
		// 					frappe.msgprint(
		// 						__("Selected route does not belong to the current Project.")
		// 					);
		// 					frappe.model.set_value(cdt, cdn, "route_master", "");
		// 					return;
		// 				}

		// 				frm._fleeto_custom_calculation = cint(rates.custom_calculation);
		// 				apply_project_route_rates_to_row(row, rates);
		// 				frm.refresh_field("route_details");

		// 				if (project_uses_custom_calculation(frm)) {
		// 					if (frm.doc.docstatus === 0) {
		// 						calculate_trip_totals_silent(frm, true);
		// 					}
		// 				} else {
		// 					calculate_row_fuel(frm, cdt, cdn);
		// 				}
		// 			},
		// 		});
		// 	} else {
		// 		clear_project_route_rates_on_row(cdt, cdn);
		// 		if (frm.doc.docstatus === 0) {
		// 			calculate_trip_totals_silent(frm, true);
		// 		}
		// 	}
		// },

		route_master(frm, cdt, cdn) {
        const row = locals[cdt][cdn];

        // 1. Guard check: Neither project nor customer is selected
        if (!frm.doc.project && !frm.doc.customer) {
            frappe.msgprint(__("Select a Project or Customer before choosing a route."));
            frappe.model.set_value(cdt, cdn, "route_master", "");
            return;
        }

        // 2. Clear rates if route_master is cleared
        if (!row.route_master) {
            clear_project_route_rates_on_row(cdt, cdn);
            if (frm.doc.docstatus === 0) {
                calculate_trip_totals_silent(frm, true);
            }
            return;
        }

        // 3. Project takes priority (handles both "project only" and "both project and customer")
        // if (frm.doc.project) {
        //     frappe.call({
        //         method: "fleeto.api.project_route.get_project_route_rates",
        //         args: {
        //             project: frm.doc.project,
        //             transport_route: row.route_master,
        //         },
        //         callback(r) {
        //             handle_route_rate_response(frm, cdt, cdn, row, r.message || {}, __("current Project"));
        //         },
        //     });
        //     return;
        // }

        // // 4. Customer-only scenario (runs ONLY when project is blank/empty)
        // if (frm.doc.customer) {
        //     frappe.call({
        //         method: "fleeto.api.project_route.get_customer_route_rates",
        //         args: {
        //             customer: frm.doc.customer,
        //             transport_route: row.route_master,
        //         },
        //         callback(r) {
        //             handle_route_rate_response(frm, cdt, cdn, row, r.message || {}, __("current Customer"));
        //         },
        //     });
        // }

		const flags = check_master_flags(frm);

		// 1. Project-specific rates (if project exists AND all routes is NOT allowed)
		if (frm.doc.project && !flags.allow_all_routes) {
			frappe.call({
				method: "fleeto.api.project_route.get_project_route_rates",
				args: {
					project: frm.doc.project,
					transport_route: row.route_master,
				},
				callback(r) {
					handle_route_rate_response(frm, cdt, cdn, row, r.message || {}, __("current Project"));
				},
			});
		}
		// 2. Customer-specific rates (if customer exists AND all routes is NOT allowed)
		else if (frm.doc.customer && !flags.allow_all_routes && !frm.doc.project) {
			frappe.call({
				method: "fleeto.api.project_route.get_customer_route_rates",
				args: {
					customer: frm.doc.customer,
					transport_route: row.route_master,
				},
				callback(r) {
					handle_route_rate_response(frm, cdt, cdn, row, r.message || {}, __("current Customer"));
				},
			});
		}
		// 3. Fallback: runs when allow_all_routes is true, OR neither project nor customer is present
		else {
			frappe.db.get_value(
				"Transport Route",
				row.route_master,
				["route_name", "activity", "loading", "off_loading", "route_type"],
				(rates) => {
                    apply_booking_rates_to_row(frm, cdt, cdn, rates || {});
                }
			);
		}
    },

		km(frm, cdt, cdn) {
			if (project_uses_custom_calculation(frm)) {
				calculate_trip_totals_silent(frm, true);
				return;
			}
			calculate_row_fuel(frm, cdt, cdn);
		},

		fuel_average(frm, cdt, cdn) {
			if (project_uses_custom_calculation(frm)) return;
			calculate_row_fuel(frm, cdt, cdn);
		},

		diesel_price(frm, cdt, cdn) {
			if (project_uses_custom_calculation(frm)) return;
			calculate_row_fuel(frm, cdt, cdn);
		},

		trip_amount(frm) {
			calculate_trip_totals_silent(frm, true);
		},
		activity(frm,cdt,cdn){
			update_activity_options(frm);

			let row = locals[cdt][cdn]; // Declare row here
			if (!row) return;

			// const grid_row = frm.fields_dict.route_details?.grid?.get_row(cdn);
			// if (grid_row) {
			// 	const desc = DAMAGE_ACTIVITY_DESCRIPTIONS[row.activity] || "";
			// 	$(grid_row.row).find('[data-fieldname="activity"]').attr("title", desc);
			// }

        	update_row_tooltip(frm, cdn, row.activity);
		},
		route_details_remove: function(frm) {
        // Recalculate options if rows are deleted
        update_activity_options(frm);
    },
	route_details_add: function(frm) {
        // Recalculate options if rows are deleted
        update_activity_options(frm);
    }
	});

	frappe.ui.form.on("Route Branch Detail", {
		km(frm, cdt, cdn) {
			calculate_branch_row_fuel(frm, cdt, cdn);
		},

		fuel_average(frm, cdt, cdn) {
			calculate_branch_row_fuel(frm, cdt, cdn);
		},

		diesel_price(frm, cdt, cdn) {
			calculate_branch_row_fuel(frm, cdt, cdn);
		},

		trip_amount(frm) {
			calculate_trip_totals_silent(frm, true);
		},
	});

	frappe.ui.form.on('Waybill Container', {
    container_number: function(frm, cdt, cdn) {
        let row = locals[cdt][cdn];
        if (row.container_number && /\s/.test(row.container_number)) {
            // Silently strips all spaces (including spaces from paste)
            frappe.model.set_value(cdt, cdn, 'container_number', row.container_number.replace(/\s+/g, ''));
        }
    }
});

frappe.ui.form.on("Waybill Material Details",{
    material_details_add: function(frm) {
        update_activity_options(frm);

    },
    material_details_remove: function(frm) {
        update_activity_options(frm);
    }
})

function handle_route_rate_response(frm, cdt, cdn, row, rates, scope_label) {
    if (!rates.transport_route) {
        frappe.msgprint(
            __("Selected route does not belong to the {0}.").replace("{0}", scope_label)
        );
        frappe.model.set_value(cdt, cdn, "route_master", "");
        return;
    }

    frm._fleeto_custom_calculation = cint(rates.custom_calculation);
    apply_project_route_rates_to_row(row, rates);
    frm.refresh_field("route_details");

    if (project_uses_custom_calculation(frm)) {
        if (frm.doc.docstatus === 0) {
            calculate_trip_totals_silent(frm, true);
        }
    } else {
        calculate_row_fuel(frm, cdt, cdn);
    }
}

function update_activity_options(frm) {
    let rows = frm.doc.route_details || [];
    let material_rows = frm.doc.material_details || [];
    let has_materials = material_rows.length > 0;

    let allowed_options;

    if (has_materials) {
        // Condition: When custom_material_details is not empty
        allowed_options = ["", "Inbound", "Outbound"];
    } else {
        // Fallback to your existing logic when material table is empty
        let first_selected = rows.find(r => r.activity);
        if (first_selected) {
            let is_damage = first_selected.activity.trim().startsWith("Damage");
            allowed_options = is_damage ? DAMAGE_ACTIVITIES : STANDARD_ACTIVITIES;
        } else {
            allowed_options = ALL_ACTIVITIES;
        }
    }

    // Set options on the child table field definition
    frm.set_df_property("route_details", "options", allowed_options.join("\n"), frm.doc.name, "activity");
    frm.refresh_field("route_details");
}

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

    frm.refresh_field("route_details");
    calculate_booking_route_totals(frm);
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
    const table_field = "route_details";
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
    const grid_row = frm.fields_dict.route_details?.grid?.get_row(cdn);

    if (grid_row) {
        const desc = descriptions[activity_value] || "";
        $(grid_row.row).find('[data-fieldname="activity"]').attr("title", desc);
    }
}

// Initialize tooltips for all existing rows on load
function update_all_row_tooltips(frm) {
    const rows = frm.doc.route_details || [];
    rows.forEach((row) => {
        update_row_tooltip(frm, row.name, row.activity);
    });
}

	// Updates field in local doc directly and refreshes the UI without triggering the form dirty tracker
	function silent_set_value(frm, fieldname, value) {
		if (frm.doc[fieldname] !== value) {
			frm.doc[fieldname] = value;
			frm.refresh_field(fieldname);
		}
	}

	function get_way_bill_field_precision(frm, fieldname, fallback = 2) {
		const df = frm.fields_dict[fieldname]?.df;
		return df?.precision != null ? cint(df.precision) : fallback;
	}

	function project_uses_custom_calculation(frm) {
		return cint(frm._fleeto_custom_calculation);
	}

	const PROJECT_ROUTE_RATE_FIELDS = [
		"route_name",
		"loading",
		"off_loading",
		"route_type",
		"required_time",
		"km",
		"fuel_average",
		"diesel_price",
		"trip_amount",
		"diesel_liters",
		"diesel_amount",
		"revenue",
		"lolo",
	];

	function apply_project_route_rates_to_row(row, rates) {
		PROJECT_ROUTE_RATE_FIELDS.forEach((fieldname) => {
			if (!frappe.meta.has_field("Route Details", fieldname)) return;
			const value = rates[fieldname];
			row[fieldname] =
				value == null || value === ""
					? ["route_name", "loading", "off_loading", "route_type"].includes(fieldname)
						? ""
						: 0
					: value;
		});
	}

	function clear_project_route_rates_on_row(cdt, cdn) {
		PROJECT_ROUTE_RATE_FIELDS.forEach((fieldname) => {
			if (!frappe.meta.has_field("Route Details", fieldname)) return;
			frappe.model.set_value(
				cdt,
				cdn,
				fieldname,
				["route_name", "loading", "off_loading", "route_type"].includes(fieldname) ? "" : 0
			);
		});
	}

	function sync_custom_calculation_from_project(frm, callback) {
		if (!frm.doc.project) {
			frm._fleeto_custom_calculation = 0;
			if (callback) callback();
			return;
		}

		frappe.db.get_value("Project", frm.doc.project, "custom_custom_calculation", (r) => {
			frm._fleeto_custom_calculation = cint(r?.custom_custom_calculation);
			if (callback) callback();
		});
	}

	function calculate_row_fuel(frm, cdt, cdn) {
		let row = locals[cdt][cdn];
		const diesel_precision = get_way_bill_field_precision(frm, "total_diesel_cost", 2);
		fleeto.route_fuel_calc.calculate_row(row, diesel_precision);
		frm.refresh_field("route_details");
		if (frm.doc.docstatus === 0) {
			calculate_trip_totals_silent(frm, true);
		}
	}

	function calculate_branch_row_fuel(frm, cdt, cdn) {
		let row = locals[cdt][cdn];
		const diesel_precision = get_way_bill_field_precision(frm, "total_diesel_cost", 2);
		fleeto.route_fuel_calc.calculate_row(row, diesel_precision);
		frm.refresh_field("route_branch_details");
		if (frm.doc.docstatus === 0) {
			calculate_trip_totals_silent(frm, true);
		}
	}

	function calculate_trip_totals_silent(frm, mark_dirty = false) {
		if (frm.doc.transporter) {
			silent_set_value(frm, "total_trip_km", 0);
			silent_set_value(frm, "total_diesel_cost", 0);
			silent_set_value(frm, "total_trip_amount", 0);
			silent_set_value(frm, "legs", 0);
			if (mark_dirty) frm.dirty();
			return;
		}

		let total_km = 0;
		let total_diesel_amount = 0;
		let total_trip_sum = 0;
		const diesel_precision = get_way_bill_field_precision(frm, "total_diesel_cost", 2);
		const trip_amount_precision = get_way_bill_field_precision(frm, "total_trip_amount", 2);

		(frm.doc.route_details || []).forEach((row) => {
			total_km += flt(row.km);
			total_diesel_amount += flt(row.diesel_amount);
			total_trip_sum += flt(row.trip_amount);
		});

		if (frm.doc.allow_branch_deliveries) {
			(frm.doc.route_branch_details || []).forEach((row) => {
				total_km += flt(row.km);
				total_diesel_amount += flt(row.diesel_amount);
				total_trip_sum += flt(row.trip_amount);
			});
		}

		const calc_diesel = flt(total_diesel_amount, diesel_precision);
		const calc_trip = flt(total_trip_sum, trip_amount_precision);
		const calc_legs = (frm.doc.route_details || []).length;

		silent_set_value(frm, "total_trip_km", total_km);
		silent_set_value(frm, "total_diesel_cost", calc_diesel);
		silent_set_value(frm, "total_trip_amount", calc_trip);
		silent_set_value(frm, "legs", calc_legs);

		if (mark_dirty) {
			frm.dirty();
		}
	}

	function sync_allow_branch_deliveries_from_project(frm) {
		if (!frm.doc.project) {
			silent_set_value(frm, "allow_branch_deliveries", 0);
			clear_branch_deliveries_if_disabled(frm);
			return;
		}

		frappe.db.get_value("Project", frm.doc.project, "custom_allow_branch_deliveries", (r) => {
			silent_set_value(frm, "allow_branch_deliveries", cint(r?.custom_allow_branch_deliveries));
			clear_branch_deliveries_if_disabled(frm);
		});
	}

	function sync_invoicing_status_from_project(frm) {
		if ((frm.doc.invoicing_status || "") === "Invoiced") {
			return;
		}
		if (!frm.doc.project) {
			return;
		}

		frappe.db.get_value("Project", frm.doc.project, "custom_is_chargeable", (r) => {
			if ((frm.doc.invoicing_status || "") === "Invoiced") {
				return;
			}
			if (!cint(r?.custom_is_chargeable)) {
				silent_set_value(frm, "invoicing_status", "Non-chargeable");
			} else if ((frm.doc.invoicing_status || "") === "Non-chargeable") {
				silent_set_value(frm, "invoicing_status", "Uninvoiced");
			}
		});
	}

	function clear_branch_deliveries_if_disabled(frm) {
		if (frm.doc.allow_branch_deliveries) return;
		if (!(frm.doc.route_branch_details || []).length) return;

		frm.clear_table("route_branch_details");
		frm.refresh_field("route_branch_details");
		if (frm.doc.docstatus === 0) {
			calculate_trip_totals_silent(frm, true);
		}
	}

	function render_trip_expenses_html(frm) {
		const html_field = frm.get_field("trip_expenses_html");
		if (!html_field) return;

		if (frm.is_new()) {
			html_field.$wrapper.html(
				`<p class="text-muted">${__("Save the Project Waybill to view trip expenses.")}</p>`
			);
			return;
		}

		clearTimeout(frm._fleeto_trip_expenses_timer);
		frm._fleeto_trip_expenses_timer = setTimeout(() => {
			_load_trip_expenses_html(frm, html_field);
		}, 250);
	}

	function _load_trip_expenses_html(frm, html_field) {
		const way_bill_name = frm.doc.name;

		frappe.call({
			method: "fleeto.api.trip_expense.get_trip_expenses_html",
			args: { way_bill_name },
			callback(r) {
				if (frm.doc.name !== way_bill_name) return;
				html_field.$wrapper.html(r.message || "");
				html_field.$wrapper.find(".fleeto-unpaid-link").on("click", function (e) {
					e.preventDefault();
					const route = $(this).data("route");
					if (!route) return;
					if (route.type === "form") {
						frappe.set_route("Form", route.doctype, route.name);
						return;
					}
					if (route.type === "list") {
						frappe.set_route("List", route.doctype, route.filters || {});
					}
				});
			},
		});
	}

	function get_suggested_trip_expense_amount(frm, expense_type) {
		const type = (expense_type || "").trim();
		if (type === "Diesel") return flt(frm.doc.total_diesel_cost);
		if (type === "Trip Money") return flt(frm.doc.total_trip_amount);
		return 0;
	}

	function prompt_create_trip_expense(frm, expenseTypes) {
		const defaultExpenseType = expenseTypes[0];
		const dialog = new frappe.ui.Dialog({
			title: __("Create Trip Expense"),
			fields: [
				{
					fieldname: "amount",
					label: __("Amount"),
					fieldtype: "Currency",
					reqd: 1,
					default: get_suggested_trip_expense_amount(frm, defaultExpenseType),
				},
				{
					fieldname: "expense_type",
					label: __("Expense Type"),
					fieldtype: "Select",
					options: expenseTypes.join("\n"),
					default: defaultExpenseType,
					reqd: 1,
					onchange() {
						const suggested = get_suggested_trip_expense_amount(
							frm,
							dialog.get_value("expense_type")
						);
						if (suggested > 0) {
							dialog.set_value("amount", suggested);
						}
					},
				},
				{
					fieldname: "remarks",
					label: __("Remarks"),
					fieldtype: "Small Text",
				},
			],
			primary_action_label: __("Create"),
			primary_action(values) {
				const amount = flt(values.amount);
				if (amount <= 0) {
					frappe.msgprint(__("Amount must be greater than zero."));
					return;
				}

				fleeto.trip_expense_cap.check_and_confirm(
					{
						way_bill_name: frm.doc.name,
						amount,
						expense_type: values.expense_type,
					},
					() => {
						create_trip_expense_from_way_bill(frm, {
							amount,
							expense_type: values.expense_type,
							remarks: values.remarks,
						});
						dialog.hide();
					}
				);
			},
		});

		dialog.show();
	}

	function setup_trip_expense_actions(frm) {
		if (frm.is_new() || frm.doc.docstatus === 2) return;

		const createLabel = __("Create Trip Expense");
		const viewLabel = __("View Trip Expenses");

		frm.remove_custom_button(createLabel, __("Create"));
		frm.remove_custom_button(createLabel);
		frm.remove_custom_button(viewLabel, __("View"));
		frm.remove_custom_button(viewLabel);
		const claimsLabel = __("Expense Claims");
		frm.remove_custom_button(claimsLabel, __("View"));
		frm.remove_custom_button(claimsLabel);

		frm.add_custom_button(
			viewLabel,
			() => {
				frappe.set_route("List", "Fleet Trip Expense", { way_bill: frm.doc.name });
			},
			__("View")
		);
		frm.add_custom_button(
			claimsLabel,
			() => {
				frappe.set_route("List", "Expense Claim", { custom_project_waybill: frm.doc.name });
			},
			__("View")
		);

		if (frm.doc.docstatus !== 1) return;

		frm.add_custom_button(
			createLabel,
			() => {
				frappe.call({
					method: "fleeto.api.trip_expense.get_trip_expense_type_options",
					args: { company: frm.doc.company || "" },
					callback(r) {
						const expenseTypes = r.message || [];
						if (!expenseTypes.length) {
							frappe.msgprint(__("No expense found in this waybill"));
							return;
						}

						prompt_create_trip_expense(frm, expenseTypes);
					},
				});
			},
			__("Create")
		);

		setup_fake_pay_diesel_button(frm);
	}

	function setup_fake_pay_diesel_button(frm) {
		const payLabel = __("Mark Diesel Paid");

		frm.remove_custom_button(payLabel, __("Pay"));
		frm.remove_custom_button(payLabel);

		if (flt(frm.doc.total_diesel_cost) <= 0) return;

		frappe.call({
			method: "fleeto.api.driver_payment.get_diesel_payment_status",
			args: { way_bill_name: frm.doc.name },
			callback(r) {
				if (frm.doc.name !== r.message?.way_bill) return;
				if (!r.message?.can_pay_diesel) return;

				frm.add_custom_button(
					payLabel,
					() => {
						const unpaidCount = cint(r.message?.unpaid_diesel_count) || 1;
						frappe.confirm(
							unpaidCount > 1
								? __(
										"Mark {0} diesel expenses as paid without creating Payment Entries? This is temporary until accounting is configured.",
										[unpaidCount]
								)
								: __(
										"Mark diesel expense as paid without creating a Payment Entry? This is temporary until accounting is configured."
								),
							() => {
								frappe.call({
									method: "fleeto.api.driver_payment.fake_pay_diesel",
									args: { way_bill_name: frm.doc.name },
									freeze: true,
									callback(res) {
										frappe.show_alert({
											message:
												res.message?.message || __("Diesel marked as paid."),
											indicator: "green",
										});
										frm.reload_doc();
									},
								});
							}
						);
					},
					__("Pay")
				);
			},
		});
	}

	const WAY_BILL_STATUS_ORDER = ["Create", "Loading", "Leave", "Arrive", "Delivered"];
	const WAY_BILL_TERMINAL_STATUSES = new Set(["Delivered", "Canceled", "Completed", "Cancel"]);
	const WAY_BILL_STATUS_BUTTON_GROUP = __("Status");

	function get_next_way_bill_status(current_status) {
		let current = (current_status || "Create").trim();
		if (current === "Cancel") current = "Canceled";
		if (WAY_BILL_TERMINAL_STATUSES.has(current)) return null;

		const current_index = WAY_BILL_STATUS_ORDER.indexOf(current);
		if (current_index < 0 || current_index + 1 >= WAY_BILL_STATUS_ORDER.length) return null;

		return WAY_BILL_STATUS_ORDER[current_index + 1];
	}

	function clear_way_bill_status_buttons(frm) {
		WAY_BILL_STATUS_ORDER.slice(1).forEach((status) => {
			frm.remove_custom_button(__(status), WAY_BILL_STATUS_BUTTON_GROUP);
		});
		frm.remove_custom_button(__("Canceled"), WAY_BILL_STATUS_BUTTON_GROUP);
	}

	function setup_way_bill_status_ui(frm) {
		frm.set_df_property("status", "read_only", 1);
		clear_way_bill_status_buttons(frm);

		if (frm.is_new() || frm.doc.docstatus !== 1) {
			if ((frm.doc.status || "").trim() !== "Create" && frm.doc.docstatus === 0) {
				silent_set_value(frm, "status", "Create");
			}
			return;
		}

		const next_status = get_next_way_bill_status(frm.doc.status);
		if (next_status) {
			frm.add_custom_button(
				__(next_status),
				() => prompt_advance_way_bill_status(frm, next_status),
				WAY_BILL_STATUS_BUTTON_GROUP
			);
		}

		frm.add_custom_button(
			__("Canceled"),
			() => cancel_waybill_with_reason(frm),
			WAY_BILL_STATUS_BUTTON_GROUP
		);
	}

	function setup_waybill_cancel_ui(frm) {
		const has_reason = !!(frm.doc.cancel_reason || "").trim();
		frm.toggle_display("cancel_reason", has_reason || frm.doc.docstatus === 2);
		frm.toggle_display(
			"cancel_reason_detail",
			has_reason && (frm.doc.cancel_reason || "").trim() === "Other"
		);
	}

	function prompt_waybill_cancel_reason(frm) {
		return new Promise((resolve, reject) => {
			const dialog = new frappe.ui.Dialog({
				title: __("Cancel Project Waybill"),
				fields: [
					{
						fieldname: "cancel_reason",
						label: __("Cancel Reason"),
						fieldtype: "Select",
						options: [
							"",
							"Vehicle Breakdown",
							"Vehicle Total Loss",
							"Vehicle Accident",
							"Other",
						].join("\n"),
						reqd: 1,
						onchange() {
							const is_other = dialog.get_value("cancel_reason") === "Other";
							dialog.set_df_property("cancel_reason_detail", "reqd", is_other ? 1 : 0);
							dialog.set_df_property("cancel_reason_detail", "hidden", is_other ? 0 : 1);
							if (!is_other) {
								dialog.set_value("cancel_reason_detail", "");
							}
						},
					},
					{
						fieldname: "cancel_reason_detail",
						label: __("Cancel Reason Detail"),
						fieldtype: "Small Text",
						hidden: 1,
					},
				],
				primary_action_label: __("Continue"),
				primary_action(values) {
					const reason = (values.cancel_reason || "").trim();
					const detail = (values.cancel_reason_detail || "").trim();
					if (!reason) {
						frappe.msgprint(__("Cancel Reason is required."));
						return;
					}
					if (reason === "Other" && !detail) {
						frappe.msgprint(__("Please specify the cancel reason detail."));
						return;
					}

					dialog.hide();
					frappe.call({
						method: "fleeto.api.waybill_cancel.set_waybill_cancel_reason",
						args: {
							way_bill_name: frm.doc.name,
							cancel_reason: reason,
							cancel_reason_detail: detail,
						},
						freeze: true,
						callback(r) {
							frm.doc.cancel_reason = r.message?.cancel_reason || reason;
							frm.doc.cancel_reason_detail = r.message?.cancel_reason_detail || detail;
							frm.refresh_field("cancel_reason");
							frm.refresh_field("cancel_reason_detail");
							resolve(r.message);
						},
						error() {
							reject();
						},
					});
				},
			});

			dialog.$wrapper.on("hidden.bs.modal", () => {
				if (!(frm.doc.cancel_reason || "").trim()) {
					reject();
				}
			});

			dialog.show();
		});
	}

	function cancel_waybill_with_reason(frm) {
		frappe.confirm(__("Cancel this Project Waybill?"), () => {
			const run_cancel = () => {
				frm.savecancel();
			};

			if ((frm.doc.cancel_reason || "").trim()) {
				run_cancel();
				return;
			}

			prompt_waybill_cancel_reason(frm)
				.then(() => run_cancel())
				.catch(() => {});
		});
	}

	function prompt_advance_way_bill_status(frm, next_status) {
		const current_status = (frm.doc.status || "Create").trim();
		frappe.confirm(
			__("Change Project Waybill status from {0} to {1}?", [current_status, next_status]),
			() => handle_status_expense_prompts(frm, next_status)
		);
	}

	function handle_status_expense_prompts(frm, next_status) {
		if (next_status === "Leave" && flt(frm.doc.total_diesel_cost) > 0) {
			prompt_diesel_before_leave(frm, next_status);
			return;
		}
		if (next_status === "Arrive" && flt(frm.doc.total_trip_amount) > 0) {
			prompt_trip_money_before_arrive(frm, next_status);
			return;
		}
		advance_way_bill_status(frm, next_status);
	}

	function format_way_bill_currency(frm, amount) {
		return frappe.format(flt(amount), {
			fieldtype: "Currency",
			options: frm.doc.currency || frappe.defaults.get_default("currency"),
		});
	}

	function prompt_diesel_before_leave(frm, next_status) {
		frappe.call({
			method: "fleeto.api.driver_payment.get_diesel_payment_status",
			args: { way_bill_name: frm.doc.name },
			callback(r) {
				const status = r.message || {};
				if (status.trip_expense_posted) {
					advance_way_bill_status(frm, next_status);
					return;
				}

				const diesel_amount = flt(frm.doc.total_diesel_cost);
				frappe.confirm(
					__(
						"Create Diesel Trip Expense for {0}? Choose No to continue without creating one.",
						[format_way_bill_currency(frm, diesel_amount)]
					),
					() => {
						fleeto.trip_expense_cap.check_and_confirm(
							{
								way_bill_name: frm.doc.name,
								amount: diesel_amount,
								expense_type: "Diesel",
							},
							() =>
								create_trip_expense_then_advance(frm, next_status, {
									amount: diesel_amount,
									expense_type: "Diesel",
									remarks: __("Diesel expense on leave"),
								})
						);
					},
					() => advance_way_bill_status(frm, next_status)
				);
			},
		});
	}

	function prompt_trip_money_before_arrive(frm, next_status) {
		frappe.call({
			method: "fleeto.api.trip_expense.get_trip_money_expense_status",
			args: { way_bill_name: frm.doc.name },
			callback(r) {
				const status = r.message || {};
				if (status.trip_expense_posted) {
					advance_way_bill_status(frm, next_status);
					return;
				}

				const suggested_amount = flt(status.suggested_amount || frm.doc.total_trip_amount);
				const dialog = new frappe.ui.Dialog({
					title: __("Create Trip Money"),
					fields: [
						{
							fieldname: "amount",
							label: __("Amount"),
							fieldtype: "Currency",
							reqd: 1,
							default: suggested_amount,
							description: __("Suggested trip amount: {0}", [
								format_way_bill_currency(frm, suggested_amount),
							]),
						},
						{
							fieldname: "remarks",
							label: __("Remarks"),
							fieldtype: "Small Text",
						},
					],
					primary_action_label: __("Create & Continue"),
					primary_action(values) {
						const amount = flt(values.amount);
						if (amount <= 0) {
							frappe.msgprint(__("Amount must be greater than zero."));
							return;
						}

						fleeto.trip_expense_cap.check_and_confirm(
							{
								way_bill_name: frm.doc.name,
								amount,
								expense_type: "Trip Money",
							},
							() => {
								dialog.hide();
								create_trip_expense_then_advance(frm, next_status, {
									amount,
									expense_type: "Trip Money",
									remarks: values.remarks,
								});
							}
						);
					},
				});
				dialog.set_secondary_action_label(__("Skip"));
				dialog.set_secondary_action(() => {
					dialog.hide();
					advance_way_bill_status(frm, next_status);
				});
				dialog.show();
			},
		});
	}

	function create_trip_expense_then_advance(frm, next_status, payload) {
		frappe.call({
			method: "fleeto.api.trip_expense.create_trip_expense_from_way_bill",
			args: {
				way_bill_name: frm.doc.name,
				amount: payload.amount,
				expense_type: payload.expense_type,
				remarks: payload.remarks,
			},
			freeze: true,
			callback(res) {
				if (res.message?.name) {
					frappe.show_alert({
						message:
							res.message.message || __("Trip Expense {0} created.", [res.message.name]),
						indicator: "green",
					});
				}
				advance_way_bill_status(frm, next_status);
			},
		});
	}

	function advance_way_bill_status(frm, next_status) {
		frappe.call({
			method: "fleeto.api.project_waybill.advance_way_bill_status",
			args: {
				way_bill_name: frm.doc.name,
				new_status: next_status,
			},
			freeze: true,
			callback(r) {
				frappe.show_alert({
					message: __("Status updated to {0}", [next_status]),
					indicator: "green",
				});
				frm.reload_doc();
			},
		});
	}

	function create_trip_expense_from_way_bill(frm, payload) {
		frappe.call({
			method: "fleeto.api.trip_expense.create_trip_expense_from_way_bill",
			args: {
				way_bill_name: frm.doc.name,
				amount: payload.amount,
				expense_type: payload.expense_type,
				remarks: payload.remarks,
			},
			freeze: true,
			callback(res) {
				const tripExpenseName = res.message?.name;
				if (!tripExpenseName) return;
				frappe.show_alert({
					message: res.message.message || __("Trip Expense posted: {0}", [tripExpenseName]),
					indicator: "green",
				});
				render_trip_expenses_html(frm);
				frappe.set_route("Form", res.message.doctype || "Fleet Trip Expense", tripExpenseName);
			},
		});
	}

	function apply_project_customer(frm, after_sync) {
		frm._fleeto_syncing_scope = true;
		frappe.db
			.get_value("Project", frm.doc.project, ["customer", "company"])
			.then((r) => {
				const details = (r && r.message) || {};
				return frappe.run_serially([
					() => frm.set_value("customer", details.customer || frm.doc.customer || ""),
					() =>
						details.company && details.company !== frm.doc.company
							? frm.set_value("company", details.company)
							: Promise.resolve(),
				]);
			})
			.then(() => {
				frm._fleeto_syncing_scope = false;
				set_fleet_queries(frm);
				after_sync && after_sync();
			});
	}

	function sync_customer_from_assignment(frm, after_sync) {
		if (frm._fleeto_syncing_scope) {
			after_sync && after_sync();
			return;
		}

		if (!frm.doc.project) {
			frm._fleeto_syncing_scope = true;
			frappe.run_serially([() => frm.set_value("customer", "")]).then(() => {
				clear_fleet_if_scope_incomplete(frm);
				frm._fleeto_syncing_scope = false;
				set_fleet_queries(frm);
				after_sync && after_sync();
			});
			return;
		}

		if (cint(frm.doc.outsource_transport)) {
			apply_project_customer(frm, after_sync);
			return;
		}

		frappe.call({
			method: "fleeto.api.truck_driver_assign.get_way_bill_scope_from_project",
			args: {
				project: frm.doc.project,
				company: frm.doc.company || "",
			},
			callback(r) {
				const details = r.message || {};
				frm._fleeto_syncing_scope = true;

				frappe
					.run_serially([
						() => frm.set_value("customer", details.customer || ""),
						() =>
							details.company && details.company !== frm.doc.company
								? frm.set_value("company", details.company)
								: Promise.resolve(),
					])
					.then(() => {
						if (!details.customer) {
							clear_fleet_if_scope_incomplete(frm);
							frappe.msgprint({
								title: __("No Active Assignment"),
								message: __(
									"No active Fleet Truck Driver Assignment was found for project {0}.",
									[frm.doc.project]
								),
								indicator: "orange",
							});
						}
						frm._fleeto_syncing_scope = false;
						set_fleet_queries(frm);
						after_sync && after_sync();
					});
			},
		});
	}

	function sync_project_from_assignment(frm, after_sync) {
		if (frm._fleeto_syncing_scope) {
			after_sync && after_sync();
			return;
		}

		if (!frm.doc.customer) {
			frm._fleeto_syncing_scope = true;
			frappe.run_serially([() => frm.set_value("project", "")]).then(() => {
				clear_fleet_if_scope_incomplete(frm);
				frm._fleeto_syncing_scope = false;
				set_fleet_queries(frm);
				after_sync && after_sync();
			});
			return;
		}

		if (frm.doc.project || cint(frm.doc.outsource_transport)) {
			after_sync && after_sync();
			return;
		}

		frappe.call({
			method: "fleeto.api.truck_driver_assign.get_way_bill_scope_from_customer",
			args: {
				customer: frm.doc.customer,
				company: frm.doc.company || "",
			},
			callback(r) {
				const details = r.message || {};
				frm._fleeto_syncing_scope = true;

				frappe
					.run_serially([
						// () => frm.set_value("project", details.project || ""),
						() =>
							details.company && details.company !== frm.doc.company
								? frm.set_value("company", details.company)
								: Promise.resolve(),
					])
					.then(() => {
						if (!details.project) {
							clear_fleet_if_scope_incomplete(frm);
							frappe.msgprint({
								title: __("No Active Assignment"),
								message: __(
									"No active Fleet Truck Driver Assignment was found for customer {0}.",
									[frm.doc.customer]
								),
								indicator: "orange",
							});
						}
						frm._fleeto_syncing_scope = false;
						set_fleet_queries(frm);
						after_sync && after_sync();
					});
			},
		});
	}

	function clear_fleet_if_scope_incomplete(frm) {
		if (frm.doc.project && frm.doc.customer) return;
		frm._fleeto_syncing_fleet = true;
		frm.set_value("driver", "");
		frm.set_value("vehicle", "");
		frm._fleeto_syncing_fleet = false;
	}

	function clear_invalid_project_routes(frm) {
		if (frm.doc.docstatus === 1 || !frm.doc.project) return;

		const project = frm.doc.project;
		const invalid_rows = (frm.doc.route_details || []).filter((row) => row.route_master);
		if (!invalid_rows.length) return;

		frappe.call({
			method: "fleeto.api.project_route.get_project_routes",
			args: { project },
			callback(r) {
				const allowed = new Set((r.message || []).map((row) => row.name));
				let changed = false;

				(frm.doc.route_details || []).forEach((row) => {
					if (row.route_master && !allowed.has(row.route_master)) {
						row.route_master = "";
						row.km = 0;
						row.fuel_average = 0;
						row.diesel_liters = 0;
						row.diesel_price = 0;
						row.diesel_amount = 0;
						row.trip_amount = 0;
						changed = true;
					}
				});

				if (changed) {
					frm.refresh_field("route_details");
					calculate_trip_totals_silent(frm, true);
				}
			},
		});
	}

	// function set_fleet_queries(frm) {
	// 	if (frm.doc.docstatus === 1) return;

	// 	// frm.set_query("route_master", "route_details", () => {
	// 	// 	if (!frm.doc.project) {
	// 	// 		return {};
	// 	// 		// return { filters: { name: ["in", []] } };
	// 	// 	}
	// 	// 	return {
	// 	// 		query: "fleeto.api.project_route.waybill_route_query",
	// 	// 		filters: { project: frm.doc.project },
	// 	// 	};
	// 	// });

	// 		frm.set_query("route_master", "route_details", () => {
	// 	// If neither project nor customer is chosen, return no routes
	// 	if (!frm.doc.project && !frm.doc.customer) {
	// 		return {
	// 			filters: {
	// 				name: ["in", []],
	// 			},
	// 		};
	// 	}

	// 	return {
	// 		query: "fleeto.api.project_route.waybill_route_query",
	// 		filters: {
	// 			project: frm.doc.project || "",
	// 			customer: frm.doc.customer || "",
	// 		},
	// 	};
	// });

	// 	frm.set_query("vehicle", () => {
	// 		if (cint(frm.doc.outsource_transport)) {
	// 			return {
	// 				query: "fleeto.api.truck_driver_assign.vehicle_query_for_way_bill",
	// 				filters: {
	// 					outsource_transport: 1,
	// 				},
	// 			};
	// 		}
	// 		return {
	// 			query: "fleeto.api.truck_driver_assign.vehicle_query_for_way_bill",
	// 			filters: {
	// 				project: frm.doc.project || "",
	// 				customer: frm.doc.customer || "",
	// 				company: frm.doc.company || "",
	// 				current_vehicle: frm.doc.vehicle || "",
	// 			},
	// 		};
	// 	});

	// 	frm.set_query("driver", () => {
	// 		if (cint(frm.doc.outsource_transport)) {
	// 			return {
	// 				filters: {
	// 					custom_driver_type: "Hired Employee",
	// 				},
	// 			};
	// 		}
	// 		return {
	// 			query: "fleeto.api.truck_driver_assign.driver_query_for_way_bill",
	// 			filters: {
	// 				project: frm.doc.project || "",
	// 				customer: frm.doc.customer || "",
	// 				company: frm.doc.company || "",
	// 				current_driver: frm.doc.driver || "",
	// 			},
	// 		};
	// 	});

	// 	frm.set_query("operation_template", () => {
	// 		if (!frm.doc.project) {
	// 			return { filters: { name: ["in", []] } };
	// 		}
	// 		return {
	// 			query: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_project_operation_templates",
	// 			filters: { project: frm.doc.project },
	// 		};
	// 	});

	// 	if (cint(frm.doc.outsource_transport)) {
	// 		frm.set_query("transporter", () => ({
	// 			filters: {
	// 				is_transporter: 1,
	// 			},
	// 		}));
	// 	} else {
	// 		frm.set_query("transporter", () => ({
	// 			filters: {
	// 				is_transporter: 1,
	// 				supplier_group: "Subcontractors & Transport",
	// 			},
	// 		}));
	// 	}
	// }

	function set_fleet_queries(frm) {
    if (frm.doc.docstatus === 1) return;

    // Helper: Checks master flags prioritizing Project over Customer
    const check_master_flags = () => {
        let allow_all_routes = false;
        let allow_all_driver_vehicle = false;

        if (frm.doc.project) {
            frappe.call({
                method: "frappe.client.get_value",
                args: {
                    doctype: "Project",
                    filters: { name: frm.doc.project },
                    fieldname: ["custom_allow_all_routes", "custom_allow_all_driver_and_vehicle"]
                },
                async: false,
                callback: function(r) {
                    if (r.message) {
                        allow_all_routes = Boolean(r.message.custom_allow_all_routes);
                        allow_all_driver_vehicle = Boolean(r.message.custom_allow_all_driver_and_vehicle);
                    }
                }
            });
        } else if (frm.doc.customer) {
            frappe.call({
                method: "frappe.client.get_value",
                args: {
                    doctype: "Customer",
                    filters: { name: frm.doc.customer },
                    fieldname: ["custom_allow_all_routes", "custom_allow_all_driver_and_vehicle"]
                },
                async: false,
                callback: function(r) {
                    if (r.message) {
                        allow_all_routes = Boolean(r.message.custom_allow_all_routes);
                        allow_all_driver_vehicle = Boolean(r.message.custom_allow_all_driver_and_vehicle);
                    }
                }
            });
        }

        return { allow_all_routes, allow_all_driver_vehicle };
    };

    // 1. Route Master Query
    frm.set_query("route_master", "route_details", () => {
        const { allow_all_routes } = check_master_flags();

        if (allow_all_routes) {
            return {};
        }

        if (!frm.doc.project && !frm.doc.customer) {
            return {
                filters: {
                    name: ["in", []],
                },
            };
        }

        return {
            query: "fleeto.api.project_route.waybill_route_query",
            filters: {
                project: frm.doc.project || "",
                customer: frm.doc.project ? "" : (frm.doc.customer || ""),
            },
        };
    });

    // 2. Vehicle Query
    frm.set_query("vehicle", () => {
        if (cint(frm.doc.outsource_transport)) {
            return {
                query: "fleeto.api.truck_driver_assign.vehicle_query_for_way_bill",
                filters: {
                    outsource_transport: 1,
                },
            };
        }

        const { allow_all_driver_vehicle } = check_master_flags();

        // If allow-all is enabled, filter strictly by status availability
        if (allow_all_driver_vehicle) {
            return {
                filters: {
					// custom_fleet_status: ["in", ["Available", ""]],
                    custom_allocation_status: ["in", ["Available", ""]],
                },
            };
        }

        return {
            query: "fleeto.api.truck_driver_assign.vehicle_query_for_way_bill",
            filters: {
                project: frm.doc.project || "",
                customer: frm.doc.project ? "" : (frm.doc.customer || ""),
                company: frm.doc.company || "",
                current_vehicle: frm.doc.vehicle || "",
            },
        };
    });

    // 3. Driver Query
    frm.set_query("driver", () => {
        if (cint(frm.doc.outsource_transport)) {
            return {
                filters: {
                    custom_driver_type: "Hired Employee",
                },
            };
        }

        const { allow_all_driver_vehicle } = check_master_flags();

        // If allow-all is enabled, filter strictly by status availability
        if (allow_all_driver_vehicle) {
            return {
                filters: {
                    // custom_fleet_availability: ["in", ["Available", ""]],
                    custom_allocation_status: ["in", ["Available", ""]],
                    
                },
            };
        }

        return {
            query: "fleeto.api.truck_driver_assign.driver_query_for_way_bill",
            filters: {
                project: frm.doc.project || "",
                customer: frm.doc.project ? "" : (frm.doc.customer || ""),
                company: frm.doc.company || "",
                current_driver: frm.doc.driver || "",
            },
        };
    });

    // 4. Operation Template Query
    frm.set_query("operation_template", () => {
        if (!frm.doc.project) {
            return { filters: { name: ["in", []] } };
        }
        return {
            query: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_project_operation_templates",
            filters: { project: frm.doc.project },
        };
    });

    // 5. Transporter Query
    if (cint(frm.doc.outsource_transport)) {
        frm.set_query("transporter", () => ({
            filters: {
                is_transporter: 1,
            },
        }));
    } else {
        frm.set_query("transporter", () => ({
            filters: {
                is_transporter: 1,
                supplier_group: "Subcontractors & Transport",
            },
        }));
    }
}

// 	function apply_fleet_sync_result(frm, data, source_field) {
// 		if (data.belongs_to_scope === false) {
// 			frm._fleeto_syncing_fleet = true;
// 			if (source_field === "driver" || data.rejected_driver) {
// 				frm.set_value("driver", "");
// 			}
// 			if (source_field === "vehicle" || data.rejected_vehicle) {
// 				frm.set_value("vehicle", "");
// 			}
// 			frm._fleeto_syncing_fleet = false;
// 			set_fleet_queries(frm);
// 			frappe.msgprint({
// 				title: __("Not Assigned"),
// 				message:
// 					data.scope_message ||
// 					__("The selected driver or vehicle is not assigned to this project and customer."),
// 				indicator: "orange",
// 			});
// 			return;
// 		}

// 		frm._fleeto_syncing_fleet = true;
// 		if (source_field === "driver") {
// 			console.log(data.vehicle,"pling")
// 			frm.set_value("vehicle", data.vehicle || "");
// 		} else if (source_field === "vehicle") {
// 			frm.set_value("driver", data.driver || "");
// 		}
// 		frm._fleeto_syncing_fleet = false;
// 		set_fleet_queries(frm);
// 		show_dispatch_availability_warning(data);
// 	}

// 	// function set_vehicle_from_driver(frm) {
// 	// 	if (!frm.doc.driver) {
// 	// 		frm.set_value("vehicle", "");
// 	// 		set_fleet_queries(frm);
// 	// 		return;
// 	// 	}
// 	// 	if (!frm.doc.project || !frm.doc.customer) {
// 	// 		set_fleet_queries(frm);
// 	// 		return;
// 	// 	}

// 	// 	frappe.call({
// 	// 		method: "fleeto.api.truck_driver_assign.get_fleet_details_for_driver",
// 	// 		args: {
// 	// 			driver: frm.doc.driver,
// 	// 			project: frm.doc.project || "",
// 	// 			customer: frm.doc.customer || "",
// 	// 			company: frm.doc.company || "",
// 	// 			way_bill_name: frm.is_new() ? "" : frm.doc.name,
// 	// 		},
// 	// 		callback(r) {
// 	// 			apply_fleet_sync_result(frm, r.message || {}, "driver");
// 	// 		},
// 	// 	});
// 	// }

// 	function set_vehicle_from_driver(frm) {
//     if (!frm.doc.driver) {
//         set_fleet_queries(frm);
//         return;
//     }
//     if (cint(frm.doc.outsource_transport)) {
//         set_fleet_queries(frm);
//         return;
//     }
//     // Must have at least project OR customer
//     if (!frm.doc.project && !frm.doc.customer) {
//         set_fleet_queries(frm);
//         return;
//     }

//     frappe.call({
//         method: "fleeto.api.truck_driver_assign.get_fleet_details_for_driver",
//         args: {
//             driver: frm.doc.driver,
//             project: frm.doc.project || "",
//             customer: frm.doc.customer || "",
//             company: frm.doc.company || "",
//             way_bill_name: frm.is_new() ? "" : frm.doc.name,
//         },
//         callback(r) {
//             apply_fleet_sync_result(frm, r.message || {}, "driver");
//         },
//     });
// }

// Helper: Checks master flags prioritizing Project over Customer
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

// function apply_fleet_sync_result(frm, data, source_field) {
//     if (data.belongs_to_scope === false) {
//         frm._fleeto_syncing_fleet = true;
//         if (source_field === "driver" || data.rejected_driver) {
//             frm.set_value("driver", "");
//         }
//         if (source_field === "vehicle" || data.rejected_vehicle) {
//             frm.set_value("vehicle", "");
//         }
//         frm._fleeto_syncing_fleet = false;
//         set_fleet_queries(frm);
//         frappe.msgprint({
//             title: __("Not Assigned"),
//             message:
//                 data.scope_message ||
//                 __("The selected driver or vehicle is not assigned to this project and customer."),
//             indicator: "orange",
//         });
//         return;
//     }

//     const { allow_all_driver_vehicle } = check_master_flags(frm);

//     // If allow_all is active, do not auto-populate the paired field
//     if (!allow_all_driver_vehicle) {
//         frm._fleeto_syncing_fleet = true;
//         if (source_field === "driver") {
//             frm.set_value("vehicle", data.vehicle || "");
//         } else if (source_field === "vehicle") {
//             frm.set_value("driver", data.driver || "");
//         }
//         frm._fleeto_syncing_fleet = false;
//     }

//     set_fleet_queries(frm);
//     show_dispatch_availability_warning(data);
// }

function apply_fleet_sync_result(frm, data, source_field) {
    if (data.belongs_to_scope === false) {
        frm._fleeto_syncing_fleet = true;
        if (source_field === "driver" || data.rejected_driver) {
            frm.set_value("driver", "");
        }
        if (source_field === "vehicle" || data.rejected_vehicle) {
            frm.set_value("vehicle", "");
        }
        frm._fleeto_syncing_fleet = false;
        set_fleet_queries(frm);
        frappe.msgprint({
            title: __("Not Assigned"),
            message:
                data.scope_message ||
                __("The selected driver or vehicle is not assigned to this project and customer."),
            indicator: "orange",
        });
        return;
    }

    const { allow_all_driver_vehicle } = check_master_flags(frm);

    frm._fleeto_syncing_fleet = true;

    if (source_field === "vehicle") {
        // Populate if driver is returned (either scoped assignment or general active assignment)
        if (data.driver) {
            frm.set_value("driver", data.driver);
        } else if (!allow_all_driver_vehicle) {
            frm.set_value("driver", "");
        }
    } else if (source_field === "driver") {
        // Populate if vehicle is returned
        if (data.vehicle) {
            frm.set_value("vehicle", data.vehicle);
        } else if (!allow_all_driver_vehicle) {
            frm.set_value("vehicle", "");
        }
    }

    frm._fleeto_syncing_fleet = false;

    set_fleet_queries(frm);
    show_dispatch_availability_warning(data);
}	

function set_vehicle_from_driver(frm) {
    if (frm._fleeto_syncing_fleet) return;

    if (!frm.doc.driver) {
        set_fleet_queries(frm);
        return;
    }
    if (cint(frm.doc.outsource_transport)) {
        set_fleet_queries(frm);
        return;
    }
    // Must have at least project OR customer
    if (!frm.doc.project && !frm.doc.customer) {
        set_fleet_queries(frm);
        return;
    }

    frappe.call({
        method: "fleeto.api.truck_driver_assign.get_fleet_details_for_driver",
        args: {
            driver: frm.doc.driver,
            project: frm.doc.project || "",
            customer: frm.doc.customer || "",
            company: frm.doc.company || "",
            way_bill_name: frm.is_new() ? "" : frm.doc.name,
        },
        callback(r) {
            apply_fleet_sync_result(frm, r.message || {}, "driver");
        },
    });
}

	function show_dispatch_availability_warning(data) {
		if (!data || data.available_for_dispatch !== false) return;

		frappe.msgprint({
			title: __("Not Available for Dispatch"),
			message: data.dispatch_message || __("Selected fleet is not available for dispatch."),
			indicator: "orange",
		});
	}

	// function set_driver_from_vehicle(frm) {
	// 	if (!frm.doc.vehicle) {
	// 		set_fleet_queries(frm);
	// 		return;
	// 	}
	// 	if (cint(frm.doc.outsource_transport)) {
	// 		set_fleet_queries(frm);
	// 		return;
	// 	}
	// 	if (!frm.doc.project || !frm.doc.customer) {
	// 		set_fleet_queries(frm);
	// 		return;
	// 	}

	// 	frappe.call({
	// 		method: "fleeto.api.truck_driver_assign.get_fleet_details_for_vehicle",
	// 		args: {
	// 			vehicle: frm.doc.vehicle,
	// 			project: frm.doc.project || "",
	// 			customer: frm.doc.customer || "",
	// 			company: frm.doc.company || "",
	// 			way_bill_name: frm.is_new() ? "" : frm.doc.name,
	// 			outsource_transport: cint(frm.doc.outsource_transport),
	// 		},
	// 		callback(r) {
	// 			apply_fleet_sync_result(frm, r.message || {}, "vehicle");
	// 		},
	// 	});
	// }

	function set_driver_from_vehicle(frm) {
    if (!frm.doc.vehicle) {
        set_fleet_queries(frm);
        return;
    }
    if (cint(frm.doc.outsource_transport)) {
        set_fleet_queries(frm);
        return;
    }
    // Must have either project or customer
    if (!frm.doc.project && !frm.doc.customer) {
        set_fleet_queries(frm);
        return;
    }

    frappe.call({
        method: "fleeto.api.truck_driver_assign.get_fleet_details_for_vehicle",
        args: {
            vehicle: frm.doc.vehicle,
            project: frm.doc.project || "",
            customer: frm.doc.customer || "",
            company: frm.doc.company || "",
            way_bill_name: frm.is_new() ? "" : frm.doc.name,
            outsource_transport: cint(frm.doc.outsource_transport),
        },
        callback(r) {
            apply_fleet_sync_result(frm, r.message || {}, "vehicle");
        },
    });
}

// 	function setup_sales_order_search(frm) {
//     const html_field_name = 'order_number_or_booking_number_search';
//     if (!frm.fields_dict[html_field_name]) return;

//     const field_wrapper = frm.fields_dict[html_field_name].$wrapper;
//     field_wrapper.empty();

//     const html = `
//         <div class="frappe-control" style="position: relative; margin-bottom: 15px;">
//             <div class="form-group">
//                 <div class="clearfix">
//                     <label class="control-label text-muted small">Search Project Booking / CRO Number</label>
//                 </div>
//                 <div class="control-input-wrapper">
//                     <div class="control-input position-relative">
//                         <input type="text" id="so_pwb_search_input" class="form-control font-size-sm" placeholder="Type or click to search Project Booking / CRO / Project..." autocomplete="off">
//                         <ul id="so_pwb_suggestions" class="dropdown-menu shadow-sm" style="width: 100%; max-height: 240px; overflow-y: auto; display: none; position: absolute; z-index: 1000;"></ul>
//                     </div>
//                 </div>
//             </div>
//         </div>
//     `;
//     field_wrapper.html(html);

//     const $input = field_wrapper.find('#so_pwb_search_input');
//     const $list = field_wrapper.find('#so_pwb_suggestions');
//     let currentFocus = -1;

//     frappe.db.get_list('Sales Order', {
//         fields: ['name', 'custom_order_number_or_cro_number', 'customer', 'project', 'custom_booking_project', 'custom_cro_number'],
//         filters: [['docstatus', '=', 1]],
//         order_by: 'creation desc',
//         limit: 50
//     }).then(records => {
//         function renderList(query = '') {
//             $list.empty();
//             currentFocus = -1;
//             query = (query || '').toLowerCase().trim();

//             let filtered = (records || []).filter(r => {
//                 let so_name = (r.name || '').toLowerCase();
//                 let cro_no = (r.custom_order_number_or_cro_number || '').toLowerCase();
//                 let cust = (r.customer || '').toLowerCase();
//                 let proj = (r.custom_booking_project || r.project || '').toLowerCase();
//                 let cro_no_og = (r.custom_cro_number || '').toLowerCase();

//                 return so_name.includes(query) || cro_no.includes(query) || cust.includes(query) || proj.includes(query) || cro_no_og.includes(query);
//             });

//             if (!filtered.length) {
//                 $list.append('<li class="dropdown-item text-muted disabled">No matching Sales Orders found</li>');
//             } else {
//                 filtered.forEach(r => {
//                     let cro_tag = r.custom_order_number_or_cro_number ? ` | Booking: <strong>${frappe.utils.escape_html(r.custom_order_number_or_cro_number)}</strong>` : '';
//                     let cro_tag_og = r.custom_cro_number ? ` | CRO: <strong>${frappe.utils.escape_html(r.custom_cro_number)}</strong>` : '';
//                     let cust_tag = r.customer ? `<span class="text-muted small">(${frappe.utils.escape_html(r.customer)})</span>` : '';

//                     $list.append(`
//                         <li>
//                             <a class="dropdown-item py-1" href="javascript:void(0);" 
//                             data-so="${r.name}" 
//                             data-cro="${frappe.utils.escape_html(r.custom_order_number_or_cro_number || '')}" 
//                             style="display: flex; justify-content: space-between; align-items: center;">
//                                 <span><strong>${r.name}</strong>${cro_tag}&nbsp;${cro_tag_og}</span>
//                                 ${cust_tag}
//                             </a>
//                         </li>
//                     `);
//                 });
//             }
//             $list.show();
//         }

//         function setActiveItem(items) {
//             items.removeClass('active');
//             if (currentFocus >= 0 && currentFocus < items.length) {
//                 let activeItem = $(items[currentFocus]);
//                 activeItem.addClass('active');

//                 let container = $list[0];
//                 let elem = activeItem[0];
//                 let offsetTop = elem.offsetTop;
//                 let elemHeight = elem.offsetHeight;
//                 let containerHeight = container.clientHeight;

//                 if (offsetTop < container.scrollTop) {
//                     container.scrollTop = offsetTop;
//                 } else if (offsetTop + elemHeight > container.scrollTop + containerHeight) {
//                     container.scrollTop = offsetTop + elemHeight - containerHeight;
//                 }
//             }
//         }

//         $input.off('click input keydown')
//             .on('click', function() {
//                 renderList($(this).val());
//             })
//             .on('input', function() {
//                 let val = $(this).val();
//                 if (val.trim().length > 0) {
//                     renderList(val);
//                 } else {
//                     $list.hide();
//                 }
//             })
//             .on('keydown', function(e) {
//                 let items = $list.find('a.dropdown-item:not(.disabled)');

//                 if ($list.is(':visible') && items.length > 0) {
//                     if (e.key === 'ArrowDown' || e.keyCode === 40) {
//                         e.preventDefault();
//                         currentFocus++;
//                         if (currentFocus >= items.length) currentFocus = 0;
//                         setActiveItem(items);
//                         return;
//                     } else if (e.key === 'ArrowUp' || e.keyCode === 38) {
//                         e.preventDefault();
//                         currentFocus--;
//                         if (currentFocus < 0) currentFocus = items.length - 1;
//                         setActiveItem(items);
//                         return;
//                     } else if (e.key === 'Enter' || e.keyCode === 13) {
//                         if (currentFocus > -1 && items[currentFocus]) {
//                             e.preventDefault();
//                             $(items[currentFocus]).trigger('click');
//                             return;
//                         }
//                     }
//                 }

//                 if (e.key === 'Tab' || e.keyCode === 9) {
//                     $list.hide();

//                     const form_elements = $(frm.$wrapper).find('input:visible, select:visible, textarea:visible, button:visible').filter(':not([disabled]):not([readonly])');
//                     const current_index = form_elements.index(this);

//                     if (current_index > -1) {
//                         const target_index = e.shiftKey ? current_index - 1 : current_index + 1;
//                         if (target_index >= 0 && target_index < form_elements.length) {
//                             e.preventDefault();
//                             $(form_elements[target_index]).focus();
//                         }
//                     }
//                 } else if (e.key === 'Escape' || e.keyCode === 27) {
//                     $list.hide();
//                 }
//             });

//         $list.off('mouseenter', 'a.dropdown-item:not(.disabled)').on('mouseenter', 'a.dropdown-item:not(.disabled)', function() {
//             let items = $list.find('a.dropdown-item:not(.disabled)');
//             items.removeClass('active');
//             currentFocus = items.index(this);
//             $(this).addClass('active');
//         });

//         $list.off('click').on('click', 'a.dropdown-item:not(.disabled)', function(e) {
//             e.preventDefault();
//             let selected_so = $(this).data('so');
//             let selected_cro = $(this).data('cro');

//             $input.val(selected_so + (selected_cro ? ` (${selected_cro})` : ''));
//             $list.hide();

//             frappe.call({
//                 method: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_pending_so_details",
//                 args: {
//                     sales_order: selected_so,
//                     current_waybill: frm.doc.name
//                 },
//                 freeze: true,
//                 freeze_message: __("Calculating pending routes, containers & materials..."),
//                 callback: async function(r) {
//                     if (!r.message) return;
//                     const data = r.message;
//                     const so = data.so;
//                     const pending_routes = data.pending_routes || [];
//                     const pending_containers = data.pending_containers || [];
//                     const pending_materials = data.pending_materials || [];

//                     frm._fleeto_syncing_scope = true;
//                     frm._fleeto_syncing_fleet = true;

//                     try {
//                         await frm.set_value({
//                             'customer': so.customer || '',
//                             'company': so.company || '',
//                             'project': so.project || '',
//                             'customer_po': so.customer_po || '',
//                             'total_trip_km': cint(so.total_trip_km || 0),
//                             'total_diesel_cost': flt(so.total_diesel_cost || 0),
//                             'total_trip_amount': flt(so.total_trip_amount || 0),
//                             'legs': flt(so.legs || 0),
//                             'operation_type': so.custom_operation_type ? so.custom_operation_type.toUpperCase() : null,
//                             'remarks': so.custom_remarks,
//                             'to_type': so.custom_to_type,
//                             'shipping_line': so.custom_shipping_line,
//                             'vessel': so.custom_vessel,
//                             'voy': so.custom_voy,
//                             'pol': so.custom_pol,
//                             'plant': so.custom_plant,
//                             'vessel_departure_date': so.custom_vessel_departure_date,
//                             'cro_number': so.custom_cro_number,
//                             'weight': so.custom_weight,
//                             'material': so.custom_material,
//                             'shipment_type': so.custom_shipment_type,
//                             'trailer_type': so.custom_trailer_type,
//                             'truck_qty': so.custom_truck_qty,
//                             'delivery_number': so.custom_delivery_number,
//                             'shipment_number': so.custom_shipment_number
//                         });

//                         if (frm.fields_dict['booking_number']) {
//                             await frm.set_value('booking_number', selected_so);
//                         }

//                         // Populate Containers
//                         if (frm.fields_dict['containers']) {
//                             frm.clear_table('containers');
//                             pending_containers.forEach(c => {
//                                 let row = frm.add_child('containers');
//                                 row.container_number = c.container_number;
//                                 row.container_type = c.container_type || '20DC';
//                                 row.container_weight = cint(c.container_weight || 1000);
// 								row.container_seal = c.container_seal;
//                             });
//                             frm.refresh_field('containers');
//                             await frm.set_value('container_qty', pending_containers.length);
//                         }

//                         // Populate Materials (Waybill Material Details)
//                         if (frm.fields_dict['material_details']) {
//                             frm.clear_table('material_details');
//                             pending_materials.forEach(m => {
//                                 let row = frm.add_child('material_details');
//                                 row.material = m.material || '';
//                                 row.customer_name = m.customer_name || '';
//                                 row.qty = flt(m.qty);
//                                 row.pallet_qty = flt(m.pallet_qty);
// 								row.unique_name = m.unique_name
//                             });
//                             frm.refresh_field('material_details');
//                         }

//                         // Populate Routes
//                         frm.clear_table('route_details');
//                         if (pending_routes.length > 0) {
//                             await frm.set_value('loading_location', pending_routes[0].loading || '');
//                             await frm.set_value('delivery_location', pending_routes[pending_routes.length - 1].off_loading || '');

//                             pending_routes.forEach(r => {
//                                 let row = frm.add_child('route_details');
//                                 row.route_master = r.project_route || r.route_master || '';
//                                 row.route_name = r.route_name || '';
//                                 row.activity = r.activity || '';
//                                 row.loading = r.loading || '';
//                                 row.off_loading = r.off_loading || '';
//                                 row.route_type = r.route_type || '';
//                                 row.required_time = flt(r.required_time);
//                                 row.km = flt(r.km);
//                                 row.fuel_average = flt(r.fuel_average);
//                                 row.diesel_liters = flt(r.diesel_liters);
//                                 row.diesel_price = flt(r.diesel_price);
//                                 row.diesel_amount = flt(r.diesel_amount);
//                                 row.trip_amount = flt(r.trip_amount);
//                                 row.shipment_number = r.shipment_number || '';
//                             });
//                         } else {
//                             await frm.set_value('loading_location', '');
//                             await frm.set_value('delivery_location', '');
//                         }
//                         frm.refresh_field('route_details');

//                         if (so.custom_operation_template && frm.fields_dict['operations']) {
//                             frm.clear_table('operations');
//                             let op_row = frm.add_child('operations');
//                             op_row.operation_template = so.custom_operation_template;
//                             frm.refresh_field('operations');
//                         }
//                     } finally {
//                         frm._fleeto_syncing_scope = false;
//                         frm._fleeto_syncing_fleet = false;
//                     }

//                     set_fleet_queries(frm);
//                     sync_allow_branch_deliveries_from_project(frm);
//                     sync_custom_calculation_from_project(frm);
//                     sync_invoicing_status_from_project(frm);
//                     calculate_trip_totals_silent(frm, true);

//                     frm.flags = frm.flags || {};
//                     frm.flags.route_validation_done = false;

//                     if (pending_routes.length === 0) {
//                         frappe.msgprint({
//                             title: __('All Routes Completed'),
//                             message: __('All routes for Sales Order <b>{0}</b> have been completed.', [selected_so]),
//                             indicator: 'orange'
//                         });
//                     } else {
//                         frappe.show_alert({
//                             message: __('Loaded {0} route(s), {1} container(s), and {2} material line(s)', [
//                                 pending_routes.length,
//                                 pending_containers.length,
//                                 pending_materials.length
//                             ]),
//                             indicator: 'green'
//                         });
//                     }
//                 }
//             });
//         });

//         $(document).off('click.pwb_so_search').on('click.pwb_so_search', function(e) {
//             if (!$(e.target).closest(field_wrapper).length) {
//                 $list.hide();
//             }
//         });
//     });
// }

function setup_sales_order_search(frm) {
    // Only display on Drafts / New documents
    if (frm.doc.docstatus !== 0) {
        frm.page.page_actions.find('.pwb-so-header-search-container').remove();
        return;
    }

    const html_field_name = 'order_number_or_booking_number_search';
    
    // Hide the field inside the body so it doesn't duplicate
    if (frm.fields_dict[html_field_name]) {
        frm.toggle_display(html_field_name, false);
    }

    // Clean up existing instance before re-injecting on form refresh
    frm.page.page_actions.find('.pwb-so-header-search-container').remove();

    // Create the search bar styled for the top header bar
    const header_widget = $(`
        <div class="pwb-so-header-search-container" style="display: inline-flex; align-items: center; position: relative; margin-right: 8px;">
            <input type="text" 
                   id="so_pwb_header_search_input" 
                   class="form-control" 
                   placeholder="Search Booking / CRO..." 
                   autocomplete="off"
                   style="height: 28px; width: 220px; font-size: 12px; padding: 4px 8px; border-radius: 4px;">
            <ul id="so_pwb_header_suggestions" class="dropdown-menu shadow-sm" 
                style="min-width: 360px; max-height: 250px; overflow-y: auto; display: none; position: absolute; top: 100%; left: 0; z-index: 1050; margin-top: 4px;">
            </ul>
        </div>
    `);

    // Insert directly into the page actions wrapper (left of View / Create / Cards)
    frm.page.page_actions.prepend(header_widget);

    const $input = header_widget.find('#so_pwb_header_search_input');
    const $list = header_widget.find('#so_pwb_header_suggestions');
    let currentFocus = -1;

    frappe.db.get_list('Sales Order', {
        fields: ['name', 'custom_order_number_or_cro_number', 'customer', 'project', 'custom_booking_project', 'custom_cro_number'],
        filters: [['docstatus', '=', 1]],
        order_by: 'creation desc',
        limit: 50
    }).then(records => {
        function renderList(query = '') {
            $list.empty();
            currentFocus = -1;
            query = (query || '').toLowerCase().trim();

            let filtered = (records || []).filter(r => {
                let so_name = (r.name || '').toLowerCase();
                let cro_no = (r.custom_order_number_or_cro_number || '').toLowerCase();
                let cust = (r.customer || '').toLowerCase();
                let proj = (r.custom_booking_project || r.project || '').toLowerCase();
                let cro_no_og = (r.custom_cro_number || '').toLowerCase();

                return so_name.includes(query) || cro_no.includes(query) || cust.includes(query) || proj.includes(query) || cro_no_og.includes(query);
            });

            if (!filtered.length) {
                $list.append('<li class="dropdown-item text-muted disabled" style="font-size: 12px;">No matching Sales Orders found</li>');
            } else {
                filtered.forEach(r => {
                    let cro_tag = r.custom_order_number_or_cro_number ? ` | Booking: <strong>${frappe.utils.escape_html(r.custom_order_number_or_cro_number)}</strong>` : '';
                    let cro_tag_og = r.custom_cro_number ? ` | CRO: <strong>${frappe.utils.escape_html(r.custom_cro_number)}</strong>` : '';
                    let cust_tag = r.customer ? `<span class="text-muted small">(${frappe.utils.escape_html(r.customer)})</span>` : '';

                    $list.append(`
                        <li>
                            <a class="dropdown-item py-1" href="javascript:void(0);" 
                            data-so="${r.name}" 
                            data-cro="${frappe.utils.escape_html(r.custom_order_number_or_cro_number || '')}" 
                            style="display: flex; justify-content: space-between; align-items: center; font-size: 12px;">
                                <span><strong>${r.name}</strong>${cro_tag}&nbsp;${cro_tag_og}</span>
                                ${cust_tag}
                            </a>
                        </li>
                    `);
                });
            }
            $list.show();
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
                renderList($(this).val());
            })
            .on('input', function() {
                let val = $(this).val();
                if (val.trim().length > 0) {
                    renderList(val);
                } else {
                    $list.hide();
                }
            })
            .on('keydown', function(e) {
                let items = $list.find('a.dropdown-item:not(.disabled)');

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

        $list.off('mouseenter', 'a.dropdown-item:not(.disabled)').on('mouseenter', 'a.dropdown-item:not(.disabled)', function() {
            let items = $list.find('a.dropdown-item:not(.disabled)');
            items.removeClass('active');
            currentFocus = items.index(this);
            $(this).addClass('active');
        });

        $list.off('click').on('click', 'a.dropdown-item:not(.disabled)', function(e) {
            e.preventDefault();
            let selected_so = $(this).data('so');
            let selected_cro = $(this).data('cro');

            $input.val(selected_so + (selected_cro ? ` (${selected_cro})` : ''));
            $list.hide();

            frappe.call({
                method: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_pending_so_details",
                args: {
                    sales_order: selected_so,
                    current_waybill: frm.doc.name
                },
                freeze: true,
                freeze_message: __("Calculating pending routes, containers & materials..."),
                callback: async function(r) {
                    if (!r.message) return;
                    const data = r.message;
                    const so = data.so;
                    const pending_routes = data.pending_routes || [];
                    const pending_containers = data.pending_containers || [];
                    const pending_materials = data.pending_materials || [];

                    frm._fleeto_syncing_scope = true;
                    frm._fleeto_syncing_fleet = true;

                    try {
                        await frm.set_value({
                            'customer': so.customer || '',
                            'company': so.company || '',
                            'project': so.project || '',
                            'customer_po': so.customer_po || '',
                            'total_trip_km': cint(so.total_trip_km || 0),
                            'total_diesel_cost': flt(so.total_diesel_cost || 0),
                            'total_trip_amount': flt(so.total_trip_amount || 0),
                            'legs': flt(so.legs || 0),
                            'operation_type': so.custom_operation_type ? so.custom_operation_type.toUpperCase() : null,
                            'remarks': so.custom_remarks,
                            'to_type': so.custom_to_type,
                            'shipping_line': so.custom_shipping_line,
                            'vessel': so.custom_vessel,
                            'voy': so.custom_voy,
                            'pol': so.custom_pol,
                            'plant': so.custom_plant,
                            'vessel_departure_date': so.custom_vessel_departure_date,
                            'cro_number': so.custom_cro_number,
                            'weight': so.custom_weight,
                            'material': so.custom_material,
                            'shipment_type': so.custom_shipment_type,
                            'trailer_type': so.custom_trailer_type,
                            'truck_qty': so.custom_truck_qty,
                            'delivery_number': so.custom_delivery_number,
                            'shipment_number': so.custom_shipment_number
                        });

                        if (frm.fields_dict['booking_number']) {
                            await frm.set_value('booking_number', selected_so);
                        }

                        // Populate Containers
                        if (frm.fields_dict['containers']) {
                            frm.clear_table('containers');
                            pending_containers.forEach(c => {
                                let row = frm.add_child('containers');
                                row.container_number = c.container_number;
                                row.container_type = c.container_type || '20DC';
                                row.container_weight = cint(c.container_weight || 1000);
                                row.container_seal = c.container_seal;
                            });
                            frm.refresh_field('containers');
                            await frm.set_value('container_qty', pending_containers.length);
                        }

                        // Populate Materials (Waybill Material Details)
                        if (frm.fields_dict['material_details']) {
                            frm.clear_table('material_details');
                            pending_materials.forEach(m => {
                                let row = frm.add_child('material_details');
                                row.material = m.material || '';
                                row.customer_name = m.customer_name || '';
                                row.qty = flt(m.qty);
                                row.pallet_qty = flt(m.pallet_qty);
                                row.unique_name = m.unique_name;
                            });
                            frm.refresh_field('material_details');
                        }

                        // Populate Routes
                        frm.clear_table('route_details');
                        if (pending_routes.length > 0) {
                            await frm.set_value('loading_location', pending_routes[0].loading || '');
                            await frm.set_value('delivery_location', pending_routes[pending_routes.length - 1].off_loading || '');

                            pending_routes.forEach(r => {
                                let row = frm.add_child('route_details');
                                row.route_master = r.project_route || r.route_master || '';
                                row.route_name = r.route_name || '';
                                row.activity = r.activity || '';
                                row.loading = r.loading || '';
                                row.off_loading = r.off_loading || '';
                                row.route_type = r.route_type || '';
                                row.required_time = flt(r.required_time);
                                row.km = flt(r.km);
                                row.fuel_average = flt(r.fuel_average);
                                row.diesel_liters = flt(r.diesel_liters);
                                row.diesel_price = flt(r.diesel_price);
                                row.diesel_amount = flt(r.diesel_amount);
                                row.trip_amount = flt(r.trip_amount);
                                row.shipment_number = r.shipment_number || '';
                            });
                        } else {
                            await frm.set_value('loading_location', '');
                            await frm.set_value('delivery_location', '');
                        }
                        frm.refresh_field('route_details');

                        if (so.custom_operation_template && frm.fields_dict['operations']) {
                            frm.clear_table('operations');
                            let op_row = frm.add_child('operations');
                            op_row.operation_template = so.custom_operation_template;
                            frm.refresh_field('operations');
                        }
                    } finally {
                        frm._fleeto_syncing_scope = false;
                        frm._fleeto_syncing_fleet = false;
                    }

                    if (typeof set_fleet_queries === 'function') set_fleet_queries(frm);
                    if (typeof sync_allow_branch_deliveries_from_project === 'function') sync_allow_branch_deliveries_from_project(frm);
                    if (typeof sync_custom_calculation_from_project === 'function') sync_custom_calculation_from_project(frm);
                    if (typeof sync_invoicing_status_from_project === 'function') sync_invoicing_status_from_project(frm);
                    if (typeof calculate_trip_totals_silent === 'function') calculate_trip_totals_silent(frm, true);

                    frm.flags = frm.flags || {};
                    frm.flags.route_validation_done = false;

                    if (pending_routes.length === 0) {
                        frappe.msgprint({
                            title: __('All Routes Completed'),
                            message: __('All routes for Sales Order <b>{0}</b> have been completed.', [selected_so]),
                            indicator: 'orange'
                        });
                    } else {
                        frappe.show_alert({
                            message: __('Loaded {0} route(s), {1} container(s), and {2} material line(s)', [
                                pending_routes.length,
                                pending_containers.length,
                                pending_materials.length
                            ]),
                            indicator: 'green'
                        });
                    }
                }
            });
        });

        // Close dropdown when clicking outside
        $(document).off('click.pwb_so_header_search').on('click.pwb_so_header_search', function(e) {
            if (!$(e.target).closest(header_widget).length) {$list.hide();
            }
        });
    });
}

function get_route_key(r) {
    return [
        String(r.route_master || r.project_route || "").trim().toUpperCase(),
        String(r.activity || "").trim().toUpperCase(),
        String(r.loading || "").trim().toUpperCase(),
        String(r.off_loading || "").trim().toUpperCase()
    ].join("::");
}

function get_container_key(c) {
    return String(c.container_number || c.container_no || "").trim().toUpperCase();
}

function get_material_key(m) {
    let u_name = String(m.unique_name || "").trim();
    if (u_name) return u_name;

    let mat = String(m.material || "").trim().toUpperCase();
    let cust = String(m.customer_name || "").trim().toUpperCase();
    return `${mat}::${cust}`;
}

async function get_completed_pairs_for_booking(booking_number, current_docname) {
    let completed_container_pairs = new Map(); // key: r_key||c_key -> waybill_name
    let completed_material_pairs = new Map();  // key: r_key||unique_name -> waybill_name
    if (!booking_number) return { container_pairs: completed_container_pairs, material_pairs: completed_material_pairs };

    let existing_waybills = await frappe.db.get_list('Project Waybill', {
        filters: {
            booking_number: booking_number,
            name: ['!=', current_docname || ''],
            docstatus: ['!=', 2]
        },
        fields: ['name']
    });

    for (let wb of existing_waybills) {
        let doc = await frappe.db.get_doc('Project Waybill', wb.name);
        let c_list = (doc.containers || []).map(c => get_container_key(c)).filter(Boolean);
        let m_list = (doc.material_details || []).map(m => get_material_key(m)).filter(m => m !== "::" && m !== "");

        (doc.route_details || []).forEach(r => {
            let r_key = get_route_key(r);
            if (!r_key) return;

            // Container Tracking
            if (c_list.length > 0) {
                c_list.forEach(c_no => {
                    completed_container_pairs.set(`${r_key}||${c_no}`, wb.name);
                });
            } else {
                completed_container_pairs.set(`${r_key}||__NO_CONTAINER__`, wb.name);
            }

            // Material Tracking (unique_name-backed)
            if (m_list.length > 0) {
                m_list.forEach(m_key => {
                    completed_material_pairs.set(`${r_key}||${m_key}`, wb.name);
                });
            }
        });
    }

    return { container_pairs: completed_container_pairs, material_pairs: completed_material_pairs };
}

function get_form_grid_records(frm, table_fieldname, default_records = null) {
    let grid = frm.fields_dict[table_fieldname]?.grid;
    let base_records = Array.isArray(default_records) && default_records.length 
        ? default_records 
        : (frm.doc[table_fieldname] || []);

    if (!grid) {
        return JSON.parse(JSON.stringify(base_records));
    }

    let selected_names = [];
    if (typeof grid.get_selected === 'function') {
        selected_names = grid.get_selected() || [];
    }

    if (!selected_names.length && typeof grid.get_selected_children === 'function') {
        let children = grid.get_selected_children() || [];
        selected_names = children.map(c => c.name).filter(Boolean);
    }

    if (!selected_names.length && grid.wrapper) {
        grid.wrapper.find('.grid-row-check:checked, input[data-fieldname="select_row"]:checked').each(function() {
            let row_doc_name = $(this).closest('.grid-row').data('name');
            if (row_doc_name) {
                selected_names.push(String(row_doc_name));
            }
        });
    }

    if (selected_names.length > 0) {
        let selected_set = new Set(selected_names.map(String));
        let matched = base_records.filter(r => selected_set.has(String(r.name)));
        if (matched.length > 0) {
            return JSON.parse(JSON.stringify(matched));
        }
    }

    return JSON.parse(JSON.stringify(base_records));
}

function apply_records_to_form(frm, kept_routes, kept_containers, kept_materials = []) {
    // 1. Routes
    frm.clear_table('route_details');
    let total_km = 0, total_diesel = 0, total_trip = 0;

    kept_routes.forEach(r => {
        let row = frm.add_child('route_details');
        row.route_master = r.route_master || r.project_route || '';
        row.route_name = r.route_name || '';
        row.activity = r.activity || '';
        row.loading = r.loading || '';
        row.off_loading = r.off_loading || '';
        row.route_type = r.route_type || '';
        row.required_time = flt(r.required_time);
        row.km = flt(r.km);
        row.fuel_average = flt(r.fuel_average);
        row.diesel_liters = flt(r.diesel_liters);
        row.diesel_price = flt(r.diesel_price);
        row.diesel_amount = flt(r.diesel_amount);
        row.trip_amount = flt(r.trip_amount);
        row.shipment_number = r.shipment_number || '';
        row.container_number = r.container_number || '';

        total_km += flt(r.km);
        total_diesel += flt(r.diesel_amount);
        total_trip += flt(r.trip_amount);
    });

    if (kept_routes.length > 0) {
        frm.set_value('loading_location', kept_routes[0].loading || '');
        frm.set_value('delivery_location', kept_routes[kept_routes.length - 1].off_loading || '');
    }
    frm.set_value('total_trip_km', cint(total_km));
    frm.set_value('total_diesel_cost', flt(total_diesel, 2));
    frm.set_value('total_trip_amount', flt(total_trip, 2));
    frm.set_value('legs', kept_routes.length);

    // 2. Containers
    frm.clear_table('containers');
    kept_containers.forEach(c => {
        let row = frm.add_child('containers');
        row.container_number = c.container_number || c.container_no || '';
        row.container_type = c.container_type || '';
        row.container_weight = flt(c.container_weight || 0);
		row.container_seal = c.container_seal || '';
        row.shipment_number = c.shipment_number || '';
    });
    frm.set_value('container_qty', kept_containers.length);

    // 3. Materials (Sets unique_name on Project Waybill child row)
    if (frm.fields_dict['material_details']) {
        frm.clear_table('material_details');
        kept_materials.forEach(m => {
            let row = frm.add_child('material_details');
            row.unique_name = m.unique_name || m.name || '';
            row.material = m.material || '';
            row.customer_name = m.customer_name || '';
            row.qty = flt(m.qty);
            row.pallet_qty = flt(m.pallet_qty);
        });
    }

    ['route_details', 'containers', 'material_details'].forEach(field => {
        let grid = frm.fields_dict[field]?.grid;
        if (grid && typeof grid.clear_all_rows_selection === 'function') {
            grid.clear_all_rows_selection();
        }
        frm.refresh_field(field);
    });

    frm.dirty();
}

async function handle_route_and_container_filtering(frm, routes = null, containers = null, materials = null) {
    routes = get_form_grid_records(frm, 'route_details', routes);
    containers = get_form_grid_records(frm, 'containers', containers);
    materials = get_form_grid_records(frm, 'material_details', materials);

    const mode = containers.length > 0 ? 'container' : (materials.length > 0 ? 'material' : 'route_only');

    if (!routes.length && !containers.length && !materials.length) {
        frappe.msgprint(__('No routes, containers, or materials available on the form.'));
        return 'blocked';
    }

    let { container_pairs, material_pairs } = await get_completed_pairs_for_booking(frm.doc.booking_number, frm.doc.name);

    function is_pair_billed(r, item) {
        if (mode === 'container') {
            let c_key = item ? get_container_key(item) : "__NO_CONTAINER__";
            return container_pairs.has(`${get_route_key(r)}||${c_key}`);
        } else if (mode === 'material') {
            let m_key = item ? get_material_key(item) : "__NO_MATERIAL__";
            return material_pairs.has(`${get_route_key(r)}||${m_key}`);
        }
        return false;
    }

    let secondary_items = mode === 'container' ? containers : materials;

    if (routes.length === 1 && secondary_items.length > 1) {
        let single_route = routes[0];
        let remaining = secondary_items.filter(item => !is_pair_billed(single_route, item));

        if (!remaining.length) {
            frappe.msgprint({
                title: __("Cannot Save"),
                message: mode === 'container' 
                    ? __('All containers have already been waybilled for this route.')
                    : __('All materials have already been waybilled for this route.'),
                indicator: 'red',
            });
            return 'blocked';
        }

        if (mode === 'container') containers = remaining;
        else materials = remaining;
    }

    if (secondary_items.length === 1 && routes.length > 1) {
        let single_item = secondary_items[0];
        let remaining_routes = routes.filter(r => !is_pair_billed(r, single_item));

        if (!remaining_routes.length) {
            frappe.msgprint({
                title: __("Cannot Save"),
                message: mode === 'container'
                    ? __('All routes have already been waybilled for this container.')
                    : __('All routes have already been waybilled for this material.'),
                indicator: 'red',
            });
            return 'blocked';
        }

        routes = remaining_routes;
    }

    if (routes.length <= 1 && secondary_items.length <= 1) {
        apply_records_to_form(frm, routes, containers, materials);
        return 'applied';
    }

    return show_multi_selection_dialog(frm, routes, containers, materials, container_pairs, material_pairs, mode);
}

function show_multi_selection_dialog(frm, routes, containers, materials, container_pairs, material_pairs, mode) {
    return new Promise((resolve) => {
        const is_material_mode = (mode === 'material');

        function is_pair_billed(r, item) {
            if (is_material_mode) {
                let m_key = item ? get_material_key(item) : "__NO_MATERIAL__";
                return material_pairs.has(`${get_route_key(r)}||${m_key}`);
            } else {
                let c_key = item ? get_container_key(item) : "__NO_CONTAINER__";
                return container_pairs.has(`${get_route_key(r)}||${c_key}`);
            }
        }

        let route_rows = routes.map((r, index) => {
            let route_name = frappe.utils.escape_html(r.route_name || r.route_master || `Route #${index + 1}`);
            let loading = frappe.utils.escape_html(r.loading || '-');
            let off_loading = frappe.utils.escape_html(r.off_loading || '-');
            let activity = frappe.utils.escape_html(r.activity || '-');
            let row_id = r.name || String(index);

            let search_text = `${route_name} ${loading} ${off_loading} ${activity}`.toLowerCase();

            return `
                <tr class="route-table-row" data-route-id="${row_id}" data-search="${search_text}">
                    <td style="text-align: center; vertical-align: middle;">
                        <input type="checkbox" class="route-select-chk" data-id="${row_id}" style="cursor: pointer; width: 16px; height: 16px;">
                    </td>
                    <td class="route-idx" style="text-align: center; vertical-align: middle;">${index + 1}</td>
                    <td style="font-weight: 500; vertical-align: middle;">${route_name}</td>
                    <td style="vertical-align: middle;">${loading} ➔ ${off_loading}</td>
                    <td style="vertical-align: middle;"><span class="badge badge-light border">${activity}</span></td>
                    <td style="text-align: right; vertical-align: middle;">${format_currency(flt(r.diesel_amount))}</td>
                    <td style="text-align: right; vertical-align: middle;">${format_currency(flt(r.trip_amount))}</td>
                </tr>
            `;
        }).join('');

        let secondary_rows = '';
        let secondary_header_html = '';

        if (is_material_mode) {
            secondary_rows = materials.map((m, index) => {
                let material_name = frappe.utils.escape_html(m.material || '-');
                let customer = frappe.utils.escape_html(m.customer_name || '-');
                let unique_id = frappe.utils.escape_html(m.unique_name || '');
                let row_id = m.unique_name || m.name || String(index);
                let search_text = `${material_name} ${customer} ${unique_id}`.toLowerCase();

                return `
                    <tr class="secondary-table-row" data-item-id="${row_id}" data-search="${search_text}">
                        <td style="text-align: center; vertical-align: middle;">
                            <input type="checkbox" class="secondary-select-chk" data-id="${row_id}" style="cursor: pointer; width: 16px; height: 16px;">
                        </td>
                        <td class="item-idx" style="text-align: center; vertical-align: middle;">${index + 1}</td>
                        <td style="font-weight: 500; vertical-align: middle;">
                            ${material_name}
                            ${unique_id ? `<br><small class="text-muted">(${unique_id})</small>` : ''}
                        </td>
                        <td style="vertical-align: middle;">${customer}</td>
                        <td style="text-align: right; vertical-align: middle;">${flt(m.qty)}</td>
                        <td style="text-align: right; vertical-align: middle;">${flt(m.pallet_qty)}</td>
                    </tr>
                `;
            }).join('');

            secondary_header_html = `
                <tr>
                    <th style="width: 35px; text-align: center;"><input type="checkbox" id="select_all_secondary" style="cursor: pointer;"></th>
                    <th style="width: 35px; text-align: center;">#</th>
                    <th>Material</th>
                    <th>Customer Name</th>
                    <th style="width: 100px; text-align: right;">Qty</th>
                    <th style="width: 110px; text-align: right;">Pallet Qty</th>
                </tr>
            `;
        } else {
            secondary_rows = containers.map((c, index) => {
                let container_no = frappe.utils.escape_html(c.container_number || c.container_no || '');
                let container_type = frappe.utils.escape_html(c.container_type || '-');
                let row_id = c.name || String(index);
                let search_text = `${container_no} ${container_type}`.toLowerCase();

                return `
                    <tr class="secondary-table-row" data-item-id="${row_id}" data-search="${search_text}">
                        <td style="text-align: center; vertical-align: middle;">
                            <input type="checkbox" class="secondary-select-chk" data-id="${row_id}" style="cursor: pointer; width: 16px; height: 16px;">
                        </td>
                        <td class="item-idx" style="text-align: center; vertical-align: middle;">${index + 1}</td>
                        <td style="vertical-align: middle;">
                            <input type="text" 
                                   class="form-control form-control-xs container-no-input" 
                                   data-id="${row_id}" 
                                   value="${container_no}" 
                                   placeholder="${__('Enter Container No')}" 
                                   style="height: 28px; font-size: 12px;">
                        </td>
                        <td style="vertical-align: middle;">${container_type}</td>
                        <td style="text-align: right; vertical-align: middle;">${cint(c.container_weight || 0)} KG</td>
						<td style="vertical-align: middle;">${c.container_seal}</td>
                    </tr>
                `;
            }).join('');

            secondary_header_html = `
                <tr>
                    <th style="width: 35px; text-align: center;"><input type="checkbox" id="select_all_secondary" style="cursor: pointer;"></th>
                    <th style="width: 35px; text-align: center;">#</th>
                    <th style="width: 200px;">Container Number</th>
                    <th>Type</th>
                    <th style="width: 100px; text-align: right;">Weight</th>
					<th>Seal</th>
                </tr>
            `;
        }

        let secondary_title = is_material_mode ? __('Materials') : __('Containers');
        let secondary_count = is_material_mode ? materials.length : containers.length;
        let remove_btn_1_label = is_material_mode ? __('Remove Billed Materials for Selected Route(s)') : __('Remove Billed Containers for Selected Route(s)');
        let remove_btn_2_label = is_material_mode ? __('Remove Billed Routes for Selected Material(s)') : __('Remove Billed Routes for Selected Container(s)');
        let search_placeholder = is_material_mode ? __('Filter materials...') : __('Filter container no...');

        let combined_html = `
            <div class="alert alert-info py-2 px-3 mb-2" style="font-size: 12px;">
                <strong>Booking:</strong> ${frappe.utils.escape_html(frm.doc.booking_number || '-')}
            </div>

            <!-- Routes Section -->
            <div class="mb-3">
                <div class="d-flex justify-content-between align-items-center mb-1">
                    <strong style="font-size: 13px;">${__('Routes')} (<span id="route_count_label">${routes.length}</span>)</strong>
                    <div class="d-flex align-items-center" style="gap: 8px;">
                        <input type="text" id="route_search_box" class="form-control form-control-xs" placeholder="${__('Filter routes...')}" style="width: 200px; height: 26px; font-size: 12px;">
                        <button type="button" class="btn btn-primary btn-xs" id="btn_filter_secondary_by_selected_routes">
                            <i class="fa fa-filter"></i> ${remove_btn_1_label}
                        </button>
                    </div>
                </div>
                <div style="max-height: 180px; overflow-y: auto; border: 1px solid var(--border-color, #d1d8dd); border-radius: 4px;">
                    <table class="table table-bordered table-sm table-hover" style="margin-bottom: 0; font-size: 12px;">
                        <thead style="background: var(--table-header-bg, #f8f9fa); position: sticky; top: 0; z-index: 1;">
                            <tr>
                                <th style="width: 35px; text-align: center;"><input type="checkbox" id="select_all_routes" style="cursor: pointer;"></th>
                                <th style="width: 35px; text-align: center;">#</th>
                                <th>Route Name</th>
                                <th>Path (From ➔ To)</th>
                                <th style="width: 110px;">Activity</th>
                                <th style="width: 95px; text-align: right;">Diesel Amt</th>
                                <th style="width: 95px; text-align: right;">Trip Amt</th>
                            </tr>
                        </thead>
                        <tbody id="routes_table_body">${route_rows || '<tr><td colspan="7" class="text-center text-muted">No routes available</td></tr>'}</tbody>
                    </table>
                </div>
            </div>

            <!-- Secondary Section (Containers or Materials) -->
            <div>
                <div class="d-flex justify-content-between align-items-center mb-1">
                    <strong style="font-size: 13px;">${secondary_title} (<span id="secondary_count_label">${secondary_count}</span>)</strong>
                    <div class="d-flex align-items-center" style="gap: 8px;">
                        <input type="text" id="secondary_search_box" class="form-control form-control-xs" placeholder="${search_placeholder}" style="width: 200px; height: 26px; font-size: 12px;">
                        <button type="button" class="btn btn-info btn-xs text-white" id="btn_filter_routes_by_selected_secondary">
                            <i class="fa fa-filter"></i> ${remove_btn_2_label}
                        </button>
                    </div>
                </div>
                <div style="max-height: 170px; overflow-y: auto; border: 1px solid var(--border-color, #d1d8dd); border-radius: 4px;">
                    <table class="table table-bordered table-sm table-hover" style="margin-bottom: 0; font-size: 12px;">
                        <thead style="background: var(--table-header-bg, #f8f9fa); position: sticky; top: 0; z-index: 1;">
                            ${secondary_header_html}
                        </thead>
                        <tbody id="secondary_table_body">${secondary_rows || `<tr><td colspan="6" class="text-center text-muted">No ${secondary_title.toLowerCase()} available</td></tr>`}</tbody>
                    </table>
                </div>
            </div>
        `;

        let settled = false;
        const settle = (val) => {
            if (settled) return;
            settled = true;
            resolve(val);
        };

        let d = new frappe.ui.Dialog({
            title: is_material_mode ? __('Filter & Retain Routes / Materials') : __('Filter & Retain Routes / Containers'),
            size: 'large',
            fields: [{ fieldtype: 'HTML', fieldname: 'selection_tables', options: combined_html }],
            primary_action_label: __('Apply Selection'),
            primary_action() {
                let selected_route_ids = [];
                d.$wrapper.find('.route-select-chk:checked').each(function() {
                    selected_route_ids.push(String($(this).data('id')));
                });

                let selected_secondary_ids = [];
                d.$wrapper.find('.secondary-select-chk:checked').each(function() {
                    selected_secondary_ids.push(String($(this).data('id')));
                });

                if (routes.length && !selected_route_ids.length) {
                    frappe.msgprint(__('Please select at least one route.'));
                    return;
                }
                if ((is_material_mode ? materials.length : containers.length) && !selected_secondary_ids.length) {
                    frappe.msgprint(is_material_mode ? __('Please select at least one material.') : __('Please select at least one container.'));
                    return;
                }

                // If containers, run container number validations
                if (!is_material_mode) {
                    let validation_error = null;
                    d.$wrapper.find('.secondary-table-row').each(function() {
                        let $row = $(this);
                        let is_checked = $row.find('.secondary-select-chk').is(':checked');
                        let c_id = String($row.find('.secondary-select-chk').data('id'));
                        let input_val = ($row.find('.container-no-input').val() || '').trim();

                        if (is_checked) {
                            if (!input_val) {
                                validation_error = __('Container Number cannot be empty for selected containers.');
                                return false;
                            }
                            if (/\s/.test(input_val)) {
                                validation_error = __('Spaces are not allowed in Container Number: <b>{0}</b>', [input_val]);
                                return false;
                            }
                        }

                        let matched_c = containers.find((c, idx) => String(c.name || idx) === c_id);
                        if (matched_c) {
                            matched_c.container_number = input_val;
                            matched_c.container_no = input_val;
                        }
                    });

                    if (validation_error) {
                        frappe.msgprint({
                            title: __('Validation Error'),
                            indicator: 'red',
                            message: validation_error
                        });
                        return;
                    }
                }

                let kept_routes = routes.filter((r, idx) => selected_route_ids.includes(String(r.name || idx)));
                let kept_containers = !is_material_mode ? containers.filter((c, idx) => selected_secondary_ids.includes(String(c.name || idx))) : [];
                let kept_materials = is_material_mode ? materials.filter((m, idx) => selected_secondary_ids.includes(String(m.unique_name || m.name || idx))) : [];

                // 1. Check duplicate route activity
                let seen_selected = new Set();
                for (let i = 0; i < kept_routes.length; i++) {
                    let r = kept_routes[i];
                    let r_key = get_route_key(r);
                    if (seen_selected.has(r_key)) {
                        frappe.msgprint({
                            title: __('Duplicate Route Activity'),
                            indicator: 'red',
                            message: __('Route <b>{0}</b> with Activity <b>{1}</b> is selected multiple times in this selection.', [
                                r.route_name || r.route_master,
                                r.activity || ''
                            ])
                        });
                        return;
                    }
                    seen_selected.add(r_key);
                }

                // 2. Validate against previously completed waybills
                for (let r of kept_routes) {
                    let r_key = get_route_key(r);
                    let r_title = r.route_name || r.route_master;

                    if (is_material_mode) {
                        for (let m of kept_materials) {
                            let m_key = get_material_key(m);
                            let pair_key = `${r_key}||${m_key}`;
                            if (material_pairs.has(pair_key)) {
                                let ex_waybill = material_pairs.get(pair_key);
                                frappe.msgprint({
                                    title: __('Duplicate Route Activity'),
                                    indicator: 'red',
                                    message: __('Route <b>{0}</b> with Activity <b>{1}</b> for Material <b>{2}</b> has already been processed in Waybill <a href="/app/project-waybill/{3}" target="_blank"><b>{3}</b></a>.', [
                                        r_title,
                                        r.activity || '',
                                        m.material || '-',
                                        ex_waybill
                                    ])
                                });
                                return;
                            }
                        }
                    } else {
                        let selected_c_nos = kept_containers.map(c => get_container_key(c)).filter(Boolean);
                        if (selected_c_nos.length > 0) {
                            for (let c_no of selected_c_nos) {
                                let pair_key = `${r_key}||${c_no}`;
                                if (container_pairs.has(pair_key)) {
                                    let ex_waybill = container_pairs.get(pair_key);
                                    frappe.msgprint({
                                        title: __('Duplicate Route Activity'),
                                        indicator: 'red',
                                        message: __('Route <b>{0}</b> with Activity <b>{1}</b> for Container <b>{2}</b> has already been processed in Waybill <a href="/app/project-waybill/{3}" target="_blank"><b>{3}</b></a>.', [
                                            r_title,
                                            r.activity || '',
                                            c_no,
                                            ex_waybill
                                        ])
                                    });
                                    return;
                                }
                            }
                        } else {
                            let pair_key = `${r_key}||__NO_CONTAINER__`;
                            if (container_pairs.has(pair_key)) {
                                let ex_waybill = container_pairs.get(pair_key);
                                frappe.msgprint({
                                    title: __('Duplicate Route Activity'),
                                    indicator: 'red',
                                    message: __('Route <b>{0}</b> with Activity <b>{1}</b> has already been processed in Waybill <a href="/app/project-waybill/{2}" target="_blank"><b>{2}</b></a>.', [
                                        r_title,
                                        r.activity || '',
                                        ex_waybill
                                    ])
                                });
                                return;
                            }
                        }
                    }
                }

                apply_records_to_form(frm, kept_routes, kept_containers, kept_materials);
                d.hide();
                settle('applied');
            }
        });

        d.$wrapper.on('hidden.bs.modal', () => {
            if (settled) return;
            frappe.show_alert({
                message: __('Save cancelled. Select records and click "Apply Selection" to save.'),
                indicator: 'orange',
            }, 5);
            settle('blocked');
        });

        function refresh_row_indices() {
            d.$wrapper.find('.route-table-row:visible').each(function(i) { $(this).find('.route-idx').text(i + 1); });
            d.$wrapper.find('#route_count_label').text(d.$wrapper.find('.route-table-row:visible').length);

            d.$wrapper.find('.secondary-table-row:visible').each(function(i) { $(this).find('.item-idx').text(i + 1); });
            d.$wrapper.find('#secondary_count_label').text(d.$wrapper.find('.secondary-table-row:visible').length);
        }

        // Real-time space removal on container number input
        d.$wrapper.on('input', '.container-no-input', function() {
            let val = $(this).val();
            if (/\s/.test(val)) {
                $(this).val(val.replace(/\s+/g, ''));
            }
            let $row = $(this).closest('.secondary-table-row');
            let c_type = $row.find('td:nth-child(4)').text().trim();
            $row.attr('data-search', `${$(this).val()} ${c_type}`.toLowerCase());
        });

        // Search: Routes
        d.$wrapper.on('input', '#route_search_box', function() {
            let q = ($(this).val() || '').toLowerCase().trim();
            d.$wrapper.find('.route-table-row').each(function() {
                let match = !q || $(this).data('search').includes(q);
                $(this).toggle(match);
            });
            refresh_row_indices();
        });

        // Search: Secondary (Containers/Materials)
        d.$wrapper.on('input', '#secondary_search_box', function() {
            let q = ($(this).val() || '').toLowerCase().trim();
            d.$wrapper.find('.secondary-table-row').each(function() {
                let match = !q || $(this).attr('data-search').includes(q);
                $(this).toggle(match);
            });
            refresh_row_indices();
        });

        // Select All checks visible rows
        d.$wrapper.on('change', '#select_all_routes', function() {
            d.$wrapper.find('.route-table-row:visible .route-select-chk').prop('checked', $(this).is(':checked'));
        });

        d.$wrapper.on('change', '#select_all_secondary', function() {
            d.$wrapper.find('.secondary-table-row:visible .secondary-select-chk').prop('checked', $(this).is(':checked'));
        });

        // Filter Secondary items by Selected Routes
        d.$wrapper.on('click', '#btn_filter_secondary_by_selected_routes', function() {
            let selected_route_ids = [];
            d.$wrapper.find('.route-select-chk:checked').each(function() {
                selected_route_ids.push(String($(this).data('id')));
            });

            if (!selected_route_ids.length) {
                frappe.msgprint(__('Please check at least one route first.'));
                return;
            }

            let active_routes = routes.filter((r, idx) => selected_route_ids.includes(String(r.name || idx)));
            let removed_count = 0;

            d.$wrapper.find('.secondary-table-row').each(function() {
                let $row = $(this);
                let item_id = String($row.find('.secondary-select-chk').data('id'));

                let item = is_material_mode 
                    ? materials.find((m, idx) => String(m.unique_name || m.name || idx) === item_id)
                    : containers.find((c, idx) => String(c.name || idx) === item_id);

                if (item && active_routes.every(r => is_pair_billed(r, item))) {
                    $row.remove();
                    if (is_material_mode) {
                        let m_key = get_material_key(item);
                        materials = materials.filter(m => get_material_key(m) !== m_key);
                    } else {
                        let c_key = get_container_key(item);
                        containers = containers.filter(c => get_container_key(c) !== c_key);
                    }
                    removed_count++;
                }
            });

            refresh_row_indices();
            frappe.show_alert({
                message: __(`Removed ${removed_count} item(s) already waybilled for selected route(s)`),
                indicator: removed_count ? 'orange' : 'green'
            }, 3);
        });

        // Filter Routes by Selected Secondary items
        d.$wrapper.on('click', '#btn_filter_routes_by_selected_secondary', function() {
            let selected_secondary_ids = [];
            d.$wrapper.find('.secondary-select-chk:checked').each(function() {
                selected_secondary_ids.push(String($(this).data('id')));
            });

            if (!selected_secondary_ids.length) {
                frappe.msgprint(is_material_mode ? __('Please check at least one material first.') : __('Please check at least one container first.'));
                return;
            }

            let active_items = is_material_mode
                ? materials.filter((m, idx) => selected_secondary_ids.includes(String(m.unique_name || m.name || idx)))
                : containers.filter((c, idx) => selected_secondary_ids.includes(String(c.name || idx)));

            let removed_count = 0;

            d.$wrapper.find('.route-table-row').each(function() {
                let $row = $(this);
                let r_id = String($row.find('.route-select-chk').data('id'));
                let route = routes.find((r, idx) => String(r.name || idx) === r_id);

                if (route && active_items.every(item => is_pair_billed(route, item))) {
                    $row.remove();
                    let r_key = get_route_key(route);
                    routes = routes.filter(r => get_route_key(r) !== r_key);
                    removed_count++;
                }
            });

            refresh_row_indices();
            frappe.show_alert({
                message: __(`Removed ${removed_count} route(s) already waybilled for selected item(s)`),
                indicator: removed_count ? 'orange' : 'green'
            }, 3);
        });

        d.show();
    });
}

	function update_container_qty(frm) {
		const count = (frm.doc.containers || []).length;
		silent_set_value(frm, "container_qty", count);
	}

	// function apply_project_field_visibility(frm) {
	// 	reset_all_fields_visibility(frm);

	// 	if (!frm.doc.project) return;

	// 	frappe.db.get_doc('Project', frm.doc.project).then(project_doc => {
	// 		const rows = project_doc.custom_hidden_waybill_fields || [];
	// 		if (rows.length === 0) return;

	// 		rows.forEach(row => {
	// 			const target_field = row.field;
	// 			if (frm.fields_dict[target_field]) {
	// 				frm.set_df_property(target_field, 'hidden', 1);
	// 			}
	// 		});
	// 	});
	// }

	// function reset_all_fields_visibility(frm) {
	// 	const meta = frappe.get_meta('Project Waybill');
	// 	meta.fields.forEach(df => {
	// 		if (!df.hidden) {
	// 			frm.set_df_property(df.fieldname, 'hidden', 0);
	// 		}
	// 	});
	// }

    function apply_project_field_visibility(frm) {
        reset_all_fields_visibility(frm);

        if (!frm.doc.project) return;

        frappe.db.get_doc('Project', frm.doc.project).then(project_doc => {
            // 1. Handle Hidden Fields
            const rows = project_doc.custom_hidden_waybill_fields || [];
            rows.forEach(row => {
                const target_field = row.field;
                if (frm.fields_dict[target_field]) {
                    frm.set_df_property(target_field, 'hidden', 1);
                }
            });

            // 2. Handle Mandatory Waybill Fields
            const mandatory_fields = parse_multiselect_fields(project_doc.custom_mandatory_waybill_fields);
            mandatory_fields.forEach(fieldname => {
                if (frm.fields_dict[fieldname]) {
                    frm.set_df_property(fieldname, 'reqd', 1);
                }function apply_project_field_visibility(frm) {
		reset_all_fields_visibility(frm);

		if (!frm.doc.project) return;

		frappe.db.get_doc('Project', frm.doc.project).then(project_doc => {
			const rows = project_doc.custom_hidden_waybill_fields || [];
			if (rows.length === 0) return;

			rows.forEach(row => {
				const target_field = row.field;
				if (frm.fields_dict[target_field]) {
					frm.set_df_property(target_field, 'hidden', 1);
				}
			});
		});
	}

	function reset_all_fields_visibility(frm) {
		const meta = frappe.get_meta('Project Waybill');
		meta.fields.forEach(df => {
			if (!df.hidden) {
				frm.set_df_property(df.fieldname, 'hidden', 0);
			}
		});
	}
            });
        });
    }

    function reset_all_fields_visibility(frm) {
        const meta = frappe.get_meta('Project Waybill');
        meta.fields.forEach(df => {
            // Restore default hidden state
            if (!df.hidden) {
                frm.set_df_property(df.fieldname, 'hidden', 0);
            }
            // Restore default mandatory state
            frm.set_df_property(df.fieldname, 'reqd', df.reqd || 0);
        });
    }

    /**
     * Handles both Standard MultiSelect (string) and Table MultiSelect (array)
     */
    function parse_multiselect_fields(value) {
        if (!value) return [];

        if (typeof value === 'string') {
            return value.split(',').map(f => f.trim()).filter(Boolean);
        }

        if (Array.isArray(value)) {
            return value.map(row => row.field || row.value || row.fieldname).filter(Boolean);
        }

        return [];
    }

	function calculate_booking_route_totals(frm) {
		if (frm.doc.transporter) {
			silent_set_value(frm, "custom_total_trip_km", 0);
			silent_set_value(frm, "total_trip_km", 0);

			silent_set_value(frm, "custom_total_diesel_cost", 0);
			silent_set_value(frm, "total_diesel_cost", 0);

			silent_set_value(frm, "custom_total_trip_amount", 0);
			silent_set_value(frm, "total_trip_amount", 0);

			silent_set_value(frm, "custom_legs", 0);
			silent_set_value(frm, "legs", 0);
			return;
		}

		let total_km = 0;
		let total_diesel_amount = 0;
		let total_trip_sum = 0;
		const rows = frm.doc.route_details || [];

		rows.forEach((row) => {
			total_km += flt(row.km);
			total_diesel_amount += flt(row.diesel_amount);
			total_trip_sum += flt(row.trip_amount);
		});

		frm.refresh_field("route_details");

		silent_set_value(frm, "custom_total_trip_km", total_km);
		silent_set_value(frm, "total_trip_km", total_km);

		silent_set_value(frm, "custom_total_diesel_cost", flt(total_diesel_amount, 2));
		silent_set_value(frm, "total_diesel_cost", flt(total_diesel_amount, 2));

		silent_set_value(frm, "custom_total_trip_amount", flt(total_trip_sum, 2));
		silent_set_value(frm, "total_trip_amount", flt(total_trip_sum, 2));

		silent_set_value(frm, "custom_legs", rows.length);
		silent_set_value(frm, "legs", rows.length);
	}

	function generate_material_rows(frm) {
    const truck_qty = flt(frm.doc.truck_qty);
    const total_weight = flt(frm.doc.weight);
    const material = frm.doc.material;

    // Run only when valid positive truck qty is provided
    if (truck_qty <= 0) return;

    // Clear existing rows to avoid duplicate appending
    frm.clear_table('material_details');

    const split_weight = total_weight ? (total_weight / truck_qty) : 0;

    for (let i = 0; i < truck_qty; i++) {
        let row = frm.add_child('material_details');
        row.material = material;
        row.qty = flt(split_weight, 2); // rounded to 2 decimal places
        if (frm.doc.customer) {
            row.customer_name = frm.doc.customer_name || frm.doc.customer;
        }
    }

    frm.refresh_field('material_details');
}

function setup_unlock_button(frm) {
    if (frm.doc.docstatus !== 1) return;

    frm.add_custom_button(__('Update & Lock Tables'), () => {
        frappe.confirm(__('Lock existing rows and allow adding new rows?'), () => {
            frappe.call({
                method: 'fleeto.fleeto.doctype.project_waybill.project_waybill.flag_submitted_child_records',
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
                method: 'fleeto.fleeto.doctype.project_waybill.project_waybill.unflag_submitted_child_records',
                args: {
                    docname: frm.doc.name,
                    doctype: frm.doc.doctype
                },
                freeze: true,
                freeze_message: __('Unlocking records...'),
                callback: function (r) {
                    if (r.message) {
                        const tables = ['custom_containers', 'custom_route_details'];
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
    const tables = ['containers', 'route_details'];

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