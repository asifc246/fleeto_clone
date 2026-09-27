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
	],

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

		if (column.fieldname === "dwell_days" && cint(value) > 0) {
			const days = cint(value);
			const color = days >= 7 ? "#b91c1c" : days >= 3 ? "#ea580c" : "#15803d";
			return `<span style="color:${color};font-weight:600;">${days}</span>`;
		}

		return formatted;
	},
};

function cint(v) {
	const n = parseInt(v, 10);
	return isNaN(n) ? 0 : n;
}
