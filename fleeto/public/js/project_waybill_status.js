frappe.provide("fleeto.way_bill");

const WAY_BILL_STATUS_COLORS = {
	Create: "blue",
	Leave: "orange",
	Loading: "yellow",
	Arrive: "purple",
	Delivered: "green",
	Open: "blue",
	Closed: "green",
	Canceled: "red",
	Cancel: "red",
};

fleeto.way_bill.get_default_status = function (doc) {
	if (doc.docstatus === 2) {
		return "Canceled";
	}
	if (
		(doc.waybill_type || "").trim() === "Chargeable" &&
		(doc._fleeto_transportation_system || "").trim() === "Monthly Basic"
	) {
		return "Open";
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
	add_fields: ["status"],
	get_indicator(doc) {
		return fleeto.way_bill.get_status_indicator(doc);
	},
	onload(listview) {
		let $filter_area = listview.page.wrapper.find(".standard-filter-section");
		if (!$filter_area.length) {
			$filter_area = listview.page.page_form;
		}

		const $wrapper = $(`
			<div class="frappe-control" style="width: 140px; display: inline-block; margin-right: 8px; vertical-align: top;">
				<input type="text" class="input-with-feedback form-control" placeholder="Container No.">
			</div>
		`);
		$filter_area.append($wrapper);

		const $input = $wrapper.find("input");
		let timeout;

		$input.on("input", function () {
			clearTimeout(timeout);
			const value = $input.val();
			timeout = setTimeout(() => {
				listview.filter_area.remove("container_number");
				if (value) {
					listview.filter_area.add([
						["Waybill Container", "container_number", "like", "%" + value + "%"],
					]);
				}
			}, 600);
		});
	},
};
