// // Copyright (c) 2026, 2030ERP and contributors
// // For license information, please see license.txt

// frappe.query_reports["Fleet Report"] = {
// 	filters: [
// 		{
// 			fieldname: "from_date",
// 			label: __("From Date"),
// 			fieldtype: "Date",
// 			default: frappe.datetime.add_days(frappe.datetime.get_today(), -30),
// 		},
// 		{
// 			fieldname: "to_date",
// 			label: __("To Date"),
// 			fieldtype: "Date",
// 			default: frappe.datetime.get_today(),
// 		},
// 		{
// 			fieldname: "company",
// 			label: __("Company"),
// 			fieldtype: "Link",
// 			options: "Company",
// 			default: frappe.defaults.get_user_default("Company"),
// 		},
// 		{
// 			fieldname: "customer",
// 			label: __("Customer"),
// 			fieldtype: "MultiSelectList",
// 			get_data: function (txt) {
// 				return frappe.db.get_link_options("Customer", txt);
// 			},
// 		},
// 		{
// 			fieldname: "project_type",
// 			label: __("Project Type"),
// 			fieldtype: "Link",
// 			options: "Project Type",
// 		},
// 		{
// 			fieldname: "projects",
// 			label: __("Project"),
// 			fieldtype: "MultiSelectList",
// 			get_data: function (txt) {
// 				return frappe.db.get_link_options("Project", txt);
// 			},
// 		},
// 		{
// 			fieldname: "vehicle",
// 			label: __("Vehicle (Picker)"),
// 			fieldtype: "MultiSelectList",
// 			get_data: function (txt) {
// 				return frappe.db.get_link_options("Vehicle", txt);
// 			},
// 		},
// 		{
// 			fieldname: "vehicle_bulk",
// 			label: __("Paste Vehicles / Plates"),
// 			fieldtype: "Small Text",
// 			placeholder: __("Paste comma-separated, newlines, or space-separated plates (e.g., 7875 XSA, 5003 XSA, 9972 RSA)"),
// 		},
// 		{
// 			fieldname: "driver",
// 			label: __("Driver"),
// 			fieldtype: "MultiSelectList",
// 			get_data: function (txt) {
// 				return frappe.db.get_link_options("Driver", txt);
// 			},
// 		},
// 		{
// 			fieldname: "transporter",
// 			label: __("Transporter"),
// 			fieldtype: "MultiSelectList",
// 			get_data: function (txt) {
// 				return frappe.db.get_link_options("Supplier", txt);
// 			},
// 		},
// 		{
// 			fieldname: "booking_number",
// 			label: __("Booking Number"),
// 			fieldtype: "MultiSelectList",
// 			get_data: function (txt) {
// 				return frappe.db.get_link_options("Sales Order", txt);
// 			},
// 		},
// 		{
// 			fieldname: "activity",
// 			label: __("Activity"),
// 			fieldtype: "MultiSelectList",
// 			get_data: function (txt) {
// 				const options = [
// 					"Empty Collection",
// 					"Empty Delivery",
// 					"Full Receive",
// 					"Full Collection",
// 					"Full Delivery",
// 					"Port Shuttling",
// 					"Outbound",
// 				];
// 				return options
// 					.filter((o) => o.toLowerCase().includes((txt || "").toLowerCase()))
// 					.map((o) => ({ value: o, description: "" }));
// 			},
// 		},
// 		{
// 			fieldname: "pricing_rule",
// 			label: __("Pricing Rule"),
// 			fieldtype: "MultiSelectList",
// 			get_data: function (txt) {
// 				return frappe.db.get_link_options("Operation Pricing Rule Template", txt);
// 			},
// 		},
// 		{
// 			fieldname: "created_by",
// 			label: __("Created By"),
// 			fieldtype: "Link",
// 			options: "User",
// 		},
// 		{
// 			fieldname: "order_cr_number",
// 			label: __("Order / CR Number"),
// 			fieldtype: "Data",
// 		},
// 		{
// 			fieldname: "delivery_number",
// 			label: __("Delivery Number"),
// 			fieldtype: "Data",
// 		},
// 		{
// 			fieldname: "shipment_number",
// 			label: __("Shipment Number"),
// 			fieldtype: "Data",
// 		},
// 		{
// 			fieldname: "material",
// 			label: __("Material"),
// 			fieldtype: "Data",
// 		},
// 		{
// 			fieldname: "material_movement",
// 			label: __("Material Movement"),
// 			fieldtype: "Select",
// 			options: "\nMaterial-In\nMaterial-Out",
// 		},
// 		{
// 			fieldname: "status",
// 			label: __("Status"),
// 			fieldtype: "MultiSelectList",
// 			get_data: function (txt) {
// 				const options = ["Create", "Loading", "Leave", "Arrive", "Delivered", "Canceled"];
// 				return options
// 					.filter((o) => o.toLowerCase().includes((txt || "").toLowerCase()))
// 					.map((o) => ({ value: o, description: "" }));
// 			},
// 		},
// 	],

// 	formatter: function (value, row, column, data, default_formatter) {
// 		value = default_formatter(value, row, column, data);

