frappe.ui.form.on("Inbound Entry", {
	setup(frm) {
		frm.set_query("agent", () => ({
			filters: {
				customer_group: "Agent",
			},
		}));
	},
	onload(frm) {
		setup_container_link_validation(frm);
	},
	refresh(frm) {
		if (frm.fields_dict.container_qty) {
			const locked = cint(frm.doc.docstatus) === 2;
			frm.set_df_property("container_qty", "read_only", locked ? 1 : 0);
			frm.set_df_property("container_type", "read_only", locked ? 1 : 0);
		}
		if ((frm.doc.container_type || "").trim() && !frm._inbound_type_reset) {
			frm.doc.container_type = "";
			frm.refresh_field("container_type");
		}
		setup_container_link_validation(frm);
		setup_container_status_colors(frm);
		update_inbound_summary(frm);
		setup_container_action_buttons(frm);
		setup_create_in_eir_button(frm);
	},
	eta(frm) {
		update_inbound_summary(frm);
	},
	container_qty(frm) {
		if (frm._inbound_qty_sync || cint(frm.doc.docstatus) === 2) {
			return;
		}
		populate_inbound_containers(frm);
	},
	container_type(frm) {
		if (frm._inbound_type_reset || cint(frm.doc.docstatus) === 2) {
			return;
		}
		const chosen = (frm.doc.container_type || "").trim();
		if (!chosen) {
			return;
		}
		open_inbound_assign_dialog(frm, chosen);
		frm._inbound_type_reset = 1;
		frm.set_value("container_type", "").then(() => {
			frm._inbound_type_reset = 0;
		});
	},
	containers_add(frm) {
		setup_container_link_validation(frm);
		sync_inbound_qty_from_rows(frm);
		update_inbound_summary(frm);
	},
	containers_remove(frm) {
		sync_inbound_qty_from_rows(frm);
		update_inbound_summary(frm);
	},
});

function setup_container_link_validation(frm) {
	const field = frm.get_field("containers");
	if (!field || !field.grid) {
		return;
	}
	const locked = cint(frm.doc.docstatus) > 0;
	field.grid.update_docfield_property("container_number", "ignore_link_validation", 1);
	frm.set_df_property("containers", "cannot_add_rows", locked ? 1 : 0);
	frm.set_df_property("containers", "cannot_delete_rows", locked ? 1 : 0);
	set_expected_container_type_editable(frm);
	const df = frappe.meta.get_docfield("Inbound Container", "container_number", frm.doc.name);
	if (df) {
		df.ignore_link_validation = 1;
	}
	setup_container_create_override(frm);
}

function set_expected_container_type_editable(frm) {
	const field = frm.get_field("containers");
	if (!field || !field.grid) {
		return;
	}
	if (!field.grid.__fleeto_type_editable_patched) {
		field.grid.__fleeto_type_editable_patched = true;
		const grid = field.grid;
		const original_refresh = grid.refresh.bind(grid);
		grid.refresh = function (...args) {
			const result = original_refresh(...args);
			apply_expected_container_type_editable(frm);
			return result;
		};
	}
	apply_expected_container_type_editable(frm);
}

function apply_expected_container_type_editable(frm) {
	const field = frm.get_field("containers");
	if (!field || !field.grid) {
		return;
	}
	const cancelled = cint(frm.doc.docstatus) === 2;
	(field.grid.grid_rows || []).forEach((row) => {
		if (!row || !row.doc) {
			return;
		}
		const editable = !cancelled && (row.doc.status || "Expected").trim() === "Expected";
		["size", "type"].forEach((fieldname) => {
			const df = (row.docfields || []).find((item) => item.fieldname === fieldname);
			if (df) {
				df.read_only = editable ? 0 : 1;
			}
			const control = row.on_grid_fields_dict && row.on_grid_fields_dict[fieldname];
			if (control) {
				control.df.read_only = editable ? 0 : 1;
				control.refresh();
			}
			if (row.grid_form && row.grid_form.fields_dict && row.grid_form.fields_dict[fieldname]) {
				row.grid_form.set_df_property(fieldname, "read_only", editable ? 0 : 1);
			}
		});
	});
}

const CONTAINER_STATUS_COLORS = {
	Expected: "blue",
	Received: "green",
	Expired: "orange",
	Cancelled: "red",
	Removed: "gray",
};

function get_inbound_counts(frm) {
	let received = 0;
	let remaining = 0;
	let expired = 0;
	let cancelled = 0;
	let removed = 0;
	(frm.doc.containers || []).forEach((row) => {
		const status = (row.status || "Expected").trim();
		if (status === "Received") {
			received += 1;
		} else if (status === "Expired") {
			expired += 1;
		} else if (status === "Cancelled") {
			cancelled += 1;
		} else if (status === "Removed") {
			removed += 1;
		} else {
			remaining += 1;
		}
	});
	return { received, remaining, expired, cancelled, removed };
}

function get_days_left(eta) {
	if (!eta) {
		return null;
	}
	const eta_day = moment(eta).startOf("day");
	const today = moment().startOf("day");
	return eta_day.diff(today, "days");
}

