const STATUS_COLORS = {
	"In Yard": "#15803d",
	"In Transit": "#2563eb",
	Partial: "#6b7280",
};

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
			fieldname: "movement_status",
			label: __("Status"),
			fieldtype: "Select",
			options: "\nIn Yard\nIn Transit\nPartial",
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
	],

	onload(report) {
		report.page.add_inner_message(
			`<span class="text-muted" style="font-size:12px;">
				<span style="color:#15803d;font-weight:600;">●</span> Fresh 0–2
				&nbsp;&nbsp;
				<span style="color:#ea580c;font-weight:600;">●</span> Watch 3–6
				&nbsp;&nbsp;
				<span style="color:#b91c1c;font-weight:600;">●</span> Critical 7+
			</span>`
		);

		report.export_report = () => export_container_movement_with_columns(report);
	},

	formatter(value, row, column, data, default_formatter) {
		const formatted = default_formatter(value, row, column, data);
		if (!data) return formatted;

		if (column.fieldname === "movement_status" && value) {
			const color = STATUS_COLORS[String(value).trim()] || "#374151";
			return `<span style="
				display:inline-block;
				padding:2px 10px;
				border-radius:999px;
				background:${color}18;
				color:${color};
				font-weight:600;
				font-size:12px;
				line-height:1.4;
			">${frappe.utils.escape_html(String(value))}</span>`;
		}

		if (column.fieldname === "movement_path" && value && value !== "—") {
			const safe = frappe.utils.escape_html(String(value));
			return `<span style="
				display:inline-flex;
				align-items:center;
				gap:6px;
				padding:2px 10px;
				border-radius:8px;
				background:#f3f4f6;
				color:#1f2937;
				font-weight:500;
				font-size:12px;
				font-family:ui-monospace, SFMono-Regular, Menlo, monospace;
			">${safe}</span>`;
		}

		if (column.fieldname === "dwell_days") {
			const days = cint(value);
			const color = days >= 7 ? "#b91c1c" : days >= 3 ? "#ea580c" : "#15803d";
			const label = days === 1 ? __("1 day") : __("{0} days", [days]);
			return `<span style="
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

		return formatted;
	},
};

function cint(v) {
	const n = parseInt(v, 10);
	return isNaN(n) ? 0 : n;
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

			const filters = report.get_filter_values(true);
			const applied_filters = {};
			Object.entries(filters || {}).forEach(([key, value]) => {
				const filter = report.get_filter(key);
				if (filter && filter.df && !filter.df.hidden_due_to_dependency) {
					applied_filters[filter.df.label] = value;
				}
			});

			const visible_idx = report.datatable?.bodyRenderer?.visibleRowIndices || [];
			if (visible_idx.length + 1 === (report.data || []).length) {
				visible_idx.push(visible_idx.length);
			}

			open_url_post(frappe.request.url, {
				cmd: "fleeto.fleeto.report.container_movement.container_movement.export_with_columns",
				report_name: report.report_name,
				file_format_type: values.file_format,
				filters,
				applied_filters,
				selected_columns: selected,
				visible_idx,
				include_filters: values.include_filters ? 1 : 0,
				csv_delimiter: ",",
				csv_quoting: 2,
			});
			dialog.hide();
		},
	});

	dialog.show();
}