// 		if (column.fieldname === "status" && data) {
// 			const status = data.status || "";
// 			const styleMap = {
// 				Create: "background:#f1f5f9; color:#475569; border:1px solid #cbd5e1;",
// 				Loading: "background:#eff6ff; color:#1d4ed8; border:1px solid #bfdbfe;",
// 				Leave: "background:#fffbeb; color:#b45309; border:1px solid #fde68a;",
// 				Arrive: "background:#f0fdfa; color:#0f766e; border:1px solid #99f6e4;",
// 				Delivered: "background:#f0fdf4; color:#15803d; border:1px solid #bbf7d0;",
// 				Canceled: "background:#fef2f2; color:#b91c1c; border:1px solid #fecaca;",
// 			};
// 			const style = styleMap[status] || "background:#f8fafc; color:#64748b;";
// 			return `<span style="display:inline-block; padding:2px 8px; border-radius:12px; font-size:11px; font-weight:600; text-transform:uppercase; letter-spacing:0.3px; ${style}">${status}</span>`;
// 		}

// 		if (column.fieldname === "material_movement" && data && data.material_movement) {
// 			const isOut = data.material_movement === "Material-Out";
// 			const bg = isOut ? "#fef3c7" : "#e0e7ff";
// 			const fg = isOut ? "#92400e" : "#3730a3";
// 			return `<span style="background:${bg}; color:${fg}; padding:2px 6px; border-radius:4px; font-size:11px; font-weight:500;">${data.material_movement}</span>`;
// 		}

// 		if (column.fieldname === "container_number" && data && data.container_number) {
// 			return `<span style="font-family:monospace; font-size:11px; background:#f1f5f9; padding:2px 5px; border-radius:3px; color:#334155;">${data.container_number}</span>`;
// 		}

// 		if (column.fieldname === "waybill_number" && data) {
// 			return `<span style="font-weight:600; color:#2563eb;">${data.waybill_number}</span>`;
// 		}

// 		return value;
// 	},

// 	onload: function (report) {
// 		inject_custom_styles();
// 		build_fleet_dashboard(report);
// 		setup_column_picker_button(report);
// 	},

// 	after_datatable_render: function () {
// 		const report = frappe.query_report;
// 		refresh_fleet_dashboard(report);
// 	},
// };

// const FLEET_REPORT_METHOD =
// 	"fleeto.fleeto.report.fleet_report.fleet_report.get_dashboard_summary";

// function inject_custom_styles() {
// 	if ($("#pfd-custom-styles").length) return;
// 	$("head").append(`
// 		<style id="pfd-custom-styles">
// 			.pfd-container {
// 				font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
// 				padding: 12px 0 20px;
// 			}
// 			.pfd-section-header {
// 				font-size: 13px;
// 				font-weight: 700;
// 				color: var(--text-muted, #64748b);
// 				letter-spacing: 0.5px;
// 				text-transform: uppercase;
// 				margin: 0 0 10px;
// 				display: flex;
// 				align-items: center;
// 				gap: 8px;
// 			}
// 			.pfd-card-interactive {
// 				background: #ffffff;
// 				border: 1px solid #e2e8f0;
// 				border-radius: 10px;
// 				padding: 12px 14px;
// 				cursor: pointer;
// 				transition: all 0.18s cubic-bezier(0.16, 1, 0.3, 1);
// 				box-shadow: 0 1px 2px rgba(0,0,0,0.03);
// 				display: flex;
// 				flex-direction: column;
// 				justify-content: space-between;
// 			}
// 			.pfd-card-interactive:hover {
// 				transform: translateY(-2px);
// 				box-shadow: 0 6px 16px rgba(0,0,0,0.06);
// 				border-color: #cbd5e1;
// 			}
// 			.pfd-card-val {
// 				font-size: 24px;
// 				font-weight: 700;
// 				color: #0f172a;
// 				line-height: 1.1;
// 			}
// 			.pfd-card-label {
// 				font-size: 12px;
// 				color: #64748b;
// 				margin-top: 4px;
// 				font-weight: 500;
// 			}
// 			.pfd-stage-bar {
// 				display: flex;
// 				border-radius: 8px;
// 				overflow: hidden;
// 				box-shadow: 0 1px 3px rgba(0,0,0,0.05);
// 			}
// 			.pfd-stage-item {
// 				padding: 10px 12px;
// 				color: #fff;
// 				display: flex;
// 				flex-direction: column;
// 				justify-content: center;
// 				transition: opacity 0.15s;
// 			}
// 			.pfd-stage-item:hover {
// 				opacity: 0.92;
// 			}
// 			.pfd-user-chip {
// 				display: inline-flex;
// 				align-items: center;
// 				gap: 6px;
// 				background: #f8fafc;
// 				border: 1px solid #e2e8f0;
// 				border-radius: 20px;
// 				padding: 4px 10px 4px 8px;
// 				font-size: 12px;
// 				color: #334155;
// 				cursor: pointer;
// 				transition: all 0.15s;
// 			}
// 			.pfd-user-chip:hover {
// 				background: #edf2f7;
// 				border-color: #cbd5e1;
// 			}
// 			.pfd-user-badge {
// 				background: #2563eb;
// 				color: #ffffff;
// 				font-size: 11px;
// 				font-weight: 700;
// 				border-radius: 10px;
// 				padding: 1px 6px;
// 			}
// 		</style>
// 	`);
// }

// function build_fleet_dashboard(report) {
// 	if (report.page.main.find(".pfd-dashboard").length) {
// 		refresh_fleet_dashboard(report);
// 		return;
// 	}

// 	const $dash =$(`
// 		<div class="pfd-dashboard pfd-container">
// 			<div class="pfd-section-header">
// 				<span>Trip Status Overview</span>
// 				<span style="font-size:11px; font-weight:400; text-transform:none; color:var(--text-muted);">(Click any card to filter rows)</span>
// 			</div>
// 			<div class="pfd-trip-cards" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(140px, 1fr)); gap:12px; margin-bottom:20px;"></div>

