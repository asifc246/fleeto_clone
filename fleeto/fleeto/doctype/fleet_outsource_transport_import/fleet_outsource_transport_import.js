// fleeto/fleeto/doctype/fleet_outsource_transport_import/fleet_outsource_transport_import.js
frappe.ui.form.on("Fleet Outsource Transport Import", {
	refresh(frm) {
		frm.add_custom_button(__("Download Template"), () => {
			window.open(
				frappe.urllib.get_full_url(
					"/api/method/fleeto.fleeto.doctype.fleet_outsource_transport_import.fleet_outsource_transport_import.download_template"
				)
			);
		});

		if (!frm.is_new() && frm.doc.source_file) {
			const label = frm.doc.dry_run ? __("Run Preview") : __("Run Import");
			frm.add_custom_button(label, () => {
				if (frm.is_dirty()) {
					frappe.msgprint(__("Please save the document first."));
					return;
				}
				frm.call({
					doc: frm.doc,
					method: "run_import",
					freeze: true,
					freeze_message: __("Processing file..."),
				}).then(() => frm.reload_doc());
			}).addClass("btn-primary");
		}
	},
});