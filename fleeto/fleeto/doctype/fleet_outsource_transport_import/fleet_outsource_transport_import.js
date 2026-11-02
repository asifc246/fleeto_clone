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

		if (frm.doc.source_file) {
			frm.add_custom_button(__("Import"), () => start_import(frm)).addClass("btn-primary");
		}

		if (frm.doc.error_count > 0) {
			frm.dashboard.set_headline(
				__("{0} row(s) failed. Check the Message column.", [frm.doc.error_count]),
				"red"
			);
		}
	},

	// save right after a file is attached, so no manual "save first" step is needed
	source_file(frm) {
		if (frm.doc.source_file && !frm.is_new()) {
			frm.save();
		}
	},
});

function run(frm, dry_run) {
	return frm.call({
		doc: frm.doc,
		method: "run_import",
		args: { dry_run },
		freeze: true,
		freeze_message: dry_run ? __("Checking file...") : __("Importing..."),
	});
}

function start_import(frm) {
	const ready = frm.is_new() || frm.is_dirty() ? frm.save() : Promise.resolve();
	ready
		.then(() => run(frm, 1))
		.then((r) => {
			if (r && r.message) show_preview(frm, r.message);
		});
}

function show_preview(frm, res) {
	const counts = res.counts || {};
	const errors = counts.Error || 0;
	const total = Object.values(counts).reduce((a, b) => a + b, 0);
	const replacing = res.mode === "replace" && frm.doc.status === "Imported";

	const summary = Object.entries(counts)
		.map(([k, v]) => `<b>${v}</b> ${frappe.utils.escape_html(k)}`)
		.join(" &nbsp;|&nbsp; ");

	const rows = (res.preview || [])
		.filter((p) => p.action !== "No change")
		.map(
			(p) => `<tr>
				<td>${frappe.utils.escape_html(p.action)}</td>
				<td>${frappe.utils.escape_html(p.plate || "")}</td>
				<td>${frappe.utils.escape_html(p.detail || "")}</td></tr>`
		)
		.join("");

	const d = new frappe.ui.Dialog({
		title: __("Import Preview"),
		size: "extra-large",
		fields: [
			{
				fieldtype: "HTML",
				fieldname: "report",
				options: `<p>${summary}</p>
					<div style="max-height:55vh;overflow:auto">
					<table class="table table-bordered table-sm">
					<thead><tr>
						<th>${__("Action")}</th><th>${__("Plate")}</th><th>${__("Detail")}</th>
					</tr></thead>
					<tbody>${rows || `<tr><td colspan="3">${__("Nothing to change")}</td></tr>`}</tbody>
					</table></div>`,
			},
		],
		primary_action_label: errors ? __("Import valid rows") : __("Import"),
		primary_action() {
			if (replacing) {
				frappe.confirm(
					__("This replaces all existing items with the file contents. Continue?"),
					() => confirm_import(frm, d)
				);
			} else {
				confirm_import(frm, d);
			}
		},
	});

	if (!total || errors === total) {
		d.get_primary_btn().prop("disabled", true); // nothing importable
	}
	d.show();
}

function confirm_import(frm, dialog) {
	dialog.hide();
	run(frm, 0).then((r) => {
		const counts = (r.message && r.message.counts) || {};
		const text = Object.entries(counts)
			.map(([k, v]) => `${v} ${k}`)
			.join(", ");
		frappe.show_alert({ message: __("Import finished: {0}", [text]), indicator: "green" });
		frm.reload_doc();
	});
}