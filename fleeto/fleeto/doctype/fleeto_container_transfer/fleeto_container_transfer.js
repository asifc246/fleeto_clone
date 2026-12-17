const CT_PATH = "fleeto.fleeto.doctype.fleeto_container_transfer.fleeto_container_transfer";
const S2R = "Sender to Receiver";
const R2S = "Receiver to Sender";

frappe.ui.form.on("Fleeto Container Transfer", {
	setup(frm) {
		// the other booking is left out; its project / operation type also filter the list when
		// Fleeto Settings does not allow a different one
		const q = (other) => () => ({
			query: `${CT_PATH}.booking_link_query`,
			filters: { other_booking: frm.doc[other] || "" },
		});
		frm.set_query("from_booking", q("to_booking"));
		frm.set_query("to_booking", q("from_booking"));
	},

	onload(frm) {
		frm.ct_options_promise = null; // reload the settings each time the form is loaded
		if (!frm.is_new()) return;
		get_options(frm).then((o) => {
			frm.ct_options = o;
			if (!o.move && !o.swap) {
				frappe.msgprint(__("Container Transfer is disabled in Fleeto Settings."));
				frm.disable_save();
				return;
			}
			const opts = [];
			if (o.move) opts.push("Move");
			if (o.swap) opts.push("Swap");
			frm.set_df_property("transfer_type", "options", opts.join("\n"));
			if (!opts.includes(frm.doc.transfer_type)) frm.set_value("transfer_type", opts[0]);
		});
	},

	refresh(frm) {
		// submitted or cancelled: show the booking, container and waybill details instead of the impact
		if (frm.doc.docstatus !== 0) {
			render_details(frm);
			return;
		}
		frm.set_df_property("section_break_impact", "label", __("Impact before submit"));

		frm.add_custom_button(__("Add Sender Containers"), () => pick_containers(frm, "from_booking", S2R));
		if (frm.doc.transfer_type === "Swap") {
			frm.add_custom_button(__("Add Receiver Containers"), () => pick_containers(frm, "to_booking", R2S));
		}
		frm.add_custom_button(__("Refresh Impact"), () => render_impact(frm));

		// route selection is offered when different routes are allowed, or route change in a transfer
		get_options(frm).then((o) => {
			const swap = frm.doc.transfer_type === "Swap";
			frm.remove_custom_button(__("Select Routes"));
			frm.remove_custom_button(__("Fill Waybills"), __("Vehicle Change"));
			frm.remove_custom_button(__("Swap Vehicles in Pairs"), __("Vehicle Change"));
			if (o.diff_routes || o.route_swap) {
				frm.add_custom_button(__("Select Routes"), () => open_route_dialog(frm));
			}
			if (o.vehicle_swap) {
				frm.add_custom_button(__("Fill Waybills"), () => fill_vehicle_rows(frm, 0), __("Vehicle Change"));
				if (swap) {
					frm.add_custom_button(__("Swap Vehicles in Pairs"), () => fill_vehicle_rows(frm, 1), __("Vehicle Change"));
				}
			}
			frm.toggle_display("section_break_vehicles", !!o.vehicle_swap);
		});
		// rows are created by the Select Routes dialog only; they can still be deleted
		frm.set_df_property("route_mapping", "cannot_add_rows", 1);

		render_impact(frm);
	},

	transfer_type(frm) {
		frm.refresh();
	},
	from_booking(frm) {
		load_summary(frm, "from");
	},
	to_booking(frm) {
		load_summary(frm, "to");
	},
});

frappe.ui.form.on("Fleeto Container Transfer Item", {
	containers_remove(frm) {
		render_impact(frm);
	},
});

frappe.ui.form.on("Fleeto Container Transfer Route", {
	route_mapping_remove(frm) {
		render_impact(frm);
	},
});

frappe.ui.form.on("Fleeto Container Transfer Vehicle", {
	new_vehicle(frm) {
		render_impact(frm);
	},
	new_driver(frm) {
		render_impact(frm);
	},
	vehicle_changes_remove(frm) {
		render_impact(frm);
	},
});

