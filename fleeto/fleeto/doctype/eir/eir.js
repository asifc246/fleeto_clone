frappe.ui.form.on("EIR", {
	setup(frm) {
		frm.set_query("yard", () => ({
			filters: { is_group: 0 },
		}));
		if (frm.fields_dict.yard_block) {
			frm.set_query("yard_block", () => {
				const yard = (frm.doc.yard || "").trim();
				if (!yard) {
					return { filters: { name: ["=", ""] } };
				}
				return { filters: { yard } };
			});
		}
		frm.set_query("destination", () => {
			const filters = { is_group: 0 };
			if (frm.doc.yard) {
				filters.name = ["!=", frm.doc.yard];
			}
			return { filters };
		});
		frm.set_query("container_number", () => ({
			query: "fleeto.fleeto.doctype.eir.eir.container_number_query",
			filters: {
				inbound_entry: (frm.doc.inbound_entry || "").trim(),
			},
		}));
		if (frm.fields_dict.inbound_entry) {
			frm.set_query("inbound_entry", () => ({
				query: "fleeto.fleeto.doctype.eir.eir.inbound_entry_query",
			}));
		}
		if (frm.fields_dict.release_order) {
			frm.set_query("release_order", () => ({
				query: "fleeto.fleeto.doctype.release_order.release_order.release_order_query",
				filters: {
					container_type: (frm.doc.container_type || "").trim(),
					line: (frm.doc.customer || "").trim(),
				},
			}));
		}
		if (frm.fields_dict.project) {
			frm.set_query("project", () => {
				const filters = {};
				if (frm.doc.customer) {
					filters.customer = frm.doc.customer;
				}
				return { filters };
			});
		}
		if (frm.fields_dict.stay_tariff_link) {
			frm.set_query("stay_tariff_link", () => ({
				query: "fleeto.fleeto.doctype.eir.eir.stay_tariff_query",
				filters: {
					customer: (frm.doc.customer || "").trim(),
					container_type: (frm.doc.container_type || "").trim(),
					yard: (frm.doc.yard || "").trim(),
					project: (frm.doc.project || "").trim(),
				},
			}));
			const stay_df = frm.get_docfield("stay_tariff_link");
			if (stay_df) {
				stay_df.get_route_options_for_new_doc = () => stay_tariff_defaults_from_eir(frm);
			}
		}
	},

	onload(frm) {
		frm._fleeto_from_waybill = Boolean(frm.doc.project_waybill);
		frm._fleeto_prev_gate_type = frm.doc.gate_pass_type || null;
		frm._fleeto_prev_condition = frm.doc.condition || null;
		const container_field = frm.get_field("container_number");
		if (container_field && container_field.df) {
			container_field.df.ignore_link_validation = 1;
		}
		apply_pending_eir_defaults(frm);
	},

	refresh(frm) {
		apply_eir_compact_layout(frm);
		apply_pending_eir_defaults(frm);
		toggle_container_number_help(frm);
		toggle_waybill_field(frm);
		toggle_gate_fields(frm);
		toggle_condition_fields(frm);
		toggle_eir_cancel_reason_fields(frm);
		setup_eir_cancel_reason_prompt(frm);
		setup_damage_add_button(frm);
		setup_repair_button(frm);
		set_default_inspected_by(frm);
		render_inbound_view(frm);
		render_release_order_view(frm);
		frm._fleeto_prev_gate_type = frm.doc.gate_pass_type || frm._fleeto_prev_gate_type;
		frm._fleeto_prev_condition = frm.doc.condition || frm._fleeto_prev_condition;
		const container_field = frm.get_field("container_number");
		if (container_field && container_field.df) {
			container_field.df.ignore_link_validation = 1;
		}
		render_recent_container_chips(frm);
		setup_out_to_in_button(frm);
		setup_in_to_out_button(frm);
		setup_container_move_button(frm);
		bind_yard_slot_fields(frm);
		set_bay_span_hint(frm);
		fetch_customer_from_project(frm);
		if (frm.doc.gate_pass_type === "OUT" && !is_submitted(frm) && !frm.doc.gate_in_time) {
			fetch_last_gate_in(frm);
		}
		if (frm.doc.gate_pass_type === "OUT" && !is_submitted(frm)) {
			suggest_stay_tariff(frm);
			apply_waybill_lolo(frm);
		}
	},

	after_save(frm) {
		if (cint(frm.doc.docstatus) !== 1) {
			return;
		}
		offer_manual_following_in(frm);
	},

	yard(frm) {
		if (frm.doc.destination && frm.doc.yard && same_value(frm.doc.destination, frm.doc.yard)) {
			frm.set_value("destination", "");
		}
		clear_yard_slot_if_other_yard(frm);
		render_recent_container_chips(frm);
		if (frm.doc.gate_pass_type === "OUT" && !is_submitted(frm)) {
			frm._fleeto_tariff_manual = 0;
			fetch_last_gate_in(frm);
			suggest_stay_tariff(frm);
		}
		setup_out_to_in_button(frm);
	},

	customer(frm) {
		if (frm.doc.gate_pass_type === "OUT" && !is_submitted(frm)) {
			frm._fleeto_tariff_manual = 0;
			suggest_stay_tariff(frm);
		}
	},

	project(frm) {
		fetch_customer_from_project(frm);
		if (frm.doc.gate_pass_type === "OUT" && !is_submitted(frm)) {
			frm._fleeto_tariff_manual = 0;
			suggest_stay_tariff(frm);
		}
	},

	container_type(frm) {
		set_bay_span_hint(frm);
		if (frm.doc.gate_pass_type === "OUT" && !is_submitted(frm)) {
			frm._fleeto_tariff_manual = 0;
			suggest_stay_tariff(frm);
		}
		if (frm.fields_dict.release_order) {
			frm.set_query("release_order", () => ({
				query: "fleeto.fleeto.doctype.release_order.release_order.release_order_query",
				filters: {
					container_type: (frm.doc.container_type || "").trim(),
					line: (frm.doc.customer || "").trim(),
				},
			}));
		}
	},

	before_submit(frm) {
		return confirm_inbound_on_submit(frm).then((ok) => {
			if (!ok) {
				frappe.validated = false;
			}
		});
	},

	days_in_yard(frm) {
		if (frm.doc.gate_pass_type === "OUT" && !is_submitted(frm)) {
			suggest_stay_tariff(frm);
		}
	},

	vehicle(frm) {
		if (is_submitted(frm)) {
			return;
		}
		fetch_driver_for_vehicle(frm);
	},

	destination(frm) {
		if (frm.doc.destination && frm.doc.yard && same_value(frm.doc.destination, frm.doc.yard)) {
			frm.set_value("destination", "");
			frappe.show_alert({
				message: __("Destination cannot be the same as From yard."),
				indicator: "orange",
			});
			return;
		}
		setup_out_to_in_button(frm);
	},

	gate_pass_type(frm) {
		bind_yard_slot_fields(frm);
		toggle_waybill_field(frm);
		render_inbound_view(frm);
		render_release_order_view(frm);
		if (is_submitted(frm)) {
			toggle_gate_fields(frm);
			return;
		}
		const previous_type = frm._fleeto_prev_gate_type;
		frm._fleeto_prev_gate_type = frm.doc.gate_pass_type;
		sync_gate_times(frm, { previous_type });
		if (frm.doc.gate_pass_type === "OUT") {
			frm._fleeto_tariff_manual = 0;
			fetch_last_gate_in(frm);
			suggest_stay_tariff(frm);
			apply_waybill_lolo(frm);
		}
	},

	stay_tariff_link(frm) {
		if (is_submitted(frm) || !frm.doc.stay_tariff_link) {
			return;
		}
		if (!frm._fleeto_suggesting_tariff) {
			frm._fleeto_tariff_manual = 1;
		}
		if ((frm.doc.project_waybill || "").trim()) {
			apply_waybill_lolo(frm);
			return;
		}
		frm.doc.lolo_manual = 0;
		frappe.db.get_value("Container Stay Tariff", frm.doc.stay_tariff_link, "lolo", (r) => {
			if (!r || frm.doc.lolo_manual) {
				return;
			}
			frm.set_value("lolo_charge", r.lolo || 0);
		});
	},

	lolo_charge(frm) {
		if (is_submitted(frm) || frm._fleeto_applying_waybill_lolo) {
			return;
		}
		frm.doc.lolo_manual = 1;
	},

	condition(frm) {
		const next = (frm.doc.condition || "").trim();
		const prev = (frm._fleeto_prev_condition || "").trim();
		if (prev === "Damaged" && next === "Sound") {
			frappe.msgprint({
				title: __("Repair not verified"),
				indicator: "orange",
				message: __(
					"Condition changed from Damaged to Sound. Create or complete a Container Repair to confirm the fix."
				),
			});
		}
		frm._fleeto_prev_condition = next;
		toggle_condition_fields(frm);
		setup_damage_add_button(frm);
		setup_repair_button(frm);
		if (next === "Damaged") {
			open_damage_selection_dialog(frm);
		}
	},

	validate(frm) {
		if ((frm.doc.condition || "").trim() !== "Damaged") {
			return;
		}
		const rows = (frm.doc.damage_details || []).filter((row) => {
			return (
				(row.location || "").trim() ||
				(row.damage_type || "").trim() ||
				(row.notes || "").trim() ||
				(row.photo || "").trim()
			);
		});
		if (!rows.length) {
			frappe.validated = false;
			frappe.msgprint({
				title: __("Damage required"),
				indicator: "red",
				message: __("Add at least one damage line when Condition is Damaged."),
			});
		}
	},

	gate_out_time(frm) {
		if (frm.doc.gate_pass_type === "OUT" && !is_submitted(frm)) {
			fetch_last_gate_in(frm);
		}
	},

	container_number(frm) {
		if (is_submitted(frm)) {
			return;
		}
		const container = (frm.doc.container_number || "").trim();
		if (!container) {
			clear_container_suggestion(frm);
			clear_inbound_view(frm);
			return;
		}
		if (frm.doc.gate_pass_type === "OUT") {
			frm._fleeto_tariff_manual = 0;
		}
		if (frm._fleeto_from_waybill && frm.doc.project_waybill) {
			clear_container_suggestion(frm);
			if (frm.doc.gate_pass_type === "OUT") {
				fetch_last_gate_in(frm);
			}
			return;
		}
		fetch_container_suggestion(frm);
		maybe_link_inbound_entry(frm);
		render_inbound_view(frm);
		if (frm.doc.gate_pass_type === "OUT") {
			fetch_last_gate_in(frm);
		}
	},

	inbound_entry(frm) {
		toggle_waybill_field(frm);
		render_inbound_view(frm);
		apply_inbound_container_size(frm);
		if (frm.doc.inbound_entry && !(frm.doc.project || "").trim()) {
			frappe.db.get_value("Inbound Entry", frm.doc.inbound_entry, "project", (r) => {
				if (r && r.project) {
					frm.set_value("project", r.project);
				}
			});
		}
	},

	release_order(frm) {
		toggle_waybill_field(frm);
		render_release_order_view(frm);
		apply_release_order_defaults(frm);
	},

	project_waybill(frm) {
		toggle_waybill_field(frm);

		if (!frm.doc.project_waybill) {
			frm._fleeto_from_waybill = false;
			return;
		}

		frm._fleeto_from_waybill = true;
		frappe.model.with_doc("Project Waybill", frm.doc.project_waybill, () => {
			const waybill_doc = frappe.model.get_doc("Project Waybill", frm.doc.project_waybill);
			if (waybill_doc.project && !(frm.doc.project || "").trim()) {
				frm.set_value("project", waybill_doc.project);
			} else if (waybill_doc.customer && !frm.doc.customer) {
				frm.set_value("customer", waybill_doc.customer);
			}

			if (waybill_doc.containers && waybill_doc.containers.length > 0) {
				const container_options = waybill_doc.containers
					.map((row) => row.container_number)
					.filter(Boolean);
				if (container_options.length === 1) {
					frm.set_value("container_number", container_options[0]);
					const match = waybill_doc.containers.find(
						(r) => r.container_number === container_options[0]
					);
					if (match && match.container_type) {
						frm.set_value("container_type", match.container_type);
					}
				}
			} else {
				frappe.msgprint(__("No containers on this Project Waybill."));
				frm.set_value("container_number", "");
			}

			if (waybill_doc.transporter && !frm.doc.transporter) {
				frm.set_value("transporter", waybill_doc.transporter);
			}
			if (waybill_doc.vehicle && !frm.doc.vehicle) {
				frm.set_value("vehicle", waybill_doc.vehicle);
			}
			if (waybill_doc.driver && !frm.doc.driver) {
				frm.set_value("driver", waybill_doc.driver);
			}
			apply_waybill_lolo(frm, waybill_doc);
		});
	},
});

