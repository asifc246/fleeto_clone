frappe.provide("fleeto.trip_expense_payment");

fleeto.trip_expense_payment.submit = function (trip_expense_payments, options = {}) {
	return frappe.call({
		method: "fleeto.api.driver_payment.create_trip_expense_payment_entry",
		args: {
			trip_expense_payments: JSON.stringify(trip_expense_payments),
		},
		freeze: true,
		callback: options.callback,
		error: options.error,
	});
};

fleeto.trip_expense_payment.prompt_single = function ({
	trip_expense_name,
	expense_type,
	outstanding_amount,
	currency,
	on_success,
}) {
	const outstanding = flt(outstanding_amount);
	if (outstanding <= 0) {
		frappe.msgprint(__("This Trip Expense has no outstanding amount to pay."));
		return;
	}

	frappe.prompt(
		[
			{
				fieldname: "pay_amount",
				label: __("Payment Amount"),
				fieldtype: "Currency",
				options: currency || frappe.defaults.get_default("currency"),
				default: outstanding,
				reqd: 1,
				description: __("Outstanding: {0}", [
					format_currency(
						outstanding,
						currency || frappe.defaults.get_default("currency")
					),
				]),
			},
		],
		(values) => {
			const pay_amount = flt(values.pay_amount);
			if (pay_amount <= 0) {
				frappe.msgprint(__("Payment amount must be greater than zero."));
				return;
			}
			if (pay_amount > outstanding) {
				frappe.msgprint(__("Payment amount cannot exceed outstanding amount."));
				return;
			}

			const label = expense_type || trip_expense_name;
			const confirmMessage =
				pay_amount < outstanding
					? __("Submit partial payment of {0} for {1}?", [
							format_currency(pay_amount, currency),
							label,
					  ])
					: __("Submit full payment of {0} for {1}?", [
							format_currency(pay_amount, currency),
							label,
					  ]);

			frappe.confirm(confirmMessage, () => {
				fleeto.trip_expense_payment.submit(
					[{ trip_expense: trip_expense_name, pay_amount }],
					{
						callback(r) {
							if (!r.message?.payment_entry) {
								return;
							}
							frappe.show_alert({
								message: r.message.message || __("Driver payment submitted."),
								indicator: "green",
							});
							if (on_success) {
								on_success(r);
							}
						},
						error() {
							if (on_success) {
								on_success();
							}
						},
					}
				);
			});
		},
		__("Pay Driver"),
		__("Submit Payment")
	);
};

function populate_payment_grid(table_field, expenses) {
	table_field.df.data = [];

	for (const row of expenses) {
		table_field.df.data.push({
			trip_expense: row.name,
			expense_type: row.expense_type,
			outstanding_amount: flt(row.outstanding_amount),
			pay_amount: 0,
		});
	}

	table_field.grid.refresh();
	bind_payment_grid_handlers(table_field);
}

function bind_payment_grid_handlers(table_field) {
	const grid = table_field.grid;
	if (!grid || grid._fleeto_payment_bound) {
		return;
	}
	grid._fleeto_payment_bound = true;

	grid.wrapper.on("change", ".grid-row-check", function () {
		if (!$(this).prop("checked")) {
			return;
		}
		const $row = $(this).closest(".grid-row");
		const row_name = $row.attr("data-name");
		if (!row_name || !locals[grid.doctype] || !locals[grid.doctype][row_name]) {
			return;
		}
		const doc = locals[grid.doctype][row_name];
		if (!flt(doc.pay_amount)) {
			frappe.model.set_value(
				grid.doctype,
				row_name,
				"pay_amount",
				flt(doc.outstanding_amount)
			);
		}
	});
}

function get_selected_payment_rows(table_field) {
	const rows = [];
	for (const grid_row of table_field.grid?.grid_rows || []) {
		const checked = grid_row.row_check?.find(".grid-row-check").prop("checked");
		if (checked) {
			rows.push(grid_row.doc);
		}
	}
	return rows;
}

fleeto.trip_expense_payment.prompt_way_bill = function (frm, on_success) {
	frappe.call({
		method: "fleeto.api.driver_payment.get_payable_trip_expenses_for_way_bill",
		args: { way_bill_name: frm.doc.name },
		callback(r) {
			const expenses = r.message?.expenses || [];
			const currency = r.message?.currency || frappe.defaults.get_default("currency");

			if (!expenses.length) {
				frappe.msgprint(
					__("No posted Trip Expenses with outstanding amount on this Way Bill.")
				);
				return;
			}

			const dialog = new frappe.ui.Dialog({
				title: __("Pay Expenses"),
				fields: [
					{
						fieldtype: "HTML",
						fieldname: "help",
						options: `<p class="text-muted small">${__(
							"Select the expenses to pay, then set the payment amount for each. Only selected rows are included in the Payment Entry."
						)}</p>`,
					},
					{
						fieldname: "payments",
						fieldtype: "Table",
						label: __("Trip Expenses"),
						cannot_add_rows: true,
						cannot_delete_rows: true,
						in_place_edit: true,
						fields: [
							{
								fieldname: "trip_expense",
								fieldtype: "Link",
								options: "Trip Expense",
								label: __("Trip Expense"),
								in_list_view: 1,
								read_only: 1,
							},
							{
								fieldname: "expense_type",
								fieldtype: "Data",
								label: __("Expense Type"),
								in_list_view: 1,
								read_only: 1,
							},
							{
								fieldname: "outstanding_amount",
								fieldtype: "Currency",
								options: currency,
								label: __("Outstanding"),
								in_list_view: 1,
								read_only: 1,
							},
							{
								fieldname: "pay_amount",
								fieldtype: "Currency",
								options: currency,
								label: __("Pay Amount"),
								in_list_view: 1,
							},
						],
					},
				],
				primary_action_label: __("Submit Payment"),
				primary_action() {
					const table_field = dialog.fields_dict.payments;
					const rows = get_selected_payment_rows(table_field);
					const trip_expense_payments = [];

					for (const row of rows) {
						const outstanding = flt(row.outstanding_amount);
						let pay_amount = flt(row.pay_amount);
						if (!pay_amount) {
							pay_amount = outstanding;
						}

						if (pay_amount <= 0) {
							continue;
						}
						if (pay_amount > outstanding) {
							frappe.msgprint(
								__("Pay amount for {0} cannot exceed outstanding amount.", [
									row.trip_expense,
								])
							);
							return;
						}

						trip_expense_payments.push({
							trip_expense: row.trip_expense,
							pay_amount,
						});
					}

					if (!trip_expense_payments.length) {
						frappe.msgprint(
							__("Select at least one Trip Expense and enter a payment amount.")
						);
						return;
					}

					dialog.hide();
					fleeto.trip_expense_payment.submit(trip_expense_payments, {
						callback(res) {
							if (!res.message?.payment_entry) {
								return;
							}
							frappe.show_alert({
								message: res.message.message || __("Driver payment submitted."),
								indicator: "green",
							});
							if (on_success) {
								on_success(res);
							}
						},
						error() {
							if (on_success) {
								on_success();
							}
						},
					});
				},
			});

			dialog.show();
			populate_payment_grid(dialog.fields_dict.payments, expenses);
		},
	});
};
