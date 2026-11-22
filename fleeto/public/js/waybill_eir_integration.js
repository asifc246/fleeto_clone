frappe.ui.form.on("Project Waybill", {
	refresh(frm) {
		frm.remove_custom_button(__("EIR"), __("Create"));
		frm.remove_custom_button(__("EIR"));
		if (frm.is_new()) return;
		if ((frm.doc.waybill_type || "").trim() === "Chargeable") return;

		frm.add_custom_button(
			__("EIR"),
			() => {
				frm.events.create_eir_from_waybill(frm);
			},
			__("Create"),
		);
	},

	create_eir_from_waybill(frm) {
		if (!frm.doc.containers || frm.doc.containers.length === 0) {
			frappe.msgprint(__("Please add at least one container to the Waybill first."));
			return;
		}

		if (frm.doc.containers.length === 1) {
			const row = frm.doc.containers[0];
			frm.events.prompt_eir_remarks_then_route(
				frm,
				row.container_number,
				row.container_type,
			);
			return;
		}

		const container_options = frm.doc.containers
			.map((row) => row.container_number)
			.filter(Boolean);

		frappe.prompt(
			[
				{
					label: __("Select Container"),
					fieldname: "container_number",
					fieldtype: "Select",
					options: container_options.join("\n"),
					reqd: 1,
				},
				{
					label: __("Remarks"),
					fieldname: "eir_remarks",
					fieldtype: "Small Text",
				},
			],
			(values) => {
				const selected_row = frm.doc.containers.find(
					(row) => row.container_number === values.container_number,
				);
				frm.events.route_to_eir(
					frm,
					selected_row.container_number,
					selected_row.container_type,
					values.eir_remarks,
				);
			},
			__("Create EIR"),
			__("Create"),
		);
	},

	prompt_eir_remarks_then_route(frm, container_number, container_type) {
		frappe.prompt(
			[
				{
					label: __("Remarks"),
					fieldname: "eir_remarks",
					fieldtype: "Small Text",
				},
			],
			(values) => {
				frm.events.route_to_eir(frm, container_number, container_type, values.eir_remarks);
			},
			__("EIR Remarks"),
			__("Continue"),
		);
	},

	route_to_eir(frm, container_number, container_type, eir_remarks) {
		frappe.route_options = {
			project_waybill: frm.doc.name,
			container_number: container_number,
			container_type: container_type,
			gate_in_time: frappe.datetime.now_datetime(),
			remarks: (eir_remarks || "").trim(),
		};
		frappe.new_doc("EIR");
	},
});