function fetch_driver_for_vehicle(frm) {
	const vehicle = (frm.doc.vehicle || "").trim();
	frm._eir_driver_vehicle = vehicle;
	if (!vehicle) {
		if (frm.doc.driver) {
			frm.set_value("driver", "");
		}
		return;
	}
	frappe.call({
		method: "fleeto.fleeto.doctype.eir.eir.driver_for_vehicle",
		args: { vehicle },
		callback(r) {
			if (is_submitted(frm) || (frm._eir_driver_vehicle || "") !== vehicle) {
				return;
			}
			const driver = (r.message && r.message.driver) || "";
			if ((frm.doc.driver || "") !== driver) {
				frm.set_value("driver", driver);
			}
		},
	});
}

function apply_waybill_lolo(frm, waybill_doc) {
	if (!frm.fields_dict.lolo_charge) {
		return;
	}
	if (frm.doc.gate_pass_type !== "OUT" || is_submitted(frm)) {
		return;
	}
	if (!(frm.doc.project_waybill || "").trim()) {
		return;
	}
	if (cint(frm.doc.lolo_manual) && !frm._fleeto_applying_waybill_lolo) {
		return;
	}
	const fill = (doc) => {
		const total = (doc.route_details || []).reduce((sum, row) => sum + flt(row.lolo), 0);
		frm._fleeto_applying_waybill_lolo = 1;
		frm.set_value("lolo_charge", total).then(() => {
			frm._fleeto_applying_waybill_lolo = 0;
		});
	};
	if (waybill_doc) {
		fill(waybill_doc);
		return;
	}
	frappe.model.with_doc("Project Waybill", frm.doc.project_waybill, () => {
		fill(frappe.model.get_doc("Project Waybill", frm.doc.project_waybill));
	});
}

function is_submitted(frm) {
	return cint(frm.doc.docstatus) > 0;
}

function toggle_container_number_help(frm) {
	frm.set_df_property(
		"container_number",
		"description",
		is_submitted(frm)
			? ""
			: __("Search by container, type, or yard. In yard → use OUT; Not in yard → use IN.")
	);
}

function is_manual_eir(frm) {
	return !(frm.doc.project_waybill || "").trim();
}

function has_destination(frm) {
	return Boolean((frm.doc.destination || "").trim());
}

function setup_out_to_in_button(frm) {
	frm.remove_custom_button(__("OUT → IN"));
	if (
		frm.is_new() ||
		frm.doc.gate_pass_type !== "OUT" ||
		cint(frm.doc.docstatus) === 2 ||
		!has_destination(frm) ||
		!is_manual_eir(frm)
	) {
		return;
	}

	frappe.call({
		method: "fleeto.fleeto.doctype.eir.eir.get_following_in",
		args: { out_eir: frm.doc.name },
		callback(r) {
			frm.remove_custom_button(__("OUT → IN"));
			if (r.message) {
				return;
			}
			if (
				frm.is_new() ||
				frm.doc.gate_pass_type !== "OUT" ||
				cint(frm.doc.docstatus) === 2 ||
				!has_destination(frm) ||
				!is_manual_eir(frm)
			) {
				return;
			}
			frm.add_custom_button(__("OUT → IN"), () => {
				run_out_to_in(frm);
			});
		},
	});
}