function update_inbound_summary(frm) {
	const { received, remaining, removed } = get_inbound_counts(frm);
	frm.doc.received_count = received;
	frm.doc.remaining_count = remaining;
	refresh_inbound_indicator(frm);
	const days_left = get_days_left(frm.doc.eta);

	let days_label = __("No E.T.A.");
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
	frm.dashboard.add_indicator(__("Received: {0}", [received]), "green");
	frm.dashboard.add_indicator(__("Remaining: {0}", [remaining]), "blue");
	if (removed) {
		frm.dashboard.add_indicator(__("Removed: {0}", [removed]), "gray");
	}
	frm.dashboard.add_indicator(days_label, days_color);
	load_inbound_issue_stats(frm);
}

function refresh_inbound_indicator(frm) {
	const settings = frappe.listview_settings["Inbound Entry"];
	if (!settings || typeof settings.get_indicator !== "function" || !frm.page) {
		return;
	}
	const indicator = settings.get_indicator(frm.doc);
	if (indicator) {
		frm.page.set_indicator(indicator[0], indicator[1]);
	}
}

function load_inbound_issue_stats(frm) {
	setup_inbound_issue_row_paint(frm);
	if (frm.is_new() || !frm.doc.name) {
		frm._fleeto_inbound_issues = {};
		paint_inbound_issue_rows(frm);
		return;
	}
	const req = (frm._fleeto_inbound_issues_req || 0) + 1;
	frm._fleeto_inbound_issues_req = req;
	frappe.call({
		method: "fleeto.fleeto.doctype.inbound_entry.inbound_entry.get_inbound_container_issues",
		args: { inbound_entry: frm.doc.name },
		callback(r) {
			if (frm._fleeto_inbound_issues_req !== req) {
				return;
			}
			const data = r.message || {};
			const issues = data.issues || [];
			frm._fleeto_inbound_issues = {};
			issues.forEach((row) => {
				frm._fleeto_inbound_issues[(row.container_number || "").trim().toUpperCase()] =
					row.issue_text || "";
			});
			if (issues.length) {
				frm.dashboard.add_indicator(__("Issues: {0}", [issues.length]), "red");
				const shown = issues.slice(0, 8);
				const lines = shown
					.map(
						(row) =>
							`<div><strong>${frappe.utils.escape_html(
								row.container_number
							)}</strong> — ${frappe.utils.escape_html(row.issue_text)}</div>`
					)
					.join("");
				const more =
					issues.length > shown.length
						? `<div class="text-muted">${__("…and {0} more", [
								issues.length - shown.length,
						  ])}</div>`
						: "";
				frm.dashboard.set_headline(
					`<div style="margin-top:4px;">
						<div style="margin-bottom:4px;"><strong>${__("Cannot create IN EIR")}</strong>
						<a href="#" class="fleeto-inbound-issues-link" style="margin-left:8px;">${__("View all")}</a></div>
						${lines}${more}
					</div>`
				);
				frm._fleeto_inbound_issue_rows = issues;
				const $msg =
					(frm.layout && frm.layout.message) ||
					(frm.$wrapper && frm.$wrapper.find(".form-message-container"));
				if ($msg && $msg.length) {
					$msg.off("click.fleeto_inbound_issues").on(
						"click.fleeto_inbound_issues",
						".fleeto-inbound-issues-link",
						(e) => {
							e.preventDefault();
							show_inbound_issues_dialog(frm._fleeto_inbound_issue_rows || []);
						}
					);
				}
			}
			paint_inbound_issue_rows(frm);
		},
	});
}

function show_inbound_issues_dialog(issues) {
	const html = (issues || [])
		.map(
			(row) =>
				`<tr>
					<td>${frappe.utils.escape_html(row.container_number)}</td>
					<td>${frappe.utils.escape_html(row.size || "")}</td>
					<td>${frappe.utils.escape_html(row.issue_text || "")}</td>
				</tr>`
		)
		.join("");
	frappe.msgprint({
		title: __("Containers with IN EIR issues"),
		indicator: "red",
		message: `<table class="table table-bordered table-condensed" style="margin:0;">
			<thead><tr>
				<th>${__("Container")}</th>
				<th>${__("Item Code")}</th>
				<th>${__("Issue")}</th>
			</tr></thead>
			<tbody>${html}</tbody>
		</table>`,
	});
}

function setup_container_status_colors(frm) {
	const meta_df =
		frappe.meta.docfield_map["Inbound Container"] &&
		frappe.meta.docfield_map["Inbound Container"].status;
	if (meta_df) {
		meta_df.formatter = (value) => {
			const status = (value || "").trim();
			if (!status) {
				return "";
			}
			const color = CONTAINER_STATUS_COLORS[status] || "gray";
			return `<span class="indicator-pill ${color} ellipsis">
				<span class="ellipsis">${frappe.utils.escape_html(__(status))}</span>
			</span>`;
		};
	}
	const field = frm.get_field("containers");
	if (field && field.grid) {
		field.grid.debounced_refresh && field.grid.debounced_refresh();
	}
	setup_inbound_issue_row_paint(frm);
}

function ensure_inbound_issue_styles() {
	if (document.getElementById("fleeto-inbound-issue-style")) {
		return;
	}
	const style = document.createElement("style");
	style.id = "fleeto-inbound-issue-style";
	style.textContent = `
		.grid-row.fleeto-inbound-issue {
			background-color: var(--red-50, #fff5f5) !important;
		}
		.grid-row.fleeto-inbound-issue [data-fieldname="container_number"] .static-area {
			color: var(--red-600, #c53030);
			font-weight: 600;
		}
		.fleeto-issue-badge {
			margin-left: 6px;
			vertical-align: middle;
		}
	`;
	document.head.appendChild(style);
}

