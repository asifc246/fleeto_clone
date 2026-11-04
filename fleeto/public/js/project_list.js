frappe.listview_settings['Project'] = {
    add_fields: ["custom_cstatus"],
    get_indicator: function (doc) {
        const status_colors = {
            "Open": "red",
            "Hold": "yellow",
            "Completed": "green",
            "Cancelled": "grey"
        };

        const status = doc.custom_cstatus;
        const color = status_colors[status] || "grey";

        return [__(status), color, `custom_cstatus,=,${status}`];
    }
};