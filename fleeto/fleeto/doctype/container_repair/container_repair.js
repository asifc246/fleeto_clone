frappe.ui.form.on("Container Repair", {
	refresh(frm) {
		if (frm.doc.eir) {
			frm.add_custom_button(__("Open EIR"), () => {
				frappe.set_route("Form", "EIR", frm.doc.eir);
			});
		}
	},

	ordinary_hours_rate(frm) {
		recalc_from_items(frm);
	},

	part_cost(frm) {
		recalc_totals(frm);
	},

	held_from(frm) {
		recalc_days_held(frm);
	},

	repair_date(frm) {
		recalc_days_held(frm);
	},
});

function recalc_days_held(frm) {
	const start = frm.doc.held_from;
	if (!start) {
		frm.set_value("days_held", 0);
		return;
	}
	const end = frm.doc.repair_date || frappe.datetime.get_today();
	const days = frappe.datetime.get_diff(end, start);
	frm.set_value("days_held", days < 0 ? 0 : days);
}

frappe.ui.form.on("Container Repair Item", {
	hours(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!flt(row.labour_cost) && flt(row.hours) && flt(frm.doc.ordinary_hours_rate)) {
			frappe.model.set_value(
				cdt,
				cdn,
				"labour_cost",
				flt(row.hours) * flt(frm.doc.ordinary_hours_rate)
			);
		}
		recalc_from_items(frm);
	},
	labour_cost(frm) {
		recalc_from_items(frm);
	},
	material_cost(frm) {
		recalc_from_items(frm);
	},
	items_remove(frm) {
		recalc_from_items(frm);
	},
});

function recalc_from_items(frm) {
	let hours = 0;
	let labour = 0;
	let material = 0;
	(frm.doc.items || []).forEach((row) => {
		hours += flt(row.hours);
		labour += flt(row.labour_cost);
		material += flt(row.material_cost);
	});
	frm.set_value("ordinary_hours", hours);
	frm.set_value("labour_cost", labour);
	frm.set_value("material_cost", material);
	recalc_totals(frm);
}

function recalc_totals(frm) {
	frm.set_value(
		"total_cost",
		flt(frm.doc.labour_cost) + flt(frm.doc.material_cost) + flt(frm.doc.part_cost)
	);
}