// 			<div style="display:grid; grid-template-columns: 2fr 1fr; gap:16px; margin-bottom:20px;">
// 				<div style="background:#ffffff; border:1px solid #e2e8f0; border-radius:10px; padding:16px;">
// 					<div class="pfd-section-header" style="margin-bottom:12px;">Trip Pipeline Progression</div>
// 					<div class="pfd-pipeline"></div>
// 				</div>
// 				<div style="background:#ffffff; border:1px solid #e2e8f0; border-radius:10px; padding:16px;">
// 					<div class="pfd-section-header" style="margin-bottom:8px;">Fleet Utilization</div>
// 					<div class="pfd-donut" style="display:flex; align-items:center; justify-content:space-around;"></div>
// 				</div>
// 			</div>

// 			<div class="pfd-section-header">Active Fleet vs Available</div>
// 			<div class="pfd-fleet-cards" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(140px, 1fr)); gap:12px; margin-bottom:20px;"></div>

// 			<div class="pfd-section-header">Waybills by Creator</div>
// 			<div class="pfd-created-by" style="display:flex; flex-wrap:wrap; gap:8px; margin-bottom:12px;"></div>
// 		</div>
// 	`);

// 	const $reportWrapper = report.page.main.find(".report-wrapper").first();
// 	if ($reportWrapper.length) {
// 		$dash.insertBefore($reportWrapper);
// 	} else {
// 		$dash.prependTo(report.page.main);
// 	}

// 	report._pfd = {
// 		$trip:$dash.find(".pfd-trip-cards"),
// 		$fleet:$dash.find(".pfd-fleet-cards"),
// 		$pipeline:$dash.find(".pfd-pipeline"),
// 		$donut:$dash.find(".pfd-donut"),
// 		$createdBy:$dash.find(".pfd-created-by"),
// 	};

// 	refresh_fleet_dashboard(report);
// }

// function refresh_fleet_dashboard(report) {
// 	if (!report._pfd) return;
// 	const filters = report.get_values ? report.get_values(true) : report.get_filter_values(true);
// 	frappe.call({
// 		method: FLEET_REPORT_METHOD,
// 		args: { filters: filters },
// 		callback: (r) => {
// 			if (!r.message) return;
// 			render_trip_cards(report, r.message);
// 			render_pipeline_bar(report, r.message);
// 			render_fleet_cards(report, r.message);
// 			render_donut_chart(report, r.message);
// 			render_creator_chips(report, r.message);
// 		},
// 	});
// }

// function render_trip_cards(report, d) {
// 	const $c = report._pfd.$trip;
// 	$c.empty();

// 	const cards = [
// 		{ label: __("Total Trips"), val: d.total_trips, accent: "#2563eb", filter: [] },
// 		{ label: __("Ready to Dispatch"), val: d.ready_to_dispatch, accent: "#0284c7", filter: ["Create", "Loading"] },
// 		{ label: __("In Transit"), val: d.in_transit, accent: "#d97706", filter: ["Leave"] },
// 		{ label: __("At Site"), val: d.at_site, accent: "#0d9488", filter: ["Arrive"] },
// 		{ label: __("Delivered"), val: d.delivered, accent: "#16a34a", filter: ["Delivered"] },
// 		{ label: __("Pending"), val: d.pending_trips, accent: "#dc2626", filter: ["Create", "Loading", "Leave", "Arrive"] },
// 	];

// 	cards.forEach((item) => {
// 		const $card =$(`
// 			<div class="pfd-card-interactive" style="border-top: 3px solid ${item.accent};">
// 				<div>
// 					<div class="pfd-card-val">${item.val}</div>
// 					<div class="pfd-card-label">${item.label}</div>
// 				</div>
// 			</div>
// 		`);
// 		$card.on("click", () => report.set_filter_value("status", item.filter));
// 		$c.append($card);
// 	});
// }

// function render_pipeline_bar(report, d) {
// 	const $p = report._pfd.$pipeline;
// 	$p.empty();
// 	const stages = d.pipeline || [];
// 	const colors = ["#94a3b8", "#3b82f6", "#f59e0b", "#14b8a6", "#22c55e"];

// 	const $strip =$('<div class="pfd-stage-bar"></div>');
// 	stages.forEach((st, i) => {
// 		const flex = Math.max(st.value, 0.4);
// 		$strip.append(`
// 			<div class="pfd-stage-item" style="flex:${flex}; background:${colors[i]};">
// 				<span style="font-size:11px; opacity:0.9; text-transform:uppercase; font-weight:600;">${st.label}</span>
// 				<span style="font-size:18px; font-weight:700;">${st.value}</span>
// 			</div>
// 		`);
// 	});
// 	$p.append($strip);
// }

// function render_fleet_cards(report, d) {
// 	const $c = report._pfd.$fleet;
// 	$c.empty();

// 	const metrics = [
// 		{ label: __("Total Fleet (All Trucks)"), val: d.total_fleet, badge: "Fleet Pool", color: "#6366f1" },
// 		{ label: __("Active on Routes"), val: d.active_trucks, badge: "Dispatched", color: "#2563eb" },
// 		{ label: __("Available for Trip"), val: d.available_now, badge: "Ready", color: "#16a34a" },
// 		{ label: __("Unassigned Trucks"), val: d.unassigned_trucks, badge: "Standby", color: "#d97706" },
// 	];

// 	metrics.forEach((m) => {
// 		$c.append(`
// 			<div style="background:#ffffff; border:1px solid #e2e8f0; border-radius:10px; padding:12px 14px;">
// 				<div style="display:flex; justify-content:space-between; align-items:center;">
// 					<div class="pfd-card-val" style="color:${m.color}">${m.val}</div>
// 					<span style="font-size:10px; background:#f1f5f9; padding:2px 6px; border-radius:4px; font-weight:600; color:#475569;">${m.badge}</span>
// 				</div>
// 				<div class="pfd-card-label">${m.label}</div>
// 			</div>
// 		`);
// 	});
// }

