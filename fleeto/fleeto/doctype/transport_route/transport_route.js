frappe.ui.form.on('Transport Route', { // <-- Replace with your main DocType name
    km: function(frm) { frm.trigger('calculate'); },
    fuel_average: function(frm) { frm.trigger('calculate'); },
    diesel_price: function(frm) { frm.trigger('calculate'); },
    
    calculate: function(frm) {
        // Calculate Liters
        if (frm.doc.km && frm.doc.fuel_average && flt(frm.doc.fuel_average) > 0) {
            frm.set_value('diesel_liters', flt(frm.doc.km) / flt(frm.doc.fuel_average));
        } else {
            frm.set_value('diesel_liters', 0);
        }
        
        // Calculate Amount
        if (frm.doc.diesel_liters && frm.doc.diesel_price) {
            frm.set_value('diesel_amount', flt(frm.doc.diesel_liters) * flt(frm.doc.diesel_price));
        } else {
            frm.set_value('diesel_amount', 0);
        }
    }
});