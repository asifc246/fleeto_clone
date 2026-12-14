frappe.ui.form.on("Project", {
	onload(frm) {
		setup_project_route_queries(frm);
		set_inbound_loading_options(frm);
		set_inbound_route_filter(frm);
	},

	refresh(frm) {
		setup_project_route_queries(frm);

		if (frm.fields_dict.custom_assigned_trucks?.grid) {
			frm.fields_dict.custom_assigned_trucks.grid.wrapper.find(".grid-add-row").hide();
			frm.set_df_property("custom_assigned_trucks", "cannot_add_rows", true);
		}

		if (frm.is_new()) {
			return;
		}

		const viewLabel = __("View Fleet Truck Driver Assignments");
		const createLabel = __("Fleet Truck Driver Assign");

		frm.remove_custom_button(viewLabel, __("View"));
		frm.remove_custom_button(createLabel, __("Create"));

		frm.add_custom_button(
			viewLabel,
			() => {
				frappe.set_route("List", "Fleet Truck Driver Assign", { project: frm.doc.name });
			},
			__("View"),
		);

		if (frm.doc.docstatus === 1) {
			frm.add_custom_button(
				createLabel,
				() => {
					frappe.model.open_mapped_doc({
						method: "fleeto.api.truck_driver_assign.create_truck_driver_assign_from_project",
						frm,
					});
				},
				__("Create"),
			);
		}

		render_operations_route_details(frm);
		init_project_trip_state(frm);
		render_project_pricing_ui(frm);
		setup_field_copy_buttons(frm);
		set_inbound_loading_options(frm);
		set_inbound_route_filter(frm);
		set_inbound_routes_table_filter(frm);
		set_status_indicator(frm);
		setup_monthly_chargeable_contract_ui(frm);
		setup_monthly_chargeable_item_queries(frm);

		const replace_button = () => {
			// Remove the ERPNext button from the Actions group, then add ours in the same group
			frm.remove_custom_button(__("Set Project Status"), __("Actions"));
			frm.add_custom_button(
				__("Set Project Status"),
				() => open_status_dialog(frm),
				__("Actions"),
			);
			set_status_indicator(frm);
		};

		replace_button();

		// Safety net in case core adds its button/indicator after this handler runs
		setTimeout(replace_button, 200);
	},

	before_save(frm) {
		if (frm.project_trip_rules) {
			frm.set_value("custom_trip_pricing_rules", JSON.stringify(frm.project_trip_rules));
		}
		const system = (frm.doc.custom_transportation_system || "").trim();
		if (system === "Monthly Basic") {
			persist_monthly_chargeable_sets(frm);
		} else if (system === "Container Movement") {
			persist_container_chargeable_rates(frm);
		}
	},
	custom_fleeto_project_routes_remove(frm) {
		set_inbound_loading_options(frm);
	},

	custom_transportation_system(frm) {
		setup_monthly_chargeable_contract_ui(frm);
	},

	custom_create_monthly_chargeable_waybills(frm) {
		open_create_monthly_chargeable_waybills_dialog(frm);
	},
});

frappe.ui.form.on("Project Monthly Chargeable Item", {
	vehicle(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const vehicle = (row.vehicle || "").trim();
		if (!vehicle) return;
		const assigned = new Set(
			(frm.doc.custom_assigned_trucks || [])
				.map((r) => (r.vehicle || "").trim())
				.filter(Boolean),
		);
		if (!assigned.has(vehicle)) {
			frappe.model.set_value(cdt, cdn, "vehicle", "");
			frappe.msgprint(__("Select a vehicle from Assigned Trucks."));
		}
	},
});

frappe.ui.form.on("Fleet Route", {
	transport_route(frm, cdt, cdn) {
		validate_unique_project_transport_route(frm, cdt, cdn);
		set_inbound_loading_options(frm); 
	},
	custom_operation_type(frm, cdt, cdn) {
		validate_unique_project_transport_route(frm, cdt, cdn);
	},
	operation_subtype(frm, cdt, cdn) {
		validate_unique_project_transport_route(frm, cdt, cdn, "operation_subtype");
	},
	km(frm, cdt, cdn) {
		calculate_project_route_row_fuel(frm, cdt, cdn);
	},
	fuel_average(frm, cdt, cdn) {
		calculate_project_route_row_fuel(frm, cdt, cdn);
	},
	diesel_price(frm, cdt, cdn) {
		calculate_project_route_row_fuel(frm, cdt, cdn);
	},
	loading(frm)         { set_inbound_loading_options(frm); },
    custom_fleeto_project_routes_add(frm) { set_inbound_loading_options(frm); }
});

frappe.ui.form.on('Project Inbound Route', {
    loading_location(frm, cdt, cdn) {
        const row = locals[cdt][cdn];
        const allowed = get_routes_for_loading(frm, row.loading_location);

        if (row.transport_route && !allowed.includes(row.transport_route)) {
            frappe.model.set_value(cdt, cdn, 'transport_route', '');
        }
        // Only one possible route for this loading -> pick it automatically
        if (!row.transport_route && allowed.length === 1) {
            frappe.model.set_value(cdt, cdn, 'transport_route', allowed[0]);
        }
    },
    transport_route(frm, cdt, cdn) {
        const row = locals[cdt][cdn];
        if (row.transport_route && !row.loading_location) {
            const src = (frm.doc.custom_fleeto_project_routes || [])
                .find(r => r.transport_route === row.transport_route);
            if (src && src.loading) {
                frappe.model.set_value(cdt, cdn, 'loading_location', (src.loading || '').trim());
            }
        }
    }
});

function setup_project_route_queries(frm) {
	frm.set_query("transport_route", "custom_fleeto_project_routes", () => ({
		query: "fleeto.api.project_route.global_transport_route_query",
		filters: {
			project: frm.doc.name || "",
		},
	}));
}

function validate_unique_project_transport_route(frm, cdt, cdn, changed_field) {
	const row = locals[cdt][cdn];
	const transport_route = (row.transport_route || "").trim();
	const operation_type = (row.custom_operation_type || "").trim();
	const operation_subtype = (row.operation_subtype || "").trim();

	if (!transport_route) {
		return;
	}

	const duplicates = (frm.doc.custom_fleeto_project_routes || []).filter(
		(item) =>
			(item.transport_route || "").trim() === transport_route &&
			(item.custom_operation_type || "").trim() === operation_type &&
			(item.operation_subtype || "").trim() === operation_subtype &&
			item.name !== row.name
	);

	if (duplicates.length) {
		frappe.msgprint(
			__(
				"This route is already on this project with the same operation type and activity. Choose a different activity to add it again."
			)
		);
		frappe.model.set_value(
			cdt,
			cdn,
			changed_field === "operation_subtype" ? "operation_subtype" : "transport_route",
			""
		);
	}
}

function calculate_project_route_row_fuel(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	if (window.fleeto && fleeto.route_fuel_calc) {
		fleeto.route_fuel_calc.calculate_row(row);
		frm.refresh_field("custom_fleeto_project_routes");
	}
}

frappe.ui.form.on("Operations Table", {
	operation_template: function (frm, cdt, cdn) {
		let row = locals[cdt][cdn];

		if (!row.operation_template) {
			render_operations_route_details(frm);
			return;
		}

		frappe.db.get_doc("Operation Template", row.operation_template).then((template_doc) => {
			const template_routes = (template_doc.routes || []).map((r) => r.route_name).filter(Boolean);

			const project_routes = (frm.doc.custom_fleeto_project_routes || [])
				.map((r) => r.transport_route)
				.filter(Boolean);

			const missing_routes = template_routes.filter((r) => !project_routes.includes(r));

			if (missing_routes.length > 0) {
				frappe.model.set_value(cdt, cdn, "operation_template", null);

				frappe.msgprint({
					title: __("Route Not Available"),
					indicator: "red",
					message: __(
						`The selected Operation Template <b>${template_doc.title || template_doc.name}</b> contains routes that are not configured in Project Routes:<br><br>
						<b>Missing Route(s):</b><br>
						<ul>${missing_routes.map((r) => `<li><b>${frappe.utils.escape_html(r)}</b></li>`).join("")}</ul>
						Please add these routes under Project Routes first.`
					),
				});
			}

			render_operations_route_details(frm);
		});
	},

	custom_operations_remove: function (frm) {
		render_operations_route_details(frm);
	},
});

function render_operations_route_details(frm) {
	const rows = frm.doc.custom_operations || [];
	const template_names = rows.map((r) => r.operation_template).filter(Boolean);

	if (template_names.length === 0) {
		const emptyStateHtml = `
			<div style="border: 1px dashed var(--border-color); border-radius: 4px; padding: 8px; text-align: center; background: var(--bg-light-gray); font-size: 11px; color: var(--text-muted);">
				<span>🗺️ No Operation Template selected.</span>
			</div>
		`;
		frm.set_df_property("custom_operations_route_details", "options", emptyStateHtml);
		frm.refresh_field("custom_operations_route_details");
		return;
	}

	const promises = template_names.map((name) => frappe.db.get_doc("Operation Template", name));

	Promise.all(promises).then((docs) => {
		let html = `<div style="display: flex; flex-direction: column; gap: 8px;">`;

		docs.forEach((doc) => {
			const routeRows = (doc.routes || [])
				.map((route, index) => {
					let typeBadge = "background: rgba(108, 117, 125, 0.12); color: var(--text-color);";
					if (route.route_type === "RoundTrip") typeBadge = "background: rgba(13, 110, 253, 0.12); color: #0d6efd;";
					if (route.route_type === "BackLoad") typeBadge = "background: rgba(25, 135, 84, 0.12); color: #198754;";
					if (route.route_type === "OneWay") typeBadge = "background: rgba(255, 193, 7, 0.15); color: #b58105;";

					return `
						<tr style="border-bottom: 1px solid var(--border-color); font-size: 11px;">
							<td style="padding: 4px 8px; font-weight: 500; color: var(--text-color);">
								<span style="display: inline-block; width: 14px; height: 14px; line-height: 14px; text-align: center; border-radius: 50%; background: var(--bg-gray); font-size: 9px; margin-right: 4px; color: var(--text-muted);">
									${index + 1}
								</span>
								${frappe.utils.escape_html(route.route_name || "-")}
							</td>
							<td style="padding: 4px 8px; color: var(--text-color);">
								<span style="color: #198754; font-size: 9px; vertical-align: middle;">●</span> ${frappe.utils.escape_html(route.loading || "-")}
							</td>
							<td style="padding: 4px 8px; color: var(--text-color);">
								<span style="color: #dc3545; font-size: 9px; vertical-align: middle;">●</span> ${frappe.utils.escape_html(route.off_loading || "-")}
							</td>
							<td style="padding: 4px 8px;">
								<span style="display: inline-block; padding: 1px 5px; border-radius: 3px; font-size: 10px; font-weight: 500; line-height: 1.2; ${typeBadge}">
									${frappe.utils.escape_html(route.route_type || "-")}
								</span>
							</td>
							<td style="padding: 4px 8px; color: var(--text-muted); font-size: 10px;">
								${frappe.utils.escape_html(route.route_region || "-")}
							</td>
							<td style="padding: 4px 8px;">
								<span style="display: inline-block; padding: 1px 5px; border-radius: 3px; font-size: 10px; background: var(--bg-gray); color: var(--text-color); line-height: 1.2;">
									${frappe.utils.escape_html(route.activity || "-")}
								</span>
							</td>
						</tr>
					`;
				})
				.join("");

			html += `
				<div style="border: 1px solid var(--border-color); border-radius: 5px; background: var(--card-bg); overflow: hidden;">
					<div style="padding: 4px 8px; background: var(--bg-light-gray); border-bottom: 1px solid var(--border-color); display: flex; align-items: center; justify-content: space-between;">
						<span style="font-weight: 600; font-size: 11px; color: var(--text-color);">📋 ${frappe.utils.escape_html(doc.title || doc.name)}</span>
						<span style="font-size: 10px; padding: 1px 5px; border-radius: 3px; background: var(--bg-gray); color: var(--text-muted);">
							${(doc.routes || []).length} stage${(doc.routes || []).length === 1 ? "" : "s"}
						</span>
					</div>

					<div style="overflow-x: auto;">
						<table style="width: 100%; border-collapse: collapse; text-align: left;">
							<thead>
								<tr style="background: var(--bg-color); border-bottom: 1px solid var(--border-color); font-size: 10px; text-transform: uppercase; letter-spacing: 0.3px; color: var(--text-muted);">
									<th style="padding: 3px 8px; font-weight: 600;">Route</th>
									<th style="padding: 3px 8px; font-weight: 600;">Loading</th>
									<th style="padding: 3px 8px; font-weight: 600;">Off Loading</th>
									<th style="padding: 3px 8px; font-weight: 600;">Type</th>
									<th style="padding: 3px 8px; font-weight: 600;">Region</th>
									<th style="padding: 3px 8px; font-weight: 600;">Activity</th>
								</tr>
							</thead>
							<tbody>
								${routeRows || `<tr><td colspan="6" style="padding: 6px; text-align: center; color: var(--text-muted); font-size: 10px;">No routes linked.</td></tr>`}
							</tbody>
						</table>
					</div>
				</div>
			`;
		});

		html += `</div>`;

		frm.set_df_property("custom_operations_route_details", "options", html);
		frm.refresh_field("custom_operations_route_details");
	});
}

function init_project_trip_state(frm) {
	let raw = frm.doc.custom_trip_pricing_rules;
	if (raw) {
		try {
			frm.project_trip_rules = typeof raw === "string" ? JSON.parse(raw) : raw;
		} catch (e) {
			frm.project_trip_rules = { round_trips: [], per_legs: [] };
		}
	}

	if (!frm.project_trip_rules || typeof frm.project_trip_rules !== "object") {
		frm.project_trip_rules = { round_trips: [], per_legs: [] };
	}
	if (!Array.isArray(frm.project_trip_rules.round_trips)) {
		frm.project_trip_rules.round_trips = [];
	}
	if (!Array.isArray(frm.project_trip_rules.per_legs)) {
		frm.project_trip_rules.per_legs = [];
	}

	frm.project_trip_rules.round_trips.forEach((r, idx) => {
		if (r.priority === undefined || r.priority === null || isNaN(parseInt(r.priority))) {
			r.priority = idx + 1;
		} else {
			r.priority = parseInt(r.priority);
		}
	});

	frm.project_trip_rules.per_legs.forEach((r, idx) => {
		if (r.priority === undefined || r.priority === null || isNaN(parseInt(r.priority))) {
			r.priority = idx + 1;
		} else {
			r.priority = parseInt(r.priority);
		}
	});
}

function sync_project_trip_rules_to_doc(frm) {
	frm.set_value("custom_trip_pricing_rules", JSON.stringify(frm.project_trip_rules));
}

function get_random_id() {
	return Math.floor(1000 + Math.random() * 9000);
}

function clean_token(val, fallback = "") {
	let str = (val || fallback).toString().trim();
	return str.replace(/\s+/g, "_");
}

function generate_single_leg_name(leg_obj, frm) {
	let rand = get_random_id();
	let p = clean_token(frm.doc.project_name || frm.doc.name, "PROJECT");

	let loading = clean_token(leg_obj.loading);
	let offloading = clean_token(leg_obj.off_loading || leg_obj.offloading);
	let route_str = loading && offloading ? `${loading}-${offloading}` : clean_token(leg_obj.leg, "Leg");

	let op = clean_token(leg_obj.operation_type, "Full_Container");
	let ctype = clean_token(leg_obj.container_type, "ALL");

	return `${route_str}-${op}-${ctype}-${p}-${rand}`;
}

function generate_round_trip_name(legs, frm) {
	let rand = get_random_id();
	let p = clean_token(frm.doc.project_name || frm.doc.name, "PROJECT");

	if (!legs || legs.length === 0) {
		return `Round_Trip-${p}-${rand}`;
	}

	let locations = [];

	if (legs.length === 1) {
		let load = clean_token(legs[0].loading);
		let offload = clean_token(legs[0].off_loading || legs[0].offloading);
		if (load) locations.push(load);
		if (offload) locations.push(offload);
	} else if (legs.length === 2) {
		let load1 = clean_token(legs[0].loading);
		let offload2 = clean_token(legs[1].off_loading || legs[1].offloading);
		if (load1) locations.push(load1);
		if (offload2) locations.push(offload2);
	} else {
		let load1 = clean_token(legs[0].loading);
		let load2 = clean_token(legs[1].loading);
		let last_offload = clean_token(legs[legs.length - 1].off_loading || legs[legs.length - 1].offloading);

		if (load1) locations.push(load1);
		if (load2) locations.push(load2);
		if (last_offload) locations.push(last_offload);
	}

	let route_str = locations.length ? locations.join("-") : "Round_Trip";
	let op = clean_token(legs[0].operation_type, "Full_Container");
	let ctype = clean_token(legs[0].container_type, "ALL");

	return `${route_str}-${op}-${ctype}-Round_Trip-${p}-${rand}`;
}

async function get_routes_for_project(project) {
	if (!project) return [];
	return new Promise((resolve) => {
		frappe.call({
			method: "fleeto.api.sales_invoice.get_project_routes",
			args: { project: project },
			callback: (r) => resolve(r.message || []),
			error: (err) => {
				console.error("Failed to load routes:", err);
				resolve([]);
			},
		});
	});
}

