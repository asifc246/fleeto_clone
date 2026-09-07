// waybill_eir_integration.js

frappe.ui.form.on('Project Waybill', {
    refresh: function(frm) {
        // إظهار الزر فقط إذا كان المستند محفوظاً
        if (!frm.is_new()) {
            frm.add_custom_button(__('EIR'), function() {
                frm.events.create_eir_from_waybill(frm);
            }, __('Create'));
        }
    },

    create_eir_from_waybill: function(frm) {
        if (!frm.doc.containers || frm.doc.containers.length === 0) {
            frappe.msgprint(__('Please add at least one container to the Waybill first.'));
            return;
        }

        if (frm.doc.containers.length === 1) {
            let row = frm.doc.containers[0];
            frm.events.route_to_eir(frm, row.container_number, row.container_type);
        } else {
            let container_options = frm.doc.containers.map(row => row.container_number).filter(Boolean);
            
            frappe.prompt([
                {
                    label: __('Select Container'),
                    fieldname: 'container_number',
                    fieldtype: 'Select',
                    options: container_options.join('\n'),
                    reqd: 1
                }
            ], (values) => {
                let selected_row = frm.doc.containers.find(row => row.container_number === values.container_number);
                frm.events.route_to_eir(frm, selected_row.container_number, selected_row.container_type);
            }, __('Create EIR'), __('Create'));
        }
    },

    route_to_eir: function(frm, container_number, container_type) {
        frappe.route_options = {
            "project_waybill": frm.doc.name,
            "container_number": container_number,
            "container_type": container_type,
            "date_and_time": frappe.datetime.now_datetime()
        };
        frappe.new_doc('EIR');
    }
});