// Vehicle Changes: list the transfer's waybills (optionally with paired vehicles swapped)
function fill_vehicle_rows(frm, swap_pairs) {
	if (!frm.doc.from_booking || !frm.doc.to_booking || !(frm.doc.containers || []).some((r) => r.container_number)) {
		frappe.msgprint(__("Select both bookings and add containers first."));
		return;
	}
	frm.call({
		method: "get_vehicle_rows",
		doc: frm.doc,
		args: { swap_pairs },
		freeze: true,
		callback(r) {
			const data = r.message || {};
			if (!data.enabled) {
				frappe.msgprint(__("Enable 'Allow Vehicle Change (Move and Swap)' in Fleeto Settings."));
				return;
			}
			if (!(data.rows || []).length) {
				frappe.msgprint(__("The moved containers have no waybills with an own vehicle."));
				return;
			}
			// keep values typed by hand unless pairs are being swapped
			const typed = {};
			(frm.doc.vehicle_changes || []).forEach((v) => (typed[v.waybill] = v));
			frm.clear_table("vehicle_changes");
			data.rows.forEach((d) => {
				const row = frm.add_child("vehicle_changes");
				Object.assign(row, d);
				const old = typed[d.waybill];
				if (!swap_pairs && old) {
					row.new_vehicle = old.new_vehicle;
					row.new_driver = old.new_driver;
				}
			});
			frm.refresh_field("vehicle_changes");
			frm.dirty();
			if (data.skipped) {
				frappe.show_alert({
					message: __("{0} pair(s) skipped: each pair needs exactly one waybill on each side.", [data.skipped]),
					indicator: "orange",
				});
			}
			render_impact(frm);
		},
	});
}

function get_options(frm) {
	if (!frm.ct_options_promise) {
		frm.ct_options_promise = new Promise((resolve) => {
			frappe.call({
				method: `${CT_PATH}.get_transfer_options`,
				callback(r) {
					resolve(r.message || {});
				},
			});
		});
	}
	return frm.ct_options_promise;
}

function load_summary(frm, side) {
	const booking = frm.doc[`${side}_booking`];
	if (!booking) return;
	frappe.call({
		method: `${CT_PATH}.get_booking_summary`,
		args: { booking },
		callback(r) {
			const s = r.message || {};
			frm.set_value(`${side}_booked`, s.booked);
			frm.set_value(`${side}_present`, s.present);
			if (side === "to") frm.set_value("to_free_slots", s.free);
		},
	});
}

// Mandatory child tables start with one empty row on a new form. Drop empty rows before adding,
// otherwise the picked containers end up with an extra blank row beside them.
function remove_blank_rows(frm) {
	const rows = (frm.doc.containers || []).filter((r) => r.container_number);
	rows.forEach((r, i) => (r.idx = i + 1));
	frm.doc.containers = rows;
}

function pick_containers(frm, booking_field, direction) {
	const booking = frm.doc[booking_field];
	if (!booking) {
		frappe.msgprint(__("Select the booking first."));
		return;
	}
	frappe.call({
		method: `${CT_PATH}.get_booking_summary`,
		args: { booking },
		callback(r) {
			const summary = r.message || {};
			const existing = new Set((frm.doc.containers || []).map((d) => d.container_number).filter(Boolean));
			const list = (summary.containers || []).filter((c) => !existing.has(c.container_number));
			if (!list.length) {
				frappe.msgprint(__("No more containers to add on {0}.", [booking]));
				return;
			}
			// full_empty comes from the booking's custom_operation_type (the booking the containers leave)
			open_picker(frm, booking, direction, list, summary.full_empty || "");
		},
	});
}

