frappe.provide("fleeto.way_bill");

const WAY_BILL_STATUS_COLORS = {
	Create: "blue",
	Leave: "orange",
	Loading: "yellow",
	Arrive: "purple",
	Delivered: "green",
	Canceled: "red",
	Cancel: "red",
};

// Matches fleeto.api.project_waybill.validate_way_bill_status_transition defaults.
fleeto.way_bill.get_default_status = function (doc) {
	if (doc.docstatus === 2) {
		return "Canceled";
	}
	return "Create";
};

fleeto.way_bill.get_status_indicator = function (doc) {
	if (!doc || doc.__islocal) {
		return null;
	}

	let status = (doc.status || "").trim();
	if (!status) {
		status = fleeto.way_bill.get_default_status(doc);
	}
	if (status === "Cancel") {
		status = "Canceled";
	}

	return [__(status), WAY_BILL_STATUS_COLORS[status] || "gray", "status,=," + status];
};

fleeto.way_bill.set_form_indicator = function (frm) {
	if (!frm?.doc || frm.is_new()) {
		return;
	}
	const indicator = fleeto.way_bill.get_status_indicator(frm.doc);
	if (indicator) {
		frm.page.set_indicator(indicator[0], indicator[1]);
	}
};

frappe.listview_settings["Project Waybill"] = {
	has_indicator_for_draft: true,
	has_indicator_for_cancelled: true,
	add_fields: ["status"],
	get_indicator(doc) {
		return fleeto.way_bill.get_status_indicator(doc);
	},
	onload(listview) {
		listview.page.add_field({
			fieldtype: "Data",
			label: __("Container No"),
			fieldname: "container_number",
			doctype: "Waybill Container",
			condition: "like",
			onchange() {
				listview.start = 0;
				listview.refresh();
			},
		});
	},
};