function default_to_yard(frm) {
	const destination = (frm.doc.destination || "").trim();
	if (destination) {
		return destination;
	}
	return "";
}

function create_following_in_at(frm, to_yard) {
	const yard = (to_yard || "").trim();
	if (!yard) {
		return;
	}
	frappe.call({
		method: "fleeto.fleeto.doctype.eir.eir.create_following_in",
		args: {
			out_eir: frm.doc.name,
			to_yard: yard,
		},
		freeze: true,
		freeze_message: __("Creating following IN..."),
		callback(r) {
			if (!r.message) {
				return;
			}
			frappe.show_alert({
				message: __("Following IN {0} created", [r.message]),
				indicator: "green",
			});
			frappe.set_route("Form", "EIR", r.message);
		},
	});
}

function prompt_following_in(frm) {
	const default_yard = default_to_yard(frm);
	frappe.prompt(
		[
			{
				fieldname: "to_yard",
				label: __("To"),
				fieldtype: "Link",
				options: "Warehouse",
				reqd: 1,
				default: default_yard,
				get_query: () => ({
					filters: {
						is_group: 0,
						name: ["!=", frm.doc.yard || ""],
					},
				}),
			},
		],
		(values) => {
			create_following_in_at(frm, values.to_yard);
		},
		__("Create following IN"),
		__("Create")
	);
}

function offer_manual_following_in(frm) {
	if (
		cint(frm.doc.docstatus) !== 1 ||
		frm.doc.gate_pass_type !== "OUT" ||
		!is_manual_eir(frm) ||
		!has_destination(frm) ||
		frm._fleeto_offered_following_in === frm.doc.name
	) {
		return;
	}

	frm._fleeto_offered_following_in = frm.doc.name;
	frappe.call({
		method: "fleeto.fleeto.doctype.eir.eir.get_following_in",
		args: { out_eir: frm.doc.name },
		callback(r) {
			if (r.message) {
				return;
			}
			const destination = frappe.utils.escape_html((frm.doc.destination || "").trim());
			const dialog = new frappe.ui.Dialog({
				title: __("Create following IN?"),
				fields: [
					{
						fieldtype: "HTML",
						options: `<div>
							${__("Destination is set to <strong>{0}</strong>. Create an IN EIR at this yard now?", [
								destination,
							])}
							<p class="text-muted" style="margin-top:8px;margin-bottom:0;">
								${__("This is optional. You can also use OUT → IN later.")}
							</p>
						</div>`,
					},
				],
				primary_action_label: __("Create IN"),
				primary_action() {
					dialog.hide();
					create_following_in_at(frm, frm.doc.destination);
				},
				secondary_action_label: __("Not now"),
				secondary_action() {
					dialog.hide();
				},
			});
			dialog.show();
		},
	});
}

function run_out_to_in(frm) {
	if (!has_destination(frm)) {
		frappe.msgprint(__("Set Destination (To) before creating a following IN."));
		return;
	}

	if (cint(frm.doc.docstatus) === 1) {
		prompt_following_in(frm);
		return;
	}

	frappe.confirm(__("Submit this OUT EIR, then create the following IN?"), () => {
		frm._fleeto_offered_following_in = frm.doc.name;
		frm.save("Submit")
			.then(() => {
				prompt_following_in(frm);
			})
			.catch(() => {
				frm._fleeto_offered_following_in = null;
				frappe.show_alert({
					message: __("OUT was not submitted. Fix errors, then try again."),
					indicator: "red",
				});
			});
	});
}

function setup_container_move_button(frm) {
	frm.remove_custom_button(__("Move Container"));
	if (frm.is_new() || frm.doc.gate_pass_type !== "IN" || cint(frm.doc.docstatus) !== 1) {
		return;
	}
	frm.add_custom_button(__("Move Container"), () => {
		frappe.new_doc("Yard Move", {
			yard: frm.doc.yard,
			container_number: frm.doc.container_number,
		});
	});
}

function setup_in_to_out_button(frm) {
	frm.remove_custom_button(__("IN → OUT"));
	if (frm.is_new() || frm.doc.gate_pass_type !== "IN" || cint(frm.doc.docstatus) === 2) {
		return;
	}

	frappe.call({
		method: "fleeto.fleeto.doctype.eir.eir.get_following_out",
		args: { in_eir: frm.doc.name },
		callback(r) {
			frm.remove_custom_button(__("IN → OUT"));
			if (r.message) {
				return;
			}
			if (frm.is_new() || frm.doc.gate_pass_type !== "IN" || cint(frm.doc.docstatus) === 2) {
				return;
			}
			frm.add_custom_button(__("IN → OUT"), () => {
				run_in_to_out(frm);
			});
		},
	});
}

function prompt_following_out(frm) {
	const default_to = (frm.doc.destination || "").trim();
	frappe.prompt(
		[
			{
				fieldname: "destination",
				label: __("To"),
				fieldtype: "Link",
				options: "Warehouse",
				reqd: 1,
				default: default_to,
				get_query: () => ({
					filters: {
						is_group: 0,
						name: ["!=", frm.doc.yard || ""],
					},
				}),
			},
		],
		(values) => {
			frappe.call({
				method: "fleeto.fleeto.doctype.eir.eir.create_following_out",
				args: {
					in_eir: frm.doc.name,
					destination: values.destination || "",
				},
				freeze: true,
				freeze_message: __("Creating following OUT..."),
				callback(r) {
					if (!r.message) {
						return;
					}
					frappe.show_alert({
						message: __("Following OUT {0} created", [r.message]),
						indicator: "green",
					});
					frappe.set_route("Form", "EIR", r.message);
				},
			});
		},
		__("Create following OUT"),
		__("Create")
	);
}

function run_in_to_out(frm) {
	if (cint(frm.doc.docstatus) === 1) {
		prompt_following_out(frm);
		return;
	}

	frappe.confirm(__("Submit this IN EIR, then create the following OUT?"), () => {
		confirm_inbound_on_submit(frm).then((ok) => {
			if (!ok) {
				return;
			}
			frm.save("Submit")
				.then(() => {
					prompt_following_out(frm);
				})
				.catch(() => {
					frappe.show_alert({
						message: __("IN was not submitted. Fix errors, then try again."),
						indicator: "red",
					});
				});
		});
	});
}

function apply_pending_eir_defaults(frm) {
	const pending = frappe.fleeto_new_eir_defaults;
	if (!pending || !frm.is_new() || frm._fleeto_applied_eir_defaults) {
		return;
	}
	frm._fleeto_applied_eir_defaults = true;
	frappe.fleeto_new_eir_defaults = null;
	if (pending.gate_pass_type) {
		frm.doc.gate_pass_type = pending.gate_pass_type;
	}
	if (pending.customer && !(frm.doc.customer || "").trim()) {
		frm.doc.customer = pending.customer;
	}
	if (pending.yard && !(frm.doc.yard || "").trim()) {
		frm.doc.yard = pending.yard;
	}
	if (pending.release_order && frm.fields_dict.release_order) {
		frm.doc.release_order = pending.release_order;
	}
	["gate_pass_type", "customer", "yard", "release_order"].forEach((field) => {
		if (frm.fields_dict[field]) {
			frm.refresh_field(field);
		}
	});
}

function apply_eir_compact_layout(frm) {
	frappe.dom.set_style(
		`
		[data-doctype="EIR"] .form-layout .form-column .frappe-control {
			margin-bottom: 4px;
		}
		[data-doctype="EIR"] .form-layout .form-section {
			margin: 0;
			padding-top: 4px;
			padding-bottom: 4px;
		}
		[data-doctype="EIR"] .form-layout .section-body {
			padding-top: 2px;
		}
		[data-doctype="EIR"] .form-dashboard {
			display: none;
		}
	`,
		"fleeto-eir-compact"
	);
}

