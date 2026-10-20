// frappe.ui.form.on('Sales Invoice', {
// 	setup(frm) {
// 		frm.set_query('project', function(doc) {
// 			return {
// 				filters: {
// 					customer: doc.customer || ' '
// 				}
// 			};
// 		});
// 	},

// 	customer(frm) {
// 		if (frm.doc.project) {
// 			frm.set_value('project', '');
// 			frm.trip_rules_data = { round_trips: [], per_legs: [] };
// 			frm.set_value('custom_trip_rules_json', '');
// 			render_sales_invoice_pricing_ui(frm);
// 			render_waybill_details_html(frm);
// 		}
// 	},

// 	project(frm) {
// 		if (frm.doc.project) {
// 			pull_project_records(frm);
// 		} else {
// 			frm.trip_rules_data = { round_trips: [], per_legs: [] };
// 			frm.set_value('custom_trip_rules_json', '');
// 			render_sales_invoice_pricing_ui(frm);
// 			render_waybill_details_html(frm);
// 		}
// 	},

// 	refresh(frm) {
// 		init_trip_state_from_invoice(frm);
// 		render_sales_invoice_pricing_ui(frm);
// 		render_waybill_details_html(frm);

// 		if (frm.doc.docstatus === 0) {
// 			frm.add_custom_button(__('Pull Record'), () => {
// 				pull_project_records(frm);
// 			}, __('Project Rates'));

// 			frm.add_custom_button(__('Project Waybill'), () => {
// 				if (!frm.doc.customer || !frm.doc.project) {
// 					frappe.msgprint(__('Please select Customer and Project first.'));
// 					return;
// 				}

// 				let has_rt = frm.trip_rules_data && frm.trip_rules_data.round_trips && frm.trip_rules_data.round_trips.length;
// 				let has_pl = frm.trip_rules_data && frm.trip_rules_data.per_legs && frm.trip_rules_data.per_legs.length;

// 				if (!has_rt && !has_pl) {
// 					frappe.msgprint(__('No Round Trip or Per Leg rules available. Please pull or configure rules first.'));
// 					return;
// 				}

// 				show_waybill_selector_dialog(frm);
// 			}, __('Get Items From'));
// 		}
// 	},

// 	before_save(frm) {
// 		if (frm.trip_rules_data) {
// 			frm.set_value('custom_trip_rules_json', JSON.stringify(frm.trip_rules_data));
// 		}
// 	}
// });

// // Watch child table changes to re-render waybill HTML breakdown dynamically
// frappe.ui.form.on('Sales Invoice Item', {
// 	custom_waybills(frm) {
// 		render_waybill_details_html(frm);
// 	},
// 	items_remove(frm) {
// 		render_waybill_details_html(frm);
// 	}
// });

// function init_trip_state_from_invoice(frm) {
// 	let saved = frm.doc.custom_trip_rules_json;
// 	if (saved) {
// 		try {
// 			frm.trip_rules_data = typeof saved === 'string' ? JSON.parse(saved) : saved;
// 		} catch (e) {
// 			frm.trip_rules_data = { round_trips: [], per_legs: [] };
// 		}
// 	} else {
// 		frm.trip_rules_data = { round_trips: [], per_legs: [] };
// 	}

// 	normalize_rules_structure(frm.trip_rules_data);
// }

// function normalize_rules_structure(rules) {
// 	if (!rules || typeof rules !== 'object') {
// 		rules = { round_trips: [], per_legs: [] };
// 	}
// 	if (!Array.isArray(rules.round_trips)) {
// 		rules.round_trips = [];
// 	}
// 	if (!Array.isArray(rules.per_legs)) {
// 		rules.per_legs = [];
// 	}

// 	rules.round_trips.forEach((r, idx) => {
// 		if (r.priority === undefined || r.priority === null || isNaN(parseInt(r.priority))) {
// 			r.priority = idx + 1;
// 		} else {
// 			r.priority = parseInt(r.priority);
// 		}
// 	});

// 	rules.per_legs.forEach((r, idx) => {
// 		if (r.priority === undefined || r.priority === null || isNaN(parseInt(r.priority))) {
// 			r.priority = idx + 1;
// 		} else {
// 			r.priority = parseInt(r.priority);
// 		}
// 	});

// 	return rules;
// }

// function sync_trip_rules_to_field(frm) {
// 	frm.set_value('custom_trip_rules_json', JSON.stringify(frm.trip_rules_data));
// }

// function get_random_id() {
// 	return Math.floor(1000 + Math.random() * 9000);
// }

// function clean_token(val, fallback = '') {
// 	let str = (val || fallback).toString().trim();
// 	return str.replace(/\s+/g, '_');
// }

// function generate_single_leg_name(leg_obj, frm) {
// 	let rand = get_random_id();
// 	let p = clean_token(frm.doc.project_name || frm.doc.project, 'PROJECT');

// 	let loading = clean_token(leg_obj.loading);
// 	let offloading = clean_token(leg_obj.off_loading || leg_obj.offloading);
// 	let route_str = (loading && offloading) ? `${loading}-${offloading}` : clean_token(leg_obj.leg, 'Leg');

// 	let op = clean_token(leg_obj.operation_type, 'Full_Container');
// 	let ctype = clean_token(leg_obj.container_type, 'ALL');

// 	return `${route_str}-${op}-${ctype}-${p}-${rand}`;
// }

// function generate_round_trip_name(legs, frm) {
// 	let rand = get_random_id();
// 	let p = clean_token(frm.doc.project_name || frm.doc.project, 'PROJECT');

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

// 	let route_str = locations.length ? locations.join('-') : 'Round_Trip';
// 	let op = clean_token(legs[0].operation_type, 'Full_Container');
// 	let ctype = clean_token(legs[0].container_type, 'ALL');

// 	return `${route_str}-${op}-${ctype}-Round_Trip-${p}-${rand}`;
// }

// async function get_routes_for_project(project) {
// 	if (!project) return [];
// 	return new Promise(resolve => {
// 		frappe.call({
// 			method: 'fleeto.api.sales_invoice.get_project_routes',
// 			args: { project: project },
// 			callback: (r) => resolve(r.message || []),
// 			error: (err) => {
// 				console.error('Failed to load routes:', err);
// 				resolve([]);
// 			}
// 		});
// 	});
// }

// function pull_project_records(frm) {
// 	if (!frm.doc.project) {
// 		frappe.msgprint(__('Please select a Project first.'));
// 		return;
// 	}

// 	frappe.call({
// 		method: 'fleeto.api.sales_invoice.get_project_trip_rules',
// 		args: { project: frm.doc.project },
// 		freeze: true,
// 		freeze_message: __('Pulling configured combinations from Project...'),
// 		callback: function(r) {
// 			let rules = r.message || { round_trips: [], per_legs: [] };

// 			if (typeof rules === 'string') {
// 				try {
// 					rules = JSON.parse(rules);
// 				} catch (e) {
// 					rules = { round_trips: [], per_legs: [] };
// 				}
// 			}

// 			rules = normalize_rules_structure(rules);

// 			frm.trip_rules_data = rules;
// 			frm.set_value('custom_trip_rules_json', JSON.stringify(rules));
// 			render_sales_invoice_pricing_ui(frm);

// 			let rt_count = rules.round_trips.length;
// 			let pl_count = rules.per_legs.length;

// 			frappe.show_alert({
// 				message: __('Pulled {0} Round Trips & {1} Per Leg combinations from Project.', [rt_count, pl_count]),
// 				indicator: 'green'
// 			});
// 		}
// 	});
// }

// async function render_sales_invoice_pricing_ui(frm) {
// 	let field = frm.get_field('custom_trip_config_html') || frm.fields_dict.custom_trip_config_html;
// 	if (!field || !field.$wrapper) return;

// 	if (!frm.doc.project && !frm.doc.customer) {
// 		field.$wrapper.html(`
// 			<div class="alert alert-warning mb-0 text-center font-weight-bold" style="border:1px solid #ffeeba; background-color:#fff3cd; color:#856404; border-radius:8px;">
// 				<i class="fa fa-info-circle mr-1"></i> Please select a <strong>Project</strong> / <strong>Customer</strong> above to view and configure transport rates.
// 			</div>
// 		`);
// 		return;
// 	}

// 	if (!frm.trip_rules_data) {
// 		init_trip_state_from_invoice(frm);
// 	}

// 	frm._active_si_pricing_tab = frm._active_si_pricing_tab || 'round_trips';
// 	frm._pricing_si_rt_search = frm._pricing_si_rt_search || '';
// 	frm._pricing_si_pl_search = frm._pricing_si_pl_search || '';

// 	if (!frm.doc.project_name && frm.doc.project) {
// 		await new Promise(resolve => {
// 			frappe.db.get_value('Project', frm.doc.project, 'project_name', (r) => {
// 				if (r && r.project_name) {
// 					frm.doc.project_name = r.project_name;
// 				}
// 				resolve();
// 			});
// 		});
// 	}

// 	let routes = await get_routes_for_project(frm.doc.project || frm.doc.customer);

// 	const route_list = routes.map(r => ({
// 		id: r.name,
// 		label: r.route_name || r.name,
// 		loading: r.loading || '',
// 		off_loading: r.off_loading || ''
// 	}));

// 	const op_options = ['Full Container', 'Empty Container'].map(o => `<option value="${o}">${o}</option>`).join('');
// 	const act_options = [
// 		'Empty Collection', 'Empty Delivery', 'Full Receive', 'Full Collection',
// 		'Full Delivery', 'Port Shuttling', 'Pull Out', 'Damage Collection',
// 		'Damage Delivery', 'Damage Return', 'Damage Repair', 'Live Loading'
// 	].map(a => `<option value="${a}">${a}</option>`).join('');
// 	const ctype_options = ['ALL', '20DC', '40DC', '20HC', '40HC'].map(c => `<option value="${c}">${c === 'ALL' ? 'All Types' : c}</option>`).join('');

// 	// 1. ROUND TRIP CARDS
// 	let round_trip_cards = (frm.trip_rules_data.round_trips || []).map((rule, r_idx) => {
// 		const searchable_text = [
// 			rule.trip_name || '',
// 			String(rule.priority || ''),
// 			String(rule.rate || ''),
// 			rule.uom || '',
// 			...(rule.legs || []).flatMap(l => [
// 				l.leg || '',
// 				l.container_type || '',
// 				l.operation_type || '',
// 				l.activity || '',
// 				l.loading || '',
// 				l.off_loading || ''
// 			])
// 		].join(' ').toLowerCase();

// 		let leg_chips = (rule.legs || []).map((l, l_idx) => {
// 			return `
// 				<div class="d-inline-flex align-items-center m-1 px-2.5 py-1.5 rounded" style="background:#ffffff; border:1px solid #94a3b8; box-shadow:0 1px 2px rgba(0,0,0,0.06);">
// 					<div style="font-size:12px; font-weight:600; display:flex; align-items:center; gap:5px;">
// 						<span style="background-color:#007fff; color:#ffffff; padding:2px 8px; border-radius:4px;">${frappe.utils.escape_html(l.leg)}</span>
// 						<span style="background-color:#fef3c7; color:#854d0e; border:1px solid #facc15; padding:2px 6px; border-radius:4px;">${frappe.utils.escape_html(l.container_type || 'ALL')}</span>
// 						<span style="background-color:#f1f5f9; color:#1e293b; border:1px solid #cbd5e1; padding:2px 6px; border-radius:4px;">${frappe.utils.escape_html(l.operation_type || 'Full Container')}</span>
// 						<span style="background-color:#e0f2fe; color:#0369a1; border:1px solid #7dd3fc; padding:2px 6px; border-radius:4px;">${frappe.utils.escape_html(l.activity || 'Activity')}</span>
// 					</div>
// 					<a href="javascript:void(0)" class="remove-rt-leg-btn text-danger font-weight-bold ml-2" data-rule="${r_idx}" data-leg="${l_idx}" style="font-size:16px; line-height:1; text-decoration:none;">&times;</a>
// 				</div>
// 			`;
// 		}).join('<span class="mx-2 font-weight-bold" style="color:#64748b; font-size:14px;">&rarr;</span>');

// 		return `
// 			<div class="trip-card draggable-rt-card mb-3 p-3 rounded" draggable="true" data-rule="${r_idx}" data-search-text="${frappe.utils.escape_html(searchable_text)}" style="background:#ffffff; border:1px solid #cbd5e1; box-shadow:0 2px 4px rgba(0,0,0,0.08); transition:transform 0.15s ease;">
// 				<div class="d-flex justify-content-between align-items-center mb-2 pb-2" style="border-bottom:1px solid #e2e8f0;">
// 					<div class="d-flex align-items-center" style="gap:8px;">
// 						<span class="rt-drag-handle" title="Drag to reorder priority" style="cursor:grab; color:#94a3b8; padding:3px 6px; font-size:14px;">
// 							<i class="fa fa-arrows"></i>
// 						</span>
// 						<span class="badge" style="font-size:12px; font-weight:700; background-color:#e6f2ff; color:#007fff; border:1px solid #b3d9ff; padding:5px 10px; border-radius:6px;">
// 							Round Trip #${r_idx + 1}
// 						</span>
// 						<span class="badge" style="font-size:11px; font-weight:600; background-color:#f8fafc; color:#475569; border:1px solid #cbd5e1; padding:4px 8px; border-radius:6px;">
// 							Priority: ${rule.priority !== undefined ? rule.priority : (r_idx + 1)}
// 						</span>
// 					</div>
// 					<div class="d-flex align-items-center" style="gap:6px;">
// 						<button type="button" class="btn btn-xs btn-outline-secondary font-weight-bold move-priority-btn" data-type="round_trips" data-rule="${r_idx}" data-dir="up" title="Increase Priority (Up)">
// 							<i class="fa fa-arrow-up"></i>
// 						</button>
// 						<button type="button" class="btn btn-xs btn-outline-secondary font-weight-bold move-priority-btn" data-type="round_trips" data-rule="${r_idx}" data-dir="down" title="Decrease Priority (Down)">
// 							<i class="fa fa-arrow-down"></i>
// 						</button>
// 						<button type="button" class="btn btn-xs btn-outline-danger font-weight-bold delete-rt-btn" data-rule="${r_idx}">
// 							<i class="fa fa-trash mr-1"></i> Delete
// 						</button>
// 					</div>
// 				</div>

// 				<div class="mb-3">
// 					<label class="font-weight-bold text-uppercase mb-1" style="font-size:11px; color:#475569; letter-spacing:0.5px;">Sequence Legs (${(rule.legs || []).length})</label>
// 					<div class="d-flex flex-wrap align-items-center p-2 mb-2 rounded" style="background:#f8fafc; border:1.5px dashed #94a3b8; min-height:48px;">
// 						${leg_chips || '<span class="text-secondary small font-italic">No route legs added to this sequence yet.</span>'}
// 					</div>

// 					<div class="form-row align-items-center p-2 rounded" style="background:#f1f5f9; border:1px solid #cbd5e1;">
// 						<div class="col-sm-3 position-relative">
// 							<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Route Leg (Search)</label>
// 							<input type="text"
// 								class="form-control form-control-sm rt-route-search-input"
// 								data-rule="${r_idx}"
// 								placeholder="Type route to search..."
// 								autocomplete="off"
// 								style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8; font-weight:500;" />
// 							<input type="hidden" class="rt-route-hidden-val" data-rule="${r_idx}" value="" />
// 							<div class="rt-route-results-dropdown shadow rounded"
// 								 data-rule="${r_idx}"
// 								 style="display:none; position:absolute; top:100%; left:5px; right:5px; z-index:1050; max-height:220px; overflow-y:auto; background:#ffffff; border:1px solid #cbd5e1;"></div>
// 						</div>
// 						<div class="col-sm-2">
// 							<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Container Type</label>
// 							<select class="form-control form-control-sm select-rt-ctype-picker" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8; font-weight:500;">${ctype_options}</select>
// 						</div>
// 						<div class="col-sm-3">
// 							<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Operation Type</label>
// 							<select class="form-control form-control-sm select-rt-op-picker" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8; font-weight:500;">${op_options}</select>
// 						</div>
// 						<div class="col-sm-2">
// 							<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Activity</label>
// 							<select class="form-control form-control-sm select-rt-act-picker" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8; font-weight:500;">${act_options}</select>
// 						</div>
// 						<div class="col-sm-2 text-right" style="margin-top:20px;">
// 							<button type="button" class="btn btn-sm btn-block font-weight-bold add-leg-to-rt-btn" data-rule="${r_idx}" style="background-color:#007fff; border-color:#007fff; color:#ffffff;">+ Add Leg</button>
// 						</div>
// 					</div>
// 				</div>

// 				<div class="row">
// 					<div class="col-sm-5">
// 						<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Item / Service Name</label>
// 						<input type="text" class="form-control form-control-sm rt-name-input font-weight-bold" data-rule="${r_idx}" value="${frappe.utils.escape_html(rule.trip_name || '')}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
// 					</div>
// 					<div class="col-sm-2">
// 						<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Priority</label>
// 						<input type="number" min="1" class="form-control form-control-sm rt-priority-input text-center font-weight-bold" data-rule="${r_idx}" value="${rule.priority !== undefined ? rule.priority : (r_idx + 1)}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
// 					</div>
// 					<div class="col-sm-3">
// 						<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Rate (SAR)</label>
// 						<input type="number" step="0.01" class="form-control form-control-sm rt-rate-input text-right font-weight-bold" data-rule="${r_idx}" value="${rule.rate || 0}" style="background:#ffffff; color:#15803d; border:1px solid #94a3b8; font-size:13px;" />
// 					</div>
// 					<div class="col-sm-2">
// 						<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">UOM</label>
// 						<input type="text" class="form-control form-control-sm rt-uom-input text-center font-weight-bold" data-rule="${r_idx}" value="${frappe.utils.escape_html(rule.uom || 'TRIP')}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
// 					</div>
// 				</div>
// 			</div>
// 		`;
// 	}).join('');

// 	// 2. PER LEG ROWS
// 	let per_leg_rows = (frm.trip_rules_data.per_legs || []).map((rule, r_idx) => {
// 		let current_route = route_list.find(r => r.id === rule.leg);
// 		let display_label = current_route ? current_route.label : (rule.leg || '');
// 		let curr_ctype = rule.container_type || 'ALL';
// 		let curr_op = rule.operation_type || 'Full Container';
// 		let curr_act = rule.activity || 'Empty Collection';

// 		const searchable_text = [
// 			display_label,
// 			rule.leg || '',
// 			rule.loading || '',
// 			rule.off_loading || '',
// 			rule.container_type || '',
// 			rule.operation_type || '',
// 			rule.activity || '',
// 			rule.trip_name || '',
// 			String(rule.priority || ''),
// 			String(rule.rate || ''),
// 			rule.uom || ''
// 		].join(' ').toLowerCase();

// 		let ctype_opts = ['ALL', '20DC', '40DC', '20HC', '40HC'].map(c => {
// 			let sel = curr_ctype === c ? 'selected' : '';
// 			let txt = c === 'ALL' ? 'All Types' : c;
// 			return `<option value="${c}" ${sel}>${txt}</option>`;
// 		}).join('');

// 		let op_opts = ['Full Container', 'Empty Container'].map(o => {
// 			let sel = curr_op === o ? 'selected' : '';
// 			return `<option value="${o}" ${sel}>${o}</option>`;
// 		}).join('');

