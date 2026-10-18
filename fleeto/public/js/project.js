// frappe.ui.form.on("Project", {
// 	onload(frm) {
// 		setup_project_route_queries(frm);
// 	},

// 	refresh(frm) {
// 		setup_project_route_queries(frm);

// 		if (frm.fields_dict.custom_assigned_trucks?.grid) {
// 			frm.fields_dict.custom_assigned_trucks.grid.wrapper.find(".grid-add-row").hide();
// 			frm.set_df_property("custom_assigned_trucks", "cannot_add_rows", true);
// 		}

// 		if (frm.is_new()) {
// 			return;
// 		}

// 		const viewLabel = __("View Fleet Truck Driver Assignments");
// 		const createLabel = __("Fleet Truck Driver Assign");

// 		frm.remove_custom_button(viewLabel, __("View"));
// 		frm.remove_custom_button(createLabel, __("Create"));

// 		frm.add_custom_button(
// 			viewLabel,
// 			() => {
// 				frappe.set_route("List", "Fleet Truck Driver Assign", { project: frm.doc.name });
// 			},
// 			__("View")
// 		);

// 		if (frm.doc.docstatus === 1) {
// 			frm.add_custom_button(
// 				createLabel,
// 				() => {
// 					frappe.model.open_mapped_doc({
// 						method: "fleeto.api.truck_driver_assign.create_truck_driver_assign_from_project",
// 						frm,
// 					});
// 				},
// 				__("Create")
// 			);
// 		}

// 		render_operations_route_details(frm);
//         init_project_trip_state(frm);
//         render_project_pricing_ui(frm);
//         setup_field_copy_buttons(frm);
// 	},

//     before_save(frm) {
//         if (frm.project_trip_rules) {
//             frm.set_value('custom_trip_pricing_rules', JSON.stringify(frm.project_trip_rules));
//         }
//     }
    
// });

// frappe.ui.form.on("Fleet Route", {
// 	transport_route(frm, cdt, cdn) {
// 		validate_unique_project_transport_route(frm, cdt, cdn);
// 	},
// 	km(frm, cdt, cdn) {
// 		calculate_project_route_row_fuel(frm, cdt, cdn);
// 	},
// 	fuel_average(frm, cdt, cdn) {
// 		calculate_project_route_row_fuel(frm, cdt, cdn);
// 	},
// 	diesel_price(frm, cdt, cdn) {
// 		calculate_project_route_row_fuel(frm, cdt, cdn);
// 	},
// });

// function setup_project_route_queries(frm) {
// 	frm.set_query("transport_route", "custom_fleeto_project_routes", () => ({
// 		query: "fleeto.api.project_route.global_transport_route_query",
// 		filters: {
// 			project: frm.doc.name || "",
// 		},
// 	}));
// }

// function validate_unique_project_transport_route(frm, cdt, cdn) {
// 	const row = locals[cdt][cdn];
// 	const transport_route = (row.transport_route || "").trim();
// 	if (!transport_route) {
// 		return;
// 	}

// 	const duplicates = (frm.doc.custom_fleeto_project_routes || []).filter(
// 		(item) => (item.transport_route || "").trim() === transport_route && item.name !== row.name
// 	);
// 	if (duplicates.length) {
// 		frappe.msgprint(__("This route is already configured on this project."));
// 		frappe.model.set_value(cdt, cdn, "transport_route", "");
// 	}
// }

// function calculate_project_route_row_fuel(frm, cdt, cdn) {
// 	const row = locals[cdt][cdn];
// 	fleeto.route_fuel_calc.calculate_row(row);
// 	frm.refresh_field("custom_fleeto_project_routes");
// }

// frappe.ui.form.on('Operations Table', {
//     operation_template: function(frm, cdt, cdn) {
//         let row = locals[cdt][cdn];

//         if (!row.operation_template) {
//             render_operations_route_details(frm);
//             return;
//         }

//         // 1. Fetch the full Operation Template document
//         frappe.db.get_doc('Operation Template', row.operation_template).then(template_doc => {
//             const template_routes = (template_doc.routes || []).map(r => r.route_name).filter(Boolean);

//             // 2. Collect existing transport routes from custom_fleeto_project_routes
//             const project_routes = (frm.doc.custom_fleeto_project_routes || [])
//                 .map(r => r.transport_route)
//                 .filter(Boolean);

//             // 3. Find routes in the template that are NOT in the project routes
//             const missing_routes = template_routes.filter(r => !project_routes.includes(r));

//             if (missing_routes.length > 0) {
//                 // Clear the invalid row selection
//                 frappe.model.set_value(cdt, cdn, 'operation_template', null);

//                 // Notify the user
//                 frappe.msgprint({
//                     title: __('Route Not Available'),
//                     indicator: 'red',
//                     message: __(
//                         `The selected Operation Template <b>${template_doc.title || template_doc.name}</b> contains routes that are not configured in Project Routes:<br><br>
//                         <b>Missing Route(s):</b><br>
//                         <ul>${missing_routes.map(r => `<li><b>${r}</b></li>`).join('')}</ul>
//                         Please add these routes under Project Routes first.`
//                     )
//                 });
//             }

//             // 4. Update the HTML preview
//             render_operations_route_details(frm);
//         });
//     },

//     custom_operations_remove: function(frm) {
//         render_operations_route_details(frm);
//     }
// });

// function validate_all_operation_templates(frm) {
//     const rows = frm.doc.custom_operations || [];
//     const template_names = rows.map(r => r.operation_template).filter(Boolean);

//     if (template_names.length === 0) return;

//     const project_routes = (frm.doc.custom_fleeto_project_routes || [])
//         .map(r => r.transport_route)
//         .filter(Boolean);

//     const promises = template_names.map(name => frappe.db.get_doc('Operation Template', name));

//     return Promise.all(promises).then(docs => {
//         for (let doc of docs) {
//             const template_routes = (doc.routes || []).map(r => r.route_name).filter(Boolean);
//             const missing = template_routes.filter(r => !project_routes.includes(r));

//             if (missing.length > 0) {
//                 frappe.throw({
//                     title: __('Route Validation Failed'),
//                     message: `Operation Template <b>${doc.title || doc.name}</b> contains routes not present in Project Routes: <b>${missing.join(', ')}</b>`
//                 });
//             }
//         }
//     });
// }

// function render_operations_route_details(frm) {
//     const rows = frm.doc.custom_operations || [];
//     const template_names = rows
//         .map(r => r.operation_template)
//         .filter(Boolean);

//     if (template_names.length === 0) {
//         const emptyStateHtml = `
//             <div style="border: 1px dashed var(--border-color); border-radius: 4px; padding: 8px; text-align: center; background: var(--bg-light-gray); font-size: 11px; color: var(--text-muted);">
//                 <span>🗺️ No Operation Template selected.</span>
//             </div>
//         `;
//         frm.set_df_property('custom_operations_route_details', 'options', emptyStateHtml);
//         frm.refresh_field('custom_operations_route_details');
//         return;
//     }

//     const promises = template_names.map(name => frappe.db.get_doc('Operation Template', name));
    
//     Promise.all(promises).then(docs => {
//         let html = `<div style="display: flex; flex-direction: column; gap: 8px;">`;

//         docs.forEach(doc => {
//             const routeRows = (doc.routes || []).map((route, index) => {
//                 let typeBadge = 'background: rgba(108, 117, 125, 0.12); color: var(--text-color);';
//                 if (route.route_type === 'RoundTrip') typeBadge = 'background: rgba(13, 110, 253, 0.12); color: #0d6efd;';
//                 if (route.route_type === 'BackLoad') typeBadge = 'background: rgba(25, 135, 84, 0.12); color: #198754;';
//                 if (route.route_type === 'OneWay') typeBadge = 'background: rgba(255, 193, 7, 0.15); color: #b58105;';

//                 return `
//                     <tr style="border-bottom: 1px solid var(--border-color); font-size: 11px;">
//                         <td style="padding: 4px 8px; font-weight: 500; color: var(--text-color);">
//                             <span style="display: inline-block; width: 14px; height: 14px; line-height: 14px; text-align: center; border-radius: 50%; background: var(--bg-gray); font-size: 9px; margin-right: 4px; color: var(--text-muted);">
//                                 ${index + 1}
//                             </span>
//                             ${route.route_name || '-'}
//                         </td>
//                         <td style="padding: 4px 8px; color: var(--text-color);">
//                             <span style="color: #198754; font-size: 9px; vertical-align: middle;">●</span> ${route.loading || '-'}
//                         </td>
//                         <td style="padding: 4px 8px; color: var(--text-color);">
//                             <span style="color: #dc3545; font-size: 9px; vertical-align: middle;">●</span> ${route.off_loading || '-'}
//                         </td>
//                         <td style="padding: 4px 8px;">
//                             <span style="display: inline-block; padding: 1px 5px; border-radius: 3px; font-size: 10px; font-weight: 500; line-height: 1.2; ${typeBadge}">
//                                 ${route.route_type || '-'}
//                             </span>
//                         </td>
//                         <td style="padding: 4px 8px; color: var(--text-muted); font-size: 10px;">
//                             ${route.route_region || '-'}
//                         </td>
//                         <td style="padding: 4px 8px;">
//                             <span style="display: inline-block; padding: 1px 5px; border-radius: 3px; font-size: 10px; background: var(--bg-gray); color: var(--text-color); line-height: 1.2;">
//                                 ${route.activity || '-'}
//                             </span>
//                         </td>
//                     </tr>
//                 `;
//             }).join('');

//             html += `
//                 <div style="border: 1px solid var(--border-color); border-radius: 5px; background: var(--card-bg); overflow: hidden;">
//                     <div style="padding: 4px 8px; background: var(--bg-light-gray); border-bottom: 1px solid var(--border-color); display: flex; align-items: center; justify-content: space-between;">
//                         <span style="font-weight: 600; font-size: 11px; color: var(--text-color);">📋 ${doc.title || doc.name}</span>
//                         <span style="font-size: 10px; padding: 1px 5px; border-radius: 3px; background: var(--bg-gray); color: var(--text-muted);">
//                             ${(doc.routes || []).length} stage${(doc.routes || []).length === 1 ? '' : 's'}
//                         </span>
//                     </div>

//                     <div style="overflow-x: auto;">
//                         <table style="width: 100%; border-collapse: collapse; text-align: left;">
//                             <thead>
//                                 <tr style="background: var(--bg-color); border-bottom: 1px solid var(--border-color); font-size: 10px; text-transform: uppercase; letter-spacing: 0.3px; color: var(--text-muted);">
//                                     <th style="padding: 3px 8px; font-weight: 600;">Route</th>
//                                     <th style="padding: 3px 8px; font-weight: 600;">Loading</th>
//                                     <th style="padding: 3px 8px; font-weight: 600;">Off Loading</th>
//                                     <th style="padding: 3px 8px; font-weight: 600;">Type</th>
//                                     <th style="padding: 3px 8px; font-weight: 600;">Region</th>
//                                     <th style="padding: 3px 8px; font-weight: 600;">Activity</th>
//                                 </tr>
//                             </thead>
//                             <tbody>
//                                 ${routeRows || `<tr><td colspan="6" style="padding: 6px; text-align: center; color: var(--text-muted); font-size: 10px;">No routes linked.</td></tr>`}
//                             </tbody>
//                         </table>
//                     </div>
//                 </div>
//             `;
//         });

//         html += `</div>`;

//         frm.set_df_property('custom_operations_route_details', 'options', html);
//         frm.refresh_field('custom_operations_route_details');
//     });
// }

// function init_project_trip_state(frm) {
//     let raw = frm.doc.custom_trip_pricing_rules;
//     if (raw) {
//         try {
//             frm.project_trip_rules = typeof raw === 'string' ? JSON.parse(raw) : raw;
//         } catch (e) {
//             frm.project_trip_rules = { round_trips: [], per_legs: [] };
//         }
//     }
    
//     if (!frm.project_trip_rules || typeof frm.project_trip_rules !== 'object') {
//         frm.project_trip_rules = { round_trips: [], per_legs: [] };
//     }
//     if (!Array.isArray(frm.project_trip_rules.round_trips)) {
//         frm.project_trip_rules.round_trips = [];
//     }
//     if (!Array.isArray(frm.project_trip_rules.per_legs)) {
//         frm.project_trip_rules.per_legs = [];
//     }
// }

// function sync_project_trip_rules_to_doc(frm) {
//     frm.set_value('custom_trip_pricing_rules', JSON.stringify(frm.project_trip_rules));
// }

// function get_random_id() {
//     return Math.floor(1000 + Math.random() * 9000);
// }

// // Helper to sanitize tokens: removes leading/trailing spaces and replaces spaces with underscores
// function clean_token(val, fallback = '') {
//     let str = (val || fallback).toString().trim();
//     return str.replace(/\s+/g, '_');
// }

// // Single Leg: Loading-Offloading-OperationType-ContainerSize-ProjectName-RandomNumber (No spaces)
// function generate_single_leg_name(leg_obj, frm) {
//     let rand = get_random_id();
//     let p = clean_token(frm.doc.project_name || frm.doc.name, 'PROJECT');

//     let loading = clean_token(leg_obj.loading);
//     let offloading = clean_token(leg_obj.off_loading || leg_obj.offloading);
//     let route_str = (loading && offloading) ? `${loading}-${offloading}` : clean_token(leg_obj.leg, 'Leg');

//     let op = clean_token(leg_obj.operation_type, 'Full_Container');
//     let ctype = clean_token(leg_obj.container_type, 'ALL');

//     return `${route_str}-${op}-${ctype}-${p}-${rand}`;
// }

// // Round Trip Logic:
// // 1 Leg:  1st Leg Loading - 1st Leg Offloading
// // 2 Legs: 1st Leg Loading - 2nd Leg Offloading
// // 3+ Legs: 1st Leg Loading - 2nd Leg Loading - Last Leg Offloading
// function generate_round_trip_name(legs, frm) {
//     let rand = get_random_id();
//     let p = clean_token(frm.doc.project_name || frm.doc.name, 'PROJECT');

//     if (!legs || legs.length === 0) {
//         return `Round_Trip-${p}-${rand}`;
//     }

//     let locations = [];

//     if (legs.length === 1) {
//         let load = clean_token(legs[0].loading);
//         let offload = clean_token(legs[0].off_loading || legs[0].offloading);
//         if (load) locations.push(load);
//         if (offload) locations.push(offload);
//     } else if (legs.length === 2) {
//         let load1 = clean_token(legs[0].loading);
//         let offload2 = clean_token(legs[1].off_loading || legs[1].offloading);
//         if (load1) locations.push(load1);
//         if (offload2) locations.push(offload2);
//     } else {
//         // 3 or more legs
//         let load1 = clean_token(legs[0].loading);
//         let load2 = clean_token(legs[1].loading);
//         let last_offload = clean_token(legs[legs.length - 1].off_loading || legs[legs.length - 1].offloading);

