// Copyright (c) 2026, atta and contributors
// For license information, please see license.txt
frappe.query_reports["Container EIR Register"] = {
    "filters": [
        {
            "fieldname": "project",
            "label": __("Project"),
            "fieldtype": "Link",
            "options": "Project"
        },
        {
            "fieldname": "customer",
            "label": __("Customer"),
            "fieldtype": "Link",
            "options": "Customer"
        },
        {
            "fieldname": "project_waybill",
            "label": __("Waybill"),
            "fieldtype": "Link",
            "options": "Project Waybill"
        },
        {
            "fieldname": "yard",
            "label": __("Yard"),
            "fieldtype": "Link",
            "options": "Warehouse"
        }
    ]
};