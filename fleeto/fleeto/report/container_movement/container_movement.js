const STATUS_COLORS = {
	"In Yard": "#0f766e",
	"In Transit": "#c2410c",
	"Moved Out": "#94a3b8",
	Canceled: "#9f1239",
};

const DWELL_COLORS = {
	fresh: "#0f766e",
	watch: "#ca8a04",
	critical: "#be123c",
};

const LATEST_ROW = {
	"In Yard": { bg: "#ecfdf5", border: "#0f766e" },
	"In Transit": { bg: "#fff1e7", border: "#c2410c" },
};

const CANCELED_ROW = { bg: "#fff1f2", border: "#9f1239" };

frappe.query_reports["Container Movement"] = {
	filters: [
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.add_months(frappe.datetime.get_today(), -1),
			reqd: 1,
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
			reqd: 1,
		},
		{
			fieldname: "yard",
			label: __("Yard"),
			fieldtype: "Link",
			options: "Warehouse",
		},
		{
			fieldname: "terminal",
			label: __("Terminal"),
			fieldtype: "Link",
			options: "Yard",
		},
		{
			fieldname: "project_waybill",
			label: __("Waybill"),
			fieldtype: "Link",
			options: "Project Waybill",
		},
		{
			fieldname: "order_number",
			label: __("Order Number"),
			fieldtype: "Data",
		},
		{
			fieldname: "cro_number",
			label: __("CRO Number"),
			fieldtype: "Data",
		},
		{
			fieldname: "loading_location",
			label: __("Loading Location"),
			fieldtype: "Autocomplete",
			ignore_validation: 1,
			get_query() {
				return {
					query: "fleeto.fleeto.report.container_movement.container_movement.location_filter_query",
					params: { kind: "loading" },
				};
			},
		},
		{
			fieldname: "offloading_location",
			label: __("Offloading Location"),
			fieldtype: "Autocomplete",
			ignore_validation: 1,
			get_query() {
				return {
					query: "fleeto.fleeto.report.container_movement.container_movement.location_filter_query",
					params: { kind: "offloading" },
				};
			},
		},
		{
			fieldname: "container_number",
			label: __("Container No"),
			fieldtype: "Data",
		},
		{
			fieldname: "container_type",
			label: __("Container Type"),
			fieldtype: "Select",
			options: "\n20DC\n40DC\n20HC\n40HC",
		},
		{
			fieldname: "current_status",
			label: __("Current Status"),
			fieldtype: "Select",
			options: "\nIn Yard\nIn Transit",
		},
		{
			fieldname: "dwell_bucket",
			label: __("Days in Yard"),
			fieldtype: "Select",
			options: [
				{ label: "", value: "" },
				{ label: __("Fresh — 0 to 2 days"), value: "fresh" },
				{ label: __("Watch — 3 to 6 days"), value: "watch" },
				{ label: __("Critical — 7+ days"), value: "critical" },
				{ label: __("Any dwell — 1+ days"), value: "any" },
				{ label: __("Custom range…"), value: "custom" },
			],
		},
		{
			fieldname: "min_days",
			label: __("From"),
			fieldtype: "Int",
			placeholder: __("Min days"),
			depends_on: "eval:doc.dwell_bucket=='custom'",
		},
		{
			fieldname: "max_days",
			label: __("To"),
			fieldtype: "Int",
			placeholder: __("Max days"),
			depends_on: "eval:doc.dwell_bucket=='custom'",
		},
		{
			fieldname: "customer",
			label: __("Customer"),
			fieldtype: "Link",
			options: "Customer",
		},
		{
			fieldname: "project",
			label: __("Project"),
			fieldtype: "Link",
			options: "Project",
		},
		{
			fieldname: "route",
			label: __("Route Name"),
			fieldtype: "Link",
			options: "Transport Route",
			get_query() {
				const project = frappe.query_report.get_filter_value("project");
				if (!project) {
					return {};
				}
				return {
					query: "fleeto.fleeto.report.container_movement.container_movement.project_route_query",
					filters: { project },
				};
			},
		},
		{
			fieldname: "vehicle",
			label: __("Truck"),
			fieldtype: "Link",
			options: "Vehicle",
		},
		{
			fieldname: "driver",
			label: __("Driver"),
			fieldtype: "Link",
			options: "Driver",
		},
		{
			fieldname: "transporter",
			label: __("Transporter"),
			fieldtype: "Link",
			options: "Supplier",
		},
		{
			fieldname: "show_all_legs",
			label: __("Show All History"),
			fieldtype: "Check",
			default: 0,
		},
		{
			fieldname: "show_canceled",
			label: __("Show Canceled EIR"),
			fieldtype: "Check",
			default: 0,
		},
		{
			fieldname: "row_limit",
			label: __("Row Limit"),
			fieldtype: "Int",
			default: 100,
			hidden: 1,
		},
	],

	onload(report) {
		report.page.add_inner_message(
			`<span class="text-muted" style="font-size:12px;">
				<span style="color:${STATUS_COLORS["In Yard"]};font-weight:600;">●</span> ${__("In Yard")}
				&nbsp;&nbsp;
				<span style="color:${STATUS_COLORS["In Transit"]};font-weight:600;">●</span> ${__("In Transit")}
				&nbsp;&nbsp;
				<span style="color:${STATUS_COLORS["Moved Out"]};font-weight:600;">●</span> ${__("Moved Out")}
				&nbsp;&nbsp;
				<span style="color:${STATUS_COLORS.Canceled};font-weight:600;">●</span> ${__("Canceled")}
				&nbsp;|&nbsp;
				<span style="color:${DWELL_COLORS.fresh};font-weight:600;">●</span> Fresh 0–2
				&nbsp;&nbsp;
				<span style="color:${DWELL_COLORS.watch};font-weight:600;">●</span> Watch 3–6
				&nbsp;&nbsp;
				<span style="color:${DWELL_COLORS.critical};font-weight:600;">●</span> Critical 7+
			</span>`
		);

		setup_container_movement_paging(report);
		report.export_report = () => export_container_movement_with_columns(report);

		if (!report._cm_refresh_wrapped) {
			report._cm_refresh_wrapped = true;
			const original_refresh = report.refresh.bind(report);
			report.refresh = function (...args) {
				if (report.$cm_paging) {
					report.$cm_paging.hide();
				}
				return original_refresh(...args);
			};
		}
	},

	after_datatable_render() {
		update_container_movement_paging(frappe.query_report);
	},

	formatter(value, row, column, data, default_formatter) {
		if (!data) {
			return default_formatter(value, row, column, data);
		}

		let content = default_formatter(value, row, column, data);

		if (column.fieldname === "container_number" && value && cint(data.is_latest)) {
			content = `<span style="font-weight:600;">${frappe.utils.escape_html(
				String(value)
			)}</span>`;
		} else if (column.fieldname === "current_status" && value) {
			if (cint(data.is_canceled)) {
				content = `<span style="
					display:inline-block;
					padding:2px 10px;
					border-radius:999px;
					background:#9f123918;
					color:#9f1239;
					font-weight:600;
					font-size:12px;
					line-height:1.4;
				">${frappe.utils.escape_html(String(value))}</span>`;
			} else {
				const is_latest = cint(data.is_latest);
				const status = is_latest ? String(value).trim() : __("Moved Out");
				const color =
					STATUS_COLORS[is_latest ? String(value).trim() : "Moved Out"] || "#374151";
				if (is_latest) {
					content = `<span style="
						display:inline-block;
						padding:2px 10px;
						border-radius:999px;
						background:${color};
						color:#fff;
						font-weight:600;
						font-size:12px;
						line-height:1.4;
					">${frappe.utils.escape_html(status)}</span>`;
				} else {
					content = `<span style="
						display:inline-block;
						padding:2px 10px;
						border-radius:999px;
						background:${color}18;
						color:${color};
						font-weight:500;
						font-size:12px;
						line-height:1.4;
					">${frappe.utils.escape_html(status)}</span>`;
				}
			}
		} else if (column.fieldname === "movement_path" && value && value !== "—") {
			const safe = frappe.utils.escape_html(String(value));
			content = `<span style="
				display:inline-flex;
				align-items:center;
				gap:6px;
				padding:2px 10px;
				border-radius:8px;
				background:#f1f5f9;
				color:#334155;
				font-weight:500;
				font-size:12px;
				font-family:ui-monospace, SFMono-Regular, Menlo, monospace;
			">${safe}</span>`;
		} else if (column.fieldname === "dwell_days") {
			if (String(data.current_status || "").trim() === "In Transit") {
				content = `<span style="color:#8a95a0;font-weight:600;">—</span>`;
			} else {
				const days = cint(value);
				const color =
					days >= 7
						? DWELL_COLORS.critical
						: days >= 3
						? DWELL_COLORS.watch
						: DWELL_COLORS.fresh;
				const label = days === 1 ? __("1 day") : __("{0} days", [days]);
				content = `<span style="
					display:inline-block;
					padding:2px 10px;
					border-radius:999px;
					background:${color}18;
					color:${color};
					font-weight:600;
					font-size:12px;
					line-height:1.4;
					min-width:3.5rem;
					text-align:center;
				">${frappe.utils.escape_html(label)}</span>`;
			}
		} else if (column.fieldname === "cancel_reason" && value) {
			content = `<span style="color:#9f1239;font-weight:500;">${frappe.utils.escape_html(
				String(value)
			)}</span>`;
		}

		if (cint(data.is_canceled)) {
			return `<div style="
				background:${CANCELED_ROW.bg};
				margin:-0.5rem -0.625rem;
				padding:0.5rem 0.625rem;
				border-left:3px solid ${CANCELED_ROW.border};
				color:#9f1239;
			">${content}</div>`;
		}

		if (!cint(data.is_latest)) {
			return content;
		}

		const palette = LATEST_ROW[data.current_status] || { bg: "#f8fafc", border: "#64748b" };
		return `<div style="
			background:${palette.bg};
			margin:-0.5rem -0.625rem;
			padding:0.5rem 0.625rem;
			border-left:3px solid ${palette.border};
		">${content}</div>`;
	},
};

