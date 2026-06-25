// Copyright (c) 2026, atta and contributors
// For license information, please see license.txt

frappe.ui.form.on("Trip Expense", {
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}

		frm.remove_custom_button(__("Create Accounting Entry"), __("Create"));
		frm.remove_custom_button(__("Create Accounting Entry"));
		frm.remove_custom_button(__("View Journal Entry"), __("View"));
		frm.remove_custom_button(__("View Journal Entry"));

		if (!frm.doc.journal_entry && frm.doc.docstatus < 2) {
			frm.add_custom_button(
				__("Create Accounting Entry"),
				() => {
					if (frm.__creating_accounting_entry) {
						return;
					}

					frappe.confirm(__("Create a Journal Entry for this Trip Expense?"), () => {
						frm.__creating_accounting_entry = true;
						frappe.call({
							method: "fleeto.api.trip_expense.create_accounting_entry_for_trip_expense",
							args: { trip_expense_name: frm.doc.name },
							freeze: true,
							callback(r) {
								if (!r.message?.name) {
									return;
								}
								frappe.show_alert({
									message: r.message.message || __("Journal Entry created."),
									indicator: "green",
								});
								frm.reload_doc();
							},
							always() {
								frm.__creating_accounting_entry = false;
							},
						});
					});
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
