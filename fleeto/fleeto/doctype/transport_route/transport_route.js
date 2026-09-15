frappe.ui.form.on("Transport Route", {
	validate(frm) {
		const route_name = (frm.doc.route_name || "").trim();
		if (!route_name) return;
		if (/^[A-Z]+ \/ [A-Z]+$/.test(route_name)) return;
		frappe.msgprint({
			title: __("Invalid Route Name"),
			indicator: "red",
			message: __("Route Name must be like {0} (all capital letters with space, slash, space).", [
				"RYADAH / JEDAH",
			]),
		});
		frappe.validated = false;
	},
});
