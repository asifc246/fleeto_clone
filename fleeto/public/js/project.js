frappe.ui.form.on("Project", {
	refresh(frm) {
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
