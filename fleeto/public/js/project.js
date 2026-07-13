frappe.ui.form.on("Project", {
	onload(frm) {
		setup_project_route_queries(frm);
	},

	refresh(frm) {
		setup_project_route_queries(frm);

		if (frm.fields_dict.custom_assigned_trucks?.grid) {
			frm.fields_dict.custom_assigned_trucks.grid.wrapper.find(".grid-add-row").hide();
			frm.set_df_property("custom_assigned_trucks", "cannot_add_rows", true);
		}

		if (frm.is_new()) {
			return;
		}

		const viewLabel = __("View Fleet Truck Driver Assignments");
		const createLabel = __("Fleet Truck Driver Assign");

		frm.remove_custom_button(viewLabel, __("View"));
		frm.remove_custom_button(createLabel, __("Create"));

		frm.add_custom_button(
			viewLabel,
			() => {
				frappe.set_route("List", "Fleet Truck Driver Assign", { project: frm.doc.name });
			},
			__("View")
		);

		if (frm.doc.docstatus === 1) {
			frm.add_custom_button(
				createLabel,
				() => {
					frappe.model.open_mapped_doc({
						method: "fleeto.api.truck_driver_assign.create_truck_driver_assign_from_project",
						frm,
					});
				},
				__("Create")
			);
		}
	},
});

frappe.ui.form.on("Fleet Route", {
	transport_route(frm, cdt, cdn) {
		validate_unique_project_transport_route(frm, cdt, cdn);
	},
	km(frm, cdt, cdn) {
		calculate_project_route_row_fuel(frm, cdt, cdn);
	},
	fuel_average(frm, cdt, cdn) {
		calculate_project_route_row_fuel(frm, cdt, cdn);
	},
	diesel_price(frm, cdt, cdn) {
		calculate_project_route_row_fuel(frm, cdt, cdn);
	},
});

function setup_project_route_queries(frm) {
	frm.set_query("transport_route", "custom_fleeto_project_routes", () => ({
		query: "fleeto.api.project_route.global_transport_route_query",
		filters: {
			project: frm.doc.name || "",
		},
	}));
}

function validate_unique_project_transport_route(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	const transport_route = (row.transport_route || "").trim();
	if (!transport_route) {
		return;
	}

	const duplicates = (frm.doc.custom_fleeto_project_routes || []).filter(
		(item) => (item.transport_route || "").trim() === transport_route && item.name !== row.name
	);
	if (duplicates.length) {
		frappe.msgprint(__("This route is already configured on this project."));
		frappe.model.set_value(cdt, cdn, "transport_route", "");
	}
}

function calculate_project_route_row_fuel(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	fleeto.route_fuel_calc.calculate_row(row);
	frm.refresh_field("custom_fleeto_project_routes");
}
