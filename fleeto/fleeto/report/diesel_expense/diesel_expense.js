frappe.query_reports["Diesel Expense"] = {
    "filters": [
        {
            "fieldname": "company",
            "label": __("Company"),
            "fieldtype": "Link",
            "options": "Company",
            "default": frappe.defaults.get_user_default("Company")
        },
        {
            "fieldname": "from_date",
            "label": __("From Date"),
            "fieldtype": "Date",
            "default": frappe.datetime.add_months(frappe.datetime.get_today(), -1),
            "reqd": 1
        },
        {
            "fieldname": "to_date",
            "label": __("To Date"),
            "fieldtype": "Date",
            "default": frappe.datetime.get_today(),
            "reqd": 1
        },
        {
            "fieldname": "group_by_creator",
            "label": __("Group by Creator"),
            "fieldtype": "Check",
            "default": 1
        },
        {
            "fieldname": "created_by_full_name",
            "label": __("Created By Full Name"),
            "fieldtype": "Data"
        },
        {
            "fieldname": "driver_full_name",
            "label": __("Driver Full Name"),
            "fieldtype": "Data"
        },
        {
            "fieldname": "vehicle",
            "label": __("Vehicle"),
            "fieldtype": "Link",
            "options": "Vehicle"
        },
        {
            "fieldname": "payment_status",
            "label": __("Payment Status"),
            "fieldtype": "Select",
            "options": "\nUnpaid\nPartially Paid\nPaid"
        },
        {
            "fieldname": "way_bill",
            "label": __("Project Waybill"),
            "fieldtype": "Link",
            "options": "Project Waybill"
        },
        {
            "fieldname": "project",
            "label": __("Project"),
            "fieldtype": "Link",
            "options": "Project"
        }
    ],

    formatter: function(value, row, column, data, default_formatter) {
        value = default_formatter(value, row, column, data);

        // Highlight Grand Total row
        if (data && data.name && data.name.includes("Total")) {
            value = $(`<span>${value}</span>`).css({
                "font-weight": "bold",
                "background-color": "#f0f4f8"
            }).prop('outerHTML');
        }

        // Highlight Group Subtotal row
        if (data && data.indent === 0 && !data.name.includes("Total")) {
            value = $(`<span>${value}</span>`).css({
                "font-weight": "bold"
            }).prop('outerHTML');
        }

        return value;
    }
};