// 		let act_opts = [
// 			'Empty Collection', 'Empty Delivery', 'Full Receive', 'Full Collection',
// 			'Full Delivery', 'Port Shuttling', 'Pull Out', 'Damage Collection',
// 			'Damage Delivery', 'Damage Return', 'Damage Repair', 'Live Loading'
// 		].map(a => {
// 			let sel = curr_act === a ? 'selected' : '';
// 			return `<option value="${a}" ${sel}>${a}</option>`;
// 		}).join('');

// 		return `
// 			<tr class="draggable-pl-row" draggable="true" data-rule="${r_idx}" data-search-text="${frappe.utils.escape_html(searchable_text)}" style="border-bottom:1px solid #e2e8f0; background:#ffffff; transition:transform 0.15s ease;">
// 				<td width="3%" class="text-center" style="vertical-align:middle; padding:8px 4px;">
// 					<span class="pl-drag-handle" title="Drag to reorder priority" style="cursor:grab; color:#94a3b8; font-size:13px;"><i class="fa fa-arrows"></i></span>
// 				</td>
// 				<td width="19%" style="vertical-align:middle; padding:8px; position:relative;">
// 					<input type="text" class="form-control form-control-sm pl-route-search-input font-weight-bold" data-rule="${r_idx}" placeholder="Search route..." autocomplete="off" value="${frappe.utils.escape_html(display_label)}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
// 					<div class="pl-route-results-dropdown shadow rounded" data-rule="${r_idx}" style="display:none; position:absolute; top:100%; left:8px; right:8px; z-index:1050; max-height:200px; overflow-y:auto; background:#ffffff; border:1px solid #cbd5e1;"></div>
// 				</td>
// 				<td width="10%" style="vertical-align:middle; padding:8px;">
// 					<select class="form-control form-control-sm pl-ctype-select" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;">${ctype_opts}</select>
// 				</td>
// 				<td width="12%" style="vertical-align:middle; padding:8px;">
// 					<select class="form-control form-control-sm pl-op-select" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;">${op_opts}</select>
// 				</td>
// 				<td width="12%" style="vertical-align:middle; padding:8px;">
// 					<select class="form-control form-control-sm pl-act-select" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;">${act_opts}</select>
// 				</td>
// 				<td style="vertical-align:middle; padding:8px;">
// 					<input type="text" class="form-control form-control-sm pl-name-input font-weight-bold" data-rule="${r_idx}" value="${frappe.utils.escape_html(rule.trip_name || '')}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
// 				</td>
// 				<td width="8%" style="vertical-align:middle; padding:8px;">
// 					<input type="number" min="1" class="form-control form-control-sm pl-priority-input text-center font-weight-bold" data-rule="${r_idx}" value="${rule.priority !== undefined ? rule.priority : (r_idx + 1)}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
// 				</td>
// 				<td width="10%" style="vertical-align:middle; padding:8px;">
// 					<input type="number" step="0.01" class="form-control form-control-sm pl-rate-input text-right font-weight-bold" data-rule="${r_idx}" value="${rule.rate || 0}" style="background:#ffffff; color:#15803d; border:1px solid #94a3b8; font-size:13px;" />
// 				</td>
// 				<td width="7%" style="vertical-align:middle; padding:8px;">
// 					<input type="text" class="form-control form-control-sm pl-uom-input text-center font-weight-bold" data-rule="${r_idx}" value="${frappe.utils.escape_html(rule.uom || 'Nos')}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
// 				</td>
// 				<td width="8%" class="text-center" style="vertical-align:middle; padding:8px;">
// 					<div class="d-flex align-items-center justify-content-center" style="gap:3px;">
// 						<button type="button" class="btn btn-xs btn-outline-secondary font-weight-bold move-priority-btn" data-type="per_legs" data-rule="${r_idx}" data-dir="up" title="Increase Priority"><i class="fa fa-arrow-up"></i></button>
// 						<button type="button" class="btn btn-xs btn-outline-secondary font-weight-bold move-priority-btn" data-type="per_legs" data-rule="${r_idx}" data-dir="down" title="Decrease Priority"><i class="fa fa-arrow-down"></i></button>
// 						<button type="button" class="btn btn-xs btn-outline-danger font-weight-bold delete-pl-btn" data-rule="${r_idx}"><i class="fa fa-trash"></i></button>
// 					</div>
// 				</td>
// 			</tr>
// 		`;
// 	}).join('');

// 	const is_rt = frm._active_si_pricing_tab === 'round_trips';
// 	let display_project_title = frm.doc.project_name ? `${frm.doc.project_name} (${frm.doc.project})` : frm.doc.project;

// 	let wrapper_html = `
// 		<div style="background-color:#007fff; border:1px solid #0066cc; border-radius:12px; padding:18px; color:#ffffff; margin-top:10px; box-shadow:0 4px 12px rgba(0,127,255,0.2);">
// 			<div class="d-flex justify-content-between align-items-center mb-3 pb-3 flex-wrap" style="border-bottom:1px solid rgba(255,255,255,0.25); gap:12px;">
// 				<div>
// 					<h6 class="mb-0 font-weight-bold" style="color:#ffffff; font-size:16px; display:flex; align-items:center; gap:8px;">
// 						<i class="fa fa-sliders" style="color:#ffffff;"></i> Transport Pricing Rules &bull; <span>${frappe.utils.escape_html(display_project_title || 'General')}</span>
// 					</h6>
// 					<small style="color:#e0f2fe; font-weight:500;">Reorder priorities, import CSV/Excel, or pull configured combination rules directly from Project.</small>
// 				</div>

// 				<div class="d-flex align-items-center flex-wrap" style="gap:8px;">
// 					<button type="button" class="btn btn-xs font-weight-bold" id="ui-btn-pull-record" style="background:#ffffff; color:#007fff; border:none; padding:6px 12px; border-radius:6px; box-shadow:0 2px 4px rgba(0,0,0,0.15);">
// 						<i class="fa fa-refresh mr-1"></i> Pull Record
// 					</button>
// 					<button type="button" class="btn btn-xs font-weight-bold btn-import-pricing-excel" style="background:#ffffff; color:#007fff; border:none; padding:6px 12px; border-radius:6px; box-shadow:0 2px 4px rgba(0,0,0,0.15);">
// 						<i class="fa fa-file-excel-o mr-1"></i> Import Excel / CSV
// 					</button>
// 					<button type="button" class="btn btn-xs font-weight-bold btn-sort-priority" style="background:rgba(255,255,255,0.2); color:#ffffff; border:1px solid rgba(255,255,255,0.3); padding:6px 12px; border-radius:6px;">
// 						<i class="fa fa-sort-numeric-asc mr-1"></i> Sort by Priority
// 					</button>
// 					<button type="button" class="btn btn-xs font-weight-bold btn-reindex-priority" style="background:rgba(255,255,255,0.2); color:#ffffff; border:1px solid rgba(255,255,255,0.3); padding:6px 12px; border-radius:6px;" title="Renumber priorities sequentially from 1 to N">
// 						<i class="fa fa-list-ol mr-1"></i> Re-index
// 					</button>
// 					<div class="d-inline-flex p-1 rounded" style="background:rgba(255,255,255,0.2); border:1px solid rgba(255,255,255,0.3);">
// 						<button type="button" class="btn btn-xs btn-toggle-tab" data-tab="round_trips"
// 							style="padding:6px 14px; font-weight:700; border-radius:6px; transition:all 0.15s ease; ${is_rt ? 'background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.15); border:none;' : 'background:transparent; color:#ffffff; border:none;'}">
// 							<i class="fa fa-refresh mr-1"></i> Round Trips <span class="badge ml-1" style="background:${is_rt ? '#007fff' : 'rgba(255,255,255,0.3)'}; color:#ffffff;">${(frm.trip_rules_data.round_trips || []).length}</span>
// 						</button>
// 						<button type="button" class="btn btn-xs btn-toggle-tab" data-tab="per_legs"
// 							style="padding:6px 14px; font-weight:700; border-radius:6px; transition:all 0.15s ease; ${!is_rt ? 'background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.15); border:none;' : 'background:transparent; color:#ffffff; border:none;'}">
// 							<i class="fa fa-arrows-h mr-1"></i> Per Leg Rates <span class="badge ml-1" style="background:${!is_rt ? '#007fff' : 'rgba(255,255,255,0.3)'}; color:#ffffff;">${(frm.trip_rules_data.per_legs || []).length}</span>
// 						</button>
// 					</div>
// 				</div>
// 			</div>

// 			<!-- TAB 1: ROUND TRIPS -->
// 			<div class="pricing-tab-pane" id="pane-round-trips" style="display: ${is_rt ? 'block' : 'none'};">
// 				<div class="d-flex justify-content-between align-items-center mb-3 flex-wrap" style="gap:10px;">
// 					<div class="d-flex align-items-center" style="gap:10px; flex-grow:1; max-width:450px;">
// 						<div class="input-group input-group-sm">
// 							<div class="input-group-prepend">
// 								<span class="input-group-text" style="background:#ffffff; color:#64748b; border:1px solid #cbd5e1;"><i class="fa fa-search"></i></span>
// 							</div>
// 							<input type="text" id="pricing-rt-filter-box" class="form-control form-control-sm" placeholder="Search round trips across routes, names, priority, rates..." value="${frappe.utils.escape_html(frm._pricing_si_rt_search)}" style="background:#ffffff; color:#0f172a; border:1px solid #cbd5e1;" />
// 							<div class="input-group-append">
// 								<button class="btn btn-sm btn-light btn-clear-rt-search" type="button" style="display:${frm._pricing_si_rt_search ? 'block' : 'none'};"><i class="fa fa-times"></i></button>
// 							</div>
// 						</div>
// 					</div>
// 					<div class="d-flex" style="gap:6px;">
// 						<button type="button" class="btn btn-sm font-weight-bold" id="ui-btn-add-rt" style="background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.12); border:none;">
// 							<i class="fa fa-plus mr-1"></i> Add Round Trip
// 						</button>
// 						<button type="button" class="btn btn-sm font-weight-bold btn-danger" id="ui-btn-delete-all-rt" style="box-shadow:0 2px 4px rgba(0,0,0,0.12); border:none;">
// 							<i class="fa fa-trash-o mr-1"></i> Delete All
// 						</button>
// 					</div>
// 				</div>
// 				<div id="rt-cards-container">
// 					${round_trip_cards || '<div class="small p-4 rounded text-center" style="background:rgba(255,255,255,0.15); border:1.5px dashed rgba(255,255,255,0.4); color:#ffffff; font-weight:500;">No Round Trip rules configured for this invoice.</div>'}
// 				</div>
// 				<div id="rt-no-search-results" class="small p-4 rounded text-center" style="display:none; background:rgba(255,255,255,0.15); border:1.5px dashed rgba(255,255,255,0.4); color:#ffffff; font-weight:500;">
// 					No Round Trip rules match the search criteria.
// 				</div>
// 			</div>

// 			<!-- TAB 2: PER LEG -->
// 			<div class="pricing-tab-pane" id="pane-per-legs" style="display: ${!is_rt ? 'block' : 'none'};">
// 				<div class="d-flex justify-content-between align-items-center mb-3 flex-wrap" style="gap:10px;">
// 					<div class="d-flex align-items-center" style="gap:10px; flex-grow:1; max-width:450px;">
// 						<div class="input-group input-group-sm">
// 							<div class="input-group-prepend">
// 								<span class="input-group-text" style="background:#ffffff; color:#64748b; border:1px solid #cbd5e1;"><i class="fa fa-search"></i></span>
// 							</div>
// 							<input type="text" id="pricing-pl-filter-box" class="form-control form-control-sm" placeholder="Search per-leg rules across routes, names, priority, rates..." value="${frappe.utils.escape_html(frm._pricing_si_pl_search)}" style="background:#ffffff; color:#0f172a; border:1px solid #cbd5e1;" />
// 							<div class="input-group-append">
// 								<button class="btn btn-sm btn-light btn-clear-pl-search" type="button" style="display:${frm._pricing_si_pl_search ? 'block' : 'none'};"><i class="fa fa-times"></i></button>
// 							</div>
// 						</div>
// 					</div>
// 					<div class="d-flex" style="gap:6px;">
// 						<button type="button" class="btn btn-sm font-weight-bold" id="ui-btn-add-pl" style="background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.12); border:none;">
// 							<i class="fa fa-plus mr-1"></i> Add Per Leg
// 						</button>
// 						<button type="button" class="btn btn-sm font-weight-bold btn-danger" id="ui-btn-delete-all-pl" style="box-shadow:0 2px 4px rgba(0,0,0,0.12); border:none;">
// 							<i class="fa fa-trash-o mr-1"></i> Delete All
// 						</button>
// 					</div>
// 				</div>
// 				${per_leg_rows ? `
// 					<div style="background:#ffffff; border:1px solid #cbd5e1; border-radius:8px; overflow:visible; box-shadow:0 2px 6px rgba(0,0,0,0.08);">
// 						<table class="table table-sm mb-0" style="color:#0f172a;">
// 							<thead style="background:#f1f5f9; color:#334155; font-size:11px; font-weight:700; text-transform:uppercase; border-bottom:1.5px solid #cbd5e1;">
// 								<tr>
// 									<th style="border-top:none; padding:10px 4px;"></th>
// 									<th style="border-top:none; padding:10px 8px;">Route Leg</th>
// 									<th style="border-top:none; padding:10px 8px;">Container Type</th>
// 									<th style="border-top:none; padding:10px 8px;">Operation</th>
// 									<th style="border-top:none; padding:10px 8px;">Activity</th>
// 									<th style="border-top:none; padding:10px 8px;">Item Name</th>
// 									<th class="text-center" style="border-top:none; padding:10px 8px;">Priority</th>
// 									<th class="text-right" style="border-top:none; padding:10px 8px;">Rate</th>
// 									<th class="text-center" style="border-top:none; padding:10px 8px;">UOM</th>
// 									<th class="text-center" style="border-top:none; padding:10px 8px;">Actions</th>
// 								</tr>
// 							</thead>
// 							<tbody id="pl-rows-container">${per_leg_rows}</tbody>
// 						</table>
// 					</div>
// 					<div id="pl-no-search-results" class="small p-4 rounded text-center mt-2" style="display:none; background:rgba(255,255,255,0.15); border:1.5px dashed rgba(255,255,255,0.4); color:#ffffff; font-weight:500;">
// 						No Per Leg rules match the search criteria.
// 					</div>
// 				` : '<div class="small p-4 rounded text-center" style="background:rgba(255,255,255,0.15); border:1.5px dashed rgba(255,255,255,0.4); color:#ffffff; font-weight:500;">No Per Leg rules configured for this invoice.</div>'}
// 			</div>
// 		</div>
// 	`;

// 	field.$wrapper.html(wrapper_html);

// 	setup_pricing_drag_and_drop(frm, field.$wrapper);

// 	// Filtering
// 	function apply_rt_client_filter(query) {
// 		let q = (query || '').toLowerCase().trim();
// 		let cards = field.$wrapper.find('.draggable-rt-card');
// 		let visible_count = 0;

// 		cards.each(function () {
// 			let card_text = $(this).attr('data-search-text') || '';
// 			let match = !q || card_text.includes(q);
// 			$(this).toggle(match);
// 			if (match) visible_count++;
// 		});

// 		field.$wrapper.find('.btn-clear-rt-search').toggle(Boolean(q));
// 		if (cards.length > 0) {
// 			field.$wrapper.find('#rt-no-search-results').toggle(visible_count === 0);
// 		}
// 	}

// 	function apply_pl_client_filter(query) {
// 		let q = (query || '').toLowerCase().trim();
// 		let rows = field.$wrapper.find('.draggable-pl-row');
// 		let visible_count = 0;

// 		rows.each(function () {
// 			let row_text = $(this).attr('data-search-text') || '';
// 			let match = !q || row_text.includes(q);
// 			$(this).toggle(match);
// 			if (match) visible_count++;
// 		});

// 		field.$wrapper.find('.btn-clear-pl-search').toggle(Boolean(q));
// 		if (rows.length > 0) {
// 			field.$wrapper.find('#pl-no-search-results').toggle(visible_count === 0);
// 		}
// 	}

// 	if (frm._pricing_si_rt_search) apply_rt_client_filter(frm._pricing_si_rt_search);
// 	if (frm._pricing_si_pl_search) apply_pl_client_filter(frm._pricing_si_pl_search);

// 	field.$wrapper.find('#pricing-rt-filter-box').on('input', function () {
// 		frm._pricing_si_rt_search = $(this).val();
// 		apply_rt_client_filter(frm._pricing_si_rt_search);
// 	});

// 	field.$wrapper.find('.btn-clear-rt-search').on('click', function () {
// 		frm._pricing_si_rt_search = '';
// 		field.$wrapper.find('#pricing-rt-filter-box').val('');
// 		apply_rt_client_filter('');
// 	});

// 	field.$wrapper.find('#pricing-pl-filter-box').on('input', function () {
// 		frm._pricing_si_pl_search = $(this).val();
// 		apply_pl_client_filter(frm._pricing_si_pl_search);
// 	});

// 	field.$wrapper.find('.btn-clear-pl-search').on('click', function () {
// 		frm._pricing_si_pl_search = '';
// 		field.$wrapper.find('#pricing-pl-filter-box').val('');
// 		apply_pl_client_filter('');
// 	});

// 	field.$wrapper.find('#ui-btn-pull-record').on('click', () => {
// 		pull_project_records(frm);
// 	});

// 	field.$wrapper.find('#ui-btn-delete-all-rt').on('click', function () {
// 		let count = (frm.trip_rules_data.round_trips || []).length;
// 		if (!count) {
// 			frappe.msgprint(__('No Round Trip rules to delete.'));
// 			return;
// 		}

// 		frappe.confirm(
// 			__('Are you sure you want to delete all <b>{0}</b> Round Trip pricing rule(s)?', [count]),
// 			() => {
// 				frm.trip_rules_data.round_trips = [];
// 				sync_trip_rules_to_field(frm);
// 				render_sales_invoice_pricing_ui(frm);
// 				frappe.show_alert({ message: __('All Round Trip rules deleted.'), indicator: 'orange' });
// 			}
// 		);
// 	});

// 	field.$wrapper.find('#ui-btn-delete-all-pl').on('click', function () {
// 		let count = (frm.trip_rules_data.per_legs || []).length;
// 		if (!count) {
// 			frappe.msgprint(__('No Per Leg rules to delete.'));
// 			return;
// 		}

// 		frappe.confirm(
// 			__('Are you sure you want to delete all <b>{0}</b> Per Leg pricing rule(s)?', [count]),
// 			() => {
// 				frm.trip_rules_data.per_legs = [];
// 				sync_trip_rules_to_field(frm);
// 				render_sales_invoice_pricing_ui(frm);
// 				frappe.show_alert({ message: __('All Per Leg rules deleted.'), indicator: 'orange' });
// 			}
// 		);
// 	});

// 	field.$wrapper.find('.btn-reindex-priority').on('click', function () {
// 		const target_key = frm._active_si_pricing_tab === 'round_trips' ? 'round_trips' : 'per_legs';
// 		const list = frm.trip_rules_data[target_key] || [];

// 		list.sort((a, b) => (cint(a.priority) || 999) - (cint(b.priority) || 999));
// 		list.forEach((item, idx) => {
// 			item.priority = idx + 1;
// 		});

// 		sync_trip_rules_to_field(frm);
// 		render_sales_invoice_pricing_ui(frm);
// 		frappe.show_alert({ message: __('Priorities re-indexed sequentially (1 to {0})', [list.length]), indicator: 'green' });
// 	});

