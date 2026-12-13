frappe.ui.form.on("Fleeto Settings", {
	refresh(frm) {
		frm.set_query("expense_account", "expense_accrual_mappings", function (doc, cdt, cdn) {
			const row = locals[cdt][cdn];
			return {
				filters: {
					company: row.company,
					root_type: "Expense",
					is_group: 0,
				},
			};
		});

		frm.set_query("accrual_account", "expense_accrual_mappings", function (doc, cdt, cdn) {
			const row = locals[cdt][cdn];
			return {
				filters: {
					company: row.company,
					root_type: "Liability",
					is_group: 0,
				},
			};
		});

		frm.set_query("payable_account", "expense_claim_payable_mappings", function (doc, cdt, cdn) {
			const row = locals[cdt][cdn];
			return {
				filters: {
					company: row.company,
					root_type: "Liability",
					is_group: 0,
				},
			};
		});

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

	expense_accrual_mappings_add(frm, cdt, cdn) {
		frappe.model.set_value(cdt, cdn, "expense_type", "Diesel");
	},
});
