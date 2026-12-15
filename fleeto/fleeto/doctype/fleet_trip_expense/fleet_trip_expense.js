// Copyright (c) 2026, atta and contributors
// For license information, please see license.txt

function confirm_diesel_petroapp_cancel(trip_expense_name, on_yes, on_no) {
	frappe.call({
		method: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_diesel_expense_petroapp_cancel_preview",
		args: { trip_expense_name },
		freeze: true,
		freeze_message: __("Checking PetroApp undo..."),
		callback(r) {
			const preview = r.message || {};
			if (!preview.needs_undo) {
				if (on_yes) on_yes();
				return;
			}
			const currency = frappe.defaults.get_default("currency") || "SAR";
			const money = (amount) => format_currency(flt(amount), currency);
			const kind = preview.is_adjustment ? __("Extra / deduction") : __("Route diesel");
			const je = preview.journal_entry
				? `<br>${__("Journal Entry {0} will be cancelled.").format(
						frappe.utils.escape_html(preview.journal_entry)
				  )}`
				: "";
			frappe.confirm(
				__(
					"Cancel {0} <b>{1}</b>?<br>Vehicle <b>{2}</b> ({3})<br>Waybill <b>{4}</b><br>Amount on expense: <b>{5}</b><br>PetroApp change: <b>{6}</b>{7}<br><br>{8}",
					[
						kind,
						frappe.utils.escape_html(preview.trip_expense || trip_expense_name),
						frappe.utils.escape_html(preview.vehicle || ""),
						frappe.utils.escape_html(preview.plate || ""),
						frappe.utils.escape_html(preview.waybill || ""),
						money(preview.amount),
						money(preview.reverse_amount),
						je,
						__(
							"Confirm cancel? PetroApp is updated first; if undo fails, cancel is blocked."
						),
					]
				),
				() => on_yes && on_yes(),
				() => on_no && on_no()
			);
		},
		error() {
			if (on_no) on_no();
		},
	});
}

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

	before_cancel(frm) {
		if ((frm.doc.expense_type || "").trim() !== "Diesel") {
			return;
		}
		if (frm._fleeto_diesel_cancel_confirmed) {
			frm._fleeto_diesel_cancel_confirmed = false;
			return;
		}
		return new Promise((resolve, reject) => {
			confirm_diesel_petroapp_cancel(
				frm.doc.name,
				() => {
					frm._fleeto_diesel_cancel_confirmed = true;
					resolve();
				},
				() => {
					frappe.show_alert({
						message: __("Cancellation cancelled."),
						indicator: "orange",
					});
					reject();
				}
			);
		});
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

		frm.remove_custom_button(__("Mark Diesel Paid"), __("Pay"));
		frm.remove_custom_button(__("Mark Diesel Paid"));
	},
});
