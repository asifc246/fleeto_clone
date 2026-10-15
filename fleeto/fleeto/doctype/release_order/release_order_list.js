frappe.listview_settings["Release Order"] = {
	add_fields: ["booked_count", "released_count", "balance_count", "line"],
	get_indicator(doc) {
		const balance = cint(doc.balance_count);
		if (cint(doc.docstatus) === 2) {
			return [__("Cancelled"), "red", "docstatus,=,2"];
		}
		if (cint(doc.docstatus) === 0) {
			return [__("Draft"), "orange", "docstatus,=,0"];
		}
		if (balance <= 0) {
			return [__("Fully Released"), "green", "balance_count,=,0"];
		}
		return [__("Open"), "blue", "balance_count,>,0"];
	},
};
