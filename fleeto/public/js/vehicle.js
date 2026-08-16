frappe.ui.form.on("Vehicle", {
	refresh(frm) {
		setup_mark_vehicle_available_button(frm);
	},
});

function setup_mark_vehicle_available_button(frm) {
	const label = __("Mark Vehicle Available");
	frm.remove_custom_button(label);

	if (frm.is_new()) {
		return;
	}
	if (!(frappe.user.has_role("System Manager") || frappe.session.user === "Administrator")) {
		return;
	}
	if ((frm.doc.custom_fleet_status || "Available") === "Available") {
		return;
	}

	frm.add_custom_button(label, () => {
		frappe.confirm(
			__("Mark this vehicle as Available and clear the unavailable reason?"),
			() => {
				frappe.call({
					method: "fleeto.api.waybill_cancel.mark_vehicle_available",
					args: { vehicle: frm.doc.name },
					freeze: true,
					callback(r) {
						frappe.show_alert({
							message: r.message?.message || __("Vehicle marked as Available."),
							indicator: "green",
						});
						frm.reload_doc();
					},
				});
			}
		);
	});
}