async function render_project_pricing_ui(frm) {
	let field = frm.get_field("custom_trip_pricing_html") || frm.fields_dict.custom_trip_pricing_html;
	if (!field || !field.$wrapper) return;

	init_project_trip_state(frm);

	frm._active_pricing_tab = frm._active_pricing_tab || "round_trips";
	frm._pricing_rt_search = frm._pricing_rt_search || "";
	frm._pricing_pl_search = frm._pricing_pl_search || "";

	let routes = await get_routes_for_project(frm.doc.name);

	const route_list = routes.map((r) => ({
		id: r.name,
		label: r.route_name || r.name,
		loading: r.loading || "",
		off_loading: r.off_loading || "",
	}));

	const op_options = ["Full Container", "Empty Container","Liquid","Polymers","Plant_Live Loading","General Cargo"]
		.map((o) => `<option value="${o}">${o}</option>`)
		.join("");
	const act_options = [
		"Empty Collection",
		"Empty Delivery",
		"Full Receive",
		"Full Collection",
		"Full Delivery",
		"Port Shuttling",
		"Pull Out",
		"Damage Collection",
		"Damage Delivery",
		"Damage Return",
		"Damage Repair",
		"Live Loading",
		"Backload",
	]
		.map((a) => `<option value="${a}">${a}</option>`)
		.join("");
	const ctype_options = ["ALL", "20DC", "40DC", "20HC", "40HC"]
		.map((c) => `<option value="${c}">${c === "ALL" ? "All Types" : c}</option>`)
		.join("");

	// 1. ROUND TRIP CARDS
	let round_trip_cards = (frm.project_trip_rules.round_trips || [])
		.map((rule, r_idx) => {
			const searchable_text = [
				rule.trip_name || "",
				String(rule.priority || ""),
				String(rule.rate || ""),
				rule.uom || "",
				...(rule.legs || []).flatMap((l) => [
					l.leg || "",
					l.container_type || "",
					l.operation_type || "",
					l.activity || "",
					l.loading || "",
					l.off_loading || "",
				]),
			]
				.join(" ")
				.toLowerCase();

			let leg_chips = (rule.legs || [])
				.map((l, l_idx) => {
					return (
						'<div class="d-inline-flex align-items-center m-1 px-2.5 py-1.5 rounded" style="background:#ffffff; border:1px solid #94a3b8; box-shadow:0 1px 2px rgba(0,0,0,0.06);">' +
						'<div style="font-size:12px; font-weight:600; display:flex; align-items:center; gap:5px;">' +
						'<span style="background-color:#007fff; color:#ffffff; padding:2px 8px; border-radius:4px;">' +
						frappe.utils.escape_html(l.leg) +
						"</span>" +
						'<span style="background-color:#fef3c7; color:#854d0e; border:1px solid #facc15; padding:2px 6px; border-radius:4px;">' +
						frappe.utils.escape_html(l.container_type || "ALL") +
						"</span>" +
						'<span style="background-color:#f1f5f9; color:#1e293b; border:1px solid #cbd5e1; padding:2px 6px; border-radius:4px;">' +
						frappe.utils.escape_html(l.operation_type || "Full Container") +
						"</span>" +
						'<span style="background-color:#e0f2fe; color:#0369a1; border:1px solid #7dd3fc; padding:2px 6px; border-radius:4px;">' +
						frappe.utils.escape_html(l.activity || "Activity") +
						"</span>" +
						"</div>" +
						'<a href="javascript:void(0)" class="remove-rt-leg-btn text-danger font-weight-bold ml-2" data-rule="' +
						r_idx +
						'" data-leg="' +
						l_idx +
						'" style="font-size:16px; line-height:1; text-decoration:none;">&times;</a>' +
						"</div>"
					);
				})
				.join('<span class="mx-2 font-weight-bold" style="color:#64748b; font-size:14px;">&rarr;</span>');

			return `
				<div class="trip-card draggable-rt-card mb-3 p-3 rounded" draggable="true" data-rule="${r_idx}" data-search-text="${frappe.utils.escape_html(searchable_text)}" style="background:#ffffff; border:1px solid #cbd5e1; box-shadow:0 2px 4px rgba(0,0,0,0.08); transition:transform 0.15s ease;">
					<div class="d-flex justify-content-between align-items-center mb-2 pb-2" style="border-bottom:1px solid #e2e8f0;">
						<div class="d-flex align-items-center" style="gap:8px;">
							<span class="rt-drag-handle" title="Drag to reorder priority" style="cursor:grab; color:#94a3b8; padding:3px 6px; font-size:14px;">
								<i class="fa fa-arrows"></i>
							</span>
							<span class="badge" style="font-size:12px; font-weight:700; background-color:#e6f2ff; color:#007fff; border:1px solid #b3d9ff; padding:5px 10px; border-radius:6px;">
								Round Trip #${r_idx + 1}
							</span>
							<span class="badge" style="font-size:11px; font-weight:600; background-color:#f8fafc; color:#475569; border:1px solid #cbd5e1; padding:4px 8px; border-radius:6px;">
								Priority: ${rule.priority !== undefined ? rule.priority : r_idx + 1}
							</span>
						</div>
						<div class="d-flex align-items-center" style="gap:6px;">
							<button type="button" class="btn btn-xs btn-outline-secondary font-weight-bold move-priority-btn" data-type="round_trips" data-rule="${r_idx}" data-dir="up" title="Increase Priority (Up)">
								<i class="fa fa-arrow-up"></i>
							</button>
							<button type="button" class="btn btn-xs btn-outline-secondary font-weight-bold move-priority-btn" data-type="round_trips" data-rule="${r_idx}" data-dir="down" title="Decrease Priority (Down)">
								<i class="fa fa-arrow-down"></i>
							</button>
							<button type="button" class="btn btn-xs btn-outline-danger font-weight-bold delete-rt-btn" data-rule="${r_idx}">
								<i class="fa fa-trash mr-1"></i> Delete
							</button>
						</div>
					</div>

					<div class="mb-3">
						<label class="font-weight-bold text-uppercase mb-1" style="font-size:11px; color:#475569; letter-spacing:0.5px;">Sequence Legs (${(rule.legs || []).length})</label>
						<div class="d-flex flex-wrap align-items-center p-2 mb-2 rounded" style="background:#f8fafc; border:1.5px dashed #94a3b8; min-height:48px;">
							${leg_chips || '<span class="text-secondary small font-italic">No route legs added to this sequence yet.</span>'}
						</div>

						<div class="form-row align-items-center p-2 rounded" style="background:#f1f5f9; border:1px solid #cbd5e1;">
							<div class="col-sm-3 position-relative">
								<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Route Leg (Search)</label>
								<input type="text"
									class="form-control form-control-sm rt-route-search-input"
									data-rule="${r_idx}"
									placeholder="Type route to search..."
									autocomplete="off"
									style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8; font-weight:500;" />
								<input type="hidden" class="rt-route-hidden-val" data-rule="${r_idx}" value="" />
								<div class="rt-route-results-dropdown shadow rounded"
									 data-rule="${r_idx}"
									 style="display:none; position:absolute; top:100%; left:5px; right:5px; z-index:1050; max-height:220px; overflow-y:auto; background:#ffffff; border:1px solid #cbd5e1;"></div>
							</div>
							<div class="col-sm-2">
								<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Container Type</label>
								<select class="form-control form-control-sm select-rt-ctype-picker" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8; font-weight:500;">${ctype_options}</select>
							</div>
							<div class="col-sm-3">
								<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Operation Type</label>
								<select class="form-control form-control-sm select-rt-op-picker" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8; font-weight:500;">${op_options}</select>
							</div>
							<div class="col-sm-2">
								<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Activity</label>
								<select class="form-control form-control-sm select-rt-act-picker" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8; font-weight:500;">${act_options}</select>
							</div>
							<div class="col-sm-2 text-right" style="margin-top:20px;">
								<button type="button" class="btn btn-sm btn-block font-weight-bold add-leg-to-rt-btn" data-rule="${r_idx}" style="background-color:#007fff; border-color:#007fff; color:#ffffff;">+ Add Leg</button>
							</div>
						</div>
					</div>

					<div class="row">
						<div class="col-sm-5">
							<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Item / Service Name</label>
							<input type="text" class="form-control form-control-sm rt-name-input font-weight-bold" data-rule="${r_idx}" value="${frappe.utils.escape_html(rule.trip_name || "")}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
						</div>
						<div class="col-sm-2">
							<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Priority</label>
							<input type="number" min="1" class="form-control form-control-sm rt-priority-input text-center font-weight-bold" data-rule="${r_idx}" value="${rule.priority !== undefined ? rule.priority : r_idx + 1}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
						</div>
						<div class="col-sm-3">
							<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Rate (SAR)</label>
							<input type="number" step="0.01" class="form-control form-control-sm rt-rate-input text-right font-weight-bold" data-rule="${r_idx}" value="${rule.rate || 0}" style="background:#ffffff; color:#15803d; border:1px solid #94a3b8; font-size:13px;" />
						</div>
						<div class="col-sm-2">
							<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">UOM</label>
							<input type="text" class="form-control form-control-sm rt-uom-input text-center font-weight-bold" data-rule="${r_idx}" value="${frappe.utils.escape_html(rule.uom || "TRIP")}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
						</div>
					</div>
				</div>
			`;
		})
		.join("");

	// 2. PER LEG ROWS
	let per_leg_rows = (frm.project_trip_rules.per_legs || [])
		.map((rule, r_idx) => {
			let current_route = route_list.find((r) => r.id === rule.leg);
			let display_label = current_route ? current_route.label : rule.leg || "";
			let curr_ctype = rule.container_type || "ALL";
			let curr_op = rule.operation_type || "Full Container";
			let curr_act = rule.activity || "Empty Collection";

			const searchable_text = [
				display_label,
				rule.leg || "",
				rule.loading || "",
				rule.off_loading || "",
				rule.container_type || "",
				rule.operation_type || "",
				rule.activity || "",
				rule.trip_name || "",
				String(rule.priority || ""),
				String(rule.rate || ""),
				rule.uom || "",
			]
				.join(" ")
				.toLowerCase();

			let ctype_opts = ["ALL", "20DC", "40DC", "20HC", "40HC"]
				.map((c) => {
					let sel = curr_ctype === c ? "selected" : "";
					let txt = c === "ALL" ? "All Types" : c;
					return '<option value="' + c + '" ' + sel + ">" + txt + "</option>";
				})
				.join("");

			let op_opts = ["Full Container", "Empty Container","Liquid","Polymers","Plant_Live Loading","General Cargo"]
				.map((o) => {
					let sel = curr_op === o ? "selected" : "";
					return '<option value="' + o + '" ' + sel + ">" + o + "</option>";
				})
				.join("");

			let act_opts = [
				"Empty Collection",
				"Empty Delivery",
				"Full Receive",
				"Full Collection",
				"Full Delivery",
				"Port Shuttling",
				"Pull Out",
				"Damage Collection",
				"Damage Delivery",
				"Damage Return",
				"Damage Repair",
				"Live Loading",
				"Backload",
			]
				.map((a) => {
					let sel = curr_act === a ? "selected" : "";
					return '<option value="' + a + '" ' + sel + ">" + a + "</option>";
				})
				.join("");

			return (
				'<tr class="draggable-pl-row" draggable="true" data-rule="' +
				r_idx +
				'" data-search-text="' +
				frappe.utils.escape_html(searchable_text) +
				'" style="border-bottom:1px solid #e2e8f0; background:#ffffff; transition:transform 0.15s ease;">' +
				'<td width="3%" class="text-center" style="vertical-align:middle; padding:8px 4px;">' +
				'<span class="pl-drag-handle" title="Drag to reorder priority" style="cursor:grab; color:#94a3b8; font-size:13px;"><i class="fa fa-arrows"></i></span>' +
				'</td>' +
				'<td width="19%" style="vertical-align:middle; padding:8px; position:relative;">' +
				'<input type="text" class="form-control form-control-sm pl-route-search-input font-weight-bold" data-rule="' +
				r_idx +
				'" placeholder="Search route..." autocomplete="off" value="' +
				frappe.utils.escape_html(display_label) +
				'" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />' +
				'<div class="pl-route-results-dropdown shadow rounded" data-rule="' +
				r_idx +
				'" style="display:none; position:absolute; top:100%; left:8px; right:8px; z-index:1050; max-height:200px; overflow-y:auto; background:#ffffff; border:1px solid #cbd5e1;"></div>' +
				"</td>" +
				'<td width="10%" style="vertical-align:middle; padding:8px;">' +
				'<select class="form-control form-control-sm pl-ctype-select" data-rule="' +
				r_idx +
				'" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;">' +
				ctype_opts +
				"</select>" +
				"</td>" +
				'<td width="12%" style="vertical-align:middle; padding:8px;">' +
				'<select class="form-control form-control-sm pl-op-select" data-rule="' +
				r_idx +
				'" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;">' +
				op_opts +
				"</select>" +
				"</td>" +
				'<td width="12%" style="vertical-align:middle; padding:8px;">' +
				'<select class="form-control form-control-sm pl-act-select" data-rule="' +
				r_idx +
				'" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;">' +
				act_opts +
				"</select>" +
				"</td>" +
				'<td style="vertical-align:middle; padding:8px;">' +
				'<input type="text" class="form-control form-control-sm pl-name-input font-weight-bold" data-rule="' +
				r_idx +
				'" value="' +
				frappe.utils.escape_html(rule.trip_name || "") +
				'" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />' +
				"</td>" +
				'<td width="8%" style="vertical-align:middle; padding:8px;">' +
				'<input type="number" min="1" class="form-control form-control-sm pl-priority-input text-center font-weight-bold" data-rule="' +
				r_idx +
				'" value="' +
				(rule.priority !== undefined ? rule.priority : r_idx + 1) +
				'" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />' +
				"</td>" +
				'<td width="10%" style="vertical-align:middle; padding:8px;">' +
				'<input type="number" step="0.01" class="form-control form-control-sm pl-rate-input text-right font-weight-bold" data-rule="' +
				r_idx +
				'" value="' +
				(rule.rate || 0) +
				'" style="background:#ffffff; color:#15803d; border:1px solid #94a3b8; font-size:13px;" />' +
				"</td>" +
				'<td width="7%" style="vertical-align:middle; padding:8px;">' +
				'<input type="text" class="form-control form-control-sm pl-uom-input text-center font-weight-bold" data-rule="' +
				r_idx +
				'" value="' +
				frappe.utils.escape_html(rule.uom || "Nos") +
				'" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />' +
				"</td>" +
				'<td width="8%" class="text-center" style="vertical-align:middle; padding:8px;">' +
				'<div class="d-flex align-items-center justify-content-center" style="gap:3px;">' +
				'<button type="button" class="btn btn-xs btn-outline-secondary font-weight-bold move-priority-btn" data-type="per_legs" data-rule="' +
				r_idx +
				'" data-dir="up" title="Increase Priority"><i class="fa fa-arrow-up"></i></button>' +
				'<button type="button" class="btn btn-xs btn-outline-secondary font-weight-bold move-priority-btn" data-type="per_legs" data-rule="' +
				r_idx +
				'" data-dir="down" title="Decrease Priority"><i class="fa fa-arrow-down"></i></button>' +
				'<button type="button" class="btn btn-xs btn-outline-danger font-weight-bold delete-pl-btn" data-rule="' +
				r_idx +
				'"><i class="fa fa-trash"></i></button>' +
				"</div>" +
				"</td>" +
				"</tr>"
			);
		})
		.join("");

	const is_rt = frm._active_pricing_tab === "round_trips";

	let wrapper_html = `
		<div style="background-color:#007fff; border:1px solid #0066cc; border-radius:12px; padding:18px; color:#ffffff; margin-top:10px; box-shadow:0 4px 12px rgba(0,127,255,0.2);">
			<div class="d-flex justify-content-between align-items-center mb-3 pb-3 flex-wrap" style="border-bottom:1px solid rgba(255,255,255,0.25); gap:12px;">
				<div>
					<h6 class="mb-0 font-weight-bold" style="color:#ffffff; font-size:16px; display:flex; align-items:center; gap:8px;">
						<i class="fa fa-sliders" style="color:#ffffff;"></i> Project Trip Pricing Engine
					</h6>
					<small style="color:#e0f2fe; font-weight:500;">Drag cards or rows to reorder priority. Configure rate lookups and rules for automated Sales Invoicing.</small>
				</div>

				<div class="d-flex align-items-center flex-wrap" style="gap:8px;">
					<button type="button" class="btn btn-xs font-weight-bold btn-import-pricing-excel" style="background:#ffffff; color:#007fff; border:none; padding:6px 12px; border-radius:6px; box-shadow:0 2px 4px rgba(0,0,0,0.15);">
						<i class="fa fa-file-excel-o mr-1"></i> Import Excel / CSV
					</button>
					<button type="button" class="btn btn-xs font-weight-bold btn-sort-priority" style="background:rgba(255,255,255,0.2); color:#ffffff; border:1px solid rgba(255,255,255,0.3); padding:6px 12px; border-radius:6px;">
						<i class="fa fa-sort-numeric-asc mr-1"></i> Sort by Priority
					</button>
					<button type="button" class="btn btn-xs font-weight-bold btn-reindex-priority" style="background:rgba(255,255,255,0.2); color:#ffffff; border:1px solid rgba(255,255,255,0.3); padding:6px 12px; border-radius:6px;" title="Renumber priorities sequentially from 1 to N">
						<i class="fa fa-list-ol mr-1"></i> Re-index Priorities
					</button>
					<div class="d-inline-flex p-1 rounded" style="background:rgba(255,255,255,0.2); border:1px solid rgba(255,255,255,0.3);">
						<button type="button" class="btn btn-xs btn-toggle-tab" data-tab="round_trips"
							style="padding:6px 14px; font-weight:700; border-radius:6px; transition:all 0.15s ease; ${is_rt ? "background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.15); border:none;" : "background:transparent; color:#ffffff; border:none;"}">
							<i class="fa fa-refresh mr-1"></i> Round Trips <span class="badge ml-1" style="background:${is_rt ? "#007fff" : "rgba(255,255,255,0.3)"}; color:#ffffff;">${(frm.project_trip_rules.round_trips || []).length}</span>
						</button>
						<button type="button" class="btn btn-xs btn-toggle-tab" data-tab="per_legs"
							style="padding:6px 14px; font-weight:700; border-radius:6px; transition:all 0.15s ease; ${!is_rt ? "background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.15); border:none;" : "background:transparent; color:#ffffff; border:none;"}">
							<i class="fa fa-arrows-h mr-1"></i> Per Leg Rates <span class="badge ml-1" style="background:${!is_rt ? "#007fff" : "rgba(255,255,255,0.3)"}; color:#ffffff;">${(frm.project_trip_rules.per_legs || []).length}</span>
						</button>
					</div>
				</div>
			</div>

			<!-- TAB 1: ROUND TRIPS -->
			<div class="pricing-tab-pane" id="pane-round-trips" style="display: ${is_rt ? "block" : "none"};">
				<div class="d-flex justify-content-between align-items-center mb-3 flex-wrap" style="gap:10px;">
					<div class="d-flex align-items-center" style="gap:10px; flex-grow:1; max-width:450px;">
						<div class="input-group input-group-sm">
							<div class="input-group-prepend">
								<span class="input-group-text" style="background:#ffffff; color:#64748b; border:1px solid #cbd5e1;"><i class="fa fa-search"></i></span>
							</div>
							<input type="text" id="pricing-rt-filter-box" class="form-control form-control-sm" placeholder="Search round trips across routes, names, priority, rates..." value="${frappe.utils.escape_html(frm._pricing_rt_search)}" style="background:#ffffff; color:#0f172a; border:1px solid #cbd5e1;" />
							<div class="input-group-append">
								<button class="btn btn-sm btn-light btn-clear-rt-search" type="button" style="display:${frm._pricing_rt_search ? "block" : "none"};"><i class="fa fa-times"></i></button>
							</div>
						</div>
					</div>
					<div class="d-flex" style="gap:6px;">
						<button type="button" class="btn btn-sm font-weight-bold" id="ui-btn-add-rt" style="background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.12); border:none;">
							<i class="fa fa-plus mr-1"></i> Add Round Trip
						</button>
						<button type="button" class="btn btn-sm font-weight-bold btn-danger" id="ui-btn-delete-all-rt" style="box-shadow:0 2px 4px rgba(0,0,0,0.12); border:none;">
							<i class="fa fa-trash-o mr-1"></i> Delete All Round Trips
						</button>
					</div>
				</div>
				<div id="rt-cards-container">
					${round_trip_cards || '<div class="small p-4 rounded text-center" style="background:rgba(255,255,255,0.15); border:1.5px dashed rgba(255,255,255,0.4); color:#ffffff; font-weight:500;">No Round Trip rules configured yet.</div>'}
				</div>
				<div id="rt-no-search-results" class="small p-4 rounded text-center" style="display:none; background:rgba(255,255,255,0.15); border:1.5px dashed rgba(255,255,255,0.4); color:#ffffff; font-weight:500;">
					No Round Trip rules match the search criteria.
				</div>
			</div>

			<!-- TAB 2: PER LEG -->
			<div class="pricing-tab-pane" id="pane-per-legs" style="display: ${!is_rt ? "block" : "none"};">
				<div class="d-flex justify-content-between align-items-center mb-3 flex-wrap" style="gap:10px;">
					<div class="d-flex align-items-center" style="gap:10px; flex-grow:1; max-width:450px;">
						<div class="input-group input-group-sm">
							<div class="input-group-prepend">
								<span class="input-group-text" style="background:#ffffff; color:#64748b; border:1px solid #cbd5e1;"><i class="fa fa-search"></i></span>
							</div>
							<input type="text" id="pricing-pl-filter-box" class="form-control form-control-sm" placeholder="Search per-leg rules across routes, names, priority, rates..." value="${frappe.utils.escape_html(frm._pricing_pl_search)}" style="background:#ffffff; color:#0f172a; border:1px solid #cbd5e1;" />
							<div class="input-group-append">
								<button class="btn btn-sm btn-light btn-clear-pl-search" type="button" style="display:${frm._pricing_pl_search ? "block" : "none"};"><i class="fa fa-times"></i></button>
							</div>
						</div>
					</div>
					<div class="d-flex" style="gap:6px;">
						<button type="button" class="btn btn-sm font-weight-bold" id="ui-btn-add-pl" style="background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.12); border:none;">
							<i class="fa fa-plus mr-1"></i> Add Per Leg
						</button>
						<button type="button" class="btn btn-sm font-weight-bold btn-danger" id="ui-btn-delete-all-pl" style="box-shadow:0 2px 4px rgba(0,0,0,0.12); border:none;">
							<i class="fa fa-trash-o mr-1"></i> Delete All Per Legs
						</button>
					</div>
				</div>
				${
					per_leg_rows
						? `
					<div style="background:#ffffff; border:1px solid #cbd5e1; border-radius:8px; overflow:visible; box-shadow:0 2px 6px rgba(0,0,0,0.08);">
						<table class="table table-sm mb-0" style="color:#0f172a;">
							<thead style="background:#f1f5f9; color:#334155; font-size:11px; font-weight:700; text-transform:uppercase; border-bottom:1.5px solid #cbd5e1;">
								<tr>
									<th style="border-top:none; padding:10px 4px;"></th>
									<th style="border-top:none; padding:10px 8px;">Route Leg</th>
									<th style="border-top:none; padding:10px 8px;">Container Type</th>
									<th style="border-top:none; padding:10px 8px;">Operation</th>
									<th style="border-top:none; padding:10px 8px;">Activity</th>
									<th style="border-top:none; padding:10px 8px;">Item Name</th>
									<th class="text-center" style="border-top:none; padding:10px 8px;">Priority</th>
									<th class="text-right" style="border-top:none; padding:10px 8px;">Rate</th>
									<th class="text-center" style="border-top:none; padding:10px 8px;">UOM</th>
									<th class="text-center" style="border-top:none; padding:10px 8px;">Actions</th>
								</tr>
							</thead>
							<tbody id="pl-rows-container">${per_leg_rows}</tbody>
						</table>
					</div>
					<div id="pl-no-search-results" class="small p-4 rounded text-center mt-2" style="display:none; background:rgba(255,255,255,0.15); border:1.5px dashed rgba(255,255,255,0.4); color:#ffffff; font-weight:500;">
						No Per Leg rules match the search criteria.
					</div>
				`
						: '<div class="small p-4 rounded text-center" style="background:rgba(255,255,255,0.15); border:1.5px dashed rgba(255,255,255,0.4); color:#ffffff; font-weight:500;">No Per Leg rules configured yet.</div>'
				}
			</div>
		</div>
	`;

	field.$wrapper.html(wrapper_html);

	// SETUP DRAG AND DROP HANDLERS
	setup_pricing_drag_and_drop(frm, field.$wrapper);

	// IN-PLACE CLIENT FILTERING (Preserves Focus while typing)
	function apply_rt_client_filter(query) {
		let q = (query || "").toLowerCase().trim();
		let cards = field.$wrapper.find(".draggable-rt-card");
		let visible_count = 0;

		cards.each(function () {
			let card_text = $(this).attr("data-search-text") || "";
			let match = !q || card_text.includes(q);
			$(this).toggle(match);
			if (match) visible_count++;
		});

		field.$wrapper.find(".btn-clear-rt-search").toggle(Boolean(q));
		if (cards.length > 0) {
			field.$wrapper.find("#rt-no-search-results").toggle(visible_count === 0);
		}
	}

	function apply_pl_client_filter(query) {
		let q = (query || "").toLowerCase().trim();
		let rows = field.$wrapper.find(".draggable-pl-row");
		let visible_count = 0;

		rows.each(function () {
			let row_text = $(this).attr("data-search-text") || "";
			let match = !q || row_text.includes(q);
			$(this).toggle(match);
			if (match) visible_count++;
		});

		field.$wrapper.find(".btn-clear-pl-search").toggle(Boolean(q));
		if (rows.length > 0) {
			field.$wrapper.find("#pl-no-search-results").toggle(visible_count === 0);
		}
	}

	// Apply any pre-existing query on initial render
	if (frm._pricing_rt_search) {
		apply_rt_client_filter(frm._pricing_rt_search);
	}
	if (frm._pricing_pl_search) {
		apply_pl_client_filter(frm._pricing_pl_search);
	}

	// Filter input event handlers
	field.$wrapper.find("#pricing-rt-filter-box").on("input", function () {
		frm._pricing_rt_search = $(this).val();
		apply_rt_client_filter(frm._pricing_rt_search);
	});

	field.$wrapper.find(".btn-clear-rt-search").on("click", function () {
		frm._pricing_rt_search = "";
		field.$wrapper.find("#pricing-rt-filter-box").val("");
		apply_rt_client_filter("");
	});

	field.$wrapper.find("#pricing-pl-filter-box").on("input", function () {
		frm._pricing_pl_search = $(this).val();
		apply_pl_client_filter(frm._pricing_pl_search);
	});

	field.$wrapper.find(".btn-clear-pl-search").on("click", function () {
		frm._pricing_pl_search = "";
		field.$wrapper.find("#pricing-pl-filter-box").val("");
		apply_pl_client_filter("");
	});

	// DELETE ALL ACTION: ROUND TRIPS
	field.$wrapper.find("#ui-btn-delete-all-rt").on("click", function () {
		let count = (frm.project_trip_rules.round_trips || []).length;
		if (!count) {
			frappe.msgprint(__("No Round Trip rules to delete."));
			return;
		}

		frappe.confirm(
			__("Are you sure you want to delete all <b>{0}</b> Round Trip pricing rule(s)?", [count]),
			() => {
				frm.project_trip_rules.round_trips = [];
				sync_project_trip_rules_to_doc(frm);
				render_project_pricing_ui(frm);
				frappe.show_alert({ message: __("All Round Trip rules deleted."), indicator: "orange" });
			}
		);
	});

	// DELETE ALL ACTION: PER LEG
	field.$wrapper.find("#ui-btn-delete-all-pl").on("click", function () {
		let count = (frm.project_trip_rules.per_legs || []).length;
		if (!count) {
			frappe.msgprint(__("No Per Leg rules to delete."));
			return;
		}

		frappe.confirm(
			__("Are you sure you want to delete all <b>{0}</b> Per Leg pricing rule(s)?", [count]),
			() => {
				frm.project_trip_rules.per_legs = [];
				sync_project_trip_rules_to_doc(frm);
				render_project_pricing_ui(frm);
				frappe.show_alert({ message: __("All Per Leg rules deleted."), indicator: "orange" });
			}
		);
	});

	// RE-INDEX PRIORITIES
	field.$wrapper.find(".btn-reindex-priority").on("click", function () {
		const target_key = frm._active_pricing_tab === "round_trips" ? "round_trips" : "per_legs";
		const list = frm.project_trip_rules[target_key] || [];

		list.sort((a, b) => (cint(a.priority) || 999) - (cint(b.priority) || 999));
		list.forEach((item, idx) => {
			item.priority = idx + 1;
		});

		sync_project_trip_rules_to_doc(frm);
		render_project_pricing_ui(frm);
		frappe.show_alert({ message: __("Priorities re-indexed sequentially (1 to {0})", [list.length]), indicator: "green" });
	});

	// ARROW MOVE UP / DOWN FOR PRIORITY
	field.$wrapper.find(".move-priority-btn").on("click", function () {
		const type = $(this).data("type");
		const idx = parseInt($(this).data("rule"));
		const dir = $(this).data("dir");
		const list = frm.project_trip_rules[type];

		if (!list || !list[idx]) return;

		let target_idx = dir === "up" ? idx - 1 : idx + 1;
		if (target_idx < 0 || target_idx >= list.length) return;

		let moved_item = list.splice(idx, 1)[0];
		list.splice(target_idx, 0, moved_item);

		list.forEach((item, i) => {
			item.priority = i + 1;
		});

		sync_project_trip_rules_to_doc(frm);
		render_project_pricing_ui(frm);
	});

	function render_dropdown_items(query, container, onClick) {
		let q = (query || "").toLowerCase().trim();
		let filtered = route_list.filter(
			(r) =>
				r.label.toLowerCase().includes(q) ||
				r.id.toLowerCase().includes(q) ||
				(r.loading && r.loading.toLowerCase().includes(q)) ||
				(r.off_loading && r.off_loading.toLowerCase().includes(q))
		);

		if (!filtered.length) {
			container.html('<div class="p-2 text-muted small">No routes found</div>').show();
			return;
		}

		let items_html = filtered
			.map(
				(r) => `
			<div class="route-item px-2 py-1.5 text-dark small" style="cursor:pointer; border-bottom:1px solid #f1f5f9;"
				 data-id="${frappe.utils.escape_html(r.id)}"
				 data-loading="${frappe.utils.escape_html(r.loading)}"
				 data-offloading="${frappe.utils.escape_html(r.off_loading)}"
				 data-label="${frappe.utils.escape_html(r.label)}">
				<div class="font-weight-bold" style="color:#0f172a;">${frappe.utils.escape_html(r.label)}</div>
				${r.id !== r.label ? `<div class="text-secondary" style="font-size:10px;">${frappe.utils.escape_html(r.id)}</div>` : ""}
			</div>
		`
			)
			.join("");

		container.html(items_html).show();
		container
			.find(".route-item")
			.hover(
				function () {
					$(this).css("background", "#f1f5f9");
				},
				function () {
					$(this).css("background", "#ffffff");
				}
			)
			.on("click", function () {
				onClick($(this));
				container.hide();
			});
	}

	$(document)
		.off("click.routeDropdown")
		.on("click.routeDropdown", (e) => {
			if (
				!$(e.target).closest(
					".rt-route-search-input, .rt-route-results-dropdown, .pl-route-search-input, .pl-route-results-dropdown"
				).length
			) {
				field.$wrapper.find(".rt-route-results-dropdown, .pl-route-results-dropdown").hide();
			}
		});

	field.$wrapper.find(".rt-route-search-input").on("focus input", function () {
		let r_idx = $(this).data("rule");
		let dropdown = field.$wrapper.find(`.rt-route-results-dropdown[data-rule="${r_idx}"]`);
		let input = $(this);
		let hidden = field.$wrapper.find(`.rt-route-hidden-val[data-rule="${r_idx}"]`);

		render_dropdown_items(input.val(), dropdown, ($item) => {
			input.val($item.data("label"));
			hidden
				.val($item.data("id"))
				.data("loading", $item.data("loading"))
				.data("offloading", $item.data("offloading"));
		});
	});

	field.$wrapper.find(".pl-route-search-input").on("focus input", function () {
		let r_idx = $(this).data("rule");
		let dropdown = field.$wrapper.find(`.pl-route-results-dropdown[data-rule="${r_idx}"]`);
		let input = $(this);

		render_dropdown_items(input.val(), dropdown, ($item) => {
			input.val($item.data("label"));
			let leg_row = frm.project_trip_rules.per_legs[r_idx];
			leg_row.leg = $item.data("id");
			leg_row.loading = $item.data("loading") || "";
			leg_row.off_loading = $item.data("offloading") || "";
			leg_row.trip_name = generate_single_leg_name(leg_row, frm);

			sync_project_trip_rules_to_doc(frm);
			render_project_pricing_ui(frm);
		});
	});

	field.$wrapper.find(".btn-toggle-tab").on("click", function (e) {
		e.preventDefault();
		frm._active_pricing_tab = $(this).data("tab");
		render_project_pricing_ui(frm);
	});

	field.$wrapper.find(".btn-sort-priority").on("click", function () {
		if (frm._active_pricing_tab === "round_trips") {
			(frm.project_trip_rules.round_trips || []).sort(
				(a, b) => (cint(a.priority) || 999) - (cint(b.priority) || 999)
			);
		} else {
			(frm.project_trip_rules.per_legs || []).sort(
				(a, b) => (cint(a.priority) || 999) - (cint(b.priority) || 999)
			);
		}
		sync_project_trip_rules_to_doc(frm);
		render_project_pricing_ui(frm);
		frappe.show_alert({ message: __("Pricing rules sorted by priority"), indicator: "green" });
	});

	field.$wrapper.find(".btn-import-pricing-excel").on("click", function () {
		open_pricing_excel_import_dialog(frm, frm._active_pricing_tab, routes, route_list);
	});

	field.$wrapper.find(".add-leg-to-rt-btn").on("click", function () {
		let r_idx = parseInt($(this).data("rule"));
		let hidden = field.$wrapper.find(`.rt-route-hidden-val[data-rule="${r_idx}"]`);
		let route_id = hidden.val();

		if (!route_id) {
			frappe.msgprint(__("Please search and select a Route Leg first."));
			return;
		}

		let rule = frm.project_trip_rules.round_trips[r_idx];
		rule.legs.push({
			leg: route_id,
			loading: hidden.data("loading") || "",
			off_loading: hidden.data("offloading") || "",
			container_type:
				field.$wrapper.find(`.select-rt-ctype-picker[data-rule="${r_idx}"]`).val() || "ALL",
			operation_type:
				field.$wrapper.find(`.select-rt-op-picker[data-rule="${r_idx}"]`).val() || "Full Container",
			activity:
				field.$wrapper.find(`.select-rt-act-picker[data-rule="${r_idx}"]`).val() || "Empty Collection",
		});

		rule.trip_name = generate_round_trip_name(rule.legs, frm);
		sync_project_trip_rules_to_doc(frm);
		render_project_pricing_ui(frm);
	});

	field.$wrapper.find("#ui-btn-add-rt").on("click", () => {
		const next_prio = (frm.project_trip_rules.round_trips || []).reduce(
			(max, r) => Math.max(max, cint(r.priority) || 0),
			0
		) + 1;

		frm.project_trip_rules.round_trips.push({
			trip_name: generate_round_trip_name([], frm),
			priority: next_prio,
			rate: 1000,
			uom: "TRIP",
			legs: [],
		});
		sync_project_trip_rules_to_doc(frm);
		render_project_pricing_ui(frm);
	});

	field.$wrapper.find(".delete-rt-btn").on("click", function () {
		let idx = parseInt($(this).data("rule"));
		frm.project_trip_rules.round_trips.splice(idx, 1);
		sync_project_trip_rules_to_doc(frm);
		render_project_pricing_ui(frm);
	});

	field.$wrapper.find(".remove-rt-leg-btn").on("click", function () {
		let r_idx = parseInt($(this).data("rule"));
		let l_idx = parseInt($(this).data("leg"));
		let rule = frm.project_trip_rules.round_trips[r_idx];

		rule.legs.splice(l_idx, 1);
		rule.trip_name = generate_round_trip_name(rule.legs, frm);
		sync_project_trip_rules_to_doc(frm);
		render_project_pricing_ui(frm);
	});

	field.$wrapper.find(".rt-name-input").on("change", function () {
		let idx = parseInt($(this).data("rule"));
		frm.project_trip_rules.round_trips[idx].trip_name = $(this).val();
		sync_project_trip_rules_to_doc(frm);
	});

	field.$wrapper.find(".rt-priority-input").on("change", function () {
		let idx = parseInt($(this).data("rule"));
		let val = cint($(this).val());
		frm.project_trip_rules.round_trips[idx].priority = val > 0 ? val : 1;
		sync_project_trip_rules_to_doc(frm);
	});

	field.$wrapper.find(".rt-rate-input").on("change", function () {
		let idx = parseInt($(this).data("rule"));
		frm.project_trip_rules.round_trips[idx].rate = flt($(this).val());
		sync_project_trip_rules_to_doc(frm);
	});

	field.$wrapper.find(".rt-uom-input").on("change", function () {
		let idx = parseInt($(this).data("rule"));
		frm.project_trip_rules.round_trips[idx].uom = $(this).val();
		sync_project_trip_rules_to_doc(frm);
	});

	// PER LEG LISTENERS
	field.$wrapper.find("#ui-btn-add-pl").on("click", () => {
		let default_leg = routes && routes.length > 0 ? routes[0] : null;
		const next_prio = (frm.project_trip_rules.per_legs || []).reduce(
			(max, r) => Math.max(max, cint(r.priority) || 0),
			0
		) + 1;

		let new_leg = {
			leg: default_leg ? default_leg.name : "",
			loading: default_leg ? default_leg.loading || "" : "",
			off_loading: default_leg ? default_leg.off_loading || "" : "",
			container_type: "ALL",
			operation_type: "Full Container",
			activity: "Empty Collection",
			priority: next_prio,
			rate: 500,
			uom: "Nos",
		};
		new_leg.trip_name = generate_single_leg_name(new_leg, frm);

		frm.project_trip_rules.per_legs.push(new_leg);
		sync_project_trip_rules_to_doc(frm);
		render_project_pricing_ui(frm);
	});

	field.$wrapper.find(".delete-pl-btn").on("click", function () {
		let idx = parseInt($(this).data("rule"));
		frm.project_trip_rules.per_legs.splice(idx, 1);
		sync_project_trip_rules_to_doc(frm);
		render_project_pricing_ui(frm);
	});

	field.$wrapper.find(".pl-ctype-select").on("change", function () {
		let idx = parseInt($(this).data("rule"));
		let leg_row = frm.project_trip_rules.per_legs[idx];
		leg_row.container_type = $(this).val();
		leg_row.trip_name = generate_single_leg_name(leg_row, frm);
		sync_project_trip_rules_to_doc(frm);
		render_project_pricing_ui(frm);
	});

	field.$wrapper.find(".pl-op-select").on("change", function () {
		let idx = parseInt($(this).data("rule"));
		let leg_row = frm.project_trip_rules.per_legs[idx];
		leg_row.operation_type = $(this).val();
		leg_row.trip_name = generate_single_leg_name(leg_row, frm);
		sync_project_trip_rules_to_doc(frm);
		render_project_pricing_ui(frm);
	});

	field.$wrapper.find(".pl-act-select").on("change", function () {
		let idx = parseInt($(this).data("rule"));
		frm.project_trip_rules.per_legs[idx].activity = $(this).val();
		sync_project_trip_rules_to_doc(frm);
	});

	field.$wrapper.find(".pl-name-input").on("change", function () {
		let idx = parseInt($(this).data("rule"));
		frm.project_trip_rules.per_legs[idx].trip_name = $(this).val();
		sync_project_trip_rules_to_doc(frm);
	});

	field.$wrapper.find(".pl-priority-input").on("change", function () {
		let idx = parseInt($(this).data("rule"));
		let val = cint($(this).val());
		frm.project_trip_rules.per_legs[idx].priority = val > 0 ? val : 1;
		sync_project_trip_rules_to_doc(frm);
	});

	field.$wrapper.find(".pl-rate-input").on("change", function () {
		let idx = parseInt($(this).data("rule"));
		frm.project_trip_rules.per_legs[idx].rate = flt($(this).val());
		sync_project_trip_rules_to_doc(frm);
	});

	field.$wrapper.find(".pl-uom-input").on("change", function () {
		let idx = parseInt($(this).data("rule"));
		frm.project_trip_rules.per_legs[idx].uom = $(this).val();
		sync_project_trip_rules_to_doc(frm);
	});
}

