// Copyright (c) 2026, atta and contributors
// For license information, please see license.txt

frappe.ui.form.on("Operation Pricing Rule Template", {
	refresh(frm) {

	},

    onload(frm){
        set_fleet_queries(frm);
    },
});

function set_fleet_queries(frm) {

	frm.set_query("leg", "leg_details", () => {
		if (!frm.doc.project) {
			return { filters: { name: ["in", []] } };
		}
		return {
			query: "fleeto.api.project_route.waybill_route_query",
			filters: { project: frm.doc.project },
		};
	});
}