// function render_donut_chart(report, d) {
// 	const $d = report._pfd.$donut;
// 	$d.empty();

// 	const total = (d.active_trucks + d.available_trucks) || 1;
// 	const active_pct = Math.round((d.active_trucks / total) * 100);
// 	const avail_pct = 100 - active_pct;

// 	const $chartWrap =$('<div style="width:120px; height:120px;"></div>');
// 	const $legend =$(`
// 		<div style="display:flex; flex-direction:column; gap:6px; font-size:12px;">
// 			<div style="display:flex; align-items:center; gap:6px;">
// 				<span style="width:8px; height:8px; border-radius:50%; background:#2563eb;"></span>
// 				<span>Active: <strong>${d.active_trucks}</strong> (${active_pct}%)</span>
// 			</div>
// 			<div style="display:flex; align-items:center; gap:6px;">
// 				<span style="width:8px; height:8px; border-radius:50%; background:#e2e8f0;"></span>
// 				<span>Available: <strong>${d.available_trucks}</strong> (${avail_pct}%)</span>
// 			</div>
// 		</div>
// 	`);
// 	$d.append($chartWrap).append($legend);

// 	new frappe.Chart($chartWrap[0], {
// 		data: {
// 			labels: [__("Active"), __("Available")],
// 			datasets: [{ values: [d.active_trucks, d.available_trucks] }],
// 		},
// 		type: "donut",
// 		height: 120,
// 		colors: ["#2563eb", "#cbd5e1"],
// 		maxSlices: 2,
// 	});
// }

// function render_creator_chips(report, d) {
// 	const $c = report._pfd.$createdBy;
// 	$c.empty();
// 	const rows = d.created_by_breakdown || [];
// 	if (!rows.length) {
// 		$c.append(`<span class="text-muted small">${__("No waybills in the current filter")}</span>`);
// 		return;
// 	}

// 	rows.forEach((row) => {
// 		const $chip =$(`
// 			<div class="pfd-user-chip">
// 				<span>${frappe.utils.escape_html(row.label)}</span>
// 				<span class="pfd-user-badge">${row.value}</span>
// 			</div>
// 		`);
// 		$chip.on("click", () => report.set_filter_value("created_by", row.owner));
// 		$c.append($chip);
// 	});
// }

// function setup_column_picker_button(report) {
// 	report.page.add_inner_button(__("Configure Columns"), function () {
// 		const fields = (report.columns || []).map((c) => ({
// 			label: c.label,
// 			fieldname: c.fieldname,
// 			checked: !c.hidden,
// 		}));

// 		const d = new frappe.ui.Dialog({
// 			title: __("Show / Hide Report Columns"),
// 			fields: [
// 				{
// 					fieldtype: "HTML",
// 					fieldname: "col_list",
// 				},
// 			],
// 			primary_action_label: __("Apply"),
// 			primary_action: function () {
// 				const selectedFields = [];
// 				d.$wrapper.find("input[type='checkbox']:checked").each(function () {
// 					selectedFields.push($(this).data("fieldname"));
// 				});

// 				report.columns.forEach((col) => {
// 					col.hidden = selectedFields.includes(col.fieldname) ? 0 : 1;
// 				});

// 				if (report.datatable) {
// 					report.datatable.destroy();
// 					report.render_datatable();
// 				}
// 				d.hide();
// 			},
// 		});

// 		let html = `<div style="max-height:360px; overflow-y:auto; display:grid; grid-template-columns:1fr 1fr; gap:8px;">`;
// 		fields.forEach((f) => {
// 			html += `
// 				<label style="font-weight:400; font-size:12px; display:flex; align-items:center; gap:6px; cursor:pointer;">
// 					<input type="checkbox" data-fieldname="${f.fieldname}" ${f.checked ? "checked" : ""}>
// 					<span>${f.label}</span>
// 				</label>
// 			`;
// 		});
// 		html += `</div>`;

// 		d.fields_dict.col_list.$wrapper.html(html);
// 		d.show();
// 	});
// }

// Copyright (c) 2026, 2030ERP and contributors
// For license information, please see license.txt

