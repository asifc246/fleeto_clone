// frappe.ui.form.on("Transport Route", {
// 	validate(frm) {
// 		const route_name = (frm.doc.route_name || "").trim();
// 		if (!route_name) return;
// 		if (/^[A-Z0-9]+(?:[ -][A-Z0-9]+)*(?: \/ [A-Z0-9]+(?:[ -][A-Z0-9]+)*)+$/.test(route_name)) {
// 			return;
// 		}
// 		frappe.msgprint({
// 			title: __("Invalid Route Name"),
// 			indicator: "red",
// 			message: __(
// 				"Route Name must be like {0} (uppercase letters, numbers, spaces, or hyphens in each leg, joined by space-slash-space; two or more legs).",
// 				["JEDDAH / TAIF / RIYADH"]
// 			),
// 		});
// 		frappe.validated = false;
// 	},
// });


frappe.ui.form.on("Transport Route", {
    async validate(frm) {
        const is_validation_enabled = await frappe.db.get_single_value(
            "Fleeto Settings",
            "transport_route_name_validation"
        );

        if (!is_validation_enabled) return;

        const route_name = (frm.doc.route_name || "").trim();
        if (!route_name) return;

        if (/^[A-Z0-9]+(?:[ -][A-Z0-9]+)*(?: \/ [A-Z0-9]+(?:[ -][A-Z0-9]+)*)+$/.test(route_name)) {
            return;
        }

        frappe.msgprint({
            title: __("Invalid Route Name"),
            indicator: "red",
            message: __(
                "Route Name must be like {0} (uppercase letters, numbers, spaces, or hyphens in each leg, joined by space-slash-space; two or more legs).",
                ["JEDDAH / TAIF / RIYADH"]
            ),
        });
        frappe.validated = false;
    },
});