// ==========================================
// DRAG AND DROP REORDERING ENGINE
// ==========================================
function setup_pricing_drag_and_drop(frm, $wrapper) {
	let dragged_index = null;

	// 1. Round Trips Drag & Drop
	$wrapper.find(".draggable-rt-card").each(function () {
		const el = this;

		el.addEventListener("dragstart", function (e) {
			dragged_index = parseInt($(this).data("rule"));
			e.dataTransfer.effectAllowed = "move";
			e.dataTransfer.setData("text/plain", dragged_index);
			$(this).css("opacity", "0.4");
		});

		el.addEventListener("dragend", function () {
			$(this).css("opacity", "1");
			$wrapper.find(".draggable-rt-card").css("border-top", "1px solid #cbd5e1");
		});

		el.addEventListener("dragover", function (e) {
			e.preventDefault();
			e.dataTransfer.dropEffect = "move";
			$(this).css("border-top", "3px solid #007fff");
		});

		el.addEventListener("dragleave", function () {
			$(this).css("border-top", "1px solid #cbd5e1");
		});

		el.addEventListener("drop", function (e) {
			e.preventDefault();
			$(this).css("border-top", "1px solid #cbd5e1");
			let target_index = parseInt($(this).data("rule"));

			if (dragged_index !== null && dragged_index !== target_index) {
				let list = frm.project_trip_rules.round_trips;
				let moved_item = list.splice(dragged_index, 1)[0];
				list.splice(target_index, 0, moved_item);

				list.forEach((item, idx) => {
					item.priority = idx + 1;
				});

				sync_project_trip_rules_to_doc(frm);
				render_project_pricing_ui(frm);
				frappe.show_alert({
					message: __("Round trip moved to priority #{0}", [target_index + 1]),
					indicator: "green",
				});
			}
		});
	});

	// 2. Per Leg Rows Drag & Drop
	$wrapper.find(".draggable-pl-row").each(function () {
		const el = this;

		el.addEventListener("dragstart", function (e) {
			dragged_index = parseInt($(this).data("rule"));
			e.dataTransfer.effectAllowed = "move";
			e.dataTransfer.setData("text/plain", dragged_index);
			$(this).css("opacity", "0.4");
		});

		el.addEventListener("dragend", function () {
			$(this).css("opacity", "1");
			$wrapper.find(".draggable-pl-row").css("border-top", "");
		});

		el.addEventListener("dragover", function (e) {
			e.preventDefault();
			e.dataTransfer.dropEffect = "move";
			$(this).css("border-top", "3px solid #007fff");
		});

		el.addEventListener("dragleave", function () {
			$(this).css("border-top", "");
		});

		el.addEventListener("drop", function (e) {
			e.preventDefault();
			$(this).css("border-top", "");
			let target_index = parseInt($(this).data("rule"));

			if (dragged_index !== null && dragged_index !== target_index) {
				let list = frm.project_trip_rules.per_legs;
				let moved_item = list.splice(dragged_index, 1)[0];
				list.splice(target_index, 0, moved_item);

				list.forEach((item, idx) => {
					item.priority = idx + 1;
				});

				sync_project_trip_rules_to_doc(frm);
				render_project_pricing_ui(frm);
				frappe.show_alert({
					message: __("Per leg rule moved to priority #{0}", [target_index + 1]),
					indicator: "green",
				});
			}
		});
	});
}

