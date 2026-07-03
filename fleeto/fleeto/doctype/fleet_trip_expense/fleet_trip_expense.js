// Copyright (c) 2026, atta and contributors
// For license information, please see license.txt

frappe.ui.form.on("Fleet Trip Expense", {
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
	},
});
