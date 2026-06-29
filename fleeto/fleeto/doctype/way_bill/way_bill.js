frappe.ui.form.on("Way Bill", {
	onload(frm) {
		if (!frm.doc.company) {
			frm.set_value("company", frappe.defaults.get_user_default("Company"));
		}
		if (frm.doc.driver && !frm.doc.vehicle) {
			set_vehicle_from_driver(frm);
		}
	},

	refresh(frm) {
		frm._fleeto_previous_status = frm.doc.status;
		if (frm.doc.docstatus === 0) {
			calculate_trip_totals(frm);
		}
		setup_trip_expense_actions(frm);
		setup_driver_payment_actions(frm);
		setup_trip_expense_payment_actions(frm);
		set_fleet_queries(frm);
		frm.toggle_display("truck_driver_assign", frm.doc.docstatus === 1);
		render_trip_expenses_html(frm);
	},

	status(frm) {
		const new_status = (frm.doc.status || "").trim();
		if (new_status === "Leave") {
			check_diesel_payment_before_leave(frm, frm._fleeto_previous_status);
		} else {
			frm._fleeto_previous_status = new_status;
		}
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

	driver(frm) {
		set_vehicle_from_driver(frm);
	},

	project(frm) {
		if (frm.doc.driver) {
			set_vehicle_from_driver(frm);
		}
		set_fleet_queries(frm);
	},

	customer(frm) {
		if (frm.doc.driver) {
			set_vehicle_from_driver(frm);
		}
		set_fleet_queries(frm);
	},

	company(frm) {
		if (frm.doc.driver) {
			set_vehicle_from_driver(frm);
		}
		set_fleet_queries(frm);
	},
});

frappe.ui.form.on("Route Details", {
	route_master(frm, cdt, cdn) {
		let row = locals[cdt][cdn];

		if (row.route_master) {
			frappe.db.get_value(
				"Transport Route",
				row.route_master,
				["km", "fuel_average", "diesel_price", "trip_amount"],
				(r) => {
					if (r) {
						frappe.model.set_value(cdt, cdn, "km", flt(r.km));
						frappe.model.set_value(cdt, cdn, "fuel_average", flt(r.fuel_average));
						frappe.model.set_value(cdt, cdn, "diesel_price", flt(r.diesel_price));
						frappe.model.set_value(cdt, cdn, "trip_amount", flt(r.trip_amount));

						calculate_row_fuel(frm, cdt, cdn);
					}
				}
			);
		} else {
			frappe.model.set_value(cdt, cdn, "km", 0);
			frappe.model.set_value(cdt, cdn, "fuel_average", 0);
			frappe.model.set_value(cdt, cdn, "diesel_price", 0);
			frappe.model.set_value(cdt, cdn, "trip_amount", 0);

			calculate_row_fuel(frm, cdt, cdn);
		}
	},

	km(frm, cdt, cdn) {
		calculate_row_fuel(frm, cdt, cdn);
	},

	fuel_average(frm, cdt, cdn) {
		calculate_row_fuel(frm, cdt, cdn);
	},

	diesel_price(frm, cdt, cdn) {
		calculate_row_fuel(frm, cdt, cdn);
	},

	trip_amount(frm) {
		calculate_trip_totals(frm);
	},
});

function get_way_bill_field_precision(frm, fieldname, fallback = 2) {
	const df = frm.fields_dict[fieldname]?.df;
	return df?.precision != null ? cint(df.precision) : fallback;
}

function calculate_row_fuel(frm, cdt, cdn) {
	let row = locals[cdt][cdn];
	const diesel_precision = get_way_bill_field_precision(frm, "total_diesel_cost", 2);

	if (flt(row.km) && flt(row.fuel_average)) {
		row.diesel_liters = flt(row.km) / flt(row.fuel_average);
		row.diesel_amount = flt(flt(row.diesel_liters) * flt(row.diesel_price), diesel_precision);
	} else {
		row.diesel_liters = 0;
		row.diesel_amount = 0;
	}

	frm.refresh_field("route_details");
	if (frm.doc.docstatus === 0) {
		calculate_trip_totals(frm);
	}
}

function calculate_trip_totals(frm) {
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

	frm.refresh_field("route_details");
	frm.set_value("total_trip_km", total_km);
	frm.set_value("total_diesel_cost", flt(total_diesel_amount, diesel_precision));
	frm.set_value("total_trip_amount", flt(total_trip_sum, trip_amount_precision));
	frm.set_value("legs", (frm.doc.route_details || []).length);
}

function render_trip_expenses_html(frm) {
	const html_field = frm.get_field("trip_expenses_html");
	if (!html_field) {
		return;
	}

	if (frm.is_new()) {
		html_field.$wrapper.html(
			`<p class="text-muted">${__("Save the Way Bill to view trip expenses.")}</p>`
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
			frappe.set_route("List", "Trip Expense", { way_bill: frm.doc.name });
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
								"No expense type mapping found. Please configure Waybill Expense Account Settings first."
							)
						);
						return;
					}

					frappe.prompt(
						[
							{
								fieldname: "amount",
								label: __("Amount"),
								fieldtype: "Currency",
								reqd: 1,
							},
							{
								fieldname: "expense_type",
								label: __("Expense Type"),
								fieldtype: "Select",
								options: `\n${expenseTypes.join("\n")}`,
								default: expenseTypes[0],
								reqd: 1,
							},
							{
								fieldname: "remarks",
								label: __("Remarks"),
								fieldtype: "Small Text",
							},
						],
						(values) => {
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
								}
							);
						},
						__("Create Trip Expense"),
						__("Create")
					);
				},
			});
		},
		__("Create")
	);
}