frappe.query_reports["Fleet Report"] = {
	filters: [
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.add_days(frappe.datetime.get_today(), -30),
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
		},
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
		},
		{
			fieldname: "customer",
			label: __("Customer"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				return frappe.db.get_link_options("Customer", txt);
			},
		},
		{
			fieldname: "project_type",
			label: __("Project Type"),
			fieldtype: "Link",
			options: "Project Type",
		},
		{
			fieldname: "projects",
			label: __("Project"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				return frappe.db.get_link_options("Project", txt);
			},
		},
		{
			fieldname: "vehicle",
			label: __("Vehicle (Picker)"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				return frappe.db.get_link_options("Vehicle", txt);
			},
		},
		
		{
			fieldname: "driver",
			label: __("Driver"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				return frappe.db.get_link_options("Driver", txt);
			},
		},
		{
			fieldname: "transporter",
			label: __("Transporter"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				return frappe.db.get_link_options("Supplier", txt);
			},
		},
		{
			fieldname: "booking_number",
			label: __("Booking Number"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				return frappe.db.get_link_options("Sales Order", txt);
			},
		},
		{
			fieldname: "activity",
			label: __("Activity"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				const options = [
					"Empty Collection",
					"Empty Delivery",
					"Full Receive",
					"Full Collection",
					"Full Delivery",
					"Port Shuttling",
					"Outbound",
				];
				return options
					.filter((o) => o.toLowerCase().includes((txt || "").toLowerCase()))
					.map((o) => ({ value: o, description: "" }));
			},
		},
		{
			fieldname: "pricing_rule",
			label: __("Pricing Rule"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				return frappe.db.get_link_options("Operation Pricing Rule Template", txt);
			},
		},
		{
			fieldname: "created_by",
			label: __("Created By"),
			fieldtype: "Link",
			options: "User",
		},
		{
			fieldname: "order_cr_number",
			label: __("Order / CR Number"),
			fieldtype: "Data",
		},
		{
			fieldname: "delivery_number",
			label: __("Delivery Number"),
			fieldtype: "Data",
		},
		{
			fieldname: "shipment_number",
			label: __("Shipment Number"),
			fieldtype: "Data",
		},
		{
			fieldname: "material",
			label: __("Material"),
			fieldtype: "Data",
		},
		{
			fieldname: "material_movement",
			label: __("Material Movement"),
			fieldtype: "Select",
			options: "\nMaterial-In\nMaterial-Out",
		},
		{
			fieldname: "status",
			label: __("Status"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				const options = ["Create", "Loading", "Leave", "Arrive", "Delivered", "Canceled"];
				return options
					.filter((o) => o.toLowerCase().includes((txt || "").toLowerCase()))
					.map((o) => ({ value: o, description: "" }));
			},
		},
		{
			fieldname: "vehicle_bulk",
			label: __("Paste Vehicles"),
			fieldtype: "Small Text",
			placeholder: __("Paste comma-separated, newlines, or space-separated plates (e.g., 7875 XSA, 5003 XSA, 9972 RSA)"),
		}
	],

	formatter: function (value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);

		if (column.fieldname === "_select" && data) {
			const checked = frappe.query_report._selected_waybills && frappe.query_report._selected_waybills.has(data.waybill_number);
			return `<div class="text-center" style="padding-top:2px;"><input type="checkbox" class="fleet-wb-select" data-wb="${frappe.utils.escape_html(data.waybill_number)}" data-customer="${frappe.utils.escape_html(data.customer || '')}" data-project="${frappe.utils.escape_html(data.project_name_raw || data.project || '')}" ${checked ? "checked" : ""}></div>`;
		}

		if (column.fieldname === "status" && data) {
			const status = data.status || "";
			const styleMap = {
				Create: "background:#f1f5f9; color:#475569; border:1px solid #cbd5e1;",
				Loading: "background:#eff6ff; color:#1d4ed8; border:1px solid #bfdbfe;",
				Leave: "background:#fffbeb; color:#b45309; border:1px solid #fde68a;",
				Arrive: "background:#f0fdfa; color:#0f766e; border:1px solid #99f6e4;",
				Delivered: "background:#f0fdf4; color:#15803d; border:1px solid #bbf7d0;",
				Canceled: "background:#fef2f2; color:#b91c1c; border:1px solid #fecaca;",
			};
			const style = styleMap[status] || "background:#f8fafc; color:#64748b;";
			return `<span style="display:inline-block; padding:2px 8px; border-radius:12px; font-size:11px; font-weight:600; text-transform:uppercase; letter-spacing:0.3px; ${style}">${status}</span>`;
		}

		if (column.fieldname === "material_movement" && data && data.material_movement) {
			const isOut = data.material_movement === "Material-Out";
			const bg = isOut ? "#fef3c7" : "#e0e7ff";
			const fg = isOut ? "#92400e" : "#3730a3";
			return `<span style="background:${bg}; color:${fg}; padding:2px 6px; border-radius:4px; font-size:11px; font-weight:500;">${data.material_movement}</span>`;
		}

		if (column.fieldname === "container_number" && data && data.container_number) {
			return `<span style="font-family:monospace; font-size:11px; background:#f1f5f9; padding:2px 5px; border-radius:3px; color:#334155;">${data.container_number}</span>`;
		}

		if (column.fieldname === "waybill_number" && data) {
			return `<span style="font-weight:600; color:#2563eb;">${data.waybill_number}</span>`;
		}

		return value;
	},

	onload: function (report) {
		report._selected_waybills = new Set();
		inject_custom_styles();
		build_fleet_dashboard(report);
		// setup_column_picker_button(report);
		setup_selection_buttons(report);
		setup_create_invoice_button(report);
	},

	after_datatable_render: function () {
		const report = frappe.query_report;
		refresh_fleet_dashboard(report);
		bind_waybill_selection_events(report);
	},
};

const FLEET_REPORT_METHOD =
	"fleeto.fleeto.report.fleet_report.fleet_report.get_dashboard_summary";

function bind_waybill_selection_events(report) {
	if (!report._selected_waybills) {
		report._selected_waybills = new Set();
	}

	const $wrapper = report.page.main.find(".report-wrapper");

	$wrapper.off("change.fleetWb").on("change.fleetWb", ".fleet-wb-select", function () {
		const wb = $(this).data("wb");
		if ($(this).is(":checked")) {
			report._selected_waybills.add(wb);
		} else {
			report._selected_waybills.delete(wb);
		}
		update_invoice_button_label(report);
	});

	update_invoice_button_label(report);
}

