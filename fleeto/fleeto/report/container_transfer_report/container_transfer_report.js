frappe.query_reports["Container Transfer Report"] = {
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
			fieldname: "status",
			label: __("Status"),
			fieldtype: "Select",
			options: "\nDraft\nSubmitted\nCancelled",
			default: "Submitted",
		},
		{
			fieldname: "transfer_type",
			label: __("Transfer Type"),
			fieldtype: "Select",
			options: "\nMove\nSwap",
		},
		{ fieldname: "booking", label: __("Booking (either side)"), fieldtype: "Link", options: "Sales Order" },
		{ fieldname: "from_booking", label: __("From Booking (Sender)"), fieldtype: "Link", options: "Sales Order" },
		{ fieldname: "to_booking", label: __("To Booking (Receiver)"), fieldtype: "Link", options: "Sales Order" },
		{ fieldname: "customer", label: __("Customer (either side)"), fieldtype: "Link", options: "Customer" },
		{ fieldname: "project", label: __("Project (either side)"), fieldtype: "Link", options: "Project" },
		{ fieldname: "shipping_line", label: __("Shipping Line (either side)"), fieldtype: "Data" },
		{ fieldname: "container_number", label: __("Container Number"), fieldtype: "Data" },
		{
			fieldname: "direction",
			label: __("Direction"),
			fieldtype: "Select",
			options: "\nSender to Receiver\nReceiver to Sender",
		},
		{ fieldname: "route_changed", label: __("Route Changed Only"), fieldtype: "Check" },
		{
			fieldname: "group_by",
			label: __("Show"),
			fieldtype: "Select",
			options: "Container\nTransfer",
			default: "Container",
		},
	],

	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "status" && data) {
			const color = { Submitted: "green", Draft: "orange", Cancelled: "red" }[data.status];
			if (color) value = `<span class="indicator-pill ${color}">${data.status}</span>`;
		}
		if (column.fieldname === "route_status" && data && data.route_status) {
			const color = data.route_status === "Changed" ? "blue" : "orange";
			value = `<span class="indicator-pill ${color}">${data.route_status}</span>`;
		}
		return value;
	},
};