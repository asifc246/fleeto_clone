frappe.ui.form.on("Yard Block", {
	setup(frm) {
		frm.set_query("yard", () => ({
			filters: { is_group: 0 },
		}));
	},
});