function setup_selection_buttons(report) {
	// 1. Select All Button in Page Header Toolbar
	report.page.add_inner_button(__("Select All"), function () {
		if (!report.data || !report.data.length) return;

		report.data.forEach((row) => {
			if (row.waybill_number) {
				report._selected_waybills.add(row.waybill_number);
			}
		});

		report.page.main.find(".fleet-wb-select").prop("checked", true);
		update_invoice_button_label(report);

		frappe.show_alert({
			message: __("Selected all {0} visible waybills.", [report._selected_waybills.size]),
			indicator: "blue",
		});
	});

	// 2. Clear Selection Button
	report.page.add_inner_button(__("Clear Selection"), function () {
		report._selected_waybills.clear();
		report.page.main.find(".fleet-wb-select").prop("checked", false);
		update_invoice_button_label(report);
	});
}

function update_invoice_button_label(report) {
	const count = report._selected_waybills ? report._selected_waybills.size : 0;
	if (report._create_invoice_btn) {
		if (count > 0) {
			report._create_invoice_btn.html(`<i class="fa fa-file-text-o mr-1"></i> ${__("Create Sales Invoice ({0})", [count])}`);
			report._create_invoice_btn.removeClass("btn-default").addClass("btn-primary");
		} else {
			report._create_invoice_btn.html(`<i class="fa fa-file-text-o mr-1"></i> ${__("Create Sales Invoice")}`);
			report._create_invoice_btn.removeClass("btn-primary").addClass("btn-default");
		}
	}
}

function setup_create_invoice_button(report) {
	report._create_invoice_btn = report.page.add_inner_button(__("Create Sales Invoice"), function () {
		const selected = Array.from(report._selected_waybills || []);
		if (!selected.length) {
			frappe.msgprint({
				title: __("No Waybills Selected"),
				indicator: "orange",
				message: __("Please select waybills using the checkboxes or click <b>Select All</b>."),
			});
			return;
		}

		const dataRows = (report.data || []).filter((r) => selected.includes(r.waybill_number));
		const customers = Array.from(new Set(dataRows.map((r) => r.customer).filter(Boolean)));
		const projects = Array.from(new Set(dataRows.map((r) => r.project_name_raw || r.project).filter(Boolean)));

		if (customers.length > 1) {
			frappe.msgprint({
				title: __("Multiple Customers Selected"),
				indicator: "red",
				message: __("Selected waybills belong to multiple customers: <b>{0}</b>.<br>A Sales Invoice can only be created for a single Customer.", [customers.join(", ")]),
			});
			return;
		}

		const customer = customers.length === 1 ? customers[0] : (report.get_filter_value("customer") || "");
		const project = projects.length === 1 ? projects[0] : "";

		if (!project) {
			const d = new frappe.ui.Dialog({
				title: __("Select Billing Project"),
				fields: [
					{
						fieldname: "customer",
						label: __("Customer"),
						fieldtype: "Link",
						options: "Customer",
						default: customer,
						reqd: 1,
					},
					{
						fieldname: "project",
						label: __("Project"),
						fieldtype: "Link",
						options: "Project",
						get_query: () => ({
							filters: {
								customer: d.get_value("customer") || customer,
							},
						}),
						reqd: 1,
					},
				],
				primary_action_label: __("Generate Invoice"),
				primary_action: (values) => {
					d.hide();
					execute_create_sales_invoice(report, selected, values.customer, values.project);
				},
			});
			d.show();
		} else {
			frappe.confirm(
				__("Generate Sales Invoice for Customer <b>{0}</b> and Project <b>{1}</b> using <b>{2}</b> selected waybill(s)?", [customer, project, selected.length]),
				() => {
					execute_create_sales_invoice(report, selected, customer, project);
				}
			);
		}
	});
}

function execute_create_sales_invoice(report, waybill_ids, customer, project) {
	const filters = report.get_values ? report.get_values(true) : report.get_filter_values(true);

	frappe.call({
		method: "fleeto.fleeto.report.fleet_report.fleet_report.create_sales_invoice_from_report",
		args: {
			customer: customer,
			project: project,
			waybills: waybill_ids,
			from_date: filters.from_date || null,
			to_date: filters.to_date || null,
		},
		freeze: true,
		freeze_message: __("Building journey rates and creating Sales Invoice..."),
		callback: (r) => {
			if (r.message && r.message.status === "success") {
				const invoice_name = r.message.sales_invoice;
				report._selected_waybills.clear();
				update_invoice_button_label(report);

				frappe.show_alert({
					message: __("Sales Invoice {0} created successfully.", [invoice_name]),
					indicator: "green",
				});

				frappe.set_route("Form", "Sales Invoice", invoice_name);
			}
		},
	});
}

