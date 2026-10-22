frappe.ui.form.on("Container Stay Tariff", {
	setup(frm) {
		frm.set_query("yard", () => ({
			filters: { is_group: 0 },
		}));
		frm.set_query("project", () => {
			const filters = {};
			if (frm.doc.customer) {
				filters.customer = frm.doc.customer;
			}
			return { filters };
		});
	},
	onload(frm) {
		if (!frm.is_new()) {
			return;
		}
		apply_new_tariff_query_defaults(frm);
	},
	refresh(frm) {
		load_using_eirs(frm);
	},
	customer(frm) {
		if (frm.doc.project && frm.doc.customer) {
			frappe.db.get_value("Project", frm.doc.project, "customer", (r) => {
				if (r && r.customer && r.customer !== frm.doc.customer) {
					frm.set_value("project", "");
				}
			});
		}
		load_using_eirs(frm);
	},
	project(frm) {
		load_using_eirs(frm);
	},

	container_type(frm) {
		load_using_eirs(frm);
	},
	yard(frm) {
		load_using_eirs(frm);
	},
	valid_from(frm) {
		load_using_eirs(frm);
	},
});

function apply_new_tariff_query_defaults(frm) {
	const params = new URLSearchParams(window.location.search || "");
	["customer", "project", "container_type", "yard", "valid_from"].forEach((field) => {
		const value = (params.get(field) || "").trim();
		if (!value || frm.doc[field]) {
			return;
		}
		frm.set_value(field, value);
	});
}

function load_using_eirs(frm) {
	const field = frm.fields_dict.using_eirs;
	if (!field) {
		return;
	}
	if (!frm.doc.valid_from) {
		field.$wrapper.html(
			`<p class="text-muted">${__("Set Valid From to see matching EIRs.")}</p>`
		);
		return;
	}
	frappe.call({
		method: "fleeto.fleeto.doctype.container_stay_tariff.container_stay_tariff.get_eirs_using_tariff",
		args: {
			name: frm.doc.name,
			customer: frm.doc.customer,
			project: frm.doc.project,
			container_type: frm.doc.container_type,
			yard: frm.doc.yard,
			valid_from: frm.doc.valid_from,
		},
		callback(r) {
			field.$wrapper.html(render_using_eirs(normalize_using_eirs(r.message)));
		},
	});
}

function normalize_using_eirs(message) {
	if (Array.isArray(message)) {
		return { rows: message, total: message.length, limit: message.length };
	}
	const rows = (message && message.rows) || [];
	const total = (message && message.total) || rows.length;
	const limit = (message && message.limit) || rows.length;
	return { rows, total, limit };
}

function render_using_eirs(payload) {
	const rows = payload.rows || [];
	const total = payload.total || 0;
	if (!total) {
		return `<p class="text-muted">${__("No container in the yard will use this tariff.")}</p>`;
	}
	const shown = rows.length;
	const summary =
		shown < total
			? __("Showing {0} of {1} containers in the yard that will use this tariff.", [
					shown,
					total,
			  ])
			: __("{0} containers in the yard will use this tariff.", [total]);
	const body = rows
		.map((row) => {
			const link = frappe.utils.get_form_link("EIR", row.name, true);
			return `<tr>
				<td>${link}</td>
				<td>${frappe.utils.escape_html(row.container_number || "")}</td>
				<td>${frappe.utils.escape_html(row.customer || "")}</td>
				<td>${frappe.utils.escape_html(row.project || "")}</td>
				<td>${frappe.utils.escape_html(row.container_type || "")}</td>
				<td>${frappe.utils.escape_html(row.yard || "")}</td>
				<td>${frappe.utils.escape_html(row.gate_in ? frappe.datetime.str_to_user(row.gate_in) : "")}</td>
				<td class="text-right">${frappe.utils.escape_html(String(row.days_in_yard || 0))}</td>
			</tr>`;
		})
		.join("");
	return `<p class="text-muted" style="margin-bottom: 8px;">${summary}</p>
		<div style="max-height: 320px; overflow: auto; border: 1px solid var(--border-color, #d1d8dd); border-radius: 4px;">
			<table class="table table-bordered" style="margin-bottom: 0;">
				<thead style="position: sticky; top: 0; background: var(--fg-color, #fff); z-index: 1;">
					<tr>
						<th>${__("EIR")}</th>
						<th>${__("Container")}</th>
						<th>${__("Customer")}</th>
						<th>${__("Project")}</th>
						<th>${__("Type")}</th>
						<th>${__("Yard")}</th>
						<th>${__("Gate In")}</th>
						<th class="text-right">${__("Days in Yard")}</th>
					</tr>
				</thead>
				<tbody>${body}</tbody>
			</table>
		</div>`;
}
