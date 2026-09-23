frappe.ui.form.on("Transport Route", {
	validate(frm) {
		const route_name = (frm.doc.route_name || "").trim();
		if (!route_name) return;
		if (/^[A-Z0-9-]+ \/ [A-Z0-9-]+$/.test(route_name)) return;
		frappe.msgprint({
			title: __("Invalid Route Name"),
			indicator: "red",
			message: __(
				"Route Name must be like {0} (uppercase letters, numbers, or hyphens, with space-slash-space).",
				["KANOOTMLSCV1JED / AL-HAJRITMLJUB"]
			),
		});
		frappe.validated = false;
	},
});