function setup_trip_expense_payment_actions(frm) {
	const payLabel = __("Pay Expenses");
	frm.remove_custom_button(payLabel, __("Actions"));
	frm.remove_custom_button(payLabel);

	if (frm.is_new() || frm.doc.docstatus !== 1) {
		return;
	}

	frappe.call({
		method: "fleeto.api.driver_payment.get_payable_trip_expenses_for_way_bill",
		args: { way_bill_name: frm.doc.name },
		callback(r) {
			const expenses = r.message?.expenses || [];
			if (!expenses.length) {
				return;
			}

			frm.add_custom_button(
				payLabel,
				() => {
					fleeto.trip_expense_payment.prompt_way_bill(frm, () => {
						frm.reload_doc();
						render_trip_expenses_html(frm);
					});
				},
				__("Actions")
			);
		},
		error() {
			// Ignore transient failures while loading the form.
		},
	});
}

function setup_driver_payment_actions(frm) {
	const payLabel = __("Pay Driver (Diesel)");
	frm.remove_custom_button(payLabel, __("Actions"));
	frm.remove_custom_button(payLabel);

	if (frm.is_new() || frm.doc.docstatus !== 1 || flt(frm.doc.total_diesel_cost) <= 0) {
		return;
	}

	frappe.call({
		method: "fleeto.api.driver_payment.get_diesel_payment_status",
		args: { way_bill_name: frm.doc.name },
		callback(r) {
			const status = r.message || {};
			if (!status.can_pay_diesel) {
				return;
			}

			const confirmMessage = status.trip_expense
				? __("Submit Payment Entry for outstanding diesel on this Way Bill?")
				: __(
						"No active diesel Trip Expense found. Create a new one, post Journal Entry, and submit Payment Entry?"
				  );

			frm.add_custom_button(
				payLabel,
				() => {
					frappe.confirm(confirmMessage, () => {
						frappe.call({
							method: "fleeto.api.driver_payment.create_driver_payment_entry",
							args: { way_bill_names: [frm.doc.name] },
							freeze: true,
							callback(res) {
								if (!res.message?.payment_entry) {
									return;
								}
								frappe.show_alert({
									message:
										res.message.message || __("Driver payment submitted."),
									indicator: "green",
								});
								frm.reload_doc();
							},
							error() {
								frm.reload_doc();
							},
						});
					});
				},
				__("Actions")
			);
		},
		error() {
			// Ignore transient failures while loading the form.
		},
	});
}

function check_diesel_payment_before_leave(frm, previous_status) {
	if (flt(frm.doc.total_diesel_cost) <= 0) {
		return;
	}

	frappe.call({
		method: "fleeto.api.driver_payment.get_diesel_payment_status",
		args: { way_bill_name: frm.doc.name },
		callback(r) {
			const status = r.message || {};
			if (status.can_leave) {
				frm._fleeto_previous_status = frm.doc.status;
				return;
			}
			frappe.msgprint({
				title: __("Diesel Payment Required"),
				message: status.message || __("Diesel expense must be fully paid before leaving."),
				indicator: "red",
			});
			frm.set_value("status", previous_status || "On Road");
		},
		error() {
			frm.set_value("status", previous_status || "On Road");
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
			frappe.set_route("Form", "Trip Expense", tripExpenseName);
		},
	});
}

function set_fleet_queries(frm) {
	if (frm.doc.docstatus === 1) {
		return;
	}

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
}

function set_vehicle_from_driver(frm) {
	if (!frm.doc.driver) {
		frm.set_value("vehicle", "");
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
		},
		callback(r) {
			const data = r.message || {};
			frm.set_value("vehicle", data.vehicle || "");
			set_fleet_queries(frm);
		},
	});
}