//         if (load1) locations.push(load1);
//         if (load2) locations.push(load2);
//         if (last_offload) locations.push(last_offload);
//     }

//     let route_str = locations.length ? locations.join('-') : 'Round_Trip';
//     let op = clean_token(legs[0].operation_type, 'Full_Container');
//     let ctype = clean_token(legs[0].container_type, 'ALL');

//     return `${route_str}-${op}-${ctype}-Round_Trip-${p}-${rand}`;
// }

// async function get_routes_for_project(project) {
//     if (!project) return [];
//     return new Promise(resolve => {
//         frappe.call({
//             method: 'fleeto.api.sales_invoice.get_project_routes',
//             args: { project: project },
//             callback: (r) => resolve(r.message || []),
//             error: (err) => {
//                 console.error("Failed to load routes:", err);
//                 resolve([]);
//             }
//         });
//     });
// }


// async function render_project_pricing_ui(frm) {
//     let field = frm.get_field('custom_trip_pricing_html') || frm.fields_dict.custom_trip_pricing_html;
//     if (!field || !field.$wrapper) return;

//     init_project_trip_state(frm);

//     frm._active_pricing_tab = frm._active_pricing_tab || 'round_trips';

//     let routes = await get_routes_for_project(frm.doc.name);

//     // Prepare route lookup dataset
//     const route_list = routes.map((r) => ({
//         id: r.name,
//         label: r.route_name || r.name,
//         loading: r.loading || '',
//         off_loading: r.off_loading || ''
//     }));

//     const op_options = ['Full Container', 'Empty Container'].map((o) => `<option value="${o}">${o}</option>`).join('');
//     const act_options = ['Empty Collection', 'Empty Delivery', 'Full Receive', 'Full Collection', 'Full Delivery', 'Port Shuttling', 'Pull Out', 'Damage Collection', 'Damage Delivery', 'Damage Return', 'Damage Repair', 'Live Loading'].map((a) => `<option value="${a}">${a}</option>`).join('');
//     const ctype_options = ['ALL', '20DC', '40DC', '20HC', '40HC'].map((c) => `<option value="${c}">${c === 'ALL' ? 'All Types' : c}</option>`).join('');

//     // 1. ROUND TRIP CARDS
//     let round_trip_cards = (frm.project_trip_rules.round_trips || []).map((rule, r_idx) => {
//         let leg_chips = (rule.legs || []).map((l, l_idx) => {
//             return '<div class="d-inline-flex align-items-center m-1 px-2.5 py-1.5 rounded" style="background:#ffffff; border:1px solid #94a3b8; box-shadow:0 1px 2px rgba(0,0,0,0.06);">' +
//                 '<div style="font-size:12px; font-weight:600; display:flex; align-items:center; gap:5px;">' +
//                     '<span style="background-color:#007fff; color:#ffffff; padding:2px 8px; border-radius:4px;">' + frappe.utils.escape_html(l.leg) + '</span>' +
//                     '<span style="background-color:#fef3c7; color:#854d0e; border:1px solid #facc15; padding:2px 6px; border-radius:4px;">' + frappe.utils.escape_html(l.container_type || 'ALL') + '</span>' +
//                     '<span style="background-color:#f1f5f9; color:#1e293b; border:1px solid #cbd5e1; padding:2px 6px; border-radius:4px;">' + frappe.utils.escape_html(l.operation_type || 'Full Container') + '</span>' +
//                     '<span style="background-color:#e0f2fe; color:#0369a1; border:1px solid #7dd3fc; padding:2px 6px; border-radius:4px;">' + frappe.utils.escape_html(l.activity || 'Activity') + '</span>' +
//                 '</div>' +
//                 '<a href="javascript:void(0)" class="remove-rt-leg-btn text-danger font-weight-bold ml-2" data-rule="' + r_idx + '" data-leg="' + l_idx + '" style="font-size:16px; line-height:1; text-decoration:none;">&times;</a>' +
//             '</div>';
//         }).join('<span class="mx-2 font-weight-bold" style="color:#64748b; font-size:14px;">&rarr;</span>');

//         return `
//             <div class="trip-card mb-3 p-3 rounded" style="background:#ffffff; border:1px solid #cbd5e1; box-shadow:0 2px 4px rgba(0,0,0,0.08);">
//                 <div class="d-flex justify-content-between align-items-center mb-2 pb-2" style="border-bottom:1px solid #e2e8f0;">
//                     <span class="badge" style="font-size:12px; font-weight:700; background-color:#e6f2ff; color:#007fff; border:1px solid #b3d9ff; padding:5px 10px; border-radius:6px;">
//                         Round Trip #${r_idx + 1}
//                     </span>
//                     <button type="button" class="btn btn-xs btn-outline-danger font-weight-bold delete-rt-btn" data-rule="${r_idx}">
//                         <i class="fa fa-trash mr-1"></i> Delete
//                     </button>
//                 </div>
                
//                 <div class="mb-3">
//                     <label class="font-weight-bold text-uppercase mb-1" style="font-size:11px; color:#475569; letter-spacing:0.5px;">Sequence Legs</label>
//                     <div class="d-flex flex-wrap align-items-center p-2 mb-2 rounded" style="background:#f8fafc; border:1.5px dashed #94a3b8; min-height:48px;">
//                         ${leg_chips || '<span class="text-secondary small font-italic">No route legs added to this sequence yet.</span>'}
//                     </div>

//                     <div class="form-row align-items-center p-2 rounded" style="background:#f1f5f9; border:1px solid #cbd5e1;">
//                         <div class="col-sm-3 position-relative">
//                             <label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Route Leg (Search)</label>
//                             <input type="text" 
//                                 class="form-control form-control-sm rt-route-search-input" 
//                                 data-rule="${r_idx}" 
//                                 placeholder="Type route to search..." 
//                                 autocomplete="off"
//                                 style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8; font-weight:500;" />
//                             <input type="hidden" class="rt-route-hidden-val" data-rule="${r_idx}" value="" />
//                             <div class="rt-route-results-dropdown shadow rounded" 
//                                  data-rule="${r_idx}" 
//                                  style="display:none; position:absolute; top:100%; left:5px; right:5px; z-index:1050; max-height:220px; overflow-y:auto; background:#ffffff; border:1px solid #cbd5e1;"></div>
//                         </div>
//                         <div class="col-sm-2">
//                             <label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Container Type</label>
//                             <select class="form-control form-control-sm select-rt-ctype-picker" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8; font-weight:500;">${ctype_options}</select>
//                         </div>
//                         <div class="col-sm-3">
//                             <label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Operation Type</label>
//                             <select class="form-control form-control-sm select-rt-op-picker" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8; font-weight:500;">${op_options}</select>
//                         </div>
//                         <div class="col-sm-2">
//                             <label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Activity</label>
//                             <select class="form-control form-control-sm select-rt-act-picker" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8; font-weight:500;">${act_options}</select>
//                         </div>
//                         <div class="col-sm-2 text-right" style="margin-top:20px;">
//                             <button type="button" class="btn btn-sm btn-block font-weight-bold add-leg-to-rt-btn" data-rule="${r_idx}" style="background-color:#007fff; border-color:#007fff; color:#ffffff;">+ Add Leg</button>
//                         </div>
//                     </div>
//                 </div>

//                 <div class="row">
//                     <div class="col-sm-6">
//                         <label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Item / Service Name</label>
//                         <input type="text" class="form-control form-control-sm rt-name-input font-weight-bold" data-rule="${r_idx}" value="${frappe.utils.escape_html(rule.trip_name || '')}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
//                     </div>
//                     <div class="col-sm-3">
//                         <label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Rate (SAR)</label>
//                         <input type="number" step="0.01" class="form-control form-control-sm rt-rate-input text-right font-weight-bold" data-rule="${r_idx}" value="${rule.rate || 0}" style="background:#ffffff; color:#15803d; border:1px solid #94a3b8; font-size:13px;" />
//                     </div>
//                     <div class="col-sm-3">
//                         <label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">UOM</label>
//                         <input type="text" class="form-control form-control-sm rt-uom-input text-center font-weight-bold" data-rule="${r_idx}" value="${frappe.utils.escape_html(rule.uom || 'Nos')}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
//                     </div>
//                 </div>
//             </div>
//         `;
//     }).join('');

//     // 2. PER LEG ROWS
//     let per_leg_rows = (frm.project_trip_rules.per_legs || []).map((rule, r_idx) => {
//         let current_route = route_list.find((r) => r.id === rule.leg);
//         let display_label = current_route ? current_route.label : (rule.leg || '');
//         let curr_ctype = rule.container_type || 'ALL';
//         let curr_op = rule.operation_type || 'Full Container';
//         let curr_act = rule.activity || 'Empty Collection';

//         let ctype_opts = ['ALL', '20DC', '40DC', '20HC', '40HC'].map((c) => {
//             let sel = curr_ctype === c ? 'selected' : '';
//             let txt = c === 'ALL' ? 'All Types' : c;
//             return '<option value="' + c + '" ' + sel + '>' + txt + '</option>';
//         }).join('');

//         let op_opts = ['Full Container', 'Empty Container'].map((o) => {
//             let sel = curr_op === o ? 'selected' : '';
//             return '<option value="' + o + '" ' + sel + '>' + o + '</option>';
//         }).join('');

//         let act_opts = ['Empty Collection', 'Empty Delivery', 'Full Receive', 'Full Collection', 'Full Delivery', 'Port Shuttling', 'Pull Out', 'Damage Collection', 'Damage Delivery', 'Damage Return', 'Damage Repair', 'Live Loading'].map((a) => {
//             let sel = curr_act === a ? 'selected' : '';
//             return '<option value="' + a + '" ' + sel + '>' + a + '</option>';
//         }).join('');

//         return '<tr style="border-bottom:1px solid #e2e8f0; background:#ffffff;">' +
//             '<td width="22%" style="vertical-align:middle; padding:8px; position:relative;">' +
//                 '<input type="text" class="form-control form-control-sm pl-route-search-input font-weight-bold" data-rule="' + r_idx + '" placeholder="Search route..." autocomplete="off" value="' + frappe.utils.escape_html(display_label) + '" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />' +
//                 '<div class="pl-route-results-dropdown shadow rounded" data-rule="' + r_idx + '" style="display:none; position:absolute; top:100%; left:8px; right:8px; z-index:1050; max-height:200px; overflow-y:auto; background:#ffffff; border:1px solid #cbd5e1;"></div>' +
//             '</td>' +
//             '<td width="13%" style="vertical-align:middle; padding:8px;">' +
//                 '<select class="form-control form-control-sm pl-ctype-select" data-rule="' + r_idx + '" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;">' + ctype_opts + '</select>' +
//             '</td>' +
//             '<td width="15%" style="vertical-align:middle; padding:8px;">' +
//                 '<select class="form-control form-control-sm pl-op-select" data-rule="' + r_idx + '" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;">' + op_opts + '</select>' +
//             '</td>' +
//             '<td width="15%" style="vertical-align:middle; padding:8px;">' +
//                 '<select class="form-control form-control-sm pl-act-select" data-rule="' + r_idx + '" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;">' + act_opts + '</select>' +
//             '</td>' +
//             '<td style="vertical-align:middle; padding:8px;">' +
//                 '<input type="text" class="form-control form-control-sm pl-name-input font-weight-bold" data-rule="' + r_idx + '" value="' + frappe.utils.escape_html(rule.trip_name || '') + '" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />' +
//             '</td>' +
//             '<td width="10%" style="vertical-align:middle; padding:8px;">' +
//                 '<input type="number" step="0.01" class="form-control form-control-sm pl-rate-input text-right font-weight-bold" data-rule="' + r_idx + '" value="' + (rule.rate || 0) + '" style="background:#ffffff; color:#15803d; border:1px solid #94a3b8; font-size:13px;" />' +
//             '</td>' +
//             '<td width="7%" style="vertical-align:middle; padding:8px;">' +
//                 '<input type="text" class="form-control form-control-sm pl-uom-input text-center font-weight-bold" data-rule="' + r_idx + '" value="' + frappe.utils.escape_html(rule.uom || 'Nos') + '" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />' +
//             '</td>' +
//             '<td width="4%" class="text-center" style="vertical-align:middle; padding:8px;">' +
//                 '<button type="button" class="btn btn-xs btn-outline-danger font-weight-bold delete-pl-btn" data-rule="' + r_idx + '"><i class="fa fa-trash"></i></button>' +
//             '</td>' +
//         '</tr>';
//     }).join('');

//     const is_rt = frm._active_pricing_tab === 'round_trips';

//     let wrapper_html = `
//         <div style="background-color:#007fff; border:1px solid #0066cc; border-radius:12px; padding:18px; color:#ffffff; margin-top:10px; box-shadow:0 4px 12px rgba(0,127,255,0.2);">
//             <div class="d-flex justify-content-between align-items-center mb-3 pb-3 flex-wrap" style="border-bottom:1px solid rgba(255,255,255,0.25); gap:12px;">
//                 <div>
//                     <h6 class="mb-0 font-weight-bold" style="color:#ffffff; font-size:16px; display:flex; align-items:center; gap:8px;">
//                         <i class="fa fa-sliders" style="color:#ffffff;"></i> Project Trip Pricing Engine
//                     </h6>
//                     <small style="color:#e0f2fe; font-weight:500;">Configure rate lookups and rules for automated Sales Invoicing</small>
//                 </div>

//                 <div class="d-inline-flex p-1 rounded" style="background:rgba(255,255,255,0.2); border:1px solid rgba(255,255,255,0.3);">
//                     <button type="button" class="btn btn-xs btn-toggle-tab" data-tab="round_trips" 
//                         style="padding:6px 14px; font-weight:700; border-radius:6px; transition:all 0.15s ease; ${is_rt ? 'background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.15); border:none;' : 'background:transparent; color:#ffffff; border:none;'}">
//                         <i class="fa fa-refresh mr-1"></i> Round Trips <span class="badge ml-1" style="background:${is_rt ? '#007fff' : 'rgba(255,255,255,0.3)'}; color:#ffffff;">${(frm.project_trip_rules.round_trips || []).length}</span>
//                     </button>
//                     <button type="button" class="btn btn-xs btn-toggle-tab" data-tab="per_legs" 
//                         style="padding:6px 14px; font-weight:700; border-radius:6px; transition:all 0.15s ease; ${!is_rt ? 'background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.15); border:none;' : 'background:transparent; color:#ffffff; border:none;'}">
//                         <i class="fa fa-arrows-h mr-1"></i> Per Leg Rates <span class="badge ml-1" style="background:${!is_rt ? '#007fff' : 'rgba(255,255,255,0.3)'}; color:#ffffff;">${(frm.project_trip_rules.per_legs || []).length}</span>
//                     </button>
//                 </div>
//             </div>