function inject_custom_styles() {
	if ($("#pfd-custom-styles").length) return;
	$("head").append(`
		<style id="pfd-custom-styles">
			.pfd-container {
				font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
				padding: 12px 0 20px;
			}
			.pfd-section-header {
				font-size: 13px;
				font-weight: 700;
				color: var(--text-muted, #64748b);
				letter-spacing: 0.5px;
				text-transform: uppercase;
				margin: 0 0 10px;
				display: flex;
				align-items: center;
				gap: 8px;
			}
			.pfd-card-interactive {
				background: #ffffff;
				border: 1px solid #e2e8f0;
				border-radius: 10px;
				padding: 12px 14px;
				cursor: pointer;
				transition: all 0.18s cubic-bezier(0.16, 1, 0.3, 1);
				box-shadow: 0 1px 2px rgba(0,0,0,0.03);
				display: flex;
				flex-direction: column;
				justify-content: space-between;
			}
			.pfd-card-interactive:hover {
				transform: translateY(-2px);
				box-shadow: 0 6px 16px rgba(0,0,0,0.06);
				border-color: #cbd5e1;
			}
			.pfd-card-val {
				font-size: 24px;
				font-weight: 700;
				color: #0f172a;
				line-height: 1.1;
			}
			.pfd-card-label {
				font-size: 12px;
				color: #64748b;
				margin-top: 4px;
				font-weight: 500;
			}
			.pfd-stage-bar {
				display: flex;
				border-radius: 8px;
				overflow: hidden;
				box-shadow: 0 1px 3px rgba(0,0,0,0.05);
			}
			.pfd-stage-item {
				padding: 10px 12px;
				color: #fff;
				display: flex;
				flex-direction: column;
				justify-content: center;
				transition: opacity 0.15s;
			}
			.pfd-stage-item:hover {
				opacity: 0.92;
			}
			.pfd-user-chip {
				display: inline-flex;
				align-items: center;
				gap: 6px;
				background: #f8fafc;
				border: 1px solid #e2e8f0;
				border-radius: 20px;
				padding: 4px 10px 4px 8px;
				font-size: 12px;
				color: #334155;
				cursor: pointer;
				transition: all 0.15s;
			}
			.pfd-user-chip:hover {
				background: #edf2f7;
				border-color: #cbd5e1;
			}
			.pfd-user-badge {
				background: #2563eb;
				color: #ffffff;
				font-size: 11px;
				font-weight: 700;
				border-radius: 10px;
				padding: 1px 6px;
			}
		</style>
	`);
}

function build_fleet_dashboard(report) {
	if (report.page.main.find(".pfd-dashboard").length) {
		refresh_fleet_dashboard(report);
		return;
	}

	const $dash =$(`
		<div class="pfd-dashboard pfd-container">
			<div class="pfd-section-header">
				<span>Trip Status Overview</span>
				<span style="font-size:11px; font-weight:400; text-transform:none; color:var(--text-muted);">(Click any card to filter rows)</span>
			</div>
			<div class="pfd-trip-cards" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(140px, 1fr)); gap:12px; margin-bottom:20px;"></div>

			<div style="display:grid; grid-template-columns: 2fr 1fr; gap:16px; margin-bottom:20px;">
				<div style="background:#ffffff; border:1px solid #e2e8f0; border-radius:10px; padding:16px;">
					<div class="pfd-section-header" style="margin-bottom:12px;">Trip Pipeline Progression</div>
					<div class="pfd-pipeline"></div>
				</div>
				<div style="background:#ffffff; border:1px solid #e2e8f0; border-radius:10px; padding:16px;">
					<div class="pfd-section-header" style="margin-bottom:8px;">Fleet Utilization</div>
					<div class="pfd-donut" style="display:flex; align-items:center; justify-content:space-around;"></div>
				</div>
			</div>

			<div class="pfd-section-header">Active Fleet vs Available</div>
			<div class="pfd-fleet-cards" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(140px, 1fr)); gap:12px; margin-bottom:20px;"></div>

			<div class="pfd-section-header">Waybills by Creator</div>
			<div class="pfd-created-by" style="display:flex; flex-wrap:wrap; gap:8px; margin-bottom:12px;"></div>
		</div>
	`);

	const $reportWrapper = report.page.main.find(".report-wrapper").first();
	if ($reportWrapper.length) {
		$dash.insertBefore($reportWrapper);
	} else {
		$dash.prependTo(report.page.main);
	}

	report._pfd = {
		$trip:$dash.find(".pfd-trip-cards"),
		$fleet:$dash.find(".pfd-fleet-cards"),
		$pipeline:$dash.find(".pfd-pipeline"),
		$donut:$dash.find(".pfd-donut"),
		$createdBy:$dash.find(".pfd-created-by"),
	};

	refresh_fleet_dashboard(report);
}

function refresh_fleet_dashboard(report) {
	if (!report._pfd) return;
	const filters = report.get_values ? report.get_values(true) : report.get_filter_values(true);
	frappe.call({
		method: FLEET_REPORT_METHOD,
		args: { filters: filters },
		callback: (r) => {
			if (!r.message) return;
			render_trip_cards(report, r.message);
			render_pipeline_bar(report, r.message);
			render_fleet_cards(report, r.message);
			render_donut_chart(report, r.message);
			render_creator_chips(report, r.message);
		},
	});
}

function render_trip_cards(report, d) {
	const $c = report._pfd.$trip;
	$c.empty();

	const cards = [
		{ label: __("Total Trips"), val: d.total_trips, accent: "#2563eb", filter: [] },
		{ label: __("Ready to Dispatch"), val: d.ready_to_dispatch, accent: "#0284c7", filter: ["Create", "Loading"] },
		{ label: __("In Transit"), val: d.in_transit, accent: "#d97706", filter: ["Leave"] },
		{ label: __("At Site"), val: d.at_site, accent: "#0d9488", filter: ["Arrive"] },
		{ label: __("Delivered"), val: d.delivered, accent: "#16a34a", filter: ["Delivered"] },
		{ label: __("Pending"), val: d.pending_trips, accent: "#dc2626", filter: ["Create", "Loading", "Leave", "Arrive"] },
	];

	cards.forEach((item) => {
		const $card =$(`
			<div class="pfd-card-interactive" style="border-top: 3px solid ${item.accent};">
				<div>
					<div class="pfd-card-val">${item.val}</div>
					<div class="pfd-card-label">${item.label}</div>
				</div>
			</div>
		`);
		$card.on("click", () => report.set_filter_value("status", item.filter));
		$c.append($card);
	});
}