function setup_inbound_issue_row_paint(frm) {
	ensure_inbound_issue_styles();
	const field = frm.get_field("containers");
	if (!field || !field.grid) {
		return;
	}
	const grid = field.grid;
	if (grid.__fleeto_issue_paint_patched) {
		return;
	}
	grid.__fleeto_issue_paint_patched = true;
	const original_refresh = grid.refresh.bind(grid);
	grid.refresh = function (...args) {
		const result = original_refresh(...args);
		setTimeout(() => paint_inbound_issue_rows(frm), 0);
		return result;
	};
}

function paint_inbound_issue_rows(frm) {
	const field = frm.get_field("containers");
	if (!field || !field.grid) {
		return;
	}
	const issues = frm._fleeto_inbound_issues || {};
	(field.grid.grid_rows || []).forEach((grid_row) => {
		if (!grid_row || !grid_row.wrapper) {
			return;
		}
		const container = ((grid_row.doc && grid_row.doc.container_number) || "")
			.trim()
			.toUpperCase();
		const issue = container ? issues[container] : "";
		grid_row.wrapper.toggleClass("fleeto-inbound-issue", Boolean(issue));
		grid_row.wrapper.find(".fleeto-issue-badge").remove();
		if (!issue) {
			grid_row.wrapper.removeAttr("title");
			return;
		}
		grid_row.wrapper.attr("title", issue);
		const $static = grid_row.wrapper.find('[data-fieldname="container_number"] .static-area');
		if ($static.length) {
			$static.append(
				`<span class="fleeto-issue-badge indicator-pill red ellipsis"><span class="ellipsis">${__(
					"Issue"
				)}</span></span>`
			);
		}
	});
}

frappe.ui.form.on("Inbound Container", {
	container_number(frm, cdt, cdn) {
		handle_container_number(frm, cdt, cdn);
	},
	size(frm) {
		update_inbound_summary(frm);
	},
	status(frm) {
		update_inbound_summary(frm);
	},
});

const CONTAINER_SIZES = ["20DC", "40DC", "20HC", "40HC"];

function inbound_row_is_expected(row) {
	return (row.status || "Expected").trim() === "Expected";
}

function last_expected_index(rows, predicate) {
	return rows.map((row) => inbound_row_is_expected(row) && predicate(row)).lastIndexOf(true);
}

function sync_inbound_qty_from_rows(frm) {
	if (frm._inbound_populating || !frm.fields_dict.container_qty) {
		return;
	}
	const length = (frm.doc.containers || []).length;
	if (cint(frm.doc.container_qty) === length) {
		return;
	}
	frm._inbound_qty_sync = 1;
	frm.set_value("container_qty", length).then(() => {
		frm._inbound_qty_sync = 0;
	});
}

function populate_inbound_containers(frm) {
	if (frm._inbound_populating || cint(frm.doc.docstatus) === 2) {
		return;
	}
	const qty = cint(frm.doc.container_qty);
	const rows = frm.doc.containers || [];
	const before = rows.length;
	frm._inbound_populating = 1;
	while (rows.length > qty) {
		let idx = last_expected_index(
			rows,
			(row) => !(row.container_number || "").trim() && !(row.size || "").trim()
		);
		if (idx === -1) {
			idx = last_expected_index(rows, (row) => !(row.container_number || "").trim());
		}
		if (idx === -1) {
			idx = last_expected_index(rows, () => true);
		}
		if (idx === -1) {
			break;
		}
		frappe.model.clear_doc(rows[idx].doctype, rows[idx].name);
		rows.splice(idx, 1);
	}
	while (rows.length < qty) {
		const row = frm.add_child("containers");
		row.container_number = "";
		row.size = "";
		row.status = "Expected";
	}
	frm.refresh_field("containers");
	setup_container_link_validation(frm);
	update_inbound_summary(frm);
	frm._inbound_populating = 0;
	if (rows.length !== qty) {
		frm._inbound_qty_sync = 1;
		frm.set_value("container_qty", rows.length).then(() => {
			frm._inbound_qty_sync = 0;
		});
		frappe.msgprint(
			__("Container Qty stays at {0}. Received rows stay on the inbound.", [rows.length])
		);
		return;
	}
	if (qty > before) {
		open_inbound_assign_dialog(frm, frm.doc.container_type);
	}
}

