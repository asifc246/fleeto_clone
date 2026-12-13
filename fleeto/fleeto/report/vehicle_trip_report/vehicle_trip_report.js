const STATUS_COLORS = {
	Create: "#6b7280",
	Loading: "#ea580c",
	Leave: "#2563eb",
	Arrive: "#7c3aed",
	Delivered: "#15803d",
	Canceled: "#b91c1c",
};

frappe.query_reports["Vehicle Trip Report"] = {
	filters: [
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.add_months(frappe.datetime.get_today(), -1),
			reqd: 1,
			width: "80px",
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
			reqd: 1,
			width: "80px",
		},
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
		},
		{
			fieldname: "vehicle",
			label: __("Vehicle"),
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
			fieldname: "project",
			label: __("Project"),
			fieldtype: "Link",
			options: "Project",
		},
		{
			fieldname: "status",
			label: __("Trip Status"),
			fieldtype: "Select",
			options: "\nCreate\nLoading\nLeave\nArrive\nDelivered\nCanceled",
		},
	],

	formatter(value, row, column, data, default_formatter) {
		const formatted = default_formatter(value, row, column, data);

		if (column.fieldname === "status" && value) {
			const color = STATUS_COLORS[String(value).trim()] || "#374151";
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

		if (column.fieldname === "routes" && value && value !== "—") {
			return `<span style="color:#374151;">${frappe.utils.escape_html(
				String(value)
			)}</span>`;
		}

		if (
			[
				"revenue",
				"trip_amount",
				"diesel_cost",
				"profit",
				"expense_outstanding",
			].includes(column.fieldname) &&
			flt(value) !== 0
		) {
			let color = "#4b5563";
			if (column.fieldname === "expense_outstanding") {
				color = "#b45309";
			} else if (column.fieldname === "diesel_cost") {
				color = "#b91c1c";
			} else if (column.fieldname === "revenue") {
				color = "#1d4ed8";
			} else if (column.fieldname === "trip_amount") {
				color = "#7c3aed";
			} else if (column.fieldname === "profit") {
				color = flt(value) >= 0 ? "#15803d" : "#b91c1c";
			}
			return `<span style="color:${color}; font-weight:600;">${formatted}</span>`;
		}

		return formatted;
	},
};