function render_pipeline_bar(report, d) {
	const $p = report._pfd.$pipeline;
	$p.empty();
	const stages = d.pipeline || [];
	const colors = ["#94a3b8", "#3b82f6", "#f59e0b", "#14b8a6", "#22c55e"];

	const $strip =$('<div class="pfd-stage-bar"></div>');
	stages.forEach((st, i) => {
		const flex = Math.max(st.value, 0.4);
		$strip.append(`
			<div class="pfd-stage-item" style="flex:${flex}; background:${colors[i]};">
				<span style="font-size:11px; opacity:0.9; text-transform:uppercase; font-weight:600;">${st.label}</span>
				<span style="font-size:18px; font-weight:700;">${st.value}</span>
			</div>
		`);
	});
	$p.append($strip);
}

function render_fleet_cards(report, d) {
	const $c = report._pfd.$fleet;
	$c.empty();

	const metrics = [
		{ label: __("Total Fleet (All Trucks)"), val: d.total_fleet, badge: "Fleet Pool", color: "#6366f1" },
		{ label: __("Active on Routes"), val: d.active_trucks, badge: "Dispatched", color: "#2563eb" },
		{ label: __("Available for Trip"), val: d.available_now, badge: "Ready", color: "#16a34a" },
		{ label: __("Unassigned Trucks"), val: d.unassigned_trucks, badge: "Standby", color: "#d97706" },
	];

	metrics.forEach((m) => {
		$c.append(`
			<div style="background:#ffffff; border:1px solid #e2e8f0; border-radius:10px; padding:12px 14px;">
				<div style="display:flex; justify-content:space-between; align-items:center;">
					<div class="pfd-card-val" style="color:${m.color}">${m.val}</div>
					<span style="font-size:10px; background:#f1f5f9; padding:2px 6px; border-radius:4px; font-weight:600; color:#475569;">${m.badge}</span>
				</div>
				<div class="pfd-card-label">${m.label}</div>
			</div>
		`);
	});
}

function render_donut_chart(report, d) {
	const $d = report._pfd.$donut;
	$d.empty();

	const total = (d.active_trucks + d.available_trucks) || 1;
	const active_pct = Math.round((d.active_trucks / total) * 100);
	const avail_pct = 100 - active_pct;

	const $chartWrap =$('<div style="width:120px; height:120px;"></div>');
	const $legend =$(`
		<div style="display:flex; flex-direction:column; gap:6px; font-size:12px;">
			<div style="display:flex; align-items:center; gap:6px;">
				<span style="width:8px; height:8px; border-radius:50%; background:#2563eb;"></span>
				<span>Active: <strong>${d.active_trucks}</strong> (${active_pct}%)</span>
			</div>
			<div style="display:flex; align-items:center; gap:6px;">
				<span style="width:8px; height:8px; border-radius:50%; background:#e2e8f0;"></span>
				<span>Available: <strong>${d.available_trucks}</strong> (${avail_pct}%)</span>
			</div>
		</div>
	`);
	$d.append($chartWrap).append($legend);

	new frappe.Chart($chartWrap[0], {
		data: {
			labels: [__("Active"), __("Available")],
			datasets: [{ values: [d.active_trucks, d.available_trucks] }],
		},
		type: "donut",
		height: 120,
		colors: ["#2563eb", "#cbd5e1"],
		maxSlices: 2,
	});
}

function render_creator_chips(report, d) {
	const $c = report._pfd.$createdBy;
	$c.empty();
	const rows = d.created_by_breakdown || [];
	if (!rows.length) {
		$c.append(`<span class="text-muted small">${__("No waybills in the current filter")}</span>`);
		return;
	}

	rows.forEach((row) => {
		const $chip =$(`
			<div class="pfd-user-chip">
				<span>${frappe.utils.escape_html(row.label)}</span>
				<span class="pfd-user-badge">${row.value}</span>
			</div>
		`);
		$chip.on("click", () => report.set_filter_value("created_by", row.owner));
		$c.append($chip);
	});
}

// function setup_column_picker_button(report) {
// 	report.page.add_inner_button(__("Configure Columns"), function () {
// 		const fields = (report.columns || [])
// 			.filter((c) => c.fieldname !== "_select")
// 			.map((c) => ({
// 				label: c.label,
// 				fieldname: c.fieldname,
// 				checked: !c.hidden,
// 			}));

// 		const d = new frappe.ui.Dialog({
// 			title: __("Show / Hide Report Columns"),
// 			fields: [
// 				{
// 					fieldtype: "HTML",
// 					fieldname: "col_list",
// 				},
// 			],
// 			primary_action_label: __("Apply"),
// 			primary_action: function () {
// 				const selectedFields = [];
// 				d.$wrapper.find("input[type='checkbox']:checked").each(function () {
// 					selectedFields.push($(this).data("fieldname"));
// 				});

// 				report.columns.forEach((col) => {
// 					if (col.fieldname !== "_select") {
// 						col.hidden = selectedFields.includes(col.fieldname) ? 0 : 1;
// 					}
// 				});

// 				if (report.datatable) {
// 					report.datatable.destroy();
// 					report.render_datatable();
// 				}
// 				d.hide();
// 			},
// 		});

// 		let html = `<div style="max-height:360px; overflow-y:auto; display:grid; grid-template-columns:1fr 1fr; gap:8px;">`;
// 		fields.forEach((f) => {
// 			html += `
// 				<label style="font-weight:400; font-size:12px; display:flex; align-items:center; gap:6px; cursor:pointer;">
// 					<input type="checkbox" data-fieldname="${f.fieldname}" ${f.checked ? "checked" : ""}>
// 					<span>${f.label}</span>
// 				</label>
// 			`;
// 		});
// 		html += `</div>`;

// 		d.fields_dict.col_list.$wrapper.html(html);
// 		d.show();
// 	});
// }