//             <!-- TAB 1: ROUND TRIPS -->
//             <div class="pricing-tab-pane" id="pane-round-trips" style="display: ${is_rt ? 'block' : 'none'};">
//                 <div class="d-flex justify-content-between align-items-center mb-3">
//                     <span class="font-weight-bold text-uppercase" style="font-size:12px; color:#ffffff; letter-spacing:0.5px;">1. Multi-Leg / Round Trip Combinations</span>
//                     <button type="button" class="btn btn-sm font-weight-bold" id="ui-btn-add-rt" style="background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.12); border:none;">
//                         <i class="fa fa-plus mr-1"></i> Add Round Trip
//                     </button>
//                 </div>
//                 ${round_trip_cards || '<div class="small p-4 rounded text-center" style="background:rgba(255,255,255,0.15); border:1.5px dashed rgba(255,255,255,0.4); color:#ffffff; font-weight:500;">No Round Trip rules configured yet. Click the button above to add one.</div>'}
//             </div>

//             <!-- TAB 2: PER LEG -->
//             <div class="pricing-tab-pane" id="pane-per-legs" style="display: ${!is_rt ? 'block' : 'none'};">
//                 <div class="d-flex justify-content-between align-items-center mb-3">
//                     <span class="font-weight-bold text-uppercase" style="font-size:12px; color:#ffffff; letter-spacing:0.5px;">2. Per-Leg Fallback Rates</span>
//                     <button type="button" class="btn btn-sm font-weight-bold" id="ui-btn-add-pl" style="background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.12); border:none;">
//                         <i class="fa fa-plus mr-1"></i> Add Per Leg
//                     </button>
//                 </div>
//                 ${per_leg_rows ? `
//                     <div style="background:#ffffff; border:1px solid #cbd5e1; border-radius:8px; overflow:visible; box-shadow:0 2px 6px rgba(0,0,0,0.08);">
//                         <table class="table table-sm mb-0" style="color:#0f172a;">
//                             <thead style="background:#f1f5f9; color:#334155; font-size:11px; font-weight:700; text-transform:uppercase; border-bottom:1.5px solid #cbd5e1;">
//                                 <tr>
//                                     <th style="border-top:none; padding:10px 8px;">Route Leg</th>
//                                     <th style="border-top:none; padding:10px 8px;">Container Type</th>
//                                     <th style="border-top:none; padding:10px 8px;">Operation</th>
//                                     <th style="border-top:none; padding:10px 8px;">Activity</th>
//                                     <th style="border-top:none; padding:10px 8px;">Item Name</th>
//                                     <th class="text-right" style="border-top:none; padding:10px 8px;">Rate</th>
//                                     <th class="text-center" style="border-top:none; padding:10px 8px;">UOM</th>
//                                     <th style="border-top:none; padding:10px 8px;"></th>
//                                 </tr>
//                             </thead>
//                             <tbody>${per_leg_rows}</tbody>
//                         </table>
//                     </div>
//                 ` : '<div class="small p-4 rounded text-center" style="background:rgba(255,255,255,0.15); border:1.5px dashed rgba(255,255,255,0.4); color:#ffffff; font-weight:500;">No Per Leg rules configured yet. Click the button above to add one.</div>'}
//             </div>
//         </div>
//     `;

//     field.$wrapper.html(wrapper_html);

//     // DROPDOWN RENDER HELPER
//     function render_dropdown_items(query, container, onClick) {
//         let q = (query || '').toLowerCase().trim();
//         let filtered = route_list.filter((r) => 
//             r.label.toLowerCase().includes(q) || 
//             r.id.toLowerCase().includes(q)
//         );

//         if (!filtered.length) {
//             container.html('<div class="p-2 text-muted small">No routes found</div>').show();
//             return;
//         }

//         let items_html = filtered.map((r) => `
//             <div class="route-item px-2 py-1.5 text-dark small" style="cursor:pointer; border-bottom:1px solid #f1f5f9;" 
//                  data-id="${frappe.utils.escape_html(r.id)}" 
//                  data-loading="${frappe.utils.escape_html(r.loading)}" 
//                  data-offloading="${frappe.utils.escape_html(r.off_loading)}" 
//                  data-label="${frappe.utils.escape_html(r.label)}">
//                 <div class="font-weight-bold" style="color:#0f172a;">${frappe.utils.escape_html(r.label)}</div>
//                 ${r.id !== r.label ? `<div class="text-secondary" style="font-size:10px;">${frappe.utils.escape_html(r.id)}</div>` : ''}
//             </div>
//         `).join('');

//         container.html(items_html).show();
//         container.find('.route-item').hover(
//             function() { $(this).css('background', '#f1f5f9'); },
//             function() { $(this).css('background', '#ffffff'); }
//         ).on('click', function() {
//             onClick($(this));
//             container.hide();
//         });
//     }

//     // CLOSE DROPDOWNS ON OUTSIDE CLICK
//     $(document).off('click.routeDropdown').on('click.routeDropdown', (e) => {
//         if (!$(e.target).closest('.rt-route-search-input, .rt-route-results-dropdown, .pl-route-search-input, .pl-route-results-dropdown').length) {
//             field.$wrapper.find('.rt-route-results-dropdown, .pl-route-results-dropdown').hide();
//         }
//     });

//     // ROUND TRIP SEARCH LISTENER
//     field.$wrapper.find('.rt-route-search-input').on('focus input', function() {
//         let r_idx = $(this).data('rule');
//         let dropdown = field.$wrapper.find(`.rt-route-results-dropdown[data-rule="${r_idx}"]`);
//         let input = $(this);
//         let hidden = field.$wrapper.find(`.rt-route-hidden-val[data-rule="${r_idx}"]`);

//         render_dropdown_items(input.val(), dropdown, ($item) => {
//             input.val($item.data('label'));
//             hidden.val($item.data('id'))
//                   .data('loading', $item.data('loading'))
//                   .data('offloading', $item.data('offloading'));
//         });
//     });

//     // PER LEG SEARCH LISTENER
//     field.$wrapper.find('.pl-route-search-input').on('focus input', function() {
//         let r_idx = $(this).data('rule');
//         let dropdown = field.$wrapper.find(`.pl-route-results-dropdown[data-rule="${r_idx}"]`);
//         let input = $(this);

//         render_dropdown_items(input.val(), dropdown, ($item) => {
//             input.val($item.data('label'));
//             let leg_row = frm.project_trip_rules.per_legs[r_idx];
//             leg_row.leg = $item.data('id');
//             leg_row.loading = $item.data('loading') || '';
//             leg_row.off_loading = $item.data('offloading') || '';
//             leg_row.trip_name = generate_single_leg_name(leg_row, frm);

//             sync_project_trip_rules_to_doc(frm);
//             render_project_pricing_ui(frm);
//         });
//     });

//     // TAB TOGGLE
//     field.$wrapper.find('.btn-toggle-tab').on('click', function(e) {
//         e.preventDefault();
//         frm._active_pricing_tab = $(this).data('tab');
//         render_project_pricing_ui(frm);
//     });

//     // ROUND TRIP LISTENERS
//     field.$wrapper.find('.add-leg-to-rt-btn').on('click', function() {
//         let r_idx = parseInt($(this).data('rule'));
//         let hidden = field.$wrapper.find(`.rt-route-hidden-val[data-rule="${r_idx}"]`);
//         let route_id = hidden.val();

//         if (!route_id) {
//             frappe.msgprint(__('Please search and select a Route Leg first.'));
//             return;
//         }

//         let rule = frm.project_trip_rules.round_trips[r_idx];
//         rule.legs.push({
//             leg: route_id,
//             loading: hidden.data('loading') || '',
//             off_loading: hidden.data('offloading') || '',
//             container_type: field.$wrapper.find(`.select-rt-ctype-picker[data-rule="${r_idx}"]`).val() || 'ALL',
//             operation_type: field.$wrapper.find(`.select-rt-op-picker[data-rule="${r_idx}"]`).val() || 'Full Container',
//             activity: field.$wrapper.find(`.select-rt-act-picker[data-rule="${r_idx}"]`).val() || 'Empty Collection'
//         });

//         rule.trip_name = generate_round_trip_name(rule.legs, frm);
//         sync_project_trip_rules_to_doc(frm);
//         render_project_pricing_ui(frm);
//     });

//     field.$wrapper.find('#ui-btn-add-rt').on('click', () => {
//         frm.project_trip_rules.round_trips.push({
//             trip_name: generate_round_trip_name([], frm),
//             rate: 1000,
//             uom: 'Nos',
//             legs: []
//         });
//         sync_project_trip_rules_to_doc(frm);
//         render_project_pricing_ui(frm);
//     });

//     field.$wrapper.find('.delete-rt-btn').on('click', function() {
//         let idx = parseInt($(this).data('rule'));
//         frm.project_trip_rules.round_trips.splice(idx, 1);
//         sync_project_trip_rules_to_doc(frm);
//         render_project_pricing_ui(frm);
//     });

//     field.$wrapper.find('.remove-rt-leg-btn').on('click', function() {
//         let r_idx = parseInt($(this).data('rule'));
//         let l_idx = parseInt($(this).data('leg'));
//         let rule = frm.project_trip_rules.round_trips[r_idx];

//         rule.legs.splice(l_idx, 1);
//         rule.trip_name = generate_round_trip_name(rule.legs, frm);
//         sync_project_trip_rules_to_doc(frm);
//         render_project_pricing_ui(frm);
//     });

//     field.$wrapper.find('.rt-name-input').on('change', function() {
//         let idx = parseInt($(this).data('rule'));
//         frm.project_trip_rules.round_trips[idx].trip_name = $(this).val();
//         sync_project_trip_rules_to_doc(frm);
//     });
//     field.$wrapper.find('.rt-rate-input').on('change', function() {
//         let idx = parseInt($(this).data('rule'));
//         frm.project_trip_rules.round_trips[idx].rate = flt($(this).val());
//         sync_project_trip_rules_to_doc(frm);
//     });
//     field.$wrapper.find('.rt-uom-input').on('change', function() {
//         let idx = parseInt($(this).data('rule'));
//         frm.project_trip_rules.round_trips[idx].uom = $(this).val();
//         sync_project_trip_rules_to_doc(frm);
//     });

//     // PER LEG LISTENERS
//     field.$wrapper.find('#ui-btn-add-pl').on('click', () => {
//         let default_leg = (routes && routes.length > 0) ? routes[0] : null;
//         let new_leg = {
//             leg: default_leg ? default_leg.name : '',
//             loading: default_leg ? (default_leg.loading || '') : '',
//             off_loading: default_leg ? (default_leg.off_loading || '') : '',
//             container_type: 'ALL',
//             operation_type: 'Full Container',
//             activity: 'Empty Collection',
//             rate: 500,
//             uom: 'Nos'
//         };
//         new_leg.trip_name = generate_single_leg_name(new_leg, frm);

//         frm.project_trip_rules.per_legs.push(new_leg);
//         sync_project_trip_rules_to_doc(frm);
//         render_project_pricing_ui(frm);
//     });

//     field.$wrapper.find('.delete-pl-btn').on('click', function() {
//         let idx = parseInt($(this).data('rule'));
//         frm.project_trip_rules.per_legs.splice(idx, 1);
//         sync_project_trip_rules_to_doc(frm);
//         render_project_pricing_ui(frm);
//     });

//     field.$wrapper.find('.pl-ctype-select').on('change', function() {
//         let idx = parseInt($(this).data('rule'));
//         let leg_row = frm.project_trip_rules.per_legs[idx];
//         leg_row.container_type = $(this).val();
//         leg_row.trip_name = generate_single_leg_name(leg_row, frm);
//         sync_project_trip_rules_to_doc(frm);
//         render_project_pricing_ui(frm);
//     });

//     field.$wrapper.find('.pl-op-select').on('change', function() {
//         let idx = parseInt($(this).data('rule'));
//         let leg_row = frm.project_trip_rules.per_legs[idx];
//         leg_row.operation_type = $(this).val();
//         leg_row.trip_name = generate_single_leg_name(leg_row, frm);
//         sync_project_trip_rules_to_doc(frm);
//         render_project_pricing_ui(frm);
//     });

//     field.$wrapper.find('.pl-act-select').on('change', function() {
//         let idx = parseInt($(this).data('rule'));
//         frm.project_trip_rules.per_legs[idx].activity = $(this).val();
//         sync_project_trip_rules_to_doc(frm);
//     });

//     field.$wrapper.find('.pl-name-input').on('change', function() {
//         let idx = parseInt($(this).data('rule'));
//         frm.project_trip_rules.per_legs[idx].trip_name = $(this).val();
//         sync_project_trip_rules_to_doc(frm);
//     });

//     field.$wrapper.find('.pl-rate-input').on('change', function() {
//         let idx = parseInt($(this).data('rule'));
//         frm.project_trip_rules.per_legs[idx].rate = flt($(this).val());
//         sync_project_trip_rules_to_doc(frm);
//     });

//     field.$wrapper.find('.pl-uom-input').on('change', function() {
//         let idx = parseInt($(this).data('rule'));
//         frm.project_trip_rules.per_legs[idx].uom = $(this).val();
//         sync_project_trip_rules_to_doc(frm);
//     });
// }

// function setup_field_copy_buttons(frm) {
//     const target_fields = [
//         { fieldname: 'custom_mandatory_waybill_fields', label: __('Mandatory Waybill Fields') },
//         { fieldname: 'custom_mandatory_sales_order_fields', label: __('Mandatory Sales Order Fields') },
//         { fieldname: 'custom_hidden_waybill_fields', label: __('Hidden Waybill Fields') },
//         { fieldname: 'custom_hidden_sales_order_fields', label: __('Hidden Sales Order Fields') }
//     ];

//     target_fields.forEach(target => {
//         const field = frm.get_field(target.fieldname);
//         if (!field || !field.$wrapper) return;

//         // Prevent duplicate buttons on form reload/refresh
//         field.$wrapper.find('.btn-copy-from-project').remove();

//         // Render button directly below the multiselect control
//         const $btn =$(`
//             <div class="mt-2 btn-copy-from-project">
//                 <button type="button" class="btn btn-xs btn-default text-muted">
//                     <i class="fa fa-copy mr-1"></i> ${__('Copy from Project')}
//                 </button>
//             </div>
//         `);

//         $btn.find('button').on('click', () => {
//             prompt_copy_field_values(frm, target.fieldname, target.label);
//         });

//         field.$wrapper.append($btn);
//     });
// }

