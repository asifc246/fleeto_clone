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
            "fieldname": "group_by",
            "label": __("Group By"),
            "fieldtype": "Select",
            "options": "None\nVehicle\nCreator",
            "default": "Vehicle",
            "on_change": function() {
                frappe.query_report.refresh();
            }
        },
        {
            "fieldname": "vehicle",
            "label": __("Vehicle"),
            "fieldtype": "Link",
            "options": "Vehicle"
        },
        {
            "fieldname": "driver_full_name",
            "label": __("Driver Full Name"),
            "fieldtype": "Link",
            "options": "Employee"
        },
        {
            "fieldname": "created_by_full_name",
            "label": __("Created By Full Name"),
            "fieldtype": "Link",
            "options": "User"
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
        if (data && data.way_bill && data.way_bill.indexOf("Total") !== -1) {
            value = $(`<span>${value}</span>`).css({
                "font-weight": "bold",
                "background-color": "#f0f4f8"
            }).prop('outerHTML');
        }

        // Highlight Subtotal row (when grouped)
        if (data && data.indent === 0 && data.way_bill && data.way_bill.indexOf("Total") === -1) {
            value = $(`<span>${value}</span>`).css({
                "font-weight": "bold"
            }).prop('outerHTML');
        }

        return value;
    }
};