function open_picker(frm, booking, direction, list, full_empty) {
	const selected = new Set();
	let busy = false;
	let visible = list;

	const d = new frappe.ui.Dialog({
		title: __("Select containers from {0}", [booking]),
		size: "large",
		fields: [
			{
				fieldname: "search",
				fieldtype: "Data",
				label: __("Search"),
				placeholder: __("Container number or type"),
			},
			{ fieldname: "tools", fieldtype: "HTML" },
			{ fieldname: "list_html", fieldtype: "HTML" },
		],
		primary_action_label: __("Add"),
		primary_action() {
			if (busy) return;
			if (!selected.size) {
				frappe.msgprint(__("Select at least one container."));
				return;
			}
			busy = true;
			d.get_primary_btn().prop("disabled", true);

			remove_blank_rows(frm);
			list.forEach((c) => {
				if (!selected.has(c.container_number)) return;
				const row = frm.add_child("containers");
				row.direction = direction;
				row.container_number = c.container_number;
				row.container_type = c.container_type;
				if (full_empty) row.full_empty = full_empty;
			});
			frm.refresh_field("containers");
			frm.dirty();
			d.hide();
			render_impact(frm);
		},
	});

	const $tools = $(d.fields_dict.tools.wrapper);
	const $list = $(d.fields_dict.list_html.wrapper);

	$tools.html(`
		<div class="flex" style="gap:8px; align-items:center; margin-bottom:8px; flex-wrap:wrap;">
			<button type="button" class="btn btn-xs btn-default ct-select-all">${__("Select all shown")}</button>
			<button type="button" class="btn btn-xs btn-default ct-clear">${__("Clear")}</button>
			<span class="text-muted ct-count"></span>
		</div>
	`);

	function update_count() {
		$tools
			.find(".ct-count")
			.text(__("{0} selected, showing {1} of {2}", [selected.size, visible.length, list.length]));
	}

	function render_list() {
		if (!visible.length) {
			$list.html(`<p class="text-muted">${__("No containers match your search.")}</p>`);
			update_count();
			return;
		}
		const rows = visible
			.map((c, i) => {
				const checked = selected.has(c.container_number) ? "checked" : "";
				return `
					<label class="ct-row" style="display:flex; align-items:center; gap:8px; padding:6px 8px; margin:0; border-bottom:1px solid var(--border-color); cursor:pointer;">
						<input type="checkbox" class="ct-check" data-i="${i}" ${checked}>
						<span style="flex:1;">${frappe.utils.escape_html(c.container_number)}</span>
						<span class="text-muted">${frappe.utils.escape_html(c.container_type || "-")}</span>
					</label>`;
			})
			.join("");
		$list.html(`<div class="ct-scroll" style="max-height:350px; overflow-y:auto; border:1px solid var(--border-color); border-radius:6px;">${rows}</div>`);
		update_count();
	}

	function apply_filter() {
		const term = (d.get_value("search") || "").trim().toLowerCase();
		visible = term
			? list.filter(
					(c) =>
						(c.container_number || "").toLowerCase().includes(term) ||
						(c.container_type || "").toLowerCase().includes(term)
			  )
			: list;
		render_list();
	}

	// checkbox clicks (one handler on the list, so re-rendering never stacks handlers)
	$list.on("change", ".ct-check", function () {
		const c = visible[cint_attr(this, "i")];
		if (!c) return;
		if (this.checked) selected.add(c.container_number);
		else selected.delete(c.container_number);
		update_count();
	});

	$tools.on("click", ".ct-select-all", () => {
		visible.forEach((c) => selected.add(c.container_number));
		render_list();
	});
	$tools.on("click", ".ct-clear", () => {
		selected.clear();
		render_list();
	});

	// live search while typing
	$(d.fields_dict.search.input).on("input", apply_filter);

	d.show();
	render_list();
	setTimeout(() => d.fields_dict.search.input && d.fields_dict.search.input.focus(), 300);
}

function cint_attr(el, name) {
	return parseInt($(el).attr(`data-${name}`), 10);
}