// ==========================================
// EXCEL / CSV IMPORT MODAL & PARSER
// ==========================================
function open_pricing_excel_import_dialog(frm, active_tab, routes, route_list) {
	let parsed_rows = [];

	const d = new frappe.ui.Dialog({
		title: __("Import Trip Pricing Rules from Excel / CSV"),
		fields: [
			{
				label: __("Pricing Rule Category"),
				fieldname: "target_category",
				fieldtype: "Select",
				options: [
					{ label: __("Round Trip / Multi-Leg Combinations"), value: "round_trips" },
					{ label: __("Per Leg Fallback Rates"), value: "per_legs" },
				],
				default: active_tab === "per_legs" ? "per_legs" : "round_trips",
			},
			{
				label: __("Import Mode"),
				fieldname: "import_mode",
				fieldtype: "Select",
				options: [
					{ label: __("Append to existing rules"), value: "append" },
					{ label: __("Replace existing rules"), value: "replace" },
				],
				default: "append",
			},
			{
				fieldname: "template_actions_html",
				fieldtype: "HTML",
			},
			{
				fieldname: "file_upload_html",
				fieldtype: "HTML",
			},
			{
				fieldname: "preview_html",
				fieldtype: "HTML",
			},
		],
		primary_action_label: __("Import Rules"),
		primary_action: () => {
			if (!parsed_rows || !parsed_rows.length) {
				frappe.msgprint(__("Please upload a valid Excel or CSV file first."));
				return;
			}

			const values = d.get_values();
			const target = values.target_category;
			const is_replace = values.import_mode === "replace";

			if (is_replace) {
				frm.project_trip_rules[target] = [];
			}

			let added_count = 0;

			if (target === "round_trips") {
				let current_rt = null;

				parsed_rows.forEach((row) => {
					let sr_no = (
						row["Priority"] ||
						row["priority"] ||
						row["SR NO"] ||
						row["Sr No"] ||
						row["sr_no"] ||
						row["Order"] ||
						""
					)
						.toString()
						.trim();

					let item_name = (
						row["Item / Service Name"] ||
						row["Trip Name"] ||
						row["trip_name"] ||
						""
					)
						.toString()
						.trim();

					let rate_raw =
						row["Rate (SAR)"] !== undefined && row["Rate (SAR)"] !== ""
							? row["Rate (SAR)"]
							: row["Rate"] !== undefined && row["Rate"] !== ""
							? row["Rate"]
							: "";

					let route_leg_raw = (row["Route Leg"] || row["Route"] || row["leg"] || "")
						.toString()
						.trim();

					if (!route_leg_raw && !item_name && !rate_raw) return;

					let is_new_trip =
						sr_no !== "" || item_name !== "" || rate_raw !== "" || current_rt === null;

					let raw_ctype = (row["Container Type"] || row["container_type"] || "ALL")
						.toString()
						.trim();
					let norm_ctype = raw_ctype.replace(/\s+/g, "").toUpperCase();
					if (!["20DC", "40DC", "20HC", "40HC", "ALL"].includes(norm_ctype)) {
						norm_ctype = raw_ctype || "ALL";
					}

					let op_type = (
						row["Operation Type"] ||
						row["operation_type"] ||
						"Full Container"
					)
						.toString()
						.trim();

					let activity = (
						row["Activity"] ||
						row["activity"] ||
						"Empty Collection"
					)
						.toString()
						.trim();

					let uom = (row["UOM"] || row["uom"] || "TRIP").toString().trim();

					let matched = route_list.find(
						(r) =>
							r.id.toLowerCase() === route_leg_raw.toLowerCase() ||
							r.label.toLowerCase() === route_leg_raw.toLowerCase() ||
							(r.loading &&
								r.off_loading &&
								`${r.loading}/${r.off_loading}`.toLowerCase() === route_leg_raw.toLowerCase())
					);

					let loading = "";
					let offloading = "";
					if (matched) {
						loading = matched.loading || "";
						offloading = matched.off_loading || "";
					} else if (route_leg_raw.includes("/")) {
						let parts = route_leg_raw.split("/");
						loading = parts[0].trim();
						offloading = parts[1].trim();
					}

					let leg_obj = {
						leg: matched ? matched.id : route_leg_raw,
						loading: loading,
						off_loading: offloading,
						container_type: norm_ctype,
						operation_type: op_type,
						activity: activity,
					};

					if (is_new_trip) {
						let existing_max_priority = (frm.project_trip_rules.round_trips || []).reduce(
							(m, r) => Math.max(m, cint(r.priority) || 0),
							0
						);
						let priority_val = cint(sr_no) > 0 ? cint(sr_no) : existing_max_priority + 1;
						let rate_val = flt(rate_raw) || 0;

						current_rt = {
							trip_name: item_name,
							priority: priority_val,
							rate: rate_val,
							uom: uom || "TRIP",
							legs: [],
						};

						if (route_leg_raw) {
							current_rt.legs.push(leg_obj);
						}

						frm.project_trip_rules.round_trips.push(current_rt);
						added_count++;
					} else if (current_rt && route_leg_raw) {
						current_rt.legs.push(leg_obj);
					}
				});

				frm.project_trip_rules.round_trips.forEach((rt) => {
					if (!rt.trip_name && rt.legs && rt.legs.length) {
						rt.trip_name = generate_round_trip_name(rt.legs, frm);
					}
				});
			} else {
				parsed_rows.forEach((row) => {
					let raw_route = (row["Route Leg"] || row["Route"] || row["leg"] || "")
						.toString()
						.trim();
					if (!raw_route) return;

					let matched = route_list.find(
						(r) =>
							r.id.toLowerCase() === raw_route.toLowerCase() ||
							r.label.toLowerCase() === raw_route.toLowerCase() ||
							(r.loading &&
								r.off_loading &&
								`${r.loading}/${r.off_loading}`.toLowerCase() === raw_route.toLowerCase())
					);

					let loading = matched
						? matched.loading
						: raw_route.includes("/")
						? raw_route.split("/")[0].trim()
						: (row["Loading"] || "").trim();
					let offloading = matched
						? matched.off_loading
						: raw_route.includes("/")
						? raw_route.split("/")[1].trim()
						: (row["Off Loading"] || "").trim();

					let raw_ctype = (row["Container Type"] || row["container_type"] || "ALL")
						.toString()
						.trim();
					let norm_ctype = raw_ctype.replace(/\s+/g, "").toUpperCase();
					if (!["20DC", "40DC", "20HC", "40HC", "ALL"].includes(norm_ctype)) {
						norm_ctype = raw_ctype || "ALL";
					}

					let existing_max_priority = (frm.project_trip_rules.per_legs || []).reduce(
						(m, r) => Math.max(m, cint(r.priority) || 0),
						0
					);
					let raw_prio =
						row["Priority"] ||
						row["priority"] ||
						row["SR NO"] ||
						row["Sr No"] ||
						row["sr_no"] ||
						row["Order"];

					let new_leg = {
						leg: matched ? matched.id : raw_route,
						loading: loading,
						off_loading: offloading,
						container_type: norm_ctype,
						operation_type: (
							row["Operation Type"] ||
							row["operation_type"] ||
							"Full Container"
						).trim(),
						activity: (row["Activity"] || row["activity"] || "Empty Collection").trim(),
						priority: cint(raw_prio) > 0 ? cint(raw_prio) : existing_max_priority + 1,
						rate: flt(row["Rate (SAR)"] || row["Rate"] || row["rate"] || 0),
						uom: (row["UOM"] || row["uom"] || "Nos").trim(),
					};

					new_leg.trip_name =
						(
							row["Item / Service Name"] ||
							row["Trip Name"] ||
							row["Item Name"] ||
							""
						).trim() || generate_single_leg_name(new_leg, frm);

					frm.project_trip_rules.per_legs.push(new_leg);
					added_count++;
				});
			}

			sync_project_trip_rules_to_doc(frm);
			render_project_pricing_ui(frm);
			d.hide();

			frappe.show_alert({
				message: __("Successfully imported {0} pricing rule(s).", [added_count]),
				indicator: "green",
			});
		},
	});

	function update_template_links() {
		let cat = d.get_value("target_category");

		let html = `
			<div class="mb-3 p-2 rounded" style="background:#f8fafc; border:1px solid #e2e8f0;">
				<div class="d-flex justify-content-between align-items-center">
					<div>
						<span class="font-weight-bold small text-dark"><i class="fa fa-download mr-1"></i> Download Sample Template</span>
						<div class="text-muted" style="font-size:11px;">Includes Priority, Route Leg, Container Type, Rates, etc.</div>
					</div>
					<div>
						<button type="button" class="btn btn-xs btn-default font-weight-bold btn-dl-template-csv mr-1">
							<i class="fa fa-file-text-o mr-1"></i> CSV Template
						</button>
						<button type="button" class="btn btn-xs btn-default font-weight-bold btn-dl-template-xlsx">
							<i class="fa fa-file-excel-o mr-1 text-success"></i> Excel Template
						</button>
					</div>
				</div>
			</div>
		`;
		d.get_field("template_actions_html").$wrapper.html(html);

		d.get_field("template_actions_html")
			.$wrapper.find(".btn-dl-template-csv")
			.on("click", () => {
				download_pricing_template(cat, "csv", route_list);
			});
		d.get_field("template_actions_html")
			.$wrapper.find(".btn-dl-template-xlsx")
			.on("click", () => {
				download_pricing_template(cat, "xlsx", route_list);
			});
	}

	function render_file_input() {
		let html = `
			<div class="form-group mb-2">
				<label class="control-label small font-weight-bold mb-1">Select Excel or CSV File (.xlsx, .xls, .csv)</label>
				<input type="file" id="pricing-import-file-elem" class="form-control" accept=".xlsx, .xls, .csv" style="padding:4px 6px; font-size:12px; height:auto;" />
			</div>
		`;
		d.get_field("file_upload_html").$wrapper.html(html);

		d.get_field("file_upload_html")
			.$wrapper.find("#pricing-import-file-elem")
			.on("change", function (e) {
				let file = e.target.files && e.target.files[0];
				if (!file) return;

				read_pricing_file(file, (err, rows) => {
					if (err) {
						frappe.msgprint({
							title: __("Import Error"),
							indicator: "red",
							message: err.message,
						});
						return;
					}
					parsed_rows = rows || [];
					render_preview(parsed_rows);
				});
			});
	}

	function render_preview(rows) {
		let $preview = d.get_field("preview_html").$wrapper;
		if (!rows || !rows.length) {
			$preview.html("");
			return;
		}

		let headers = Object.keys(rows[0]).slice(0, 8);
		let sample_rows = rows.slice(0, 8);

		let html = `
			<div class="mt-2">
				<span class="font-weight-bold small text-muted text-uppercase">Found ${rows.length} rows (Previewing first ${sample_rows.length}):</span>
				<div style="max-height:180px; overflow-y:auto; border:1px solid #cbd5e1; border-radius:4px; margin-top:4px;">
					<table class="table table-bordered table-sm mb-0" style="font-size:11px;">
						<thead class="bg-light">
							<tr>${headers.map((h) => `<th style="padding:4px;">${frappe.utils.escape_html(h)}</th>`).join("")}</tr>
						</thead>
						<tbody>
							${sample_rows
								.map(
									(r) => `
								<tr>${headers.map((h) => `<td style="padding:4px;">${frappe.utils.escape_html(r[h] !== undefined ? String(r[h]) : "")}</td>`).join("")}</tr>
							`
								)
								.join("")}
						</tbody>
					</table>
				</div>
			</div>
		`;
		$preview.html(html);
	}

	d.fields_dict.target_category.$input.on("change", () => {
		update_template_links();
	});

	d.show();
	update_template_links();
	render_file_input();
}

function download_pricing_template(category, format, route_list) {
	let data = [];

	if (category === "round_trips") {
		data = [
			{
				"Priority": 1,
				"SR NO": 1,
				"Route Leg": "ABSA TML DMM/AL-HAJRI TML JUB",
				"Container Type": "40 HC",
				"Operation Type": "Empty Container",
				"Activity": "Empty Collection",
				"Item / Service Name": "DMM-JUB-DMM 1 X 40FT",
				"Rate (SAR)": 796,
				"UOM": "TRIP",
			},
			{
				"Priority": "",
				"SR NO": "",
				"Route Leg": "AL-HAJRI TML JUB/PLF JUB",
				"Container Type": "40 HC",
				"Operation Type": "Empty Container",
				"Activity": "Empty Delivery",
				"Item / Service Name": "",
				"Rate (SAR)": "",
				"UOM": "TRIP",
			},
			{
				"Priority": "",
				"SR NO": "",
				"Route Leg": "PLF JUB/AL-HAJRI TML JUB",
				"Container Type": "40 HC",
				"Operation Type": "Full Container",
				"Activity": "Full Receive",
				"Item / Service Name": "",
				"Rate (SAR)": "",
				"UOM": "TRIP",
			},
		];
	} else {
		let sample_route = route_list && route_list.length > 0 ? route_list[0].label : "DMM/JUB";
		data = [
			{
				"Priority": 1,
				"SR NO": 1,
				"Route Leg": sample_route,
				"Container Type": "40 HC",
				"Operation Type": "Full Container",
				"Activity": "Empty Collection",
				"Item / Service Name": "",
				"Rate (SAR)": 500,
				"UOM": "Nos",
			},
		];
	}

	let filename = `${category}_pricing_template`;

	if (format === "xlsx" && window.XLSX) {
		let ws = XLSX.utils.json_to_sheet(data);
		let wb = XLSX.utils.book_new();
		XLSX.utils.book_append_sheet(wb, ws, "Pricing_Rules");
		XLSX.writeFile(wb, `${filename}.xlsx`);
	} else {
		let headers = Object.keys(data[0]);
		let csv_lines = [headers.join(",")];

		data.forEach((row) => {
			let line = headers
				.map((h) => `"${(row[h] !== undefined ? row[h] : "").toString().replace(/"/g, '""')}"`)
				.join(",");
			csv_lines.push(line);
		});

		let blob = new Blob([csv_lines.join("\n")], { type: "text/csv;charset=utf-8;" });
		let link = document.createElement("a");
		link.href = URL.createObjectURL(blob);
		link.download = `${filename}.csv`;
		document.body.appendChild(link);
		link.click();
		document.body.removeChild(link);
	}
}

function read_pricing_file(file, callback) {
	let is_excel = file.name.endsWith(".xlsx") || file.name.endsWith(".xls");
	let reader = new FileReader();

	if (is_excel) {
		reader.onload = function (e) {
			let data = new Uint8Array(e.target.result);

			function process_sheet() {
				try {
					let workbook = XLSX.read(data, { type: "array" });
					let first_sheet = workbook.SheetNames[0];
					let rows = XLSX.utils.sheet_to_json(workbook.Sheets[first_sheet], { defval: "" });
					callback(null, rows);
				} catch (err) {
					callback(err);
				}
			}

			if (window.XLSX) {
				process_sheet();
			} else if (frappe.require) {
				frappe.require("/assets/frappe/js/lib/xlsx.full.min.js", () => {
					if (window.XLSX) {
						process_sheet();
					} else {
						callback(new Error(__("SheetJS library not available. Please upload as CSV.")));
					}
				});
			} else {
				callback(new Error(__("Excel parser unavailable. Please upload as CSV.")));
			}
		};
		reader.readAsArrayBuffer(file);
	} else {
		reader.onload = function (e) {
			try {
				let text = e.target.result;
				let rows = parse_csv_content(text);
				callback(null, rows);
			} catch (err) {
				callback(err);
			}
		};
		reader.readAsText(file);
	}
}

