frappe.ui.form.on("Release Order", {
	setup(frm) {
		frm.set_query("line", () => ({
			filters: { customer_group: "Shiping Line", disabled: 0 },
		}));
		frm.set_query("shipper", () => ({
			filters: { disabled: 0 },
		}));
		frm.set_query("destination", () => ({
			filters: { is_group: 0 },
		}));
	},

	refresh(frm) {
		setup_quantity_row_guards(frm);
		update_release_order_summary(frm);
		if (frm.doc.docstatus === 1) {
			frm.add_custom_button(__("Create OUT EIR"), () => {
				const values = {
					gate_pass_type: "OUT",
					release_order: frm.doc.name,
				};
				if (frm.doc.line) {
					values.customer = frm.doc.line;
				}
				if (frm.doc.destination) {
					values.yard = frm.doc.destination;
				}
				frappe.fleeto_new_eir_defaults = values;
				frappe.new_doc("EIR", values);
			});
		}
	},

	fta(frm) {
		update_release_order_summary(frm);
	},

	quantities_add(frm) {
		update_release_order_summary(frm);
	},

	quantities_remove(frm) {
		update_release_order_summary(frm);
	},

	quantities_before_delete_row(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row && cint(row.released_qty) > 0) {
			frappe.msgprint({
				title: __("Cannot delete"),
				indicator: "red",
				message: __(
					"Cannot delete {0} · {1}: {2} container(s) already released. Lower Booked to {2} instead.",
					[row.size || "?", row.equipment_type || "BOX", cint(row.released_qty)]
				),
			});
			frappe.validated = false;
			return false;
		}
	},

	quantities_on_form_rendered(frm) {
		setup_quantity_row_guards(frm);
		update_release_order_summary(frm);
	},
});

frappe.ui.form.on("Release Order Qty", {
	form_render(frm, cdt, cdn) {
		lock_released_quantity_row(frm, cdt, cdn);
	},
	booked_qty(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const released = cint(row.released_qty);
		if (released > 0 && cint(row.booked_qty) < released) {
			frappe.model.set_value(cdt, cdn, "booked_qty", released);
			frappe.show_alert({
				message: __("Booked cannot be less than released ({0})", [released]),
				indicator: "orange",
			});
		}
		update_release_order_summary(frm);
	},
	size(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (cint(row.released_qty) > 0) {
			lock_released_quantity_row(frm, cdt, cdn);
		}
		update_release_order_summary(frm);
	},
	equipment_type(frm, cdt, cdn) {
		update_release_order_summary(frm);
	},
});

function setup_quantity_row_guards(frm) {
	const grid = frm.fields_dict.quantities && frm.fields_dict.quantities.grid;
	if (!grid) {
		return;
	}
	(grid.grid_rows || []).forEach((grid_row) => {
		if (!grid_row || !grid_row.doc) {
			return;
		}
		lock_released_quantity_row(frm, grid_row.doc.doctype, grid_row.doc.name, grid_row);
	});

	if (grid.__fleeto_delete_guard) {
		return;
	}
	grid.__fleeto_delete_guard = true;
	const original_delete_rows = grid.delete_rows.bind(grid);
	grid.delete_rows = function () {
		const blocked = (this.get_selected_children() || []).filter(
			(row) => cint(row.released_qty) > 0
		);
		if (blocked.length) {
			const sample = blocked[0];
			frappe.msgprint({
				title: __("Cannot delete"),
				indicator: "red",
				message: __(
					"Cannot delete {0} · {1}: {2} container(s) already released. Lower Booked to match released instead.",
					[sample.size || "?", sample.equipment_type || "BOX", cint(sample.released_qty)]
				),
			});
			return;
		}
		return original_delete_rows();
	};
}

