frappe.ui.form.on("EIR", {
	setup(frm) {
		frm.set_query("yard", () => ({
			filters: { is_group: 0 },
		}));
		frm.set_query("destination", () => {
			const filters = { is_group: 0 };
			if (frm.doc.yard) {
				filters.name = ["!=", frm.doc.yard];
			}
			return { filters };
		});
		frm.set_query("container_number", () => ({
			query: "fleeto.fleeto.doctype.eir.eir.container_number_query",
		}));
		frm.set_df_property(
			"container_number",
			"description",
			__("Search by container, type, or yard. In yard → use OUT; Not in yard → use IN.")
		);
	},

	onload(frm) {
		frm._fleeto_from_waybill = Boolean(frm.doc.project_waybill);
		frm._fleeto_prev_gate_type = frm.doc.gate_pass_type || null;
		const container_field = frm.get_field("container_number");
		if (container_field && container_field.df) {
			container_field.df.ignore_link_validation = 1;
		}
	},

	refresh(frm) {
		toggle_waybill_field(frm);
		toggle_gate_fields(frm);
		frm._fleeto_prev_gate_type = frm.doc.gate_pass_type || frm._fleeto_prev_gate_type;
		const container_field = frm.get_field("container_number");
		if (container_field && container_field.df) {
			container_field.df.ignore_link_validation = 1;
		}
		render_recent_container_chips(frm);
		setup_out_to_in_button(frm);
		setup_in_to_out_button(frm);
		if (frm.doc.gate_pass_type === "OUT" && !is_submitted(frm) && !frm.doc.gate_in_time) {
			fetch_last_gate_in(frm);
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
		render_recent_container_chips(frm);
		if (frm.doc.gate_pass_type === "OUT" && !is_submitted(frm)) {
			fetch_last_gate_in(frm);
		}
		setup_out_to_in_button(frm);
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
		if (is_submitted(frm)) {
			toggle_gate_fields(frm);
			return;
		}
		const previous_type = frm._fleeto_prev_gate_type;
		frm._fleeto_prev_gate_type = frm.doc.gate_pass_type;
		sync_gate_times(frm, { previous_type });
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
			return;
		}
		if (frm._fleeto_from_waybill && frm.doc.project_waybill) {
			clear_container_suggestion(frm);
			if (frm.doc.gate_pass_type === "OUT") {
				fetch_last_gate_in(frm);
			}
			return;
		}
		fetch_container_suggestion(frm);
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
			if (waybill_doc.customer && !frm.doc.customer) {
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
		});
	},
});

function is_submitted(frm) {
	return cint(frm.doc.docstatus) > 0;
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
}

function toggle_waybill_field(frm) {
	const has_waybill = Boolean(frm.doc.project_waybill);
	frm.set_df_property("project_waybill", "hidden", has_waybill ? 0 : 1);
	frm.set_df_property("project_waybill", "read_only", 1);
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
	if (data.customer) {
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
		},
	});
}