function toggle_eir_cancel_reason_fields(frm) {
	if (!frm.fields_dict.cancel_reason) {
		return;
	}
	const has_reason = !!(frm.doc.cancel_reason || "").trim();
	const show = has_reason || cint(frm.doc.docstatus) === 2;
	frm.toggle_display("cancel_reason", show);
	if (frm.fields_dict.cancel_by) {
		frm.toggle_display(
			"cancel_by",
			show && !!(frm.doc.cancel_by || cint(frm.doc.docstatus) === 2)
		);
	}
	if (frm.fields_dict.cancel_reason_detail) {
		frm.toggle_display(
			"cancel_reason_detail",
			show &&
				(has_reason ||
					(frm.doc.cancel_reason || "").trim() === "Other" ||
					cint(frm.doc.docstatus) === 2)
		);
	}
}

function setup_eir_cancel_reason_prompt(frm) {
	if (frm.is_new() || cint(frm.doc.docstatus) !== 1) {
		return;
	}
	if (frm._fleeto_cancel_wrapped) {
		return;
	}
	frm._fleeto_cancel_wrapped = true;
	const original = frm.savecancel.bind(frm);
	frm.savecancel = function () {
		if ((frm.doc.cancel_reason || "").trim()) {
			return original();
		}
		return prompt_eir_cancel_reason(frm).then(() => original());
	};
}

function prompt_eir_cancel_reason(frm) {
	return new Promise((resolve, reject) => {
		const dialog = new frappe.ui.Dialog({
			title: __("Cancel EIR"),
			fields: [
				{
					fieldname: "cancel_reason",
					label: __("Cancel Reason"),
					fieldtype: "Select",
					options: [
						"",
						"Container Change",
						"Route Change",
						"Container and Route Change",
						"Other",
					],
					reqd: 1,
					onchange() {
						const is_other = dialog.get_value("cancel_reason") === "Other";
						dialog.set_df_property("cancel_reason_detail", "reqd", is_other ? 1 : 0);
						dialog.set_df_property("cancel_reason_detail", "hidden", is_other ? 0 : 1);
						if (!is_other) {
							dialog.set_value("cancel_reason_detail", "");
						}
					},
				},
				{
					fieldname: "cancel_reason_detail",
					label: __("Cancel Reason Detail"),
					fieldtype: "Small Text",
					hidden: 1,
				},
			],
			primary_action_label: __("Continue"),
			primary_action(values) {
				const reason = (values.cancel_reason || "").trim();
				const detail = (values.cancel_reason_detail || "").trim();
				if (!reason) {
					frappe.msgprint(__("Cancel Reason is required."));
					return;
				}
				if (reason === "Other" && !detail) {
					frappe.msgprint(__("Please specify the cancel reason detail."));
					return;
				}
				dialog.hide();
				frappe.call({
					method: "fleeto.fleeto.doctype.eir.eir.set_eir_cancel_reason",
					args: {
						eir: frm.doc.name,
						cancel_reason: reason,
						cancel_reason_detail: detail,
					},
					freeze: true,
					callback(r) {
						frm.doc.cancel_reason = r.message?.cancel_reason || reason;
						frm.doc.cancel_reason_detail = r.message?.cancel_reason_detail || detail;
						frm.refresh_field("cancel_reason");
						frm.refresh_field("cancel_reason_detail");
						toggle_eir_cancel_reason_fields(frm);
						resolve();
					},
					error() {
						reject();
					},
				});
			},
		});
		dialog.set_secondary_action_label(__("Close"));
		dialog.set_secondary_action(() => {
			dialog.hide();
			reject();
		});
		dialog.show();
	});
}

function toggle_waybill_field(frm) {
	const has_waybill = Boolean(frm.doc.project_waybill);
	frm.set_df_property("project_waybill", "hidden", has_waybill ? 0 : 1);
	frm.set_df_property("project_waybill", "read_only", 1);
	if (frm.fields_dict.stock_entry_ref) {
		frm.set_df_property(
			"stock_entry_ref",
			"hidden",
			(frm.doc.stock_entry_ref || "").trim() ? 0 : 1
		);
	}
	if (frm.fields_dict.inbound_entry) {
		const is_in = frm.doc.gate_pass_type === "IN";
		frm.set_df_property("inbound_entry", "hidden", is_in ? 0 : 1);
		frm.set_df_property("inbound_entry", "read_only", is_submitted(frm) ? 1 : 0);
	}
	if (frm.fields_dict.release_order) {
		const is_out = frm.doc.gate_pass_type === "OUT";
		frm.set_df_property("release_order", "hidden", is_out ? 0 : 1);
		frm.set_df_property("release_order", "read_only", is_submitted(frm) ? 1 : 0);
	}
}

function clear_inbound_view(frm) {
	const field = frm.fields_dict.inbound_entry;
	if (field && field.$wrapper) {
		field.$wrapper.find(".fleeto-inbound-view").remove();
	}
	frm._fleeto_inbound_view_key = null;
}

function render_inbound_view(frm) {
	clear_inbound_view(frm);
	if (!frm.fields_dict.inbound_entry || frm.doc.gate_pass_type !== "IN") {
		return;
	}
	const inbound = (frm.doc.inbound_entry || "").trim();
	if (!inbound) {
		return;
	}
	const container = (frm.doc.container_number || "").trim();
	const key = `${inbound}|${container}`;
	frm._fleeto_inbound_view_key = key;
	frappe.call({
		method: "fleeto.fleeto.doctype.eir.eir.get_inbound_summary",
		args: {
			inbound_entry: inbound,
			container_number: container,
		},
		callback(r) {
			if (frm._fleeto_inbound_view_key !== key) {
				return;
			}
			const data = r.message;
			if (!data) {
				return;
			}
			const field = frm.get_field("inbound_entry");
			if (!field || !field.$wrapper) {
				return;
			}
			field.$wrapper.find(".fleeto-inbound-view").remove();
			field.$wrapper.append(build_inbound_view_html(data));
		},
	});
}

function build_inbound_view_html(data) {
	const cells = [];
	const push = (label, value) => {
		if (value === null || value === undefined || value === "") {
			return;
		}
		cells.push(
			`<div style="min-width:0;">
				<div class="fleeto-inbound-label" style="font-size:11px;line-height:1.2;color:var(--primary);font-weight:600;">${frappe.utils.escape_html(
					label
				)}</div>
				<div style="font-size:12px;line-height:1.25;word-break:break-word;color:var(--text-color);">${frappe.utils.escape_html(
					String(value)
				)}</div>
			</div>`
		);
	};

	push(__("Project"), data.project);
	push(__("Shiping Line"), data.line);
	push(__("Agent"), data.agent);
	push(__("Vessel"), data.vessel_name);
	push(__("Voyage"), data.voyage);

	if (data.eta) {
		let eta_text = frappe.datetime.str_to_user(data.eta);
		if (data.days_left !== null && data.days_left !== undefined) {
			if (data.days_left < 0) {
				eta_text += ` · ${__("Overdue {0}d", [Math.abs(data.days_left)])}`;
			} else if (data.days_left === 0) {
				eta_text += ` · ${__("Due today")}`;
			} else {
				eta_text += ` · ${__("{0}d left", [data.days_left])}`;
			}
		}
		push(__("E.T.A"), eta_text);
	}

	push(__("Received"), data.received);
	push(__("Remaining"), data.remaining);
	if (data.container_status) {
		push(__("Container"), data.container_status);
	}

	const open_link = `/app/inbound-entry/${encodeURIComponent(data.name)}`;
	return `<div class="fleeto-inbound-view" style="margin-top:4px;padding:6px 8px;border:1px solid var(--border-color);border-radius:6px;background:var(--control-bg);">
		<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
			<strong style="font-size:12px;color:var(--primary);">${__("Inbound")}</strong>
			<a href="${open_link}" style="font-size:12px;">${__("Open")}</a>
		</div>
		<div style="display:grid;grid-template-columns:1fr 1fr;gap:4px 8px;">
			${cells.join("")}
		</div>
	</div>`;
}

