frappe.provide('frappe.ui.form');

frappe.ui.form.VehicleQuickEntryForm = class VehicleQuickEntryForm extends frappe.ui.form.QuickEntryForm {
    render_dialog() {
        const is_waybill = cur_frm && cur_frm.doctype === 'Project Waybill';
        this.is_custom_case = is_waybill && cur_frm.doc.outsource_transport === 1;

        const transporter_field = {
            fieldname: "custom_transporter",
            fieldtype: "Link",
            label: __("Transporter"),
            options: "Supplier",
            reqd: 0
        };

        if (this.is_custom_case) {
            this.mandatory = [
                {
                    fieldname: "license_plate",
                    fieldtype: "Data",
                    label: __("License Plate"),
                    reqd: 1
                },
                {
                    fieldname: "last_odometer",
                    fieldtype: "Int",
                    label: __("Odometer Value (Last)"),
                    reqd: 1
                },
                {
                    fieldname: "custom_owner",
                    fieldtype: "Data",
                    label: __("Owner"),
                    reqd: 1
                },
                transporter_field
            ];
        } else {
            this.mandatory = [
                {
                    fieldname: "license_plate",
                    fieldtype: "Data",
                    label: __("License Plate"),
                    reqd: 1
                },
                {
                    fieldname: "make",
                    fieldtype: "Data",
                    label: __("Make"),
                    reqd: 1
                },
                {
                    fieldname: "model",
                    fieldtype: "Data",
                    label: __("Model"),
                    reqd: 1
                },
                {
                    fieldname: "last_odometer",
                    fieldtype: "Int",
                    label: __("Odometer Value (Last)"),
                    reqd: 1
                },
                transporter_field
            ];
        }

        super.render_dialog();

        if (this.dialog) {
            // Apply Supplier filter to match is_transporter = 1
            this.dialog.fields_dict.custom_transporter.get_query = () => {
                return {
                    filters: {
                        is_transporter: 1
                    }
                };
            };

            if (this.is_custom_case) {
                this.dialog.set_value("custom_owner", "PVT");
                if (!this.dialog.get_value("last_odometer")) {
                    this.dialog.set_value("last_odometer", 0);
                }
            }
        }
    }

    validate_license_plate(license_plate) {
        license_plate = (license_plate || "").trim();
        if (!license_plate) return false;

        const regex = /^[0-9]+ [A-Z]{3}$/;
        if (!regex.test(license_plate)) {
            frappe.msgprint({
                title: __("Invalid License Plate"),
                indicator: "red",
                message: __("License Plate must be like {0} (numbers, a space, then 3 capital letters).", [
                    "<b>1324 ADB</b>"
                ])
            });
            return false;
        }
        return true;
    }

    insert() {
        let values = this.dialog.get_values();
        if (!values) return;

        // 1. Validate License Plate format
        if (!this.validate_license_plate(values.license_plate)) {
            return;
        }

        // 2. Populate fallback make & model for outsource case
        if (this.is_custom_case) {
            if (!values.make) values.make = "Truck";
            if (!values.model) values.model = 2026;
        }

        return frappe.call({
            method: "frappe.client.insert",
            args: {
                doc: Object.assign({ doctype: this.doctype }, values)
            },
            callback: (r) => {
                if (!r.exc && r.message) {
                    frappe.show_alert({
                        message: __("{0} {1} created", [__(this.doctype), r.message.name]),
                        indicator: "green"
                    });

                    this.dialog.hide();

                    if (this.after_insert) {
                        this.after_insert(r.message);
                    }

                    if (cur_frm && cur_frm.doctype === 'Project Waybill') {
                        const link_field = cur_frm.fields_dict.vehicle ? 'vehicle' : 'vehicle_plate';
                        if (cur_frm.fields_dict[link_field]) {
                            cur_frm.set_value(link_field, r.message.name);
                        }
                    }
                }
            }
        });
    }
};