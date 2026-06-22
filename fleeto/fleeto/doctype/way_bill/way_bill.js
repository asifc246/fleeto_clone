frappe.ui.form.on('Way Bill', {
    refresh: function(frm) {
        calculate_trip_totals(frm);
    },

    route_details_add: function(frm) {
        calculate_trip_totals(frm);
    },

    route_details_remove: function(frm) {
        calculate_trip_totals(frm);
    }
});

// Child Table Events
frappe.ui.form.on('Route Details', {
    route_master: function(frm, cdt, cdn) {
        let row = locals[cdt][cdn];

        if (row.route_master) {
            frappe.db.get_value(
                'Transport Route',
                row.route_master,
                ['km', 'fuel_average', 'diesel_price', 'trip_amount'],
                (r) => {
                    if (r) {
                        frappe.model.set_value(cdt, cdn, 'km', flt(r.km));
                        frappe.model.set_value(cdt, cdn, 'fuel_average', flt(r.fuel_average));
                        frappe.model.set_value(cdt, cdn, 'diesel_price', flt(r.diesel_price));
                        frappe.model.set_value(cdt, cdn, 'trip_amount', flt(r.trip_amount));

                        calculate_row_fuel(frm, cdt, cdn);
                    }
                }
            );
        } else {
            frappe.model.set_value(cdt, cdn, 'km', 0);
            frappe.model.set_value(cdt, cdn, 'fuel_average', 0);
            frappe.model.set_value(cdt, cdn, 'diesel_price', 0);
            frappe.model.set_value(cdt, cdn, 'trip_amount', 0);

            calculate_row_fuel(frm, cdt, cdn);
        }
    },

    km: function(frm, cdt, cdn) {
        calculate_row_fuel(frm, cdt, cdn);
    },

    fuel_average: function(frm, cdt, cdn) {
        calculate_row_fuel(frm, cdt, cdn);
    },

    diesel_price: function(frm, cdt, cdn) {
        calculate_row_fuel(frm, cdt, cdn);
    },

    trip_amount: function(frm) {
        calculate_trip_totals(frm);
    }
});

function calculate_row_fuel(frm, cdt, cdn) {
    let row = locals[cdt][cdn];

    if (flt(row.km) && flt(row.fuel_average)) {
        row.diesel_liters = flt(row.km) / flt(row.fuel_average);
        row.diesel_amount = flt(row.diesel_liters) * flt(row.diesel_price);
    } else {
        row.diesel_liters = 0;
        row.diesel_amount = 0;
    }

    frm.refresh_field('route_details');
    calculate_trip_totals(frm);
}

function calculate_trip_totals(frm) {
    let total_km = 0;
    let total_diesel_amount = 0;
    let total_trip_sum = 0;

    (frm.doc.route_details || []).forEach((row, index) => {
        // Re-sequence row numbers
        row.idx = index + 1;

        total_km += flt(row.km);
        total_diesel_amount += flt(row.diesel_amount);
        total_trip_sum += flt(row.trip_amount);
    });

    frm.refresh_field('route_details');

    frm.set_value('total_trip_km', total_km);
    frm.set_value('total_diesel_cost', total_diesel_amount);
    frm.set_value('total_trip_amount', total_trip_sum);

    // Total number of legs (rows)
    frm.set_value('legs', (frm.doc.route_details || []).length);
}