// function prompt_copy_field_values(frm, fieldname, field_label) {
//     const d = new frappe.ui.Dialog({
//         title: __('Copy {0}', [field_label]),
//         fields: [
//             {
//                 label: __('Source Project'),
//                 fieldname: 'source_project',
//                 fieldtype: 'Link',
//                 options: 'Project',
//                 reqd: 1,
//                 get_query: () => ({
//                     filters: { name: ['!=', frm.doc.name || ''] }
//                 })
//             },
//             {
//                 label: __('Replace Existing Values'),
//                 fieldname: 'overwrite',
//                 fieldtype: 'Check',
//                 default: 0,
//                 description: __('Check to clear existing selections before copying.')
//             }
//         ],
//         primary_action_label: __('Copy'),
//         primary_action: async (values) => {
//             d.hide();
//             frappe.dom.freeze(__('Copying fields...'));

//             try {
//                 const source_doc = await frappe.db.get_doc('Project', values.source_project);
//                 const source_rows = source_doc[fieldname] || [];

//                 if (!source_rows.length) {
//                     frappe.msgprint(__('Source project has no data for {0}.', [field_label]));
//                     return;
//                 }

//                 if (values.overwrite) {
//                     frm.clear_table(fieldname);
//                 }

//                 // Prevent duplicate entries
//                 const current_values = new Set(
//                     (frm.doc[fieldname] || []).map(r => r.field)
//                 );

//                 let added_count = 0;
//                 source_rows.forEach(row => {
//                     if (row.field && !current_values.has(row.field)) {
//                         const child = frm.add_child(fieldname);
//                         child.field = row.field;
//                         current_values.add(row.field);
//                         added_count++;
//                     }
//                 });

//                 frm.refresh_field(fieldname);

//                 frappe.show_alert({
//                     message: __('Added {0} items to {1}.', [added_count, field_label]),
//                     indicator: 'green'
//                 });
//             } catch (err) {
//                 frappe.msgprint({
//                     title: __('Error'),
//                     message: err.message || __('Failed to fetch source project.'),
//                     indicator: 'red'
//                 });
//             } finally {
//                 frappe.dom.unfreeze();
//             }
//         }
//     });

//     d.show();
// }

// frappe.ui.form.on("Project", {
// 	onload(frm) {
// 		setup_project_route_queries(frm);
// 	},

// 	refresh(frm) {
// 		setup_project_route_queries(frm);

// 		if (frm.fields_dict.custom_assigned_trucks?.grid) {
// 			frm.fields_dict.custom_assigned_trucks.grid.wrapper.find(".grid-add-row").hide();
// 			frm.set_df_property("custom_assigned_trucks", "cannot_add_rows", true);
// 		}

// 		if (frm.is_new()) {
// 			return;
// 		}

// 		const viewLabel = __("View Fleet Truck Driver Assignments");
// 		const createLabel = __("Fleet Truck Driver Assign");

// 		frm.remove_custom_button(viewLabel, __("View"));
// 		frm.remove_custom_button(createLabel, __("Create"));

// 		frm.add_custom_button(
// 			viewLabel,
// 			() => {
// 				frappe.set_route("List", "Fleet Truck Driver Assign", { project: frm.doc.name });
// 			},
// 			__("View")
// 		);

// 		if (frm.doc.docstatus === 1) {
// 			frm.add_custom_button(
// 				createLabel,
// 				() => {
// 					frappe.model.open_mapped_doc({
// 						method: "fleeto.api.truck_driver_assign.create_truck_driver_assign_from_project",
// 						frm,
// 					});
// 				},
// 				__("Create")
// 			);
// 		}

// 		render_operations_route_details(frm);
// 		init_project_trip_state(frm);
// 		render_project_pricing_ui(frm);
// 		setup_field_copy_buttons(frm);
// 	},

// 	before_save(frm) {
// 		if (frm.project_trip_rules) {
// 			frm.set_value("custom_trip_pricing_rules", JSON.stringify(frm.project_trip_rules));
// 		}
// 	},
// });

// frappe.ui.form.on("Fleet Route", {
// 	transport_route(frm, cdt, cdn) {
// 		validate_unique_project_transport_route(frm, cdt, cdn);
// 	},
// 	km(frm, cdt, cdn) {
// 		calculate_project_route_row_fuel(frm, cdt, cdn);
// 	},
// 	fuel_average(frm, cdt, cdn) {
// 		calculate_project_route_row_fuel(frm, cdt, cdn);
// 	},
// 	diesel_price(frm, cdt, cdn) {
// 		calculate_project_route_row_fuel(frm, cdt, cdn);
// 	},
// });

// function setup_project_route_queries(frm) {
// 	frm.set_query("transport_route", "custom_fleeto_project_routes", () => ({
// 		query: "fleeto.api.project_route.global_transport_route_query",
// 		filters: {
// 			project: frm.doc.name || "",
// 		},
// 	}));
// }

// function validate_unique_project_transport_route(frm, cdt, cdn) {
// 	const row = locals[cdt][cdn];
// 	const transport_route = (row.transport_route || "").trim();
// 	if (!transport_route) {
// 		return;
// 	}

// 	const duplicates = (frm.doc.custom_fleeto_project_routes || []).filter(
// 		(item) => (item.transport_route || "").trim() === transport_route && item.name !== row.name
// 	);
// 	if (duplicates.length) {
// 		frappe.msgprint(__("This route is already configured on this project."));
// 		frappe.model.set_value(cdt, cdn, "transport_route", "");
// 	}
// }

// function calculate_project_route_row_fuel(frm, cdt, cdn) {
// 	const row = locals[cdt][cdn];
// 	fleeto.route_fuel_calc.calculate_row(row);
// 	frm.refresh_field("custom_fleeto_project_routes");
// }

// frappe.ui.form.on("Operations Table", {
// 	operation_template: function (frm, cdt, cdn) {
// 		let row = locals[cdt][cdn];

// 		if (!row.operation_template) {
// 			render_operations_route_details(frm);
// 			return;
// 		}

// 		frappe.db.get_doc("Operation Template", row.operation_template).then((template_doc) => {
// 			const template_routes = (template_doc.routes || []).map((r) => r.route_name).filter(Boolean);

// 			const project_routes = (frm.doc.custom_fleeto_project_routes || [])
// 				.map((r) => r.transport_route)
// 				.filter(Boolean);

// 			const missing_routes = template_routes.filter((r) => !project_routes.includes(r));

// 			if (missing_routes.length > 0) {
// 				frappe.model.set_value(cdt, cdn, "operation_template", null);

// 				frappe.msgprint({
// 					title: __("Route Not Available"),
// 					indicator: "red",
// 					message: __(
// 						`The selected Operation Template <b>${template_doc.title || template_doc.name}</b> contains routes that are not configured in Project Routes:<br><br>
// 						<b>Missing Route(s):</b><br>
// 						<ul>${missing_routes.map((r) => `<li><b>${r}</b></li>`).join("")}</ul>
// 						Please add these routes under Project Routes first.`
// 					),
// 				});
// 			}

// 			render_operations_route_details(frm);
// 		});
// 	},

// 	custom_operations_remove: function (frm) {
// 		render_operations_route_details(frm);
// 	},
// });

// function validate_all_operation_templates(frm) {
// 	const rows = frm.doc.custom_operations || [];
// 	const template_names = rows.map((r) => r.operation_template).filter(Boolean);

// 	if (template_names.length === 0) return;

// 	const project_routes = (frm.doc.custom_fleeto_project_routes || [])
// 		.map((r) => r.transport_route)
// 		.filter(Boolean);

// 	const promises = template_names.map((name) => frappe.db.get_doc("Operation Template", name));

// 	return Promise.all(promises).then((docs) => {
// 		for (let doc of docs) {
// 			const template_routes = (doc.routes || []).map((r) => r.route_name).filter(Boolean);
// 			const missing = template_routes.filter((r) => !project_routes.includes(r));

// 			if (missing.length > 0) {
// 				frappe.throw({
// 					title: __("Route Validation Failed"),
// 					message: `Operation Template <b>${doc.title || doc.name}</b> contains routes not present in Project Routes: <b>${missing.join(", ")}</b>`,
// 				});
// 			}
// 		}
// 	});
// }

// function render_operations_route_details(frm) {
// 	const rows = frm.doc.custom_operations || [];
// 	const template_names = rows.map((r) => r.operation_template).filter(Boolean);

// 	if (template_names.length === 0) {
// 		const emptyStateHtml = `
// 			<div style="border: 1px dashed var(--border-color); border-radius: 4px; padding: 8px; text-align: center; background: var(--bg-light-gray); font-size: 11px; color: var(--text-muted);">
// 				<span>🗺️ No Operation Template selected.</span>
// 			</div>
// 		`;
// 		frm.set_df_property("custom_operations_route_details", "options", emptyStateHtml);
// 		frm.refresh_field("custom_operations_route_details");
// 		return;
// 	}

// 	const promises = template_names.map((name) => frappe.db.get_doc("Operation Template", name));

// 	Promise.all(promises).then((docs) => {
// 		let html = `<div style="display: flex; flex-direction: column; gap: 8px;">`;

// 		docs.forEach((doc) => {
// 			const routeRows = (doc.routes || [])
// 				.map((route, index) => {
// 					let typeBadge = "background: rgba(108, 117, 125, 0.12); color: var(--text-color);";
// 					if (route.route_type === "RoundTrip") typeBadge = "background: rgba(13, 110, 253, 0.12); color: #0d6efd;";
// 					if (route.route_type === "BackLoad") typeBadge = "background: rgba(25, 135, 84, 0.12); color: #198754;";
// 					if (route.route_type === "OneWay") typeBadge = "background: rgba(255, 193, 7, 0.15); color: #b58105;";

// 					return `
// 						<tr style="border-bottom: 1px solid var(--border-color); font-size: 11px;">
// 							<td style="padding: 4px 8px; font-weight: 500; color: var(--text-color);">
// 								<span style="display: inline-block; width: 14px; height: 14px; line-height: 14px; text-align: center; border-radius: 50%; background: var(--bg-gray); font-size: 9px; margin-right: 4px; color: var(--text-muted);">
// 									${index + 1}
// 								</span>
// 								${route.route_name || "-"}
// 							</td>
// 							<td style="padding: 4px 8px; color: var(--text-color);">
// 								<span style="color: #198754; font-size: 9px; vertical-align: middle;">●</span> ${route.loading || "-"}
// 							</td>
// 							<td style="padding: 4px 8px; color: var(--text-color);">
// 								<span style="color: #dc3545; font-size: 9px; vertical-align: middle;">●</span> ${route.off_loading || "-"}
// 							</td>
// 							<td style="padding: 4px 8px;">
// 								<span style="display: inline-block; padding: 1px 5px; border-radius: 3px; font-size: 10px; font-weight: 500; line-height: 1.2; ${typeBadge}">
// 									${route.route_type || "-"}
// 								</span>
// 							</td>
// 							<td style="padding: 4px 8px; color: var(--text-muted); font-size: 10px;">
// 								${route.route_region || "-"}
// 							</td>
// 							<td style="padding: 4px 8px;">
// 								<span style="display: inline-block; padding: 1px 5px; border-radius: 3px; font-size: 10px; background: var(--bg-gray); color: var(--text-color); line-height: 1.2;">
// 									${route.activity || "-"}
// 								</span>
// 							</td>
// 						</tr>
// 					`;
// 				})
// 				.join("");

// 			html += `
// 				<div style="border: 1px solid var(--border-color); border-radius: 5px; background: var(--card-bg); overflow: hidden;">
// 					<div style="padding: 4px 8px; background: var(--bg-light-gray); border-bottom: 1px solid var(--border-color); display: flex; align-items: center; justify-content: space-between;">
// 						<span style="font-weight: 600; font-size: 11px; color: var(--text-color);">📋 ${doc.title || doc.name}</span>
// 						<span style="font-size: 10px; padding: 1px 5px; border-radius: 3px; background: var(--bg-gray); color: var(--text-muted);">
// 							${(doc.routes || []).length} stage${(doc.routes || []).length === 1 ? "" : "s"}
// 						</span>
// 					</div>

// 					<div style="overflow-x: auto;">
// 						<table style="width: 100%; border-collapse: collapse; text-align: left;">
// 							<thead>
// 								<tr style="background: var(--bg-color); border-bottom: 1px solid var(--border-color); font-size: 10px; text-transform: uppercase; letter-spacing: 0.3px; color: var(--text-muted);">
// 									<th style="padding: 3px 8px; font-weight: 600;">Route</th>
// 									<th style="padding: 3px 8px; font-weight: 600;">Loading</th>
// 									<th style="padding: 3px 8px; font-weight: 600;">Off Loading</th>
// 									<th style="padding: 3px 8px; font-weight: 600;">Type</th>
// 									<th style="padding: 3px 8px; font-weight: 600;">Region</th>
// 									<th style="padding: 3px 8px; font-weight: 600;">Activity</th>
// 								</tr>
// 							</thead>
// 							<tbody>
// 								${routeRows || `<tr><td colspan="6" style="padding: 6px; text-align: center; color: var(--text-muted); font-size: 10px;">No routes linked.</td></tr>`}
// 							</tbody>
// 						</table>
// 					</div>
// 				</div>
// 			`;
// 		});

// 		html += `</div>`;

// 		frm.set_df_property("custom_operations_route_details", "options", html);
// 		frm.refresh_field("custom_operations_route_details");
// 	});
// }

// function init_project_trip_state(frm) {
// 	let raw = frm.doc.custom_trip_pricing_rules;
// 	if (raw) {
// 		try {
// 			frm.project_trip_rules = typeof raw === "string" ? JSON.parse(raw) : raw;
// 		} catch (e) {
// 			frm.project_trip_rules = { round_trips: [], per_legs: [] };
// 		}
// 	}

// 	if (!frm.project_trip_rules || typeof frm.project_trip_rules !== "object") {
// 		frm.project_trip_rules = { round_trips: [], per_legs: [] };
// 	}
// 	if (!Array.isArray(frm.project_trip_rules.round_trips)) {
// 		frm.project_trip_rules.round_trips = [];
// 	}
// 	if (!Array.isArray(frm.project_trip_rules.per_legs)) {
// 		frm.project_trip_rules.per_legs = [];
// 	}

// 	frm.project_trip_rules.round_trips.forEach((r, idx) => {
// 		if (r.priority === undefined || r.priority === null) r.priority = idx + 1;
// 	});
// 	frm.project_trip_rules.per_legs.forEach((r, idx) => {
// 		if (r.priority === undefined || r.priority === null) r.priority = idx + 1;
// 	});
// }

// function sync_project_trip_rules_to_doc(frm) {
// 	frm.set_value("custom_trip_pricing_rules", JSON.stringify(frm.project_trip_rules));
// }

// function get_random_id() {
// 	return Math.floor(1000 + Math.random() * 9000);
// }

// function clean_token(val, fallback = "") {
// 	let str = (val || fallback).toString().trim();
// 	return str.replace(/\s+/g, "_");
// }