function confirm_inbound_on_submit(frm) {
	if (frm.doc.gate_pass_type !== "IN") {
		return Promise.resolve(true);
	}
	const inbound = (frm.doc.inbound_entry || "").trim();
	const container = (frm.doc.container_number || "").trim();
	if (!inbound || !container) {
		return Promise.resolve(true);
	}
	return new Promise((resolve) => {
		frappe.call({
			method: "fleeto.fleeto.doctype.inbound_entry.inbound_entry.preview_inbound_container_placement",
			args: {
				inbound_entry: inbound,
				container_number: container,
				container_type: (frm.doc.container_type || "").trim(),
			},
			callback(r) {
				const data = r.message || {};
				if (data.action === "increase") {
					warn_inbound_qty_increase(frm, inbound, container, data, resolve);
					return;
				}
				if (data.action === "mismatch") {
					warn_inbound_type_mismatch(frm, inbound, container, data, resolve);
					return;
				}
				if (data.action === "type_required") {
					frappe.msgprint(
						__("Select Container Type. Empty rows on {0} already have a type.", [inbound])
					);
					resolve(false);
					return;
				}
				resolve(true);
			},
			error() {
				resolve(false);
			},
		});
	});
}

function warn_inbound_qty_increase(frm, inbound, container, data, done) {
	const qty = cint(data.qty);
	let decided = false;
	const finish = (ok) => {
		if (decided) {
			return;
		}
		decided = true;
		done(ok);
	};
	const dialog = new frappe.ui.Dialog({
		title: __("Increase Container Qty"),
		fields: [
			{
				fieldtype: "HTML",
				options: `<p>${__(
					"{0} is not on {1}. Adding it increases Container Qty from {2} to {3}.",
					[frappe.utils.escape_html(container), frappe.utils.escape_html(inbound), qty, qty + 1]
				)}</p>`,
			},
		],
		primary_action_label: __("Add Container"),
		primary_action() {
			decided = true;
			dialog.hide();
			apply_container_on_inbound(frm, inbound, container, 1, 0).then(done);
		},
	});
	dialog.set_secondary_action_label(__("Cancel"));
	dialog.set_secondary_action(() => {
		dialog.hide();
		finish(false);
	});
	dialog.onhide = () => {
		finish(false);
	};
	dialog.show();
}

function warn_inbound_type_mismatch(frm, inbound, container, data, done) {
	const type = (data.container_type || frm.doc.container_type || "").trim();
	const wrong = (data.wrong_types || []).join(", ");
	let decided = false;
	const finish = (ok) => {
		if (decided) {
			return;
		}
		decided = true;
		done(ok);
	};
	const dialog = new frappe.ui.Dialog({
		title: __("Container Type"),
		fields: [
			{
				fieldtype: "HTML",
				options: `<p>${__(
					"{0} is {1}. {2} has empty rows for {3}. Those rows will not take a {1} container.",
					[
						frappe.utils.escape_html(container),
						frappe.utils.escape_html(type),
						frappe.utils.escape_html(inbound),
						frappe.utils.escape_html(wrong),
					]
				)}</p>`,
			},
		],
		primary_action_label: __("Insert New Row"),
		primary_action() {
			decided = true;
			dialog.hide();
			apply_container_on_inbound(frm, inbound, container, 1, 0).then(done);
		},
	});
	dialog.set_secondary_action_label(__("Replace Empty Row"));
	dialog.set_secondary_action(() => {
		decided = true;
		dialog.hide();
		apply_container_on_inbound(frm, inbound, container, 0, 1).then(done);
	});
	dialog.onhide = () => {
		finish(false);
	};
	dialog.show();
}

function apply_container_on_inbound(frm, inbound, container, allow_increase, replace_type) {
	return new Promise((resolve) => {
		frappe.call({
			method: "fleeto.fleeto.doctype.inbound_entry.inbound_entry.apply_inbound_container_from_eir",
			args: {
				inbound_entry: inbound,
				container_number: container,
				container_type: (frm.doc.container_type || "").trim(),
				allow_increase: allow_increase ? 1 : 0,
				replace_type: replace_type ? 1 : 0,
			},
			callback(r) {
				const action = ((r.message || {}).action || "").trim();
				if (action === "increase" || action === "mismatch" || action === "type_required") {
					resolve(false);
					return;
				}
				render_inbound_view(frm);
				resolve(true);
			},
			error() {
				resolve(false);
			},
		});
	});
}

function maybe_link_inbound_entry(frm) {
	if (is_submitted(frm) || frm.doc.gate_pass_type !== "IN") {
		return;
	}
	if ((frm.doc.inbound_entry || "").trim()) {
		return;
	}
	const container = (frm.doc.container_number || "").trim();
	if (!container) {
		return;
	}
	frappe.call({
		method: "fleeto.fleeto.doctype.eir.eir.find_inbound_for_container",
		args: { container_number: container },
		callback(r) {
			const data = r.message;
			if (!data || !data.inbound_entry) {
				return;
			}
			if ((frm.doc.inbound_entry || "").trim()) {
				return;
			}
			frm.set_value("inbound_entry", data.inbound_entry).then(() => {
				if (data.size && !(frm.doc.container_type || "").trim()) {
					frm.set_value("container_type", data.size);
				}
			});
		},
	});
}

function apply_inbound_container_size(frm) {
	if (is_submitted(frm) || frm.doc.gate_pass_type !== "IN") {
		return;
	}
	const inbound = (frm.doc.inbound_entry || "").trim();
	const container = (frm.doc.container_number || "").trim();
	if (!inbound || !container) {
		return;
	}
	frappe.call({
		method: "fleeto.fleeto.doctype.eir.eir.get_inbound_summary",
		args: {
			inbound_entry: inbound,
			container_number: container,
		},
		callback(r) {
			const size = ((r.message || {}).container_size || "").trim();
			if (size && !(frm.doc.container_type || "").trim()) {
				frm.set_value("container_type", size);
			}
		},
	});
}

function clear_release_order_view(frm) {
	const field = frm.fields_dict.release_order;
	if (field && field.$wrapper) {
		field.$wrapper.find(".fleeto-release-order-view").remove();
	}
	frm._fleeto_release_order_view_key = null;
}

function render_release_order_view(frm) {
	clear_release_order_view(frm);
	if (!frm.fields_dict.release_order || frm.doc.gate_pass_type !== "OUT") {
		return;
	}
	const release_order = (frm.doc.release_order || "").trim();
	if (!release_order) {
		return;
	}
	const key = release_order;
	frm._fleeto_release_order_view_key = key;
	frappe.call({
		method: "fleeto.fleeto.doctype.release_order.release_order.get_release_order_summary",
		args: { release_order },
		callback(r) {
			if (frm._fleeto_release_order_view_key !== key) {
				return;
			}
			const data = r.message;
			if (!data) {
				return;
			}
			const field = frm.get_field("release_order");
			if (!field || !field.$wrapper) {
				return;
			}
			field.$wrapper.find(".fleeto-release-order-view").remove();
			field.$wrapper.append(build_release_order_view_html(data));
		},
	});
}

function build_release_order_view_html(data) {
	const cells = [];
	const push = (label, value) => {
		if (value === null || value === undefined || value === "") {
			return;
		}
		cells.push(
			`<div style="min-width:0;">
				<div class="fleeto-inbound-label" style="font-size:11px;line-height:1.2;color:var(--primary);font-weight:600;">${frappe.utils.escape_html(
					label
				)}</div>
				<div style="font-size:12px;line-height:1.25;word-break:break-word;color:var(--text-color);">${frappe.utils.escape_html(
					String(value)
				)}</div>
			</div>`
		);
	};

	push(__("RelOrder No"), data.release_order_no);
	push(__("Shiping Line"), data.line);
	push(__("Shipper"), data.shipper);
	push(__("Vessel"), data.vessel_name);
	push(__("Voyage"), data.voyage);
	if (data.fta) {
		push(__("F.T.A"), frappe.datetime.str_to_user(data.fta));
	}
	push(__("Destination"), data.destination);
	push(__("Booked"), data.booked);
	push(__("Released"), data.released);
	push(__("Balance"), data.balance);

	const qty_lines = (data.quantities || [])
		.map((row) => {
			return `${row.size || "?"} · ${row.equipment_type || "BOX"}: ${cint(
				row.released_qty
			)}/${cint(row.booked_qty)}`;
		})
		.join(" · ");
	if (qty_lines) {
		push(__("Qty"), qty_lines);
	}
	const container_lines = (data.containers || [])
		.map((row) => row.container_number)
		.filter(Boolean)
		.join(", ");
	if (container_lines) {
		push(__("Containers"), container_lines);
	}

	const open_link = `/app/release-order/${encodeURIComponent(data.name)}`;
	return `<div class="fleeto-release-order-view" style="margin-top:4px;padding:6px 8px;border:1px solid var(--border-color);border-radius:6px;background:var(--control-bg);">
		<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
			<strong style="font-size:12px;color:var(--primary);">${__("Release Order")}</strong>
			<a href="${open_link}" style="font-size:12px;">${__("Open")}</a>
		</div>
		<div style="display:grid;grid-template-columns:1fr 1fr;gap:4px 8px;">
			${cells.join("")}
		</div>
	</div>`;
}