// 	field.$wrapper.find('.move-priority-btn').on('click', function () {
// 		const type = $(this).data('type');
// 		const idx = parseInt($(this).data('rule'));
// 		const dir = $(this).data('dir');
// 		const list = frm.trip_rules_data[type];

// 		if (!list || !list[idx]) return;

// 		let target_idx = dir === 'up' ? idx - 1 : idx + 1;
// 		if (target_idx < 0 || target_idx >= list.length) return;

// 		let moved_item = list.splice(idx, 1)[0];
// 		list.splice(target_idx, 0, moved_item);

// 		list.forEach((item, i) => {
// 			item.priority = i + 1;
// 		});

// 		sync_trip_rules_to_field(frm);
// 		render_sales_invoice_pricing_ui(frm);
// 	});

// 	function render_dropdown_items(query, container, onClick) {
// 		let q = (query || '').toLowerCase().trim();
// 		let filtered = route_list.filter(
// 			(r) =>
// 				r.label.toLowerCase().includes(q) ||
// 				r.id.toLowerCase().includes(q) ||
// 				(r.loading && r.loading.toLowerCase().includes(q)) ||
// 				(r.off_loading && r.off_loading.toLowerCase().includes(q))
// 		);

// 		if (!filtered.length) {
// 			container.html('<div class="p-2 text-muted small">No routes found</div>').show();
// 			return;
// 		}

// 		let items_html = filtered.map(r => `
// 			<div class="route-item px-2 py-1.5 text-dark small" style="cursor:pointer; border-bottom:1px solid #f1f5f9;"
// 				 data-id="${frappe.utils.escape_html(r.id)}"
// 				 data-loading="${frappe.utils.escape_html(r.loading)}"
// 				 data-offloading="${frappe.utils.escape_html(r.off_loading)}"
// 				 data-label="${frappe.utils.escape_html(r.label)}">
// 				<div class="font-weight-bold" style="color:#0f172a;">${frappe.utils.escape_html(r.label)}</div>
// 				${r.id !== r.label ? `<div class="text-secondary" style="font-size:10px;">${frappe.utils.escape_html(r.id)}</div>` : ''}
// 			</div>
// 		`).join('');

// 		container.html(items_html).show();
// 		container.find('.route-item')
// 			.hover(
// 				function () { $(this).css('background', '#f1f5f9'); },
// 				function () { $(this).css('background', '#ffffff'); }
// 			)
// 			.on('click', function () {
// 				onClick($(this));
// 				container.hide();
// 			});
// 	}

// 	$(document).off('click.siRouteDropdown').on('click.siRouteDropdown', (e) => {
// 		if (!$(e.target).closest('.rt-route-search-input, .rt-route-results-dropdown, .pl-route-search-input, .pl-route-results-dropdown').length) {
// 			field.$wrapper.find('.rt-route-results-dropdown, .pl-route-results-dropdown').hide();
// 		}
// 	});

// 	field.$wrapper.find('.rt-route-search-input').on('focus input', function () {
// 		let r_idx = $(this).data('rule');
// 		let dropdown = field.$wrapper.find(`.rt-route-results-dropdown[data-rule="${r_idx}"]`);
// 		let input = $(this);
// 		let hidden = field.$wrapper.find(`.rt-route-hidden-val[data-rule="${r_idx}"]`);

// 		render_dropdown_items(input.val(), dropdown, ($item) => {
// 			input.val($item.data('label'));
// 			hidden.val($item.data('id'))
// 				.data('loading', $item.data('loading'))
// 				.data('offloading', $item.data('offloading'));
// 		});
// 	});

// 	field.$wrapper.find('.pl-route-search-input').on('focus input', function () {
// 		let r_idx = $(this).data('rule');
// 		let dropdown = field.$wrapper.find(`.pl-route-results-dropdown[data-rule="${r_idx}"]`);
// 		let input = $(this);

// 		render_dropdown_items(input.val(), dropdown, ($item) => {
// 			input.val($item.data('label'));
// 			let leg_row = frm.trip_rules_data.per_legs[r_idx];
// 			leg_row.leg = $item.data('id');
// 			leg_row.loading = $item.data('loading') || '';
// 			leg_row.off_loading = $item.data('offloading') || '';
// 			leg_row.trip_name = generate_single_leg_name(leg_row, frm);

// 			sync_trip_rules_to_field(frm);
// 			render_sales_invoice_pricing_ui(frm);
// 		});
// 	});

// 	field.$wrapper.find('.btn-toggle-tab').on('click', function (e) {
// 		e.preventDefault();
// 		frm._active_si_pricing_tab = $(this).data('tab');
// 		render_sales_invoice_pricing_ui(frm);
// 	});

// 	field.$wrapper.find('.btn-sort-priority').on('click', function () {
// 		if (frm._active_si_pricing_tab === 'round_trips') {
// 			(frm.trip_rules_data.round_trips || []).sort(
// 				(a, b) => (cint(a.priority) || 999) - (cint(b.priority) || 999)
// 			);
// 		} else {
// 			(frm.trip_rules_data.per_legs || []).sort(
// 				(a, b) => (cint(a.priority) || 999) - (cint(b.priority) || 999)
// 			);
// 		}
// 		sync_trip_rules_to_field(frm);
// 		render_sales_invoice_pricing_ui(frm);
// 		frappe.show_alert({ message: __('Pricing rules sorted by priority'), indicator: 'green' });
// 	});

// 	field.$wrapper.find('.btn-import-pricing-excel').on('click', function () {
// 		open_pricing_excel_import_dialog(frm, frm._active_si_pricing_tab, routes, route_list);
// 	});

// 	field.$wrapper.find('.add-leg-to-rt-btn').on('click', function () {
// 		let r_idx = parseInt($(this).data('rule'));
// 		let hidden = field.$wrapper.find(`.rt-route-hidden-val[data-rule="${r_idx}"]`);
// 		let route_id = hidden.val();

// 		if (!route_id) {
// 			frappe.msgprint(__('Please search and select a Route Leg first.'));
// 			return;
// 		}

// 		let rule = frm.trip_rules_data.round_trips[r_idx];
// 		rule.legs.push({
// 			leg: route_id,
// 			loading: hidden.data('loading') || '',
// 			off_loading: hidden.data('offloading') || '',
// 			container_type: field.$wrapper.find(`.select-rt-ctype-picker[data-rule="${r_idx}"]`).val() || 'ALL',
// 			operation_type: field.$wrapper.find(`.select-rt-op-picker[data-rule="${r_idx}"]`).val() || 'Full Container',
// 			activity: field.$wrapper.find(`.select-rt-act-picker[data-rule="${r_idx}"]`).val() || 'Empty Collection'
// 		});

// 		rule.trip_name = generate_round_trip_name(rule.legs, frm);
// 		sync_trip_rules_to_field(frm);
// 		render_sales_invoice_pricing_ui(frm);
// 	});

// 	field.$wrapper.find('#ui-btn-add-rt').on('click', () => {
// 		const next_prio = (frm.trip_rules_data.round_trips || []).reduce(
// 			(max, r) => Math.max(max, cint(r.priority) || 0),
// 			0
// 		) + 1;

// 		frm.trip_rules_data.round_trips.push({
// 			trip_name: generate_round_trip_name([], frm),
// 			priority: next_prio,
// 			rate: 1000,
// 			uom: 'TRIP',
// 			legs: []
// 		});
// 		sync_trip_rules_to_field(frm);
// 		render_sales_invoice_pricing_ui(frm);
// 	});

// 	field.$wrapper.find('.delete-rt-btn').on('click', function () {
// 		let idx = parseInt($(this).data('rule'));
// 		frm.trip_rules_data.round_trips.splice(idx, 1);
// 		sync_trip_rules_to_field(frm);
// 		render_sales_invoice_pricing_ui(frm);
// 	});

// 	field.$wrapper.find('.remove-rt-leg-btn').on('click', function () {
// 		let r_idx = parseInt($(this).data('rule'));
// 		let l_idx = parseInt($(this).data('leg'));
// 		let rule = frm.trip_rules_data.round_trips[r_idx];

// 		rule.legs.splice(l_idx, 1);
// 		rule.trip_name = generate_round_trip_name(rule.legs, frm);
// 		sync_trip_rules_to_field(frm);
// 		render_sales_invoice_pricing_ui(frm);
// 	});

// 	field.$wrapper.find('.rt-name-input').on('change', function () {
// 		frm.trip_rules_data.round_trips[parseInt($(this).data('rule'))].trip_name = $(this).val();
// 		sync_trip_rules_to_field(frm);
// 	});

// 	field.$wrapper.find('.rt-priority-input').on('change', function () {
// 		let val = cint($(this).val());
// 		frm.trip_rules_data.round_trips[parseInt($(this).data('rule'))].priority = val > 0 ? val : 1;
// 		sync_trip_rules_to_field(frm);
// 	});

// 	field.$wrapper.find('.rt-rate-input').on('change', function () {
// 		frm.trip_rules_data.round_trips[parseInt($(this).data('rule'))].rate = flt($(this).val());
// 		sync_trip_rules_to_field(frm);
// 	});

// 	field.$wrapper.find('.rt-uom-input').on('change', function () {
// 		frm.trip_rules_data.round_trips[parseInt($(this).data('rule'))].uom = $(this).val();
// 		sync_trip_rules_to_field(frm);
// 	});

// 	field.$wrapper.find('#ui-btn-add-pl').on('click', () => {
// 		let default_leg = routes && routes.length > 0 ? routes[0] : null;
// 		const next_prio = (frm.trip_rules_data.per_legs || []).reduce(
// 			(max, r) => Math.max(max, cint(r.priority) || 0),
// 			0
// 		) + 1;

// 		let new_leg = {
// 			leg: default_leg ? default_leg.name : '',
// 			loading: default_leg ? (default_leg.loading || '') : '',
// 			off_loading: default_leg ? (default_leg.off_loading || '') : '',
// 			container_type: 'ALL',
// 			operation_type: 'Full Container',
// 			activity: 'Empty Collection',
// 			priority: next_prio,
// 			rate: 500,
// 			uom: 'Nos'
// 		};
// 		new_leg.trip_name = generate_single_leg_name(new_leg, frm);

// 		frm.trip_rules_data.per_legs.push(new_leg);
// 		sync_trip_rules_to_field(frm);
// 		render_sales_invoice_pricing_ui(frm);
// 	});

// 	field.$wrapper.find('.delete-pl-btn').on('click', function () {
// 		let idx = parseInt($(this).data('rule'));
// 		frm.trip_rules_data.per_legs.splice(idx, 1);
// 		sync_trip_rules_to_field(frm);
// 		render_sales_invoice_pricing_ui(frm);
// 	});

// 	field.$wrapper.find('.pl-ctype-select').on('change', function () {
// 		let idx = parseInt($(this).data('rule'));
// 		let leg_row = frm.trip_rules_data.per_legs[idx];
// 		leg_row.container_type = $(this).val();
// 		leg_row.trip_name = generate_single_leg_name(leg_row, frm);
// 		sync_trip_rules_to_field(frm);
// 		render_sales_invoice_pricing_ui(frm);
// 	});

// 	field.$wrapper.find('.pl-op-select').on('change', function () {
// 		let idx = parseInt($(this).data('rule'));
// 		let leg_row = frm.trip_rules_data.per_legs[idx];
// 		leg_row.operation_type = $(this).val();
// 		leg_row.trip_name = generate_single_leg_name(leg_row, frm);
// 		sync_trip_rules_to_field(frm);
// 		render_sales_invoice_pricing_ui(frm);
// 	});

// 	field.$wrapper.find('.pl-act-select').on('change', function () {
// 		frm.trip_rules_data.per_legs[parseInt($(this).data('rule'))].activity = $(this).val();
// 		sync_trip_rules_to_field(frm);
// 	});

// 	field.$wrapper.find('.pl-name-input').on('change', function () {
// 		frm.trip_rules_data.per_legs[parseInt($(this).data('rule'))].trip_name = $(this).val();
// 		sync_trip_rules_to_field(frm);
// 	});

// 	field.$wrapper.find('.pl-priority-input').on('change', function () {
// 		let val = cint($(this).val());
// 		frm.trip_rules_data.per_legs[parseInt($(this).data('rule'))].priority = val > 0 ? val : 1;
// 		sync_trip_rules_to_field(frm);
// 	});

// 	field.$wrapper.find('.pl-rate-input').on('change', function () {
// 		frm.trip_rules_data.per_legs[parseInt($(this).data('rule'))].rate = flt($(this).val());
// 		sync_trip_rules_to_field(frm);
// 	});

// 	field.$wrapper.find('.pl-uom-input').on('change', function () {
// 		frm.trip_rules_data.per_legs[parseInt($(this).data('rule'))].uom = $(this).val();
// 		sync_trip_rules_to_field(frm);
// 	});
// }

// function setup_pricing_drag_and_drop(frm, $wrapper) {
// 	let dragged_index = null;

// 	$wrapper.find('.draggable-rt-card').each(function () {
// 		const el = this;

// 		el.addEventListener('dragstart', function (e) {
// 			dragged_index = parseInt($(this).data('rule'));
// 			e.dataTransfer.effectAllowed = 'move';
// 			e.dataTransfer.setData('text/plain', dragged_index);
// 			$(this).css('opacity', '0.4');
// 		});

// 		el.addEventListener('dragend', function () {
// 			$(this).css('opacity', '1');
// 			$wrapper.find('.draggable-rt-card').css('border-top', '1px solid #cbd5e1');
// 		});

// 		el.addEventListener('dragover', function (e) {
// 			e.preventDefault();
// 			e.dataTransfer.dropEffect = 'move';
// 			$(this).css('border-top', '3px solid #007fff');
// 		});

// 		el.addEventListener('dragleave', function () {
// 			$(this).css('border-top', '1px solid #cbd5e1');
// 		});

// 		el.addEventListener('drop', function (e) {
// 			e.preventDefault();
// 			$(this).css('border-top', '1px solid #cbd5e1');
// 			let target_index = parseInt($(this).data('rule'));

// 			if (dragged_index !== null && dragged_index !== target_index) {
// 				let list = frm.trip_rules_data.round_trips;
// 				let moved_item = list.splice(dragged_index, 1)[0];
// 				list.splice(target_index, 0, moved_item);

// 				list.forEach((item, idx) => {
// 					item.priority = idx + 1;
// 				});

// 				sync_trip_rules_to_field(frm);
// 				render_sales_invoice_pricing_ui(frm);
// 				frappe.show_alert({
// 					message: __('Round trip moved to priority #{0}', [target_index + 1]),
// 					indicator: 'green'
// 				});
// 			}
// 		});
// 	});

// 	$wrapper.find('.draggable-pl-row').each(function () {
// 		const el = this;

// 		el.addEventListener('dragstart', function (e) {
// 			dragged_index = parseInt($(this).data('rule'));
// 			e.dataTransfer.effectAllowed = 'move';
// 			e.dataTransfer.setData('text/plain', dragged_index);
// 			$(this).css('opacity', '0.4');
// 		});

// 		el.addEventListener('dragend', function () {
// 			$(this).css('opacity', '1');
// 			$wrapper.find('.draggable-pl-row').css('border-top', '');
// 		});

// 		el.addEventListener('dragover', function (e) {
// 			e.preventDefault();
// 			e.dataTransfer.dropEffect = 'move';
// 			$(this).css('border-top', '3px solid #007fff');
// 		});

// 		el.addEventListener('dragleave', function () {
// 			$(this).css('border-top', '');
// 		});

// 		el.addEventListener('drop', function (e) {
// 			e.preventDefault();
// 			$(this).css('border-top', '');
// 			let target_index = parseInt($(this).data('rule'));

// 			if (dragged_index !== null && dragged_index !== target_index) {
// 				let list = frm.trip_rules_data.per_legs;
// 				let moved_item = list.splice(dragged_index, 1)[0];
// 				list.splice(target_index, 0, moved_item);

// 				list.forEach((item, idx) => {
// 					item.priority = idx + 1;
// 				});

// 				sync_trip_rules_to_field(frm);
// 				render_sales_invoice_pricing_ui(frm);
// 				frappe.show_alert({
// 					message: __('Per leg rule moved to priority #{0}', [target_index + 1]),
// 					indicator: 'green'
// 				});
// 			}
// 		});
// 	});
// }

// function open_pricing_excel_import_dialog(frm, active_tab, routes, route_list) {
// 	let parsed_rows = [];

// 	const d = new frappe.ui.Dialog({
// 		title: __('Import Trip Pricing Rules from Excel / CSV'),
// 		fields: [
// 			{
// 				label: __('Pricing Rule Category'),
// 				fieldname: 'target_category',
// 				fieldtype: 'Select',
// 				options: [
// 					{ label: __('Round Trip / Multi-Leg Combinations'), value: 'round_trips' },
// 					{ label: __('Per Leg Fallback Rates'), value: 'per_legs' }
// 				],
// 				default: active_tab === 'per_legs' ? 'per_legs' : 'round_trips'
// 			},
// 			{
// 				label: __('Import Mode'),
// 				fieldname: 'import_mode',
// 				fieldtype: 'Select',
// 				options: [
// 					{ label: __('Append to existing rules'), value: 'append' },
// 					{ label: __('Replace existing rules'), value: 'replace' }
// 				],
// 				default: 'append'
// 			},
// 			{ fieldname: 'template_actions_html', fieldtype: 'HTML' },
// 			{ fieldname: 'file_upload_html', fieldtype: 'HTML' },
// 			{ fieldname: 'preview_html', fieldtype: 'HTML' }
// 		],
// 		primary_action_label: __('Import Rules'),
// 		primary_action: () => {
// 			if (!parsed_rows || !parsed_rows.length) {
// 				frappe.msgprint(__('Please upload a valid Excel or CSV file first.'));
// 				return;
// 			}

// 			const values = d.get_values();
// 			const target = values.target_category;
// 			const is_replace = values.import_mode === 'replace';

// 			if (is_replace) {
// 				frm.trip_rules_data[target] = [];
// 			}

// 			let added_count = 0;

// 			if (target === 'round_trips') {
// 				let current_rt = null;

// 				parsed_rows.forEach((row) => {
// 					let sr_no = (row['Priority'] || row['priority'] || row['SR NO'] || row['Sr No'] || row['sr_no'] || row['Order'] || '').toString().trim();
// 					let item_name = (row['Item / Service Name'] || row['Trip Name'] || row['trip_name'] || '').toString().trim();
// 					let rate_raw = row['Rate (SAR)'] !== undefined && row['Rate (SAR)'] !== '' ? row['Rate (SAR)'] : (row['Rate'] !== undefined && row['Rate'] !== '' ? row['Rate'] : '');
// 					let route_leg_raw = (row['Route Leg'] || row['Route'] || row['leg'] || '').toString().trim();

// 					if (!route_leg_raw && !item_name && !rate_raw) return;

// 					let is_new_trip = sr_no !== '' || item_name !== '' || rate_raw !== '' || current_rt === null;

// 					let raw_ctype = (row['Container Type'] || row['container_type'] || 'ALL').toString().trim();
// 					let norm_ctype = raw_ctype.replace(/\s+/g, '').toUpperCase();
// 					if (!['20DC', '40DC', '20HC', '40HC', 'ALL'].includes(norm_ctype)) {
// 						norm_ctype = raw_ctype || 'ALL';
// 					}

// 					let op_type = (row['Operation Type'] || row['operation_type'] || 'Full Container').toString().trim();
// 					let activity = (row['Activity'] || row['activity'] || 'Empty Collection').toString().trim();
// 					let uom = (row['UOM'] || row['uom'] || 'TRIP').toString().trim();