// function generate_single_leg_name(leg_obj, frm) {
// 	let rand = get_random_id();
// 	let p = clean_token(frm.doc.project_name || frm.doc.name, "PROJECT");

// 	let loading = clean_token(leg_obj.loading);
// 	let offloading = clean_token(leg_obj.off_loading || leg_obj.offloading);
// 	let route_str = loading && offloading ? `${loading}-${offloading}` : clean_token(leg_obj.leg, "Leg");

// 	let op = clean_token(leg_obj.operation_type, "Full_Container");
// 	let ctype = clean_token(leg_obj.container_type, "ALL");

// 	return `${route_str}-${op}-${ctype}-${p}-${rand}`;
// }

// function generate_round_trip_name(legs, frm) {
// 	let rand = get_random_id();
// 	let p = clean_token(frm.doc.project_name || frm.doc.name, "PROJECT");

// 	if (!legs || legs.length === 0) {
// 		return `Round_Trip-${p}-${rand}`;
// 	}

// 	let locations = [];

// 	if (legs.length === 1) {
// 		let load = clean_token(legs[0].loading);
// 		let offload = clean_token(legs[0].off_loading || legs[0].offloading);
// 		if (load) locations.push(load);
// 		if (offload) locations.push(offload);
// 	} else if (legs.length === 2) {
// 		let load1 = clean_token(legs[0].loading);
// 		let offload2 = clean_token(legs[1].off_loading || legs[1].offloading);
// 		if (load1) locations.push(load1);
// 		if (offload2) locations.push(offload2);
// 	} else {
// 		let load1 = clean_token(legs[0].loading);
// 		let load2 = clean_token(legs[1].loading);
// 		let last_offload = clean_token(legs[legs.length - 1].off_loading || legs[legs.length - 1].offloading);

// 		if (load1) locations.push(load1);
// 		if (load2) locations.push(load2);
// 		if (last_offload) locations.push(last_offload);
// 	}

// 	let route_str = locations.length ? locations.join("-") : "Round_Trip";
// 	let op = clean_token(legs[0].operation_type, "Full_Container");
// 	let ctype = clean_token(legs[0].container_type, "ALL");

// 	return `${route_str}-${op}-${ctype}-Round_Trip-${p}-${rand}`;
// }

// async function get_routes_for_project(project) {
// 	if (!project) return [];
// 	return new Promise((resolve) => {
// 		frappe.call({
// 			method: "fleeto.api.sales_invoice.get_project_routes",
// 			args: { project: project },
// 			callback: (r) => resolve(r.message || []),
// 			error: (err) => {
// 				console.error("Failed to load routes:", err);
// 				resolve([]);
// 			},
// 		});
// 	});
// }

// async function render_project_pricing_ui(frm) {
// 	let field = frm.get_field("custom_trip_pricing_html") || frm.fields_dict.custom_trip_pricing_html;
// 	if (!field || !field.$wrapper) return;

// 	init_project_trip_state(frm);

// 	frm._active_pricing_tab = frm._active_pricing_tab || "round_trips";

// 	let routes = await get_routes_for_project(frm.doc.name);

// 	const route_list = routes.map((r) => ({
// 		id: r.name,
// 		label: r.route_name || r.name,
// 		loading: r.loading || "",
// 		off_loading: r.off_loading || "",
// 	}));

// 	const op_options = ["Full Container", "Empty Container"]
// 		.map((o) => `<option value="${o}">${o}</option>`)
// 		.join("");
// 	const act_options = [
// 		"Empty Collection",
// 		"Empty Delivery",
// 		"Full Receive",
// 		"Full Collection",
// 		"Full Delivery",
// 		"Port Shuttling",
// 		"Pull Out",
// 		"Damage Collection",
// 		"Damage Delivery",
// 		"Damage Return",
// 		"Damage Repair",
// 		"Live Loading",
// 	]
// 		.map((a) => `<option value="${a}">${a}</option>`)
// 		.join("");
// 	const ctype_options = ["ALL", "20DC", "40DC", "20HC", "40HC"]
// 		.map((c) => `<option value="${c}">${c === "ALL" ? "All Types" : c}</option>`)
// 		.join("");

// 	// 1. ROUND TRIP CARDS
// 	let round_trip_cards = (frm.project_trip_rules.round_trips || [])
// 		.map((rule, r_idx) => {
// 			let leg_chips = (rule.legs || [])
// 				.map((l, l_idx) => {
// 					return (
// 						'<div class="d-inline-flex align-items-center m-1 px-2.5 py-1.5 rounded" style="background:#ffffff; border:1px solid #94a3b8; box-shadow:0 1px 2px rgba(0,0,0,0.06);">' +
// 						'<div style="font-size:12px; font-weight:600; display:flex; align-items:center; gap:5px;">' +
// 						'<span style="background-color:#007fff; color:#ffffff; padding:2px 8px; border-radius:4px;">' +
// 						frappe.utils.escape_html(l.leg) +
// 						"</span>" +
// 						'<span style="background-color:#fef3c7; color:#854d0e; border:1px solid #facc15; padding:2px 6px; border-radius:4px;">' +
// 						frappe.utils.escape_html(l.container_type || "ALL") +
// 						"</span>" +
// 						'<span style="background-color:#f1f5f9; color:#1e293b; border:1px solid #cbd5e1; padding:2px 6px; border-radius:4px;">' +
// 						frappe.utils.escape_html(l.operation_type || "Full Container") +
// 						"</span>" +
// 						'<span style="background-color:#e0f2fe; color:#0369a1; border:1px solid #7dd3fc; padding:2px 6px; border-radius:4px;">' +
// 						frappe.utils.escape_html(l.activity || "Activity") +
// 						"</span>" +
// 						"</div>" +
// 						'<a href="javascript:void(0)" class="remove-rt-leg-btn text-danger font-weight-bold ml-2" data-rule="' +
// 						r_idx +
// 						'" data-leg="' +
// 						l_idx +
// 						'" style="font-size:16px; line-height:1; text-decoration:none;">&times;</a>' +
// 						"</div>"
// 					);
// 				})
// 				.join('<span class="mx-2 font-weight-bold" style="color:#64748b; font-size:14px;">&rarr;</span>');

// 			return `
// 				<div class="trip-card mb-3 p-3 rounded" style="background:#ffffff; border:1px solid #cbd5e1; box-shadow:0 2px 4px rgba(0,0,0,0.08);">
// 					<div class="d-flex justify-content-between align-items-center mb-2 pb-2" style="border-bottom:1px solid #e2e8f0;">
// 						<div class="d-flex align-items-center" style="gap:8px;">
// 							<span class="badge" style="font-size:12px; font-weight:700; background-color:#e6f2ff; color:#007fff; border:1px solid #b3d9ff; padding:5px 10px; border-radius:6px;">
// 								Round Trip #${r_idx + 1}
// 							</span>
// 							<span class="badge" style="font-size:11px; font-weight:600; background-color:#f8fafc; color:#475569; border:1px solid #cbd5e1; padding:4px 8px; border-radius:6px;">
// 								Priority: ${rule.priority !== undefined ? rule.priority : r_idx + 1}
// 							</span>
// 						</div>
// 						<button type="button" class="btn btn-xs btn-outline-danger font-weight-bold delete-rt-btn" data-rule="${r_idx}">
// 							<i class="fa fa-trash mr-1"></i> Delete
// 						</button>
// 					</div>

// 					<div class="mb-3">
// 						<label class="font-weight-bold text-uppercase mb-1" style="font-size:11px; color:#475569; letter-spacing:0.5px;">Sequence Legs (${(rule.legs || []).length})</label>
// 						<div class="d-flex flex-wrap align-items-center p-2 mb-2 rounded" style="background:#f8fafc; border:1.5px dashed #94a3b8; min-height:48px;">
// 							${leg_chips || '<span class="text-secondary small font-italic">No route legs added to this sequence yet.</span>'}
// 						</div>

// 						<div class="form-row align-items-center p-2 rounded" style="background:#f1f5f9; border:1px solid #cbd5e1;">
// 							<div class="col-sm-3 position-relative">
// 								<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Route Leg (Search)</label>
// 								<input type="text"
// 									class="form-control form-control-sm rt-route-search-input"
// 									data-rule="${r_idx}"
// 									placeholder="Type route to search..."
// 									autocomplete="off"
// 									style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8; font-weight:500;" />
// 								<input type="hidden" class="rt-route-hidden-val" data-rule="${r_idx}" value="" />
// 								<div class="rt-route-results-dropdown shadow rounded"
// 									 data-rule="${r_idx}"
// 									 style="display:none; position:absolute; top:100%; left:5px; right:5px; z-index:1050; max-height:220px; overflow-y:auto; background:#ffffff; border:1px solid #cbd5e1;"></div>
// 							</div>
// 							<div class="col-sm-2">
// 								<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Container Type</label>
// 								<select class="form-control form-control-sm select-rt-ctype-picker" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8; font-weight:500;">${ctype_options}</select>
// 							</div>
// 							<div class="col-sm-3">
// 								<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Operation Type</label>
// 								<select class="form-control form-control-sm select-rt-op-picker" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8; font-weight:500;">${op_options}</select>
// 							</div>
// 							<div class="col-sm-2">
// 								<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Activity</label>
// 								<select class="form-control form-control-sm select-rt-act-picker" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8; font-weight:500;">${act_options}</select>
// 							</div>
// 							<div class="col-sm-2 text-right" style="margin-top:20px;">
// 								<button type="button" class="btn btn-sm btn-block font-weight-bold add-leg-to-rt-btn" data-rule="${r_idx}" style="background-color:#007fff; border-color:#007fff; color:#ffffff;">+ Add Leg</button>
// 							</div>
// 						</div>
// 					</div>

// 					<div class="row">
// 						<div class="col-sm-5">
// 							<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Item / Service Name</label>
// 							<input type="text" class="form-control form-control-sm rt-name-input font-weight-bold" data-rule="${r_idx}" value="${frappe.utils.escape_html(rule.trip_name || "")}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
// 						</div>
// 						<div class="col-sm-2">
// 							<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Priority</label>
// 							<input type="number" class="form-control form-control-sm rt-priority-input text-center font-weight-bold" data-rule="${r_idx}" value="${rule.priority !== undefined ? rule.priority : r_idx + 1}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
// 						</div>
// 						<div class="col-sm-3">
// 							<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Rate (SAR)</label>
// 							<input type="number" step="0.01" class="form-control form-control-sm rt-rate-input text-right font-weight-bold" data-rule="${r_idx}" value="${rule.rate || 0}" style="background:#ffffff; color:#15803d; border:1px solid #94a3b8; font-size:13px;" />
// 						</div>
// 						<div class="col-sm-2">
// 							<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">UOM</label>
// 							<input type="text" class="form-control form-control-sm rt-uom-input text-center font-weight-bold" data-rule="${r_idx}" value="${frappe.utils.escape_html(rule.uom || "TRIP")}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
// 						</div>
// 					</div>
// 				</div>
// 			`;
// 		})
// 		.join("");

// 	// 2. PER LEG ROWS
// 	let per_leg_rows = (frm.project_trip_rules.per_legs || [])
// 		.map((rule, r_idx) => {
// 			let current_route = route_list.find((r) => r.id === rule.leg);
// 			let display_label = current_route ? current_route.label : rule.leg || "";
// 			let curr_ctype = rule.container_type || "ALL";
// 			let curr_op = rule.operation_type || "Full Container";
// 			let curr_act = rule.activity || "Empty Collection";

// 			let ctype_opts = ["ALL", "20DC", "40DC", "20HC", "40HC"]
// 				.map((c) => {
// 					let sel = curr_ctype === c ? "selected" : "";
// 					let txt = c === "ALL" ? "All Types" : c;
// 					return '<option value="' + c + '" ' + sel + ">" + txt + "</option>";
// 				})
// 				.join("");

// 			let op_opts = ["Full Container", "Empty Container"]
// 				.map((o) => {
// 					let sel = curr_op === o ? "selected" : "";
// 					return '<option value="' + o + '" ' + sel + ">" + o + "</option>";
// 				})
// 				.join("");

// 			let act_opts = [
// 				"Empty Collection",
// 				"Empty Delivery",
// 				"Full Receive",
// 				"Full Collection",
// 				"Full Delivery",
// 				"Port Shuttling",
// 				"Pull Out",
// 				"Damage Collection",
// 				"Damage Delivery",
// 				"Damage Return",
// 				"Damage Repair",
// 				"Live Loading",
// 			]
// 				.map((a) => {
// 					let sel = curr_act === a ? "selected" : "";
// 					return '<option value="' + a + '" ' + sel + ">" + a + "</option>";
// 				})
// 				.join("");

// 			return (
// 				'<tr style="border-bottom:1px solid #e2e8f0; background:#ffffff;">' +
// 				'<td width="20%" style="vertical-align:middle; padding:8px; position:relative;">' +
// 				'<input type="text" class="form-control form-control-sm pl-route-search-input font-weight-bold" data-rule="' +
// 				r_idx +
// 				'" placeholder="Search route..." autocomplete="off" value="' +
// 				frappe.utils.escape_html(display_label) +
// 				'" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />' +
// 				'<div class="pl-route-results-dropdown shadow rounded" data-rule="' +
// 				r_idx +
// 				'" style="display:none; position:absolute; top:100%; left:8px; right:8px; z-index:1050; max-height:200px; overflow-y:auto; background:#ffffff; border:1px solid #cbd5e1;"></div>' +
// 				"</td>" +
// 				'<td width="11%" style="vertical-align:middle; padding:8px;">' +
// 				'<select class="form-control form-control-sm pl-ctype-select" data-rule="' +
// 				r_idx +
// 				'" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;">' +
// 				ctype_opts +
// 				"</select>" +
// 				"</td>" +
// 				'<td width="13%" style="vertical-align:middle; padding:8px;">' +
// 				'<select class="form-control form-control-sm pl-op-select" data-rule="' +
// 				r_idx +
// 				'" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;">' +
// 				op_opts +
// 				"</select>" +
// 				"</td>" +
// 				'<td width="13%" style="vertical-align:middle; padding:8px;">' +
// 				'<select class="form-control form-control-sm pl-act-select" data-rule="' +
// 				r_idx +
// 				'" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;">' +
// 				act_opts +
// 				"</select>" +
// 				"</td>" +
// 				'<td style="vertical-align:middle; padding:8px;">' +
// 				'<input type="text" class="form-control form-control-sm pl-name-input font-weight-bold" data-rule="' +
// 				r_idx +
// 				'" value="' +
// 				frappe.utils.escape_html(rule.trip_name || "") +
// 				'" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />' +
// 				"</td>" +
// 				'<td width="8%" style="vertical-align:middle; padding:8px;">' +
// 				'<input type="number" class="form-control form-control-sm pl-priority-input text-center font-weight-bold" data-rule="' +
// 				r_idx +
// 				'" value="' +
// 				(rule.priority !== undefined ? rule.priority : r_idx + 1) +
// 				'" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />' +
// 				"</td>" +
// 				'<td width="10%" style="vertical-align:middle; padding:8px;">' +
// 				'<input type="number" step="0.01" class="form-control form-control-sm pl-rate-input text-right font-weight-bold" data-rule="' +
// 				r_idx +
// 				'" value="' +
// 				(rule.rate || 0) +
// 				'" style="background:#ffffff; color:#15803d; border:1px solid #94a3b8; font-size:13px;" />' +
// 				"</td>" +
// 				'<td width="7%" style="vertical-align:middle; padding:8px;">' +
// 				'<input type="text" class="form-control form-control-sm pl-uom-input text-center font-weight-bold" data-rule="' +
// 				r_idx +
// 				'" value="' +
// 				frappe.utils.escape_html(rule.uom || "Nos") +
// 				'" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />' +
// 				"</td>" +
// 				'<td width="4%" class="text-center" style="vertical-align:middle; padding:8px;">' +
// 				'<button type="button" class="btn btn-xs btn-outline-danger font-weight-bold delete-pl-btn" data-rule="' +
// 				r_idx +
// 				'"><i class="fa fa-trash"></i></button>' +
// 				"</td>" +
// 				"</tr>"
// 			);
// 		})
// 		.join("");

