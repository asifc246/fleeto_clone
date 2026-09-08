frappe.ui.form.on("Project Waybill", {
	onload(frm) {
		if (!frm.doc.company) {
			frm.set_value("company", frappe.defaults.get_user_default("Company"));
		}
		if (frm.doc.project) {
			sync_customer_from_assignment(frm);
		} else if (frm.doc.customer) {
			sync_project_from_assignment(frm);
		}
		set_fleet_queries(frm);
		if (frm.doc.vehicle && !frm.doc.driver) {
			set_driver_from_vehicle(frm);
		} else if (frm.doc.driver && !frm.doc.vehicle) {
			set_vehicle_from_driver(frm);
		}
		if (frm.doc.project) {
			sync_allow_branch_deliveries_from_project(frm);
			sync_custom_calculation_from_project(frm);
		}
		apply_project_field_visibility(frm);
	},

	refresh(frm) {
		if (frm.doc.docstatus === 0 && (frm.doc.status || "").trim() !== "Create") {
			frm.set_value("status", "Create");
		}

		if (frm.doc.docstatus === 0) {
            frm.add_custom_button(__('Filter Routes and Containers'), async function() {
                if (!frm.doc.booking_number) {
                    frappe.msgprint(__('Please set a Booking Number first.'));
                    return;
                }

                let routes = frm.doc.route_details || [];
                let containers = frm.doc.containers || [];

                if (!routes.length && !containers.length) {
                    frappe.msgprint(__('No routes or containers available on this document.'));
                    return;
                }

                await run_route_and_container_dialog(frm, routes, containers);
            }, __('Actions'));
        }
		
		if (frm.doc.docstatus === 0) {
			calculate_trip_totals(frm);
		}
		setup_trip_expense_actions(frm);
		set_fleet_queries(frm);
		setup_way_bill_status_ui(frm);
		setup_waybill_cancel_ui(frm);
		fleeto.way_bill.set_form_indicator(frm);
		frm.toggle_display("truck_driver_assign", frm.doc.docstatus === 1);
		render_trip_expenses_html(frm);
		// setup_container_row_limit(frm);

		// frm.flags = frm.flags || {};
        // frm.flags.route_validation_done = false;
        // frm.flags.container_validation_done = false;

        // Render Search dropdown if document is editable
        if (frm.doc.docstatus === 0) {
            setup_sales_order_search(frm);
        }
		apply_project_field_visibility(frm);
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
			calculate_trip_totals(frm);
		}
	},

	route_details_remove(frm) {
		if (frm.doc.docstatus === 0) {
			calculate_trip_totals(frm);
		}
	},

	// container_qty(frm) {
		// trim_containers_to_qty(frm);
		// setup_container_row_limit(frm);
	// },

	// containers_add(frm) {
	// 	const qty = cint(frm.doc.container_qty);
	// 	const rows = frm.doc.containers || [];
	// 	if (qty <= 0 || rows.length > qty) {
	// 		while ((frm.doc.containers || []).length > Math.max(qty, 0)) {
	// 			frm.doc.containers.pop();
	// 		}
	// 		frm.refresh_field("containers");
	// 		frappe.msgprint(
	// 			__("Number of containers cannot exceed Container Qty ({0}).", [qty])
	// 		);
	// 	}
	// 	setup_container_row_limit(frm);
	// },

	// containers_remove(frm) {
	// 	setup_container_row_limit(frm);
	// },

	containers_add(frm) {
        update_container_qty(frm);
    },

    containers_remove(frm) {
        update_container_qty(frm);
    },

	route_branch_details_add(frm) {
		if (frm.doc.docstatus === 0) {
			calculate_trip_totals(frm);
		}
	},

	route_branch_details_remove(frm) {
		if (frm.doc.docstatus === 0) {
			calculate_trip_totals(frm);
		}
	},

	allow_branch_deliveries(frm) {
		clear_branch_deliveries_if_disabled(frm);
	},

	driver(frm) {
		if (frm._fleeto_syncing_fleet) {
			return;
		}
		set_vehicle_from_driver(frm);
	},

	vehicle(frm) {
		if (frm._fleeto_syncing_fleet) {
			return;
		}
		set_driver_from_vehicle(frm);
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
		});

		apply_project_field_visibility(frm);
	},

	customer(frm) {
		if (frm._fleeto_syncing_scope) {
			return;
		}
		sync_project_from_assignment(frm, () => {
			if (frm.doc.vehicle) {
				set_driver_from_vehicle(frm);
			} else if (frm.doc.driver) {
				set_vehicle_from_driver(frm);
			}
			set_fleet_queries(frm);
			sync_custom_calculation_from_project(frm);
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
	// before_save: async function(frm) {
    //     // Skip validation entirely during submission or cancellation
    //     if (frm.doc.docstatus > 0 || frm.is_submitting) {
    //         return;
    //     }



    //     frm.flags = frm.flags || {};

	// 	let routes = frm.doc.route_details || [];
    //     let containers = frm.doc.containers || [];

    //     if (frm.flags.route_validation_done) return;

    //     frappe.validated = false; // Halt default save

    //     try {
    //         let is_enabled = await frappe.db.get_single_value('Fleeto Settings', 'waybill_route_container_filter');

    //         if (!cint(is_enabled)) {
    //             frm.flags.route_validation_done = true;
    //             frm.save();
    //             return;
    //         }

    //         // Execute automated/interactive selection
    //         await handle_route_and_container_filtering(frm, routes, containers);
    //     } catch (err) {
    //         console.error("Error in waybill route/container filtering:", err);
    //         frm.flags.route_validation_done = true;
    //         frm.save();
    //     }
    // },

    before_submit: function(frm) {
        frm.flags = frm.flags || {};
        frm.flags.route_validation_done = true;
        frm.flags.container_validation_done = true;
    },
	// setup: function(frm) {
    //     frm.flags = frm.flags || {};
    //     frm.flags.route_validation_done = false;
    //     frm.flags.container_validation_done = false;
    // },
	vehicle(frm) {
		if (frm.doc.vehicle && !frm.doc.transporter) {
			frappe.db.get_value('Vehicle', frm.doc.vehicle, 'custom_transporter')
				.then(r => {
					if (r && r.message && r.message.custom_transporter) {
						frm.set_value('transporter', r.message.custom_transporter);
					}
				});
		}
	},
	operation_template(frm) {
        if (!frm.doc.operation_template) {
            frm.clear_table("route_details");
            frm.refresh_field("route_details");
            calculate_booking_route_totals(frm);
            // render_activity_details(frm);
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
                // render_activity_details(frm);
            },
        });
    }
});

