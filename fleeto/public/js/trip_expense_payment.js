window.fleeto = window.fleeto || {};
fleeto.trip_expense_payment = fleeto.trip_expense_payment || {};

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

function populate_payment_grid(table_field, expenses, dialog, currency) {
	table_field.df.data = [];

	for (const row of expenses) {
		table_field.df.data.push({
			trip_expense: row.name,
			way_bill: row.way_bill || "",
			expense_type: row.expense_type,
			outstanding_amount: flt(row.outstanding_amount),
			pay_amount: 0,
		});
	}

	table_field.grid.refresh();
	setTimeout(() => bind_payment_grid_handlers(table_field, dialog, currency), 200);
}

function update_payment_total(dialog, table_field, currency) {
	if (!dialog?.fields_dict?.payment_total) {
		return;
	}

	let total = 0;
	for (const row of get_selected_payment_rows(table_field)) {
		const outstanding = flt(row.outstanding_amount);
		let pay_amount = flt(row.pay_amount);
		if (!pay_amount) {
			pay_amount = outstanding;
		}
		total += pay_amount;
	}

	dialog.fields_dict.payment_total.$wrapper
		.find(".fleeto-payment-total-value")
		.text(format_currency(total, currency));
}

function sync_row_pay_amount(grid, row_name, checked) {
	const grid_row = grid.grid_rows_by_docname?.[row_name];
	if (!grid_row?.doc) {
		return;
	}

	const amount = checked ? flt(grid_row.doc.outstanding_amount) : 0;
	grid_row.doc.pay_amount = amount;

	if (locals[grid.doctype]?.[row_name]) {
		locals[grid.doctype][row_name].pay_amount = amount;
	}

	const field = grid_row.on_grid_fields_dict?.pay_amount;
	if (field?.set_value) {
		field.set_value(amount);
	} else {
		grid_row.refresh_field("pay_amount");
	}

	const $input = grid_row.row?.find('[data-fieldname="pay_amount"] input');
	if ($input?.length) {
		$input.val(amount).trigger("change");
	}
}

function bind_payment_grid_handlers(table_field, dialog, currency) {
	const grid = table_field.grid;
	if (!grid) {
		return;
	}

	const update_total = () => update_payment_total(dialog, table_field, currency);

	grid.wrapper
		.off("click.fleeto-payment")
		.on("click.fleeto-payment", ".grid-row-check", function (e) {
			setTimeout(() => {
				const $check = $(e.currentTarget);
				const checked = $check.prop("checked");
				const is_select_all = $check.parents(".grid-heading-row:first").length !== 0;

				if (is_select_all) {
					for (const grid_row of grid.grid_rows || []) {
						sync_row_pay_amount(grid, grid_row.doc.name, checked);
					}
				} else {
					sync_row_pay_amount(
						grid,
						$check.closest(".grid-row").attr("data-name"),
						checked
					);
				}
				update_total();
			}, 50);
		});

	grid.wrapper
		.off("input.fleeto-payment change.fleeto-pay-input")
		.on(
			"input.fleeto-payment change.fleeto-pay-input",
			'[data-fieldname="pay_amount"] input',
			update_total
		);

	update_total();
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

function build_payment_table_fields(currency, show_way_bill) {
	const fields = [
		{
			fieldname: "trip_expense",
			fieldtype: "Link",
			options: "Fleet Trip Expense",
			label: __("Trip Expense"),
			in_list_view: 1,
			read_only: 1,
		},
	];

	if (show_way_bill) {
		fields.push({
			fieldname: "way_bill",
			fieldtype: "Link",
			options: "Project Waybill",
			label: __("Project Waybill"),
			in_list_view: 1,
			read_only: 1,
		});
	}

	fields.push(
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
		}
	);

	return fields;
}

fleeto.trip_expense_payment.show_dialog = function ({
	expenses,
	currency,
	show_way_bill = false,
	on_success,
	title,
}) {
	currency = currency || frappe.defaults.get_default("currency");

	const dialog = new frappe.ui.Dialog({
		title: title || __("Pay Expenses"),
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
				fields: build_payment_table_fields(currency, show_way_bill),
			},
			{
				fieldtype: "HTML",
				fieldname: "payment_total",
				options: `<div class="fleeto-payment-total text-end mt-2">
					<strong>${__("Total Pay")}:</strong>
					<span class="fleeto-payment-total-value">${format_currency(0, currency)}</span>
				</div>`,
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
	populate_payment_grid(dialog.fields_dict.payments, expenses, dialog, currency);
};

fleeto.trip_expense_payment.prompt_way_bill = function (frm, on_success) {
	frappe.call({
		method: "fleeto.api.driver_payment.get_payable_trip_expenses_for_way_bill",
		args: { way_bill_name: frm.doc.name },
		callback(r) {
			const expenses = r.message?.expenses || [];
			const currency = r.message?.currency || frappe.defaults.get_default("currency");

			if (!expenses.length) {
				frappe.msgprint(
					__("No posted Trip Expenses with outstanding amount on this Project Waybill.")
				);
				return;
			}

			fleeto.trip_expense_payment.show_dialog({
				expenses,
				currency,
				show_way_bill: false,
				on_success,
			});
		},
	});
};

fleeto.trip_expense_payment.prompt_way_bills = function (way_bill_names, on_success) {
	frappe.call({
		method: "fleeto.api.driver_payment.get_payable_trip_expenses_for_way_bills",
		args: { way_bill_names },
		callback(r) {
			const expenses = r.message?.expenses || [];
			const currency = r.message?.currency || frappe.defaults.get_default("currency");
			const way_bills = r.message?.way_bills || [];

			if (!expenses.length) {
				frappe.msgprint(
					__(
						"No posted Trip Expenses with outstanding amount on the selected Project Waybill(s)."
					)
				);
				return;
			}

			fleeto.trip_expense_payment.show_dialog({
				expenses,
				currency,
				show_way_bill: way_bills.length > 1,
				title: __("Pay Expenses ({0} Project Waybill(s))", [way_bills.length]),
				on_success,
			});
		},
	});
};
