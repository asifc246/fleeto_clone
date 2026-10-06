frappe.query_reports["Truck Revenue Group Summary"] = {
    // Quick chart switcher (chart itself is optional via the Show Chart filter)
    "onload": function (report) {
        ["Routes", "Trucks", "Drivers", "Transporters", "Daily Trend"].forEach(view => {
            report.page.add_inner_button(
                __(view),
                () => frappe.query_report.set_filter_value("chart_by", view),
                __("Chart View")
            );
        });
    },

    "filters": [
        {
            "fieldname": "from_date",
            "label": __("From Date"),
            "fieldtype": "Date",
            "default": frappe.datetime.month_start()
        },
        {
            "fieldname": "to_date",
            "label": __("To Date"),
            "fieldtype": "Date",
            "default": frappe.datetime.get_today()
        },
        {
            "fieldname": "project",
            "label": __("Project"),
            "fieldtype": "Link",
            "options": "Project",
            // Not mandatory so user can run for ALL projects or any single project
            "on_change": function () {
                frappe.query_report.set_filter_value("transport_route", "");
                frappe.query_report.refresh();
            }
        },
        {
            "fieldname": "transport_route",
            "label": __("Transport Route"),
            "fieldtype": "Link",
            "options": "Transport Route",
            "get_query": function () {
                var project = frappe.query_report.get_filter_value("project");

                // If a Project is selected, filter routes strictly to that project's child table
                if (project) {
                    return {
                        query: "fleeto.fleeto.report.truck_revenue_group_summary.truck_revenue_group_summary.get_project_routes_query",
                        filters: {
                            "project": project
                        }
                    };
                }
                // Otherwise, show all Transport Routes
                return {};
            },
            "on_change": function () {
                frappe.query_report.refresh();
            }
        },
        {
            "fieldname": "customer",
            "label": __("Customer"),
            "fieldtype": "Link",
            "options": "Customer"
        },
        {
            "fieldname": "vehicle",
            "label": __("Vehicle"),
            "fieldtype": "Link",
            "options": "Vehicle"
        },
        {
            "fieldname": "transporter",
            "label": __("Transporter"),
            "fieldtype": "Link",
            "options": "Supplier"
        },
        {
            "fieldname": "show_chart",
            "label": __("Show Chart"),
            "fieldtype": "Check",
            "default": 1
        },
        {
            "fieldname": "chart_by",
            "label": __("Chart By"),
            "fieldtype": "Select",
            "options": ["Routes", "Trucks", "Drivers", "Transporters", "Daily Trend"],
            "default": "Routes"
        },
        {
            "fieldname": "chart_routes",
            "label": __("Top N in Chart"),
            "fieldtype": "Select",
            "options": ["5", "10", "15", "All"],
            "default": "10"
        }
    ],

    // Makes the numbers easier to scan:
    //  - zero trips are shown as a faded dash
    //  - highest route count in each row is highlighted
    //  - Total Trips is bold
    "formatter": function (value, row, column, data, default_formatter) {
        let formatted = default_formatter(value, row, column, data);

        if (!data || !column || !column.fieldname) {
            return formatted;
        }

        const fn = column.fieldname;
        const is_count = fn.startsWith("route_") || fn === "other_trips";

        if (is_count) {
            if (!value) {
                return `<span style="color:#b0b7c3;">&ndash;</span>`;
            }

            // Highest route count in this row
            let row_max = 0;
            Object.keys(data).forEach(key => {
                if (key.startsWith("route_") && data[key] > row_max) {
                    row_max = data[key];
                }
            });

            if (fn.startsWith("route_") && value === row_max) {
                return `<span style="color:#2d6cdf;font-weight:600;">${formatted}</span>`;
            }
            if (fn === "other_trips") {
                return `<span style="color:#e24c4c;">${formatted}</span>`;
            }
            return formatted;
        }

        if (fn === "total_trips") {
            return `<b>${formatted}</b>`;
        }

        // Medal colours for the top 3 ranked trucks
        if (fn === "sr_no" && value <= 3) {
            const colors = {1: "#e0a800", 2: "#8a94a6", 3: "#b8733a"};
            return `<span style="color:${colors[value]};font-weight:700;">${formatted}</span>`;
        }

        return formatted;
    }
};