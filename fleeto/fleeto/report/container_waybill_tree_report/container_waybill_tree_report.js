frappe.query_reports["Container Waybill Tree Report"] = {
    filters: [
        {
            fieldname: "company",
            label: __("Company"),
            fieldtype: "Link",
            options: "Company",
            default: frappe.defaults.get_user_default("Company")
        },
        {
            fieldname: "transportation_system",
            label: __("Transportation System"),
            fieldtype: "Link",
            options: "Transportation system",
            default: "Container Movement"
        },
        {
            fieldname: "waybill_type",
            label: __("Waybill Type"),
            fieldtype: "Select",
            options: "\nChargeable\nNon-chargeable",
            default: "Chargeable"
        },
        {
            fieldname: "customer_po",
            label: __("Customer PO / Order No"),
            fieldtype: "Data"
        },
        {
            fieldname: "from_date",
            label: __("From Date"),
            fieldtype: "Date",
            default: frappe.datetime.add_months(frappe.datetime.get_today(), -1)
        },
        {
            fieldname: "to_date",
            label: __("To Date"),
            fieldtype: "Date",
            default: frappe.datetime.get_today()
        },
        {
            fieldname: "project",
            label: __("Project"),
            fieldtype: "Link",
            options: "Project",
            get_query: () => {
                const trans_system = frappe.query_report.get_filter_value("transportation_system");
                const filters = {};
                if (trans_system) {
                    filters["custom_transportation_system"] = trans_system;
                }
                return { filters: filters };
            }
        },
        {
            fieldname: "customer",
            label: __("Customer"),
            fieldtype: "Link",
            options: "Customer"
        },
        {
            fieldname: "container_number",
            label: __("Container Number"),
            fieldtype: "Data"
        }
    ],

    tree: true,
    name_field: "entity_name",
    parent_field: "parent_node",
    initial_depth: 1,

    formatter: function(value, row, column, data, default_formatter) {
        value = default_formatter(value, row, column, data);
        if (column.fieldname === "net_profit" && data) {
            if (data.net_profit < 0) {
                value = `<span style="color:red; font-weight:bold;">${value}</span>`;
            } else if (data.net_profit > 0) {
                value = `<span style="color:green; font-weight:bold;">${value}</span>`;
            }
        }
        return value;
    }
};