// 					let matched = route_list.find(r =>
// 						r.id.toLowerCase() === route_leg_raw.toLowerCase() ||
// 						r.label.toLowerCase() === route_leg_raw.toLowerCase() ||
// 						(r.loading && r.off_loading && `${r.loading}/${r.off_loading}`.toLowerCase() === route_leg_raw.toLowerCase())
// 					);

// 					let loading = '';
// 					let offloading = '';
// 					if (matched) {
// 						loading = matched.loading || '';
// 						offloading = matched.off_loading || '';
// 					} else if (route_leg_raw.includes('/')) {
// 						let parts = route_leg_raw.split('/');
// 						loading = parts[0].trim();
// 						offloading = parts[1].trim();
// 					}

// 					let leg_obj = {
// 						leg: matched ? matched.id : route_leg_raw,
// 						loading: loading,
// 						off_loading: offloading,
// 						container_type: norm_ctype,
// 						operation_type: op_type,
// 						activity: activity
// 					};

// 					if (is_new_trip) {
// 						let existing_max_priority = (frm.trip_rules_data.round_trips || []).reduce(
// 							(m, r) => Math.max(m, cint(r.priority) || 0),
// 							0
// 						);
// 						let priority_val = cint(sr_no) > 0 ? cint(sr_no) : existing_max_priority + 1;
// 						let rate_val = flt(rate_raw) || 0;

// 						current_rt = {
// 							trip_name: item_name,
// 							priority: priority_val,
// 							rate: rate_val,
// 							uom: uom || 'TRIP',
// 							legs: []
// 						};

// 						if (route_leg_raw) {
// 							current_rt.legs.push(leg_obj);
// 						}

// 						frm.trip_rules_data.round_trips.push(current_rt);
// 						added_count++;
// 					} else if (current_rt && route_leg_raw) {
// 						current_rt.legs.push(leg_obj);
// 					}
// 				});

// 				frm.trip_rules_data.round_trips.forEach(rt => {
// 					if (!rt.trip_name && rt.legs && rt.legs.length) {
// 						rt.trip_name = generate_round_trip_name(rt.legs, frm);
// 					}
// 				});
// 			} else {
// 				parsed_rows.forEach((row) => {
// 					let raw_route = (row['Route Leg'] || row['Route'] || row['leg'] || '').toString().trim();
// 					if (!raw_route) return;

// 					let matched = route_list.find(r =>
// 						r.id.toLowerCase() === raw_route.toLowerCase() ||
// 						r.label.toLowerCase() === raw_route.toLowerCase() ||
// 						(r.loading && r.off_loading && `${r.loading}/${r.off_loading}`.toLowerCase() === raw_route.toLowerCase())
// 					);

// 					let loading = matched ? matched.loading : (raw_route.includes('/') ? raw_route.split('/')[0].trim() : (row['Loading'] || '').trim());
// 					let offloading = matched ? matched.off_loading : (raw_route.includes('/') ? raw_route.split('/')[1].trim() : (row['Off Loading'] || '').trim());

// 					let raw_ctype = (row['Container Type'] || row['container_type'] || 'ALL').toString().trim();
// 					let norm_ctype = raw_ctype.replace(/\s+/g, '').toUpperCase();
// 					if (!['20DC', '40DC', '20HC', '40HC', 'ALL'].includes(norm_ctype)) {
// 						norm_ctype = raw_ctype || 'ALL';
// 					}

// 					let existing_max_priority = (frm.trip_rules_data.per_legs || []).reduce(
// 						(m, r) => Math.max(m, cint(r.priority) || 0),
// 						0
// 					);
// 					let raw_prio = row['Priority'] || row['priority'] || row['SR NO'] || row['Sr No'] || row['sr_no'] || row['Order'];

// 					let new_leg = {
// 						leg: matched ? matched.id : raw_route,
// 						loading: loading,
// 						off_loading: offloading,
// 						container_type: norm_ctype,
// 						operation_type: (row['Operation Type'] || row['operation_type'] || 'Full Container').trim(),
// 						activity: (row['Activity'] || row['activity'] || 'Empty Collection').trim(),
// 						priority: cint(raw_prio) > 0 ? cint(raw_prio) : existing_max_priority + 1,
// 						rate: flt(row['Rate (SAR)'] || row['Rate'] || row['rate'] || 0),
// 						uom: (row['UOM'] || row['uom'] || 'Nos').trim()
// 					};

// 					new_leg.trip_name = (row['Item / Service Name'] || row['Trip Name'] || row['Item Name'] || '').trim() || generate_single_leg_name(new_leg, frm);

// 					frm.trip_rules_data.per_legs.push(new_leg);
// 					added_count++;
// 				});
// 			}

// 			sync_trip_rules_to_field(frm);
// 			render_sales_invoice_pricing_ui(frm);
// 			d.hide();

// 			frappe.show_alert({
// 				message: __('Successfully imported {0} pricing rule(s).', [added_count]),
// 				indicator: 'green'
// 			});
// 		}
// 	});

// 	function update_template_links() {
// 		let cat = d.get_value('target_category');

// 		let html = `
// 			<div class="mb-3 p-2 rounded" style="background:#f8fafc; border:1px solid #e2e8f0;">
// 				<div class="d-flex justify-content-between align-items-center">
// 					<div>
// 						<span class="font-weight-bold small text-dark"><i class="fa fa-download mr-1"></i> Download Sample Template</span>
// 						<div class="text-muted" style="font-size:11px;">Includes Priority, Route Leg, Container Type, Rates, etc.</div>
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
// 		d.get_field('template_actions_html').$wrapper.html(html);

// 		d.get_field('template_actions_html').$wrapper.find('.btn-dl-template-csv').on('click', () => {
// 			download_pricing_template(cat, 'csv', route_list);
// 		});
// 		d.get_field('template_actions_html').$wrapper.find('.btn-dl-template-xlsx').on('click', () => {
// 			download_pricing_template(cat, 'xlsx', route_list);
// 		});
// 	}

// 	function render_file_input() {
// 		let html = `
// 			<div class="form-group mb-2">
// 				<label class="control-label small font-weight-bold mb-1">Select Excel or CSV File (.xlsx, .xls, .csv)</label>
// 				<input type="file" id="pricing-import-file-elem" class="form-control" accept=".xlsx, .xls, .csv" style="padding:4px 6px; font-size:12px; height:auto;" />
// 			</div>
// 		`;
// 		d.get_field('file_upload_html').$wrapper.html(html);

// 		d.get_field('file_upload_html').$wrapper.find('#pricing-import-file-elem').on('change', function (e) {
// 			let file = e.target.files && e.target.files[0];
// 			if (!file) return;

// 			read_pricing_file(file, (err, rows) => {
// 				if (err) {
// 					frappe.msgprint({
// 						title: __('Import Error'),
// 						indicator: 'red',
// 						message: err.message
// 					});
// 					return;
// 				}
// 				parsed_rows = rows || [];
// 				render_preview(parsed_rows);
// 			});
// 		});
// 	}

// 	function render_preview(rows) {
// 		let $preview = d.get_field('preview_html').$wrapper;
// 		if (!rows || !rows.length) {
// 			$preview.html('');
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
// 							<tr>${headers.map(h => `<th style="padding:4px;">${frappe.utils.escape_html(h)}</th>`).join('')}</tr>
// 						</thead>
// 						<tbody>
// 							${sample_rows.map(r => `
// 								<tr>${headers.map(h => `<td style="padding:4px;">${frappe.utils.escape_html(r[h] !== undefined ? String(r[h]) : '')}</td>`).join('')}</tr>
// 							`).join('')}
// 						</tbody>
// 					</table>
// 				</div>
// 			</div>
// 		`;
// 		$preview.html(html);
// 	}

// 	d.fields_dict.target_category.$input.on('change', () => {
// 		update_template_links();
// 	});

// 	d.show();
// 	update_template_links();
// 	render_file_input();
// }

// function download_pricing_template(category, format, route_list) {
// 	let data = [];

// 	if (category === 'round_trips') {
// 		data = [
// 			{
// 				"Priority": 1,
// 				"SR NO": 1,
// 				"Route Leg": "ABSA TML DMM/AL-HAJRI TML JUB",
// 				"Container Type": "40 HC",
// 				"Operation Type": "Empty Container",
// 				"Activity": "Empty Collection",
// 				"Item / Service Name": "DMM-JUB-DMM 1 X 40FT",
// 				"Rate (SAR)": 796,
// 				"UOM": "TRIP"
// 			},
// 			{
// 				"Priority": "",
// 				"SR NO": "",
// 				"Route Leg": "AL-HAJRI TML JUB/PLF JUB",
// 				"Container Type": "40 HC",
// 				"Operation Type": "Empty Container",
// 				"Activity": "Empty Delivery",
// 				"Item / Service Name": "",
// 				"Rate (SAR)": "",
// 				"UOM": "TRIP"
// 			},
// 			{
// 				"Priority": "",
// 				"SR NO": "",
// 				"Route Leg": "PLF JUB/AL-HAJRI TML JUB",
// 				"Container Type": "40 HC",
// 				"Operation Type": "Full Container",
// 				"Activity": "Full Receive",
// 				"Item / Service Name": "",
// 				"Rate (SAR)": "",
// 				"UOM": "TRIP"
// 			}
// 		];
// 	} else {
// 		let sample_route = route_list && route_list.length > 0 ? route_list[0].label : "DMM/JUB";
// 		data = [
// 			{
// 				"Priority": 1,
// 				"SR NO": 1,
// 				"Route Leg": sample_route,
// 				"Container Type": "40 HC",
// 				"Operation Type": "Full Container",
// 				"Activity": "Empty Collection",
// 				"Item / Service Name": "",
// 				"Rate (SAR)": 500,
// 				"UOM": "Nos"
// 			}
// 		];
// 	}

// 	let filename = `${category}_pricing_template`;

// 	if (format === 'xlsx' && window.XLSX) {
// 		let ws = XLSX.utils.json_to_sheet(data);
// 		let wb = XLSX.utils.book_new();
// 		XLSX.utils.book_append_sheet(wb, ws, 'Pricing_Rules');
// 		XLSX.writeFile(wb, `${filename}.xlsx`);
// 	} else {
// 		let headers = Object.keys(data[0]);
// 		let csv_lines = [headers.join(',')];

// 		data.forEach((row) => {
// 			let line = headers.map(h => `"${(row[h] !== undefined ? row[h] : '').toString().replace(/"/g, '""')}"`).join(',');
// 			csv_lines.push(line);
// 		});

// 		let blob = new Blob([csv_lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
// 		let link = document.createElement('a');
// 		link.href = URL.createObjectURL(blob);
// 		link.download = `${filename}.csv`;
// 		document.body.appendChild(link);
// 		link.click();
// 		document.body.removeChild(link);
// 	}
// }

// function read_pricing_file(file, callback) {
// 	let is_excel = file.name.endsWith('.xlsx') || file.name.endsWith('.xls');
// 	let reader = new FileReader();

// 	if (is_excel) {
// 		reader.onload = function (e) {
// 			let data = new Uint8Array(e.target.result);

// 			function process_sheet() {
// 				try {
// 					let workbook = XLSX.read(data, { type: 'array' });
// 					let first_sheet = workbook.SheetNames[0];
// 					let rows = XLSX.utils.sheet_to_json(workbook.Sheets[first_sheet], { defval: '' });
// 					callback(null, rows);
// 				} catch (err) {
// 					callback(err);
// 				}
// 			}

// 			if (window.XLSX) {
// 				process_sheet();
// 			} else if (frappe.require) {
// 				frappe.require('/assets/frappe/js/lib/xlsx.full.min.js', () => {
// 					if (window.XLSX) {
// 						process_sheet();
// 					} else {
// 						callback(new Error(__('SheetJS library not available. Please upload as CSV.')));
// 					}
// 				});
// 			} else {
// 				callback(new Error(__('Excel parser unavailable. Please upload as CSV.')));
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
// 	let lines = text.split(/\r\n|\n/).filter(l => l.trim().length > 0);
// 	if (!lines.length) return [];

// 	function parse_line(line) {
// 		let entries = [];
// 		let inside_quote = false;
// 		let entry = '';
// 		for (let i = 0; i < line.length; i++) {
// 			let c = line[i];
// 			if (c === '"') {
// 				if (inside_quote && line[i + 1] === '"') {
// 					entry += '"';
// 					i++;
// 				} else {
// 					inside_quote = !inside_quote;
// 				}
// 			} else if (c === ',' && !inside_quote) {
// 				entries.push(entry.trim());
// 				entry = '';
// 			} else {
// 				entry += c;
// 			}
// 		}
// 		entries.push(entry.trim());
// 		return entries;
// 	}

// 	let headers = parse_line(lines[0]).map(h => h.replace(/^["']|["']$/g, '').trim());
// 	let result = [];
// 	for (let i = 1; i < lines.length; i++) {
// 		let vals = parse_line(lines[i]);
// 		if (vals.length === 1 && !vals[0]) continue;
// 		let obj = {};
// 		headers.forEach((h, idx) => {
// 			let val = vals[idx] !== undefined ? vals[idx].replace(/^["']|["']$/g, '').trim() : '';
// 			obj[h] = val;
// 		});
// 		result.push(obj);
// 	}
// 	return result;
// }

// function show_waybill_selector_dialog(frm) {
// 	let default_from = frm.doc.custom_from_date_search || frm.doc.posting_date || frappe.datetime.get_today();
// 	let default_to = frm.doc.custom_to_date_search || frm.doc.posting_date || frappe.datetime.get_today();
// 	let default_vessel_from = frm.doc.custom_vessel_departure_from_date || '';
// 	let default_vessel_to = frm.doc.custom_vessel_departure_to_date || '';

// 	let d = new frappe.ui.Dialog({
// 		title: __('Select Project Waybills'),
// 		size: 'large',
// 		fields: [
// 			{ fieldname: 'customer', label: __('Customer'), fieldtype: 'Link', options: 'Customer', default: frm.doc.customer, read_only: 1 },
// 			{ fieldname: 'project', label: __('Project'), fieldtype: 'Link', options: 'Project', default: frm.doc.project, read_only: 1 },
// 			{ fieldname: 'cb1', fieldtype: 'Column Break' },
// 			{ fieldname: 'from_date', label: __('Posting From Date'), fieldtype: 'Date', default: default_from, onchange: () => load_waybills() },
// 			{ fieldname: 'to_date', label: __('Posting To Date'), fieldtype: 'Date', default: default_to, onchange: () => load_waybills() },
// 			{ fieldname: 'sb_vessel', fieldtype: 'Section Break', label: __('Vessel Departure Date Filter (Optional)') },
// 			{ fieldname: 'vessel_departure_from_date', label: __('Vessel Departure From Date'), fieldtype: 'Date', default: default_vessel_from, onchange: () => load_waybills() },
// 			{ fieldname: 'cb2', fieldtype: 'Column Break' },
// 			{ fieldname: 'vessel_departure_to_date', label: __('Vessel Departure To Date'), fieldtype: 'Date', default: default_vessel_to, onchange: () => load_waybills() },
// 			{ fieldname: 'sb_opt', fieldtype: 'Section Break' },
// 			{ fieldname: 'fetch_automatically', label: __('Fetch Automatically'), fieldtype: 'Check', default: 0 },
// 			{ fieldname: 'include_non_delivered', label: __('Include Status other than Delivered'), fieldtype: 'Check', default: 0, onchange: () => load_waybills() },
// 			{ fieldname: 'sb_list', fieldtype: 'Section Break', label: __('Available Waybills') },
// 			{ fieldname: 'search_term', label: __('Search'), fieldtype: 'Data', placeholder: __('Filter Waybills...'), onchange: () => filter_table() },
// 			{ fieldname: 'waybills_html', fieldtype: 'HTML' }
// 		],
// 		primary_action_label: __('Get Items'),
// 		primary_action(values) {
// 			let selected_waybills = [];
// 			if (!values.fetch_automatically) {
// 				d.$wrapper.find('.wb-select:checked').each(function() {
// 					selected_waybills.push($(this).data('name'));
// 				});
// 				if (!selected_waybills.length) {
// 					frappe.msgprint(__('Select at least one Project Waybill or enable Fetch Automatically.'));
// 					return;
// 				}
// 			}

// 			frappe.call({
// 				method: 'fleeto.api.sales_invoice.get_items_from_waybills_ui',
// 				args: {
// 					customer: values.customer,
// 					project: values.project,
// 					from_date: values.from_date,
// 					to_date: values.to_date,
// 					vessel_departure_from_date: values.vessel_departure_from_date,
// 					vessel_departure_to_date: values.vessel_departure_to_date,
// 					waybills: selected_waybills,
// 					fetch_automatically: values.fetch_automatically ? 1 : 0,
// 					include_non_delivered: values.include_non_delivered ? 1 : 0,
// 					trip_config: frm.trip_rules_data || { round_trips: [], per_legs: [] }
// 				},
// 				freeze: true,
// 				freeze_message: __('Processing journeys and populating invoice items...'),
// 				callback: async function(r) {
// 					if (r.message && r.message.status === 'success') {
// 						let items = r.message.items || [];

// 						if (!items.length) {
// 							frappe.msgprint(__('No items matched the selected waybills with your configured criteria.'));
// 							return;
// 						}

// 						frm.clear_table('items');

// 						for (let row of items) {
// 							let child = frm.add_child('items');

// 							await frappe.model.set_value(child.doctype, child.name, 'item_code', row.item_code);
// 							await frappe.model.set_value(child.doctype, child.name, 'qty', row.qty);
// 							await frappe.model.set_value(child.doctype, child.name, 'rate', row.rate);
// 							await frappe.model.set_value(child.doctype, child.name, 'price_list_rate', row.rate);
// 							await frappe.model.set_value(child.doctype, child.name, 'amount', flt(row.qty) * flt(row.rate));

// 							if (row.uom) {
// 								await frappe.model.set_value(child.doctype, child.name, 'uom', row.uom);
// 							}
// 							if (row.custom_waybills) {
// 								await frappe.model.set_value(child.doctype, child.name, 'custom_waybills', row.custom_waybills);
// 							}
// 						}

// 						frm.refresh_field('items');
// 						d.hide();

// 						frm._waybill_details_cache = r.message.waybill_details || {};
// 						render_waybill_details_html(frm);

// 						frappe.show_alert({
// 							message: __('{0} Items populated with custom rates.', [items.length]),
// 							indicator: 'green'
// 						});
// 					}
// 				}
// 			});
// 		}
// 	});

// 	let records = [];

// 	function load_waybills() {
// 		d.fields_dict.waybills_html.$wrapper.html(
// 			'<div class="text-center p-3 text-muted"><i class="fa fa-spinner fa-spin"></i> Finding Project Waybills...</div>'
// 		);
// 		frappe.call({
// 			method: 'fleeto.api.sales_invoice.get_waybills_for_invoice_dialog_ui',
// 			args: {
// 				customer: frm.doc.customer,
// 				project: frm.doc.project,
// 				from_date: d.get_value('from_date'),
// 				to_date: d.get_value('to_date'),
// 				vessel_departure_from_date: d.get_value('vessel_departure_from_date'),
// 				vessel_departure_to_date: d.get_value('vessel_departure_to_date'),
// 				include_non_delivered: d.get_value('include_non_delivered') ? 1 : 0,
// 				trip_config: frm.trip_rules_data || { round_trips: [], per_legs: [] }
// 			},
// 			callback: function(r) {
// 				records = r.message || [];
// 				render_table(records);
// 			}
// 		});
// 	}