function apply_release_order_defaults(frm) {
	if (is_submitted(frm) || frm.doc.gate_pass_type !== "OUT") {
		return;
	}
	const release_order = (frm.doc.release_order || "").trim();
	if (!release_order) {
		return;
	}
	frappe.call({
		method: "fleeto.fleeto.doctype.release_order.release_order.get_release_order_summary",
		args: { release_order },
		callback(r) {
			const data = r.message;
			if (!data) {
				return;
			}
			if (data.destination && !(frm.doc.yard || "").trim()) {
				frm.set_value("yard", data.destination);
			}
		},
	});
}

function toggle_gate_fields(frm) {
	const is_in = frm.doc.gate_pass_type === "IN";
	const is_out = frm.doc.gate_pass_type === "OUT";
	const locked = is_submitted(frm);

	frm.set_df_property("gate_out_time", "hidden", is_in ? 1 : 0);
	frm.set_df_property("destination", "hidden", is_in ? 1 : 0);
	frm.set_df_property("days_in_yard", "hidden", is_out ? 0 : 1);

	frm.set_df_property("gate_in_time", "read_only", is_out || locked ? 1 : 0);
	frm.set_df_property("gate_out_time", "read_only", locked ? 1 : 0);
	frm.set_df_property("days_in_yard", "read_only", 1);
	if (frm.fields_dict.lolo_charge) {
		frm.set_df_property("lolo_charge", "read_only", locked ? 1 : 0);
	}

	if (is_in) {
		frm.set_df_property("yard", "label", __("To"));
	} else if (is_out) {
		frm.set_df_property("yard", "label", __("From"));
		frm.set_df_property("destination", "label", __("To"));
	} else {
		frm.set_df_property("yard", "label", __("Yard"));
		frm.set_df_property("destination", "label", __("Destination"));
	}
}

function set_default_inspected_by(frm) {
	if (!frm.fields_dict.inspected_by) {
		return;
	}
	if (frm.is_new() && !(frm.doc.inspected_by || "").trim()) {
		frm.set_value("inspected_by", frappe.session.user);
	}
}

function toggle_condition_fields(frm) {
	if (!frm.fields_dict.condition) {
		return;
	}
	const damaged = (frm.doc.condition || "").trim() === "Damaged";
	if (frm.fields_dict.damage_details) {
		frm.toggle_display("damage_details", damaged);
		frm.set_df_property("damage_details", "cannot_add_rows", 1);
	}
}

function setup_damage_add_button(frm) {
	frm.remove_custom_button(__("Add Damage"));
	if (!frm.fields_dict.damage_details) {
		return;
	}
	if ((frm.doc.condition || "").trim() !== "Damaged") {
		return;
	}
	frm.add_custom_button(__("Add Damage"), () => {
		open_damage_selection_dialog(frm);
	});
}

function setup_repair_button(frm) {
	frm.remove_custom_button(__("Create Repair"));
	frm.remove_custom_button(__("Open Repair"));
	if (!frappe.model.can_read("Container Repair")) {
		return;
	}
	const repair = (frm.doc.container_repair || "").trim();
	if (repair) {
		frm.add_custom_button(__("Open Repair"), () => {
			frappe.set_route("Form", "Container Repair", repair);
		});
		return;
	}
	if ((frm.doc.condition || "").trim() !== "Damaged") {
		return;
	}
	if (!frm.doc.name || frm.is_new()) {
		return;
	}
	const rows = (frm.doc.damage_details || []).filter(
		(row) => (row.location || "").trim() && (row.damage_type || "").trim()
	);
	if (!rows.length) {
		return;
	}
	frm.add_custom_button(__("Create Repair"), () => {
		frappe.call({
			method: "fleeto.fleeto.doctype.container_repair.container_repair.create_from_eir",
			args: { eir: frm.doc.name },
			freeze: true,
			callback(r) {
				const data = r.message || {};
				if (!data.name) {
					return;
				}
				frm.reload_doc().then(() => {
					frappe.set_route("Form", "Container Repair", data.name);
				});
			},
		});
	});
}

function save_eir_damage_and_sync(frm) {
	const after = () => {
		if (frm.is_new() || (frm.doc.condition || "").trim() !== "Damaged") {
			setup_repair_button(frm);
			return Promise.resolve();
		}
		return frappe
			.call({
				method: "fleeto.fleeto.doctype.container_repair.container_repair.sync_repair_from_eir",
				args: { eir: frm.doc.name },
			})
			.then((r) => {
				const name = ((r && r.message && r.message.name) || "").trim();
				if (name) {
					frm.doc.container_repair = name;
					frm.refresh_field("container_repair");
				}
				setup_repair_button(frm);
			});
	};
	if (frm.is_new() || !frm.is_dirty()) {
		return after();
	}
	return frm.save().then(after);
}

function open_damage_selection_dialog(frm, opts) {
	opts = opts || {};
	if (!(window.fleeto && fleeto.damage && fleeto.damage.open_selection_dialog)) {
		frappe.msgprint(__("Damage dialog is not loaded. Hard-refresh and try again."));
		return;
	}
	fleeto.damage.open_selection_dialog({
		title: __("Damage Selection"),
		done_label: __("Done"),
		get_existing: () => frm.doc.damage_details || [],
		on_add: (payload) => {
			if (opts.on_add) {
				opts.on_add(payload);
				return;
			}
			frm.add_child("damage_details", payload);
			frm.refresh_field("damage_details");
		},
		on_done: () => {
			if (opts.on_done) {
				opts.on_done();
				return;
			}
			save_eir_damage_and_sync(frm);
		},
	});
}

function apply_out_yard_slot(frm, message) {
	if (frm.doc.gate_pass_type !== "OUT" || is_submitted(frm)) {
		return;
	}
	const slot = message || {};
	const block = (slot.yard_block || "").trim();
	if (block) {
		set_if_changed(frm, "yard_block", block);
		set_if_changed(frm, "yard_row", cint(slot.yard_row) || 0);
		set_if_changed(frm, "yard_bay", cint(slot.yard_bay) || 0);
		set_if_changed(frm, "yard_tier", cint(slot.yard_tier) || 0);
		set_if_changed(frm, "yard_location", (slot.yard_location || "").trim());
		return;
	}
	clear_if_set(frm, "yard_block", "");
	clear_if_set(frm, "yard_row", 0);
	clear_if_set(frm, "yard_bay", 0);
	clear_if_set(frm, "yard_tier", 0);
	clear_if_set(frm, "yard_location", "");
}

function set_bay_span_hint(frm) {
	if (!frm.fields_dict.yard_bay) {
		return;
	}
	const type = (frm.doc.container_type || "").trim().toUpperCase();
	frm.set_df_property(
		"yard_bay",
		"description",
		type.startsWith("40") ? __("This bay and the next one are reserved.") : ""
	);
}

function slot_fields_locked(frm) {
	return is_submitted(frm) || frm.doc.gate_pass_type !== "IN";
}