// 	const is_rt = frm._active_pricing_tab === "round_trips";

// 	let wrapper_html = `
// 		<div style="background-color:#007fff; border:1px solid #0066cc; border-radius:12px; padding:18px; color:#ffffff; margin-top:10px; box-shadow:0 4px 12px rgba(0,127,255,0.2);">
// 			<div class="d-flex justify-content-between align-items-center mb-3 pb-3 flex-wrap" style="border-bottom:1px solid rgba(255,255,255,0.25); gap:12px;">
// 				<div>
// 					<h6 class="mb-0 font-weight-bold" style="color:#ffffff; font-size:16px; display:flex; align-items:center; gap:8px;">
// 						<i class="fa fa-sliders" style="color:#ffffff;"></i> Project Trip Pricing Engine
// 					</h6>
// 					<small style="color:#e0f2fe; font-weight:500;">Configure rate lookups and rules for automated Sales Invoicing</small>
// 				</div>

// 				<div class="d-flex align-items-center flex-wrap" style="gap:8px;">
// 					<button type="button" class="btn btn-xs font-weight-bold btn-import-pricing-excel" style="background:#ffffff; color:#007fff; border:none; padding:6px 12px; border-radius:6px; box-shadow:0 2px 4px rgba(0,0,0,0.15);">
// 						<i class="fa fa-file-excel-o mr-1"></i> Import Excel / CSV
// 					</button>
// 					<button type="button" class="btn btn-xs font-weight-bold btn-sort-priority" style="background:rgba(255,255,255,0.2); color:#ffffff; border:1px solid rgba(255,255,255,0.3); padding:6px 12px; border-radius:6px;">
// 						<i class="fa fa-sort-numeric-asc mr-1"></i> Sort by Priority
// 					</button>
// 					<div class="d-inline-flex p-1 rounded" style="background:rgba(255,255,255,0.2); border:1px solid rgba(255,255,255,0.3);">
// 						<button type="button" class="btn btn-xs btn-toggle-tab" data-tab="round_trips"
// 							style="padding:6px 14px; font-weight:700; border-radius:6px; transition:all 0.15s ease; ${is_rt ? "background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.15); border:none;" : "background:transparent; color:#ffffff; border:none;"}">
// 							<i class="fa fa-refresh mr-1"></i> Round Trips <span class="badge ml-1" style="background:${is_rt ? "#007fff" : "rgba(255,255,255,0.3)"}; color:#ffffff;">${(frm.project_trip_rules.round_trips || []).length}</span>
// 						</button>
// 						<button type="button" class="btn btn-xs btn-toggle-tab" data-tab="per_legs"
// 							style="padding:6px 14px; font-weight:700; border-radius:6px; transition:all 0.15s ease; ${!is_rt ? "background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.15); border:none;" : "background:transparent; color:#ffffff; border:none;"}">
// 							<i class="fa fa-arrows-h mr-1"></i> Per Leg Rates <span class="badge ml-1" style="background:${!is_rt ? "#007fff" : "rgba(255,255,255,0.3)"}; color:#ffffff;">${(frm.project_trip_rules.per_legs || []).length}</span>
// 						</button>
// 					</div>
// 				</div>
// 			</div>

// 			<!-- TAB 1: ROUND TRIPS -->
// 			<div class="pricing-tab-pane" id="pane-round-trips" style="display: ${is_rt ? "block" : "none"};">
// 				<div class="d-flex justify-content-between align-items-center mb-3">
// 					<span class="font-weight-bold text-uppercase" style="font-size:12px; color:#ffffff; letter-spacing:0.5px;">1. Multi-Leg / Round Trip Combinations</span>
// 					<div class="d-flex" style="gap:6px;">
// 						<button type="button" class="btn btn-sm font-weight-bold" id="ui-btn-add-rt" style="background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.12); border:none;">
// 							<i class="fa fa-plus mr-1"></i> Add Round Trip
// 						</button>
// 					</div>
// 				</div>
// 				${round_trip_cards || '<div class="small p-4 rounded text-center" style="background:rgba(255,255,255,0.15); border:1.5px dashed rgba(255,255,255,0.4); color:#ffffff; font-weight:500;">No Round Trip rules configured yet. Click the button above to add one.</div>'}
// 			</div>

// 			<!-- TAB 2: PER LEG -->
// 			<div class="pricing-tab-pane" id="pane-per-legs" style="display: ${!is_rt ? "block" : "none"};">
// 				<div class="d-flex justify-content-between align-items-center mb-3">
// 					<span class="font-weight-bold text-uppercase" style="font-size:12px; color:#ffffff; letter-spacing:0.5px;">2. Per-Leg Fallback Rates</span>
// 					<div class="d-flex" style="gap:6px;">
// 						<button type="button" class="btn btn-sm font-weight-bold" id="ui-btn-add-pl" style="background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.12); border:none;">
// 							<i class="fa fa-plus mr-1"></i> Add Per Leg
// 						</button>
// 					</div>
// 				</div>
// 				${
// 					per_leg_rows
// 						? `
// 					<div style="background:#ffffff; border:1px solid #cbd5e1; border-radius:8px; overflow:visible; box-shadow:0 2px 6px rgba(0,0,0,0.08);">
// 						<table class="table table-sm mb-0" style="color:#0f172a;">
// 							<thead style="background:#f1f5f9; color:#334155; font-size:11px; font-weight:700; text-transform:uppercase; border-bottom:1.5px solid #cbd5e1;">
// 								<tr>
// 									<th style="border-top:none; padding:10px 8px;">Route Leg</th>
// 									<th style="border-top:none; padding:10px 8px;">Container Type</th>
// 									<th style="border-top:none; padding:10px 8px;">Operation</th>
// 									<th style="border-top:none; padding:10px 8px;">Activity</th>
// 									<th style="border-top:none; padding:10px 8px;">Item Name</th>
// 									<th class="text-center" style="border-top:none; padding:10px 8px;">Priority</th>
// 									<th class="text-right" style="border-top:none; padding:10px 8px;">Rate</th>
// 									<th class="text-center" style="border-top:none; padding:10px 8px;">UOM</th>
// 									<th style="border-top:none; padding:10px 8px;"></th>
// 								</tr>
// 							</thead>
// 							<tbody>${per_leg_rows}</tbody>
// 						</table>
// 					</div>
// 				`
// 						: '<div class="small p-4 rounded text-center" style="background:rgba(255,255,255,0.15); border:1.5px dashed rgba(255,255,255,0.4); color:#ffffff; font-weight:500;">No Per Leg rules configured yet. Click the button above to add one.</div>'
// 				}
// 			</div>
// 		</div>
// 	`;

// 	field.$wrapper.html(wrapper_html);

// 	function render_dropdown_items(query, container, onClick) {
// 		let q = (query || "").toLowerCase().trim();
// 		let filtered = route_list.filter(
// 			(r) => r.label.toLowerCase().includes(q) || r.id.toLowerCase().includes(q)
// 		);

// 		if (!filtered.length) {
// 			container.html('<div class="p-2 text-muted small">No routes found</div>').show();
// 			return;
// 		}

// 		let items_html = filtered
// 			.map(
// 				(r) => `
// 			<div class="route-item px-2 py-1.5 text-dark small" style="cursor:pointer; border-bottom:1px solid #f1f5f9;"
// 				 data-id="${frappe.utils.escape_html(r.id)}"
// 				 data-loading="${frappe.utils.escape_html(r.loading)}"
// 				 data-offloading="${frappe.utils.escape_html(r.off_loading)}"
// 				 data-label="${frappe.utils.escape_html(r.label)}">
// 				<div class="font-weight-bold" style="color:#0f172a;">${frappe.utils.escape_html(r.label)}</div>
// 				${r.id !== r.label ? `<div class="text-secondary" style="font-size:10px;">${frappe.utils.escape_html(r.id)}</div>` : ""}
// 			</div>
// 		`
// 			)
// 			.join("");

// 		container.html(items_html).show();
// 		container
// 			.find(".route-item")
// 			.hover(
// 				function () {
// 					$(this).css("background", "#f1f5f9");
// 				},
// 				function () {
// 					$(this).css("background", "#ffffff");
// 				}
// 			)
// 			.on("click", function () {
// 				onClick($(this));
// 				container.hide();
// 			});
// 	}

// 	$(document)
// 		.off("click.routeDropdown")
// 		.on("click.routeDropdown", (e) => {
// 			if (
// 				!$(e.target).closest(
// 					".rt-route-search-input, .rt-route-results-dropdown, .pl-route-search-input, .pl-route-results-dropdown"
// 				).length
// 			) {
// 				field.$wrapper.find(".rt-route-results-dropdown, .pl-route-results-dropdown").hide();
// 			}
// 		});

// 	field.$wrapper.find(".rt-route-search-input").on("focus input", function () {
// 		let r_idx = $(this).data("rule");
// 		let dropdown = field.$wrapper.find(`.rt-route-results-dropdown[data-rule="${r_idx}"]`);
// 		let input = $(this);
// 		let hidden = field.$wrapper.find(`.rt-route-hidden-val[data-rule="${r_idx}"]`);

// 		render_dropdown_items(input.val(), dropdown, ($item) => {
// 			input.val($item.data("label"));
// 			hidden
// 				.val($item.data("id"))
// 				.data("loading", $item.data("loading"))
// 				.data("offloading", $item.data("offloading"));
// 		});
// 	});

// 	field.$wrapper.find(".pl-route-search-input").on("focus input", function () {
// 		let r_idx = $(this).data("rule");
// 		let dropdown = field.$wrapper.find(`.pl-route-results-dropdown[data-rule="${r_idx}"]`);
// 		let input = $(this);

// 		render_dropdown_items(input.val(), dropdown, ($item) => {
// 			input.val($item.data("label"));
// 			let leg_row = frm.project_trip_rules.per_legs[r_idx];
// 			leg_row.leg = $item.data("id");
// 			leg_row.loading = $item.data("loading") || "";
// 			leg_row.off_loading = $item.data("offloading") || "";
// 			leg_row.trip_name = generate_single_leg_name(leg_row, frm);

// 			sync_project_trip_rules_to_doc(frm);
// 			render_project_pricing_ui(frm);
// 		});
// 	});

// 	field.$wrapper.find(".btn-toggle-tab").on("click", function (e) {
// 		e.preventDefault();
// 		frm._active_pricing_tab = $(this).data("tab");
// 		render_project_pricing_ui(frm);
// 	});

// 	field.$wrapper.find(".btn-sort-priority").on("click", function () {
// 		if (frm._active_pricing_tab === "round_trips") {
// 			(frm.project_trip_rules.round_trips || []).sort(
// 				(a, b) => (cint(a.priority) || 999) - (cint(b.priority) || 999)
// 			);
// 		} else {
// 			(frm.project_trip_rules.per_legs || []).sort(
// 				(a, b) => (cint(a.priority) || 999) - (cint(b.priority) || 999)
// 			);
// 		}
// 		sync_project_trip_rules_to_doc(frm);
// 		render_project_pricing_ui(frm);
// 		frappe.show_alert({ message: __("Pricing rules sorted by priority"), indicator: "green" });
// 	});

// 	field.$wrapper.find(".btn-import-pricing-excel").on("click", function () {
// 		open_pricing_excel_import_dialog(frm, frm._active_pricing_tab, routes, route_list);
// 	});

// 	field.$wrapper.find(".add-leg-to-rt-btn").on("click", function () {
// 		let r_idx = parseInt($(this).data("rule"));
// 		let hidden = field.$wrapper.find(`.rt-route-hidden-val[data-rule="${r_idx}"]`);
// 		let route_id = hidden.val();

// 		if (!route_id) {
// 			frappe.msgprint(__("Please search and select a Route Leg first."));
// 			return;
// 		}

// 		let rule = frm.project_trip_rules.round_trips[r_idx];
// 		rule.legs.push({
// 			leg: route_id,
// 			loading: hidden.data("loading") || "",
// 			off_loading: hidden.data("offloading") || "",
// 			container_type:
// 				field.$wrapper.find(`.select-rt-ctype-picker[data-rule="${r_idx}"]`).val() || "ALL",
// 			operation_type:
// 				field.$wrapper.find(`.select-rt-op-picker[data-rule="${r_idx}"]`).val() || "Full Container",
// 			activity:
// 				field.$wrapper.find(`.select-rt-act-picker[data-rule="${r_idx}"]`).val() || "Empty Collection",
// 		});

// 		rule.trip_name = generate_round_trip_name(rule.legs, frm);
// 		sync_project_trip_rules_to_doc(frm);
// 		render_project_pricing_ui(frm);
// 	});

// 	field.$wrapper.find("#ui-btn-add-rt").on("click", () => {
// 		frm.project_trip_rules.round_trips.push({
// 			trip_name: generate_round_trip_name([], frm),
// 			priority: frm.project_trip_rules.round_trips.length + 1,
// 			rate: 1000,
// 			uom: "TRIP",
// 			legs: [],
// 		});
// 		sync_project_trip_rules_to_doc(frm);
// 		render_project_pricing_ui(frm);
// 	});

// 	field.$wrapper.find(".delete-rt-btn").on("click", function () {
// 		let idx = parseInt($(this).data("rule"));
// 		frm.project_trip_rules.round_trips.splice(idx, 1);
// 		sync_project_trip_rules_to_doc(frm);
// 		render_project_pricing_ui(frm);
// 	});

// 	field.$wrapper.find(".remove-rt-leg-btn").on("click", function () {
// 		let r_idx = parseInt($(this).data("rule"));
// 		let l_idx = parseInt($(this).data("leg"));
// 		let rule = frm.project_trip_rules.round_trips[r_idx];

