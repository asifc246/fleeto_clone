// Copyright (c) 2026, atta and contributors
// For license information, please see license.txt

frappe.ui.form.on("Trip Expense", {
	before_submit(frm) {
		if (!frm.doc.journal_entry) {
			frappe.throw(
				__(
					"Create and submit a Journal Entry before submitting this Trip Expense. Use the Post Trip Expense button."
				),
				__("Journal Entry Required")
			);
		}
	},

	refresh(frm) {
		fleeto.trip_expense_cap.patch_save(frm);

		if (frm.is_new()) {
			return;
		}

		frm.remove_custom_button(__("Post Trip Expense"), __("Create"));
		frm.remove_custom_button(__("Post Trip Expense"));
		frm.remove_custom_button(__("View Journal Entry"), __("View"));
		frm.remove_custom_button(__("View Journal Entry"));
		frm.remove_custom_button(__("Pay Driver"), __("Actions"));
		frm.remove_custom_button(__("Pay Driver (Diesel)"), __("Actions"));
		frm.remove_custom_button(__("Pay Driver (Diesel)"));
		frm.remove_custom_button(__("View Payment Entry"), __("View"));
		frm.remove_custom_button(__("View Payment Entry"));
		frm.remove_custom_button(__("Cancel Payment"), __("Actions"));
		frm.remove_custom_button(__("Cancel Payment"));

		if (!frm.doc.journal_entry && frm.doc.docstatus < 2) {
			frm.add_custom_button(
				__("Post Trip Expense"),
				() => {
					if (frm.__posting_trip_expense) {
						return;
					}

					frappe.confirm(
						__("Create Journal Entry and submit this Trip Expense?"),
						() => {
							if (frm.__posting_trip_expense) {
								return;
							}

							fleeto.trip_expense_cap.check_and_confirm(
								{
									way_bill_name: frm.doc.way_bill,
									amount: frm.doc.amount,
									expense_type: frm.doc.expense_type,
									trip_expense_name: frm.doc.name,
								},
								() => {
									frm.__posting_trip_expense = true;
									frappe.call({
										method: "fleeto.api.trip_expense.post_trip_expense_api",
										args: { trip_expense_name: frm.doc.name },
										freeze: true,
										callback(r) {
											if (!r.message?.name) {
												return;
											}
											frappe.show_alert({
												message:
													r.message.message ||
													__("Trip Expense posted."),
												indicator: "green",
											});
											frm.reload_doc();
										},
										always() {
											frm.__posting_trip_expense = false;
										},
									});
								}
							);
						}
					);
				},
				__("Create")
			);
		}

		if (frm.doc.journal_entry) {
			frm.add_custom_button(
				__("View Journal Entry"),
				() => {
					frappe.set_route("Form", "Journal Entry", frm.doc.journal_entry);
				},
				__("View")
			);
		}

		if (
			frm.doc.docstatus === 1 &&
			frm.doc.journal_entry &&
			flt(frm.doc.outstanding_amount) > 0
		) {
			frm.add_custom_button(
				__("Pay Driver"),
				() => {
					fleeto.trip_expense_payment.prompt_single({
						trip_expense_name: frm.doc.name,
						expense_type: frm.doc.expense_type,
						outstanding_amount: frm.doc.outstanding_amount,
						currency: frm.doc.currency,
						on_success() {
							frm.reload_doc();
						},
					});
				},
				__("Actions")
			);
		}

		if (frm.doc.payment_entry) {
			frm.add_custom_button(
				__("View Payment Entry"),
				() => {
					frappe.set_route("Form", "Payment Entry", frm.doc.payment_entry);
				},
				__("View")
			);
		}

		if (frm.doc.docstatus === 1 && (frm.doc.payment_entry || flt(frm.doc.paid_amount) > 0)) {
			setup_cancel_payment_button(frm);
		}
	},
});

function setup_cancel_payment_button(frm) {
	frappe.call({
		method: "fleeto.api.driver_payment.get_payment_entry_for_trip_expense",
		args: { trip_expense_name: frm.doc.name },
		callback(r) {
			const paymentEntry = r.message;
			if (!paymentEntry) {
				return;
			}

			frappe.db.get_value("Payment Entry", paymentEntry, "docstatus").then((res) => {
				if (cint(res.message?.docstatus) !== 1) {
					return;
				}

				frm.add_custom_button(
					__("Cancel Payment"),
					() => {
						frappe.confirm(
							__(
								"Cancel Payment Entry {0}? You can cancel this Trip Expense afterwards.",
								[paymentEntry]
							),
							() => {
								frappe.call({
									method: "fleeto.api.driver_payment.cancel_driver_payment_for_trip_expense",
									args: { trip_expense_name: frm.doc.name },
									freeze: true,
									callback(res) {
										frappe.show_alert({
											message:
												res.message?.message ||
												__("Payment Entry cancelled."),
											indicator: "green",
										});
										frm.reload_doc();
									},
								});
							}
						);
					},
					__("Actions")
				);
			});
		},
	});
}
