frappe.ui.form.on("Fleeto Settings", {
	refresh(frm) {
		frm.set_query("debit_account", "customer_invoice_account_mappings", function (doc, cdt, cdn) {
			const row = locals[cdt][cdn];
			return {
				filters: {
					company: row.company,
					account_type: "Receivable",
					is_group: 0,
				},
			};
		});

		frm.set_query("credit_account", "customer_invoice_account_mappings", function (doc, cdt, cdn) {
			const row = locals[cdt][cdn];
			return {
				filters: {
					company: row.company,
					root_type: "Income",
					is_group: 0,
				},
			};
		});
	},
});