// 		rule.legs.splice(l_idx, 1);
// 		rule.trip_name = generate_round_trip_name(rule.legs, frm);
// 		sync_project_trip_rules_to_doc(frm);
// 		render_project_pricing_ui(frm);
// 	});

// 	field.$wrapper.find(".rt-name-input").on("change", function () {
// 		let idx = parseInt($(this).data("rule"));
// 		frm.project_trip_rules.round_trips[idx].trip_name = $(this).val();
// 		sync_project_trip_rules_to_doc(frm);
// 	});
// 	field.$wrapper.find(".rt-priority-input").on("change", function () {
// 		let idx = parseInt($(this).data("rule"));
// 		frm.project_trip_rules.round_trips[idx].priority = cint($(this).val()) || 1;
// 		sync_project_trip_rules_to_doc(frm);
// 	});
// 	field.$wrapper.find(".rt-rate-input").on("change", function () {
// 		let idx = parseInt($(this).data("rule"));
// 		frm.project_trip_rules.round_trips[idx].rate = flt($(this).val());
// 		sync_project_trip_rules_to_doc(frm);
// 	});
// 	field.$wrapper.find(".rt-uom-input").on("change", function () {
// 		let idx = parseInt($(this).data("rule"));
// 		frm.project_trip_rules.round_trips[idx].uom = $(this).val();
// 		sync_project_trip_rules_to_doc(frm);
// 	});

// 	// PER LEG LISTENERS
// 	field.$wrapper.find("#ui-btn-add-pl").on("click", () => {
// 		let default_leg = routes && routes.length > 0 ? routes[0] : null;
// 		let new_leg = {
// 			leg: default_leg ? default_leg.name : "",
// 			loading: default_leg ? default_leg.loading || "" : "",
// 			off_loading: default_leg ? default_leg.off_loading || "" : "",
// 			container_type: "ALL",
// 			operation_type: "Full Container",
// 			activity: "Empty Collection",
// 			priority: frm.project_trip_rules.per_legs.length + 1,
// 			rate: 500,
// 			uom: "Nos",
// 		};
// 		new_leg.trip_name = generate_single_leg_name(new_leg, frm);

// 		frm.project_trip_rules.per_legs.push(new_leg);
// 		sync_project_trip_rules_to_doc(frm);
// 		render_project_pricing_ui(frm);
// 	});

// 	field.$wrapper.find(".delete-pl-btn").on("click", function () {
// 		let idx = parseInt($(this).data("rule"));
// 		frm.project_trip_rules.per_legs.splice(idx, 1);
// 		sync_project_trip_rules_to_doc(frm);
// 		render_project_pricing_ui(frm);
// 	});

// 	field.$wrapper.find(".pl-ctype-select").on("change", function () {
// 		let idx = parseInt($(this).data("rule"));
// 		let leg_row = frm.project_trip_rules.per_legs[idx];
// 		leg_row.container_type = $(this).val();
// 		leg_row.trip_name = generate_single_leg_name(leg_row, frm);
// 		sync_project_trip_rules_to_doc(frm);
// 		render_project_pricing_ui(frm);
// 	});

// 	field.$wrapper.find(".pl-op-select").on("change", function () {
// 		let idx = parseInt($(this).data("rule"));
// 		let leg_row = frm.project_trip_rules.per_legs[idx];
// 		leg_row.operation_type = $(this).val();
// 		leg_row.trip_name = generate_single_leg_name(leg_row, frm);
// 		sync_project_trip_rules_to_doc(frm);
// 		render_project_pricing_ui(frm);
// 	});

// 	field.$wrapper.find(".pl-act-select").on("change", function () {
// 		let idx = parseInt($(this).data("rule"));
// 		frm.project_trip_rules.per_legs[idx].activity = $(this).val();
// 		sync_project_trip_rules_to_doc(frm);
// 	});

// 	field.$wrapper.find(".pl-name-input").on("change", function () {
// 		let idx = parseInt($(this).data("rule"));
// 		frm.project_trip_rules.per_legs[idx].trip_name = $(this).val();
// 		sync_project_trip_rules_to_doc(frm);
// 	});

// 	field.$wrapper.find(".pl-priority-input").on("change", function () {
// 		let idx = parseInt($(this).data("rule"));
// 		frm.project_trip_rules.per_legs[idx].priority = cint($(this).val()) || 1;
// 		sync_project_trip_rules_to_doc(frm);
// 	});

// 	field.$wrapper.find(".pl-rate-input").on("change", function () {
// 		let idx = parseInt($(this).data("rule"));
// 		frm.project_trip_rules.per_legs[idx].rate = flt($(this).val());
// 		sync_project_trip_rules_to_doc(frm);
// 	});

// 	field.$wrapper.find(".pl-uom-input").on("change", function () {
// 		let idx = parseInt($(this).data("rule"));
// 		frm.project_trip_rules.per_legs[idx].uom = $(this).val();
// 		sync_project_trip_rules_to_doc(frm);
// 	});
// }

// // ==========================================
// // EXCEL / CSV IMPORT MODAL & PARSER
// // ==========================================
// function open_pricing_excel_import_dialog(frm, active_tab, routes, route_list) {
// 	let parsed_rows = [];

// 	const d = new frappe.ui.Dialog({
// 		title: __("Import Trip Pricing Rules from Excel / CSV"),
// 		fields: [
// 			{
// 				label: __("Pricing Rule Category"),
// 				fieldname: "target_category",
// 				fieldtype: "Select",
// 				options: [
// 					{ label: __("Round Trip / Multi-Leg Combinations"), value: "round_trips" },
// 					{ label: __("Per Leg Fallback Rates"), value: "per_legs" },
// 				],
// 				default: active_tab === "per_legs" ? "per_legs" : "round_trips",
// 			},
// 			{
// 				label: __("Import Mode"),
// 				fieldname: "import_mode",
// 				fieldtype: "Select",
// 				options: [
// 					{ label: __("Append to existing rules"), value: "append" },
// 					{ label: __("Replace existing rules"), value: "replace" },
// 				],
// 				default: "append",
// 			},
// 			{
// 				fieldname: "template_actions_html",
// 				fieldtype: "HTML",
// 			},
// 			{
// 				fieldname: "file_upload_html",
// 				fieldtype: "HTML",
// 			},
// 			{
// 				fieldname: "preview_html",
// 				fieldtype: "HTML",
// 			},
// 		],
// 		primary_action_label: __("Import Rules"),
// 		primary_action: () => {
// 			if (!parsed_rows || !parsed_rows.length) {
// 				frappe.msgprint(__("Please upload a valid Excel or CSV file first."));
// 				return;
// 			}

// 			const values = d.get_values();
// 			const target = values.target_category;
// 			const is_replace = values.import_mode === "replace";

// 			if (is_replace) {
// 				frm.project_trip_rules[target] = [];
// 			}

// 			let added_count = 0;

// 			if (target === "round_trips") {
// 				// Multi-row Round Trip parser supporting Excel layouts with SR NO, Route Leg, Rate (SAR), etc.
// 				let current_rt = null;

// 				parsed_rows.forEach((row) => {
// 					let sr_no = (
// 						row["SR NO"] ||
// 						row["Sr No"] ||
// 						row["sr_no"] ||
// 						row["Priority"] ||
// 						""
// 					)
// 						.toString()
// 						.trim();
// 					let item_name = (
// 						row["Item / Service Name"] ||
// 						row["Trip Name"] ||
// 						row["trip_name"] ||
// 						""
// 					)
// 						.toString()
// 						.trim();
// 					let rate_raw =
// 						row["Rate (SAR)"] !== undefined && row["Rate (SAR)"] !== ""
// 							? row["Rate (SAR)"]
// 							: row["Rate"] !== undefined && row["Rate"] !== ""
// 							? row["Rate"]
// 							: "";
// 					let route_leg_raw = (row["Route Leg"] || row["Route"] || row["leg"] || "")
// 						.toString()
// 						.trim();

// 					if (!route_leg_raw && !item_name && !rate_raw) return;

// 					// New trip begins on non-empty SR NO, or explicit Item Name / Rate, or when starting
// 					let is_new_trip =
// 						sr_no !== "" || item_name !== "" || rate_raw !== "" || current_rt === null;

// 					// Container type normalization (e.g. '40 HC' -> '40HC')
// 					let raw_ctype = (row["Container Type"] || row["container_type"] || "ALL")
// 						.toString()
// 						.trim();
// 					let norm_ctype = raw_ctype.replace(/\s+/g, "").toUpperCase();
// 					if (!["20DC", "40DC", "20HC", "40HC", "ALL"].includes(norm_ctype)) {
// 						norm_ctype = raw_ctype || "ALL";
// 					}

// 					let op_type = (
// 						row["Operation Type"] ||
// 						row["operation_type"] ||
// 						"Full Container"
// 					)
// 						.toString()
// 						.trim();
// 					let activity = (
// 						row["Activity"] ||
// 						row["activity"] ||
// 						"Empty Collection"
// 					)
// 						.toString()
// 						.trim();
// 					let uom = (row["UOM"] || row["uom"] || "TRIP").toString().trim();

// 					// Resolve route
// 					let matched = route_list.find(
// 						(r) =>
// 							r.id.toLowerCase() === route_leg_raw.toLowerCase() ||
// 							r.label.toLowerCase() === route_leg_raw.toLowerCase() ||
// 							(r.loading &&
// 								r.off_loading &&
// 								`${r.loading}/${r.off_loading}`.toLowerCase() === route_leg_raw.toLowerCase())
// 					);

// 					let loading = "";
// 					let offloading = "";
// 					if (matched) {
// 						loading = matched.loading || "";
// 						offloading = matched.off_loading || "";
// 					} else if (route_leg_raw.includes("/")) {
// 						let parts = route_leg_raw.split("/");
// 						loading = parts[0].trim();
// 						offloading = parts[1].trim();
// 					}

// 					let leg_obj = {
// 						leg: matched ? matched.id : route_leg_raw,
// 						loading: loading,
// 						off_loading: offloading,
// 						container_type: norm_ctype,
// 						operation_type: op_type,
// 						activity: activity,
// 					};

// 					if (is_new_trip) {
// 						let priority_val =
// 							cint(sr_no) || frm.project_trip_rules.round_trips.length + 1;
// 						let rate_val = flt(rate_raw) || 0;

// 						current_rt = {
// 							trip_name: item_name,
// 							priority: priority_val,
// 							rate: rate_val,
// 							uom: uom || "TRIP",
// 							legs: [],
// 						};

// 						if (route_leg_raw) {
// 							current_rt.legs.push(leg_obj);
// 						}

// 						frm.project_trip_rules.round_trips.push(current_rt);
// 						added_count++;
// 					} else if (current_rt && route_leg_raw) {
// 						current_rt.legs.push(leg_obj);
// 					}
// 				});

// 				// Auto-generate fallback trip name if left empty
// 				frm.project_trip_rules.round_trips.forEach((rt) => {
// 					if (!rt.trip_name && rt.legs && rt.legs.length) {
// 						rt.trip_name = generate_round_trip_name(rt.legs, frm);
// 					}
// 				});
// 			} else {
// 				// Per Leg Rates parser
// 				parsed_rows.forEach((row) => {
// 					let raw_route = (row["Route Leg"] || row["Route"] || row["leg"] || "")
// 						.toString()
// 						.trim();
// 					if (!raw_route) return;

// 					let matched = route_list.find(
// 						(r) =>
// 							r.id.toLowerCase() === raw_route.toLowerCase() ||
// 							r.label.toLowerCase() === raw_route.toLowerCase() ||
// 							(r.loading &&
// 								r.off_loading &&
// 								`${r.loading}/${r.off_loading}`.toLowerCase() === raw_route.toLowerCase())
// 					);

// 					let loading = matched
// 						? matched.loading
// 						: raw_route.includes("/")
// 						? raw_route.split("/")[0].trim()
// 						: (row["Loading"] || "").trim();
// 					let offloading = matched
// 						? matched.off_loading
// 						: raw_route.includes("/")
// 						? raw_route.split("/")[1].trim()
// 						: (row["Off Loading"] || "").trim();

// 					let raw_ctype = (row["Container Type"] || row["container_type"] || "ALL")
// 						.toString()
// 						.trim();
// 					let norm_ctype = raw_ctype.replace(/\s+/g, "").toUpperCase();
// 					if (!["20DC", "40DC", "20HC", "40HC", "ALL"].includes(norm_ctype)) {
// 						norm_ctype = raw_ctype || "ALL";
// 					}

// 					let new_leg = {
// 						leg: matched ? matched.id : raw_route,
// 						loading: loading,
// 						off_loading: offloading,
// 						container_type: norm_ctype,
// 						operation_type: (
// 							row["Operation Type"] ||
// 							row["operation_type"] ||
// 							"Full Container"
// 						).trim(),
// 						activity: (row["Activity"] || row["activity"] || "Empty Collection").trim(),
// 						priority:
// 							cint(row["SR NO"] || row["Priority"] || row["priority"]) ||
// 							frm.project_trip_rules.per_legs.length + 1,
// 						rate: flt(row["Rate (SAR)"] || row["Rate"] || row["rate"] || 0),
// 						uom: (row["UOM"] || row["uom"] || "Nos").trim(),
// 					};

// 					new_leg.trip_name =
// 						(
// 							row["Item / Service Name"] ||
// 							row["Trip Name"] ||
// 							row["Item Name"] ||
// 							""
// 						).trim() || generate_single_leg_name(new_leg, frm);

// 					frm.project_trip_rules.per_legs.push(new_leg);
// 					added_count++;
// 				});
// 			}

// 			sync_project_trip_rules_to_doc(frm);
// 			render_project_pricing_ui(frm);
// 			d.hide();

// 			frappe.show_alert({
// 				message: __("Successfully imported {0} pricing rule(s).", [added_count]),
// 				indicator: "green",
// 			});
// 		},
// 	});

// 	function update_template_links() {
// 		let cat = d.get_value("target_category");

// 		let html = `
// 			<div class="mb-3 p-2 rounded" style="background:#f8fafc; border:1px solid #e2e8f0;">
// 				<div class="d-flex justify-content-between align-items-center">
// 					<div>
// 						<span class="font-weight-bold small text-dark"><i class="fa fa-download mr-1"></i> Download Sample Template</span>
// 						<div class="text-muted" style="font-size:11px;">Formatted with standard columns (SR NO, Route Leg, Container Type, etc.)</div>
// 					</div>
// 					<div>
// 						<button type="button" class="btn btn-xs btn-default font-weight-bold btn-dl-template-csv mr-1">
// 							<i class="fa fa-file-text-o mr-1"></i> CSV Template
// 						</button>
// 						<button type="button" class="btn btn-xs btn-default font-weight-bold btn-dl-template-xlsx">
// 							<i class="fa fa-file-excel-o mr-1 text-success"></i> Excel Template
// 						</button>
// 					</div>
// 				</div>
// 			</div>
// 		`;
// 		d.get_field("template_actions_html").$wrapper.html(html);

