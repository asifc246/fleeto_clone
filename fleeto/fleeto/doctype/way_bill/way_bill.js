frappe.ui.form.on("Way Bill", {
	onload(frm) {
		if (!frm.doc.company) {
			frm.set_value("company", frappe.defaults.get_user_default("Company"));
		}
	},

	refresh(frm) {
		calculate_trip_totals(frm);
		setup_trip_expense_actions(frm);
		set_fleet_queries(frm);
		frm.toggle_display("truck_driver_assign", frm.doc.docstatus === 1);
		render_trip_expenses_html(frm);
	},

	route_details_add(frm) {
		calculate_trip_totals(frm);
	},

	route_details_remove(frm) {
		calculate_trip_totals(frm);
	},

	driver(frm) {
		set_vehicle_from_driver(frm);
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

function calculate_row_fuel(frm, cdt, cdn) {
	let row = locals[cdt][cdn];

	if (flt(row.km) && flt(row.fuel_average)) {
		row.diesel_liters = flt(row.km) / flt(row.fuel_average);
		row.diesel_amount = flt(row.diesel_liters) * flt(row.diesel_price);
	} else {
		row.diesel_liters = 0;
		row.diesel_amount = 0;
	}

	frm.refresh_field("route_details");
	calculate_trip_totals(frm);
}

function calculate_trip_totals(frm) {
	let total_km = 0;
	let total_diesel_amount = 0;
	let total_trip_sum = 0;

	(frm.doc.route_details || []).forEach((row, index) => {
		row.idx = index + 1;
		total_km += flt(row.km);
		total_diesel_amount += flt(row.diesel_amount);
		total_trip_sum += flt(row.trip_amount);
	});

	frm.refresh_field("route_details");
	frm.set_value("total_trip_km", total_km);
	frm.set_value("total_diesel_cost", total_diesel_amount);
	frm.set_value("total_trip_amount", total_trip_sum);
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

	frappe.call({
		method: "fleeto.api.trip_expense.get_trip_expenses_html",
		args: {
			way_bill_name: frm.doc.name,
		},
		callback(r) {
			html_field.$wrapper.html(r.message || "");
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

							create_trip_expense_from_way_bill(frm, {
								amount,
								expense_type: values.expense_type,
								remarks: values.remarks,
							});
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
				message: __("Trip Expense created: {0}", [tripExpenseName]),
				indicator: "green",
			});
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

	frappe.db.get_value("Driver", frm.doc.driver, "custom_assigned_vehicle", (r) => {
		frm.set_value("vehicle", r?.custom_assigned_vehicle || "");
		set_fleet_queries(frm);
	});
}