// 	function render_table(list) {
// 		let html = `
// 			<div style="max-height: 250px; overflow-y: auto; border: 1px solid var(--border-color, #d1d8dd); border-radius: 4px;">
// 				<table class="table table-bordered table-sm table-hover mb-0">
// 					<thead style="position: sticky; top: 0; background: var(--bg-light-gray, #f8f9fa); z-index: 1;">
// 						<tr>
// 							<th width="35" class="text-center"><input type="checkbox" id="check-all-wbs"></th>
// 							<th>${__('Waybill')}</th>
// 							<th>${__('Booking No')}</th>
// 							<th>${__('Posting Date')}</th>
// 							<th>${__('Operation Type')}</th>
// 							<th>${__('Status')}</th>
// 						</tr>
// 					</thead>
// 					<tbody>
// 		`;
// 		if (!list.length) {
// 			html += `<tr><td colspan="6" class="text-center text-muted p-2">${__('No Project Waybills matched the filters/configured criteria')}</td></tr>`;
// 		} else {
// 			list.forEach(row => {
// 				let pill = row.status === 'Delivered' ? 'green' : 'orange';
// 				html += `
// 					<tr>
// 						<td class="text-center"><input type="checkbox" class="wb-select" data-name="${frappe.utils.escape_html(row.name)}"></td>
// 						<td><strong>${frappe.utils.escape_html(row.name)}</strong></td>
// 						<td>${frappe.utils.escape_html(row.booking_number || '-')}</td>
// 						<td>${frappe.datetime.str_to_user(row.posting_date) || '-'}</td>
// 						<td>${frappe.utils.escape_html(row.operation_type || '')}</td>
// 						<td><span class="indicator-pill ${pill}">${frappe.utils.escape_html(row.status || '')}</span></td>
// 					</tr>
// 				`;
// 			});
// 		}
// 		html += `</tbody></table></div>`;
// 		d.fields_dict.waybills_html.$wrapper.html(html);

// 		d.$wrapper.find('#check-all-wbs').on('change', function() {
// 			d.$wrapper.find('.wb-select').prop('checked',$(this).is(':checked'));
// 		});
// 	}

// 	function filter_table() {
// 		let term = (d.get_value('search_term') || '').toLowerCase().trim();
// 		let filtered = !term ? records : records.filter(w =>
// 			(w.name && w.name.toLowerCase().includes(term)) ||
// 			(w.booking_number && w.booking_number.toLowerCase().includes(term)) ||
// 			(w.operation_type && w.operation_type.toLowerCase().includes(term))
// 		);
// 		render_table(filtered);
// 	}

// 	d.show();
// 	load_waybills();
// }

// function render_waybill_details_html(frm) {
// 	let field = frm.fields_dict.custom_waybill_details;
// 	if (!field) return;

// 	let items = (frm.doc.items || []).filter(it => it.custom_waybills);

// 	if (!items.length) {
// 		field.$wrapper.html(`
// 			<div class="py-1 px-2 text-muted small text-center" style="background:#f8fafc; border:1px dashed #cbd5e1; border-radius:4px; font-size:11px;">
// 				<i class="fa fa-info-circle mr-1"></i> No waybills linked to invoice items.
// 			</div>
// 		`);
// 		return;
// 	}

// 	let cache = frm._waybill_details_cache || {};

// 	let combined_rows = items.map((it, idx) => {
// 		let raw_tokens = (it.custom_waybills || '').split(',').map(t => t.trim()).filter(Boolean);

// 		let waybill_links = [];
// 		let booking_links = [];
// 		let seen_bookings = new Set();

// 		raw_tokens.forEach(token => {
// 			let bare_wb = token.replace(/\s*\(.*?\)/, '').trim();

// 			let booking_match = token.match(/\((.*?)\)/);
// 			let booking_no = booking_match ? booking_match[1].trim() : '';

// 			if (!booking_no && cache[bare_wb] && cache[bare_wb].booking_number) {
// 				booking_no = cache[bare_wb].booking_number;
// 			}

// 			if (bare_wb) {
// 				waybill_links.push(`
// 					<a href="/app/project-waybill/${encodeURIComponent(bare_wb)}" 
// 					   target="_blank" 
// 					   class="badge badge-light border text-monospace mr-1" 
// 					   style="font-size:10px; padding:3px 6px; background:#f1f5f9; color:#2563eb; text-decoration:none; font-weight:600;">
// 					   ${frappe.utils.escape_html(bare_wb)}
// 					</a>
// 				`);
// 			}

// 			if (booking_no && !seen_bookings.has(booking_no)) {
// 				seen_bookings.add(booking_no);
// 				let booking_route = booking_no.startsWith('SAL-ORD') 
// 					? `/app/sales-order/${encodeURIComponent(booking_no)}` 
// 					: `/app/booking/${encodeURIComponent(booking_no)}`;

// 				booking_links.push(`
// 					<a href="${booking_route}" 
// 					   target="_blank" 
// 					   class="badge badge-light border text-monospace mr-1" 
// 					   style="font-size:10px; padding:3px 6px; background:#f8fafc; color:#0f766e; text-decoration:none; font-weight:600;">
// 					   ${frappe.utils.escape_html(booking_no)}
// 					</a>
// 				`);
// 			}
// 		});

// 		let title = it.item_name && it.item_name !== it.item_code 
// 			? `${frappe.utils.escape_html(it.item_code)} <span class="text-muted">(${frappe.utils.escape_html(it.item_name)})</span>` 
// 			: frappe.utils.escape_html(it.item_code);

// 		return `
// 			<tr style="line-height:1.3; font-size:11px;">
// 				<td class="text-muted text-center" style="padding:5px 8px; width:35px; vertical-align:middle;">${idx + 1}</td>
// 				<td class="text-truncate" style="padding:5px 8px; width:35%; vertical-align:middle;" title="${frappe.utils.escape_html(it.item_code)}">
// 					<strong>${title}</strong>
// 				</td>
// 				<td style="padding:5px 8px; width:30%; vertical-align:middle; white-space:normal;">
// 					${waybill_links.join('') || '-'}
// 				</td>
// 				<td style="padding:5px 8px; width:30%; vertical-align:middle; white-space:normal;">
// 					${booking_links.join('') || '-'}
// 				</td>
// 			</tr>
// 		`;
// 	}).join('');

// 	let wrapper_html = `
// 		<div style="background:#ffffff; border:1px solid #e2e8f0; border-radius:6px; padding:6px; font-size:11px;">
// 			<div class="table-responsive" style="border:1px solid #e2e8f0; border-radius:4px; max-height:220px; overflow-y:auto;">
// 				<table class="table table-sm table-hover mb-0" style="table-layout:fixed; width:100%;">
// 					<thead class="thead-light" style="position:sticky; top:0; z-index:1; font-size:10px; text-transform:uppercase;">
// 						<tr>
// 							<th class="text-center" style="padding:6px 8px; width:35px;">#</th>
// 							<th style="padding:6px 8px; width:35%;">Item</th>
// 							<th style="padding:6px 8px; width:30%;">Waybill</th>
// 							<th style="padding:6px 8px; width:30%;">Booking No</th>
// 						</tr>
// 					</thead>
// 					<tbody>${combined_rows}</tbody>
// 				</table>
// 			</div>
// 		</div>
// 	`;

// 	field.$wrapper.html(wrapper_html);
// }

frappe.ui.form.on('Sales Invoice', {
	setup(frm) {
		frm.set_query('project', function(doc) {
			return {
				filters: {
					customer: doc.customer || ' '
				}
			};
		});
	},

	customer(frm) {
		if (frm.doc.project) {
			frm.set_value('project', '');
			frm.trip_rules_data = { round_trips: [], per_legs: [] };
			frm.set_value('custom_trip_rules_json', '');
			render_sales_invoice_pricing_ui(frm);
			render_waybill_details_html(frm);
		}
	},

	project(frm) {
		if (frm.doc.project) {
			pull_project_records(frm);
		} else {
			frm.trip_rules_data = { round_trips: [], per_legs: [] };
			frm.set_value('custom_trip_rules_json', '');
			render_sales_invoice_pricing_ui(frm);
			render_waybill_details_html(frm);
		}
	},

	refresh(frm) {
		init_trip_state_from_invoice(frm);
		render_sales_invoice_pricing_ui(frm);
		render_waybill_details_html(frm);

		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(__('Pull Record'), () => {
				pull_project_records(frm);
			}, __('Project Rates'));

			frm.add_custom_button(__('Project Waybill'), () => {
				if (!frm.doc.customer || !frm.doc.project) {
					frappe.msgprint(__('Please select Customer and Project first.'));
					return;
				}

				let has_rt = frm.trip_rules_data && frm.trip_rules_data.round_trips && frm.trip_rules_data.round_trips.length;
				let has_pl = frm.trip_rules_data && frm.trip_rules_data.per_legs && frm.trip_rules_data.per_legs.length;

				if (!has_rt && !has_pl) {
					frappe.msgprint(__('No Round Trip or Per Leg rules available. Please pull or configure rules first.'));
					return;
				}

				show_waybill_selector_dialog(frm);
			}, __('Get Items From'));
		}
	},

	before_save(frm) {
		if (frm.trip_rules_data) {
			frm.set_value('custom_trip_rules_json', JSON.stringify(frm.trip_rules_data));
		}
	}
});

// Watch child table changes to re-render waybill HTML breakdown dynamically
frappe.ui.form.on('Sales Invoice Item', {
	custom_waybills(frm) {
		render_waybill_details_html(frm);
	},
	items_remove(frm) {
		render_waybill_details_html(frm);
	}
});

function init_trip_state_from_invoice(frm) {
	let saved = frm.doc.custom_trip_rules_json;
	if (saved) {
		try {
			frm.trip_rules_data = typeof saved === 'string' ? JSON.parse(saved) : saved;
		} catch (e) {
			frm.trip_rules_data = { round_trips: [], per_legs: [] };
		}
	} else {
		frm.trip_rules_data = { round_trips: [], per_legs: [] };
	}

	normalize_rules_structure(frm.trip_rules_data);
}

function normalize_rules_structure(rules) {
	if (!rules || typeof rules !== 'object') {
		rules = { round_trips: [], per_legs: [] };
	}
	if (!Array.isArray(rules.round_trips)) {
		rules.round_trips = [];
	}
	if (!Array.isArray(rules.per_legs)) {
		rules.per_legs = [];
	}

	rules.round_trips.forEach((r, idx) => {
		if (r.priority === undefined || r.priority === null || isNaN(parseInt(r.priority))) {
			r.priority = idx + 1;
		} else {
			r.priority = parseInt(r.priority);
		}
	});

	rules.per_legs.forEach((r, idx) => {
		if (r.priority === undefined || r.priority === null || isNaN(parseInt(r.priority))) {
			r.priority = idx + 1;
		} else {
			r.priority = parseInt(r.priority);
		}
	});

	return rules;
}

function sync_trip_rules_to_field(frm) {
	frm.set_value('custom_trip_rules_json', JSON.stringify(frm.trip_rules_data));
}

function get_random_id() {
	return Math.floor(1000 + Math.random() * 9000);
}

function clean_token(val, fallback = '') {
	let str = (val || fallback).toString().trim();
	return str.replace(/\s+/g, '_');
}

function generate_single_leg_name(leg_obj, frm) {
	let rand = get_random_id();
	let p = clean_token(frm.doc.project_name || frm.doc.project, 'PROJECT');

	let loading = clean_token(leg_obj.loading);
	let offloading = clean_token(leg_obj.off_loading || leg_obj.offloading);
	let route_str = (loading && offloading) ? `${loading}-${offloading}` : clean_token(leg_obj.leg, 'Leg');

	let op = clean_token(leg_obj.operation_type, 'Full_Container');
	let ctype = clean_token(leg_obj.container_type, 'ALL');

	return `${route_str}-${op}-${ctype}-${p}-${rand}`;
}

function generate_round_trip_name(legs, frm) {
	let rand = get_random_id();
	let p = clean_token(frm.doc.project_name || frm.doc.project, 'PROJECT');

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

	let route_str = locations.length ? locations.join('-') : 'Round_Trip';
	let op = clean_token(legs[0].operation_type, 'Full_Container');
	let ctype = clean_token(legs[0].container_type, 'ALL');

	return `${route_str}-${op}-${ctype}-Round_Trip-${p}-${rand}`;
}

async function get_routes_for_project(project) {
	if (!project) return [];
	return new Promise(resolve => {
		frappe.call({
			method: 'fleeto.api.sales_invoice.get_project_routes',
			args: { project: project },
			callback: (r) => resolve(r.message || []),
			error: (err) => {
				console.error('Failed to load routes:', err);
				resolve([]);
			}
		});
	});
}

function pull_project_records(frm) {
	if (!frm.doc.project) {
		frappe.msgprint(__('Please select a Project first.'));
		return;
	}

	frappe.call({
		method: 'fleeto.api.sales_invoice.get_project_trip_rules',
		args: { project: frm.doc.project },
		freeze: true,
		freeze_message: __('Pulling configured combinations from Project...'),
		callback: function(r) {
			let rules = r.message || { round_trips: [], per_legs: [] };

			if (typeof rules === 'string') {
				try {
					rules = JSON.parse(rules);
				} catch (e) {
					rules = { round_trips: [], per_legs: [] };
				}
			}

			rules = normalize_rules_structure(rules);

			frm.trip_rules_data = rules;
			frm.set_value('custom_trip_rules_json', JSON.stringify(rules));
			render_sales_invoice_pricing_ui(frm);

			let rt_count = rules.round_trips.length;
			let pl_count = rules.per_legs.length;

			frappe.show_alert({
				message: __('Pulled {0} Round Trips & {1} Per Leg combinations from Project.', [rt_count, pl_count]),
				indicator: 'green'
			});
		}
	});
}

