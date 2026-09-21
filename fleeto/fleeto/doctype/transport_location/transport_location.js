frappe.ui.form.on("Transport Location", {
	setup(frm) {
		frm.set_query("warehouse", () => ({
			filters: {
				is_group: 0,
			},
		}));
	},

	location_type(frm) {
		const type = frm.doc.location_type;
		if (type !== "Own Yard") {
			frm.set_value("warehouse", "");
		}
		if (type !== "Third Party") {
			frm.set_value("supplier", "");
		}
		if (type !== "Customer") {
			frm.set_value("customer", "");
		}
	},
});
