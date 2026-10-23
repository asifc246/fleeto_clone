frappe.query_reports["Trip Scan Breakdown"] = {
	filters: [
		{
			fieldname: "sales_invoice",
			label: __("Sales Invoice"),
			fieldtype: "Link",
			options: "Sales Invoice",
			reqd: 1,
		},
		{
			fieldname: "view",
			label: __("View"),
			fieldtype: "Select",
			options: ["Legs", "Rule Results", "Container Checks"],
			default: "Legs",
			on_change: () => frappe.query_report.refresh(),
		},
		// {
		// 	fieldname: "status",
		// 	label: __("Status"),
		// 	fieldtype: "Select",
		// 	options: ["", "Billed", "Not Billed", "Applied", "Not Applied", "Ignored"],
		// 	description: __("Billed / Not Billed filter Legs. Applied / Not Applied / Ignored filter Rule Results."),
		// },
		{
			fieldname: "rule_type",
			label: __("Rule Type"),
			fieldtype: "Select",
			options: ["", "Round Trip", "Per Leg"],
			depends_on: "eval:doc.view === 'Rule Results'",
		},
		{
			fieldname: "container",
			label: __("Container"),
			fieldtype: "Data",
			depends_on: "eval:doc.view !== 'Rule Results'",
		},
		{
			fieldname: "waybill",
			label: __("Waybill"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				return frappe.db.get_link_options("Project Waybill", txt);
			},
			depends_on: "eval:doc.view === 'Legs'",
		},
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (!data) return value;

		const pill = (text, color) => `<span class="indicator-pill ${color}">${frappe.utils.escape_html(text || '')}</span>`;

		if (column.fieldname === "status") {
			return pill(data.status, data.status === "Billed" ? "green" : "red");
		}
		if (column.fieldname === "result") {
			const color = { "Applied": "green", "Not Applied": "gray", "Ignored": "orange" }[data.result] || "gray";
			return pill(data.result, color);
		}
		if (column.fieldname === "kind") {
			return pill(data.kind, data.kind === "Round Trip" ? "blue" : "gray");
		}
		return value;
	},
};