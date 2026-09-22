frappe.ui.form.on("EIR", {
	setup(frm) {
		frm.set_query("yard", () => ({
			filters: { is_group: 0 },
		}));
	},

	onload(frm) {
		frm._fleeto_from_waybill = Boolean(frm.doc.project_waybill);
	},

	refresh(frm) {
		toggle_waybill_field(frm);
		toggle_gate_fields(frm);
		ensure_container_data_field(frm);
		if (
			frm.doc.gate_pass_type === "OUT" &&
			!is_submitted(frm) &&
			!frm.doc.gate_in_time
		) {
			fetch_last_gate_in(frm);
		}
	},

	gate_pass_type(frm) {
		if (frm.doc.gate_pass_type === "IN") {
			if (!frm.doc.gate_in_time) {
				frm.set_value("gate_in_time", frappe.datetime.now_datetime());
			}
			frm.set_value("gate_out_time", "");
			frm.set_value("days_in_yard", 0);
		} else if (frm.doc.gate_pass_type === "OUT") {
			frm.set_value("gate_in_time", "");
			frm.set_value("days_in_yard", 0);
			if (!frm.doc.gate_out_time) {
				frm.set_value("gate_out_time", frappe.datetime.now_datetime());
			}
			fetch_last_gate_in(frm);
		}
		toggle_gate_fields(frm);
	},

	gate_out_time(frm) {
		if (frm.doc.gate_pass_type === "OUT" && !is_submitted(frm)) {
			fetch_last_gate_in(frm);
		}
	},

	container_number(frm) {
		if (frm.doc.gate_pass_type === "OUT" && !is_submitted(frm)) {
			fetch_last_gate_in(frm);
		}
	},

	yard(frm) {
		if (frm.doc.gate_pass_type === "OUT" && !is_submitted(frm)) {
			fetch_last_gate_in(frm);
		}
	},

	project_waybill(frm) {
		toggle_waybill_field(frm);

		if (!frm.doc.project_waybill) {
			ensure_container_data_field(frm);
			return;
		}

		frappe.model.with_doc("Project Waybill", frm.doc.project_waybill, () => {
			const waybill_doc = frappe.model.get_doc("Project Waybill", frm.doc.project_waybill);
			if (waybill_doc.customer && !frm.doc.customer) {
				frm.set_value("customer", waybill_doc.customer);
			}

			if (waybill_doc.containers && waybill_doc.containers.length > 0) {
				const container_options = [""];
				waybill_doc.containers.forEach((row) => {
					if (row.container_number) {
						container_options.push(row.container_number);
					}
				});
				frm.set_df_property("container_number", "options", container_options.join("\n"));
				if (container_options.length === 2) {
					frm.set_value("container_number", container_options[1]);
					const match = waybill_doc.containers.find(
						(r) => r.container_number === container_options[1]
					);
					if (match && match.container_type) {
						frm.set_value("container_type", match.container_type);
					}
				}
			} else {
				frappe.msgprint(__("No containers on this Project Waybill."));
				ensure_container_data_field(frm);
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
}

function ensure_container_data_field(frm) {
	if (!frm.doc.project_waybill) {
		frm.set_df_property("container_number", "options", "");
	}
}

function same_value(a, b) {
	if (a == null && (b == null || b === "")) return true;
	if (b == null && (a == null || a === "")) return true;
	return String(a) === String(b);
}

function set_if_changed(frm, fieldname, value) {
	if (same_value(frm.doc[fieldname], value)) {
		return;
	}
	frm.set_value(fieldname, value);
}

function fetch_last_gate_in(frm) {
	const container = (frm.doc.container_number || "").trim();
	const yard = (frm.doc.yard || "").trim();
	if (frm.doc.gate_pass_type !== "OUT" || is_submitted(frm)) {
		return;
	}
	if (!container || !yard) {
		set_if_changed(frm, "gate_in_time", "");
		set_if_changed(frm, "days_in_yard", 0);
		return;
	}

	frappe.call({
		method: "fleeto.fleeto.doctype.eir.eir.get_last_gate_in",
		args: {
			container_number: container,
			yard: yard,
			exclude: frm.doc.name || "",
			gate_out_time: frm.doc.gate_out_time || frappe.datetime.now_datetime(),
		},
		callback(r) {
			if (!r.message) {
				set_if_changed(frm, "gate_in_time", "");
				set_if_changed(frm, "days_in_yard", 0);
				return;
			}
			if (r.message.gate_in_time) {
				set_if_changed(frm, "gate_in_time", r.message.gate_in_time);
			}
			if (r.message.days_in_yard != null) {
				set_if_changed(frm, "days_in_yard", r.message.days_in_yard);
			}
		},
	});
}
