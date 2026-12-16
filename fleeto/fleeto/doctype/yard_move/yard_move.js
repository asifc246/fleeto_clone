frappe.ui.form.on("Yard Move", {
	setup(frm) {
		frm.set_query("yard", () => ({
			filters: { is_group: 0 },
		}));
		frm.set_query("to_yard_block", () => {
			const yard = (frm.doc.yard || "").trim();
			if (!yard) {
				return { filters: { name: ["=", ""] } };
			}
			return { filters: { yard } };
		});
	},

	refresh(frm) {
		const locked = cint(frm.doc.docstatus) > 0;
		[
			"from_yard_block",
			"from_yard_row",
			"from_yard_bay",
			"from_yard_tier",
			"from_yard_location",
			"to_yard_location",
			"open_in_eir",
			"container_type",
			"customer",
		].forEach((fieldname) => {
			if (frm.fields_dict[fieldname]) {
				frm.set_df_property(fieldname, "read_only", 1);
			}
		});
		if (frm.fields_dict.select_block) {
			frm.toggle_display("select_block", !locked);
		}
		if (!frm.is_new() || frm.doc.open_in_eir) {
			return;
		}
		if (frm.doc.container_number && frm.doc.yard) {
			fetch_open_in(frm);
		}
	},

	yard(frm) {
		clear_from_and_open_in(frm).then(() => {
			frm.set_value("to_yard_block", "");
			frm.set_value("to_yard_row", 0);
			frm.set_value("to_yard_bay", 0);
			frm.set_value("to_yard_tier", 0);
			frm.set_value("to_yard_location", "");
			if (frm.doc.container_number && frm.doc.yard) {
				fetch_open_in(frm);
			}
		});
	},

	container_number(frm) {
		clear_from_and_open_in(frm).then(() => {
			if (frm.doc.container_number && frm.doc.yard) {
				fetch_open_in(frm);
			}
		});
	},

	select_block(frm) {
		open_destination_dialog(frm);
	},

});

function open_destination_dialog(frm) {
	if (cint(frm.doc.docstatus) > 0) {
		return;
	}
	if (!(frm.doc.yard || "").trim()) {
		frappe.show_alert({
			message: __("Set the yard first."),
			indicator: "orange",
		});
		return;
	}
	if (!frappe.fleeto || !frappe.fleeto.open_yard_slot_dialog) {
		return;
	}
	frappe.fleeto.open_yard_slot_dialog({
		yard: frm.doc.yard,
		yard_block: frm.doc.to_yard_block || frm.doc.from_yard_block,
		yard_row: frm.doc.to_yard_row || frm.doc.from_yard_row,
		yard_bay: frm.doc.to_yard_bay || frm.doc.from_yard_bay,
		yard_tier: frm.doc.to_yard_tier || frm.doc.from_yard_tier,
		container_type: frm.doc.container_type,
		customer: frm.doc.customer,
		eir: frm.doc.open_in_eir,
		host: frm,
		on_apply(slot) {
			const location = frappe.fleeto.format_yard_slot(
				slot.block_code,
				slot.yard_row,
				slot.yard_bay,
				slot.yard_tier,
				slot.row_count,
				slot.bay_count
			);
			return frm
				.set_value("to_yard_block", slot.yard_block)
				.then(() => frm.set_value("to_yard_row", slot.yard_row))
				.then(() => frm.set_value("to_yard_bay", slot.yard_bay))
				.then(() => frm.set_value("to_yard_tier", slot.yard_tier))
				.then(() => frm.set_value("to_yard_location", location));
		},
	});
}

function clear_from_and_open_in(frm) {
	if (cint(frm.doc.docstatus) > 0) {
		return Promise.resolve();
	}
	return Promise.resolve()
		.then(() => frm.set_value("open_in_eir", ""))
		.then(() => frm.set_value("container_type", ""))
		.then(() => frm.set_value("customer", ""))
		.then(() => frm.set_value("from_yard_block", ""))
		.then(() => frm.set_value("from_yard_row", 0))
		.then(() => frm.set_value("from_yard_bay", 0))
		.then(() => frm.set_value("from_yard_tier", 0))
		.then(() => frm.set_value("from_yard_location", ""));
}

function fetch_open_in(frm) {
	if (cint(frm.doc.docstatus) > 0) {
		return;
	}
	frappe.call({
		method: "fleeto.fleeto.doctype.yard_move.yard_move.get_open_in_for_move",
		args: {
			container: frm.doc.container_number,
			yard: frm.doc.yard,
		},
		callback(r) {
			const row = r.message;
			if (!row) {
				frappe.show_alert({
					message: __("Container is not in this yard."),
					indicator: "orange",
				});
				return;
			}
			frm.set_value("open_in_eir", row.name);
			frm.set_value("container_type", row.container_type || "");
			frm.set_value("customer", row.customer || "");
			frm.set_value("from_yard_block", row.yard_block || "");
			frm.set_value("from_yard_row", cint(row.yard_row) || 0);
			frm.set_value("from_yard_bay", cint(row.yard_bay) || 0);
			frm.set_value("from_yard_tier", cint(row.yard_tier) || 0);
			frm.set_value("from_yard_location", row.yard_location || "");
		},
	});
}
