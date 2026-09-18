const INVOICING_STATUS_COLORS = {
	Invoiced: "#15803d",
	Uninvoiced: "#ea580c",
};

function get_report_filter_values(report) {
	const values = {};
	(report.filters || []).forEach((filter) => {
		values[filter.fieldname] = filter.value;
	});
	return values;
}

function is_waybill_data_row(row) {
	const waybill = (row?.waybill || "").toString().trim();
	if (!waybill || waybill === __("Total") || waybill === "Total") {
		return false;
	}
	if (row?.is_total_row || row?.indent === -1) {
		return false;
	}
	return true;
}

function get_selected_waybills(report) {
	const checked = typeof report.get_checked_items === "function" ? report.get_checked_items() : [];
	const source = checked.length ? checked : report.data || [];
	return source
		.filter(is_waybill_data_row)
		.filter((row) => {
			if (checked.length) {
				return true;
			}
			return (row.invoicing_status || "Uninvoiced") === "Uninvoiced";
		})
		.map((row) => row.waybill)
		.filter(Boolean);
}

function format_currency_value(value) {
	const formatted = frappe.format(flt(value), { fieldtype: "Currency" });
	if (typeof formatted === "string" && formatted.includes("<")) {
		const tmp = document.createElement("div");
		tmp.innerHTML = formatted;
		return (tmp.textContent || tmp.innerText || "").trim() || String(flt(value));
	}
	return formatted;
}

function render_summary_card(label, value, tone) {
	const tones = {
		orange: { bg: "#fff7ed", border: "#fdba74", text: "#9a3412" },
		green: { bg: "#ecfdf3", border: "#86efac", text: "#166534" },
		blue: { bg: "#eff6ff", border: "#93c5fd", text: "#1d4ed8" },
		slate: { bg: "#f8fafc", border: "#cbd5e1", text: "#334155" },
	};
	const palette = tones[tone] || tones.slate;
	return `<div style="
		padding:12px 14px;
		border:1px solid ${palette.border};
		border-radius:10px;
		background:${palette.bg};
	">
		<div style="font-size:11px; font-weight:600; letter-spacing:.04em; text-transform:uppercase; color:${palette.text}; opacity:.85;">
			${frappe.utils.escape_html(label)}
		</div>
		<div style="margin-top:6px; font-size:18px; font-weight:700; color:${palette.text};">
			${frappe.utils.escape_html(String(value))}
		</div>
	</div>`;
}

function render_invoicing_preview_html(preview) {
	const waybill_rows = (preview.waybills || [])
		.map(
			(row) => `<tr>
				<td>${frappe.utils.escape_html(row.waybill || "")}</td>
				<td>${frappe.utils.escape_html(row.project || "")}</td>
				<td>${frappe.utils.escape_html(row.vehicle || "")}</td>
				<td style="text-align:right; font-weight:600; color:#166534;">${format_currency_value(row.revenue)}</td>
				<td>${frappe.utils.escape_html(row.transporter || "—")}</td>
				<td style="text-align:right; font-weight:600; color:#1d4ed8;">${format_currency_value(row.transport_total)}</td>
			</tr>`
		)
		.join("");

	const blockers = (preview.blockers || [])
		.map((message) => `<li>${frappe.utils.escape_html(message)}</li>`)
		.join("");

	const summary_cards = [
		render_summary_card(__("Journal Entry Revenue"), format_currency_value(preview.journal_entry_amount), "orange"),
		render_summary_card(__("Transporter Cost"), format_currency_value(preview.total_transport), "blue"),
		render_summary_card(__("Waybills"), cint(preview.waybill_count), "slate"),
		render_summary_card(__("Purchase Orders"), cint(preview.purchase_order_count), "slate"),
	].join("");

	return `
		<div style="font-size:13px;">
			<div style="display:flex; flex-wrap:wrap; gap:12px; margin-bottom:14px;">
				<div style="flex:1; min-width:220px; padding:12px 14px; border-radius:10px; background:#f8fafc; border:1px solid #e2e8f0;">
					<div style="font-size:11px; font-weight:600; letter-spacing:.04em; text-transform:uppercase; color:#64748b;">${__("Customer")}</div>
					<div style="margin-top:4px; font-size:15px; font-weight:700; color:#0f172a;">${frappe.utils.escape_html(preview.customer || "")}</div>
				</div>
				<div style="flex:1; min-width:220px; padding:12px 14px; border-radius:10px; background:#f8fafc; border:1px solid #e2e8f0;">
					<div style="font-size:11px; font-weight:600; letter-spacing:.04em; text-transform:uppercase; color:#64748b;">${__("Company")}</div>
					<div style="margin-top:4px; font-size:15px; font-weight:700; color:#0f172a;">${frappe.utils.escape_html(preview.company || "")}</div>
				</div>
			</div>
			<div style="display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:12px; margin-bottom:14px;">
				${summary_cards}
			</div>
			<div style="display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:12px; margin-bottom:14px;">
				<div style="padding:10px 12px; border-radius:8px; background:#fafafa; border:1px solid #e5e7eb;">
					<div style="font-size:11px; color:#64748b; font-weight:600;">${__("Debit Account")}</div>
					<div style="margin-top:4px; font-weight:600;">${frappe.utils.escape_html(preview.debit_account || "")}</div>
				</div>
				<div style="padding:10px 12px; border-radius:8px; background:#fafafa; border:1px solid #e5e7eb;">
					<div style="font-size:11px; color:#64748b; font-weight:600;">${__("Credit Account")}</div>
					<div style="margin-top:4px; font-weight:600;">${frappe.utils.escape_html(preview.credit_account || "")}</div>
				</div>
			</div>
			${
				blockers
					? `<div style="margin:0 0 14px; padding:10px 12px; border-radius:8px; background:#fff4e6; border:1px solid #ffcc80; color:#9a3412;">
						<strong>${__("Issues")}</strong>
						<ul style="margin:8px 0 0 18px;">${blockers}</ul>
					</div>`
					: ""
			}
			<div style="max-height:280px; overflow:auto;">
				<table class="table table-bordered" style="margin:0;">
					<thead style="background:#f8fafc;">
						<tr>
							<th>${__("Waybill")}</th>
							<th>${__("Project")}</th>
							<th>${__("Vehicle")}</th>
							<th style="text-align:right;">${__("Revenue")}</th>
							<th>${__("Transporter")}</th>
							<th style="text-align:right;">${__("Transport Cost")}</th>
						</tr>
					</thead>
					<tbody>${waybill_rows || `<tr><td colspan="6">${__("No rows")}</td></tr>`}</tbody>
				</table>
			</div>
		</div>
	`;
}