function parse_csv_content(text) {
	let lines = text.split(/\r\n|\n/).filter((l) => l.trim().length > 0);
	if (!lines.length) return [];

	function parse_line(line) {
		let entries = [];
		let inside_quote = false;
		let entry = "";
		for (let i = 0; i < line.length; i++) {
			let c = line[i];
			if (c === '"') {
				if (inside_quote && line[i + 1] === '"') {
					entry += '"';
					i++;
				} else {
					inside_quote = !inside_quote;
				}
			} else if (c === "," && !inside_quote) {
				entries.push(entry.trim());
				entry = "";
			} else {
				entry += c;
			}
		}
		entries.push(entry.trim());
		return entries;
	}

	let headers = parse_line(lines[0]).map((h) => h.replace(/^["']|["']$/g, "").trim());
	let result = [];
	for (let i = 1; i < lines.length; i++) {
		let vals = parse_line(lines[i]);
		if (vals.length === 1 && !vals[0]) continue;
		let obj = {};
		headers.forEach((h, idx) => {
			let val = vals[idx] !== undefined ? vals[idx].replace(/^["']|["']$/g, "").trim() : "";
			obj[h] = val;
		});
		result.push(obj);
	}
	return result;
}

function setup_field_copy_buttons(frm) {
	const target_fields = [
		{ fieldname: "custom_mandatory_waybill_fields", label: __("Mandatory Waybill Fields") },
		{ fieldname: "custom_mandatory_sales_order_fields", label: __("Mandatory Sales Order Fields") },
		{ fieldname: "custom_hidden_waybill_fields", label: __("Hidden Waybill Fields") },
		{ fieldname: "custom_hidden_sales_order_fields", label: __("Hidden Sales Order Fields") },
	];

	target_fields.forEach((target) => {
		const field = frm.get_field(target.fieldname);
		if (!field || !field.$wrapper) return;

		field.$wrapper.find(".btn-copy-from-project").remove();

		const $btn =$(`
			<div class="mt-2 btn-copy-from-project">
				<button type="button" class="btn btn-xs btn-default text-muted">
					<i class="fa fa-copy mr-1"></i> ${__("Copy from Project")}
				</button>
			</div>
		`);

		$btn.find("button").on("click", () => {
			prompt_copy_field_values(frm, target.fieldname, target.label);
		});

		field.$wrapper.append($btn);
	});
}

function prompt_copy_field_values(frm, fieldname, field_label) {
	const d = new frappe.ui.Dialog({
		title: __("Copy {0}", [field_label]),
		fields: [
			{
				label: __("Source Project"),
				fieldname: "source_project",
				fieldtype: "Link",
				options: "Project",
				reqd: 1,
				get_query: () => ({
					filters: { name: ["!=", frm.doc.name || ""] },
				}),
			},
			{
				label: __("Replace Existing Values"),
				fieldname: "overwrite",
				fieldtype: "Check",
				default: 0,
				description: __("Check to clear existing selections before copying."),
			},
		],
		primary_action_label: __("Copy"),
		primary_action: async (values) => {
			d.hide();
			frappe.dom.freeze(__("Copying fields..."));

			try {
				const source_doc = await frappe.db.get_doc("Project", values.source_project);
				const source_rows = source_doc[fieldname] || [];

				if (!source_rows.length) {
					frappe.msgprint(__("Source project has no data for {0}.", [field_label]));
					return;
				}

				if (values.overwrite) {
					frm.clear_table(fieldname);
				}

				const current_values = new Set((frm.doc[fieldname] || []).map((r) => r.field));

				let added_count = 0;
				source_rows.forEach((row) => {
					if (row.field && !current_values.has(row.field)) {
						const child = frm.add_child(fieldname);
						child.field = row.field;
						current_values.add(row.field);
						added_count++;
					}
				});

				frm.refresh_field(fieldname);

				frappe.show_alert({
					message: __("Added {0} items to {1}.", [added_count, field_label]),
					indicator: "green",
				});
			} catch (err) {
				frappe.msgprint({
					title: __("Error"),
					message: err.message || __("Failed to fetch source project."),
					indicator: "red",
				});
			} finally {
				frappe.dom.unfreeze();
			}
		},
	});

	d.show();
}

function set_inbound_route_filter(frm) {
    frm.set_query('custom_inbound_route', function() {
        // Collect all distinct transport_route values from the child table
        let allowed_routes = (frm.doc.custom_fleeto_project_routes || [])
            .map(row => row.transport_route)
            .filter(Boolean);

        // Remove duplicates
        allowed_routes = [...new Set(allowed_routes)];

        // If no routes are present in the table, return a non-matching filter
        // so arbitrary routes cannot be selected
        if (!allowed_routes.length) {
            return {
                filters: {
                    name: ['in', ['']]
                }
            };
        }

        return {
            filters: {
                name: ['in', allowed_routes]
            }
        };
    });
}

function set_status_indicator(frm) {
    const status_colors = {
        "Open": "red",
        "Hold": "yellow",
        "Completed": "green",
        "Cancelled": "grey"
    };

    const status = frm.doc.custom_cstatus;
    if (status) {
        const color = status_colors[status] || "grey";
        frm.page.set_indicator(__(status), color);
    } else {
        frm.page.clear_indicator();
    }
}

function open_status_dialog(frm) {
    const d = new frappe.ui.Dialog({
        title: __("Set Project Status"),
        fields: [
            {
                fieldname: "status",
                fieldtype: "Select",
                label: __("Status"),
                reqd: 1,
                options: ["", "Open", "Hold", "Completed", "Cancelled"].join("\n"),
                default: frm.doc.custom_cstatus || "",
            },
        ],
        primary_action_label: __("Update Status"),
        primary_action(values) {
            d.hide();
            const status = values.status;

            const update_custom_status = () =>
                frappe.db.set_value("Project", frm.doc.name, "custom_cstatus", status);

            const done = () => {
                frappe.show_alert({
                    message: __("Status updated to {0}", [status]),
                    indicator: "green",
                });
                frm.reload_doc();
            };

            if (status === "Open" || status === "Hold") {
                update_custom_status().then(done);
            } else {
                frappe.confirm(
                    __("Set Project and all Tasks to status {0}?", [status.bold()]),
                    () => {
                        frappe
                            .xcall("erpnext.projects.doctype.project.project.set_project_status", {
                                project: frm.doc.name,
                                status: status,
                            })
                            .then(update_custom_status)
                            .then(done);
                    }
                );
            }
        },
    });
    d.show();
}

/** Unique, trimmed loading values from the project routes table */
function get_unique_loadings(frm) {
    const seen = new Map();
    (frm.doc.custom_fleeto_project_routes || []).forEach(r => {
        const v = (r.loading || '').trim();
        if (v && !seen.has(v.toUpperCase())) seen.set(v.toUpperCase(), v);
    });
    return [...seen.values()];
}

/** Transport routes in the project routes table whose loading = given loading */
function get_routes_for_loading(frm, loading) {
	const key = (loading || "").trim().toUpperCase();
	if (!key) return [];
	return [
		...new Set(
			(frm.doc.custom_fleeto_project_routes || [])
				.filter((r) => (r.loading || "").trim().toUpperCase() === key && r.transport_route)
				.map((r) => r.transport_route),
		),
	];
}

function set_inbound_loading_options(frm) {
	const grid =
		frm.fields_dict.custom_inbound_routes && frm.fields_dict.custom_inbound_routes.grid;
	if (!grid) return;
	const options = [""].concat(get_unique_loadings(frm)).join("\n");
	grid.update_docfield_property("loading_location", "options", options);
	frm.refresh_field("custom_inbound_routes");
}

function set_inbound_routes_table_filter(frm) {
	frm.set_query("transport_route", "custom_inbound_routes", function (doc, cdt, cdn) {
		const row = locals[cdt][cdn];
		const allowed = get_routes_for_loading(frm, row.loading_location);
		return { filters: { name: ["in", allowed.length ? allowed : [""]] } };
	});
}

function validate_inbound_routes(frm) {
	const seen = new Set();
	for (const row of frm.doc.custom_inbound_routes || []) {
		const key = (row.loading_location || "").trim().toUpperCase();
		if (seen.has(key)) {
			frappe.throw(
				__("Row #{0}: Loading Location {1} is already mapped.", [
					row.idx,
					row.loading_location,
				]),
			);
		}
		seen.add(key);

		if (!get_routes_for_loading(frm, row.loading_location).includes(row.transport_route)) {
			frappe.throw(
				__("Row #{0}: Route {1} does not have loading {2} in the project routes.", [
					row.idx,
					row.transport_route,
					row.loading_location,
				]),
			);
		}
	}
}

const CM_CONTAINER_TYPES = ["20DC", "40DC", "20HC", "40HC"];
const CM_TRIP_CATEGORIES = ["One Way", "Round Trip", "Additional Service"];
const CM_DEFAULT_TRIP_CATEGORY = "One Way";

function is_monthly_contract_transport(frm) {
	const system = (frm.doc.custom_transportation_system || "").trim();
	return system === "Monthly Basic" || system === "Container Movement";
}

function is_container_movement_transport(frm) {
	return (frm.doc.custom_transportation_system || "").trim() === "Container Movement";
}

function get_project_assigned_vehicle_names(frm) {
	return (frm.doc.custom_assigned_trucks || [])
		.map((r) => (r.vehicle || "").trim())
		.filter(Boolean);
}

function get_project_transport_route_names(frm) {
	return [
		...new Set(
			(frm.doc.custom_fleeto_project_routes || [])
				.map((r) => (r.transport_route || "").trim())
				.filter(Boolean),
		),
	];
}

function get_project_fleet_route_rows(frm) {
	return (frm.doc.custom_fleeto_project_routes || [])
		.map((row, idx) => {
			const route = (row.transport_route || "").trim();
			if (!route) return null;
			return {
				idx,
				route,
				operation_type: normalize_operation_type(row.custom_operation_type),
				km: flt(row.km),
				route_type: (row.route_type || "").trim(),
				loading: (row.loading || "").trim(),
				off_loading: (row.off_loading || "").trim(),
			};
		})
		.filter(Boolean);
}

function normalize_container_default_rates(raw) {
	const out = {};
	CM_CONTAINER_TYPES.forEach((type) => {
		out[type] = 0;
	});
	if (!raw) return out;
	if (typeof raw === "number" || typeof raw === "string") {
		const shared = flt(raw);
		CM_CONTAINER_TYPES.forEach((type) => {
			out[type] = shared;
		});
		return out;
	}
	CM_CONTAINER_TYPES.forEach((type) => {
		out[type] = flt(raw[type]);
	});
	return out;
}

function read_chargeable_json_payload(frm) {
	const empty = {
		sets: [],
		container_rates: [],
		container_sets: [],
		container_item: "",
		monthly_item: "",
		container_default_rates: normalize_container_default_rates(null),
	};
	let raw = frm.doc.custom_monthly_chargeable_sets;
	try {
		if (!raw) return empty;
		const parsed = typeof raw === "string" ? JSON.parse(raw) : raw;
		if (Array.isArray(parsed)) {
			return { ...empty, sets: parsed };
		}
		const defaults =
			parsed && parsed.container_default_rates
				? parsed.container_default_rates
				: parsed && parsed.container_default_rate
					? parsed.container_default_rate
					: null;
		const sets = Array.isArray(parsed?.sets) ? parsed.sets : [];
		let monthly_item = ((parsed && parsed.monthly_item) || "").trim();
		if (!monthly_item) {
			const from_set = sets.find((entry) => entry && (entry.item || "").trim());
			monthly_item = from_set ? (from_set.item || "").trim() : "";
		}
		return {
			sets,
			container_rates: Array.isArray(parsed?.container_rates) ? parsed.container_rates : [],
			container_sets: Array.isArray(parsed?.container_sets) ? parsed.container_sets : [],
			container_item: ((parsed && parsed.container_item) || "").trim(),
			monthly_item,
			container_default_rates: normalize_container_default_rates(defaults),
		};
	} catch (e) {
		return empty;
	}
}

function write_chargeable_json_payload(frm, payload) {
	const monthly_item = (payload.monthly_item || "").trim();
	const sets = (payload.sets || []).map((entry) => {
		if (!entry || typeof entry !== "object") return entry;
		return { ...entry, item: monthly_item || (entry.item || "").trim() };
	});
	const json = JSON.stringify({
		sets,
		monthly_item,
		container_item: (payload.container_item || "").trim(),
		container_default_rates: normalize_container_default_rates(
			payload.container_default_rates,
		),
		container_sets: [],
		container_rates: payload.container_rates || [],
	});
	if (frm.fields_dict.custom_monthly_chargeable_sets) {
		frm.doc.custom_monthly_chargeable_sets = json;
		frm.dirty();
	} else {
		frappe.show_alert({
			message: __(
				"Monthly Chargeable Sets field is missing. Run bench migrate so Contract sets can be saved.",
			),
			indicator: "red",
		});
	}
}

function init_monthly_chargeable_sets(frm) {
	if (frm._monthly_sets_doc !== frm.doc.name) {
		frm._monthly_chargeable_sets = null;
		frm._monthly_contract_item = null;
		frm._monthly_sets_doc = frm.doc.name;
	}
	if (frm._monthly_chargeable_sets) return;
	const payload = read_chargeable_json_payload(frm);
	let sets = payload.sets || [];
	if (!sets.length) {
		sets = build_monthly_sets_from_item_rows(frm);
	}
	frm._monthly_chargeable_sets = sets.map((entry, idx) => normalize_monthly_set(entry, idx));
	frm._monthly_contract_item =
		(payload.monthly_item || "").trim() ||
		(frm._monthly_chargeable_sets.find((entry) => (entry.item || "").trim()) || {}).item ||
		((frm.doc.custom_monthly_chargeable_items || []).find((r) => (r.item || "").trim()) || {})
			.item ||
		"";
	if (frm._monthly_contract_item) {
		frm._monthly_chargeable_sets.forEach((entry) => {
			entry.item = frm._monthly_contract_item;
		});
	}
}

function normalize_trip_category(value) {
	const raw = (value || "").trim();
	if (raw === "Round Trip A" || raw === "Round Trip B" || raw === "RoundTrip") {
		return "Round Trip";
	}
	if (raw === "OneWay") return "One Way";
	return CM_TRIP_CATEGORIES.includes(raw) ? raw : CM_DEFAULT_TRIP_CATEGORY;
}

function trip_category_from_route_type(route_type) {
	const raw = (route_type || "").trim().toLowerCase();
	if (raw === "roundtrip" || raw === "round trip") return "Round Trip";
	return "One Way";
}

function normalize_operation_type(value) {
	const raw = (value || "").trim().toUpperCase();
	if (!raw) return "";
	if (raw.includes("EMPTY")) return "Empty";
	if (raw.includes("FULL")) return "Full";
	return "";
}

const CM_CITY_PATH_SEP = " - ";

function parse_cities_from_route(route) {
	const parts = String(route || "")
		.split(/\s+[-\u2013]\s+/)
		.map((part) => part.trim())
		.filter(Boolean);
	return {
		city_1: parts[0] || "",
		city_2: parts[1] || "",
		city_3: parts[2] || "",
	};
}

function compose_city_path(city_1, city_2, city_3, trip_category) {
	const trip = normalize_trip_category(trip_category);
	const c1 = (city_1 || "").trim();
	const c2 = (city_2 || "").trim();
	const c3 = (city_3 || "").trim();
	if (trip === "Additional Service") return "";
	if (trip === "Round Trip") {
		return [c1, c2, c3].filter(Boolean).join(CM_CITY_PATH_SEP);
	}
	return [c1, c2].filter(Boolean).join(CM_CITY_PATH_SEP);
}

function normalize_container_rate_row(entry) {
	const trip_category = normalize_trip_category(entry && entry.trip_category);
	let city_1 = ((entry && entry.city_1) || "").trim();
	let city_2 = ((entry && entry.city_2) || "").trim();
	let city_3 = ((entry && entry.city_3) || "").trim();
	let route = ((entry && (entry.route || entry.transport_route)) || "").trim();
	if (trip_category !== "Additional Service") {
		if (!city_1 && !city_2 && route) {
			const parsed = parse_cities_from_route(route);
			city_1 = parsed.city_1;
			city_2 = parsed.city_2;
			city_3 = parsed.city_3;
		}
		if (trip_category !== "Round Trip") {
			city_3 = "";
		}
		const composed = compose_city_path(city_1, city_2, city_3, trip_category);
		if (composed) route = composed;
	} else {
		city_1 = "";
		city_2 = "";
		city_3 = "";
	}
	return {
		trip_category,
		route,
		city_1,
		city_2,
		city_3,
		container_type: ((entry && entry.container_type) || "").trim(),
		operation_type: normalize_operation_type(entry && entry.operation_type),
		km: flt(entry && entry.km),
		rate: flt(entry && (entry.rate || entry.price)),
	};
}

function container_rate_key(trip_category, route, container_type, operation_type) {
	return [
		normalize_trip_category(trip_category),
		(route || "").trim(),
		(container_type || "").trim(),
		normalize_operation_type(operation_type),
	].join("::");
}

function build_container_rates_from_legacy(frm, payload) {
	const rows = [];
	const seen = new Set();
	const push = (route, container_type, rate, extra) => {
		route = (route || "").trim();
		container_type = (container_type || "").trim();
		if (!route || !container_type) return;
		const row = normalize_container_rate_row({
			route,
			container_type,
			rate,
			...(extra || {}),
		});
		const key = container_rate_key(
			row.trip_category,
			row.route,
			row.container_type,
			row.operation_type,
		);
		if (seen.has(key)) return;
		seen.add(key);
		rows.push(row);
	};

	(payload.container_rates || []).forEach((row) => {
		push(row.route || row.transport_route, row.container_type, row.rate || row.price, row);
	});
	(payload.container_sets || []).forEach((entry) => {
		const type = (entry.container_type || "").trim();
		const rate = flt(entry.rate || entry.price);
		(entry.routes || []).forEach((route) => push(route, type, rate, entry));
	});
	if (!rows.length) {
		(frm.doc.custom_monthly_chargeable_items || []).forEach((row) => {
			push(row.transport_route, row.container_type, row.rate, row);
		});
	}
	return rows;
}

function init_container_chargeable_rates(frm) {
	if (frm._container_rates_doc !== frm.doc.name) {
		frm._container_chargeable_rates = null;
		frm._container_contract_item = null;
		frm._container_default_rates = null;
		frm._container_rates_doc = frm.doc.name;
	}
	if (frm._container_chargeable_rates) return;
	const payload = read_chargeable_json_payload(frm);
	let rates = payload.container_rates || [];
	if (!rates.length) {
		rates = build_container_rates_from_legacy(frm, payload);
	}
	frm._container_chargeable_rates = rates.map((entry) => normalize_container_rate_row(entry));
	frm._container_contract_item =
		(payload.container_item || "").trim() ||
		((frm.doc.custom_monthly_chargeable_items || []).find((r) => (r.item || "").trim()) || {})
			.item ||
		"";
	frm._container_default_rates = normalize_container_default_rates(
		payload.container_default_rates,
	);
}

function normalize_monthly_set(entry, idx) {
	const vehicles = Array.isArray(entry && entry.vehicles)
		? entry.vehicles.map((v) => (v || "").trim()).filter(Boolean)
		: [];
	let vehicle_qty = cint(entry && entry.vehicle_qty);
	if (vehicle_qty <= 0) {
		vehicle_qty = vehicles.length || 0;
	}
	let rate = flt(entry && entry.rate);
	const total_amount = flt(entry && entry.total_amount);
	if (rate <= 0 && total_amount > 0 && vehicle_qty > 0) {
		rate = total_amount / vehicle_qty;
	}
	return {
		name: (entry && entry.name) || __("Set {0}", [idx + 1]),
		item: (entry && entry.item) || "",
		rate,
		total_amount: rate > 0 && vehicle_qty > 0 ? rate * vehicle_qty : total_amount,
		vehicle_qty,
		vehicles,
	};
}

function sync_monthly_set_total_from_rate(entry) {
	const rate = flt(entry && entry.rate);
	const qty = cint(entry && entry.vehicle_qty) || (entry.vehicles || []).length || 0;
	entry.rate = rate;
	entry.total_amount = rate > 0 && qty > 0 ? rate * qty : 0;
}

function build_monthly_sets_from_item_rows(frm) {
	const groups = {};
	(frm.doc.custom_monthly_chargeable_items || []).forEach((row) => {
		const item = (row.item || "").trim();
		const vehicle = (row.vehicle || "").trim();
		const rate = flt(row.rate);
		if (!item || !vehicle) return;
		const key = `${item}::${rate}`;
		if (!groups[key]) {
			groups[key] = { item, total_amount: 0, vehicles: [], rate };
		}
		if (!groups[key].vehicles.includes(vehicle)) {
			groups[key].vehicles.push(vehicle);
			groups[key].total_amount = flt(groups[key].rate) * groups[key].vehicles.length;
		}
	});
	return Object.values(groups).map((g, idx) => ({
		name: __("Set {0}", [idx + 1]),
		item: g.item,
		rate: g.rate,
		total_amount: g.total_amount,
		vehicle_qty: g.vehicles.length,
		vehicles: g.vehicles,
	}));
}

function persist_monthly_chargeable_sets(frm) {
	init_monthly_chargeable_sets(frm);
	const existing = read_chargeable_json_payload(frm);
	const monthly_item = (frm._monthly_contract_item || "").trim();
	(frm._monthly_chargeable_sets || []).forEach((entry) => {
		entry.item = monthly_item;
	});
	write_chargeable_json_payload(frm, {
		sets: frm._monthly_chargeable_sets || [],
		monthly_item,
		container_item: existing.container_item || "",
		container_default_rates: existing.container_default_rates || {},
		container_rates: existing.container_rates || [],
	});
	sync_monthly_chargeable_item_rows(frm);
}

function persist_container_chargeable_rates(frm) {
	init_container_chargeable_rates(frm);
	const existing = read_chargeable_json_payload(frm);
	write_chargeable_json_payload(frm, {
		sets: existing.sets || [],
		monthly_item: existing.monthly_item || "",
		container_item: "",
		container_default_rates: frm._container_default_rates || {},
		container_rates: frm._container_chargeable_rates || [],
	});
	sync_container_chargeable_item_rows(frm);
}

function open_create_container_chargeable_from_project(frm) {
	if ((frm.doc.custom_transportation_system || "").trim() !== "Container Movement") {
		frappe.msgprint(
			__("Container Chargeable create is only for Container Movement projects."),
		);
		return;
	}
	if (frm.is_new() || !frm.doc.name) {
		frappe.msgprint(__("Save the Project first."));
		return;
	}
	init_container_chargeable_rates(frm);
	const city_path_options = build_contract_city_path_options(frm);
	if (!city_path_options.length) {
		frappe.msgprint(__("Add at least one city rate (type + price) first."));
		return;
	}

	const city_by_label = {};
	city_path_options.forEach((opt) => {
		city_by_label[opt.label] = opt;
	});

	const path_dialog = new frappe.ui.Dialog({
		title: __("Select City Path"),
		fields: [
			{
				fieldname: "city_path",
				label: __("City Path (Contract)"),
				fieldtype: "Select",
				options: [""].concat(city_path_options.map((opt) => opt.label)),
				reqd: 1,
			},
			{
				fieldname: "hint",
				fieldtype: "HTML",
				options: `<div class="text-muted small">${__(
					"Pick the contract city path first. Next you will choose booking and containers.",
				)}</div>`,
			},
		],
		primary_action_label: __("Next"),
		primary_action(values) {
			const city_label = (values.city_path || "").trim();
			const city_opt = city_by_label[city_label];
			if (!city_opt || !(city_opt.route || "").trim()) {
				frappe.msgprint(__("Select a city path from the contract."));
				return;
			}
			path_dialog.hide();
			open_create_container_chargeable_booking_dialog(frm, city_opt);
		},
	});
	path_dialog.show();
	if (city_path_options.length === 1) {
		path_dialog.set_value("city_path", city_path_options[0].label);
	}
}

function open_create_container_chargeable_booking_dialog(frm, city_opt) {
	frappe.call({
		method: "fleeto.api.monthly_chargeable.list_container_chargeable_bookings",
		args: { project: frm.doc.name },
		freeze: true,
		callback(r) {
			const bookings = r.message || [];
			if (!bookings.length) {
				frappe.msgprint(
					__("No submitted Project Bookings with containers found for this project."),
				);
				return;
			}

			const booking_by_label = {};
			bookings.forEach((b) => {
				booking_by_label[
					`${b.name} — ${b.customer || ""} (${b.container_count} ${__("containers")})`
				] = b.name;
				booking_by_label[b.name] = b.name;
			});

			const path_bits = [
				city_opt.route,
				city_opt.trip_category,
				city_opt.operation_type || __("Any"),
			]
				.filter(Boolean)
				.join(" · ");

			const dialog = new frappe.ui.Dialog({
				title: __("Create Chargeable Waybills"),
				size: "large",
				fields: [
					{
						fieldname: "city_path_info",
						fieldtype: "HTML",
						options: `<div class="mb-2 p-2 rounded" style="background:#eff6ff; border:1px solid #bfdbfe;">
							<div class="text-muted text-uppercase" style="font-size:10px; font-weight:700;">${__(
								"City path",
							)}</div>
							<div style="font-weight:800; color:#0f172a;">${frappe.utils.escape_html(path_bits)}</div>
						</div>`,
					},
					{
						fieldname: "sales_order",
						label: __("Project Booking"),
						fieldtype: "Select",
						options: [""].concat(
							bookings.map(
								(b) =>
									`${b.name} — ${b.customer || ""} (${b.container_count} ${__(
										"containers",
									)})`,
							),
						),
						reqd: 1,
						change() {
							refresh_project_container_chargeable_dialog(dialog, frm, city_opt);
						},
					},
					{
						fieldname: "booking_route_info",
						fieldtype: "HTML",
						options: `<div class="mb-2 p-2 rounded text-muted" style="background:#f8fafc; border:1px solid #e2e8f0;">${__(
							"Select a booking to load containers.",
						)}</div>`,
					},
					{
						fieldname: "containers",
						label: __("Containers"),
						fieldtype: "MultiCheck",
						options: [],
						columns: 2,
					},
					{
						fieldname: "submit",
						label: __("Submit after create"),
						fieldtype: "Check",
						default: 0,
					},
				],
				primary_action_label: __("Create"),
				secondary_action_label: __("Back"),
				secondary_action() {
					dialog.hide();
					open_create_container_chargeable_from_project(frm);
				},
				primary_action(values) {
					const label = (values.sales_order || "").trim();
					const sales_order = booking_by_label[label] || label.split(" — ")[0] || "";
					if (!sales_order) {
						frappe.msgprint(__("Select a Project Booking."));
						return;
					}
					if (!city_opt || !(city_opt.route || "").trim()) {
						frappe.msgprint(__("Select a city path from the contract."));
						return;
					}
					let selected = [];
					if (dialog.fields_dict.containers?.get_checked_options) {
						selected = dialog.fields_dict.containers.get_checked_options() || [];
					}
					if (!selected.length) {
						dialog.fields_dict.containers.$wrapper
							.find(":checkbox:checked")
							.each(function () {
								const value = (
									$(this).attr("data-unit") ||
									$(this).val() ||
									""
								).trim();
								if (value) selected.push(value);
							});
					}
					if (!selected.length) {
						frappe.msgprint(__("Select at least one container."));
						return;
					}

					frappe.call({
						method: "fleeto.api.monthly_chargeable.create_container_chargeable_waybills",
						args: {
							sales_order,
							city_path: city_opt.route,
							trip_category: city_opt.trip_category,
							operation_type: city_opt.operation_type,
							containers: selected,
							submit: cint(values.submit),
						},
						freeze: true,
						freeze_message: __("Creating chargeable waybills..."),
						callback(res) {
							const out = res.message || {};
							dialog.hide();
							const created = out.created || [];
							const skipped = out.skipped || [];
							let message = __("Created {0} chargeable waybill(s).", [
								created.length,
							]);
							if (skipped.length) {
								message +=
									"<br>" +
									__("Skipped {0}: {1}", [
										skipped.length,
										skipped
											.map((s) => {
												const container = frappe.utils.escape_html(
													s.container || "",
												);
												if ((s.reason || "") === "open" && s.waybill) {
													const link = frappe.utils.get_form_link(
														"Project Waybill",
														s.waybill,
														true,
													);
													return `${container} (${__("open")}: ${link})`;
												}
												return `${container} (${frappe.utils.escape_html(
													s.reason || "",
												)})`;
											})
											.join(", "),
									]);
							}
							frappe.msgprint({
								title: __("Container Chargeable"),
								indicator: created.length ? "green" : "orange",
								message,
							});
							if (created.length === 1) {
								frappe.set_route("Form", "Project Waybill", created[0]);
							} else if (created.length > 1) {
								frappe.route_options = {
									project: frm.doc.name,
									waybill_type: "Chargeable",
								};
								frappe.set_route("List", "Project Waybill");
							}
						},
					});
				},
			});

			dialog._booking_by_label = booking_by_label;
			dialog._city_opt = city_opt;
			dialog.show();
			if (bookings.length === 1) {
				dialog.set_value(
					"sales_order",
					`${bookings[0].name} — ${bookings[0].customer || ""} (${
						bookings[0].container_count
					} ${__("containers")})`,
				);
				refresh_project_container_chargeable_dialog(dialog, frm, city_opt);
			}
		},
	});
}

function build_contract_city_path_options(frm) {
	init_container_chargeable_rates(frm);
	const groups = {};
	(frm._container_chargeable_rates || []).forEach((row) => {
		if (flt(row.rate) <= 0) return;
		const trip_category = normalize_trip_category(row.trip_category);
		if (trip_category === "Additional Service") return;
		const route = (row.route || "").trim();
		const operation_type = normalize_operation_type(row.operation_type);
		if (!route) return;
		const key = [trip_category, route, operation_type].join("::");
		if (!groups[key]) {
			groups[key] = {
				trip_category,
				route,
				operation_type,
				city_1: (row.city_1 || "").trim(),
				city_2: (row.city_2 || "").trim(),
				city_3: (row.city_3 || "").trim(),
				label: `${route} | ${trip_category} | ${operation_type || __("Any")}`,
			};
		}
	});
	return Object.values(groups).sort((a, b) => {
		const cat = String(a.trip_category).localeCompare(String(b.trip_category));
		if (cat) return cat;
		const route = String(a.route).localeCompare(String(b.route));
		if (route) return route;
		return String(a.operation_type).localeCompare(String(b.operation_type));
	});
}

function refresh_project_container_chargeable_dialog(dialog, frm, city_opt) {
	city_opt = city_opt || dialog._city_opt || null;
	const label = (dialog.get_value("sales_order") || "").trim();
	const sales_order =
		(dialog._booking_by_label && dialog._booking_by_label[label]) ||
		label.split(" — ")[0] ||
		"";
	if (!sales_order) {
		dialog._booking_routes = [];
		dialog.fields_dict.booking_route_info.$wrapper.html(
			`<div class="mb-2 p-2 rounded text-muted" style="background:#f8fafc; border:1px solid #e2e8f0;">${__(
				"Select a booking to load containers.",
			)}</div>`,
		);
		dialog.fields_dict.containers.df.options = [];
		dialog.fields_dict.containers.refresh();
		return;
	}

	frappe.call({
		method: "fleeto.api.monthly_chargeable.get_container_chargeable_create_context",
		args: { sales_order },
		callback(r) {
			const ctx = r.message || {};
			const booking_routes = ctx.booking_routes || [];
			const containers = ctx.containers || [];
			dialog._booking_routes = booking_routes;
			dialog.fields_dict.booking_route_info.$wrapper.html(
				booking_routes.length
					? `<div class="mb-2 p-2 rounded" style="background:#f8fafc; border:1px solid #e2e8f0;">
						<div class="text-muted text-uppercase" style="font-size:10px; font-weight:700;">${__(
							"Booking routes (movement)",
						)}</div>
						<div style="font-weight:700;">${frappe.utils.escape_html(booking_routes.join(", "))}</div>
					</div>`
					: `<div class="mb-2 p-2 rounded text-muted" style="background:#f8fafc; border:1px solid #e2e8f0;">${__(
							"No booking routes. Waybill will use contract city path for pricing only.",
						)}</div>`,
			);
			dialog.fields_dict.containers.df.options = containers.map((c) => ({
				label: `${c.container_number} (${c.container_type || "-"})${
					c.has_rate ? "" : ` — ${__("no matching city rate")}`
				}`,
				value: c.container_number,
				checked: 0,
			}));
			dialog.fields_dict.containers.refresh();
		},
	});
}

function sync_monthly_chargeable_item_rows(frm) {
	if (!frm.fields_dict.custom_monthly_chargeable_items) return;
	const item = (frm._monthly_contract_item || "").trim();
	const rows = [];
	(frm._monthly_chargeable_sets || []).forEach((entry) => {
		const vehicles = entry.vehicles || [];
		const qty = cint(entry.vehicle_qty) || vehicles.length;
		let rate = flt(entry.rate);
		if (rate <= 0 && flt(entry.total_amount) > 0 && qty > 0) {
			rate = flt(entry.total_amount) / qty;
		}
		if (!item || !vehicles.length || rate <= 0) return;
		vehicles.forEach((vehicle) => {
			rows.push({ vehicle, item, rate });
		});
	});
	frm.clear_table("custom_monthly_chargeable_items");
	rows.forEach((row) => {
		const child = frm.add_child("custom_monthly_chargeable_items");
		child.vehicle = row.vehicle;
		child.item = row.item;
		child.rate = row.rate;
	});
	frm.refresh_field("custom_monthly_chargeable_items");
}

function sync_container_chargeable_item_rows(frm) {
	if (!frm.fields_dict.custom_monthly_chargeable_items) return;
	frm.clear_table("custom_monthly_chargeable_items");
	frm.refresh_field("custom_monthly_chargeable_items");
}

function container_rate_index(frm, trip_category, route, container_type, operation_type) {
	const key = container_rate_key(trip_category, route, container_type, operation_type);
	return (frm._container_chargeable_rates || []).findIndex(
		(row) =>
			container_rate_key(
				row.trip_category,
				row.route,
				row.container_type,
				row.operation_type,
			) === key,
	);
}


function setup_monthly_chargeable_item_queries(frm) {
	if (!frm.fields_dict.custom_monthly_chargeable_items) return;
	frm.set_query("vehicle", "custom_monthly_chargeable_items", () => {
		const vehicles = get_project_assigned_vehicle_names(frm);
		return { filters: { name: ["in", vehicles.length ? vehicles : [""]] } };
	});
}

function setup_monthly_chargeable_contract_ui(frm) {
	const show = is_monthly_contract_transport(frm);
	[
		"custom_contract",
		"custom_monthly_chargeable_section",
		"custom_monthly_chargeable_html",
		"custom_monthly_chargeable_sets",
		"custom_monthly_chargeable_items",
		"custom_create_monthly_chargeable_waybills",
	].forEach((fieldname) => {
		if (!frm.fields_dict[fieldname]) return;
		if (
			fieldname === "custom_monthly_chargeable_sets" ||
			fieldname === "custom_monthly_chargeable_items" ||
			fieldname === "custom_create_monthly_chargeable_waybills"
		) {
			frm.set_df_property(fieldname, "hidden", 1);
			return;
		}
		frm.set_df_property(fieldname, "hidden", show ? 0 : 1);
	});

	frm.remove_custom_button(__("Apply Set Price"), __("Contract"));
	if (!show) {
		if (frm.fields_dict.custom_monthly_chargeable_html?.$wrapper) {
			frm.fields_dict.custom_monthly_chargeable_html.$wrapper.empty();
		}
		return;
	}
	if (is_container_movement_transport(frm)) {
		render_container_chargeable_ui(frm);
	} else {
		render_monthly_chargeable_ui(frm);
	}
}

function vehicles_used_in_monthly_sets(frm, except_idx) {
	const used = new Set();
	(frm._monthly_chargeable_sets || []).forEach((entry, idx) => {
		if (except_idx !== undefined && idx === except_idx) return;
		(entry.vehicles || []).forEach((v) => used.add(v));
	});
	return used;
}

function get_saved_container_rate_value(
	frm,
	trip_category,
	route,
	container_type,
	operation_type,
) {
	const idx = container_rate_index(
		frm,
		trip_category,
		route,
		container_type,
		operation_type,
	);
	if (idx < 0) return 0;
	return flt(frm._container_chargeable_rates[idx].rate);
}

function upsert_container_route_price(frm, opts) {
	init_container_chargeable_rates(frm);
	const trip_category = normalize_trip_category(opts.trip_category);
	const city_1 = (opts.city_1 || "").trim();
	const city_2 = (opts.city_2 || "").trim();
	const city_3 = (opts.city_3 || "").trim();
	let route = (opts.route || "").trim();
	if (trip_category !== "Additional Service") {
		route =
			compose_city_path(city_1, city_2, city_3, trip_category) || route;
	}
	const container_type = (opts.container_type || "").trim();
	const operation_type = normalize_operation_type(opts.operation_type);
	const km = flt(opts.km);
	const rate = flt(opts.rate);
	if (!route || !container_type) return;
	const idx = container_rate_index(
		frm,
		trip_category,
		route,
		container_type,
		operation_type,
	);
	if (rate <= 0) {
		if (idx >= 0) frm._container_chargeable_rates.splice(idx, 1);
	} else if (idx >= 0) {
		frm._container_chargeable_rates[idx] = normalize_container_rate_row({
			...frm._container_chargeable_rates[idx],
			trip_category,
			route,
			city_1,
			city_2,
			city_3: trip_category === "Round Trip" ? city_3 : "",
			container_type,
			operation_type,
			km,
			rate,
		});
	} else {
		frm._container_chargeable_rates.push(
			normalize_container_rate_row({
				trip_category,
				route,
				city_1,
				city_2,
				city_3: trip_category === "Round Trip" ? city_3 : "",
				container_type,
				operation_type,
				km,
				rate,
			}),
		);
	}
	persist_container_chargeable_rates(frm);
}

function save_container_rate_group(frm, opts) {
	const trip_category = normalize_trip_category(opts.trip_category);
	const city_1 = (opts.city_1 || "").trim();
	const city_2 = (opts.city_2 || "").trim();
	const city_3 = (opts.city_3 || "").trim();
	let route = (opts.route || "").trim();
	const operation_type = normalize_operation_type(opts.operation_type);
	const km = flt(opts.km);
	const prices = opts.prices || {};

	if (trip_category === "Additional Service") {
		if (!route) {
			frappe.msgprint(__("Enter a service name."));
			return false;
		}
	} else {
		if (!city_1 || !city_2) {
			frappe.msgprint(__("Select City 1 and City 2."));
			return false;
		}
		if (trip_category === "Round Trip" && !city_3) {
			frappe.msgprint(__("Select City 3 for Round Trip."));
			return false;
		}
		route = compose_city_path(city_1, city_2, city_3, trip_category);
		if (!operation_type) {
			frappe.msgprint(__("Select Empty or Full."));
			return false;
		}
	}
	const any = CM_CONTAINER_TYPES.some((type) => flt(prices[type]) > 0);
	if (!any) {
		frappe.msgprint(__("Enter at least one container price."));
		return false;
	}
	CM_CONTAINER_TYPES.forEach((type) => {
		upsert_container_route_price(frm, {
			trip_category,
			route,
			city_1: trip_category === "Additional Service" ? "" : city_1,
			city_2: trip_category === "Additional Service" ? "" : city_2,
			city_3: trip_category === "Round Trip" ? city_3 : "",
			operation_type: trip_category === "Additional Service" ? "" : operation_type,
			km: trip_category === "Additional Service" ? 0 : km,
			container_type: type,
			rate: flt(prices[type]),
		});
	});
	return true;
}

function remove_container_rate_group(frm, trip_category, route, operation_type) {
	init_container_chargeable_rates(frm);
	trip_category = normalize_trip_category(trip_category);
	route = (route || "").trim();
	operation_type = normalize_operation_type(operation_type);
	frm._container_chargeable_rates = (frm._container_chargeable_rates || []).filter((row) => {
		const same =
			normalize_trip_category(row.trip_category) === trip_category &&
			(row.route || "").trim() === route &&
			normalize_operation_type(row.operation_type) === operation_type;
		return !same;
	});
	persist_container_chargeable_rates(frm);
}

function group_priced_container_rates(frm) {
	init_container_chargeable_rates(frm);
	const groups = {};
	(frm._container_chargeable_rates || []).forEach((row) => {
		if (flt(row.rate) <= 0) return;
		const trip_category = normalize_trip_category(row.trip_category);
		const route = (row.route || "").trim();
		const operation_type = normalize_operation_type(row.operation_type);
		const container_type = (row.container_type || "").trim();
		if (!route || !container_type) return;
		const key = [trip_category, route, operation_type].join("::");
		if (!groups[key]) {
			groups[key] = {
				trip_category,
				route,
				city_1: (row.city_1 || "").trim(),
				city_2: (row.city_2 || "").trim(),
				city_3: (row.city_3 || "").trim(),
				operation_type,
				km: flt(row.km),
				prices: {},
			};
		}
		groups[key].prices[container_type] = flt(row.rate);
		if (flt(row.km) > 0) groups[key].km = flt(row.km);
		if ((row.city_1 || "").trim()) groups[key].city_1 = (row.city_1 || "").trim();
		if ((row.city_2 || "").trim()) groups[key].city_2 = (row.city_2 || "").trim();
		if ((row.city_3 || "").trim()) groups[key].city_3 = (row.city_3 || "").trim();
	});
	return Object.values(groups).sort((a, b) => {
		const cat = String(a.trip_category).localeCompare(String(b.trip_category));
		if (cat) return cat;
		const route = String(a.route).localeCompare(String(b.route));
		if (route) return route;
		return String(a.operation_type).localeCompare(String(b.operation_type));
	});
}

function build_op_options_html(ops, selected) {
	return (ops || ["Empty", "Full"])
		.map(
			(op) =>
				`<option value="${frappe.utils.escape_html(op)}" ${
					op === selected ? "selected" : ""
				}>${frappe.utils.escape_html(op)}</option>`,
		)
		.join("");
}

function mount_city_link_control($mount, fieldname, label, value) {
	if (!$mount || !$mount.length) return null;
	$mount.empty().css({ position: "relative", zIndex: 20 });
	const control = frappe.ui.form.make_control({
		parent: $mount.get(0),
		df: {
			fieldtype: "Link",
			options: "Transport City",
			fieldname,
			label,
			only_select: 1,
			placeholder: __("Search city..."),
		},
		render_input: true,
	});
	control.$wrapper.css({ margin: 0, width: "100%", position: "relative", zIndex: 20 });
	control.$wrapper.find(".form-group, .clearfix").css({ margin: 0, padding: 0 });
	control.$wrapper.find(".help-box, .control-label").hide();
	control.$input.addClass("form-control-sm").css({ width: "100%" });
	if (value) control.set_value(value);
	return control;
}

function get_panel_city_value($panel, key) {
	const controls = $panel.data("mc_city_controls") || {};
	const control = controls[key];
	if (control && control.get_value) return (control.get_value() || "").trim();
	return "";
}

function sync_add_rate_city_visibility($panel) {
	const trip = normalize_trip_category($panel.find(".mc-add-trip").val());
	const show_third = trip === "Round Trip";
	$panel.find(".mc-add-city-3-wrap").toggle(show_third);
	const $grid = $panel.find(".mc-add-city-grid");
	$grid.css(
		"grid-template-columns",
		show_third ? "repeat(3, minmax(0, 1fr))" : "repeat(2, minmax(0, 1fr))",
	);
}

function render_add_rate_row_html(_frm) {
	const price_inputs = CM_CONTAINER_TYPES.map(
		(type) => `
		<div style="flex:1; min-width:100px;">
			<label class="mb-1 d-block" style="font-size:11px; font-weight:700; color:#475569; letter-spacing:0.02em;">${frappe.utils.escape_html(
				type,
			)}</label>
			<input type="number" min="0" step="0.01" class="form-control form-control-sm mc-add-price"
				data-type="${frappe.utils.escape_html(type)}" placeholder="0" />
		</div>`,
	).join("");

	return `
	<div class="mc-add-rate-panel mb-3 rounded" style="display:none; background:#f8fbff; border:1px solid #bfdbfe; overflow:visible; position:relative; z-index:5;">
		<div class="d-flex justify-content-between align-items-center px-3 py-2"
			style="background:#eff6ff; border-bottom:1px solid #bfdbfe; border-radius:6px 6px 0 0;">
			<div style="font-weight:800; font-size:13px; color:#0f172a;">${__("Add city rate")}</div>
			<button type="button" class="btn btn-xs btn-default mc-cancel-add-rate">${__("Cancel")}</button>
		</div>
		<div class="p-3" style="overflow:visible;">
			<div class="mb-3" style="display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:12px;">
				<div>
					<label class="mb-1 d-block" style="font-size:11px; font-weight:700; color:#475569; text-transform:uppercase;">${__(
						"Trip",
					)}</label>
					<select class="form-control form-control-sm mc-add-trip">
						<option value="One Way" selected>${__("One Way")}</option>
						<option value="Round Trip">${__("Round Trip")}</option>
					</select>
				</div>
				<div>
					<label class="mb-1 d-block" style="font-size:11px; font-weight:700; color:#475569; text-transform:uppercase;">${__(
						"Operation",
					)}</label>
					<select class="form-control form-control-sm mc-add-op">
						${build_op_options_html(["Empty", "Full"], "Empty")}
					</select>
				</div>
				<div>
					<label class="mb-1 d-block" style="font-size:11px; font-weight:700; color:#475569; text-transform:uppercase;">${__(
						"Distance (km)",
					)}</label>
					<input type="number" min="0" step="0.01" class="form-control form-control-sm mc-add-km" value="0" />
				</div>
			</div>
			<div class="mb-3">
				<label class="mb-1 d-block" style="font-size:11px; font-weight:700; color:#475569; text-transform:uppercase;">${__(
					"Cities",
				)}</label>
				<div class="mc-add-city-grid" style="display:grid; grid-template-columns:repeat(2, minmax(0, 1fr)); gap:12px;">
					<div>
						<label class="mb-1 d-block" style="font-size:11px; font-weight:600; color:#64748b;">${__(
							"City 1",
						)}</label>
						<div class="mc-add-city-1-mount"></div>
					</div>
					<div>
						<label class="mb-1 d-block" style="font-size:11px; font-weight:600; color:#64748b;">${__(
							"City 2",
						)}</label>
						<div class="mc-add-city-2-mount"></div>
					</div>
					<div class="mc-add-city-3-wrap" style="display:none;">
						<label class="mb-1 d-block" style="font-size:11px; font-weight:600; color:#64748b;">${__(
							"City 3",
						)}</label>
						<div class="mc-add-city-3-mount"></div>
					</div>
				</div>
			</div>
			<div class="pt-3" style="border-top:1px dashed #cbd5e1;">
				<label class="mb-2 d-block" style="font-size:11px; font-weight:700; color:#475569; text-transform:uppercase;">${__(
					"Container prices",
				)}</label>
				<div class="d-flex flex-wrap align-items-end" style="gap:12px;">
					${price_inputs}
					<button type="button" class="btn btn-sm btn-primary mc-submit-add-rate"
						style="min-width:96px; height:31px; margin-bottom:0;">
						${__("Add")}
					</button>
				</div>
			</div>
		</div>
	</div>`;
}

function mount_add_rate_city_controls($panel) {
	const controls = {
		city_1: mount_city_link_control(
			$panel.find(".mc-add-city-1-mount"),
			"mc_add_city_1",
			__("City 1"),
			"",
		),
		city_2: mount_city_link_control(
			$panel.find(".mc-add-city-2-mount"),
			"mc_add_city_2",
			__("City 2"),
			"",
		),
		city_3: mount_city_link_control(
			$panel.find(".mc-add-city-3-mount"),
			"mc_add_city_3",
			__("City 3"),
			"",
		),
	};
	$panel.data("mc_city_controls", controls);
	sync_add_rate_city_visibility($panel);
	return controls;
}

function submit_add_rate_row(frm, $panel) {
	const prices = {};
	$panel.find(".mc-add-price").each(function () {
		prices[$(this).attr("data-type")] = flt($(this).val());
	});
	const ok = save_container_rate_group(frm, {
		trip_category: $panel.find(".mc-add-trip").val(),
		city_1: get_panel_city_value($panel, "city_1"),
		city_2: get_panel_city_value($panel, "city_2"),
		city_3: get_panel_city_value($panel, "city_3"),
		operation_type: $panel.find(".mc-add-op").val(),
		km: flt($panel.find(".mc-add-km").val()),
		prices,
	});
	if (!ok) return;
	frm._mc_show_add_rate = false;
	render_container_chargeable_ui(frm);
	frappe.show_alert({ message: __("Rate added."), indicator: "green" });
}

function open_container_rate_editor(frm, existing) {
	const is_edit = !!(existing && existing.route);
	const is_service =
		normalize_trip_category(existing && existing.trip_category) === "Additional Service";
	const start_prices = (existing && existing.prices) || {};
	const start_trip =
		normalize_trip_category(existing.trip_category) === "Additional Service"
			? "One Way"
			: normalize_trip_category(existing.trip_category);
	let city_1 = (existing.city_1 || "").trim();
	let city_2 = (existing.city_2 || "").trim();
	let city_3 = (existing.city_3 || "").trim();
	if (!is_service && !city_1 && !city_2 && existing.route) {
		const parsed = parse_cities_from_route(existing.route);
		city_1 = parsed.city_1;
		city_2 = parsed.city_2;
		city_3 = parsed.city_3;
	}
	const fields = [];

	if (is_service) {
		fields.push({
			fieldname: "route",
			label: __("Service"),
			fieldtype: "Data",
			reqd: 1,
			default: existing.route,
			read_only: 1,
		});
		fields.push({
			fieldname: "trip_category",
			fieldtype: "Data",
			hidden: 1,
			default: "Additional Service",
		});
		fields.push({
			fieldname: "operation_type",
			fieldtype: "Data",
			hidden: 1,
			default: "",
		});
		fields.push({
			fieldname: "km",
			fieldtype: "Float",
			hidden: 1,
			default: 0,
		});
	} else {
		fields.push({
			fieldname: "trip_category",
			label: __("Trip"),
			fieldtype: "Select",
			options: "One Way\nRound Trip",
			reqd: 1,
			default: start_trip,
		});
		fields.push({
			fieldname: "city_1",
			label: __("City 1"),
			fieldtype: "Link",
			options: "Transport City",
			reqd: 1,
			default: city_1,
		});
		fields.push({
			fieldname: "city_2",
			label: __("City 2"),
			fieldtype: "Link",
			options: "Transport City",
			reqd: 1,
			default: city_2,
		});
		fields.push({
			fieldname: "city_3",
			label: __("City 3"),
			fieldtype: "Link",
			options: "Transport City",
			default: city_3,
			depends_on: 'eval:doc.trip_category==="Round Trip"',
		});
		fields.push({
			fieldname: "operation_type",
			label: __("Operation"),
			fieldtype: "Select",
			options: "Empty\nFull",
			reqd: 1,
			default: normalize_operation_type(existing.operation_type) || "Empty",
		});
		fields.push({
			fieldname: "km",
			label: __("Distance (km)"),
			fieldtype: "Float",
			default: flt(existing.km),
			non_negative: 1,
		});
	}

	CM_CONTAINER_TYPES.forEach((type) => {
		fields.push({
			fieldname: `price_${type}`,
			label: __("{0} Price", [type]),
			fieldtype: "Currency",
			default: flt(start_prices[type]),
			non_negative: 1,
		});
	});

	const dialog = new frappe.ui.Dialog({
		title: __("Edit Contract Rate"),
		fields,
		primary_action_label: __("Update"),
		primary_action(values) {
			const prices = {};
			CM_CONTAINER_TYPES.forEach((type) => {
				prices[type] = flt(values[`price_${type}`]);
			});
			const payload = is_service
				? {
						trip_category: "Additional Service",
						route: values.route,
						operation_type: "",
						km: 0,
						prices,
					}
				: {
						trip_category: values.trip_category,
						city_1: values.city_1,
						city_2: values.city_2,
						city_3: values.city_3,
						operation_type: values.operation_type,
						km: flt(values.km),
						prices,
					};
			if (!CM_CONTAINER_TYPES.some((type) => flt(prices[type]) > 0)) {
				frappe.msgprint(__("Enter at least one container price."));
				return;
			}
			if (is_edit) {
				const old_trip = normalize_trip_category(existing.trip_category);
				const old_op = normalize_operation_type(existing.operation_type);
				const old_route = (existing.route || "").trim();
				const new_trip = is_service
					? "Additional Service"
					: normalize_trip_category(values.trip_category);
				const new_op = is_service ? "" : normalize_operation_type(values.operation_type);
				const new_route = is_service
					? (values.route || "").trim()
					: compose_city_path(
							values.city_1,
							values.city_2,
							values.city_3,
							values.trip_category,
						);
				if (old_trip !== new_trip || old_op !== new_op || old_route !== new_route) {
					remove_container_rate_group(frm, old_trip, old_route, old_op);
				}
			}
			const ok = save_container_rate_group(frm, payload);
			if (!ok) return;
			dialog.hide();
			render_container_chargeable_ui(frm);
			frappe.show_alert({ message: __("Rate updated."), indicator: "green" });
		},
	});
	dialog.show();
	if (!is_service && dialog.fields_dict.trip_category) {
		const sync_city3 = () => {
			const trip = normalize_trip_category(dialog.get_value("trip_category"));
			dialog.set_df_property("city_3", "reqd", trip === "Round Trip" ? 1 : 0);
			dialog.set_df_property("city_3", "hidden", trip === "Round Trip" ? 0 : 1);
		};
		sync_city3();
		dialog.fields_dict.trip_category.$input.on("change", sync_city3);
	}
}

function open_add_additional_service_dialog(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Add Additional Service"),
		fields: [
			{
				fieldname: "route",
				label: __("Service Name"),
				fieldtype: "Data",
				reqd: 1,
				description: __("Example: Custom Clearance, Live Loading"),
			},
			...CM_CONTAINER_TYPES.map((type) => ({
				fieldname: `price_${type}`,
				label: __("{0} Price", [type]),
				fieldtype: "Currency",
				non_negative: 1,
			})),
		],
		primary_action_label: __("Add"),
		primary_action(values) {
			const prices = {};
			CM_CONTAINER_TYPES.forEach((type) => {
				prices[type] = flt(values[`price_${type}`]);
			});
			const ok = save_container_rate_group(frm, {
				trip_category: "Additional Service",
				route: values.route,
				operation_type: "",
				km: 0,
				prices,
			});
			if (!ok) return;
			dialog.hide();
			render_container_chargeable_ui(frm);
			frappe.show_alert({ message: __("Service rate added."), indicator: "green" });
		},
	});
	dialog.show();
}

function format_priced_amount(value) {
	const amount = flt(value);
	if (amount <= 0) {
		return `<span style="color:#94a3b8;">—</span>`;
	}
	return `<span style="font-weight:700; color:#14653a; font-variant-numeric:tabular-nums;">${amount}</span>`;
}

function render_priced_contract_row(group) {
	const is_service = group.trip_category === "Additional Service";
	const op_label = is_service ? "—" : group.operation_type || "—";
	const trip_label = is_service ? __("Service") : group.trip_category || "—";
	const km_label = is_service || flt(group.km) <= 0 ? "—" : String(flt(group.km));
	const searchable = [
		group.route,
		group.city_1,
		group.city_2,
		group.city_3,
		group.operation_type,
		group.trip_category,
		String(group.km),
		...Object.keys(group.prices || {}),
		...Object.values(group.prices || {}),
	]
		.join(" ")
		.toLowerCase();
	const price_cells = CM_CONTAINER_TYPES.map(
		(type) =>
			`<td class="text-right" style="white-space:nowrap; padding:10px 12px; border-top:1px solid #e2e8f0;">${format_priced_amount(
				group.prices[type],
			)}</td>`,
	).join("");

	return `
	<tr class="mc-priced-card"
		data-search-text="${frappe.utils.escape_html(searchable)}"
		data-trip="${frappe.utils.escape_html(group.trip_category)}"
		data-route="${frappe.utils.escape_html(group.route)}"
		data-operation="${frappe.utils.escape_html(group.operation_type || "")}">
		<td style="padding:10px 12px; border-top:1px solid #e2e8f0; min-width:220px;">
			<div style="font-weight:700; color:#0f172a; line-height:1.35;">${frappe.utils.escape_html(
				group.route,
			)}</div>
		</td>
		<td style="padding:10px 12px; border-top:1px solid #e2e8f0; white-space:nowrap; color:#334155;">${frappe.utils.escape_html(
			op_label,
		)}</td>
		<td style="padding:10px 12px; border-top:1px solid #e2e8f0; white-space:nowrap; color:#334155;">${frappe.utils.escape_html(
			trip_label,
		)}</td>
		<td class="text-right" style="padding:10px 12px; border-top:1px solid #e2e8f0; white-space:nowrap; color:#475569; font-variant-numeric:tabular-nums;">${frappe.utils.escape_html(
			km_label,
		)}</td>
		${price_cells}
		<td style="padding:10px 12px; border-top:1px solid #e2e8f0; white-space:nowrap; text-align:right;">
			<button type="button" class="btn btn-xs btn-default mc-edit-priced"
				data-trip="${frappe.utils.escape_html(group.trip_category)}"
				data-route="${frappe.utils.escape_html(group.route)}"
				data-operation="${frappe.utils.escape_html(group.operation_type || "")}">
				${__("Edit")}
			</button>
			<button type="button" class="btn btn-xs btn-link text-danger mc-remove-priced"
				data-trip="${frappe.utils.escape_html(group.trip_category)}"
				data-route="${frappe.utils.escape_html(group.route)}"
				data-operation="${frappe.utils.escape_html(group.operation_type || "")}">
				${__("Remove")}
			</button>
		</td>
	</tr>`;
}

function render_priced_rates_table(groups, empty_html) {
	if (!(groups && groups.length)) {
		return empty_html || "";
	}
	const type_heads = CM_CONTAINER_TYPES.map(
		(type) =>
			`<th class="text-right" style="padding:10px 12px; font-size:11px; text-transform:uppercase; letter-spacing:0.03em; color:#64748b; border-bottom:1px solid #e2e8f0; white-space:nowrap; background:#f8fafc;">${frappe.utils.escape_html(
				type,
			)}</th>`,
	).join("");
	return `
	<div style="overflow:auto; border:1px solid #e2e8f0; border-radius:8px;">
		<table class="table table-sm mb-0" style="margin:0; background:#ffffff;">
			<thead>
				<tr>
					<th style="padding:10px 12px; font-size:11px; text-transform:uppercase; letter-spacing:0.03em; color:#64748b; border-bottom:1px solid #e2e8f0; background:#f8fafc;">${__(
						"Path",
					)}</th>
					<th style="padding:10px 12px; font-size:11px; text-transform:uppercase; letter-spacing:0.03em; color:#64748b; border-bottom:1px solid #e2e8f0; background:#f8fafc;">${__(
						"Op",
					)}</th>
					<th style="padding:10px 12px; font-size:11px; text-transform:uppercase; letter-spacing:0.03em; color:#64748b; border-bottom:1px solid #e2e8f0; background:#f8fafc;">${__(
						"Trip",
					)}</th>
					<th class="text-right" style="padding:10px 12px; font-size:11px; text-transform:uppercase; letter-spacing:0.03em; color:#64748b; border-bottom:1px solid #e2e8f0; background:#f8fafc;">${__(
						"km",
					)}</th>
					${type_heads}
					<th style="padding:10px 12px; font-size:11px; text-transform:uppercase; letter-spacing:0.03em; color:#64748b; border-bottom:1px solid #e2e8f0; background:#f8fafc; text-align:right;">${__(
						"",
					)}</th>
				</tr>
			</thead>
			<tbody>
				${groups.map(render_priced_contract_row).join("")}
			</tbody>
		</table>
	</div>`;
}

function render_container_chargeable_ui(frm) {
	const field =
		frm.get_field("custom_monthly_chargeable_html") ||
		frm.fields_dict.custom_monthly_chargeable_html;
	if (!field || !field.$wrapper) return;

	init_container_chargeable_rates(frm);
	frm._container_route_search = frm._container_route_search || "";

	const groups = group_priced_container_rates(frm);
	const haulage = groups.filter((g) => g.trip_category !== "Additional Service");
	const services = groups.filter((g) => g.trip_category === "Additional Service");
	const priced_total = groups.length;
	const show_add = !!frm._mc_show_add_rate;

	field.$wrapper.html(`
		<div style="background-color:#007fff; border:1px solid #0066cc; border-radius:12px; padding:18px; color:#ffffff; margin-top:10px; box-shadow:0 4px 12px rgba(0,127,255,0.2);">
			<div class="d-flex justify-content-between align-items-center mb-3 pb-3 flex-wrap" style="border-bottom:1px solid rgba(255,255,255,0.25); gap:12px;">
				<div>
					<h6 class="mb-0 font-weight-bold" style="color:#ffffff; font-size:16px; display:flex; align-items:center; gap:8px;">
						<i class="fa fa-cube" style="color:#ffffff;"></i> ${__("Container Movement Contract")}
					</h6>
					<small style="color:#e0f2fe; font-weight:500;">
						${__("Priced by cities. One Way uses 2 cities; Round Trip uses 3.")}
					</small>
				</div>
				<div class="d-flex align-items-center flex-wrap" style="gap:8px;">
					<span class="badge" style="background:rgba(255,255,255,0.2); color:#ffffff; padding:6px 10px;">${
						priced_total
					} ${__("priced")}</span>
					<button type="button" class="btn btn-sm font-weight-bold mc-create-container-waybills"
						style="background:#16a34a; color:#ffffff; border:none; box-shadow:0 2px 4px rgba(0,0,0,0.18); padding:7px 14px; border-radius:6px;">
						<i class="fa fa-file-text-o mr-1"></i> ${__("Create Chargeable Waybills")}
					</button>
				</div>
			</div>

			<div class="mb-3 p-3 rounded" style="background:#ffffff; color:#0f172a; border:1px solid #e2e8f0;">
				<div class="d-flex justify-content-between align-items-center mb-2 flex-wrap" style="gap:8px;">
					<div style="font-weight:800; font-size:13px;">${__("Priced Rates")}</div>
					<div class="d-flex flex-wrap" style="gap:8px;">
						<input type="text" class="form-control form-control-sm mc-priced-search" style="min-width:220px;" placeholder="${__(
							"Search by city...",
						)}" value="${frappe.utils.escape_html(frm._container_route_search || "")}" />
						<button type="button" class="btn btn-sm btn-primary mc-add-rate">
							<i class="fa fa-plus mr-1"></i> ${__("Add Rate")}
						</button>
						<button type="button" class="btn btn-sm btn-outline-primary mc-add-service">
							<i class="fa fa-plus mr-1"></i> ${__("Add Service")}
						</button>
					</div>
				</div>
				${render_add_rate_row_html(frm)}
				<div class="mc-priced-list" style="max-height:560px; overflow:auto;">
					${render_priced_rates_table(
						haulage,
						`<div class="text-muted small p-3 text-center mb-2" style="border:1.5px dashed #cbd5e1; border-radius:8px;">${__(
							"No city rates yet. Click Add Rate.",
						)}</div>`,
					)}
					${
						services.length
							? `<div class="mt-3 mb-2" style="font-weight:800; font-size:12px; color:#64748b; text-transform:uppercase;">${__(
									"Additional Services",
								)}</div>${render_priced_rates_table(services)}`
							: ""
					}
					<div class="small text-muted text-center p-2 mc-no-priced" style="display:none;">${__(
						"No priced rates match the search.",
					)}</div>
				</div>
			</div>
		</div>
	`);

	bind_container_chargeable_ui(frm, field.$wrapper);
	filter_priced_contract_cards(field.$wrapper, frm._container_route_search || "");
	if (show_add) {
		field.$wrapper.find(".mc-add-rate-panel").show();
		const controls = field.$wrapper.find(".mc-add-rate-panel").data("mc_city_controls") || {};
		if (controls.city_1 && controls.city_1.$input) {
			setTimeout(() => controls.city_1.$input.trigger("focus"), 50);
		}
	}
}

function route_matches_search(route, needle) {
	needle = (needle || "").trim().toLowerCase();
	if (!needle) return true;
	route = String(route || "")
		.trim()
		.toLowerCase();
	if (!route) return false;
	if (route.includes(needle)) return true;
	const tokens = needle.split(/[\s/]+/).filter(Boolean);
	if (!tokens.length) return true;
	return tokens.every((token) => route.includes(token));
}

function filter_priced_contract_cards($wrap, needle) {
	needle = (needle || "").trim();
	let visible = 0;
	$wrap.find(".mc-priced-card").each(function () {
		const $row = $(this);
		const route = $row.attr("data-route") || "";
		const show = route_matches_search(route, needle);
		$row.css("display", show ? "table-row" : "none");
		if (show) visible += 1;
	});
	const has = $wrap.find(".mc-priced-card").length > 0;
	$wrap.find(".mc-no-priced").toggle(has && !!needle && visible === 0);
}

function find_priced_group(frm, trip_category, route, operation_type) {
	return group_priced_container_rates(frm).find(
		(g) =>
			normalize_trip_category(g.trip_category) === normalize_trip_category(trip_category) &&
			(g.route || "").trim() === (route || "").trim() &&
			normalize_operation_type(g.operation_type) ===
				normalize_operation_type(operation_type),
	);
}

function bind_container_chargeable_ui(frm, $wrap) {
	const $panel = $wrap.find(".mc-add-rate-panel");
	const city_controls = mount_add_rate_city_controls($panel);

	$wrap.find(".mc-create-container-waybills").on("click", () => {
		open_create_container_chargeable_from_project(frm);
	});

	$wrap.find(".mc-add-rate").on("click", (e) => {
		e.preventDefault();
		frm._mc_show_add_rate = true;
		$panel.slideDown(120);
		setTimeout(() => {
			if (city_controls.city_1 && city_controls.city_1.$input) {
				city_controls.city_1.$input.trigger("focus");
			}
		}, 50);
	});

	$wrap.find(".mc-cancel-add-rate").on("click", (e) => {
		e.preventDefault();
		frm._mc_show_add_rate = false;
		$panel.slideUp(120);
	});

	$panel.find(".mc-add-trip").on("change", () => sync_add_rate_city_visibility($panel));

	$wrap.find(".mc-submit-add-rate").on("click", (e) => {
		e.preventDefault();
		submit_add_rate_row(frm, $panel);
	});

	$panel.on("keydown", ".mc-add-price, .mc-add-op, .mc-add-trip, .mc-add-km", (e) => {
		if (e.key === "Enter") {
			e.preventDefault();
			submit_add_rate_row(frm, $panel);
		}
	});

	$wrap.find(".mc-add-service").on("click", (e) => {
		e.preventDefault();
		open_add_additional_service_dialog(frm);
	});

	$wrap.find(".mc-edit-priced").on("click", function (e) {
		e.preventDefault();
		const group = find_priced_group(
			frm,
			$(this).attr("data-trip"),
			$(this).attr("data-route"),
			$(this).attr("data-operation"),
		);
		if (!group) return;
		open_container_rate_editor(frm, group);
	});

	$wrap.find(".mc-remove-priced").on("click", function (e) {
		e.preventDefault();
		const trip = $(this).attr("data-trip");
		const route = $(this).attr("data-route");
		const operation = $(this).attr("data-operation");
		frappe.confirm(__("Remove this priced rate?"), () => {
			remove_container_rate_group(frm, trip, route, operation);
			render_container_chargeable_ui(frm);
		});
	});

	const $search = $wrap.find(".mc-priced-search");
	const priced_paths = [
		...new Set(
			group_priced_container_rates(frm)
				.map((g) => (g.route || "").trim())
				.filter(Boolean),
		),
	].sort((a, b) => a.localeCompare(b));
	if ($search.length && window.Awesomplete && priced_paths.length) {
		if ($search.data("mc_awesomplete")) {
			$search.data("mc_awesomplete").destroy();
		}
		const completer = new Awesomplete($search.get(0), {
			list: priced_paths,
			minChars: 0,
			maxItems: 20,
			autoFirst: true,
		});
		$search.data("mc_awesomplete", completer);
		$search.on("focus.mcRouteSearch", function () {
			if (completer && !$search.val()) {
				completer.evaluate();
			}
		});
		$search.on("awesomplete-selectcomplete", function () {
			frm._container_route_search = ($search.val() || "").trim();
			filter_priced_contract_cards($wrap, frm._container_route_search);
		});
	}
	$search
		.off("input.mcSearch keyup.mcSearch search.mcSearch")
		.on("input.mcSearch keyup.mcSearch search.mcSearch", function () {
			frm._container_route_search = ($(this).val() || "").trim();
			filter_priced_contract_cards($wrap, frm._container_route_search);
		});
}

function render_monthly_chargeable_ui(frm) {
	const field =
		frm.get_field("custom_monthly_chargeable_html") ||
		frm.fields_dict.custom_monthly_chargeable_html;
	if (!field || !field.$wrapper) return;

	init_monthly_chargeable_sets(frm);
	frm._monthly_set_search = frm._monthly_set_search || "";

	const assigned = get_project_assigned_vehicle_names(frm);
	const sets = frm._monthly_chargeable_sets || [];
	const monthly_basic = (frm.doc.custom_transportation_system || "").trim() === "Monthly Basic";
	const priced_count = new Set(sets.flatMap((entry) => entry.vehicles || [])).size;

	const cards = sets
		.map((entry, idx) => {
			const count = (entry.vehicles || []).length;
			const target = cint(entry.vehicle_qty) || 0;
			const rate = flt(entry.rate);
			const searchable = [
				entry.name,
				frm._monthly_contract_item || "",
				String(rate),
				String(target),
				...(entry.vehicles || []),
			]
				.join(" ")
				.toLowerCase();

			const vehicle_chips = (entry.vehicles || [])
				.map(
					(vehicle) => `
					<span class="d-inline-flex align-items-center m-1 px-2 py-1 rounded"
						style="background:#ffffff; border:1px solid #94a3b8; font-size:12px; font-weight:600; gap:6px;">
						<span style="background:#007fff; color:#ffffff; padding:2px 8px; border-radius:4px;">${frappe.utils.escape_html(
							vehicle,
						)}</span>
						<a href="javascript:void(0)" class="mc-remove-vehicle text-danger" data-set="${idx}" data-vehicle="${frappe.utils.escape_html(
							vehicle,
						)}" style="font-size:14px; line-height:1; text-decoration:none;">&times;</a>
					</span>`,
				)
				.join("");

			const used_elsewhere = vehicles_used_in_monthly_sets(frm, idx);
			const free_count = assigned.filter((v) => !used_elsewhere.has(v)).length;

			return `
			<div class="mc-set-card mb-3 p-3 rounded" data-set="${idx}" data-search-text="${frappe.utils.escape_html(
				searchable,
			)}" style="background:#ffffff; border:1px solid #cbd5e1; box-shadow:0 2px 4px rgba(0,0,0,0.08);">
				<div class="d-flex justify-content-between align-items-center mb-2 pb-2" style="border-bottom:1px solid #e2e8f0;">
					<div class="d-flex align-items-center" style="gap:8px;">
						<span class="badge" style="font-size:12px; font-weight:700; background-color:#e6f2ff; color:#007fff; border:1px solid #b3d9ff; padding:5px 10px; border-radius:6px;">
							${__("Set")} #${idx + 1}
						</span>
						<span class="badge" style="font-size:11px; font-weight:600; background-color:${
							target && count > target ? "#fef2f2" : "#f8fafc"
						}; color:${
							target && count > target ? "#9f1239" : "#475569"
						}; border:1px solid ${
							target && count > target ? "#fecaca" : "#cbd5e1"
						}; padding:4px 8px; border-radius:6px;">
							${count}${target ? ` / ${target}` : ""} ${__("vehicles")}
						</span>
						<span class="badge" style="font-size:11px; font-weight:600; background-color:#ecfdf5; color:#14653a; border:1px solid #86efac; padding:4px 8px; border-radius:6px;">
							${free_count} ${__("free")}
						</span>
					</div>
					<div class="d-flex align-items-center" style="gap:6px;">
						${
							monthly_basic
								? `<button type="button" class="btn btn-xs font-weight-bold mc-create-set-waybills" data-set="${idx}"
									style="background:#16a34a; color:#ffffff; border:none; padding:4px 10px; border-radius:6px;">
									<i class="fa fa-file-text-o mr-1"></i> ${__("Create Chargeable")}
								</button>`
								: ""
						}
						<button type="button" class="btn btn-xs btn-outline-danger font-weight-bold mc-delete-set" data-set="${idx}">
							<i class="fa fa-trash mr-1"></i> ${__("Delete")}
						</button>
					</div>
				</div>

				<div class="row mb-2">
					<div class="col-md-4 mb-2">
						<label class="font-weight-bold text-uppercase mb-1" style="font-size:11px; color:#475569;">${__(
							"Set Name",
						)}</label>
						<input type="text" class="form-control form-control-sm mc-set-name" data-set="${idx}" value="${frappe.utils.escape_html(
							entry.name || "",
						)}" />
					</div>
					<div class="col-md-4 mb-2">
						<label class="font-weight-bold text-uppercase mb-1" style="font-size:11px; color:#475569;">${__(
							"Vehicles Qty",
						)}</label>
						<input type="number" min="1" step="1" class="form-control form-control-sm mc-set-qty" data-set="${idx}" value="${
							target || ""
						}" placeholder="${__("e.g. 10")}" style="font-weight:700;" />
					</div>
					<div class="col-md-4 mb-2">
						<label class="font-weight-bold text-uppercase mb-1" style="font-size:11px; color:#475569;">${__(
							"Per Vehicle",
						)}</label>
						<input type="number" step="0.01" min="0" class="form-control form-control-sm mc-set-rate" data-set="${idx}" value="${
							rate || ""
						}" style="font-weight:700; color:#007fff;" />
					</div>
				</div>

				<div class="d-flex justify-content-between align-items-center mb-1 flex-wrap" style="gap:8px;">
					<label class="font-weight-bold text-uppercase mb-0" style="font-size:11px; color:#475569;">${__(
						"Vehicles in this set",
					)} (${count})</label>
					<div class="d-flex flex-wrap" style="gap:6px;">
						<button type="button" class="btn btn-xs font-weight-bold mc-pick-vehicles" data-set="${idx}"
							style="background:#007fff; color:#ffffff; border:none; padding:5px 10px; border-radius:6px;">
							<i class="fa fa-check-square-o mr-1"></i> ${__("Select Vehicles")}
						</button>
						<button type="button" class="btn btn-xs btn-outline-secondary font-weight-bold mc-clear-vehicles" data-set="${idx}">
							${__("Clear")}
						</button>
					</div>
				</div>
				<div class="d-flex flex-wrap align-items-center p-2 mb-1 rounded mc-vehicle-chip-box" data-set="${idx}"
					style="background:#f8fafc; border:1.5px dashed #94a3b8; min-height:56px; cursor:pointer;">
					${
						vehicle_chips ||
						`<span class="text-muted small px-1">${__(
							"Click Select Vehicles to multi-select assigned trucks for this set.",
						)}</span>`
					}
				</div>
			</div>`;
		})
		.join("");

	field.$wrapper.html(`
		<div style="background-color:#007fff; border:1px solid #0066cc; border-radius:12px; padding:18px; color:#ffffff; margin-top:10px; box-shadow:0 4px 12px rgba(0,127,255,0.2);">
			<div class="d-flex justify-content-between align-items-center mb-3 pb-3 flex-wrap" style="border-bottom:1px solid rgba(255,255,255,0.25); gap:12px;">
				<div>
					<h6 class="mb-0 font-weight-bold" style="color:#ffffff; font-size:16px; display:flex; align-items:center; gap:8px;">
						<i class="fa fa-calendar" style="color:#ffffff;"></i> ${__("Monthly Chargeable Template")}
					</h6>
					<small style="color:#e0f2fe; font-weight:500;">
						${__("Create sets with a per-vehicle price. Waybills are created per vehicle.")}
					</small>
				</div>
				<div class="d-flex align-items-center flex-wrap" style="gap:8px;">
					<span class="badge" style="background:rgba(255,255,255,0.2); color:#ffffff; padding:6px 10px;">${
						sets.length
					} ${__("sets")}</span>
					<span class="badge" style="background:rgba(255,255,255,0.2); color:#ffffff; padding:6px 10px;">${priced_count} ${__(
						"priced",
					)}</span>
					<span class="badge" style="background:rgba(255,255,255,0.2); color:#ffffff; padding:6px 10px;">${
						assigned.length
					} ${__("assigned trucks")}</span>
					${
						monthly_basic
							? `<button type="button" class="btn btn-sm font-weight-bold mc-create-waybills"
								style="background:#16a34a; color:#ffffff; border:none; box-shadow:0 2px 4px rgba(0,0,0,0.18); padding:7px 14px; border-radius:6px;">
								<i class="fa fa-file-text-o mr-1"></i> ${__("Create Chargeable Waybills")}
							</button>`
							: ""
					}
				</div>
			</div>

			<div class="mb-3 p-3 rounded" style="background:rgba(255,255,255,0.14); border:1px solid rgba(255,255,255,0.28);">
				<label class="font-weight-bold text-uppercase mb-1" style="font-size:11px; color:#e0f2fe;">${__(
					"Item / Service",
				)} <span style="opacity:0.85; font-weight:500; text-transform:none;">(${__(
					"applies to all sets",
				)})</span></label>
				<div class="mc-global-item-link" style="max-width:420px;"></div>
			</div>

			<div class="d-flex justify-content-between align-items-center mb-3 flex-wrap" style="gap:10px;">
				<div class="input-group input-group-sm" style="max-width:420px; flex-grow:1;">
					<div class="input-group-prepend">
						<span class="input-group-text" style="background:#ffffff; color:#64748b; border:1px solid #cbd5e1;"><i class="fa fa-search"></i></span>
					</div>
					<input type="text" class="form-control form-control-sm mc-set-search" placeholder="${__(
						"Search sets, vehicles...",
					)}" value="${frappe.utils.escape_html(
						frm._monthly_set_search || "",
					)}" style="background:#ffffff; color:#0f172a; border:1px solid #cbd5e1;" />
				</div>
				<div class="d-flex" style="gap:6px;">
					<button type="button" class="btn btn-sm font-weight-bold mc-add-set" style="background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.12); border:none;">
						<i class="fa fa-plus mr-1"></i> ${__("Add Set")}
					</button>
					<button type="button" class="btn btn-sm font-weight-bold btn-danger mc-delete-all-sets" style="box-shadow:0 2px 4px rgba(0,0,0,0.12); border:none;">
						<i class="fa fa-trash-o mr-1"></i> ${__("Delete All Sets")}
					</button>
				</div>
			</div>

			<div id="mc-sets-container">
				${
					cards ||
					`<div class="small p-4 rounded text-center mc-no-sets" style="background:rgba(255,255,255,0.15); border:1.5px dashed rgba(255,255,255,0.4); color:#ffffff; font-weight:500;">${__(
						"No monthly chargeable sets yet. Click Add Set.",
					)}</div>`
				}
				<div class="small p-4 rounded text-center mc-no-search-results" style="display:none; background:rgba(255,255,255,0.15); border:1.5px dashed rgba(255,255,255,0.4); color:#ffffff; font-weight:500;">
					${__("No sets match the search.")}
				</div>
			</div>
		</div>
	`);

	bind_monthly_chargeable_ui(frm, field.$wrapper);
	mount_monthly_global_item_link(frm, field.$wrapper);
	filter_monthly_chargeable_sets(field.$wrapper, frm._monthly_set_search || "");
}

function filter_monthly_chargeable_sets($wrap, needle) {
	needle = (needle || "").trim().toLowerCase();
	let visible = 0;
	$wrap.find(".mc-set-card").each(function () {
		const hay = (($(this).attr("data-search-text") || "") + "").toLowerCase();
		const show = !needle || hay.includes(needle);
		$(this).toggle(show);
		if (show) visible += 1;
	});
	const has_cards = $wrap.find(".mc-set-card").length > 0;
	$wrap.find(".mc-no-search-results").toggle(has_cards && !!needle && visible === 0);
}

function mount_monthly_global_item_link(frm, $wrap) {
	const $parent = $wrap.find(".mc-global-item-link");
	if (!$parent.length) return;
	$parent.empty();
	const control = frappe.ui.form.make_control({
		parent: $parent.get(0),
		df: {
			fieldtype: "Link",
			options: "Item",
			fieldname: "mc_monthly_item",
			only_select: 1,
			placeholder: __("Select Item"),
		},
		render_input: true,
	});
	control.set_value(frm._monthly_contract_item || "");
	control.$input.on("change", () => {
		frm._monthly_contract_item = control.get_value() || "";
		persist_monthly_chargeable_sets(frm);
	});
}

function bind_monthly_chargeable_ui(frm, $wrap) {
	$wrap.find(".mc-create-waybills").on("click", () => {
		open_create_monthly_chargeable_waybills_dialog(frm);
	});

	$wrap.find(".mc-create-set-waybills").on("click", function (e) {
		e.stopPropagation();
		const idx = cint($(this).data("set"));
		const entry = frm._monthly_chargeable_sets[idx];
		if (!entry) return;
		open_create_monthly_chargeable_waybills_dialog(frm, {
			vehicles: entry.vehicles || [],
			set_name: entry.name || __("Set {0}", [idx + 1]),
			set_idx: idx,
		});
	});

	$wrap.find(".mc-add-set").on("click", () => {
		init_monthly_chargeable_sets(frm);
		frm._monthly_chargeable_sets.push(
			normalize_monthly_set(
				{
					name: __("Set {0}", [(frm._monthly_chargeable_sets.length || 0) + 1]),
					item: (frm._monthly_contract_item || "").trim(),
					rate: 0,
					total_amount: 0,
					vehicle_qty: 0,
					vehicles: [],
				},
				frm._monthly_chargeable_sets.length,
			),
		);
		persist_monthly_chargeable_sets(frm);
		render_monthly_chargeable_ui(frm);
	});

	$wrap.find(".mc-delete-all-sets").on("click", () => {
		if (!(frm._monthly_chargeable_sets || []).length) return;
		frappe.confirm(__("Delete all monthly chargeable sets?"), () => {
			frm._monthly_chargeable_sets = [];
			persist_monthly_chargeable_sets(frm);
			render_monthly_chargeable_ui(frm);
		});
	});

	$wrap.find(".mc-set-search").on("input", function () {
		frm._monthly_set_search = $(this).val() || "";
		filter_monthly_chargeable_sets($wrap, frm._monthly_set_search);
	});

	$wrap.find(".mc-delete-set").on("click", function (e) {
		e.preventDefault();
		e.stopPropagation();
		const idx = cint($(e.currentTarget).attr("data-set"));
		const entry = (frm._monthly_chargeable_sets || [])[idx];
		if (!entry) return;
		const label = (entry.name || "").trim() || __("Set {0}", [idx + 1]);
		frappe.confirm(__("Are you sure you want to delete set {0}?", [label]), () => {
			frm._monthly_chargeable_sets.splice(idx, 1);
			persist_monthly_chargeable_sets(frm);
			render_monthly_chargeable_ui(frm);
			frappe.show_alert({
				message: __("Deleted {0}.", [label]),
				indicator: "orange",
			});
		});
	});

	$wrap.find(".mc-set-name").on("change", function () {
		const idx = cint($(this).data("set"));
		frm._monthly_chargeable_sets[idx].name = ($(this).val() || "").trim();
		persist_monthly_chargeable_sets(frm);
	});

	$wrap.find(".mc-set-rate").on("change", function () {
		const idx = cint($(this).data("set"));
		const entry = frm._monthly_chargeable_sets[idx];
		entry.rate = flt($(this).val());
		sync_monthly_set_total_from_rate(entry);
		persist_monthly_chargeable_sets(frm);
		render_monthly_chargeable_ui(frm);
	});

	$wrap.find(".mc-set-qty").on("change", function () {
		const idx = cint($(this).data("set"));
		const qty = Math.max(0, cint($(this).val()));
		const entry = frm._monthly_chargeable_sets[idx];
		entry.vehicle_qty = qty;
		if (qty > 0 && (entry.vehicles || []).length > qty) {
			entry.vehicles = entry.vehicles.slice(0, qty);
			frappe.show_alert({
				message: __("Trimmed selection to {0} vehicle(s).", [qty]),
				indicator: "orange",
			});
		}
		sync_monthly_set_total_from_rate(entry);
		persist_monthly_chargeable_sets(frm);
		render_monthly_chargeable_ui(frm);
	});

	$wrap.find(".mc-pick-vehicles, .mc-vehicle-chip-box").on("click", function (e) {
		if ($(e.target).closest(".mc-remove-vehicle").length) return;
		const idx = cint($(this).data("set"));
		open_monthly_set_vehicle_picker(frm, idx);
	});

	$wrap.find(".mc-clear-vehicles").on("click", function (e) {
		e.stopPropagation();
		const idx = cint($(this).data("set"));
		frm._monthly_chargeable_sets[idx].vehicles = [];
		persist_monthly_chargeable_sets(frm);
		render_monthly_chargeable_ui(frm);
	});

	$wrap.find(".mc-remove-vehicle").on("click", function (e) {
		e.stopPropagation();
		const idx = cint($(this).data("set"));
		const vehicle = ($(this).data("vehicle") || "").trim();
		const entry = frm._monthly_chargeable_sets[idx];
		entry.vehicles = (entry.vehicles || []).filter((v) => v !== vehicle);
		persist_monthly_chargeable_sets(frm);
		render_monthly_chargeable_ui(frm);
	});
}

function open_monthly_set_vehicle_picker(frm, set_idx) {
	init_monthly_chargeable_sets(frm);
	const entry = frm._monthly_chargeable_sets[set_idx];
	if (!entry) return;

	if (cint(entry.vehicle_qty) <= 0) {
		frappe.msgprint(__("Set Vehicles Qty first (e.g. 10 or 40)."));
		return;
	}

	const assigned = get_project_assigned_vehicle_names(frm);
	if (!assigned.length) {
		frappe.msgprint(__("No vehicles on Assigned Trucks for this project."));
		return;
	}

	const used_elsewhere = vehicles_used_in_monthly_sets(frm, set_idx);
	const selected = new Set(entry.vehicles || []);
	const options = assigned.map((name) => {
		const taken = used_elsewhere.has(name) && !selected.has(name);
		return {
			label: taken ? `${name} (${__("in another set")})` : name,
			value: name,
			checked: selected.has(name) ? 1 : 0,
			disabled: taken ? 1 : 0,
		};
	});

	const dialog = new frappe.ui.Dialog({
		title: __("Select Vehicles — {0}", [entry.name || __("Set {0}", [set_idx + 1])]),
		size: "large",
		fields: [
			{
				fieldname: "actions",
				fieldtype: "HTML",
			},
			{
				fieldname: "filter",
				label: __("Search vehicles"),
				fieldtype: "Data",
			},
			{
				fieldname: "vehicles",
				label: __("Assigned Trucks"),
				fieldtype: "MultiCheck",
				columns: 3,
				options,
				onchange() {
					update_monthly_vehicle_picker_summary(dialog, entry);
				},
			},
			{
				fieldname: "summary",
				fieldtype: "HTML",
			},
		],
		primary_action_label: __("Apply Selection"),
		primary_action() {
			let picked = read_monthly_vehicle_picker_checked(dialog).filter(
				(name) => name && !used_elsewhere.has(name),
			);
			const limit = cint(entry.vehicle_qty);
			if (!picked.length) {
				frappe.msgprint(__("Select at least one vehicle."));
				return;
			}
			if (limit > 0 && picked.length > limit) {
				frappe.msgprint(__("This set allows only {0} vehicle(s).", [limit]));
				return;
			}
			if (limit > 0 && picked.length !== limit) {
				frappe.msgprint(
					__("Select exactly {0} vehicle(s) for this set (currently {1}).", [
						limit,
						picked.length,
					]),
				);
				return;
			}
			entry.vehicles = picked;
			sync_monthly_set_total_from_rate(entry);
			dialog.hide();
			persist_monthly_chargeable_sets(frm);
			render_monthly_chargeable_ui(frm);
			frappe.show_alert({
				message: __("Applied {0} vehicle(s) to {1}.", [
					picked.length,
					entry.name || __("Set {0}", [set_idx + 1]),
				]),
				indicator: "green",
			});
		},
	});

	dialog.fields_dict.actions.$wrapper.html(`
		<div class="mb-2 d-flex flex-wrap" style="gap:6px;">
			<button type="button" class="btn btn-xs btn-default" data-action="select-all">${__(
				"Fill Free Up To Qty",
			)}</button>
			<button type="button" class="btn btn-xs btn-default" data-action="select-visible">${__(
				"Select Visible",
			)}</button>
			<button type="button" class="btn btn-xs btn-default" data-action="clear">${__("Clear")}</button>
		</div>
	`);
	dialog.fields_dict.actions.$wrapper.find("button").on("click", function () {
		const action = $(this).data("action");
		const limit = cint(entry.vehicle_qty);
		const $boxes = dialog.fields_dict.vehicles.$wrapper.find(":checkbox");
		if (action === "clear") {
			$boxes.prop("checked", false);
			enforce_monthly_vehicle_picker_limit(dialog, entry);
			update_monthly_vehicle_picker_summary(dialog, entry);
			return;
		}

		let checked = 0;
		$boxes.each(function () {
			const $box = $(this);
			if ($box.attr("data-mc-locked") === "1") return;
			if ($box.prop("checked")) checked += 1;
		});
		let remaining = limit > 0 ? Math.max(limit - checked, 0) : Number.POSITIVE_INFINITY;

		$boxes.each(function () {
			if (remaining <= 0) return false;
			const $box = $(this);
			const value = $box.attr("data-unit");
			if (value === undefined) return;
			if ($box.attr("data-mc-locked") === "1") return;
			if ($box.prop("checked")) return;
			const $row = $box.closest(".checkbox, .form-check, .unit-checkbox");
			const visible = !$row.length || $row.is(":visible");
			if (action === "select-visible" && !visible) return;
			$box.prop("checked", true);
			remaining -= 1;
		});
		enforce_monthly_vehicle_picker_limit(dialog, entry);
		update_monthly_vehicle_picker_summary(dialog, entry);
	});

	dialog.show();
	dialog.fields_dict.vehicles.$wrapper.find(":checkbox").each(function () {
		const value = $(this).attr("data-unit");
		if (value && used_elsewhere.has(value) && !selected.has(value)) {
			$(this).prop("disabled", true);
			$(this).attr("data-mc-locked", "1");
			$(this).closest(".checkbox").css({ opacity: 0.55 });
		}
	});
	dialog.fields_dict.vehicles.$wrapper.on("change", ":checkbox", () => {
		enforce_monthly_vehicle_picker_limit(dialog, entry);
		update_monthly_vehicle_picker_summary(dialog, entry);
	});
	const $filter_input =
		dialog.fields_dict.filter.$input || dialog.fields_dict.filter.$wrapper.find("input");
	$filter_input.on("input", function () {
		const needle = (($(this).val() || "") + "").trim().toLowerCase();
		const $rows = dialog.fields_dict.vehicles.$wrapper.find(".checkbox");
		const $fallback = $rows.length
			? $rows
			: dialog.fields_dict.vehicles.$wrapper.find(".form-check, .unit-checkbox");
		$fallback.each(function () {
			const label = (($(this).text() || "") + "").toLowerCase();
			$(this).toggle(!needle || label.includes(needle));
		});
		update_monthly_vehicle_picker_summary(dialog, entry);
	});
	enforce_monthly_vehicle_picker_limit(dialog, entry);
	update_monthly_vehicle_picker_summary(dialog, entry);
}

function read_monthly_vehicle_picker_checked(dialog) {
	const picked = [];
	const $wrap = dialog.fields_dict.vehicles?.$wrapper;
	if (!$wrap || !$wrap.length) {
		return dialog.get_value("vehicles") || [];
	}
	$wrap.find(":checkbox").each(function () {
		const $box = $(this);
		if (!$box.prop("checked")) return;
		if ($box.attr("data-mc-locked") === "1") return;
		const value = (
			$box.attr("data-unit") ||
			$box.attr("data-value") ||
			$box.val() ||
			""
		).trim();
		if (value) picked.push(value);
	});
	if (picked.length) return picked;
	if (dialog.fields_dict.vehicles?.get_checked_options) {
		return dialog.fields_dict.vehicles.get_checked_options() || [];
	}
	return [];
}

function enforce_monthly_vehicle_picker_limit(dialog, entry) {
	const limit = cint(entry.vehicle_qty);
	const $boxes = dialog.fields_dict.vehicles.$wrapper.find(":checkbox");
	let checked = 0;
	$boxes.each(function () {
		const $box = $(this);
		if ($box.attr("data-mc-locked") === "1") return;
		if ($box.prop("checked")) checked += 1;
	});
	if (limit > 0 && checked > limit) {
		let keep = 0;
		$boxes.each(function () {
			const $box = $(this);
			if ($box.attr("data-mc-locked") === "1" || !$box.prop("checked")) return;
			keep += 1;
			if (keep > limit) $box.prop("checked", false);
		});
		checked = limit;
	}
	$boxes.each(function () {
		const $box = $(this);
		if ($box.attr("data-mc-locked") === "1") {
			$box.prop("disabled", true);
			$box.closest(".checkbox").css({ opacity: 0.55 });
			return;
		}
		if ($box.prop("checked")) {
			$box.prop("disabled", false);
			$box.closest(".checkbox").css({ opacity: 1 });
			return;
		}
		const at_limit = limit > 0 && checked >= limit;
		$box.prop("disabled", at_limit);
		$box.closest(".checkbox").css({ opacity: at_limit ? 0.45 : 1 });
	});
}

function update_monthly_vehicle_picker_summary(dialog, entry) {
	const picked = read_monthly_vehicle_picker_checked(dialog);
	const limit = cint(entry.vehicle_qty);
	const rate = flt(entry.rate);
	dialog.fields_dict.summary.$wrapper.html(`
		<div class="text-muted" style="margin-top:8px;">
			${__("Selected")}: <b>${picked.length}${limit ? ` / ${limit}` : ""}</b>
			&nbsp;|&nbsp;
			${__("Rate per vehicle")}: <b>${rate > 0 ? format_currency(rate) : "-"}</b>
		</div>
	`);
}

function open_create_monthly_chargeable_waybills_dialog(frm, opts) {
	opts = opts || {};
	if (frm.is_new() || frm.is_dirty()) {
		frappe.msgprint(__("Save the Project first."));
		return;
	}
	if ((frm.doc.custom_transportation_system || "").trim() !== "Monthly Basic") {
		frappe.msgprint(__("This action is only for Monthly Basic projects."));
		return;
	}

	init_monthly_chargeable_sets(frm);
	if (!(frm._monthly_chargeable_sets || []).length) {
		frappe.msgprint(__("Add at least one set in the Monthly Chargeable Template first."));
		return;
	}

	const set_vehicles = Array.isArray(opts.vehicles)
		? opts.vehicles.map((v) => (v || "").trim()).filter(Boolean)
		: null;
	if (set_vehicles && !set_vehicles.length) {
		frappe.msgprint(__("This set has no vehicles. Select vehicles first."));
		return;
	}

	frappe.call({
		method: "fleeto.api.monthly_chargeable.get_monthly_chargeable_create_context",
		args: { project: frm.doc.name },
		callback(r) {
			const ctx = r.message || {};
			let vehicles = ctx.vehicles || [];
			if (set_vehicles) {
				const priced = new Set(vehicles);
				vehicles = set_vehicles.filter((name) => priced.has(name));
				if (!vehicles.length) {
					frappe.msgprint(
						__(
							"No priced vehicles in {0}. Save the Project after selecting vehicles.",
							[opts.set_name || __("this set")],
						),
					);
					return;
				}
			}
			if (!vehicles.length) {
				frappe.msgprint(__("No priced vehicles found. Add vehicles to your sets first."));
				return;
			}

			const month_last = frappe.datetime.month_end();
			let start_default = ctx.booking_date || frappe.datetime.month_start();
			if (start_default > month_last) {
				start_default = frappe.datetime.month_start();
			}

			const dialog = new frappe.ui.Dialog({
				title: opts.set_name
					? __("Create Chargeable — {0}", [opts.set_name])
					: __("Create Monthly Chargeable Waybills"),
				fields: [
					{
						fieldname: "start",
						label: __("Start"),
						fieldtype: "Date",
						reqd: 1,
						default: start_default,
					},
					{
						fieldname: "end",
						label: __("Closing Date"),
						fieldtype: "Date",
						reqd: 1,
						default: month_last,
						description: __("Cannot be after the last day of the current month."),
					},
					{
						fieldname: "vehicles",
						label: __("Vehicles"),
						fieldtype: "MultiCheck",
						options: vehicles.map((name) => ({
							label: name,
							value: name,
							checked: 1,
						})),
					},
					{
						fieldname: "submit",
						label: __("Submit after create"),
						fieldtype: "Check",
						default: 0,
					},
				],
				primary_action_label: __("Create"),
				primary_action(values) {
					let selected = [];
					if (dialog.fields_dict.vehicles?.get_checked_options) {
						selected = dialog.fields_dict.vehicles.get_checked_options() || [];
					} else {
						selected = values.vehicles || [];
					}
					if (!selected.length) {
						frappe.msgprint(__("Select at least one vehicle."));
						return;
					}
					const month_last = frappe.datetime.month_end();
					if (values.end && values.end > month_last) {
						frappe.msgprint(
							__(
								"Monthly Chargeable Closing Date cannot be after {0} (end of current month).",
								[frappe.datetime.str_to_user(month_last)],
							),
						);
						return;
					}
					if (values.start && values.end && values.end < values.start) {
						frappe.msgprint(__("Closing Date cannot be before Start date."));
						return;
					}
					dialog.hide();
					frappe.call({
						method: "fleeto.api.monthly_chargeable.create_monthly_chargeable_waybills",
						args: {
							project: frm.doc.name,
							start: values.start,
							end: values.end,
							vehicles: selected,
							submit: cint(values.submit),
						},
						freeze: true,
						freeze_message: __("Creating waybills..."),
						callback(res) {
							show_monthly_chargeable_create_result(res.message || {});
						},
					});
				},
			});
			dialog.show();
		},
	});
}

function bold_text(value) {
	return `<b>${frappe.utils.escape_html(value || "")}</b>`;
}

function show_monthly_chargeable_create_result(result) {
	const created = result.created || [];
	const skipped = result.skipped || [];
	const lines = [];

	if (created.length) {
		lines.push(
			__("Created {0} waybill(s): {1}", [
				created.length,
				created
					.map((name) => frappe.utils.get_form_link("Project Waybill", name, true))
					.join(", "),
			]),
		);
	}

	skipped.forEach((row) => {
		if (row.reason === "open") {
			lines.push(
				__("Skipped {0}: open waybill {1}", [
					bold_text(row.vehicle),
					frappe.utils.get_form_link("Project Waybill", row.waybill, true),
				]),
			);
		} else if (row.reason === "open_other_project") {
			lines.push(
				__("Skipped {0}: open waybill {1} on project {2} must be closed first", [
					bold_text(row.vehicle),
					frappe.utils.get_form_link("Project Waybill", row.waybill, true),
					bold_text(row.project || "-"),
				]),
			);
		} else if (row.reason === "same_month") {
			lines.push(
				__("Skipped {0}: waybill {1} already exists for this month - use a new month", [
					bold_text(row.vehicle),
					frappe.utils.get_form_link("Project Waybill", row.waybill, true),
				]),
			);
		} else if (row.reason === "same_month_closed_not_allowed") {
			lines.push(
				__(
					"Skipped {0}: closed waybill {1} already exists for this month - only Allowed Same-Month Reopen Users on the project may create another",
					[
						bold_text(row.vehicle),
						frappe.utils.get_form_link("Project Waybill", row.waybill, true),
					],
				),
			);
		} else if (row.reason === "no_driver") {
			lines.push(
				__("Skipped {0}: no driver on Assigned Trucks / Fleet Truck Driver Assign", [
					bold_text(row.vehicle),
				]),
			);
		} else if (row.reason === "no_rate") {
			lines.push(
				__("Skipped {0}: no per-vehicle rate in Contract template", [
					bold_text(row.vehicle),
				]),
			);
		}
	});

	if (!lines.length) {
		frappe.msgprint(__("No waybills were created."));
		return;
	}

	frappe.msgprint({
		title: __("Monthly Chargeable Waybills"),
		indicator: created.length ? "green" : "orange",
		message: lines.join("<br>"),
	});
}