function bind_yard_slot_fields(frm) {
	["yard_block", "yard_row", "yard_bay", "yard_tier", "yard_location"].forEach((fieldname) => {
		if (!frm.fields_dict[fieldname]) {
			return;
		}
		frm.set_df_property(fieldname, "read_only", fieldname === "yard_location" ? 1 : slot_fields_locked(frm) ? 1 : 0);
	});
	if (!frappe.fleeto || !frappe.fleeto.bind_slot_fields) {
		return;
	}
	frappe.fleeto.bind_slot_fields(frm, () => {
		if (slot_fields_locked(frm)) {
			return { locked: 1 };
		}
		return {
			yard: (frm.doc.yard || "").trim(),
			yard_block: frm.doc.yard_block,
			yard_row: frm.doc.yard_row,
			yard_bay: frm.doc.yard_bay,
			yard_tier: frm.doc.yard_tier,
			container_type: frm.doc.container_type,
			customer: frm.doc.customer,
			eir: frm.doc.name,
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
					.set_value("yard_block", slot.yard_block)
					.then(() => frm.set_value("yard_row", slot.yard_row))
					.then(() => frm.set_value("yard_bay", slot.yard_bay))
					.then(() => frm.set_value("yard_tier", slot.yard_tier))
					.then(() => frm.set_value("yard_location", location));
			},
		};
	});
}

function clear_slot_values(frm) {
	return frm
		.set_value("yard_block", "")
		.then(() => frm.set_value("yard_row", 0))
		.then(() => frm.set_value("yard_bay", 0))
		.then(() => frm.set_value("yard_tier", 0))
		.then(() => frm.set_value("yard_location", ""));
}

function clear_yard_slot_if_other_yard(frm) {
	const block = (frm.doc.yard_block || "").trim();
	const yard = (frm.doc.yard || "").trim();
	if (!block) {
		return;
	}
	if (!yard) {
		clear_slot_values(frm);
		return;
	}
	frappe.db.get_value("Yard Block", block, "yard", (r) => {
		if (r && r.yard && r.yard !== yard) {
			clear_slot_values(frm);
		}
	});
}

function same_value(a, b) {
	if (a == null && (b == null || b === "")) return true;
	if (b == null && (a == null || a === "")) return true;
	return String(a) === String(b);
}

function set_if_changed(frm, fieldname, value) {
	if (value == null || value === "") {
		return;
	}
	if (same_value(frm.doc[fieldname], value)) {
		return;
	}
	frm.set_value(fieldname, value);
}

function clear_if_set(frm, fieldname, empty_value = "") {
	if (same_value(frm.doc[fieldname], empty_value)) {
		return;
	}
	frm.set_value(fieldname, empty_value);
}

function sync_gate_times(frm, opts = {}) {
	if (is_submitted(frm)) {
		toggle_gate_fields(frm);
		return;
	}

	const type = frm.doc.gate_pass_type;
	const previous_type = opts.previous_type;
	const type_changed = Boolean(previous_type && previous_type !== type);
	const now = frappe.datetime.now_datetime();

	if (type === "IN") {
		clear_if_set(frm, "gate_out_time", "");
		clear_if_set(frm, "days_in_yard", 0);
		if (type_changed || !frm.doc.gate_in_time) {
			frm.set_value("gate_in_time", now);
		}
	} else if (type === "OUT") {
		if (type_changed || !frm.doc.gate_out_time) {
			frm.set_value("gate_out_time", now);
		}
		if (type_changed) {
			clear_if_set(frm, "gate_in_time", "");
			clear_if_set(frm, "days_in_yard", 0);
		}
		fetch_last_gate_in(frm);
	}

	toggle_gate_fields(frm);
}

function clear_container_suggestion(frm) {
	frm._fleeto_container_suggestion = null;
	const field = frm.get_field("container_number");
	if (!field || !field.$wrapper) {
		return;
	}
	field.$wrapper.find(".fleeto-container-suggestion").remove();
}

function build_suggestion_summary(data) {
	const parts = [];
	if (data.gate_pass_type) {
		parts.push(data.gate_pass_type);
	}
	if (data.container_type) {
		parts.push(data.container_type);
	}
	if (data.yard) {
		parts.push(data.yard);
	}
	if (data.vehicle) {
		parts.push(`${__("Vehicle")} ${data.vehicle}`);
	}
	if (data.driver_name || data.driver) {
		parts.push(`${__("Driver")} ${data.driver_name || data.driver}`);
	}
	if (data.customer) {
		parts.push(data.customer);
	}
	return parts.join(" · ");
}

function suggestion_has_changes(frm, data) {
	const checks = [
		["gate_pass_type", data.gate_pass_type],
		["container_type", data.container_type],
		["yard", data.yard],
		["customer", data.customer],
		["project", data.project],
		["transporter", data.transporter],
		["vehicle", data.vehicle],
		["driver", data.driver],
	];
	if (data.gate_pass_type === "OUT" && data.destination) {
		checks.push(["destination", data.destination]);
	}
	return checks.some(([fieldname, value]) => value && !same_value(frm.doc[fieldname], value));
}

function apply_container_suggestion(frm, data) {
	if (!data) {
		return;
	}

	const previous_type = frm.doc.gate_pass_type;
	const next_type = data.gate_pass_type || previous_type;

	if (data.container_type) {
		set_if_changed(frm, "container_type", data.container_type);
	}
	if (data.yard) {
		set_if_changed(frm, "yard", data.yard);
	}
	if (data.project) {
		set_if_changed(frm, "project", data.project);
	} else if (data.customer) {
		set_if_changed(frm, "customer", data.customer);
	}
	if (data.transporter) {
		set_if_changed(frm, "transporter", data.transporter);
	}
	if (data.vehicle) {
		set_if_changed(frm, "vehicle", data.vehicle);
	}
	if (data.driver) {
		set_if_changed(frm, "driver", data.driver);
	}
	if (data.destination && next_type === "OUT") {
		set_if_changed(frm, "destination", data.destination);
	}

	clear_container_suggestion(frm);

	if (next_type && !same_value(previous_type, next_type)) {
		frm._fleeto_prev_gate_type = previous_type;
		frm.set_value("gate_pass_type", next_type);
	} else if (next_type === "OUT") {
		fetch_last_gate_in(frm);
	} else if (next_type === "IN") {
		clear_if_set(frm, "gate_out_time", "");
		clear_if_set(frm, "days_in_yard", 0);
		if (!frm.doc.gate_in_time) {
			frm.set_value("gate_in_time", frappe.datetime.now_datetime());
		}
		toggle_gate_fields(frm);
	}

	render_recent_container_chips(frm);
}

function render_container_suggestion(frm, data) {
	clear_container_suggestion(frm);
	if (!data || !data.container_number || is_submitted(frm)) {
		return;
	}
	if (!suggestion_has_changes(frm, data)) {
		return;
	}

	const field = frm.get_field("container_number");
	if (!field || !field.$wrapper) {
		return;
	}

	frm._fleeto_container_suggestion = data;
	const summary = frappe.utils.escape_html(build_suggestion_summary(data));
	const $box = $(`
		<div class="fleeto-container-suggestion"
			style="margin-top: 8px; padding: 8px 10px; border: 1px solid var(--border-color);
				border-radius: 6px; background: var(--bg-light-gray, #f8f8f8);">
			<div style="font-size: 12px; margin-bottom: 8px;">
				<span class="text-muted">${__("Suggested")}:</span>
				<strong>${summary}</strong>
			</div>
			<div style="display: flex; gap: 8px; flex-wrap: wrap;">
				<button type="button" class="btn btn-xs btn-primary fleeto-apply-suggestion">
					${__("Apply")}
				</button>
				<button type="button" class="btn btn-xs btn-default fleeto-keep-mine">
					${__("Keep mine")}
				</button>
			</div>
		</div>
	`);
	$box.find(".fleeto-apply-suggestion").on("click", () => {
		apply_container_suggestion(frm, frm._fleeto_container_suggestion);
	});
	$box.find(".fleeto-keep-mine").on("click", () => {
		clear_container_suggestion(frm);
	});

	const $recent = field.$wrapper.find(".fleeto-recent-containers");
	if ($recent.length) {
		$box.insertBefore($recent);
	} else {
		field.$wrapper.append($box);
	}
}

