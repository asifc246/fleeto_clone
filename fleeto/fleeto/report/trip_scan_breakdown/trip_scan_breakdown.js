frappe.query_reports["Trip Scan Breakdown"] = {
	filters: [
		{ fieldname: "sales_invoice", label: __("Sales Invoice"), fieldtype: "Link", options: "Sales Invoice", reqd: 1 },
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: ["", "Billed", "Not Billed"] },
		{ fieldname: "waybill", label: __("Waybill"), fieldtype: "Data" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "status" && data) {
			let color = data.status === "Billed" ? "green" : "red";
			value = `<span class="indicator-pill ${color}">${data.status}</span>`;
		}
		return value;
	},
};