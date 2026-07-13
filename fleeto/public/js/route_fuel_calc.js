frappe.provide("fleeto.route_fuel_calc");

fleeto.route_fuel_calc.calculate_row = function (row, diesel_precision = 2) {
	if (flt(row.km) && flt(row.fuel_average)) {
		row.diesel_liters = flt(row.km) / flt(row.fuel_average);
		row.diesel_amount = flt(flt(row.diesel_liters) * flt(row.diesel_price), diesel_precision);
	} else {
		row.diesel_liters = 0;
		row.diesel_amount = 0;
	}
	return row;
};
