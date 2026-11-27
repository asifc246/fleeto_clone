frappe.provide("fleeto.way_bill");

const WAY_BILL_STATUS_COLORS = {
	Create: "blue",
	Leave: "orange",
	Loading: "yellow",
	Arrive: "purple",
	Delivered: "green",
	Open: "blue",
	Closed: "green",
	Canceled: "red",
	Cancel: "red",
};

fleeto.way_bill.get_default_status = function (doc) {
	if (doc.docstatus === 2) {
		return "Canceled";
	}
	if (
		(doc.waybill_type || "").trim() === "Chargeable" &&
		(doc._fleeto_transportation_system || "").trim() === "Monthly Basic"
	) {
		return "Open";
	}
	return "Create";
};

fleeto.way_bill.get_status_indicator = function (doc) {
	if (!doc || doc.__islocal) {
		return null;
	}

	let status = (doc.status || "").trim();
	if (!status) {
		status = fleeto.way_bill.get_default_status(doc);
	}
	if (status === "Cancel") {
		status = "Canceled";
	}

	return [__(status), WAY_BILL_STATUS_COLORS[status] || "gray", "status,=," + status];
};

fleeto.way_bill.set_form_indicator = function (frm) {
	if (!frm?.doc || frm.is_new()) {
		return;
	}
	const indicator = fleeto.way_bill.get_status_indicator(frm.doc);
	if (indicator) {
		frm.page.set_indicator(indicator[0], indicator[1]);
	}
};

function fleeto_format_undelivered_source_waybills(rows) {
	const list = rows || [];
	if (!list.length) return "";
	return `<ul class="mb-0 pl-3">${list
		.map((row) => {
			const wb = frappe.utils.escape_html(row.waybill || "-");
			const status = frappe.utils.escape_html(row.status || "-");
			return `<li><b>${wb}</b> · ${__("Status")}: ${status}</li>`;
		})
		.join("")}</ul>`;
}

function fleeto_format_incomplete_invoice_routes(rows) {
	const list = rows || [];
	if (!list.length) return "";
	return `<ul class="mb-0 pl-3">${list
		.map((row) => {
			const route = frappe.utils.escape_html(row.route_name || row.route || "-");
			const activity = frappe.utils.escape_html(row.activity || "-");
			const loading = frappe.utils.escape_html(row.loading || "-");
			const off = frappe.utils.escape_html(row.off_loading || "-");
			const container = (row.container_number || "").trim();
			const waybill = (row.waybill || "").trim();
			const extras = [
				container ? frappe.utils.escape_html(container) : "",
				waybill ? frappe.utils.escape_html(waybill) : "",
			]
				.filter(Boolean)
				.join(" · ");
			return `<li><b>${route}</b> · ${activity} · ${loading} → ${off}${
				extras ? ` · ${extras}` : ""
			}</li>`;
		})
		.join("")}</ul>`;
}

function fleeto_format_chargeable_invoice_preview(ctx) {
	const eligible = ctx.eligible || [];
	const skipped = ctx.skipped || [];
	const items = ctx.items || [];
	const undelivered = ctx.undelivered_source_waybills || [];
	const incomplete = ctx.incomplete_routes || [];
	const has_warnings = undelivered.length || incomplete.length;
	const undelivered_html = undelivered.length
		? `<div class="mb-2 font-weight-bold">${__(
				"Source waybill(s) not Delivered",
			)}</div>
			<div class="mb-3 p-2 rounded" style="background:#fef2f2; border:1px solid #fca5a5;">
				${fleeto_format_undelivered_source_waybills(undelivered)}
			</div>`
		: "";
	const incomplete_html = incomplete.length
		? `<div class="mb-2 font-weight-bold">${__("Incomplete route(s)")}</div>
			<div class="mb-2 p-2 rounded" style="background:#fff7ed; border:1px solid #fdba74;">
				${fleeto_format_incomplete_invoice_routes(incomplete)}
			</div>`
		: "";
	const warning_note = has_warnings
		? `<div class="mb-3 text-muted">
				${__(
					"Warnings only. Continue creates the draft Sales Invoice anyway. Cancel closes this dialog.",
				)}
			</div>`
		: "";
	const skipped_html = skipped.length
		? `<div class="mb-2 font-weight-bold text-danger">${__(
				"Will not be included (already invoiced / invalid)",
			)}</div>
			<ul class="mb-3 pl-3">${skipped
				.map((row) => {
					const wb = frappe.utils.escape_html(row.waybill || "-");
					const reason = frappe.utils.escape_html(row.reason || "-");
					const si = (row.sales_invoice || "").trim();
					const si_txt = si
						? ` · ${__("Invoice")} ${frappe.utils.escape_html(si)}`
						: "";
					return `<li><b>${wb}</b> - ${reason}${si_txt}</li>`;
				})
				.join("")}</ul>`
		: "";
	const eligible_html = eligible.length
		? `<div class="mb-2 font-weight-bold">${__("Included waybills")} (${
				eligible.length
			})</div>
			<ul class="mb-3 pl-3">${eligible
				.map((row) => {
					const wb = frappe.utils.escape_html(row.waybill || "-");
					const vehicle = (row.vehicle || "").trim();
					const vehicle_txt = vehicle
						? ` · ${frappe.utils.escape_html(vehicle)}`
						: "";
					return `<li><b>${wb}</b>${vehicle_txt}</li>`;
				})
				.join("")}</ul>`
		: `<div class="mb-3 text-muted">${__("No eligible waybills.")}</div>`;
	const items_html = items.length
		? `<div class="mb-2 font-weight-bold">${__("Invoice items")}</div>
			<ul class="mb-0 pl-3">${items
				.map((row) => {
					const item = frappe.utils.escape_html(row.item_code || "-");
					const qty = cint(row.qty) || flt(row.qty) || 0;
					const rate = flt(row.rate);
					const wbs = frappe.utils.escape_html(row.custom_waybills || "");
					return `<li><b>${item}</b> × ${qty} @ ${rate}${
						wbs ? ` · ${wbs}` : ""
					}</li>`;
				})
				.join("")}</ul>`
		: "";
	return `
		${undelivered_html}
		${incomplete_html}
		${warning_note}
		<div class="mb-2"><b>${__("Type")}:</b> ${frappe.utils.escape_html(
			ctx.chargeable_type || "-",
		)}</div>
		<div class="mb-3"><b>${__("Customer")}:</b> ${frappe.utils.escape_html(
			ctx.customer || "-",
		)}</div>
		${eligible_html}
		${skipped_html}
		${items_html}
	`;
}