function open_inbound_assign_dialog(frm, preset_type) {
	const rows = frm.doc.containers || [];
	if (!rows.length || cint(frm.doc.docstatus) === 2) {
		return;
	}
	const open_rows = rows.filter((row) => (row.status || "").trim() !== "Received");
	const unassigned = open_rows.filter((row) => !(row.size || "").trim());
	const type_df = frm.fields_dict.container_type && frm.fields_dict.container_type.df;
	const dialog = new frappe.ui.Dialog({
		title: __("Assign Container Type"),
		fields: [
			{
				fieldtype: "HTML",
				options: `<div class="text-muted" style="margin-bottom:10px">
					${__("Total rows")}: <b>${rows.length}</b> &nbsp;|&nbsp;
					${__("Not yet assigned")}: <b>${unassigned.length}</b></div>`,
			},
			{
				fieldname: "container_type",
				fieldtype: (type_df && type_df.fieldtype) || "Select",
				options: (type_df && type_df.options) || `\n${CONTAINER_SIZES.join("\n")}`,
				label: __("Container Type"),
				default: preset_type,
				reqd: 1,
			},
			{
				fieldname: "apply_to",
				fieldtype: "Select",
				label: __("Apply To"),
				options: "Specific Number of Rows\nAll Rows",
				default: "Specific Number of Rows",
			},
			{
				fieldname: "row_count",
				fieldtype: "Int",
				label: __("Number of Rows"),
				default: unassigned.length || 1,
				depends_on: "eval:doc.apply_to=='Specific Number of Rows'",
				mandatory_depends_on: "eval:doc.apply_to=='Specific Number of Rows'",
			},
			{
				fieldname: "only_unassigned",
				fieldtype: "Check",
				label: __("Use only rows without a type"),
				default: unassigned.length ? 1 : 0,
				depends_on: "eval:doc.apply_to=='Specific Number of Rows'",
			},
		],
		primary_action_label: __("Apply"),
		primary_action(values) {
			let targets;
			if (values.apply_to === "All Rows") {
				targets = open_rows;
			} else {
				const pool = values.only_unassigned ? unassigned : open_rows;
				const count = cint(values.row_count);
				if (count < 1 || count > pool.length) {
					frappe.msgprint(__("Enter a number between 1 and {0}", [pool.length]));
					return;
				}
				targets = pool.slice(0, count);
			}
			targets.forEach((row) => {
				row.size = values.container_type;
			});
			frm._inbound_type_reset = 1;
			frm.doc.container_type = "";
			frm.refresh_field("container_type");
			frm._inbound_type_reset = 0;
			frm.dirty();
			frm.refresh_field("containers");
			update_inbound_summary(frm);
			dialog.hide();
		},
	});
	dialog.show();
}

function handle_container_number(frm, cdt, cdn) {
	if (cint(frm.doc.docstatus) > 0) {
		return;
	}
	const row = locals[cdt][cdn];
	const container = (row.container_number || "").trim();
	if (!container) {
		update_inbound_summary(frm);
		return;
	}
	frappe.db.get_value("Serial No", container, "item_code").then((r) => {
		const current = locals[cdt][cdn];
		if (!current || (current.container_number || "").trim() !== container) {
			return;
		}
		const item = (((r && r.message) || {}).item_code || "").trim();
		if (CONTAINER_SIZES.includes(item)) {
			frappe.model.set_value(cdt, cdn, "size", item);
		}
		update_inbound_summary(frm);
	});
}

function setup_container_create_override(frm) {
	const field = frm.get_field("containers");
	if (!field || !field.grid) {
		return;
	}
	const grid = field.grid;

	const patch_control = (control) => {
		if (!control || control.__fleeto_serial_create_patched) {
			return;
		}
		control.__fleeto_serial_create_patched = true;
		control.new_doc = function () {
			frappe.show_alert({
				message: __(
					"Type the new container number, select Item Code, then Save. Serial Nos are created automatically."
				),
				indicator: "blue",
			});
			if (this.$input) {
				this.$input.trigger("focus");
			}
			return false;
		};
	};

	const patch_rows = () => {
		(grid.grid_rows || []).forEach((row) => {
			if (row.on_grid_fields_dict && row.on_grid_fields_dict.container_number) {
				patch_control(row.on_grid_fields_dict.container_number);
			}
			if (
				row.grid_form &&
				row.grid_form.fields_dict &&
				row.grid_form.fields_dict.container_number
			) {
				patch_control(row.grid_form.fields_dict.container_number);
			}
		});
	};

	patch_rows();
	if (!grid.__fleeto_serial_create_refresh_patched) {
		grid.__fleeto_serial_create_refresh_patched = true;
		const original_refresh = grid.refresh.bind(grid);
		grid.refresh = function (...args) {
			const result = original_refresh(...args);
			patch_rows();
			return result;
		};
	}
}

frappe.ui.form.SerialNoQuickEntryForm = class SerialNoQuickEntryForm extends (
	frappe.ui.form.QuickEntryForm
) {
	setup() {
		const link = frappe._from_link;
		const frm = (link && link.frm) || cur_frm;
		if (
			frm &&
			frm.doctype === "Inbound Entry" &&
			link &&
			link.df &&
			link.df.fieldname === "container_number"
		) {
			frappe.quick_entry = null;
			frappe._from_link = null;
			frappe.route_options = {};
			frappe.show_alert({
				message: __(
					"Type the new container number, select Item Code, then Save. Serial Nos are created automatically."
				),
				indicator: "blue",
			});
			return Promise.resolve(this);
		}
		return super.setup();
	}
};

function setup_container_action_buttons(frm) {
	["Add Containers", "Remove Empty Rows", "Remove Containers", "Restore Removed"].forEach((label) => {
		frm.remove_custom_button(__(label), __("Containers"));
	});
	if (cint(frm.doc.docstatus) === 2) {
		return;
	}

	frm.add_custom_button(
		__("Remove Empty Rows"),
		() => remove_empty_container_rows(frm),
		__("Containers")
	);
	if (frm.is_new()) {
		return;
	}

	frm.add_custom_button(
		__("Remove Containers"),
		() => open_remove_containers_dialog(frm),
		__("Containers")
	);
	frm.add_custom_button(
		__("Restore Removed"),
		() => open_restore_containers_dialog(frm),
		__("Containers")
	);
}