function fetch_container_suggestion(frm) {
	const container = (frm.doc.container_number || "").trim();
	if (!container || is_submitted(frm)) {
		clear_container_suggestion(frm);
		return;
	}
	if (frm._fleeto_fetching_container === container) {
		return;
	}
	frm._fleeto_fetching_container = container;

	frappe.call({
		method: "fleeto.fleeto.doctype.eir.eir.get_container_defaults",
		args: { container_number: container },
		callback(r) {
			frm._fleeto_fetching_container = null;
			const data = r.message || {};
			if (!data.container_number) {
				clear_container_suggestion(frm);
				return;
			}
			if ((frm.doc.container_number || "").trim() !== container) {
				return;
			}
			render_container_suggestion(frm, data);
		},
		error() {
			frm._fleeto_fetching_container = null;
			clear_container_suggestion(frm);
		},
	});
}

function clear_recent_container_chips(frm) {
	const field = frm.get_field("container_number");
	if (!field || !field.$wrapper) {
		return;
	}
	field.$wrapper.find(".fleeto-recent-containers").remove();
}

function render_recent_container_chips(frm) {
	clear_recent_container_chips(frm);
	if (is_submitted(frm)) {
		return;
	}

	const field = frm.get_field("container_number");
	if (!field || !field.$wrapper) {
		return;
	}

	const yard = (frm.doc.yard || "").trim();
	frappe.call({
		method: "fleeto.fleeto.doctype.eir.eir.get_recent_containers",
		args: { yard: yard, limit: 10 },
		callback(r) {
			clear_recent_container_chips(frm);
			const rows = r.message || [];
			if (!rows.length) {
				return;
			}

			const title = yard ? __("Recent at this yard") : __("Recent containers");
			const $box = $(`
				<div class="fleeto-recent-containers" style="margin-top: 8px;">
					<div class="text-muted" style="font-size: 12px; margin-bottom: 6px;">${title}</div>
					<div class="fleeto-recent-chip-list" style="display: flex; flex-wrap: wrap; gap: 6px;"></div>
				</div>
			`);
			const $list = $box.find(".fleeto-recent-chip-list");

			rows.forEach((row) => {
				const in_yard = row.suggested_type === "OUT";
				const $chip = $(`
					<button type="button" class="btn btn-xs"
						style="border-radius: 999px; border: 1px solid var(--border-color);
							background: ${in_yard ? "var(--bg-green-light, #eaf7ee)" : "var(--bg-gray, #f5f5f5)"};">
						${frappe.utils.escape_html(row.label || row.container_number)}
					</button>
				`);
				$chip.on("click", () => {
					frm._fleeto_from_waybill = false;
					frm.set_value("container_number", row.container_number);
				});
				$list.append($chip);
			});

			field.$wrapper.append($box);
		},
	});
}

function fetch_last_gate_in(frm) {
	const container = (frm.doc.container_number || "").trim();
	const yard = (frm.doc.yard || "").trim();
	if (frm.doc.gate_pass_type !== "OUT" || is_submitted(frm)) {
		return;
	}
	if (!container || !yard) {
		clear_if_set(frm, "gate_in_time", "");
		clear_if_set(frm, "days_in_yard", 0);
		return;
	}

	const request_key = `${container}::${yard}::${frm.doc.gate_out_time || ""}`;
	frm._fleeto_gate_in_request = request_key;

	frappe.call({
		method: "fleeto.fleeto.doctype.eir.eir.get_last_gate_in",
		args: {
			container_number: container,
			yard: yard,
			exclude: frm.doc.name || "",
			gate_out_time: frm.doc.gate_out_time || frappe.datetime.now_datetime(),
		},
		callback(r) {
			if (frm._fleeto_gate_in_request !== request_key) {
				return;
			}
			if (frm.doc.gate_pass_type !== "OUT") {
				return;
			}
			if ((frm.doc.container_number || "").trim() !== container) {
				return;
			}
			if ((frm.doc.yard || "").trim() !== yard) {
				return;
			}
			if (!r.message) {
				clear_if_set(frm, "gate_in_time", "");
				clear_if_set(frm, "days_in_yard", 0);
				apply_out_yard_slot(frm, null);
				return;
			}
			if (r.message.gate_in_time) {
				set_if_changed(frm, "gate_in_time", r.message.gate_in_time);
			} else {
				clear_if_set(frm, "gate_in_time", "");
			}
			if (r.message.days_in_yard != null) {
				set_if_changed(frm, "days_in_yard", r.message.days_in_yard);
			} else {
				clear_if_set(frm, "days_in_yard", 0);
			}
			if (r.message.project && !(frm.doc.project || "").trim()) {
				set_if_changed(frm, "project", r.message.project);
			} else if (r.message.customer && !(frm.doc.project || "").trim()) {
				set_if_changed(frm, "customer", r.message.customer);
			}
			apply_out_yard_slot(frm, r.message);
			suggest_stay_tariff(frm);
		},
	});
}

function fetch_customer_from_project(frm) {
	if (is_submitted(frm)) {
		return;
	}
	const project = (frm.doc.project || "").trim();
	if (!project) {
		return;
	}
	frappe.db.get_value("Project", project, "customer", (r) => {
		if ((frm.doc.project || "").trim() !== project || !r || !r.customer) {
			return;
		}
		if (r.customer !== frm.doc.customer) {
			frm.set_value("customer", r.customer);
		}
	});
}

function stay_tariff_defaults_from_eir(frm) {
	const opts = {};
	if (frm.doc.customer) {
		opts.customer = frm.doc.customer;
	}
	if (frm.doc.project) {
		opts.project = frm.doc.project;
	}
	if (frm.doc.container_type) {
		opts.container_type = frm.doc.container_type;
	}
	if (frm.doc.yard) {
		opts.yard = frm.doc.yard;
	}
	opts.valid_from = frm.doc.gate_in_time
		? String(frm.doc.gate_in_time).slice(0, 10)
		: frappe.datetime.get_today();
	return opts;
}

function suggest_stay_tariff(frm) {
	if (!frm.fields_dict.stay_tariff_link) {
		return;
	}
	if (frm.doc.gate_pass_type !== "OUT" || is_submitted(frm)) {
		return;
	}
	if (frm._fleeto_tariff_manual && (frm.doc.stay_tariff_link || "").trim()) {
		return;
	}
	const customer = (frm.doc.customer || "").trim();
	const container_type = (frm.doc.container_type || "").trim();
	const yard = (frm.doc.yard || "").trim();
	const project = (frm.doc.project || "").trim();
	if (!customer && !container_type && !yard) {
		return;
	}
	const request_key = [
		customer,
		project,
		container_type,
		yard,
		frm.doc.days_in_yard || 0,
		frm.doc.project_waybill || "",
		frm.doc.inbound_entry || "",
		frm.doc.gate_in_time || "",
	].join("::");
	frm._fleeto_suggest_tariff_request = request_key;
	frappe.call({
		method: "fleeto.fleeto.doctype.eir.eir.suggest_stay_tariff",
		args: {
			customer,
			container_type,
			yard,
			project,
			on_date: frm.doc.gate_in_time || frappe.datetime.get_today(),
			days_in_yard: frm.doc.days_in_yard || 0,
			project_waybill: frm.doc.project_waybill || "",
			inbound_entry: frm.doc.inbound_entry || "",
		},
		callback(r) {
			if (frm._fleeto_suggest_tariff_request !== request_key) {
				return;
			}
			if (frm.doc.gate_pass_type !== "OUT" || is_submitted(frm)) {
				return;
			}
			if (frm._fleeto_tariff_manual && (frm.doc.stay_tariff_link || "").trim()) {
				return;
			}
			const name = r.message && r.message.name;
			if (!name) {
				if ((frm.doc.stay_tariff_link || "").trim()) {
					frm._fleeto_suggesting_tariff = 1;
					frm.set_value("stay_tariff_link", "");
					frm._fleeto_suggesting_tariff = 0;
				}
				return;
			}
			if ((frm.doc.stay_tariff_link || "").trim() === name) {
				return;
			}
			frm._fleeto_suggesting_tariff = 1;
			frm.set_value("stay_tariff_link", name).then(() => {
				frm._fleeto_suggesting_tariff = 0;
				frm._fleeto_tariff_manual = 0;
			});
		},
	});
}
