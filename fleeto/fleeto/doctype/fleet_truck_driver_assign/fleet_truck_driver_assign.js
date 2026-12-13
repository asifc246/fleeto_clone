// Copyright (c) 2026, atta and contributors
// For license information, please see license.txt

frappe.ui.form.on("Fleet Truck Driver Assign", {
	onload(frm) {
		set_fleet_queries(frm);
	},

	refresh(frm) {
		set_fleet_queries(frm);
		frm.set_intro("");

		if (frm.is_new()) {
			return;
		}

		if (frm.doc.status === "Draft") {
			frm.set_intro(__("Save the assignment, then activate it when ready."), "blue");
			frm.add_custom_button(__("Activate Assignment"), () => {
				frappe.confirm(__("Activate this truck and driver assignment?"), () => {
					frappe.call({
						method: "fleeto.fleeto.doctype.fleet_truck_driver_assign.fleet_truck_driver_assign.activate_truck_driver_assign",
						args: { assignment_name: frm.doc.name },
						freeze: true,
						callback() {
							frm.reload_doc();
						},
					});
				});
			});
		}

		if (frm.doc.status === "Active") {
			frm.set_intro(
				__(
					"Active assignment. You can add drivers or change the primary driver while this record stays active."
				),
				"green"
			);
			frm.add_custom_button(__("Release Assignment"), () => {
				frappe.confirm(__("Release this truck and driver assignment?"), () => {
					frappe.call({
						method: "fleeto.fleeto.doctype.fleet_truck_driver_assign.fleet_truck_driver_assign.release_truck_driver_assign",
						args: { assignment_name: frm.doc.name },
						freeze: true,
						callback() {
							frm.reload_doc();
						},
					});
				});
			});
		}
	},

	based_on(frm) {
		if (frm.doc.based_on === "Customer") {
			frm.set_value("project", "");
		}
	},

	project(frm) {
		if (frm.doc.project) {
			frappe.db.get_value("Project", frm.doc.project, ["customer", "company"], (r) => {
				if (!r) return;
				frm.set_value("customer", r.customer);
				frm.set_value("company", r.company);
				if (r.customer) {
					frappe.db.get_value("Customer", r.customer, "customer_name", (c) => {
						frm.set_value("customer_name", c?.customer_name || "");
					});
				} else {
					frm.set_value("customer_name", "");
				}
			});
		}
	},
});

frappe.ui.form.on("Fleet Truck Driver Assignment Item", {
	driver_list_add(frm) {
		if ((frm.doc.driver_list || []).length === 1) {
			frm.doc.driver_list[0].primary_driver = 1;
			frm.refresh_field("driver_list");
		}
	},

	primary_driver(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.primary_driver) return;

		(frm.doc.driver_list || []).forEach((driver_row) => {
			if (driver_row.name !== row.name) {
				driver_row.primary_driver = 0;
			}
		});
		frm.refresh_field("driver_list");
	},
});

function set_fleet_queries(frm) {
	const is_active = frm.doc.status === "Active";

	frm.set_query("vehicle", () => ({
		filters: is_active
			? { name: frm.doc.vehicle || "" }
			: {
					custom_fleet_status: ["in", ["Available", ""]],
					custom_allocation_status: ["in", ["Available", ""]],
			  },
	}));

	frm.set_query("driver", "driver_list", () => ({
		filters: {
			custom_fleet_availability: ["in", ["Available", ""]],
			custom_allocation_status: ["in", ["Available", ""]],
		},
	}));
}