// 		d.get_field("template_actions_html")
// 			.$wrapper.find(".btn-dl-template-csv")
// 			.on("click", () => {
// 				download_pricing_template(cat, "csv", route_list);
// 			});
// 		d.get_field("template_actions_html")
// 			.$wrapper.find(".btn-dl-template-xlsx")
// 			.on("click", () => {
// 				download_pricing_template(cat, "xlsx", route_list);
// 			});
// 	}

// 	function render_file_input() {
// 		let html = `
// 			<div class="form-group mb-2">
// 				<label class="control-label small font-weight-bold mb-1">Select Excel or CSV File (.xlsx, .xls, .csv)</label>
// 				<input type="file" id="pricing-import-file-elem" class="form-control" accept=".xlsx, .xls, .csv" style="padding:4px 6px; font-size:12px; height:auto;" />
// 			</div>
// 		`;
// 		d.get_field("file_upload_html").$wrapper.html(html);

// 		d.get_field("file_upload_html")
// 			.$wrapper.find("#pricing-import-file-elem")
// 			.on("change", function (e) {
// 				let file = e.target.files && e.target.files[0];
// 				if (!file) return;

// 				read_pricing_file(file, (err, rows) => {
// 					if (err) {
// 						frappe.msgprint({
// 							title: __("Import Error"),
// 							indicator: "red",
// 							message: err.message,
// 						});
// 						return;
// 					}
// 					parsed_rows = rows || [];
// 					render_preview(parsed_rows);
// 				});
// 			});
// 	}

// 	function render_preview(rows) {
// 		let $preview = d.get_field("preview_html").$wrapper;
// 		if (!rows || !rows.length) {
// 			$preview.html("");
// 			return;
// 		}

// 		let headers = Object.keys(rows[0]).slice(0, 8);
// 		let sample_rows = rows.slice(0, 8);

// 		let html = `
// 			<div class="mt-2">
// 				<span class="font-weight-bold small text-muted text-uppercase">Found ${rows.length} rows (Previewing first ${sample_rows.length}):</span>
// 				<div style="max-height:180px; overflow-y:auto; border:1px solid #cbd5e1; border-radius:4px; margin-top:4px;">
// 					<table class="table table-bordered table-sm mb-0" style="font-size:11px;">
// 						<thead class="bg-light">
// 							<tr>${headers.map((h) => `<th style="padding:4px;">${h}</th>`).join("")}</tr>
// 						</thead>
// 						<tbody>
// 							${sample_rows
// 								.map(
// 									(r) => `
// 								<tr>${headers.map((h) => `<td style="padding:4px;">${frappe.utils.escape_html(r[h] !== undefined ? String(r[h]) : "")}</td>`).join("")}</tr>
// 							`
// 								)
// 								.join("")}
// 						</tbody>
// 					</table>
// 				</div>
// 			</div>
// 		`;
// 		$preview.html(html);
// 	}

// 	d.fields_dict.target_category.$input.on("change", () => {
// 		update_template_links();
// 	});

// 	d.show();
// 	update_template_links();
// 	render_file_input();
// }

// function download_pricing_template(category, format, route_list) {
// 	let data = [];

// 	if (category === "round_trips") {
// 		// Multi-row template matching your exact spreadsheet structure
// 		data = [
// 			{
// 				"SR NO": 1,
// 				"Route Leg": "ABSA TML DMM/AL-HAJRI TML JUB",
// 				"Container Type": "40 HC",
// 				"Operation Type": "Empty Container",
// 				"Activity": "Empty Collection",
// 				"Item / Service Name": "DMM-JUB-DMM 1 X 40FT",
// 				"Rate (SAR)": 796,
// 				"UOM": "TRIP",
// 			},
// 			{
// 				"SR NO": "",
// 				"Route Leg": "AL-HAJRI TML JUB/PLF JUB",
// 				"Container Type": "40 HC",
// 				"Operation Type": "Empty Container",
// 				"Activity": "Empty Delivery",
// 				"Item / Service Name": "",
// 				"Rate (SAR)": "",
// 				"UOM": "TRIP",
// 			},
// 			{
// 				"SR NO": "",
// 				"Route Leg": "PLF JUB/AL-HAJRI TML JUB",
// 				"Container Type": "40 HC",
// 				"Operation Type": "Full Container",
// 				"Activity": "Full Receive",
// 				"Item / Service Name": "",
// 				"Rate (SAR)": "",
// 				"UOM": "TRIP",
// 			},
// 			{
// 				"SR NO": "",
// 				"Route Leg": "AL-HAJRI TML JUB/AL-HAJRI TML DMM",
// 				"Container Type": "40 HC",
// 				"Operation Type": "Full Container",
// 				"Activity": "Full Delivery",
// 				"Item / Service Name": "",
// 				"Rate (SAR)": "",
// 				"UOM": "TRIP",
// 			},
// 			{
// 				"SR NO": "",
// 				"Route Leg": "AL-HAJRI TML DMM/KING ABDULAZIZ PORT DMM",
// 				"Container Type": "40 HC",
// 				"Operation Type": "Full Container",
// 				"Activity": "Port Shuttling",
// 				"Item / Service Name": "",
// 				"Rate (SAR)": "",
// 				"UOM": "TRIP",
// 			},
// 		];
// 	} else {
// 		let sample_route = route_list && route_list.length > 0 ? route_list[0].label : "DMM/JUB";
// 		data = [
// 			{
// 				"SR NO": 1,
// 				"Route Leg": sample_route,
// 				"Container Type": "40 HC",
// 				"Operation Type": "Full Container",
// 				"Activity": "Empty Collection",
// 				"Item / Service Name": "",
// 				"Rate (SAR)": 500,
// 				"UOM": "Nos",
// 			},
// 		];
// 	}

// 	let filename = `${category}_pricing_template`;

// 	if (format === "xlsx" && window.XLSX) {
// 		let ws = XLSX.utils.json_to_sheet(data);
// 		let wb = XLSX.utils.book_new();
// 		XLSX.utils.book_append_sheet(wb, ws, "Pricing_Rules");
// 		XLSX.writeFile(wb, `${filename}.xlsx`);
// 	} else {
// 		let headers = Object.keys(data[0]);
// 		let csv_lines = [headers.join(",")];

// 		data.forEach((row) => {
// 			let line = headers
// 				.map((h) => `"${(row[h] !== undefined ? row[h] : "").toString().replace(/"/g, '""')}"`)
// 				.join(",");
// 			csv_lines.push(line);
// 		});

// 		let blob = new Blob([csv_lines.join("\n")], { type: "text/csv;charset=utf-8;" });
// 		let link = document.createElement("a");
// 		link.href = URL.createObjectURL(blob);
// 		link.download = `${filename}.csv`;
// 		document.body.appendChild(link);
// 		link.click();
// 		document.body.removeChild(link);
// 	}
// }

// function read_pricing_file(file, callback) {
// 	let is_excel = file.name.endsWith(".xlsx") || file.name.endsWith(".xls");
// 	let reader = new FileReader();

// 	if (is_excel) {
// 		reader.onload = function (e) {
// 			let data = new Uint8Array(e.target.result);

// 			function process_sheet() {
// 				try {
// 					let workbook = XLSX.read(data, { type: "array" });
// 					let first_sheet = workbook.SheetNames[0];
// 					let rows = XLSX.utils.sheet_to_json(workbook.Sheets[first_sheet], { defval: "" });
// 					callback(null, rows);
// 				} catch (err) {
// 					callback(err);
// 				}
// 			}

// 			if (window.XLSX) {
// 				process_sheet();
// 			} else if (frappe.require) {
// 				frappe.require("/assets/frappe/js/lib/xlsx.full.min.js", () => {
// 					if (window.XLSX) {
// 						process_sheet();
// 					} else {
// 						callback(new Error(__("SheetJS library not available. Please upload as CSV.")));
// 					}
// 				});
// 			} else {
// 				callback(new Error(__("Excel parser unavailable. Please upload as CSV.")));
// 			}
// 		};
// 		reader.readAsArrayBuffer(file);
// 	} else {
// 		reader.onload = function (e) {
// 			try {
// 				let text = e.target.result;
// 				let rows = parse_csv_content(text);
// 				callback(null, rows);
// 			} catch (err) {
// 				callback(err);
// 			}
// 		};
// 		reader.readAsText(file);
// 	}
// }

// function parse_csv_content(text) {
// 	let lines = text.split(/\r\n|\n/).filter((l) => l.trim().length > 0);
// 	if (!lines.length) return [];

// 	function parse_line(line) {
// 		let entries = [];
// 		let inside_quote = false;
// 		let entry = "";
// 		for (let i = 0; i < line.length; i++) {
// 			let c = line[i];
// 			if (c === '"') {
// 				if (inside_quote && line[i + 1] === '"') {
// 					entry += '"';
// 					i++;
// 				} else {
// 					inside_quote = !inside_quote;
// 				}
// 			} else if (c === "," && !inside_quote) {
// 				entries.push(entry.trim());
// 				entry = "";
// 			} else {
// 				entry += c;
// 			}
// 		}
// 		entries.push(entry.trim());
// 		return entries;
// 	}

// 	let headers = parse_line(lines[0]).map((h) => h.replace(/^["']|["']$/g, "").trim());
// 	let result = [];
// 	for (let i = 1; i < lines.length; i++) {
// 		let vals = parse_line(lines[i]);
// 		if (vals.length === 1 && !vals[0]) continue;
// 		let obj = {};
// 		headers.forEach((h, idx) => {
// 			let val = vals[idx] !== undefined ? vals[idx].replace(/^["']|["']$/g, "").trim() : "";
// 			obj[h] = val;
// 		});
// 		result.push(obj);
// 	}
// 	return result;
// }

// function setup_field_copy_buttons(frm) {
// 	const target_fields = [
// 		{ fieldname: "custom_mandatory_waybill_fields", label: __("Mandatory Waybill Fields") },
// 		{ fieldname: "custom_mandatory_sales_order_fields", label: __("Mandatory Sales Order Fields") },
// 		{ fieldname: "custom_hidden_waybill_fields", label: __("Hidden Waybill Fields") },
// 		{ fieldname: "custom_hidden_sales_order_fields", label: __("Hidden Sales Order Fields") },
// 	];

// 	target_fields.forEach((target) => {
// 		const field = frm.get_field(target.fieldname);
// 		if (!field || !field.$wrapper) return;

// 		field.$wrapper.find(".btn-copy-from-project").remove();

// 		const $btn =$(`
// 			<div class="mt-2 btn-copy-from-project">
// 				<button type="button" class="btn btn-xs btn-default text-muted">
// 					<i class="fa fa-copy mr-1"></i> ${__("Copy from Project")}
// 				</button>
// 			</div>
// 		`);

// 		$btn.find("button").on("click", () => {
// 			prompt_copy_field_values(frm, target.fieldname, target.label);
// 		});

// 		field.$wrapper.append($btn);
// 	});
// }

// function prompt_copy_field_values(frm, fieldname, field_label) {
// 	const d = new frappe.ui.Dialog({
// 		title: __("Copy {0}", [field_label]),
// 		fields: [
// 			{
// 				label: __("Source Project"),
// 				fieldname: "source_project",
// 				fieldtype: "Link",
// 				options: "Project",
// 				reqd: 1,
// 				get_query: () => ({
// 					filters: { name: ["!=", frm.doc.name || ""] },
// 				}),
// 			},
// 			{
// 				label: __("Replace Existing Values"),
// 				fieldname: "overwrite",
// 				fieldtype: "Check",
// 				default: 0,
// 				description: __("Check to clear existing selections before copying."),
// 			},
// 		],
// 		primary_action_label: __("Copy"),
// 		primary_action: async (values) => {
// 			d.hide();
// 			frappe.dom.freeze(__("Copying fields..."));

// 			try {
// 				const source_doc = await frappe.db.get_doc("Project", values.source_project);
// 				const source_rows = source_doc[fieldname] || [];

// 				if (!source_rows.length) {
// 					frappe.msgprint(__("Source project has no data for {0}.", [field_label]));
// 					return;
// 				}

// 				if (values.overwrite) {
// 					frm.clear_table(fieldname);
// 				}

// 				const current_values = new Set((frm.doc[fieldname] || []).map((r) => r.field));

// 				let added_count = 0;
// 				source_rows.forEach((row) => {
// 					if (row.field && !current_values.has(row.field)) {
// 						const child = frm.add_child(fieldname);
// 						child.field = row.field;
// 						current_values.add(row.field);
// 						added_count++;
// 					}
// 				});

// 				frm.refresh_field(fieldname);

// 				frappe.show_alert({
// 					message: __("Added {0} items to {1}.", [added_count, field_label]),
// 					indicator: "green",
// 				});
// 			} catch (err) {
// 				frappe.msgprint({
// 					title: __("Error"),
// 					message: err.message || __("Failed to fetch source project."),
// 					indicator: "red",
// 				});
// 			} finally {
// 				frappe.dom.unfreeze();
// 			}
// 		},
// 	});

// 	d.show();
// }

frappe.ui.form.on("Project", {
	onload(frm) {
		setup_project_route_queries(frm);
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
			__("View")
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
				__("Create")
			);
		}

		render_operations_route_details(frm);
		init_project_trip_state(frm);
		render_project_pricing_ui(frm);
		setup_field_copy_buttons(frm);
	},

	before_save(frm) {
		if (frm.project_trip_rules) {
			frm.set_value("custom_trip_pricing_rules", JSON.stringify(frm.project_trip_rules));
		}
	},
});

frappe.ui.form.on("Fleet Route", {
	transport_route(frm, cdt, cdn) {
		validate_unique_project_transport_route(frm, cdt, cdn);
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
});

function setup_project_route_queries(frm) {
	frm.set_query("transport_route", "custom_fleeto_project_routes", () => ({
		query: "fleeto.api.project_route.global_transport_route_query",
		filters: {
			project: frm.doc.name || "",
		},
	}));
}

function validate_unique_project_transport_route(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	const transport_route = (row.transport_route || "").trim();
	if (!transport_route) {
		return;
	}

	const duplicates = (frm.doc.custom_fleeto_project_routes || []).filter(
		(item) => (item.transport_route || "").trim() === transport_route && item.name !== row.name
	);
	if (duplicates.length) {
		frappe.msgprint(__("This route is already configured on this project."));
		frappe.model.set_value(cdt, cdn, "transport_route", "");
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

	const op_options = ["Full Container", "Empty Container"]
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

			let op_opts = ["Full Container", "Empty Container"]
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