function remove_empty_container_rows(frm) {
	const rows = frm.doc.containers || [];
	const empty = rows.filter((row) => !(row.container_number || "").trim());
	if (!empty.length) {
		frappe.msgprint(__("No rows without a container number."));
		return;
	}
	frm._inbound_populating = 1;
	empty.forEach((row) => {
		frappe.model.clear_doc(row.doctype, row.name);
	});
	frm._inbound_populating = 0;
	frm.refresh_field("containers");
	sync_inbound_qty_from_rows(frm);
	setup_container_link_validation(frm);
	update_inbound_summary(frm);
	if (frm.is_new()) {
		frm.dirty();
		return;
	}
	frm.save();
}

function open_remove_containers_dialog(frm) {
	frappe.call({
		method: "fleeto.fleeto.doctype.inbound_entry.inbound_entry.get_inbound_container_actions",
		args: { inbound_entry: frm.doc.name },
		freeze: true,
		callback(r) {
			const removable = (r.message || {}).removable || [];
			if (!removable.length) {
				frappe.msgprint(__("No Expected containers available to remove."));
				return;
			}
			const fields = [
				{
					fieldname: "reason",
					label: __("Reason"),
					fieldtype: "Small Text",
				},
				{
					fieldname: "help",
					fieldtype: "HTML",
					options: `<p class="text-muted">${__(
						"Removed containers stay on this Inbound for history and can be restored later."
					)}</p>`,
				},
			];
			removable.forEach((row, idx) => {
				fields.push({
					fieldname: `c_${idx}`,
					label: `${row.container_number}${row.size ? ` · ${row.size}` : ""}`,
					fieldtype: "Check",
					default: 0,
				});
			});
			const dialog = new frappe.ui.Dialog({
				title: __("Remove Containers"),
				fields,
				primary_action_label: __("Remove"),
				primary_action(values) {
					const selected = [];
					removable.forEach((row, idx) => {
						if (cint(values[`c_${idx}`])) {
							selected.push(row.container_number);
						}
					});
					if (!selected.length) {
						frappe.msgprint(__("Select at least one container."));
						return;
					}
					dialog.hide();
					frappe.call({
						method: "fleeto.fleeto.doctype.inbound_entry.inbound_entry.remove_inbound_containers",
						args: {
							inbound_entry: frm.doc.name,
							containers: selected,
							reason: values.reason || "",
						},
						freeze: true,
						callback() {
							frappe.show_alert({
								message: __("Removed {0} container(s)", [selected.length]),
								indicator: "orange",
							});
							frm.reload_doc();
						},
					});
				},
			});
			dialog.show();
		},
	});
}

function open_restore_containers_dialog(frm) {
	frappe.call({
		method: "fleeto.fleeto.doctype.inbound_entry.inbound_entry.get_inbound_container_actions",
		args: { inbound_entry: frm.doc.name },
		freeze: true,
		callback(r) {
			const restorable = (r.message || {}).restorable || [];
			if (!restorable.length) {
				frappe.msgprint(__("No removed containers to restore."));
				return;
			}
			const fields = [
				{
					fieldname: "help",
					fieldtype: "HTML",
					options: `<p class="text-muted">${__(
						"Restore puts the container back as Expected on this Inbound."
					)}</p>`,
				},
			];
			restorable.forEach((row, idx) => {
				const meta = [];
				if (row.size) {
					meta.push(row.size);
				}
				if (row.removed_on) {
					meta.push(frappe.datetime.str_to_user(row.removed_on));
				}
				if (row.removal_reason) {
					meta.push(row.removal_reason);
				}
				fields.push({
					fieldname: `c_${idx}`,
					label: `${row.container_number}${meta.length ? ` · ${meta.join(" · ")}` : ""}`,
					fieldtype: "Check",
					default: 0,
				});
			});
			const dialog = new frappe.ui.Dialog({
				title: __("Restore Removed"),
				fields,
				primary_action_label: __("Restore"),
				primary_action(values) {
					const selected = [];
					restorable.forEach((row, idx) => {
						if (cint(values[`c_${idx}`])) {
							selected.push(row.container_number);
						}
					});
					if (!selected.length) {
						frappe.msgprint(__("Select at least one container."));
						return;
					}
					dialog.hide();
					frappe.call({
						method: "fleeto.fleeto.doctype.inbound_entry.inbound_entry.restore_inbound_containers",
						args: {
							inbound_entry: frm.doc.name,
							containers: selected,
						},
						freeze: true,
						callback() {
							frappe.show_alert({
								message: __("Restored {0} container(s)", [selected.length]),
								indicator: "green",
							});
							frm.reload_doc();
						},
					});
				},
			});
			dialog.show();
		},
	});
}

function setup_create_in_eir_button(frm) {
	frm.remove_custom_button(__("Create IN EIR"));
	if (frm.is_new() || cint(frm.doc.docstatus) !== 1) {
		return;
	}
	frm.add_custom_button(__("Create IN EIR"), () => {
		open_create_in_eir_dialog(frm);
	});
}

