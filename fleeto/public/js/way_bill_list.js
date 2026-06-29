frappe.listview_settings["Way Bill"] = {
	onload(listview) {
		listview.page.add_action_item(__("Pay Driver (Diesel)"), () => {
			const way_bill_names = listview.get_checked_items(true);
			if (!way_bill_names.length) {
				frappe.msgprint(__("Select at least one submitted Way Bill."));
				return;
			}

			frappe.confirm(
				__("Create and submit a Payment Entry for diesel on {0} Way Bill(s)?", [
					way_bill_names.length,
				]),
				() => {
					frappe.call({
						method: "fleeto.api.driver_payment.create_driver_payment_entry",
						args: { way_bill_names },
						freeze: true,
						callback(r) {
							if (!r.message?.payment_entry) {
								return;
							}
							frappe.show_alert({
								message: r.message.message || __("Driver payment submitted."),
								indicator: "green",
							});
							listview.refresh();
							frappe.set_route("Form", "Payment Entry", r.message.payment_entry);
						},
						error() {
							listview.refresh();
						},
					});
				}
			);
		});
	},
};