function fleeto_open_chargeable_list_invoice_dialog(listview, waybills) {
	frappe.call({
		method: "fleeto.api.monthly_chargeable.preview_chargeable_waybill_sales_invoice",
		args: { waybills },
		freeze: true,
		freeze_message: __("Checking selected chargeable waybills..."),
		callback(r) {
			const ctx = r.message || {};
			const eligible = ctx.eligible || [];
			const undelivered = ctx.undelivered_source_waybills || [];
			const incomplete = ctx.incomplete_routes || [];
			const can_create = Boolean(eligible.length);
			const has_warnings = undelivered.length || incomplete.length;
			let dialog = null;
			const dialog_opts = {
				title: has_warnings ? __("Invoice warnings") : __("Create Invoice"),
				size: "large",
				fields: [{ fieldname: "summary", fieldtype: "HTML" }],
				primary_action_label: can_create
					? has_warnings
						? __("Continue")
						: __("Create Draft Invoice")
					: __("Close"),
				primary_action() {
					if (!can_create) {
						dialog.hide();
						return;
					}
					dialog.hide();
					frappe.call({
						method:
							"fleeto.api.monthly_chargeable.create_chargeable_waybill_sales_invoice",
						args: { waybills },
						freeze: true,
						freeze_message: __("Creating draft Sales Invoice..."),
						callback(res) {
							const result = res.message || {};
							const invoice = (result.sales_invoice || "").trim();
							const skipped = result.skipped || [];
							const parts = [
								__("Draft Sales Invoice {0} created for {1} waybill(s).", [
									invoice || "-",
									(result.waybills || []).length,
								]),
							];
							if (skipped.length) {
								parts.push(
									__("Skipped {0} already-invoiced/invalid waybill(s).", [
										skipped.length,
									]),
								);
							}
							frappe.show_alert({
								message: parts.join(" "),
								indicator: "green",
							});
							listview.refresh();
							if (invoice) {
								frappe.set_route("Form", "Sales Invoice", invoice);
							}
						},
					});
				},
			};
			if (can_create && has_warnings) {
				dialog_opts.secondary_action_label = __("Cancel");
				dialog_opts.secondary_action = () => {
					dialog.hide();
				};
			}
			dialog = new frappe.ui.Dialog(dialog_opts);
			dialog.fields_dict.summary.$wrapper.html(
				fleeto_format_chargeable_invoice_preview(ctx),
			);
			dialog.show();
		},
	});
}

frappe.listview_settings["Project Waybill"] = {
	add_fields: ["status", "waybill_type", "sales_invoice", "invoicing_status", "project"],
	get_indicator(doc) {
		return fleeto.way_bill.get_status_indicator(doc);
	},
	onload(listview) {
		listview.page.add_action_item(__("Create Invoice"), () => {
			const selected = (listview.get_checked_items() || []).map((doc) => doc.name);
			if (!selected.length) {
				frappe.msgprint(__("Select at least one Project Waybill."));
				return;
			}
			fleeto_open_chargeable_list_invoice_dialog(listview, selected);
		});

		let $filter_area = listview.page.wrapper.find(".standard-filter-section");
		if (!$filter_area.length) {
			$filter_area = listview.page.page_form;
		}

		const $wrapper = $(`
			<div class="frappe-control" style="width: 140px; display: inline-block; margin-right: 8px; vertical-align: top;">
				<input type="text" class="input-with-feedback form-control" placeholder="Container No.">
			</div>
		`);
		$filter_area.append($wrapper);

		const $input = $wrapper.find("input");
		let timeout;

		$input.on("input", function () {
			clearTimeout(timeout);
			const value = $input.val();
			timeout = setTimeout(() => {
				listview.filter_area.remove("container_number");
				if (value) {
					listview.filter_area.add([
						["Waybill Container", "container_number", "like", "%" + value + "%"],
					]);
				}
			}, 600);
		});
	},
};