frappe.ui.form.on("Route Details", {
	route_master(frm, cdt, cdn) {
		let row = locals[cdt][cdn];

		if (!frm.doc.project) {
			frappe.msgprint(__("Select a Project before choosing a route."));
			frappe.model.set_value(cdt, cdn, "route_master", "");
			return;
		}

		if (row.route_master) {
			frappe.call({
				method: "fleeto.api.project_route.get_project_route_rates",
				args: {
					project: frm.doc.project,
					transport_route: row.route_master,
				},
				callback(r) {
					const rates = r.message || {};
					if (!rates.transport_route) {
						frappe.msgprint(
							__("Selected route does not belong to the current Project.")
						);
						frappe.model.set_value(cdt, cdn, "route_master", "");
						return;
					}

					frm._fleeto_custom_calculation = cint(rates.custom_calculation);
					apply_project_route_rates_to_row(row, rates);
					frm.refresh_field("route_details");

					if (project_uses_custom_calculation(frm)) {
						if (frm.doc.docstatus === 0) {
							calculate_trip_totals(frm);
						}
					} else {
						calculate_row_fuel(frm, cdt, cdn);
					}
				},
			});
		} else {
			clear_project_route_rates_on_row(cdt, cdn);
			if (frm.doc.docstatus === 0) {
				calculate_trip_totals(frm);
			}
		}
	},

	km(frm, cdt, cdn) {
		if (project_uses_custom_calculation(frm)) {
			calculate_trip_totals(frm);
			return;
		}
		calculate_row_fuel(frm, cdt, cdn);
	},

	fuel_average(frm, cdt, cdn) {
		if (project_uses_custom_calculation(frm)) {
			return;
		}
		calculate_row_fuel(frm, cdt, cdn);
	},

	diesel_price(frm, cdt, cdn) {
		if (project_uses_custom_calculation(frm)) {
			return;
		}
		calculate_row_fuel(frm, cdt, cdn);
	},

	trip_amount(frm) {
		calculate_trip_totals(frm);
	},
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
		calculate_trip_totals(frm);
	},
});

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
		if (!frappe.meta.has_field("Route Details", fieldname)) {
			return;
		}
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
		if (!frappe.meta.has_field("Route Details", fieldname)) {
			return;
		}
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
		if (callback) {
			callback();
		}
		return;
	}

	frappe.db.get_value("Project", frm.doc.project, "custom_custom_calculation", (r) => {
		frm._fleeto_custom_calculation = cint(r?.custom_custom_calculation);
		if (callback) {
			callback();
		}
	});
}

function calculate_row_fuel(frm, cdt, cdn) {
	let row = locals[cdt][cdn];
	const diesel_precision = get_way_bill_field_precision(frm, "total_diesel_cost", 2);
	fleeto.route_fuel_calc.calculate_row(row, diesel_precision);
	frm.refresh_field("route_details");
	if (frm.doc.docstatus === 0) {
		calculate_trip_totals(frm);
	}
}

function calculate_branch_row_fuel(frm, cdt, cdn) {
	let row = locals[cdt][cdn];
	const diesel_precision = get_way_bill_field_precision(frm, "total_diesel_cost", 2);
	fleeto.route_fuel_calc.calculate_row(row, diesel_precision);
	frm.refresh_field("route_branch_details");
	if (frm.doc.docstatus === 0) {
		calculate_trip_totals(frm);
	}
}

function calculate_trip_totals(frm) {
    if (frm.doc.transporter) {
        // Reset totals to zero when a transporter is selected
        frm.set_value("total_trip_km", 0);
        frm.set_value("total_diesel_cost", 0);
        frm.set_value("total_trip_amount", 0);
        frm.set_value("legs", 0);
        return;
    }

    let total_km = 0;
    let total_diesel_amount = 0;
    let total_trip_sum = 0;
    const diesel_precision = get_way_bill_field_precision(frm, "total_diesel_cost", 2);
    const trip_amount_precision = get_way_bill_field_precision(frm, "total_trip_amount", 2);

    (frm.doc.route_details || []).forEach((row, index) => {
        row.idx = index + 1;
        total_km += flt(row.km);
        total_diesel_amount += flt(row.diesel_amount);
        total_trip_sum += flt(row.trip_amount);
    });

    if (frm.doc.allow_branch_deliveries) {
        (frm.doc.route_branch_details || []).forEach((row, index) => {
            row.idx = index + 1;
            total_km += flt(row.km);
            total_diesel_amount += flt(row.diesel_amount);
            total_trip_sum += flt(row.trip_amount);
        });
    }

    frm.refresh_field("route_details");
    if (frm.doc.allow_branch_deliveries) {
        frm.refresh_field("route_branch_details");
    }

    frm.set_value("total_trip_km", total_km);
    frm.set_value("total_diesel_cost", flt(total_diesel_amount, diesel_precision));
    frm.set_value("total_trip_amount", flt(total_trip_sum, trip_amount_precision));
    frm.set_value("legs", (frm.doc.route_details || []).length);
}

function sync_allow_branch_deliveries_from_project(frm) {
	if (!frm.doc.project) {
		frm.set_value("allow_branch_deliveries", 0);
		clear_branch_deliveries_if_disabled(frm);
		return;
	}

	frappe.db.get_value("Project", frm.doc.project, "custom_allow_branch_deliveries", (r) => {
		frm.set_value("allow_branch_deliveries", cint(r?.custom_allow_branch_deliveries));
		clear_branch_deliveries_if_disabled(frm);
	});
}

function clear_branch_deliveries_if_disabled(frm) {
	if (frm.doc.allow_branch_deliveries) {
		return;
	}

	if (!(frm.doc.route_branch_details || []).length) {
		return;
	}

	frm.clear_table("route_branch_details");
	frm.refresh_field("route_branch_details");
	if (frm.doc.docstatus === 0) {
		calculate_trip_totals(frm);
	}
}

function get_container_qty_limit(frm) {
	return Math.max(cint(frm.doc.container_qty), 0);
}

function trim_containers_to_qty(frm) {
	const qty = get_container_qty_limit(frm);
	const rows = frm.doc.containers || [];
	if (!rows.length) {
		return;
	}
	if (qty === 0) {
		frm.clear_table("containers");
		frm.refresh_field("containers");
		return;
	}
	if (rows.length <= qty) {
		return;
	}
	while ((frm.doc.containers || []).length > qty) {
		frm.doc.containers.pop();
	}
	frm.refresh_field("containers");
	frappe.show_alert({
		message: __("Extra container rows were removed to match Container Qty ({0}).", [qty]),
		indicator: "orange",
	});
}

// function setup_container_row_limit(frm) {
// 	if (!frm.fields_dict.containers) {
// 		return;
// 	}
// 	const qty = get_container_qty_limit(frm);
// 	const at_limit = qty <= 0 || (frm.doc.containers || []).length >= qty;
// 	frm.set_df_property("containers", "cannot_add_rows", at_limit);
// 	if (frm.fields_dict.containers.grid) {
// 		frm.fields_dict.containers.grid.cannot_add_rows = at_limit;
// 		const $add = frm.fields_dict.containers.grid.wrapper.find(".grid-add-row");
// 		if (at_limit) {
// 			$add.hide();
// 		} else {
// 			$add.show();
// 		}
// 	}
// }

