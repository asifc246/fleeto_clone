frappe.listview_settings["Transport Location"] = {
	onload(listview) {
		listview.page.add_inner_button(__("Sync From Routes"), () => {
			frappe.call({
				method:
					"fleeto.fleeto.doctype.transport_location.transport_location.sync_locations_from_transport_routes",
				freeze: true,
				freeze_message: __("Creating Own Yard locations and warehouses..."),
				callback(r) {
					const data = r.message || {};
					frappe.msgprint(
						__(
							"Scanned {0} location name(s), created {1} Own Yard location(s) with {2} warehouse(s).",
							[
								data.scanned_count || 0,
								data.created_count || 0,
								data.warehouses_created_count || 0,
							]
						)
					);
					listview.refresh();
				},
			});
		});
	},
};