const INBOUND_DAMAGE_LOCATIONS = [
	"DOOR SIDE",
	"RIGHT SIDE",
	"FRONT SIDE",
	"LEFT SIDE",
	"ROOF / TOP",
	"FLOOR",
	"INTERIOR",
	"UNDER SIDE",
	"EXTERIOR",
];

const INBOUND_DAMAGE_TYPES = [
	"BROKEN",
	"LOOSE",
	"CUT",
	"DENT/BENT",
	"DIRTY",
	"FROZEN",
	"HOLED",
	"LEAK",
	"RUSTY",
	"LABELS",
	"NAILS",
	"MISSING",
	"OIL STAINS",
];

function toggle_dialog_damage_fields(dialog) {
	if (!dialog || !dialog.fields_dict) {
		return;
	}
	const condition = ((dialog.get_value && dialog.get_value("condition")) || "Sound").trim();
	const damaged = condition === "Damaged";
	if (dialog.fields_dict.damage_toolbar) {
		dialog.set_df_property("damage_toolbar", "hidden", damaged ? 0 : 1);
		if (damaged) {
			dialog.fields_dict.damage_toolbar.$wrapper.html(`
				<div style="margin:0 0 8px;">
					<button type="button" class="btn btn-sm btn-primary fleeto-add-damage">
						${__("Add Damage")}
					</button>
					<span class="text-muted" style="margin-left:8px;font-size:12px;">
						${__("Use the picker to add Location + Damage Type rows.")}
					</span>
				</div>
			`);
			dialog.fields_dict.damage_toolbar.$wrapper
				.find(".fleeto-add-damage")
				.off("click")
				.on("click", () => open_inbound_damage_selection_dialog(dialog));
		}
	}
	if (dialog.fields_dict.damage_details) {
		dialog.set_df_property("damage_details", "hidden", damaged ? 0 : 1);
	}
	if (!damaged && dialog.fields_dict.damage_details && dialog.fields_dict.damage_details.grid) {
		dialog.fields_dict.damage_details.df.data = [];
		dialog.fields_dict.damage_details.grid.refresh();
	}
	if (damaged && dialog._fleeto_opened_damage_picker !== true) {
		dialog._fleeto_opened_damage_picker = true;
		open_inbound_damage_selection_dialog(dialog);
	}
	if (!damaged) {
		dialog._fleeto_opened_damage_picker = false;
	}
}

function open_inbound_damage_selection_dialog(parent_dialog) {
	let selected_location = null;
	let selected_type = null;
	const option_btn = (value, group) =>
		`<button type="button" class="btn btn-default fleeto-damage-opt" data-group="${group}" data-value="${frappe.utils.escape_html(
			value
		)}" style="display:block;width:100%;margin:0 0 6px;text-align:left;">
			${frappe.utils.escape_html(value)}
		</button>`;

	const dialog = new frappe.ui.Dialog({
		title: __("Damage Selection"),
		size: "large",
		fields: [
			{ fieldname: "picker", fieldtype: "HTML" },
			{
				fieldname: "photo",
				label: __("Photo"),
				fieldtype: "Attach Image",
			},
			{
				fieldname: "notes",
				label: __("Notes"),
				fieldtype: "Small Text",
			},
		],
		primary_action_label: __("Add"),
		primary_action(values) {
			if (!selected_location || !selected_type) {
				frappe.msgprint(__("Select Location and Damage Type."));
				return;
			}
			const grid =
				parent_dialog.fields_dict.damage_details &&
				parent_dialog.fields_dict.damage_details.grid;
			if (!grid) {
				return;
			}
			const data = grid.get_data() || [];
			const add_row = () => {
				data.push({
					location: selected_location,
					damage_type: selected_type,
					notes: ((values && values.notes) || "").trim(),
					photo: ((values && values.photo) || "").trim(),
				});
				parent_dialog.fields_dict.damage_details.df.data = data;
				grid.refresh();
				frappe.show_alert({
					message: __("Added {0} · {1}", [selected_location, selected_type]),
					indicator: "green",
				});
				selected_location = null;
				selected_type = null;
				dialog.set_value("photo", "");
				dialog.set_value("notes", "");
				paint();
			};
			const existing = data.some((row) => {
				return (
					(row.location || "").trim() === selected_location &&
					(row.damage_type || "").trim() === selected_type
				);
			});
			if (existing) {
				frappe.confirm(
					__("Damage already added: {0} · {1}. Add again?", [
						selected_location,
						selected_type,
					]),
					() => add_row()
				);
				return;
			}
			add_row();
		},
		secondary_action_label: __("Close"),
		secondary_action() {
			dialog.hide();
		},
	});

	dialog.fields_dict.picker.$wrapper.html(`
		<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;">
			<div>
				<div style="background:#f8d7e3;padding:8px 10px;font-weight:600;margin-bottom:8px;">
					${__("Location")}
				</div>
				<div>${INBOUND_DAMAGE_LOCATIONS.map((v) => option_btn(v, "location")).join("")}</div>
			</div>
			<div>
				<div style="background:#f8d7e3;padding:8px 10px;font-weight:600;margin-bottom:8px;">
					${__("Damage Type")}
				</div>
				<div>${INBOUND_DAMAGE_TYPES.map((v) => option_btn(v, "type")).join("")}</div>
			</div>
		</div>
		<p class="text-muted" style="margin-top:10px;margin-bottom:8px;">
			${__("Select Location and Damage Type, optionally add Photo and Notes, then Add.")}
		</p>
	`);

	const $wrap = dialog.fields_dict.picker.$wrapper;
	const paint = () => {
		$wrap.find(".fleeto-damage-opt").each(function () {
			const $btn = $(this);
			const group = $btn.data("group");
			const value = $btn.data("value");
			const active =
				(group === "location" && value === selected_location) ||
				(group === "type" && value === selected_type);
			$btn.css({
				background: active ? "#ffe566" : "",
				"font-weight": active ? "600" : "",
			});
		});
	};
	$wrap.on("click", ".fleeto-damage-opt", function () {
		const group = $(this).data("group");
		const value = $(this).data("value");
		if (group === "location") {
			selected_location = value;
		} else {
			selected_type = value;
		}
		paint();
	});
	dialog.show();
	dialog.$wrapper.find(".modal-dialog").css("max-width", "720px");
}