function show_invoicing_preview_dialog(report, preview, waybills, on_confirm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Invoicing Preview"),
		size: "large",
		fields: [{ fieldtype: "HTML", fieldname: "preview_html" }],
		primary_action_label: preview.can_process ? __("Process Invoicing") : __("Close"),
		primary_action() {
			if (!preview.can_process) {
				dialog.hide();
				return;
			}
			dialog.hide();
			on_confirm();
		},
	});
	dialog.fields_dict.preview_html.$wrapper.html(render_invoicing_preview_html(preview));
	dialog.show();
}

function run_invoicing_preview(report) {
	const filters = get_report_filter_values(report);
	const customer = (filters.customer || "").trim();
	const company = (filters.company || "").trim();
	const waybills = get_selected_waybills(report);

	if (!customer) {
		frappe.msgprint({
			title: __("Customer Required"),
			message: __("Select a customer before processing invoicing."),
			indicator: "orange",
		});
		return;
	}
	if (!company) {
		frappe.msgprint({
			title: __("Company Required"),
			message: __("Select a company before processing invoicing."),
			indicator: "orange",
		});
		return;
	}
	if (!waybills.length) {
		frappe.msgprint({
			title: __("No Waybills"),
			message: __("Select uninvoiced waybill rows or refresh the report."),
			indicator: "orange",
		});
		return;
	}

	frappe.call({
		method: "fleeto.api.invoicing_process.get_invoicing_preview",
		args: {
			customer,
			company,
			waybills,
		},
		freeze: true,
		freeze_message: __("Building preview..."),
		callback(response) {
			const preview = response.message || {};
			show_invoicing_preview_dialog(report, preview, waybills, () => {
				frappe.call({
					method: "fleeto.api.invoicing_process.process_invoicing",
					args: {
						customer,
						company,
						waybills,
						posting_date: filters.to_date || frappe.datetime.get_today(),
					},
					freeze: true,
					freeze_message: __("Creating Journal Entry and Purchase Orders..."),
					callback(process_response) {
						const result = process_response.message || {};
						let message = __("Journal Entry {0} created for {1}.", [
							result.journal_entry,
							format_currency_value(result.total_revenue),
						]);
						if ((result.purchase_orders || []).length) {
							const po_links = result.purchase_orders
								.map(
									(row) =>
										`<li>${frappe.utils.escape_html(row.waybill)} → ${frappe.utils.escape_html(
											row.purchase_order
										)}</li>`
								)
								.join("");
							message += `<br><br><strong>${__("Purchase Orders")}</strong><ul style="margin:8px 0 0 18px;">${po_links}</ul>`;
						}
						frappe.msgprint({
							title: __("Invoicing Completed"),
							message,
							indicator: "green",
						});
						report.refresh();
					},
				});
			});
		},
	});
}

frappe.query_reports["Invoicing Assistance"] = {
	onload(report) {
		const project_filter = report.get_filter("project");
		if (project_filter) {
			project_filter.df.get_query = () => ({
				filters: {
					custom_is_chargeable: 1,
				},
			});
			project_filter.refresh();
		}

		report.page.add_inner_button(__("Process Invoicing"), () => {
			run_invoicing_preview(report);
		});
	},

	filters: [
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.add_months(frappe.datetime.get_today(), -1),
			width: "80px",
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
			width: "80px",
		},
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1,
		},
		{
			fieldname: "customer",
			label: __("Customer"),
			fieldtype: "Link",
			options: "Customer",
			reqd: 1,
		},
		{
			fieldname: "project",
			label: __("Project"),
			fieldtype: "Link",
			options: "Project",
		},
		{
			fieldname: "status",
			label: __("Trip Status"),
			fieldtype: "Select",
			options: "\nCreate\nLoading\nLeave\nArrive\nDelivered\nCanceled\nInvoiced",
		},
		{
			fieldname: "invoicing_status",
			label: __("Invoicing Status"),
			fieldtype: "Select",
			options: "\nUninvoiced\nInvoiced",
			default: "Uninvoiced",
		},
	],

	formatter(value, row, column, data, default_formatter) {
		const formatted = default_formatter(value, row, column, data);

		if (column.fieldname === "invoicing_status" && value) {
			const color = INVOICING_STATUS_COLORS[String(value).trim()] || "#374151";
			return `<span style="
				display:inline-block;
				padding:2px 8px;
				border-radius:999px;
				background:${color}18;
				color:${color};
				font-weight:600;
				font-size:12px;
				line-height:1.4;
			">${frappe.utils.escape_html(String(value))}</span>`;
		}

		if (["lolo", "revenue"].includes(column.fieldname) && flt(value) > 0) {
			const color = column.fieldname === "revenue" ? "#15803d" : "#2563eb";
			return `<span style="color:${color}; font-weight:600;">${formatted}</span>`;
		}

		return formatted;
	},
};