// ---------------------------------------------------------------------------
// Select Routes: pick a route from the receiver Sales Order for each waybill route that is not on it
// ---------------------------------------------------------------------------
function open_route_dialog(frm) {
	if (!frm.doc.from_booking || !frm.doc.to_booking || !(frm.doc.containers || []).some((r) => r.container_number)) {
		frappe.msgprint(__("Select both bookings and add containers first."));
		return;
	}
	frm.call({
		method: "get_route_mapping_data",
		doc: frm.doc,
		freeze: true,
		callback(r) {
			const data = r.message || {};
			if (!data.enabled) {
				frappe.msgprint(
					__("Enable 'Allow Transfer Between Different Routes' or 'Allow Route Change (Move and Swap)' in Fleeto Settings.")
				);
				return;
			}
			const items = data.items || [];
			if (!items.length) {
				frappe.msgprint(
					data.route_swap
						? __("The moved containers have no waybill routes to change.")
						: __("All waybill routes are already on the receiver booking.")
				);
				return;
			}
			show_route_dialog(frm, items, data.routes || {});
		},
	});
}

function show_route_dialog(frm, items, routes) {
	// numbered labels keep every option unique even when a booking has two identical route rows
	const options = {}; // booking -> [{ name, label, text }]
	Object.keys(routes).forEach((b) => {
		options[b] = (routes[b] || []).map((x, i) => ({ name: x.name, label: `${i + 1}. ${x.label}`, text: x.label }));
	});
	const select_options = (b) => "\n" + (options[b] || []).map((o) => o.label).join("\n");
	const label_of = (b, row_name) => {
		const o = (options[b] || []).find((x) => x.name === row_name);
		return o ? o.label : "";
	};

	const destinations = [...new Set(items.map((i) => i.dst))];
	const fields = [
		{
			fieldname: "note",
			fieldtype: "HTML",
			options: `<p class="text-muted">${__("Pick the receiver booking route for each waybill route. Leave a row blank to keep its current route.")}</p><p class="text-muted">${__(
				"Diesel cost and trip money always stay the same."
			)}</p>`,
		},
	];

	if (destinations.length === 1) {
		fields.push({
			fieldname: "apply_all",
			fieldtype: "Select",
			label: __("Use for all"),
			options: select_options(destinations[0]),
			change() {
				const v = this.get_value();
				if (!v) return;
				items.forEach((_it, i) => d.set_value(`m${i}`, v));
			},
		});
	}

	items.forEach((it, i) => {
		fields.push({
			fieldname: `m${i}`,
			fieldtype: "Select",
			label: `${it.waybill}: ${it.text}${it.mismatch ? " (" + __("not on receiver") + ")" : ""}`,
			options: select_options(it.dst),
			default: label_of(it.dst, it.selected),
		});
	});

	const d = new frappe.ui.Dialog({
		title: __("Select routes from {0}", [frm.doc.to_booking]),
		size: "large",
		fields,
		primary_action_label: __("Apply"),
		primary_action(values) {
			frm.clear_table("route_mapping");
			items.forEach((it, i) => {
				const label = values[`m${i}`];
				if (!label) return;
				const opt = (options[it.dst] || []).find((x) => x.label === label);
				if (!opt) return;
				const row = frm.add_child("route_mapping");
				row.waybill = it.waybill;
				row.waybill_route = it.row;
				row.from_route = it.text;
				row.to_route_row = opt.name;
				row.to_route = opt.text;
			});
			frm.refresh_field("route_mapping");
			frm.dirty();
			d.hide();
			render_impact(frm);
		},
	});
	d.show();
}

// ---------------------------------------------------------------------------
// Impact (draft) and details (submitted / cancelled)
// ---------------------------------------------------------------------------
function render_impact(frm) {
	if (!frm.doc.from_booking || !frm.doc.to_booking || !(frm.doc.containers || []).length) {
		frm.fields_dict.impact_html.$wrapper.html(
			`<p class="text-muted">${__("Select both bookings and containers to see the impact.")}</p>`
		);
		return;
	}
	frm.call({
		method: "get_impact",
		doc: frm.doc,
		callback(r) {
			frm.fields_dict.impact_html.$wrapper.html(r.message || "");
		},
	});
}

function render_details(frm) {
	frm.set_df_property("section_break_impact", "label", __("Transfer details"));
	if (frm.is_new()) return;
	frm.call({
		method: "get_submitted_details",
		doc: frm.doc,
		callback(r) {
			frm.fields_dict.impact_html.$wrapper.html(r.message || "");
		},
	});
}