function open_create_in_eir_dialog(frm) {
	frappe.call({
		method: "fleeto.fleeto.doctype.inbound_entry.inbound_entry.get_selectable_containers",
		args: { inbound_entry: frm.doc.name },
		freeze: true,
		callback(r) {
			const result = r.message || {};
			const rows = result.containers || [];
			if (!rows.length) {
				frappe.msgprint(
					__("No Expected containers left to create IN EIR for on this Inbound Entry.")
				);
				return;
			}
			if (!result.eta_ok) {
				frappe.msgprint({
					title: __("E.T.A. passed"),
					indicator: "red",
					message: __(
						"E.T.A. is in the past. Update E.T.A. to today or a future date before creating IN EIRs."
					),
				});
				return;
			}

			const table_data = rows.map((row) => ({
				container_number: row.container_number,
				size: row.size || "",
			}));

			const location_options = "\n" + INBOUND_DAMAGE_LOCATIONS.join("\n");
			const type_options = "\n" + INBOUND_DAMAGE_TYPES.join("\n");

			const dialog = new frappe.ui.Dialog({
				title: __("Create IN EIR"),
				size: "large",
				fields: [
					{ fieldtype: "Section Break", label: __("Gate") },
					{
						fieldname: "yard",
						label: __("Yard"),
						fieldtype: "Link",
						options: "Warehouse",
						reqd: 1,
						get_query: () => ({ filters: { is_group: 0 } }),
						onchange() {
							dialog.set_value("yard_block", "");
							dialog.set_value("yard_row", 0);
							dialog.set_value("yard_bay", 0);
							dialog.set_value("yard_tier", 0);
						},
					},
					{
						fieldname: "gate_in_time",
						label: __("Gate In Time"),
						fieldtype: "Datetime",
						reqd: 1,
						default: frappe.datetime.now_datetime(),
					},
					{ fieldtype: "Column Break" },
					{
						fieldname: "transporter",
						label: __("Transporter"),
						fieldtype: "Link",
						options: "Supplier",
					},
					{
						fieldname: "vehicle",
						label: __("Vehicle"),
						fieldtype: "Link",
						options: "Vehicle",
					},
					{
						fieldname: "driver",
						label: __("Driver"),
						fieldtype: "Link",
						options: "Driver",
					},
					{ fieldtype: "Section Break", label: __("Yard Slot") },
					{
						fieldname: "yard_block",
						label: __("Block"),
						fieldtype: "Link",
						options: "Yard Block",
					},
					{ fieldtype: "Column Break" },
					{
						fieldname: "yard_row",
						label: __("Row"),
						fieldtype: "Int",
					},
					{ fieldtype: "Column Break" },
					{
						fieldname: "yard_bay",
						label: __("Bay"),
						fieldtype: "Int",
					},
					{ fieldtype: "Column Break" },
					{
						fieldname: "yard_tier",
						label: __("Tier"),
						fieldtype: "Int",
					},
					{ fieldtype: "Section Break", label: __("Condition") },
					{
						fieldname: "condition",
						label: __("Condition"),
						fieldtype: "Select",
						options: "Sound\nUnclean\nDamaged",
						default: "Sound",
						reqd: 1,
						onchange() {
							toggle_dialog_damage_fields(dialog);
						},
					},
					{
						fieldname: "inspected_by",
						label: __("Inspected By"),
						fieldtype: "Link",
						options: "User",
						default: frappe.session.user,
					},
					{
						fieldname: "damage_toolbar",
						fieldtype: "HTML",
						hidden: 1,
					},
					{
						fieldname: "damage_details",
						label: __("Damage Details"),
						fieldtype: "Table",
						cannot_add_rows: true,
						in_place_edit: true,
						data: [],
						fields: [
							{
								fieldname: "location",
								label: __("Location"),
								fieldtype: "Select",
								options: location_options,
								in_list_view: 1,
								reqd: 1,
								columns: 3,
							},
							{
								fieldname: "damage_type",
								label: __("Damage Type"),
								fieldtype: "Select",
								options: type_options,
								in_list_view: 1,
								reqd: 1,
								columns: 3,
							},
							{
								fieldname: "photo",
								label: __("Photo"),
								fieldtype: "Attach Image",
								in_list_view: 1,
								columns: 2,
							},
							{
								fieldname: "notes",
								label: __("Notes"),
								fieldtype: "Data",
								in_list_view: 1,
								columns: 2,
							},
						],
					},
					{ fieldtype: "Section Break" },
					{
						fieldname: "remarks",
						label: __("Remarks"),
						fieldtype: "Small Text",
					},
					{
						fieldtype: "Section Break",
						label: __("Containers ({0})", [rows.length]),
					},
					{
						fieldname: "container_toolbar",
						fieldtype: "HTML",
					},
					{
						fieldname: "containers",
						fieldtype: "Table",
						label: __("Containers"),
						cannot_add_rows: true,
						cannot_delete_rows: true,
						in_place_edit: true,
						data: table_data,
						fields: [
							{
								fieldname: "container_number",
								label: __("Container"),
								fieldtype: "Data",
								read_only: 1,
								in_list_view: 1,
								columns: 6,
							},
							{
								fieldname: "size",
								label: __("Item Code"),
								fieldtype: "Data",
								read_only: 1,
								in_list_view: 1,
								columns: 2,
							},
						],
					},
				],
				primary_action_label: __("Create & Submit"),
				primary_action(values) {
					const grid = dialog.fields_dict.containers.grid;
					const selected = (
						grid.get_selected_children ? grid.get_selected_children() : []
					)
						.map((row) => (row.container_number || "").trim())
						.filter(Boolean);
					if (!selected.length) {
						frappe.msgprint(__("Select at least one container."));
						return;
					}
					const condition = (values.condition || "Sound").trim();
					const damage_grid =
						dialog.fields_dict.damage_details &&
						dialog.fields_dict.damage_details.grid;
					const damage_details = (
						(damage_grid && damage_grid.get_data && damage_grid.get_data()) ||
						values.damage_details ||
						[]
					)
						.map((row) => ({
							location: (row.location || "").trim(),
							damage_type: (row.damage_type || "").trim(),
							notes: (row.notes || "").trim(),
							photo: (row.photo || "").trim(),
						}))
						.filter(
							(row) => row.location || row.damage_type || row.notes || row.photo
						);
					if (condition === "Damaged" && !damage_details.length) {
						frappe.msgprint(
							__("Add at least one damage line when Condition is Damaged.")
						);
						return;
					}
					dialog.hide();
					frappe.call({
						method: "fleeto.fleeto.doctype.inbound_entry.inbound_entry.create_in_eirs_from_inbound",
						args: {
							inbound_entry: frm.doc.name,
							containers: selected,
							yard: values.yard,
							transporter: values.transporter || "",
							vehicle: values.vehicle || "",
							driver: values.driver || "",
							gate_in_time: values.gate_in_time || "",
							yard_block: values.yard_block || "",
							yard_row: values.yard_row || 0,
							yard_bay: values.yard_bay || 0,
							yard_tier: values.yard_tier || 0,
							remarks: values.remarks || "",
							condition,
							inspected_by: values.inspected_by || frappe.session.user,
							damage_details: condition === "Damaged" ? damage_details : [],
							submit: 1,
						},
						freeze: true,
						freeze_message: __("Creating and submitting IN EIRs..."),
						callback(res) {
							const created = (res.message && res.message.created_eirs) || [];
							if (!created.length) {
								return;
							}
							frappe.show_alert({
								message: __("Submitted {0} IN EIR(s)", [created.length]),
								indicator: "green",
							});
							frm.reload_doc();
							if (created.length === 1) {
								frappe.set_route("Form", "EIR", created[0]);
							} else {
								frappe.msgprint({
									title: __("IN EIRs submitted"),
									message: created
										.map(
											(name) =>
												`<div><a href="/app/eir/${encodeURIComponent(
													name
												)}">${frappe.utils.escape_html(name)}</a></div>`
										)
										.join(""),
								});
							}
						},
					});
				},
			});

			toggle_dialog_damage_fields(dialog);

			dialog.fields_dict.container_toolbar.$wrapper.html(`
				<div style="display:flex;align-items:center;justify-content:space-between;gap:12px;margin:0 0 8px;">
					<span class="text-muted" style="font-size:12px;">
						${__("Tick containers below. Selected ones get an IN EIR and become Received.")}
					</span>
					<span>
						<button type="button" class="btn btn-xs btn-default fleeto-select-all">${__("Select all")}</button>
						<button type="button" class="btn btn-xs btn-default fleeto-select-none" style="margin-left:4px;">${__(
							"Clear"
						)}</button>
					</span>
				</div>
			`);

			const set_all_checked = (checked) => {
				const grid = dialog.fields_dict.containers.grid;
				(grid.grid_rows || []).forEach((grid_row) => {
					grid_row.select(checked);
					if (grid_row.refresh_check) {
						grid_row.refresh_check();
					}
				});
			};
			dialog.fields_dict.container_toolbar.$wrapper
				.find(".fleeto-select-all")
				.on("click", () => set_all_checked(true));
			dialog.fields_dict.container_toolbar.$wrapper
				.find(".fleeto-select-none")
				.on("click", () => set_all_checked(false));

			if (frappe.fleeto && frappe.fleeto.bind_dialog_slot) {
				frappe.fleeto.bind_dialog_slot(dialog, () =>
					frappe.fleeto.slot_type_from_rows(dialog.get_value("containers"))
				);
			}
			dialog.show();
			dialog.$wrapper.find(".modal-dialog").css("max-width", "820px");
			setTimeout(() => set_all_checked(true), 0);
		},
	});
}