function cint(v) {
	const n = parseInt(v, 10);
	return isNaN(n) ? 0 : n;
}

const CM_PAGING_VALUES = [100, 200, 300, 2500];

function setup_container_movement_paging(report) {
	if (report._cm_paging_ready) {
		return;
	}
	report._cm_paging_ready = true;
	report._cm_page_count = 100;

	report.$cm_paging = $(`
		<div class="list-paging-area level cm-paging-area" style="display:none;margin-top:8px;">
			<div class="level-left">
				<div class="btn-group">
					${CM_PAGING_VALUES.map(
						(value) => `
						<button type="button" class="btn btn-default btn-sm btn-paging"
							data-value="${value}">
							${value}
						</button>
					`
					).join("")}
				</div>
			</div>
			<div class="level-right">
				<button type="button" class="btn btn-default btn-sm btn-more">
					${__("Show More")}
				</button>
				<button type="button" class="btn btn-default btn-sm btn-show-all" style="margin-left:8px;">
					${__("Show All")}
				</button>
			</div>
		</div>
	`);
	if (report.$report?.length) {
		report.$cm_paging.insertAfter(report.$report);
	} else {
		report.$cm_paging.appendTo(report.page.main);
	}

	mark_container_movement_paging_btn(report, report._cm_page_count);

	report.$cm_paging.on("click", ".btn-paging", (e) => {
		const value = cint($(e.currentTarget).data("value")) || 100;
		report._cm_page_count = value;
		mark_container_movement_paging_btn(report, value);
		report.set_filter_value("row_limit", value);
	});

	report.$cm_paging.on("click", ".btn-more", () => {
		const step = report._cm_page_count || 100;
		const current = cint(report.get_filter_value("row_limit")) || step;
		report.set_filter_value("row_limit", current + step);
	});

	report.$cm_paging.on("click", ".btn-show-all", () => {
		report.set_filter_value("row_limit", 0);
	});

	(report.filters || []).forEach((f) => {
		if (!f?.df || f.df.fieldname === "row_limit") {
			return;
		}
		const prev = f.df.on_change;
		f.df.on_change = () => {
			report._cm_page_count = 100;
			mark_container_movement_paging_btn(report, 100);
			const lim = report.get_filter("row_limit");
			if (lim && cint(lim.get_value()) !== 100) {
				lim.set_input(100);
			}
			if (prev) {
				prev(report);
			}
		};
	});
}

