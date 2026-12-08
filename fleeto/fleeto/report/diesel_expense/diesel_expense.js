frappe.query_reports["Diesel Expense"] = {
	filters: [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
		},
		{
			fieldname: "date_basis",
			label: __("Filter Dates By"),
			fieldtype: "Select",
			options: "Expense\nWaybill",
			default: "Expense",
			reqd: 1,
			on_change() {
				toggle_diesel_expense_date_filters();
			},
		},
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
			fieldname: "waybill_from_date",
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.add_months(frappe.datetime.get_today(), -1),
			reqd: 0,
			hidden: 1,
		},
		{
			fieldname: "waybill_to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
			reqd: 0,
			hidden: 1,
		},
		{
			fieldname: "group_by",
			label: __("Group By"),
			fieldtype: "Select",
			options: "Waybill\nVehicle\nCreator\nNone",
			default: "Waybill",
			on_change() {
				frappe.query_report.refresh();
			},
		},
		{
			fieldname: "vehicle",
			label: __("Vehicle"),
			fieldtype: "Link",
			options: "Vehicle",
		},
		{
			fieldname: "driver_full_name",
			label: __("Driver"),
			fieldtype: "Link",
			options: "Driver",
		},
		{
			fieldname: "created_by_full_name",
			label: __("Created By"),
			fieldtype: "Link",
			options: "User",
		},
		{
			fieldname: "payment_status",
			label: __("Payment Status"),
			fieldtype: "Select",
			options: "\nUnpaid\nPartially Paid\nPaid",
		},
		{
			fieldname: "way_bill",
			label: __("Project Waybill"),
			fieldtype: "Link",
			options: "Project Waybill",
		},
		{
			fieldname: "project",
			label: __("Project"),
			fieldtype: "Link",
			options: "Project",
		},
	],

	onload() {
		toggle_diesel_expense_date_filters();
	},

	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (!data) {
			return value;
		}
		if (data.is_total_row) {
			return $(`<span>${value}</span>`)
				.css({
					"font-weight": "bold",
					"background-color": "#f0f4f8",
				})
				.prop("outerHTML");
		}
		if (data.is_group_header || data.indent === 0) {
			return $(`<span>${value}</span>`)
				.css({
					"font-weight": "bold",
				})
				.prop("outerHTML");
		}
		return value;
	},
};

function toggle_diesel_expense_date_filters() {
	const report = frappe.query_report;
	if (!report) {
		return;
	}

	const basis = (report.get_filter_value("date_basis") || "Expense").trim();
	const use_expense = basis === "Expense";
	const today = frappe.datetime.get_today();
	const month_ago = frappe.datetime.add_months(today, -1);

	const expense_from = report.get_filter("from_date");
	const expense_to = report.get_filter("to_date");
	const waybill_from = report.get_filter("waybill_from_date");
	const waybill_to = report.get_filter("waybill_to_date");

	if (expense_from) {
		expense_from.df.hidden = !use_expense;
		expense_from.df.reqd = use_expense ? 1 : 0;
		expense_from.refresh();
		expense_from.toggle(!use_expense ? 0 : 1);
		if (use_expense && !expense_from.get_value()) {
			expense_from.set_input(month_ago);
		}
	}
	if (expense_to) {
		expense_to.df.hidden = !use_expense;
		expense_to.df.reqd = use_expense ? 1 : 0;
		expense_to.refresh();
		expense_to.toggle(!use_expense ? 0 : 1);
		if (use_expense && !expense_to.get_value()) {
			expense_to.set_input(today);
		}
	}
	if (waybill_from) {
		waybill_from.df.hidden = use_expense;
		waybill_from.df.reqd = use_expense ? 0 : 1;
		waybill_from.refresh();
		waybill_from.toggle(use_expense ? 0 : 1);
		if (!use_expense && !waybill_from.get_value()) {
			waybill_from.set_input(month_ago);
		}
	}
	if (waybill_to) {
		waybill_to.df.hidden = use_expense;
		waybill_to.df.reqd = use_expense ? 0 : 1;
		waybill_to.refresh();
		waybill_to.toggle(use_expense ? 0 : 1);
		if (!use_expense && !waybill_to.get_value()) {
			waybill_to.set_input(today);
		}
	}
}
