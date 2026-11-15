frappe.ui.form.on("Container Repair", {
	refresh(frm) {
		apply_repair_compact_layout(frm);
		toggle_repair_ref_fields(frm);
		if (frm.doc.eir) {
			frm.add_custom_button(__("Open EIR"), () => {
				frappe.set_route("Form", "EIR", frm.doc.eir);
			});
		}
		if (frm.doc.stock_entry_ref) {
			frm.add_custom_button(__("Open Stock Entry"), () => {
				frappe.set_route("Form", "Stock Entry", frm.doc.stock_entry_ref);
			});
		}
		if (frm.fields_dict.parts) {
			frm.set_query("item_code", "parts", () => ({
				filters: { is_stock_item: 1, disabled: 0 },
			}));
		}
		setup_damage_add_button(frm);
	},

	onload(frm) {
		apply_repair_compact_layout(frm);
		ensure_parts_warehouse(frm);
	},

	yard(frm) {
		ensure_parts_warehouse(frm, true);
	},

	parts_warehouse(frm) {
		if (cint(frm.doc.docstatus) > 0) return;
		(frm.doc.parts || []).forEach((row) => {
			if (!row.source_warehouse) {
				frappe.model.set_value(
					row.doctype,
					row.name,
					"source_warehouse",
					frm.doc.parts_warehouse
				);
			}
		});
	},

	ordinary_hours_rate(frm) {
		recalc_from_items(frm);
	},

	held_from(frm) {
		recalc_days_held(frm);
	},

	repair_date(frm) {
		recalc_days_held(frm);
	},
});

function apply_repair_compact_layout(frm) {
	frappe.dom.set_style(
		`
		[data-doctype="Container Repair"] .form-layout .form-column .frappe-control {
			margin-bottom: 4px;
		}
		[data-doctype="Container Repair"] .form-layout .form-section {
			margin: 0;
			padding-top: 4px;
			padding-bottom: 4px;
		}
		[data-doctype="Container Repair"] .form-layout .section-body {
			padding-top: 2px;
		}
		[data-doctype="Container Repair"] .form-dashboard {
			display: none;
		}
	`,
		"fleeto-container-repair-compact"
	);
}

function toggle_repair_ref_fields(frm) {
	if (frm.fields_dict.stock_entry_ref) {
		frm.set_df_property(
			"stock_entry_ref",
			"hidden",
			(frm.doc.stock_entry_ref || "").trim() ? 0 : 1
		);
	}
	if (frm.fields_dict.eir) {
		frm.set_df_property("eir", "hidden", (frm.doc.eir || "").trim() ? 0 : 1);
	}
}

function ensure_parts_warehouse(frm, only_if_empty) {
	if (cint(frm.doc.docstatus) > 0) return;
	if (only_if_empty === undefined) only_if_empty = true;
	if (only_if_empty && frm.doc.parts_warehouse) return;
	frappe.call({
		method: "fleeto.fleeto.doctype.container_repair.container_repair.get_default_parts_warehouse",
		callback(r) {
			if (cint(frm.doc.docstatus) > 0 || frm.doc.parts_warehouse) return;
			const workshop = r.message;
			if (workshop) {
				frm.set_value("parts_warehouse", workshop);
			} else if (frm.doc.yard) {
				frm.set_value("parts_warehouse", frm.doc.yard);
			}
		},
	});
}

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

function setup_damage_add_button(frm) {
	frm.remove_custom_button(__("Add Damage"));
	if (cint(frm.doc.docstatus) > 0) {
		return;
	}
	if (!frm.fields_dict.items) {
		return;
	}
	frm.set_df_property("items", "cannot_add_rows", 1);
	frm.add_custom_button(__("Add Damage"), () => {
		open_repair_damage_dialog(frm);
	});
}

function open_repair_damage_dialog(frm) {
	if (!(window.fleeto && fleeto.damage && fleeto.damage.open_selection_dialog)) {
		frappe.msgprint(__("Damage dialog is not loaded. Hard-refresh and try again."));
		return;
	}
	fleeto.damage.open_selection_dialog({
		title: __("Add Damage"),
		done_label: __("Done"),
		get_existing: () => frm.doc.items || [],
		on_add: (payload) => {
			frm.add_child("items", {
				location: payload.location,
				damage_type: payload.damage_type,
				photo: payload.photo,
				notes: payload.notes,
			});
			frm.refresh_field("items");
			recalc_from_items(frm);
		},
		on_done: () => {
			if (frm.is_new() || !frm.is_dirty()) {
				return;
			}
			frm.save();
		},
	});
}

frappe.ui.form.on("Container Repair Part", {
	parts_add(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.source_warehouse && frm.doc.parts_warehouse) {
			frappe.model.set_value(cdt, cdn, "source_warehouse", frm.doc.parts_warehouse);
		}
		if (!flt(row.qty)) {
			frappe.model.set_value(cdt, cdn, "qty", 1);
		}
	},
	item_code(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.item_code) {
			frappe.model.set_value(cdt, cdn, "rate", 0);
			frappe.model.set_value(cdt, cdn, "amount", 0);
			recalc_from_items(frm);
			return;
		}
		if (!row.source_warehouse && frm.doc.parts_warehouse) {
			frappe.model.set_value(cdt, cdn, "source_warehouse", frm.doc.parts_warehouse);
		}
		fetch_part_rate(frm, cdt, cdn, true);
	},
	qty(frm, cdt, cdn) {
		update_part_amount(cdt, cdn);
		recalc_from_items(frm);
	},
	rate(frm, cdt, cdn) {
		update_part_amount(cdt, cdn);
		recalc_from_items(frm);
	},
	source_warehouse(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row.item_code && !flt(row.rate)) {
			fetch_part_rate(frm, cdt, cdn, false);
		}
	},
	parts_remove(frm) {
		recalc_from_items(frm);
	},
});

function update_part_amount(cdt, cdn) {
	const row = locals[cdt][cdn];
	frappe.model.set_value(cdt, cdn, "amount", flt(row.qty) * flt(row.rate));
}

function fetch_part_rate(frm, cdt, cdn, force) {
	const row = locals[cdt][cdn];
	if (!row.item_code) return;
	frappe.call({
		method: "fleeto.fleeto.doctype.container_repair.container_repair.get_repair_part_rate",
		args: {
			item_code: row.item_code,
			warehouse: row.source_warehouse || frm.doc.parts_warehouse,
			currency: frm.doc.currency,
		},
		callback(r) {
			if (!r.message) return;
			const data = r.message;
			if (data.uom) {
				frappe.model.set_value(cdt, cdn, "uom", data.uom);
			}
			if (data.item_name) {
				frappe.model.set_value(cdt, cdn, "item_name", data.item_name);
			}
			if (force || !flt(row.rate)) {
				frappe.model.set_value(cdt, cdn, "rate", flt(data.rate));
			}
			update_part_amount(cdt, cdn);
			recalc_from_items(frm);
		},
	});
}

function recalc_from_items(frm) {
	let hours = 0;
	let labour = 0;
	let material = 0;
	let part_cost = 0;
	(frm.doc.items || []).forEach((row) => {
		hours += flt(row.hours);
		labour += flt(row.labour_cost);
		material += flt(row.material_cost);
	});
	(frm.doc.parts || []).forEach((row) => {
		row.amount = flt(row.qty) * flt(row.rate);
		part_cost += flt(row.amount);
	});
	frm.set_value("ordinary_hours", hours);
	frm.set_value("labour_cost", labour);
	frm.set_value("material_cost", material);
	frm.set_value("part_cost", part_cost);
	frm.set_value("total_cost", labour + material + part_cost);
}