function lock_released_quantity_row(frm, cdt, cdn, grid_row) {
	const row = locals[cdt][cdn];
	if (!row) {
		return;
	}
	const locked = cint(row.released_qty) > 0;
	grid_row =
		grid_row ||
		(frm.fields_dict.quantities &&
			frm.fields_dict.quantities.grid &&
			frm.fields_dict.quantities.grid.grid_rows_by_docname &&
			frm.fields_dict.quantities.grid.grid_rows_by_docname[cdn]);
	if (!grid_row) {
		return;
	}
	if (grid_row.toggle_editable) {
		grid_row.toggle_editable("size", !locked);
		grid_row.toggle_editable("equipment_type", !locked);
	}
	if (grid_row.wrapper) {
		const $del = grid_row.wrapper.find(".grid-delete-row");
		if (locked) {
			$del.hide();
		} else {
			$del.show();
		}
	}
	if (!grid_row.__fleeto_remove_guard && typeof grid_row.remove === "function") {
		grid_row.__fleeto_remove_guard = true;
		const original_remove = grid_row.remove.bind(grid_row);
		grid_row.remove = function () {
			if (cint(this.doc && this.doc.released_qty) > 0) {
				frappe.msgprint({
					title: __("Cannot delete"),
					indicator: "red",
					message: __(
						"Cannot delete {0} · {1}: {2} container(s) already released. Lower Booked to {2} instead.",
						[
							this.doc.size || "?",
							this.doc.equipment_type || "BOX",
							cint(this.doc.released_qty),
						]
					),
				});
				return;
			}
			return original_remove();
		};
	}
}

function get_release_order_counts(frm) {
	let booked = 0;
	let released = 0;
	const by_size = {};
	(frm.doc.quantities || []).forEach((row) => {
		const size = (row.size || "").trim() || "?";
		const row_booked = cint(row.booked_qty);
		const row_released = cint(row.released_qty);
		booked += row_booked;
		released += row_released;
		row.balance_qty = Math.max(0, row_booked - row_released);
		if (!by_size[size]) {
			by_size[size] = { booked: 0, released: 0 };
		}
		by_size[size].booked += row_booked;
		by_size[size].released += row_released;
	});
	const balance_by_size = Object.keys(by_size)
		.sort()
		.map((size) => ({
			size,
			booked: by_size[size].booked,
			released: by_size[size].released,
			balance: Math.max(0, by_size[size].booked - by_size[size].released),
		}));
	return {
		booked,
		released,
		balance: Math.max(0, booked - released),
		balance_by_size,
	};
}

function get_days_left(fta) {
	if (!fta) {
		return null;
	}
	const fta_day = moment(fta).startOf("day");
	const today = moment().startOf("day");
	return fta_day.diff(today, "days");
}

function update_release_order_summary(frm) {
	const { booked, released, balance, balance_by_size } = get_release_order_counts(frm);
	frm.doc.booked_count = booked;
	frm.doc.released_count = released;
	frm.doc.balance_count = balance;

	(frm.fields_dict.quantities?.grid?.grid_rows || []).forEach((grid_row) => {
		if (grid_row.doc) {
			grid_row.doc.balance_qty = Math.max(
				0,
				cint(grid_row.doc.booked_qty) - cint(grid_row.doc.released_qty)
			);
			if (grid_row.refresh_field) {
				grid_row.refresh_field("balance_qty");
			}
		}
	});

	const days_left = get_days_left(frm.doc.fta);
	let days_label = __("No F.T.A.");
	let days_color = "gray";
	if (days_left !== null) {
		if (days_left < 0) {
			days_label = __("Overdue by {0} day(s)", [Math.abs(days_left)]);
			days_color = "red";
		} else if (days_left === 0) {
			days_label = __("Due today");
			days_color = "orange";
		} else {
			days_label = __("{0} day(s) left", [days_left]);
			days_color = days_left <= 2 ? "orange" : "blue";
		}
	}

	frm.dashboard.clear_headline();
	if (frm.dashboard.stats_area_row) {
		frm.dashboard.stats_area_row.empty();
	}
	frm.dashboard.add_indicator(__("Booked: {0}", [booked]), "blue");
	frm.dashboard.add_indicator(__("Released: {0}", [released]), "green");
	if (balance_by_size.length) {
		balance_by_size.forEach((row) => {
			frm.dashboard.add_indicator(
				__("{0}: {1}", [row.size, row.balance]),
				row.balance > 0 ? "orange" : "green"
			);
		});
	} else {
		frm.dashboard.add_indicator(__("Balance: {0}", [0]), "green");
	}
	frm.dashboard.add_indicator(days_label, days_color);
}