function mark_container_movement_paging_btn(report, value) {
	if (!report?.$cm_paging?.length) {
		return;
	}
	report.$cm_paging.find(".btn-paging").removeClass("btn-info");
	report.$cm_paging.find(`.btn-paging[data-value="${value}"]`).addClass("btn-info");
}

function update_container_movement_paging(report) {
	if (!report?.$cm_paging?.length) {
		return;
	}
	const meta = report.$status?.find(".cm-page-meta");
	const has_more = cint(meta?.attr("data-has-more"));
	const total = cint(meta?.attr("data-total"));
	if (!total) {
		report.$cm_paging.hide();
		return;
	}

	report.$cm_paging.show();
	report.$cm_paging.find(".btn-more").toggle(!!has_more);
	report.$cm_paging.find(".btn-show-all").toggle(!!has_more);

	const limit = cint(report.get_filter_value("row_limit"));
	if (limit <= 0) {
		report.$cm_paging.find(".btn-paging").removeClass("btn-info");
	} else if (CM_PAGING_VALUES.includes(limit)) {
		mark_container_movement_paging_btn(report, limit);
		report._cm_page_count = limit;
	} else {
		mark_container_movement_paging_btn(report, report._cm_page_count || 100);
	}
}

function export_container_movement_with_columns(report) {
	const columns = (report.columns || []).filter(
		(col) => col.fieldname && col.fieldtype !== "Check" && !col.hidden
	);
	if (!columns.length) {
		frappe.msgprint(__("No columns available to export."));
		return;
	}

	const dialog = new frappe.ui.Dialog({
		title: __("Export Report: {0}", [__("Container Movement")]),
		fields: [
			{
				label: __("File Format"),
				fieldname: "file_format",
				fieldtype: "Select",
				options: ["Excel", "CSV"],
				default: "Excel",
				reqd: 1,
			},
			{
				label: __("Include filters"),
				fieldname: "include_filters",
				fieldtype: "Check",
			},
			{
				fieldtype: "Section Break",
				label: __("Columns"),
			},
			{
				label: __("Select Columns"),
				fieldname: "columns",
				fieldtype: "MultiCheck",
				columns: 2,
				select_all: true,
				options: columns.map((df) => ({
					label: __(df.label),
					value: df.fieldname,
					checked: true,
				})),
			},
		],
		primary_action_label: __("Download"),
		primary_action(values) {
			const selected = values.columns || [];
			if (!selected.length) {
				frappe.msgprint(__("Please select at least one column."));
				return;
			}

			const filters = report.get_filter_values(true) || {};
			filters.row_limit = 0;
			const applied_filters = {};
			Object.entries(filters || {}).forEach(([key, value]) => {
				if (key === "row_limit") {
					return;
				}
				const filter = report.get_filter(key);
				if (filter && filter.df && !filter.df.hidden_due_to_dependency) {
					applied_filters[filter.df.label] = value;
				}
			});

			open_url_post(frappe.request.url, {
				cmd: "fleeto.fleeto.report.container_movement.container_movement.export_with_columns",
				report_name: report.report_name,
				file_format_type: values.file_format,
				filters,
				applied_filters,
				selected_columns: selected,
				visible_idx: [],
				include_filters: values.include_filters ? 1 : 0,
				csv_delimiter: ",",
				csv_quoting: 2,
			});
			dialog.hide();
		},
	});

	dialog.show();
}