function render_trip_expenses_html(frm) {
	const html_field = frm.get_field("trip_expenses_html");
	if (!html_field) {
		return;
	}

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
		args: {
			way_bill_name,
		},
		callback(r) {
			if (frm.doc.name !== way_bill_name) {
				return;
			}
			html_field.$wrapper.html(r.message || "");
			html_field.$wrapper.find(".fleeto-unpaid-link").on("click", function (e) {
				e.preventDefault();
				const route = $(this).data("route");
				if (!route) {
					return;
				}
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
	if (type === "Diesel") {
		return flt(frm.doc.total_diesel_cost);
	}
	if (type === "Trip Money") {
		return flt(frm.doc.total_trip_amount);
	}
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
	if (frm.is_new() || frm.doc.docstatus === 2) {
		return;
	}

	const createLabel = __("Create Trip Expense");
	const viewLabel = __("View Trip Expenses");

	frm.remove_custom_button(createLabel, __("Create"));
	frm.remove_custom_button(createLabel);
	frm.remove_custom_button(viewLabel, __("View"));
	frm.remove_custom_button(viewLabel);

	frm.add_custom_button(
		viewLabel,
		() => {
			frappe.set_route("List", "Fleet Trip Expense", { way_bill: frm.doc.name });
		},
		__("View")
	);

	if (frm.doc.docstatus !== 1) {
		return;
	}

	frm.add_custom_button(
		createLabel,
		() => {
			frappe.call({
				method: "fleeto.api.trip_expense.get_trip_expense_type_options",
				args: { company: frm.doc.company || "" },
				callback(r) {
					const expenseTypes = r.message || [];
					if (!expenseTypes.length) {
						frappe.msgprint(
							__(
								"No expense type mapping found. Please configure Fleeto Settings > Expense Accrual Mappings first."
							)
						);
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

	if (flt(frm.doc.total_diesel_cost) <= 0) {
		return;
	}

	frappe.call({
		method: "fleeto.api.driver_payment.get_diesel_payment_status",
		args: { way_bill_name: frm.doc.name },
		callback(r) {
			if (frm.doc.name !== r.message?.way_bill) {
				return;
			}
			if (!r.message?.can_pay_diesel) {
				return;
			}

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
	if (current === "Cancel") {
		current = "Canceled";
	}
	if (WAY_BILL_TERMINAL_STATUSES.has(current)) {
		return null;
	}

	const current_index = WAY_BILL_STATUS_ORDER.indexOf(current);
	if (current_index < 0 || current_index + 1 >= WAY_BILL_STATUS_ORDER.length) {
		return null;
	}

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
			frm.set_value("status", "Create");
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
		callback() {
			frappe.show_alert({
				message: __("Project Waybill status updated to {0}", [next_status]),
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
			if (!tripExpenseName) {
				return;
			}
			frappe.show_alert({
				message: res.message.message || __("Trip Expense posted: {0}", [tripExpenseName]),
				indicator: "green",
			});
			render_trip_expenses_html(frm);
			frappe.set_route("Form", "Fleet Trip Expense", tripExpenseName);
		},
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

	if (frm.doc.project) {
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
					() => frm.set_value("project", details.project || ""),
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
	if (frm.doc.project && frm.doc.customer) {
		return;
	}
	frm._fleeto_syncing_fleet = true;
	frm.set_value("driver", "");
	frm.set_value("vehicle", "");
	frm._fleeto_syncing_fleet = false;
}

function clear_invalid_project_routes(frm) {
	if (frm.doc.docstatus === 1 || !frm.doc.project) {
		return;
	}

	const project = frm.doc.project;
	const invalid_rows = (frm.doc.route_details || []).filter((row) => row.route_master);

	if (!invalid_rows.length) {
		return;
	}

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
				calculate_trip_totals(frm);
			}
		},
	});
}

function set_fleet_queries(frm) {
	if (frm.doc.docstatus === 1) {
		return;
	}

	frm.set_query("route_master", "route_details", () => {
		if (!frm.doc.project) {
			return { filters: { name: ["in", []] } };
		}
		return {
			query: "fleeto.api.project_route.waybill_route_query",
			filters: { project: frm.doc.project },
		};
	});

	frm.set_query("vehicle", () => ({
		query: "fleeto.api.truck_driver_assign.vehicle_query_for_way_bill",
		filters: {
			project: frm.doc.project || "",
			customer: frm.doc.customer || "",
			company: frm.doc.company || "",
			current_vehicle: frm.doc.vehicle || "",
		},
	}));

	frm.set_query("driver", () => ({
		query: "fleeto.api.truck_driver_assign.driver_query_for_way_bill",
		filters: {
			project: frm.doc.project || "",
			customer: frm.doc.customer || "",
			company: frm.doc.company || "",
			current_driver: frm.doc.driver || "",
		},
	}));

	frm.set_query("operation_template", () => {
        if (!frm.doc.project) {
            return { filters: { name: ["in", []] } };
        }
        return {
            query: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_project_operation_templates",
            filters: { project: frm.doc.project },
        };
    });

	frm.set_query("transporter", () => ({
		filters: {
			is_transporter: 1,
			supplier_group: "Subcontractors & Transport",
		},
	}));
}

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

	frm._fleeto_syncing_fleet = true;
	if (source_field === "driver") {
		frm.set_value("vehicle", data.vehicle || "");
	} else if (source_field === "vehicle") {
		frm.set_value("driver", data.driver || "");
	}
	frm._fleeto_syncing_fleet = false;
	set_fleet_queries(frm);
	show_dispatch_availability_warning(data);
}

function set_vehicle_from_driver(frm) {
	if (!frm.doc.driver) {
		frm.set_value("vehicle", "");
		set_fleet_queries(frm);
		return;
	}
	if (!frm.doc.project || !frm.doc.customer) {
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
	if (!data || data.available_for_dispatch !== false) {
		return;
	}

	frappe.msgprint({
		title: __("Not Available for Dispatch"),
		message: data.dispatch_message || __("Selected fleet is not available for dispatch."),
		indicator: "orange",
	});
}

function set_driver_from_vehicle(frm) {
	if (!frm.doc.vehicle) {
		set_fleet_queries(frm);
		return;
	}
	if (!frm.doc.project || !frm.doc.customer) {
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
		},
		callback(r) {
			apply_fleet_sync_result(frm, r.message || {}, "vehicle");
		},
	});
}

function setup_sales_order_search(frm) {

    const html_field_name = 'order_number_or_booking_number_search';
    if (!frm.fields_dict[html_field_name]) return;

    const field_wrapper = frm.fields_dict[html_field_name].$wrapper;
    field_wrapper.empty();

    const html = `
        <div class="frappe-control" style="position: relative; margin-bottom: 15px;">
            <div class="form-group">
                <div class="clearfix">
                    <label class="control-label text-muted small">Search Sales Order / Booking / CRO Number</label>
                </div>
                <div class="control-input-wrapper">
                    <div class="control-input position-relative">
                        <input type="text" id="so_pwb_search_input" class="form-control font-size-sm" placeholder="Type or click to search Sales Order / CRO / Project..." autocomplete="off">
                        <ul id="so_pwb_suggestions" class="dropdown-menu shadow-sm" style="width: 100%; max-height: 240px; overflow-y: auto; display: none; position: absolute; z-index: 1000;"></ul>
                    </div>
                </div>
            </div>
        </div>
    `;
    field_wrapper.html(html);

    const $input = field_wrapper.find('#so_pwb_search_input');
    const $list = field_wrapper.find('#so_pwb_suggestions');
    let currentFocus = -1;

    frappe.db.get_list('Sales Order', {
        fields: ['name', 'custom_order_number_or_cro_number', 'customer', 'project', 'custom_booking_project'],
        filters: [['docstatus', '!=', 2]],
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

                return so_name.includes(query) || cro_no.includes(query) || cust.includes(query) || proj.includes(query);
            });

            if (!filtered.length) {
                $list.append('<li class="dropdown-item text-muted disabled">No matching Sales Orders found</li>');
            } else {
                filtered.forEach(r => {
                    let cro_tag = r.custom_order_number_or_cro_number ? ` | CRO: <strong>${frappe.utils.escape_html(r.custom_order_number_or_cro_number)}</strong>` : '';
                    let cust_tag = r.customer ? `<span class="text-muted small">(${frappe.utils.escape_html(r.customer)})</span>` : '';

                    $list.append(`
                        <li>
                            <a class="dropdown-item py-1" href="javascript:void(0);" 
                            data-so="${r.name}" 
                            data-cro="${frappe.utils.escape_html(r.custom_order_number_or_cro_number || '')}" 
                            style="display: flex; justify-content: space-between; align-items: center;">
                                <span><strong>${r.name}</strong>${cro_tag}</span>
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

                // Keep highlighted element inside visible bounds of dropdown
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

        // Only open on explicit user click (prevents auto-opening on form load focus)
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

                if (e.key === 'Tab' || e.keyCode === 9) {
                    $list.hide();

                    const form_elements = $(frm.$wrapper).find('input:visible, select:visible, textarea:visible, button:visible').filter(':not([disabled]):not([readonly])');
                    const current_index = form_elements.index(this);

                    if (current_index > -1) {
                        const target_index = e.shiftKey ? current_index - 1 : current_index + 1;
                        if (target_index >= 0 && target_index < form_elements.length) {
                            e.preventDefault();
                            $(form_elements[target_index]).focus();
                        }
                    }
                } else if (e.key === 'Escape' || e.keyCode === 27) {
                    $list.hide();
                }
            });

        // Hover synchronization with key navigation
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

            // Call server method for calculation
            frappe.call({
                method: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_pending_so_details",
                args: {
                    sales_order: selected_so,
                    current_waybill: frm.doc.name
                },
                freeze: true,
                freeze_message: __("Calculating pending routes & containers..."),
                callback: function(r) {
                    if (!r.message) return;
                    const data = r.message;
                    const so = data.so;
                    const pending_routes = data.pending_routes || [];
                    const pending_containers = data.pending_containers || [];

                    // 1. Set Parent Fields
                    frm.set_value({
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
						'vessel_departure_date':so.custom_vessel_departure_date

                    });

                    if (frm.fields_dict['booking_number']) {
                        frm.set_value('booking_number', selected_so);
                    }

                    // 2. Set Containers Child Table
                    frm.clear_table('containers');
                    pending_containers.forEach(c => {
                        let row = frm.add_child('containers');
                        row.container_number = c.container_number;
                        row.container_type = c.container_type || '20DC';
                        row.container_weight = cint(c.container_weight || 1000);
                    });
                    frm.refresh_field('containers');
                    frm.set_value('container_qty', pending_containers.length);

                    // 3. Set Route Details Child Table
                    frm.clear_table('route_details');
                    if (pending_routes.length > 0) {
                        frm.set_value('loading_location', pending_routes[0].loading || '');
                        frm.set_value('delivery_location', pending_routes[pending_routes.length - 1].off_loading || '');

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
                        frm.set_value('loading_location', '');
                        frm.set_value('delivery_location', '');
                    }
                    frm.refresh_field('route_details');

                    // 4. Operations
                    if (so.custom_operation_template && frm.fields_dict['operations']) {
                        frm.clear_table('operations');
                        let op_row = frm.add_child('operations');
                        op_row.operation_template = so.custom_operation_template;
                        frm.refresh_field('operations');
                    }

                    if (pending_routes.length === 0) {
                        frappe.msgprint({
                            title: __('All Routes Completed'),
                            message: __('All routes for Sales Order <b>{0}</b> have been completed.', [selected_so]),
                            indicator: 'orange'
                        });
                    } else {
                        frappe.show_alert({
                            message: __('Loaded {0} pending route(s) and {1} container(s)', [pending_routes.length, pending_containers.length]),
                            indicator: 'green'
                        });
                    }
                }
            });
        });

        $(document).off('click.pwb_so_search').on('click.pwb_so_search', function(e) {
            if (!$(e.target).closest(field_wrapper).length) {
                $list.hide();
            }
        });
    });
}

// --- Core Helper to Normalize Keys & Query History ---
function get_route_key(r) {
    return [
        String(r.route_master || r.route_name || '').trim().toLowerCase(),
        String(r.loading || '').trim().toLowerCase(),
        String(r.off_loading || '').trim().toLowerCase(),
        String(r.activity || '').trim().toLowerCase()
    ].join('::');
}

function get_container_key(c) {
    return String(c.container_number || c.container_no || '').trim().toLowerCase();
}

async function get_completed_pairs_for_booking(booking_number, current_docname) {
    let completed_pairs = new Set();
    if (!booking_number) return completed_pairs;

    let existing_waybills = await frappe.db.get_list('Project Waybill', {
        filters: {
            booking_number: booking_number,
            name: ['!=', current_docname || ''],
            docstatus: ['!=', 2] // Exclude cancelled
        },
        fields: ['name']
    });

    for (let wb of existing_waybills) {
        let doc = await frappe.db.get_doc('Project Waybill', wb.name);
        (doc.route_details || []).forEach(r => {
            let r_key = get_route_key(r);
            (doc.containers || []).forEach(c => {
                let c_key = get_container_key(c);
                if (r_key && c_key) {
                    completed_pairs.add(`${r_key}||${c_key}`);
                }
            });
        });
    }

    return completed_pairs;
}

// function apply_records_to_form(frm, kept_routes, kept_containers) {
//     // 1. Update Route Details
//     frm.clear_table('route_details');
//     let total_km = 0, total_diesel = 0, total_trip = 0;

//     kept_routes.forEach(r => {
//         let row = frm.add_child('route_details');
//         row.route_master = r.route_master || r.project_route || '';
//         row.route_name = r.route_name || '';
//         row.activity = r.activity || '';
//         row.loading = r.loading || '';
//         row.off_loading = r.off_loading || '';
//         row.route_type = r.route_type || '';
//         row.required_time = flt(r.required_time);
//         row.km = flt(r.km);
//         row.fuel_average = flt(r.fuel_average);
//         row.diesel_liters = flt(r.diesel_liters);
//         row.diesel_price = flt(r.diesel_price);
//         row.diesel_amount = flt(r.diesel_amount);
//         row.trip_amount = flt(r.trip_amount);
//         row.shipment_number = r.shipment_number || '';
//         row.container_number = r.container_number || '';

//         total_km += flt(r.km);
//         total_diesel += flt(r.diesel_amount);
//         total_trip += flt(r.trip_amount);
//     });
//     frm.refresh_field('route_details');

//     if (kept_routes.length > 0) {
//         frm.set_value('loading_location', kept_routes[0].loading || '');
//         frm.set_value('delivery_location', kept_routes[kept_routes.length - 1].off_loading || '');
//     }
//     frm.set_value('total_trip_km', cint(total_km));
//     frm.set_value('total_diesel_cost', flt(total_diesel, 2));
//     frm.set_value('total_trip_amount', flt(total_trip, 2));
//     frm.set_value('legs', kept_routes.length);

//     // 2. Update Containers
//     frm.clear_table('containers');
//     kept_containers.forEach(c => {
//         let row = frm.add_child('containers');
//         row.container_number = c.container_number || c.container_no || '';
//         row.container_type = c.container_type || '';
//         row.container_weight = flt(c.container_weight || 0);
//         row.shipment_number = c.shipment_number || '';
//     });
//     frm.refresh_field('containers');
//     frm.set_value('container_qty', kept_containers.length);
// }

function apply_records_to_form(frm, kept_routes = [], kept_containers = []) {
    // 1. Update Route Details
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
    frm.refresh_field('route_details');

    // 2. Update Containers
    frm.clear_table('containers');
    kept_containers.forEach(c => {
        let row = frm.add_child('containers');
        row.container_number = c.container_number || c.container_no || '';
        row.container_type = c.container_type || '';
        row.container_weight = flt(c.container_weight || 0);
        row.shipment_number = c.shipment_number || '';
    });
    frm.refresh_field('containers');

    // 3. Batch Update Parent Doc Fields
    frm.set_value({
        loading_location: kept_routes.length ? (kept_routes[0].loading || '') : '',
        delivery_location: kept_routes.length ? (kept_routes[kept_routes.length - 1].off_loading || '') : '',
        total_trip_km: cint(total_km),
        total_diesel_cost: flt(total_diesel, 2),
        total_trip_amount: flt(total_trip, 2),
        legs: kept_routes.length,
        container_qty: kept_containers.length
    });

    // Mark the form dirty so standard Save detects modifications
    frm.dirty();
}

// --- Automated Handler & Dialog Trigger ---
// async function handle_route_and_container_filtering(frm, routes = [], containers = []) {
//     routes = JSON.parse(JSON.stringify(Array.isArray(routes) ? routes : (frm.doc.route_details || [])));
//     containers = JSON.parse(JSON.stringify(Array.isArray(containers) ? containers : (frm.doc.containers || [])));

//     let completed_pairs = await get_completed_pairs_for_booking(frm.doc.booking_number, frm.doc.name);

//     function is_pair_billed(r, c) {
//         return completed_pairs.has(`${get_route_key(r)}||${get_container_key(c)}`);
//     }

//     // AUTO-FILTER CONDITION 1: Exactly 1 Route -> Automatically filter Containers
//     if (routes.length === 1 && containers.length > 1) {
//         let single_route = routes[0];
//         let remaining_containers = containers.filter(c => !is_pair_billed(single_route, c));

//         if (!remaining_containers.length) {
//             frappe.throw(__('All containers have already been waybilled for this route.'));
//             return;
//         }

//         containers = remaining_containers;
//     }

//     // AUTO-FILTER CONDITION 2: Exactly 1 Container -> Automatically filter Routes
//     if (containers.length === 1 && routes.length > 1) {
//         let single_container = containers[0];
//         let remaining_routes = routes.filter(r => !is_pair_billed(r, single_container));

//         if (!remaining_routes.length) {
//             frappe.throw(__('All routes have already been waybilled for this container.'));
//             return;
//         }

//         routes = remaining_routes;
//     }

//     // If reduced to 1-to-1 or single selection, apply automatically without popup
//     if (routes.length <= 1 && containers.length <= 1) {
//         apply_records_to_form(frm, routes, containers);
//         frm.flags.route_validation_done = true;
//         frm.save();
//         return;
//     }

//     // If multiple options remain, open interactive selection dialog
//     return show_multi_route_and_container_selection_dialog(frm, routes, containers, completed_pairs);
// }

// function show_multi_route_and_container_selection_dialog(frm, routes, containers, completed_pairs) {
//     return new Promise((resolve) => {
//         function is_pair_billed(r, c) {
//             return completed_pairs.has(`${get_route_key(r)}||${get_container_key(c)}`);
//         }

//         let route_rows = routes.map((r, index) => {
//             let route_name = frappe.utils.escape_html(r.route_name || r.route_master || `Route #${index + 1}`);
//             let loading = frappe.utils.escape_html(r.loading || '-');
//             let off_loading = frappe.utils.escape_html(r.off_loading || '-');
//             let activity = frappe.utils.escape_html(r.activity || '-');
//             let row_id = r.name || String(index);

//             return `
//                 <tr class="route-table-row" data-route-id="${row_id}">
//                     <td style="text-align: center; vertical-align: middle;">
//                         <input type="checkbox" class="route-select-chk" data-id="${row_id}" checked style="cursor: pointer; width: 16px; height: 16px;">
//                     </td>
//                     <td class="route-idx" style="text-align: center; vertical-align: middle;">${index + 1}</td>
//                     <td style="font-weight: 500; vertical-align: middle;">${route_name}</td>
//                     <td style="vertical-align: middle;">${loading} ➔ ${off_loading}</td>
//                     <td style="vertical-align: middle;"><span class="badge badge-light border">${activity}</span></td>
//                     <td style="text-align: right; vertical-align: middle;">${format_currency(flt(r.diesel_amount))}</td>
//                     <td style="text-align: right; vertical-align: middle;">${format_currency(flt(r.trip_amount))}</td>
//                 </tr>
//             `;
//         }).join('');

//         let container_rows = containers.map((c, index) => {
//             let container_no = frappe.utils.escape_html(c.container_number || c.container_no || '-');
//             let container_type = frappe.utils.escape_html(c.container_type || '-');
//             let row_id = c.name || String(index);

//             return `
//                 <tr class="container-table-row" data-container-id="${row_id}">
//                     <td style="text-align: center; vertical-align: middle;">
//                         <input type="checkbox" class="container-select-chk" data-id="${row_id}" checked style="cursor: pointer; width: 16px; height: 16px;">
//                     </td>
//                     <td class="container-idx" style="text-align: center; vertical-align: middle;">${index + 1}</td>
//                     <td style="font-weight: 500; vertical-align: middle;">${container_no}</td>
//                     <td style="vertical-align: middle;">${container_type}</td>
//                     <td style="text-align: right; vertical-align: middle;">${cint(c.container_weight || 0)} KG</td>
//                 </tr>
//             `;
//         }).join('');

//         let combined_html = `
//             <div class="alert alert-info py-2 px-3 mb-2" style="font-size: 12px;">
//                 <strong>Booking:</strong> ${frappe.utils.escape_html(frm.doc.booking_number || '-')}
//             </div>

//             <div class="mb-3">
//                 <div class="d-flex justify-content-between align-items-center mb-1">
//                     <strong style="font-size: 13px;">${__('Routes')} (<span id="route_count_label">${routes.length}</span>)</strong>
//                     <button type="button" class="btn btn-primary btn-xs" id="btn_filter_containers_by_selected_routes">
//                         <i class="fa fa-filter"></i> ${__('Remove Billed Containers for Selected Route(s)')}
//                     </button>
//                 </div>
//                 <div style="max-height: 180px; overflow-y: auto; border: 1px solid var(--border-color, #d1d8dd); border-radius: 4px;">
//                     <table class="table table-bordered table-sm table-hover" style="margin-bottom: 0; font-size: 12px;">
//                         <thead style="background: var(--table-header-bg, #f8f9fa); position: sticky; top: 0; z-index: 1;">
//                             <tr>
//                                 <th style="width: 35px; text-align: center;"><input type="checkbox" id="select_all_routes" checked style="cursor: pointer;"></th>
//                                 <th style="width: 35px; text-align: center;">#</th>
//                                 <th>Route Name</th>
//                                 <th>Path (From ➔ To)</th>
//                                 <th style="width: 110px;">Activity</th>
//                                 <th style="width: 95px; text-align: right;">Diesel Amt</th>
//                                 <th style="width: 95px; text-align: right;">Trip Amt</th>
//                             </tr>
//                         </thead>
//                         <tbody id="routes_table_body">${route_rows || '<tr><td colspan="7" class="text-center text-muted">No routes available</td></tr>'}</tbody>
//                     </table>
//                 </div>
//             </div>

//             <div>
//                 <div class="d-flex justify-content-between align-items-center mb-1">
//                     <strong style="font-size: 13px;">${__('Containers')} (<span id="container_count_label">${containers.length}</span>)</strong>
//                     <button type="button" class="btn btn-info btn-xs text-white" id="btn_filter_routes_by_selected_containers">
//                         <i class="fa fa-filter"></i> ${__('Remove Billed Routes for Selected Container(s)')}
//                     </button>
//                 </div>
//                 <div style="max-height: 170px; overflow-y: auto; border: 1px solid var(--border-color, #d1d8dd); border-radius: 4px;">
//                     <table class="table table-bordered table-sm table-hover" style="margin-bottom: 0; font-size: 12px;">
//                         <thead style="background: var(--table-header-bg, #f8f9fa); position: sticky; top: 0; z-index: 1;">
//                             <tr>
//                                 <th style="width: 35px; text-align: center;"><input type="checkbox" id="select_all_containers" checked style="cursor: pointer;"></th>
//                                 <th style="width: 35px; text-align: center;">#</th>
//                                 <th>Container Number</th>
//                                 <th>Type</th>
//                                 <th style="width: 100px; text-align: right;">Weight</th>
//                             </tr>
//                         </thead>
//                         <tbody id="containers_table_body">${container_rows || '<tr><td colspan="5" class="text-center text-muted">No containers available</td></tr>'}</tbody>
//                     </table>
//                 </div>
//             </div>
//         `;

//         let d = new frappe.ui.Dialog({
//             title: __('Filter & Retain Routes / Containers'),
//             size: 'large',
//             fields: [{ fieldtype: 'HTML', fieldname: 'selection_tables', options: combined_html }],
//             primary_action_label: __('Apply Selection'),
//             primary_action() {
//                 let selected_route_ids = [];
//                 d.$wrapper.find('.route-select-chk:checked').each(function() {
//                     selected_route_ids.push(String($(this).data('id')));
//                 });

//                 let selected_container_ids = [];
//                 d.$wrapper.find('.container-select-chk:checked').each(function() {
//                     selected_container_ids.push(String($(this).data('id')));
//                 });

//                 if (routes.length && !selected_route_ids.length) {
//                     frappe.msgprint(__('Please select at least one route.'));
//                     return;
//                 }
//                 if (containers.length && !selected_container_ids.length) {
//                     frappe.msgprint(__('Please select at least one container.'));
//                     return;
//                 }

//                 let kept_routes = routes.filter((r, idx) => selected_route_ids.includes(String(r.name || idx)));
//                 let kept_containers = containers.filter((c, idx) => selected_container_ids.includes(String(c.name || idx)));

//                 apply_records_to_form(frm, kept_routes, kept_containers);

//                 d.hide();
//                 frm.flags.route_validation_done = true;
//                 frm.save();
//                 resolve();
//             }
//         });

//         function refresh_row_indices() {
//             d.$wrapper.find('.route-table-row').each(function(i) { $(this).find('.route-idx').text(i + 1); });
//             d.$wrapper.find('#route_count_label').text(d.$wrapper.find('.route-table-row').length);

//             d.$wrapper.find('.container-table-row').each(function(i) { $(this).find('.container-idx').text(i + 1); });
//             d.$wrapper.find('#container_count_label').text(d.$wrapper.find('.container-table-row').length);
//         }

//         d.$wrapper.on('change', '#select_all_routes', function() {
//             d.$wrapper.find('.route-select-chk').prop('checked', $(this).is(':checked'));
//         });

//         d.$wrapper.on('change', '#select_all_containers', function() {
//             d.$wrapper.find('.container-select-chk').prop('checked', $(this).is(':checked'));
//         });

//         d.$wrapper.on('click', '#btn_filter_containers_by_selected_routes', function() {
//             let selected_route_ids = [];
//             d.$wrapper.find('.route-select-chk:checked').each(function() {
//                 selected_route_ids.push(String($(this).data('id')));
//             });

//             if (!selected_route_ids.length) {
//                 frappe.msgprint(__('Please check at least one route first.'));
//                 return;
//             }

//             let active_routes = routes.filter((r, idx) => selected_route_ids.includes(String(r.name || idx)));
//             let removed_count = 0;

//             d.$wrapper.find('.container-table-row').each(function() {
//                 let $row = $(this);
//                 let c_id = String($row.find('.container-select-chk').data('id'));
//                 let container = containers.find((c, idx) => String(c.name || idx) === c_id);

//                 if (container && active_routes.every(r => is_pair_billed(r, container))) {
//                     $row.remove();
//                     containers = containers.filter((c, idx) => String(c.name || idx) !== c_id);
//                     removed_count++;
//                 }
//             });

//             refresh_row_indices();
//             frappe.show_alert({
//                 message: __(`Removed ${removed_count} container(s) already waybilled for selected route(s)`),
//                 indicator: removed_count ? 'orange' : 'green'
//             }, 3);
//         });

//         d.$wrapper.on('click', '#btn_filter_routes_by_selected_containers', function() {
//             let selected_container_ids = [];
//             d.$wrapper.find('.container-select-chk:checked').each(function() {
//                 selected_container_ids.push(String($(this).data('id')));
//             });

//             if (!selected_container_ids.length) {
//                 frappe.msgprint(__('Please check at least one container first.'));
//                 return;
//             }

//             let active_containers = containers.filter((c, idx) => selected_container_ids.includes(String(c.name || idx)));
//             let removed_count = 0;

//             d.$wrapper.find('.route-table-row').each(function() {
//                 let $row = $(this);
//                 let r_id = String($row.find('.route-select-chk').data('id'));
//                 let route = routes.find((r, idx) => String(r.name || idx) === r_id);

//                 if (route && active_containers.every(c => is_pair_billed(route, c))) {
//                     $row.remove();
//                     routes = routes.filter((r, idx) => String(r.name || idx) !== r_id);
//                     removed_count++;
//                 }
//             });

//             refresh_row_indices();
//             frappe.show_alert({
//                 message: __(`Removed ${removed_count} route(s) already waybilled for selected container(s)`),
//                 indicator: removed_count ? 'orange' : 'green'
//             }, 3);
//         });

//         d.show();
//     });
// }

async function run_route_and_container_dialog(frm, routes = [], containers = []) {
    // Deep copy to prevent live mutation before the user clicks apply
    routes = JSON.parse(JSON.stringify(Array.isArray(routes) ? routes : (frm.doc.route_details || [])));
    containers = JSON.parse(JSON.stringify(Array.isArray(containers) ? containers : (frm.doc.containers || [])));

    let completed_pairs = await get_completed_pairs_for_booking(frm.doc.booking_number, frm.doc.name);

    function is_pair_billed(r, c) {
        return completed_pairs.has(`${get_route_key(r)}||${get_container_key(c)}`);
    }

    // Auto-filter 1: If 1 route remains, filter container options
    if (routes.length === 1 && containers.length > 1) {
        let single_route = routes[0];
        let remaining_containers = containers.filter(c => !is_pair_billed(single_route, c));

        if (!remaining_containers.length) {
            frappe.msgprint(__('All containers have already been waybilled for this route.'));
            return;
        }
        containers = remaining_containers;
    }

    // Auto-filter 2: If 1 container remains, filter route options
    if (containers.length === 1 && routes.length > 1) {
        let single_container = containers[0];
        let remaining_routes = routes.filter(r => !is_pair_billed(r, single_container));

        if (!remaining_routes.length) {
            frappe.msgprint(__('All routes have already been waybilled for this container.'));
            return;
        }
        routes = remaining_routes;
    }

    // If already 1-to-1 or single choice, apply right away
    if (routes.length <= 1 && containers.length <= 1) {
        apply_records_to_form(frm, routes, containers);
        frappe.show_alert({ message: __('Records filtered and updated on the form.'), indicator: 'green' }, 4);
        return;
    }

    // Show interactive selection dialog
    open_selection_modal(frm, routes, containers, is_pair_billed);
}

function open_selection_modal(frm, routes, containers, is_pair_billed) {
    // Unique tracking IDs to avoid array re-indexing issues
    routes.forEach((r, idx) => { r.__dialog_id = String(r.name || `route_${idx}`); });
    containers.forEach((c, idx) => { c.__dialog_id = String(c.name || `container_${idx}`); });

    let route_rows = routes.map((r, index) => {
        let route_name = frappe.utils.escape_html(r.route_name || r.route_master || `Route #${index + 1}`);
        let loading = frappe.utils.escape_html(r.loading || '-');
        let off_loading = frappe.utils.escape_html(r.off_loading || '-');
        let activity = frappe.utils.escape_html(r.activity || '-');

        return `
            <tr class="route-table-row" data-route-id="${r.__dialog_id}">
                <td style="text-align: center; vertical-align: middle;">
                    <input type="checkbox" class="route-select-chk" data-id="${r.__dialog_id}" checked style="cursor: pointer; width: 16px; height: 16px;">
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

    let container_rows = containers.map((c, index) => {
        let container_no = frappe.utils.escape_html(c.container_number || c.container_no || '-');
        let container_type = frappe.utils.escape_html(c.container_type || '-');

        return `
            <tr class="container-table-row" data-container-id="${c.__dialog_id}">
                <td style="text-align: center; vertical-align: middle;">
                    <input type="checkbox" class="container-select-chk" data-id="${c.__dialog_id}" checked style="cursor: pointer; width: 16px; height: 16px;">
                </td>
                <td class="container-idx" style="text-align: center; vertical-align: middle;">${index + 1}</td>
                <td style="font-weight: 500; vertical-align: middle;">${container_no}</td>
                <td style="vertical-align: middle;">${container_type}</td>
                <td style="text-align: right; vertical-align: middle;">${cint(c.container_weight || 0)} KG</td>
            </tr>
        `;
    }).join('');

    let dialog_html = `
        <div class="alert alert-info py-2 px-3 mb-2" style="font-size: 12px;">
            <strong>Booking:</strong> ${frappe.utils.escape_html(frm.doc.booking_number || '-')}
        </div>

        <div class="mb-3">
            <div class="d-flex justify-content-between align-items-center mb-1">
                <strong style="font-size: 13px;">${__('Routes')} (<span id="route_count_label">${routes.length}</span>)</strong>
                <button type="button" class="btn btn-primary btn-xs" id="btn_filter_containers_by_selected_routes">
                    <i class="fa fa-filter"></i> ${__('Remove Billed Containers for Selected Route(s)')}
                </button>
            </div>
            <div style="max-height: 180px; overflow-y: auto; border: 1px solid var(--border-color, #d1d8dd); border-radius: 4px;">
                <table class="table table-bordered table-sm table-hover mb-0" style="font-size: 12px;">
                    <thead style="background: var(--table-header-bg, #f8f9fa); position: sticky; top: 0; z-index: 1;">
                        <tr>
                            <th style="width: 35px; text-align: center;"><input type="checkbox" id="select_all_routes" checked style="cursor: pointer;"></th>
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

        <div>
            <div class="d-flex justify-content-between align-items-center mb-1">
                <strong style="font-size: 13px;">${__('Containers')} (<span id="container_count_label">${containers.length}</span>)</strong>
                <button type="button" class="btn btn-info btn-xs text-white" id="btn_filter_routes_by_selected_containers">
                    <i class="fa fa-filter"></i> ${__('Remove Billed Routes for Selected Container(s)')}
                </button>
            </div>
            <div style="max-height: 170px; overflow-y: auto; border: 1px solid var(--border-color, #d1d8dd); border-radius: 4px;">
                <table class="table table-bordered table-sm table-hover mb-0" style="font-size: 12px;">
                    <thead style="background: var(--table-header-bg, #f8f9fa); position: sticky; top: 0; z-index: 1;">
                        <tr>
                            <th style="width: 35px; text-align: center;"><input type="checkbox" id="select_all_containers" checked style="cursor: pointer;"></th>
                            <th style="width: 35px; text-align: center;">#</th>
                            <th>Container Number</th>
                            <th>Type</th>
                            <th style="width: 100px; text-align: right;">Weight</th>
                        </tr>
                    </thead>
                    <tbody id="containers_table_body">${container_rows || '<tr><td colspan="5" class="text-center text-muted">No containers available</td></tr>'}</tbody>
                </table>
            </div>
        </div>
    `;

    let d = new frappe.ui.Dialog({
        title: __('Filter & Retain Routes / Containers'),
        size: 'large',
        fields: [{ fieldtype: 'HTML', fieldname: 'selection_tables', options: dialog_html }],
        primary_action_label: __('Apply Selection'),
        primary_action() {
            let selected_route_ids = [];
            d.$wrapper.find('.route-select-chk:checked').each(function() {
                selected_route_ids.push(String($(this).data('id')));
            });

            let selected_container_ids = [];
            d.$wrapper.find('.container-select-chk:checked').each(function() {
                selected_container_ids.push(String($(this).data('id')));
            });

            if (routes.length && !selected_route_ids.length) {
                frappe.msgprint(__('Please select at least one route.'));
                return;
            }
            if (containers.length && !selected_container_ids.length) {
                frappe.msgprint(__('Please select at least one container.'));
                return;
            }

            let kept_routes = routes.filter(r => selected_route_ids.includes(r.__dialog_id));
            let kept_containers = containers.filter(c => selected_container_ids.includes(c.__dialog_id));

            // Write selections directly onto the form child tables
            apply_records_to_form(frm, kept_routes, kept_containers);

            d.hide();
            frappe.show_alert({
                message: __('Selections applied to form. Remember to save your document.'),
                indicator: 'green'
            }, 5);
        }
    });

    function refresh_row_indices() {
        d.$wrapper.find('.route-table-row').each(function(i) { $(this).find('.route-idx').text(i + 1); });
        d.$wrapper.find('#route_count_label').text(d.$wrapper.find('.route-table-row').length);

        d.$wrapper.find('.container-table-row').each(function(i) { $(this).find('.container-idx').text(i + 1); });
        d.$wrapper.find('#container_count_label').text(d.$wrapper.find('.container-table-row').length);
    }

    // Select all events
    d.$wrapper.on('change', '#select_all_routes', function() {
        d.$wrapper.find('.route-select-chk').prop('checked', $(this).is(':checked'));
    });
    d.$wrapper.on('change', '#select_all_containers', function() {
        d.$wrapper.find('.container-select-chk').prop('checked', $(this).is(':checked'));
    });

    // Remove containers already billed for selected routes
    d.$wrapper.on('click', '#btn_filter_containers_by_selected_routes', function() {
        let selected_route_ids = [];
        d.$wrapper.find('.route-select-chk:checked').each(function() {
            selected_route_ids.push(String($(this).data('id')));
        });

        if (!selected_route_ids.length) {
            frappe.msgprint(__('Please check at least one route first.'));
            return;
        }

        let active_routes = routes.filter(r => selected_route_ids.includes(r.__dialog_id));
        let removed_count = 0;

        d.$wrapper.find('.container-table-row').each(function() {
            let $row = $(this);
            let c_id = String($row.find('.container-select-chk').data('id'));
            let container = containers.find(c => c.__dialog_id === c_id);

            if (container && active_routes.every(r => is_pair_billed(r, container))) {
                $row.remove();
                containers = containers.filter(c => c.__dialog_id !== c_id);
                removed_count++;
            }
        });

        refresh_row_indices();
        frappe.show_alert({
            message: __(`Removed ${removed_count} container(s) already waybilled for selected route(s)`),
            indicator: removed_count ? 'orange' : 'green'
        }, 3);
    });

    // Remove routes already billed for selected containers
    d.$wrapper.on('click', '#btn_filter_routes_by_selected_containers', function() {
        let selected_container_ids = [];
        d.$wrapper.find('.container-select-chk:checked').each(function() {
            selected_container_ids.push(String($(this).data('id')));
        });

        if (!selected_container_ids.length) {
            frappe.msgprint(__('Please check at least one container first.'));
            return;
        }

        let active_containers = containers.filter(c => selected_container_ids.includes(c.__dialog_id));
        let removed_count = 0;

        d.$wrapper.find('.route-table-row').each(function() {
            let $row = $(this);
            let r_id = String($row.find('.route-select-chk').data('id'));
            let route = routes.find(r => r.__dialog_id === r_id);

            if (route && active_containers.every(c => is_pair_billed(route, c))) {
                $row.remove();
                routes = routes.filter(r => r.__dialog_id !== r_id);
                removed_count++;
            }
        });

        refresh_row_indices();
        frappe.show_alert({
            message: __(`Removed ${removed_count} route(s) already waybilled for selected container(s)`),
            indicator: removed_count ? 'orange' : 'green'
        }, 3);
    });

    d.show();
}

function update_container_qty(frm) {
    const count = (frm.doc.containers || []).length;
    frm.set_value("container_qty", count);
}

function apply_project_field_visibility(frm) {
    reset_all_fields_visibility(frm);

    if (!frm.doc.project) return;

    frappe.db.get_doc('Project', frm.doc.project).then(project_doc => {
        const rows = project_doc.custom_hidden_waybill_fields || [];
        if (rows.length === 0) return;

        // The 'field' key stores the fieldname directly because of field:field_name autoname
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

function calculate_booking_route_totals(frm) {
    const set_field_value = (fieldname, value) => {
        if (frm.fields_dict[fieldname]) {
            frm.set_value(fieldname, value);
        }
    };

    if (frm.doc.transporter) {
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
    const rows = frm.doc.route_details || [];

    rows.forEach((row, index) => {
        row.idx = index + 1;
        total_km += flt(row.km);
        total_diesel_amount += flt(row.diesel_amount);
        total_trip_sum += flt(row.trip_amount);
    });

    frm.refresh_field("route_details");

    set_field_value("custom_total_trip_km", total_km);
    set_field_value("total_trip_km", total_km);

    set_field_value("custom_total_diesel_cost", flt(total_diesel_amount, 2));
    set_field_value("total_diesel_cost", flt(total_diesel_amount, 2));

    set_field_value("custom_total_trip_amount", flt(total_trip_sum, 2));
    set_field_value("total_trip_amount", flt(total_trip_sum, 2));

    set_field_value("custom_legs", rows.length);
    set_field_value("legs", rows.length);
}
