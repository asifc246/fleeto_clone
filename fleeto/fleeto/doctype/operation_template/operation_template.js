// Copyright (c) 2026, atta and contributors
// For license information, please see license.txt

frappe.ui.form.on("Operation Template", {
    setup(frm){
        frm.set_query("route_name", "routes", () => {
		if (!frm.doc.project) {
			return { filters: { name: ["in", []] } };
		}
		return {
			query: "fleeto.api.project_route.waybill_route_query",
			filters: { project: frm.doc.project },
		};
	});
    },
	refresh(frm) {

	},
});