async function render_sales_invoice_pricing_ui(frm) {
	let field = frm.get_field('custom_trip_config_html') || frm.fields_dict.custom_trip_config_html;
	if (!field || !field.$wrapper) return;

	if (!frm.doc.project && !frm.doc.customer) {
		field.$wrapper.html(`
			<div class="alert alert-warning mb-0 text-center font-weight-bold" style="border:1px solid #ffeeba; background-color:#fff3cd; color:#856404; border-radius:8px;">
				<i class="fa fa-info-circle mr-1"></i> Please select a <strong>Project</strong> / <strong>Customer</strong> above to view and configure transport rates.
			</div>
		`);
		return;
	}

	if (!frm.trip_rules_data) {
		init_trip_state_from_invoice(frm);
	}

	frm._active_si_pricing_tab = frm._active_si_pricing_tab || 'round_trips';
	frm._pricing_si_rt_search = frm._pricing_si_rt_search || '';
	frm._pricing_si_pl_search = frm._pricing_si_pl_search || '';

	if (!frm.doc.project_name && frm.doc.project) {
		await new Promise(resolve => {
			frappe.db.get_value('Project', frm.doc.project, 'project_name', (r) => {
				if (r && r.project_name) {
					frm.doc.project_name = r.project_name;
				}
				resolve();
			});
		});
	}

	let routes = await get_routes_for_project(frm.doc.project || frm.doc.customer);

	const route_list = routes.map(r => ({
		id: r.name,
		label: r.route_name || r.name,
		loading: r.loading || '',
		off_loading: r.off_loading || ''
	}));

	const op_options = ['Full Container', 'Empty Container'].map(o => `<option value="${o}">${o}</option>`).join('');
	const act_options = [
		'Empty Collection', 'Empty Delivery', 'Full Receive', 'Full Collection',
		'Full Delivery', 'Port Shuttling', 'Pull Out', 'Damage Collection',
		'Damage Delivery', 'Damage Return', 'Damage Repair', 'Live Loading'
	].map(a => `<option value="${a}">${a}</option>`).join('');
	const ctype_options = ['ALL', '20DC', '40DC', '20HC', '40HC'].map(c => `<option value="${c}">${c === 'ALL' ? 'All Types' : c}</option>`).join('');

	// 1. ROUND TRIP CARDS
	let round_trip_cards = (frm.trip_rules_data.round_trips || []).map((rule, r_idx) => {
		const searchable_text = [
			rule.trip_name || '',
			String(rule.priority || ''),
			String(rule.rate || ''),
			rule.uom || '',
			...(rule.legs || []).flatMap(l => [
				l.leg || '',
				l.container_type || '',
				l.operation_type || '',
				l.activity || '',
				l.loading || '',
				l.off_loading || ''
			])
		].join(' ').toLowerCase();

		let leg_chips = (rule.legs || []).map((l, l_idx) => {
			return `
				<div class="d-inline-flex align-items-center m-1 px-2.5 py-1.5 rounded" style="background:#ffffff; border:1px solid #94a3b8; box-shadow:0 1px 2px rgba(0,0,0,0.06);">
					<div style="font-size:12px; font-weight:600; display:flex; align-items:center; gap:5px;">
						<span style="background-color:#007fff; color:#ffffff; padding:2px 8px; border-radius:4px;">${frappe.utils.escape_html(l.leg)}</span>
						<span style="background-color:#fef3c7; color:#854d0e; border:1px solid #facc15; padding:2px 6px; border-radius:4px;">${frappe.utils.escape_html(l.container_type || 'ALL')}</span>
						<span style="background-color:#f1f5f9; color:#1e293b; border:1px solid #cbd5e1; padding:2px 6px; border-radius:4px;">${frappe.utils.escape_html(l.operation_type || 'Full Container')}</span>
						<span style="background-color:#e0f2fe; color:#0369a1; border:1px solid #7dd3fc; padding:2px 6px; border-radius:4px;">${frappe.utils.escape_html(l.activity || 'Activity')}</span>
					</div>
					<a href="javascript:void(0)" class="remove-rt-leg-btn text-danger font-weight-bold ml-2" data-rule="${r_idx}" data-leg="${l_idx}" style="font-size:16px; line-height:1; text-decoration:none;">&times;</a>
				</div>
			`;
		}).join('<span class="mx-2 font-weight-bold" style="color:#64748b; font-size:14px;">&rarr;</span>');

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
							Priority: ${rule.priority !== undefined ? rule.priority : (r_idx + 1)}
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
						<input type="text" class="form-control form-control-sm rt-name-input font-weight-bold" data-rule="${r_idx}" value="${frappe.utils.escape_html(rule.trip_name || '')}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
					</div>
					<div class="col-sm-2">
						<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Priority</label>
						<input type="number" min="1" class="form-control form-control-sm rt-priority-input text-center font-weight-bold" data-rule="${r_idx}" value="${rule.priority !== undefined ? rule.priority : (r_idx + 1)}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
					</div>
					<div class="col-sm-3">
						<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">Rate (SAR)</label>
						<input type="number" step="0.01" class="form-control form-control-sm rt-rate-input text-right font-weight-bold" data-rule="${r_idx}" value="${rule.rate || 0}" style="background:#ffffff; color:#15803d; border:1px solid #94a3b8; font-size:13px;" />
					</div>
					<div class="col-sm-2">
						<label class="font-weight-bold mb-1" style="font-size:11px; color:#334155;">UOM</label>
						<input type="text" class="form-control form-control-sm rt-uom-input text-center font-weight-bold" data-rule="${r_idx}" value="${frappe.utils.escape_html(rule.uom || 'TRIP')}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
					</div>
				</div>
			</div>
		`;
	}).join('');

	// 2. PER LEG ROWS
	let per_leg_rows = (frm.trip_rules_data.per_legs || []).map((rule, r_idx) => {
		let current_route = route_list.find(r => r.id === rule.leg);
		let display_label = current_route ? current_route.label : (rule.leg || '');
		let curr_ctype = rule.container_type || 'ALL';
		let curr_op = rule.operation_type || 'Full Container';
		let curr_act = rule.activity || 'Empty Collection';

		const searchable_text = [
			display_label,
			rule.leg || '',
			rule.loading || '',
			rule.off_loading || '',
			rule.container_type || '',
			rule.operation_type || '',
			rule.activity || '',
			rule.trip_name || '',
			String(rule.priority || ''),
			String(rule.rate || ''),
			rule.uom || ''
		].join(' ').toLowerCase();

		let ctype_opts = ['ALL', '20DC', '40DC', '20HC', '40HC'].map(c => {
			let sel = curr_ctype === c ? 'selected' : '';
			let txt = c === 'ALL' ? 'All Types' : c;
			return `<option value="${c}" ${sel}>${txt}</option>`;
		}).join('');

		let op_opts = ['Full Container', 'Empty Container'].map(o => {
			let sel = curr_op === o ? 'selected' : '';
			return `<option value="${o}" ${sel}>${o}</option>`;
		}).join('');

		let act_opts = [
			'Empty Collection', 'Empty Delivery', 'Full Receive', 'Full Collection',
			'Full Delivery', 'Port Shuttling', 'Pull Out', 'Damage Collection',
			'Damage Delivery', 'Damage Return', 'Damage Repair', 'Live Loading'
		].map(a => {
			let sel = curr_act === a ? 'selected' : '';
			return `<option value="${a}" ${sel}>${a}</option>`;
		}).join('');

		return `
			<tr class="draggable-pl-row" draggable="true" data-rule="${r_idx}" data-search-text="${frappe.utils.escape_html(searchable_text)}" style="border-bottom:1px solid #e2e8f0; background:#ffffff; transition:transform 0.15s ease;">
				<td width="3%" class="text-center" style="vertical-align:middle; padding:8px 4px;">
					<span class="pl-drag-handle" title="Drag to reorder priority" style="cursor:grab; color:#94a3b8; font-size:13px;"><i class="fa fa-arrows"></i></span>
				</td>
				<td width="19%" style="vertical-align:middle; padding:8px; position:relative;">
					<input type="text" class="form-control form-control-sm pl-route-search-input font-weight-bold" data-rule="${r_idx}" placeholder="Search route..." autocomplete="off" value="${frappe.utils.escape_html(display_label)}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
					<div class="pl-route-results-dropdown shadow rounded" data-rule="${r_idx}" style="display:none; position:absolute; top:100%; left:8px; right:8px; z-index:1050; max-height:200px; overflow-y:auto; background:#ffffff; border:1px solid #cbd5e1;"></div>
				</td>
				<td width="10%" style="vertical-align:middle; padding:8px;">
					<select class="form-control form-control-sm pl-ctype-select" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;">${ctype_opts}</select>
				</td>
				<td width="12%" style="vertical-align:middle; padding:8px;">
					<select class="form-control form-control-sm pl-op-select" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;">${op_opts}</select>
				</td>
				<td width="12%" style="vertical-align:middle; padding:8px;">
					<select class="form-control form-control-sm pl-act-select" data-rule="${r_idx}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;">${act_opts}</select>
				</td>
				<td style="vertical-align:middle; padding:8px;">
					<input type="text" class="form-control form-control-sm pl-name-input font-weight-bold" data-rule="${r_idx}" value="${frappe.utils.escape_html(rule.trip_name || '')}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
				</td>
				<td width="8%" style="vertical-align:middle; padding:8px;">
					<input type="number" min="1" class="form-control form-control-sm pl-priority-input text-center font-weight-bold" data-rule="${r_idx}" value="${rule.priority !== undefined ? rule.priority : (r_idx + 1)}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
				</td>
				<td width="10%" style="vertical-align:middle; padding:8px;">
					<input type="number" step="0.01" class="form-control form-control-sm pl-rate-input text-right font-weight-bold" data-rule="${r_idx}" value="${rule.rate || 0}" style="background:#ffffff; color:#15803d; border:1px solid #94a3b8; font-size:13px;" />
				</td>
				<td width="7%" style="vertical-align:middle; padding:8px;">
					<input type="text" class="form-control form-control-sm pl-uom-input text-center font-weight-bold" data-rule="${r_idx}" value="${frappe.utils.escape_html(rule.uom || 'Nos')}" style="background:#ffffff; color:#0f172a; border:1px solid #94a3b8;" />
				</td>
				<td width="8%" class="text-center" style="vertical-align:middle; padding:8px;">
					<div class="d-flex align-items-center justify-content-center" style="gap:3px;">
						<button type="button" class="btn btn-xs btn-outline-secondary font-weight-bold move-priority-btn" data-type="per_legs" data-rule="${r_idx}" data-dir="up" title="Increase Priority"><i class="fa fa-arrow-up"></i></button>
						<button type="button" class="btn btn-xs btn-outline-secondary font-weight-bold move-priority-btn" data-type="per_legs" data-rule="${r_idx}" data-dir="down" title="Decrease Priority"><i class="fa fa-arrow-down"></i></button>
						<button type="button" class="btn btn-xs btn-outline-danger font-weight-bold delete-pl-btn" data-rule="${r_idx}"><i class="fa fa-trash"></i></button>
					</div>
				</td>
			</tr>
		`;
	}).join('');

	const is_rt = frm._active_si_pricing_tab === 'round_trips';
	let display_project_title = frm.doc.project_name ? `${frm.doc.project_name} (${frm.doc.project})` : frm.doc.project;

	let wrapper_html = `
		<div style="background-color:#007fff; border:1px solid #0066cc; border-radius:12px; padding:18px; color:#ffffff; margin-top:10px; box-shadow:0 4px 12px rgba(0,127,255,0.2);">
			<div class="d-flex justify-content-between align-items-center mb-3 pb-3 flex-wrap" style="border-bottom:1px solid rgba(255,255,255,0.25); gap:12px;">
				<div>
					<h6 class="mb-0 font-weight-bold" style="color:#ffffff; font-size:16px; display:flex; align-items:center; gap:8px;">
						<i class="fa fa-sliders" style="color:#ffffff;"></i> Transport Pricing Rules &bull; <span>${frappe.utils.escape_html(display_project_title || 'General')}</span>
					</h6>
					<small style="color:#e0f2fe; font-weight:500;">Reorder priorities, import CSV/Excel, or pull configured combination rules directly from Project.</small>
				</div>

				<div class="d-flex align-items-center flex-wrap" style="gap:8px;">
					<button type="button" class="btn btn-xs font-weight-bold" id="ui-btn-pull-record" style="background:#ffffff; color:#007fff; border:none; padding:6px 12px; border-radius:6px; box-shadow:0 2px 4px rgba(0,0,0,0.15);">
						<i class="fa fa-refresh mr-1"></i> Pull Record
					</button>
					<button type="button" class="btn btn-xs font-weight-bold btn-import-pricing-excel" style="background:#ffffff; color:#007fff; border:none; padding:6px 12px; border-radius:6px; box-shadow:0 2px 4px rgba(0,0,0,0.15);">
						<i class="fa fa-file-excel-o mr-1"></i> Import Excel / CSV
					</button>
					<button type="button" class="btn btn-xs font-weight-bold btn-sort-priority" style="background:rgba(255,255,255,0.2); color:#ffffff; border:1px solid rgba(255,255,255,0.3); padding:6px 12px; border-radius:6px;">
						<i class="fa fa-sort-numeric-asc mr-1"></i> Sort by Priority
					</button>
					<button type="button" class="btn btn-xs font-weight-bold btn-reindex-priority" style="background:rgba(255,255,255,0.2); color:#ffffff; border:1px solid rgba(255,255,255,0.3); padding:6px 12px; border-radius:6px;" title="Renumber priorities sequentially from 1 to N">
						<i class="fa fa-list-ol mr-1"></i> Re-index
					</button>
					<div class="d-inline-flex p-1 rounded" style="background:rgba(255,255,255,0.2); border:1px solid rgba(255,255,255,0.3);">
						<button type="button" class="btn btn-xs btn-toggle-tab" data-tab="round_trips"
							style="padding:6px 14px; font-weight:700; border-radius:6px; transition:all 0.15s ease; ${is_rt ? 'background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.15); border:none;' : 'background:transparent; color:#ffffff; border:none;'}">
							<i class="fa fa-refresh mr-1"></i> Round Trips <span class="badge ml-1" style="background:${is_rt ? '#007fff' : 'rgba(255,255,255,0.3)'}; color:#ffffff;">${(frm.trip_rules_data.round_trips || []).length}</span>
						</button>
						<button type="button" class="btn btn-xs btn-toggle-tab" data-tab="per_legs"
							style="padding:6px 14px; font-weight:700; border-radius:6px; transition:all 0.15s ease; ${!is_rt ? 'background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.15); border:none;' : 'background:transparent; color:#ffffff; border:none;'}">
							<i class="fa fa-arrows-h mr-1"></i> Per Leg Rates <span class="badge ml-1" style="background:${!is_rt ? '#007fff' : 'rgba(255,255,255,0.3)'}; color:#ffffff;">${(frm.trip_rules_data.per_legs || []).length}</span>
						</button>
					</div>
				</div>
			</div>

			<!-- TAB 1: ROUND TRIPS -->
			<div class="pricing-tab-pane" id="pane-round-trips" style="display: ${is_rt ? 'block' : 'none'};">
				<div class="d-flex justify-content-between align-items-center mb-3 flex-wrap" style="gap:10px;">
					<div class="d-flex align-items-center" style="gap:10px; flex-grow:1; max-width:450px;">
						<div class="input-group input-group-sm">
							<div class="input-group-prepend">
								<span class="input-group-text" style="background:#ffffff; color:#64748b; border:1px solid #cbd5e1;"><i class="fa fa-search"></i></span>
							</div>
							<input type="text" id="pricing-rt-filter-box" class="form-control form-control-sm" placeholder="Search round trips across routes, names, priority, rates..." value="${frappe.utils.escape_html(frm._pricing_si_rt_search)}" style="background:#ffffff; color:#0f172a; border:1px solid #cbd5e1;" />
							<div class="input-group-append">
								<button class="btn btn-sm btn-light btn-clear-rt-search" type="button" style="display:${frm._pricing_si_rt_search ? 'block' : 'none'};"><i class="fa fa-times"></i></button>
							</div>
						</div>
					</div>
					<div class="d-flex" style="gap:6px;">
						<button type="button" class="btn btn-sm font-weight-bold" id="ui-btn-add-rt" style="background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.12); border:none;">
							<i class="fa fa-plus mr-1"></i> Add Round Trip
						</button>
						<button type="button" class="btn btn-sm font-weight-bold btn-danger" id="ui-btn-delete-all-rt" style="box-shadow:0 2px 4px rgba(0,0,0,0.12); border:none;">
							<i class="fa fa-trash-o mr-1"></i> Delete All
						</button>
					</div>
				</div>
				<div id="rt-cards-container">
					${round_trip_cards || '<div class="small p-4 rounded text-center" style="background:rgba(255,255,255,0.15); border:1.5px dashed rgba(255,255,255,0.4); color:#ffffff; font-weight:500;">No Round Trip rules configured for this invoice.</div>'}
				</div>
				<div id="rt-no-search-results" class="small p-4 rounded text-center" style="display:none; background:rgba(255,255,255,0.15); border:1.5px dashed rgba(255,255,255,0.4); color:#ffffff; font-weight:500;">
					No Round Trip rules match the search criteria.
				</div>
			</div>

			<!-- TAB 2: PER LEG -->
			<div class="pricing-tab-pane" id="pane-per-legs" style="display: ${!is_rt ? 'block' : 'none'};">
				<div class="d-flex justify-content-between align-items-center mb-3 flex-wrap" style="gap:10px;">
					<div class="d-flex align-items-center" style="gap:10px; flex-grow:1; max-width:450px;">
						<div class="input-group input-group-sm">
							<div class="input-group-prepend">
								<span class="input-group-text" style="background:#ffffff; color:#64748b; border:1px solid #cbd5e1;"><i class="fa fa-search"></i></span>
							</div>
							<input type="text" id="pricing-pl-filter-box" class="form-control form-control-sm" placeholder="Search per-leg rules across routes, names, priority, rates..." value="${frappe.utils.escape_html(frm._pricing_si_pl_search)}" style="background:#ffffff; color:#0f172a; border:1px solid #cbd5e1;" />
							<div class="input-group-append">
								<button class="btn btn-sm btn-light btn-clear-pl-search" type="button" style="display:${frm._pricing_si_pl_search ? 'block' : 'none'};"><i class="fa fa-times"></i></button>
							</div>
						</div>
					</div>
					<div class="d-flex" style="gap:6px;">
						<button type="button" class="btn btn-sm font-weight-bold" id="ui-btn-add-pl" style="background:#ffffff; color:#007fff; box-shadow:0 2px 4px rgba(0,0,0,0.12); border:none;">
							<i class="fa fa-plus mr-1"></i> Add Per Leg
						</button>
						<button type="button" class="btn btn-sm font-weight-bold btn-danger" id="ui-btn-delete-all-pl" style="box-shadow:0 2px 4px rgba(0,0,0,0.12); border:none;">
							<i class="fa fa-trash-o mr-1"></i> Delete All
						</button>
					</div>
				</div>
				${per_leg_rows ? `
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
				` : '<div class="small p-4 rounded text-center" style="background:rgba(255,255,255,0.15); border:1.5px dashed rgba(255,255,255,0.4); color:#ffffff; font-weight:500;">No Per Leg rules configured for this invoice.</div>'}
			</div>
		</div>
	`;

	field.$wrapper.html(wrapper_html);

	setup_pricing_drag_and_drop(frm, field.$wrapper);

	// Filtering
	function apply_rt_client_filter(query) {
		let q = (query || '').toLowerCase().trim();
		let cards = field.$wrapper.find('.draggable-rt-card');
		let visible_count = 0;

		cards.each(function () {
			let card_text = $(this).attr('data-search-text') || '';
			let match = !q || card_text.includes(q);
			$(this).toggle(match);
			if (match) visible_count++;
		});

		field.$wrapper.find('.btn-clear-rt-search').toggle(Boolean(q));
		if (cards.length > 0) {
			field.$wrapper.find('#rt-no-search-results').toggle(visible_count === 0);
		}
	}

	function apply_pl_client_filter(query) {
		let q = (query || '').toLowerCase().trim();
		let rows = field.$wrapper.find('.draggable-pl-row');
		let visible_count = 0;

		rows.each(function () {
			let row_text = $(this).attr('data-search-text') || '';
			let match = !q || row_text.includes(q);
			$(this).toggle(match);
			if (match) visible_count++;
		});

		field.$wrapper.find('.btn-clear-pl-search').toggle(Boolean(q));
		if (rows.length > 0) {
			field.$wrapper.find('#pl-no-search-results').toggle(visible_count === 0);
		}
	}

	if (frm._pricing_si_rt_search) apply_rt_client_filter(frm._pricing_si_rt_search);
	if (frm._pricing_si_pl_search) apply_pl_client_filter(frm._pricing_si_pl_search);

	field.$wrapper.find('#pricing-rt-filter-box').on('input', function () {
		frm._pricing_si_rt_search = $(this).val();
		apply_rt_client_filter(frm._pricing_si_rt_search);
	});

	field.$wrapper.find('.btn-clear-rt-search').on('click', function () {
		frm._pricing_si_rt_search = '';
		field.$wrapper.find('#pricing-rt-filter-box').val('');
		apply_rt_client_filter('');
	});

	field.$wrapper.find('#pricing-pl-filter-box').on('input', function () {
		frm._pricing_si_pl_search = $(this).val();
		apply_pl_client_filter(frm._pricing_si_pl_search);
	});

	field.$wrapper.find('.btn-clear-pl-search').on('click', function () {
		frm._pricing_si_pl_search = '';
		field.$wrapper.find('#pricing-pl-filter-box').val('');
		apply_pl_client_filter('');
	});

	field.$wrapper.find('#ui-btn-pull-record').on('click', () => {
		pull_project_records(frm);
	});

	field.$wrapper.find('#ui-btn-delete-all-rt').on('click', function () {
		let count = (frm.trip_rules_data.round_trips || []).length;
		if (!count) {
			frappe.msgprint(__('No Round Trip rules to delete.'));
			return;
		}

		frappe.confirm(
			__('Are you sure you want to delete all <b>{0}</b> Round Trip pricing rule(s)?', [count]),
			() => {
				frm.trip_rules_data.round_trips = [];
				sync_trip_rules_to_field(frm);
				render_sales_invoice_pricing_ui(frm);
				frappe.show_alert({ message: __('All Round Trip rules deleted.'), indicator: 'orange' });
			}
		);
	});

	field.$wrapper.find('#ui-btn-delete-all-pl').on('click', function () {
		let count = (frm.trip_rules_data.per_legs || []).length;
		if (!count) {
			frappe.msgprint(__('No Per Leg rules to delete.'));
			return;
		}

		frappe.confirm(
			__('Are you sure you want to delete all <b>{0}</b> Per Leg pricing rule(s)?', [count]),
			() => {
				frm.trip_rules_data.per_legs = [];
				sync_trip_rules_to_field(frm);
				render_sales_invoice_pricing_ui(frm);
				frappe.show_alert({ message: __('All Per Leg rules deleted.'), indicator: 'orange' });
			}
		);
	});

	field.$wrapper.find('.btn-reindex-priority').on('click', function () {
		const target_key = frm._active_si_pricing_tab === 'round_trips' ? 'round_trips' : 'per_legs';
		const list = frm.trip_rules_data[target_key] || [];

		list.sort((a, b) => (cint(a.priority) || 999) - (cint(b.priority) || 999));
		list.forEach((item, idx) => {
			item.priority = idx + 1;
		});

		sync_trip_rules_to_field(frm);
		render_sales_invoice_pricing_ui(frm);
		frappe.show_alert({ message: __('Priorities re-indexed sequentially (1 to {0})', [list.length]), indicator: 'green' });
	});

	field.$wrapper.find('.move-priority-btn').on('click', function () {
		const type = $(this).data('type');
		const idx = parseInt($(this).data('rule'));
		const dir = $(this).data('dir');
		const list = frm.trip_rules_data[type];

		if (!list || !list[idx]) return;

		let target_idx = dir === 'up' ? idx - 1 : idx + 1;
		if (target_idx < 0 || target_idx >= list.length) return;

		let moved_item = list.splice(idx, 1)[0];
		list.splice(target_idx, 0, moved_item);

		list.forEach((item, i) => {
			item.priority = i + 1;
		});

		sync_trip_rules_to_field(frm);
		render_sales_invoice_pricing_ui(frm);
	});

	function render_dropdown_items(query, container, onClick) {
		let q = (query || '').toLowerCase().trim();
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

		let items_html = filtered.map(r => `
			<div class="route-item px-2 py-1.5 text-dark small" style="cursor:pointer; border-bottom:1px solid #f1f5f9;"
				 data-id="${frappe.utils.escape_html(r.id)}"
				 data-loading="${frappe.utils.escape_html(r.loading)}"
				 data-offloading="${frappe.utils.escape_html(r.off_loading)}"
				 data-label="${frappe.utils.escape_html(r.label)}">
				<div class="font-weight-bold" style="color:#0f172a;">${frappe.utils.escape_html(r.label)}</div>
				${r.id !== r.label ? `<div class="text-secondary" style="font-size:10px;">${frappe.utils.escape_html(r.id)}</div>` : ''}
			</div>
		`).join('');

		container.html(items_html).show();
		container.find('.route-item')
			.hover(
				function () { $(this).css('background', '#f1f5f9'); },
				function () { $(this).css('background', '#ffffff'); }
			)
			.on('click', function () {
				onClick($(this));
				container.hide();
			});
	}

	$(document).off('click.siRouteDropdown').on('click.siRouteDropdown', (e) => {
		if (!$(e.target).closest('.rt-route-search-input, .rt-route-results-dropdown, .pl-route-search-input, .pl-route-results-dropdown').length) {
			field.$wrapper.find('.rt-route-results-dropdown, .pl-route-results-dropdown').hide();
		}
	});

	field.$wrapper.find('.rt-route-search-input').on('focus input', function () {
		let r_idx = $(this).data('rule');
		let dropdown = field.$wrapper.find(`.rt-route-results-dropdown[data-rule="${r_idx}"]`);
		let input = $(this);
		let hidden = field.$wrapper.find(`.rt-route-hidden-val[data-rule="${r_idx}"]`);

		render_dropdown_items(input.val(), dropdown, ($item) => {
			input.val($item.data('label'));
			hidden.val($item.data('id'))
				.data('loading', $item.data('loading'))
				.data('offloading', $item.data('offloading'));
		});
	});

	field.$wrapper.find('.pl-route-search-input').on('focus input', function () {
		let r_idx = $(this).data('rule');
		let dropdown = field.$wrapper.find(`.pl-route-results-dropdown[data-rule="${r_idx}"]`);
		let input = $(this);

		render_dropdown_items(input.val(), dropdown, ($item) => {
			input.val($item.data('label'));
			let leg_row = frm.trip_rules_data.per_legs[r_idx];
			leg_row.leg = $item.data('id');
			leg_row.loading = $item.data('loading') || '';
			leg_row.off_loading = $item.data('offloading') || '';
			leg_row.trip_name = generate_single_leg_name(leg_row, frm);

			sync_trip_rules_to_field(frm);
			render_sales_invoice_pricing_ui(frm);
		});
	});

	field.$wrapper.find('.btn-toggle-tab').on('click', function (e) {
		e.preventDefault();
		frm._active_si_pricing_tab = $(this).data('tab');
		render_sales_invoice_pricing_ui(frm);
	});

	field.$wrapper.find('.btn-sort-priority').on('click', function () {
		if (frm._active_si_pricing_tab === 'round_trips') {
			(frm.trip_rules_data.round_trips || []).sort(
				(a, b) => (cint(a.priority) || 999) - (cint(b.priority) || 999)
			);
		} else {
			(frm.trip_rules_data.per_legs || []).sort(
				(a, b) => (cint(a.priority) || 999) - (cint(b.priority) || 999)
			);
		}
		sync_trip_rules_to_field(frm);
		render_sales_invoice_pricing_ui(frm);
		frappe.show_alert({ message: __('Pricing rules sorted by priority'), indicator: 'green' });
	});

	field.$wrapper.find('.btn-import-pricing-excel').on('click', function () {
		open_pricing_excel_import_dialog(frm, frm._active_si_pricing_tab, routes, route_list);
	});

	field.$wrapper.find('.add-leg-to-rt-btn').on('click', function () {
		let r_idx = parseInt($(this).data('rule'));
		let hidden = field.$wrapper.find(`.rt-route-hidden-val[data-rule="${r_idx}"]`);
		let route_id = hidden.val();

		if (!route_id) {
			frappe.msgprint(__('Please search and select a Route Leg first.'));
			return;
		}

		let rule = frm.trip_rules_data.round_trips[r_idx];
		rule.legs.push({
			leg: route_id,
			loading: hidden.data('loading') || '',
			off_loading: hidden.data('offloading') || '',
			container_type: field.$wrapper.find(`.select-rt-ctype-picker[data-rule="${r_idx}"]`).val() || 'ALL',
			operation_type: field.$wrapper.find(`.select-rt-op-picker[data-rule="${r_idx}"]`).val() || 'Full Container',
			activity: field.$wrapper.find(`.select-rt-act-picker[data-rule="${r_idx}"]`).val() || 'Empty Collection'
		});

		rule.trip_name = generate_round_trip_name(rule.legs, frm);
		sync_trip_rules_to_field(frm);
		render_sales_invoice_pricing_ui(frm);
	});

	field.$wrapper.find('#ui-btn-add-rt').on('click', () => {
		const next_prio = (frm.trip_rules_data.round_trips || []).reduce(
			(max, r) => Math.max(max, cint(r.priority) || 0),
			0
		) + 1;

		frm.trip_rules_data.round_trips.push({
			trip_name: generate_round_trip_name([], frm),
			priority: next_prio,
			rate: 1000,
			uom: 'TRIP',
			legs: []
		});
		sync_trip_rules_to_field(frm);
		render_sales_invoice_pricing_ui(frm);
	});

	field.$wrapper.find('.delete-rt-btn').on('click', function () {
		let idx = parseInt($(this).data('rule'));
		frm.trip_rules_data.round_trips.splice(idx, 1);
		sync_trip_rules_to_field(frm);
		render_sales_invoice_pricing_ui(frm);
	});

	field.$wrapper.find('.remove-rt-leg-btn').on('click', function () {
		let r_idx = parseInt($(this).data('rule'));
		let l_idx = parseInt($(this).data('leg'));
		let rule = frm.trip_rules_data.round_trips[r_idx];

		rule.legs.splice(l_idx, 1);
		rule.trip_name = generate_round_trip_name(rule.legs, frm);
		sync_trip_rules_to_field(frm);
		render_sales_invoice_pricing_ui(frm);
	});

	field.$wrapper.find('.rt-name-input').on('change', function () {
		frm.trip_rules_data.round_trips[parseInt($(this).data('rule'))].trip_name = $(this).val();
		sync_trip_rules_to_field(frm);
	});

	field.$wrapper.find('.rt-priority-input').on('change', function () {
		let val = cint($(this).val());
		frm.trip_rules_data.round_trips[parseInt($(this).data('rule'))].priority = val > 0 ? val : 1;
		sync_trip_rules_to_field(frm);
	});

	field.$wrapper.find('.rt-rate-input').on('change', function () {
		frm.trip_rules_data.round_trips[parseInt($(this).data('rule'))].rate = flt($(this).val());
		sync_trip_rules_to_field(frm);
	});

	field.$wrapper.find('.rt-uom-input').on('change', function () {
		frm.trip_rules_data.round_trips[parseInt($(this).data('rule'))].uom = $(this).val();
		sync_trip_rules_to_field(frm);
	});

	field.$wrapper.find('#ui-btn-add-pl').on('click', () => {
		let default_leg = routes && routes.length > 0 ? routes[0] : null;
		const next_prio = (frm.trip_rules_data.per_legs || []).reduce(
			(max, r) => Math.max(max, cint(r.priority) || 0),
			0
		) + 1;

		let new_leg = {
			leg: default_leg ? default_leg.name : '',
			loading: default_leg ? (default_leg.loading || '') : '',
			off_loading: default_leg ? (default_leg.off_loading || '') : '',
			container_type: 'ALL',
			operation_type: 'Full Container',
			activity: 'Empty Collection',
			priority: next_prio,
			rate: 500,
			uom: 'Nos'
		};
		new_leg.trip_name = generate_single_leg_name(new_leg, frm);

		frm.trip_rules_data.per_legs.push(new_leg);
		sync_trip_rules_to_field(frm);
		render_sales_invoice_pricing_ui(frm);
	});

	field.$wrapper.find('.delete-pl-btn').on('click', function () {
		let idx = parseInt($(this).data('rule'));
		frm.trip_rules_data.per_legs.splice(idx, 1);
		sync_trip_rules_to_field(frm);
		render_sales_invoice_pricing_ui(frm);
	});

	field.$wrapper.find('.pl-ctype-select').on('change', function () {
		let idx = parseInt($(this).data('rule'));
		let leg_row = frm.trip_rules_data.per_legs[idx];
		leg_row.container_type = $(this).val();
		leg_row.trip_name = generate_single_leg_name(leg_row, frm);
		sync_trip_rules_to_field(frm);
		render_sales_invoice_pricing_ui(frm);
	});

	field.$wrapper.find('.pl-op-select').on('change', function () {
		let idx = parseInt($(this).data('rule'));
		let leg_row = frm.trip_rules_data.per_legs[idx];
		leg_row.operation_type = $(this).val();
		leg_row.trip_name = generate_single_leg_name(leg_row, frm);
		sync_trip_rules_to_field(frm);
		render_sales_invoice_pricing_ui(frm);
	});

	field.$wrapper.find('.pl-act-select').on('change', function () {
		frm.trip_rules_data.per_legs[parseInt($(this).data('rule'))].activity = $(this).val();
		sync_trip_rules_to_field(frm);
	});

	field.$wrapper.find('.pl-name-input').on('change', function () {
		frm.trip_rules_data.per_legs[parseInt($(this).data('rule'))].trip_name = $(this).val();
		sync_trip_rules_to_field(frm);
	});

	field.$wrapper.find('.pl-priority-input').on('change', function () {
		let val = cint($(this).val());
		frm.trip_rules_data.per_legs[parseInt($(this).data('rule'))].priority = val > 0 ? val : 1;
		sync_trip_rules_to_field(frm);
	});

	field.$wrapper.find('.pl-rate-input').on('change', function () {
		frm.trip_rules_data.per_legs[parseInt($(this).data('rule'))].rate = flt($(this).val());
		sync_trip_rules_to_field(frm);
	});

	field.$wrapper.find('.pl-uom-input').on('change', function () {
		frm.trip_rules_data.per_legs[parseInt($(this).data('rule'))].uom = $(this).val();
		sync_trip_rules_to_field(frm);
	});
}

function setup_pricing_drag_and_drop(frm, $wrapper) {
	let dragged_index = null;

	$wrapper.find('.draggable-rt-card').each(function () {
		const el = this;

		el.addEventListener('dragstart', function (e) {
			dragged_index = parseInt($(this).data('rule'));
			e.dataTransfer.effectAllowed = 'move';
			e.dataTransfer.setData('text/plain', dragged_index);
			$(this).css('opacity', '0.4');
		});

		el.addEventListener('dragend', function () {
			$(this).css('opacity', '1');
			$wrapper.find('.draggable-rt-card').css('border-top', '1px solid #cbd5e1');
		});

		el.addEventListener('dragover', function (e) {
			e.preventDefault();
			e.dataTransfer.dropEffect = 'move';
			$(this).css('border-top', '3px solid #007fff');
		});

		el.addEventListener('dragleave', function () {
			$(this).css('border-top', '1px solid #cbd5e1');
		});

		el.addEventListener('drop', function (e) {
			e.preventDefault();
			$(this).css('border-top', '1px solid #cbd5e1');
			let target_index = parseInt($(this).data('rule'));

			if (dragged_index !== null && dragged_index !== target_index) {
				let list = frm.trip_rules_data.round_trips;
				let moved_item = list.splice(dragged_index, 1)[0];
				list.splice(target_index, 0, moved_item);

				list.forEach((item, idx) => {
					item.priority = idx + 1;
				});

				sync_trip_rules_to_field(frm);
				render_sales_invoice_pricing_ui(frm);
				frappe.show_alert({
					message: __('Round trip moved to priority #{0}', [target_index + 1]),
					indicator: 'green'
				});
			}
		});
	});

	$wrapper.find('.draggable-pl-row').each(function () {
		const el = this;

		el.addEventListener('dragstart', function (e) {
			dragged_index = parseInt($(this).data('rule'));
			e.dataTransfer.effectAllowed = 'move';
			e.dataTransfer.setData('text/plain', dragged_index);
			$(this).css('opacity', '0.4');
		});

		el.addEventListener('dragend', function () {
			$(this).css('opacity', '1');
			$wrapper.find('.draggable-pl-row').css('border-top', '');
		});

		el.addEventListener('dragover', function (e) {
			e.preventDefault();
			e.dataTransfer.dropEffect = 'move';
			$(this).css('border-top', '3px solid #007fff');
		});

		el.addEventListener('dragleave', function () {
			$(this).css('border-top', '');
		});

		el.addEventListener('drop', function (e) {
			e.preventDefault();
			$(this).css('border-top', '');
			let target_index = parseInt($(this).data('rule'));

			if (dragged_index !== null && dragged_index !== target_index) {
				let list = frm.trip_rules_data.per_legs;
				let moved_item = list.splice(dragged_index, 1)[0];
				list.splice(target_index, 0, moved_item);

				list.forEach((item, idx) => {
					item.priority = idx + 1;
				});

				sync_trip_rules_to_field(frm);
				render_sales_invoice_pricing_ui(frm);
				frappe.show_alert({
					message: __('Per leg rule moved to priority #{0}', [target_index + 1]),
					indicator: 'green'
				});
			}
		});
	});
}

function open_pricing_excel_import_dialog(frm, active_tab, routes, route_list) {
	let parsed_rows = [];

	const d = new frappe.ui.Dialog({
		title: __('Import Trip Pricing Rules from Excel / CSV'),
		fields: [
			{
				label: __('Pricing Rule Category'),
				fieldname: 'target_category',
				fieldtype: 'Select',
				options: [
					{ label: __('Round Trip / Multi-Leg Combinations'), value: 'round_trips' },
					{ label: __('Per Leg Fallback Rates'), value: 'per_legs' }
				],
				default: active_tab === 'per_legs' ? 'per_legs' : 'round_trips'
			},
			{
				label: __('Import Mode'),
				fieldname: 'import_mode',
				fieldtype: 'Select',
				options: [
					{ label: __('Append to existing rules'), value: 'append' },
					{ label: __('Replace existing rules'), value: 'replace' }
				],
				default: 'append'
			},
			{ fieldname: 'template_actions_html', fieldtype: 'HTML' },
			{ fieldname: 'file_upload_html', fieldtype: 'HTML' },
			{ fieldname: 'preview_html', fieldtype: 'HTML' }
		],
		primary_action_label: __('Import Rules'),
		primary_action: () => {
			if (!parsed_rows || !parsed_rows.length) {
				frappe.msgprint(__('Please upload a valid Excel or CSV file first.'));
				return;
			}

			const values = d.get_values();
			const target = values.target_category;
			const is_replace = values.import_mode === 'replace';

			if (is_replace) {
				frm.trip_rules_data[target] = [];
			}

			let added_count = 0;

			if (target === 'round_trips') {
				let current_rt = null;

				parsed_rows.forEach((row) => {
					let sr_no = (row['Priority'] || row['priority'] || row['SR NO'] || row['Sr No'] || row['sr_no'] || row['Order'] || '').toString().trim();
					let item_name = (row['Item / Service Name'] || row['Trip Name'] || row['trip_name'] || '').toString().trim();
					let rate_raw = row['Rate (SAR)'] !== undefined && row['Rate (SAR)'] !== '' ? row['Rate (SAR)'] : (row['Rate'] !== undefined && row['Rate'] !== '' ? row['Rate'] : '');
					let route_leg_raw = (row['Route Leg'] || row['Route'] || row['leg'] || '').toString().trim();

					if (!route_leg_raw && !item_name && !rate_raw) return;

					let is_new_trip = sr_no !== '' || item_name !== '' || rate_raw !== '' || current_rt === null;

					let raw_ctype = (row['Container Type'] || row['container_type'] || 'ALL').toString().trim();
					let norm_ctype = raw_ctype.replace(/\s+/g, '').toUpperCase();
					if (!['20DC', '40DC', '20HC', '40HC', 'ALL'].includes(norm_ctype)) {
						norm_ctype = raw_ctype || 'ALL';
					}

					let op_type = (row['Operation Type'] || row['operation_type'] || 'Full Container').toString().trim();
					let activity = (row['Activity'] || row['activity'] || 'Empty Collection').toString().trim();
					let uom = (row['UOM'] || row['uom'] || 'TRIP').toString().trim();

					let matched = route_list.find(r =>
						r.id.toLowerCase() === route_leg_raw.toLowerCase() ||
						r.label.toLowerCase() === route_leg_raw.toLowerCase() ||
						(r.loading && r.off_loading && `${r.loading}/${r.off_loading}`.toLowerCase() === route_leg_raw.toLowerCase())
					);

					let loading = '';
					let offloading = '';
					if (matched) {
						loading = matched.loading || '';
						offloading = matched.off_loading || '';
					} else if (route_leg_raw.includes('/')) {
						let parts = route_leg_raw.split('/');
						loading = parts[0].trim();
						offloading = parts[1].trim();
					}

					let leg_obj = {
						leg: matched ? matched.id : route_leg_raw,
						loading: loading,
						off_loading: offloading,
						container_type: norm_ctype,
						operation_type: op_type,
						activity: activity
					};

					if (is_new_trip) {
						let existing_max_priority = (frm.trip_rules_data.round_trips || []).reduce(
							(m, r) => Math.max(m, cint(r.priority) || 0),
							0
						);
						let priority_val = cint(sr_no) > 0 ? cint(sr_no) : existing_max_priority + 1;
						let rate_val = flt(rate_raw) || 0;

						current_rt = {
							trip_name: item_name,
							priority: priority_val,
							rate: rate_val,
							uom: uom || 'TRIP',
							legs: []
						};

						if (route_leg_raw) {
							current_rt.legs.push(leg_obj);
						}

						frm.trip_rules_data.round_trips.push(current_rt);
						added_count++;
					} else if (current_rt && route_leg_raw) {
						current_rt.legs.push(leg_obj);
					}
				});

				frm.trip_rules_data.round_trips.forEach(rt => {
					if (!rt.trip_name && rt.legs && rt.legs.length) {
						rt.trip_name = generate_round_trip_name(rt.legs, frm);
					}
				});
			} else {
				parsed_rows.forEach((row) => {
					let raw_route = (row['Route Leg'] || row['Route'] || row['leg'] || '').toString().trim();
					if (!raw_route) return;

					let matched = route_list.find(r =>
						r.id.toLowerCase() === raw_route.toLowerCase() ||
						r.label.toLowerCase() === raw_route.toLowerCase() ||
						(r.loading && r.off_loading && `${r.loading}/${r.off_loading}`.toLowerCase() === raw_route.toLowerCase())
					);

					let loading = matched ? matched.loading : (raw_route.includes('/') ? raw_route.split('/')[0].trim() : (row['Loading'] || '').trim());
					let offloading = matched ? matched.off_loading : (raw_route.includes('/') ? raw_route.split('/')[1].trim() : (row['Off Loading'] || '').trim());

					let raw_ctype = (row['Container Type'] || row['container_type'] || 'ALL').toString().trim();
					let norm_ctype = raw_ctype.replace(/\s+/g, '').toUpperCase();
					if (!['20DC', '40DC', '20HC', '40HC', 'ALL'].includes(norm_ctype)) {
						norm_ctype = raw_ctype || 'ALL';
					}

					let existing_max_priority = (frm.trip_rules_data.per_legs || []).reduce(
						(m, r) => Math.max(m, cint(r.priority) || 0),
						0
					);
					let raw_prio = row['Priority'] || row['priority'] || row['SR NO'] || row['Sr No'] || row['sr_no'] || row['Order'];

					let new_leg = {
						leg: matched ? matched.id : raw_route,
						loading: loading,
						off_loading: offloading,
						container_type: norm_ctype,
						operation_type: (row['Operation Type'] || row['operation_type'] || 'Full Container').trim(),
						activity: (row['Activity'] || row['activity'] || 'Empty Collection').trim(),
						priority: cint(raw_prio) > 0 ? cint(raw_prio) : existing_max_priority + 1,
						rate: flt(row['Rate (SAR)'] || row['Rate'] || row['rate'] || 0),
						uom: (row['UOM'] || row['uom'] || 'Nos').trim()
					};

					new_leg.trip_name = (row['Item / Service Name'] || row['Trip Name'] || row['Item Name'] || '').trim() || generate_single_leg_name(new_leg, frm);

					frm.trip_rules_data.per_legs.push(new_leg);
					added_count++;
				});
			}

			sync_trip_rules_to_field(frm);
			render_sales_invoice_pricing_ui(frm);
			d.hide();

			frappe.show_alert({
				message: __('Successfully imported {0} pricing rule(s).', [added_count]),
				indicator: 'green'
			});
		}
	});

	function update_template_links() {
		let cat = d.get_value('target_category');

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
		d.get_field('template_actions_html').$wrapper.html(html);

		d.get_field('template_actions_html').$wrapper.find('.btn-dl-template-csv').on('click', () => {
			download_pricing_template(cat, 'csv', route_list);
		});
		d.get_field('template_actions_html').$wrapper.find('.btn-dl-template-xlsx').on('click', () => {
			download_pricing_template(cat, 'xlsx', route_list);
		});
	}

	function render_file_input() {
		let html = `
			<div class="form-group mb-2">
				<label class="control-label small font-weight-bold mb-1">Select Excel or CSV File (.xlsx, .xls, .csv)</label>
				<input type="file" id="pricing-import-file-elem" class="form-control" accept=".xlsx, .xls, .csv" style="padding:4px 6px; font-size:12px; height:auto;" />
			</div>
		`;
		d.get_field('file_upload_html').$wrapper.html(html);

		d.get_field('file_upload_html').$wrapper.find('#pricing-import-file-elem').on('change', function (e) {
			let file = e.target.files && e.target.files[0];
			if (!file) return;

			read_pricing_file(file, (err, rows) => {
				if (err) {
					frappe.msgprint({
						title: __('Import Error'),
						indicator: 'red',
						message: err.message
					});
					return;
				}
				parsed_rows = rows || [];
				render_preview(parsed_rows);
			});
		});
	}

	function render_preview(rows) {
		let $preview = d.get_field('preview_html').$wrapper;
		if (!rows || !rows.length) {
			$preview.html('');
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
							<tr>${headers.map(h => `<th style="padding:4px;">${frappe.utils.escape_html(h)}</th>`).join('')}</tr>
						</thead>
						<tbody>
							${sample_rows.map(r => `
								<tr>${headers.map(h => `<td style="padding:4px;">${frappe.utils.escape_html(r[h] !== undefined ? String(r[h]) : '')}</td>`).join('')}</tr>
							`).join('')}
						</tbody>
					</table>
				</div>
			</div>
		`;
		$preview.html(html);
	}

	d.fields_dict.target_category.$input.on('change', () => {
		update_template_links();
	});

	d.show();
	update_template_links();
	render_file_input();
}

function download_pricing_template(category, format, route_list) {
	let data = [];

	if (category === 'round_trips') {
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
				"UOM": "TRIP"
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
				"UOM": "TRIP"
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
				"UOM": "TRIP"
			}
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
				"UOM": "Nos"
			}
		];
	}

	let filename = `${category}_pricing_template`;

	if (format === 'xlsx' && window.XLSX) {
		let ws = XLSX.utils.json_to_sheet(data);
		let wb = XLSX.utils.book_new();
		XLSX.utils.book_append_sheet(wb, ws, 'Pricing_Rules');
		XLSX.writeFile(wb, `${filename}.xlsx`);
	} else {
		let headers = Object.keys(data[0]);
		let csv_lines = [headers.join(',')];

		data.forEach((row) => {
			let line = headers.map(h => `"${(row[h] !== undefined ? row[h] : '').toString().replace(/"/g, '""')}"`).join(',');
			csv_lines.push(line);
		});

		let blob = new Blob([csv_lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
		let link = document.createElement('a');
		link.href = URL.createObjectURL(blob);
		link.download = `${filename}.csv`;
		document.body.appendChild(link);
		link.click();
		document.body.removeChild(link);
	}
}

function read_pricing_file(file, callback) {
	let is_excel = file.name.endsWith('.xlsx') || file.name.endsWith('.xls');
	let reader = new FileReader();

	if (is_excel) {
		reader.onload = function (e) {
			let data = new Uint8Array(e.target.result);

			function process_sheet() {
				try {
					let workbook = XLSX.read(data, { type: 'array' });
					let first_sheet = workbook.SheetNames[0];
					let rows = XLSX.utils.sheet_to_json(workbook.Sheets[first_sheet], { defval: '' });
					callback(null, rows);
				} catch (err) {
					callback(err);
				}
			}

			if (window.XLSX) {
				process_sheet();
			} else if (frappe.require) {
				frappe.require('/assets/frappe/js/lib/xlsx.full.min.js', () => {
					if (window.XLSX) {
						process_sheet();
					} else {
						callback(new Error(__('SheetJS library not available. Please upload as CSV.')));
					}
				});
			} else {
				callback(new Error(__('Excel parser unavailable. Please upload as CSV.')));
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
	let lines = text.split(/\r\n|\n/).filter(l => l.trim().length > 0);
	if (!lines.length) return [];

	function parse_line(line) {
		let entries = [];
		let inside_quote = false;
		let entry = '';
		for (let i = 0; i < line.length; i++) {
			let c = line[i];
			if (c === '"') {
				if (inside_quote && line[i + 1] === '"') {
					entry += '"';
					i++;
				} else {
					inside_quote = !inside_quote;
				}
			} else if (c === ',' && !inside_quote) {
				entries.push(entry.trim());
				entry = '';
			} else {
				entry += c;
			}
		}
		entries.push(entry.trim());
		return entries;
	}

	let headers = parse_line(lines[0]).map(h => h.replace(/^["']|["']$/g, '').trim());
	let result = [];
	for (let i = 1; i < lines.length; i++) {
		let vals = parse_line(lines[i]);
		if (vals.length === 1 && !vals[0]) continue;
		let obj = {};
		headers.forEach((h, idx) => {
			let val = vals[idx] !== undefined ? vals[idx].replace(/^["']|["']$/g, '').trim() : '';
			obj[h] = val;
		});
		result.push(obj);
	}
	return result;
}

function show_waybill_selector_dialog(frm) {
	// 1. Date filters default strictly to empty unless explicitly specified
	let default_from = frm.doc.custom_from_date_search || '';
	let default_to = frm.doc.custom_to_date_search || '';
	let default_vessel_from = frm.doc.custom_vessel_departure_from_date || '';
	let default_vessel_to = frm.doc.custom_vessel_departure_to_date || '';
	let default_order_no = frm.doc.custom_order_no || '';

	let d = new frappe.ui.Dialog({
		title: __('Select Project Waybills'),
		size: 'large',
		fields: [
			{ fieldname: 'customer', label: __('Customer'), fieldtype: 'Link', options: 'Customer', default: frm.doc.customer, read_only: 1 },
			{ fieldname: 'project', label: __('Project'), fieldtype: 'Link', options: 'Project', default: frm.doc.project, read_only: 1 },
			{ fieldname: 'cb1', fieldtype: 'Column Break' },
			{ fieldname: 'from_date', label: __('Posting From Date'), fieldtype: 'Date', default: default_from, onchange: () => load_waybills() },
			{ fieldname: 'to_date', label: __('Posting To Date'), fieldtype: 'Date', default: default_to, onchange: () => load_waybills() },
			{ fieldname: 'sb_vessel', fieldtype: 'Section Break', label: __('Vessel Departure Date Filter (Optional)') },
			{ fieldname: 'vessel_departure_from_date', label: __('Vessel Departure From Date'), fieldtype: 'Date', default: default_vessel_from, onchange: () => load_waybills() },
			{ fieldname: 'cb2', fieldtype: 'Column Break' },
			{ fieldname: 'vessel_departure_to_date', label: __('Vessel Departure To Date'), fieldtype: 'Date', default: default_vessel_to, onchange: () => load_waybills() },
			{ fieldname: 'sb_orders', fieldtype: 'Section Break', label: __('Customer PO Multi-Search') },
			{
				fieldname: 'custom_order_no',
				label: __('Customer POs (Comma, Space, or Newline)'),
				fieldtype: 'Small Text',
				default: default_order_no,
				placeholder: __('Paste or type Customer POs, e.g.:\n809314430\n809314431')
			},
			{ fieldname: 'sb_opt', fieldtype: 'Section Break' },
			{ fieldname: 'fetch_automatically', label: __('Fetch Automatically'), fieldtype: 'Check', default: 0 },
			{ fieldname: 'include_non_delivered', label: __('Include Status other than Delivered'), fieldtype: 'Check', default: 0, onchange: () => load_waybills() },
			{ fieldname: 'sb_list', fieldtype: 'Section Break', label: __('Available Waybills') },
			{ fieldname: 'search_term', label: __('Filter Table Results'), fieldtype: 'Data', placeholder: __('Type to filter listed rows...'), onchange: () => filter_table() },
			{ fieldname: 'waybills_html', fieldtype: 'HTML' }
		],
		primary_action_label: __('Get Items'),
		primary_action(values) {
			let selected_waybills = [];
			if (!values.fetch_automatically) {
				d.$wrapper.find('.wb-select:checked').each(function() {
					selected_waybills.push($(this).data('name'));
				});
				if (!selected_waybills.length) {
					frappe.msgprint(__('Select at least one Project Waybill or enable Fetch Automatically.'));
					return;
				}
			}

			frappe.call({
				method: 'fleeto.api.sales_invoice.get_items_from_waybills_ui',
				args: {
					customer: values.customer,
					project: values.project,
					from_date: values.from_date || null,
					to_date: values.to_date || null,
					vessel_departure_from_date: values.vessel_departure_from_date || null,
					vessel_departure_to_date: values.vessel_departure_to_date || null,
					order_numbers: values.custom_order_no || null,
					waybills: selected_waybills,
					fetch_automatically: values.fetch_automatically ? 1 : 0,
					include_non_delivered: values.include_non_delivered ? 1 : 0,
					trip_config: frm.trip_rules_data || { round_trips: [], per_legs: [] }
				},
				freeze: true,
				freeze_message: __('Processing journeys and populating invoice items...'),
				callback: async function(r) {
					if (r.message && r.message.status === 'success') {
						let items = r.message.items || [];

						if (!items.length) {
							frappe.msgprint(__('No items matched the selected waybills with your configured criteria.'));
							return;
						}

						frm.clear_table('items');

						for (let row of items) {
							let child = frm.add_child('items');

							await frappe.model.set_value(child.doctype, child.name, 'item_code', row.item_code);
							await frappe.model.set_value(child.doctype, child.name, 'qty', row.qty);
							await frappe.model.set_value(child.doctype, child.name, 'rate', row.rate);
							await frappe.model.set_value(child.doctype, child.name, 'price_list_rate', row.rate);
							await frappe.model.set_value(child.doctype, child.name, 'amount', flt(row.qty) * flt(row.rate));

							if (row.uom) {
								await frappe.model.set_value(child.doctype, child.name, 'uom', row.uom);
							}
							if (row.custom_waybills) {
								await frappe.model.set_value(child.doctype, child.name, 'custom_waybills', row.custom_waybills);
							}
						}

						frm.refresh_field('items');
						d.hide();

						frm._waybill_details_cache = r.message.waybill_details || {};
						render_waybill_details_html(frm);

						frappe.show_alert({
							message: __('{0} Items populated with custom rates.', [items.length]),
							indicator: 'green'
						});
					}
				}
			});
		}
	});

	let records = [];

	function load_waybills() {
		d.fields_dict.waybills_html.$wrapper.html(
			'<div class="text-center p-3 text-muted"><i class="fa fa-spinner fa-spin"></i> Finding Project Waybills...</div>'
		);
		frappe.call({
			method: 'fleeto.api.sales_invoice.get_waybills_for_invoice_dialog_ui',
			args: {
				customer: frm.doc.customer,
				project: frm.doc.project,
				from_date: d.get_value('from_date') || null,
				to_date: d.get_value('to_date') || null,
				vessel_departure_from_date: d.get_value('vessel_departure_from_date') || null,
				vessel_departure_to_date: d.get_value('vessel_departure_to_date') || null,
				order_numbers: d.get_value('custom_order_no') || null,
				include_non_delivered: d.get_value('include_non_delivered') ? 1 : 0,
				trip_config: frm.trip_rules_data || { round_trips: [], per_legs: [] }
			},
			callback: function(r) {
				records = r.message || [];
				render_table(records);
			}
		});
	}

	function render_table(list) {
		let html = `
			<div style="max-height: 250px; overflow-y: auto; border: 1px solid var(--border-color, #d1d8dd); border-radius: 4px;">
				<table class="table table-bordered table-sm table-hover mb-0">
					<thead style="position: sticky; top: 0; background: var(--bg-light-gray, #f8f9fa); z-index: 1;">
						<tr>
							<th width="35" class="text-center"><input type="checkbox" id="check-all-wbs"></th>
							<th>${__('Waybill')}</th>
							<th>${__('Customer PO')}</th>
							<th>${__('Booking No')}</th>
							<th>${__('Posting Date')}</th>
							<th>${__('Status')}</th>
						</tr>
					</thead>
					<tbody>
		`;
		if (!list.length) {
			html += `<tr><td colspan="6" class="text-center text-muted p-2">${__('No Project Waybills matched the filters/configured criteria')}</td></tr>`;
		} else {
			list.forEach(row => {
				let pill = row.status === 'Delivered' ? 'green' : 'orange';
				html += `
					<tr>
						<td class="text-center"><input type="checkbox" class="wb-select" data-name="${frappe.utils.escape_html(row.name)}"></td>
						<td><strong>${frappe.utils.escape_html(row.name)}</strong></td>
						<td><span class="text-primary font-weight-bold">${frappe.utils.escape_html(row.customer_po || '-')}</span></td>
						<td>${frappe.utils.escape_html(row.booking_number || '-')}</td>
						<td>${frappe.datetime.str_to_user(row.posting_date) || '-'}</td>
						<td><span class="indicator-pill ${pill}">${frappe.utils.escape_html(row.status || '')}</span></td>
					</tr>
				`;
			});
		}
		html += `</tbody></table></div>`;
		d.fields_dict.waybills_html.$wrapper.html(html);

		d.$wrapper.find('#check-all-wbs').on('change', function() {
			d.$wrapper.find('.wb-select').prop('checked', $(this).is(':checked'));
		});
	}

	function filter_table() {
		let term = (d.get_value('search_term') || '').toLowerCase().trim();
		let filtered = !term ? records : records.filter(w =>
			(w.name && w.name.toLowerCase().includes(term)) ||
			(w.customer_po && w.customer_po.toLowerCase().includes(term)) ||
			(w.booking_number && w.booking_number.toLowerCase().includes(term)) ||
			(w.operation_type && w.operation_type.toLowerCase().includes(term))
		);
		render_table(filtered);
	}

	d.show();

	// Debounced instant search as user types or pastes multiple values
	let debounce_timer = null;
	d.fields_dict.custom_order_no.$input.on('input change paste', function() {
		clearTimeout(debounce_timer);
		debounce_timer = setTimeout(() => {
			load_waybills();
		}, 350);
	});

	load_waybills();
}

function render_waybill_details_html(frm) {
	let field = frm.fields_dict.custom_waybill_details;
	if (!field) return;

	let items = (frm.doc.items || []).filter(it => it.custom_waybills);

	if (!items.length) {
		field.$wrapper.html(`
			<div class="py-1 px-2 text-muted small text-center" style="background:#f8fafc; border:1px dashed #cbd5e1; border-radius:4px; font-size:11px;">
				<i class="fa fa-info-circle mr-1"></i> No waybills linked to invoice items.
			</div>
		`);
		return;
	}

	let cache = frm._waybill_details_cache || {};

	let combined_rows = items.map((it, idx) => {
		let raw_tokens = (it.custom_waybills || '').split(',').map(t => t.trim()).filter(Boolean);

		let waybill_links = [];
		let booking_links = [];
		let seen_bookings = new Set();

		raw_tokens.forEach(token => {
			let bare_wb = token.replace(/\s*\(.*?\)/, '').trim();

			let booking_match = token.match(/\((.*?)\)/);
			let booking_no = booking_match ? booking_match[1].trim() : '';

			if (!booking_no && cache[bare_wb] && cache[bare_wb].booking_number) {
				booking_no = cache[bare_wb].booking_number;
			}

			if (bare_wb) {
				waybill_links.push(`
					<a href="/app/project-waybill/${encodeURIComponent(bare_wb)}" 
					   target="_blank" 
					   class="badge badge-light border text-monospace mr-1" 
					   style="font-size:10px; padding:3px 6px; background:#f1f5f9; color:#2563eb; text-decoration:none; font-weight:600;">
					   ${frappe.utils.escape_html(bare_wb)}
					</a>
				`);
			}

			if (booking_no && !seen_bookings.has(booking_no)) {
				seen_bookings.add(booking_no);
				let booking_route = booking_no.startsWith('SAL-ORD') 
					? `/app/sales-order/${encodeURIComponent(booking_no)}` 
					: `/app/booking/${encodeURIComponent(booking_no)}`;

				booking_links.push(`
					<a href="${booking_route}" 
					   target="_blank" 
					   class="badge badge-light border text-monospace mr-1" 
					   style="font-size:10px; padding:3px 6px; background:#f8fafc; color:#0f766e; text-decoration:none; font-weight:600;">
					   ${frappe.utils.escape_html(booking_no)}
					</a>
				`);
			}
		});

		let title = it.item_name && it.item_name !== it.item_code 
			? `${frappe.utils.escape_html(it.item_code)} <span class="text-muted">(${frappe.utils.escape_html(it.item_name)})</span>` 
			: frappe.utils.escape_html(it.item_code);

		return `
			<tr style="line-height:1.3; font-size:11px;">
				<td class="text-muted text-center" style="padding:5px 8px; width:35px; vertical-align:middle;">${idx + 1}</td>
				<td class="text-truncate" style="padding:5px 8px; width:35%; vertical-align:middle;" title="${frappe.utils.escape_html(it.item_code)}">
					<strong>${title}</strong>
				</td>
				<td style="padding:5px 8px; width:30%; vertical-align:middle; white-space:normal;">
					${waybill_links.join('') || '-'}
				</td>
				<td style="padding:5px 8px; width:30%; vertical-align:middle; white-space:normal;">
					${booking_links.join('') || '-'}
				</td>
			</tr>
		`;
	}).join('');

	let wrapper_html = `
		<div style="background:#ffffff; border:1px solid #e2e8f0; border-radius:6px; padding:6px; font-size:11px;">
			<div class="table-responsive" style="border:1px solid #e2e8f0; border-radius:4px; max-height:220px; overflow-y:auto;">
				<table class="table table-sm table-hover mb-0" style="table-layout:fixed; width:100%;">
					<thead class="thead-light" style="position:sticky; top:0; z-index:1; font-size:10px; text-transform:uppercase;">
						<tr>
							<th class="text-center" style="padding:6px 8px; width:35px;">#</th>
							<th style="padding:6px 8px; width:35%;">Item</th>
							<th style="padding:6px 8px; width:30%;">Waybill</th>
							<th style="padding:6px 8px; width:30%;">Booking No</th>
						</tr>
					</thead>
					<tbody>${combined_rows}</tbody>
				</table>
			</div>
		</div>
	`;

	field.$wrapper.html(wrapper_html);
}