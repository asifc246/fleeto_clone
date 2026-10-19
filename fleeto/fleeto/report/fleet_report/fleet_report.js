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
// 			fieldname: "waybill_number",
// 			label: __("Project Waybill"),
// 			fieldtype: "MultiSelectList",
// 			get_data: function (txt) {
// 				return frappe.db.get_link_options("Project Waybill", txt);
// 			},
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
// 			fieldname: "container_number",
// 			label: __("Container Number"),
// 			fieldtype: "MultiSelectList",
// 			get_data: function (txt) {
// 				return frappe.db.get_link_options("Waybill Container", txt);
// 			},
// 		},
// 		{
// 			fieldname: "operation_type",
// 			label: __("Operation Type"),
// 			fieldtype: "MultiSelectList",
// 			get_data: function (txt) {
// 				const opts = ["FULL CONTAINER", "EMPTY CONTAINER"];
// 				return opts
// 					.filter((o) => o.toLowerCase().includes((txt || "").toLowerCase()))
// 					.map((o) => ({ value: o, description: "" }));
// 			},
// 		},
// 		{
// 			fieldname: "route",
// 			label: __("Route"),
// 			fieldtype: "MultiSelectList",
// 			get_data: function (txt) {
// 				return frappe.db.get_link_options("Transport Route", txt);
// 			},
// 		},
// 		{
// 			fieldname: "loading",
// 			label: __("Loading Location"),
// 			fieldtype: "Data",
// 		},
// 		{
// 			fieldname: "off_loading",
// 			label: __("Off Loading Location"),
// 			fieldtype: "Data",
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
// 		{
// 			fieldname: "vehicle_bulk",
// 			label: __("Paste Vehicles / Plates"),
// 			fieldtype: "Small Text",
// 			placeholder: __("Paste comma-separated, newlines, or space-separated plates (e.g., 7875 XSA, 5003 XSA, 9972 RSA)"),
// 		},
// 		// Checkbox to hide material columns - checked by default
// 		{
// 			fieldname: "hide_material_columns",
// 			label: __("Hide Material Columns"),
// 			fieldtype: "Check",
// 			default: 1,
// 			on_change: function () {
// 				frappe.query_report.refresh();
// 			},
// 		},
// 	],

// 	formatter: function (value, row, column, data, default_formatter) {
// 		value = default_formatter(value, row, column, data);

// 		if (data && data._is_leg_row) {
// 			if (column.fieldname === "_select") {
// 				return "";
// 			}
// 			if (column.fieldname === "route") {
// 				return `<div style="padding-left:16px; color:#2563eb; font-weight:600;">
// 					<i class="fa fa-level-up fa-rotate-90 text-muted mr-1"></i> ${frappe.utils.escape_html(data.route || "")}
// 				</div>`;
// 			}
// 			if (["loading_location", "off_loading_location", "activity"].includes(column.fieldname)) {
// 				return `<span style="color:#475569; font-size:11px;">${frappe.utils.escape_html(data[column.fieldname] || "")}</span>`;
// 			}
// 			if (["route_revenue", "route_lolo"].includes(column.fieldname)) {
// 				return `<span style="font-weight:600; color:#0f766e;">${value}</span>`;
// 			}
// 			return "";
// 		}

// 		if (column.fieldname === "_select" && data) {
// 			const report = frappe.query_report;
// 			const isStaged = is_waybill_already_staged(report, data.waybill_number);

// 			if (isStaged) {
// 				return `<div class="text-center" style="padding-top:2px;" title="${__("Already staged in an invoice batch")}">
// 					<span class="badge badge-warning" style="font-size:9px; padding:2px 4px; cursor:not-allowed;">✓ Staged</span>
// 				</div>`;
// 			}

// 			const checked = report._selected_waybills && report._selected_waybills.has(data.waybill_number);
// 			return `<div class="text-center" style="padding-top:2px;">
// 				<input type="checkbox" class="fleet-wb-select" 
// 					data-wb="${frappe.utils.escape_html(data.waybill_number)}" 
// 					data-customer="${frappe.utils.escape_html(data.customer || '')}" 
// 					data-project="${frappe.utils.escape_html(data.project_name_raw || data.project || '')}" 
// 					data-status="${frappe.utils.escape_html(data.status || '')}" 
// 					${checked ? "checked" : ""}>
// 			</div>`;
// 		}

// 		if (column.fieldname === "waybill_number" && data && data.waybill_number) {
// 			return `<a href="/app/project-waybill/${encodeURIComponent(data.waybill_number)}" target="_blank" style="font-weight:600; color:#2563eb; text-decoration:none;">${data.waybill_number}</a>`;
// 		}

// 		if (column.fieldname === "project" && data && data.project_name_raw) {
// 			return `<a href="/app/project/${encodeURIComponent(data.project_name_raw)}" target="_blank" style="color:#0f766e; font-weight:500; text-decoration:none;">${frappe.utils.escape_html(data.project)}</a>`;
// 		}

// 		if (column.fieldname === "customer" && data && data.customer) {
// 			return `<a href="/app/customer/${encodeURIComponent(data.customer)}" target="_blank" style="color:#1d4ed8; font-weight:500; text-decoration:none;">${frappe.utils.escape_html(data.customer)}</a>`;
// 		}

// 		if (column.fieldname === "booking_number" && data && data.booking_number) {
// 			return `<a href="/app/sales-order/${encodeURIComponent(data.booking_number)}" target="_blank" style="color:#7c3aed; font-weight:500; text-decoration:none;">${frappe.utils.escape_html(data.booking_number)}</a>`;
// 		}

// 		if (column.fieldname === "truck_number" && data && data.vehicle_name_raw) {
// 			return `<a href="/app/vehicle/${encodeURIComponent(data.vehicle_name_raw)}" target="_blank" style="color:#0369a1; font-weight:500; text-decoration:none;">${frappe.utils.escape_html(data.truck_number)}</a>`;
// 		}

// 		if (column.fieldname === "driver_name" && data && data.driver_name_raw) {
// 			return `<a href="/app/driver/${encodeURIComponent(data.driver_name_raw)}" target="_blank" style="color:#0284c7; font-weight:500; text-decoration:none;">${frappe.utils.escape_html(data.driver_name)}</a>`;
// 		}

// 		if (column.fieldname === "transporter_name" && data && data.transporter_name) {
// 			return `<a href="/app/supplier/${encodeURIComponent(data.transporter_name)}" target="_blank" style="color:#b45309; font-weight:500; text-decoration:none;">${frappe.utils.escape_html(data.transporter_name)}</a>`;
// 		}

// 		if (column.fieldname === "created_by" && data && data.owner_raw) {
// 			return `<a href="/app/user/${encodeURIComponent(data.owner_raw)}" target="_blank" style="color:#475569; text-decoration:none;">${frappe.utils.escape_html(data.created_by)}</a>`;
// 		}

// 		if (column.fieldname === "route" && data && data.legs_count > 1) {
// 			return `<span>${data.route || ""}</span> <span class="badge badge-info" style="font-size:10px; margin-left:4px; padding:2px 6px;">${data.legs_count} Legs</span>`;
// 		}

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

// 		if (column.fieldname === "container_number" && data && data.container_number) {
// 			return `<span style="font-family:monospace; font-size:11px; background:#f1f5f9; padding:2px 5px; border-radius:3px; color:#334155;">${data.container_number}</span>`;
// 		}

// 		return value;
// 	},

// 	onload: function (report) {
// 		report._selected_waybills = new Set();
// 		report._staged_invoice_batches = [];

// 		build_pfd_dashboard(report);
// 		// setup_column_picker_button(report);
// 		setup_selection_buttons(report);
// 		setup_staging_and_invoice_buttons(report);
// 		setup_excel_export_button(report);
// 	},

// 	after_datatable_render: function () {
// 		const report = frappe.query_report;
// 		bind_waybill_selection_events(report);
// 	},
// };

// const PFD_METHOD =
// 	"fleeto.fleeto.report.fleet_report.fleet_report.get_dashboard_summary";

// function is_waybill_already_staged(report, wb_name) {
// 	if (!report._staged_invoice_batches || !report._staged_invoice_batches.length) return false;
// 	return report._staged_invoice_batches.some((b) => (b.waybills || []).includes(wb_name));
// }

// function get_all_staged_waybills_set(report) {
// 	const set = new Set();
// 	(report._staged_invoice_batches || []).forEach((b) => {
// 		(b.waybills || []).forEach((wb) => set.add(wb));
// 	});
// 	return set;
// }

// function build_pfd_dashboard(report) {
// 	if (report.page.main.find(".pfd-dashboard").length) {
// 		refresh_pfd_dashboard(report);
// 		return;
// 	}

// 	const $dash = $(`
// 		<div class="pfd-dashboard" style="padding: 6px 0 16px;">
// 			<p class="text-muted small">${__("Trip status — click a card to filter this report")}</p>
// 			<div class="pfd-trip-cards" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(130px, 1fr)); gap:12px; margin-bottom:18px;"></div>

// 			<p class="text-muted small">${__("Fleet (Filtered)")}</p>
// 			<div class="pfd-fleet-cards" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(130px, 1fr)); gap:12px; margin-bottom:20px;"></div>

// 			<p style="font-size:15px; font-weight:500; margin:0 0 2px;">${__("Fleet Overview — All Trucks")}</p>
// 			<p style="font-size:12px; color:var(--text-muted); margin:0 0 12px;">${__("Company-wide totals · not affected by the filters above")}</p>
// 			<div class="pfd-fleet-overview-cards" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(130px, 1fr)); gap:12px; margin-bottom:20px;"></div>

// 			<p style="font-size:15px; font-weight:500; margin:0 0 2px;">${__("Own Fleet (Asset Trucks)")}</p>
// 			<p style="font-size:12px; color:var(--text-muted); margin:0 0 12px;">${__("Vehicles marked as Own Asset (custom_is_asset = 1)")}</p>
// 			<div class="pfd-own-fleet-cards" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(130px, 1fr)); gap:12px; margin-bottom:20px;"></div>

// 			<p class="text-muted small">${__("Trip pipeline")}</p>
// 			<div class="pfd-pipeline" style="margin-bottom: 20px;"></div>

// 			<p class="text-muted small">${__("Fleet utilization")}</p>
// 			<div class="pfd-donut" style="display:flex; align-items:center; gap:24px; margin-bottom: 20px;"></div>

// 			<p class="text-muted small">${__("Waybills by creator")}</p>
// 			<div class="pfd-created-by" style="display:flex; flex-wrap:wrap; gap:10px; margin-bottom: 20px;"></div>

// 			<hr style="margin-bottom: 16px;">
// 		</div>
// 	`);

// 	const $reportWrapper = report.page.main.find(".report-wrapper").first();
// 	if ($reportWrapper.length) {
// 		$dash.insertBefore($reportWrapper);
// 	} else {
// 		$dash.prependTo(report.page.main);
// 	}

// 	report._pfd = {
// 		$trip: $dash.find(".pfd-trip-cards"),
// 		$fleet: $dash.find(".pfd-fleet-cards"),
// 		$fleetOverview: $dash.find(".pfd-fleet-overview-cards"),
// 		$ownFleet: $dash.find(".pfd-own-fleet-cards"),
// 		$pipeline: $dash.find(".pfd-pipeline"),
// 		$donut: $dash.find(".pfd-donut"),
// 		$createdBy: $dash.find(".pfd-created-by"),
// 	};

// 	refresh_pfd_dashboard(report);
// }

// function refresh_pfd_dashboard(report) {
// 	if (!report._pfd) return;
// 	const filters = report.get_values ? report.get_values(true) : report.get_filter_values(true);
// 	frappe.call({
// 		method: PFD_METHOD,
// 		args: { filters: filters },
// 		callback: (r) => {
// 			if (!r.message) return;
// 			render_pfd_trip_cards(report, r.message);
// 			render_pfd_fleet_cards(report, r.message);
// 			render_pfd_fleet_overview_cards(report, r.message);
// 			render_pfd_own_fleet_cards(report, r.message);
// 			render_pfd_pipeline(report, r.message);
// 			render_pfd_donut(report, r.message);
// 			render_pfd_created_by(report, r.message);
// 		},
// 	});
// }

// function pfd_card(opts) {
// 	const $card = $(`
// 		<div class="pfd-card" style="background:${opts.bg}; color:${opts.fg}; border-radius:8px; padding:10px 12px; ${opts.onClick ? "cursor:pointer;" : ""} transition: transform .1s;">
// 			<div style="font-size:16px;">${opts.icon || ""}</div>
// 			<div style="font-size:12px; margin:6px 0 2px; opacity:0.9;">${opts.label}</div>
// 			<div style="font-size:19px; font-weight:600;">${opts.value}</div>
// 			${opts.sub ? `<div style="font-size:10px; opacity:0.8; margin-top:2px;">${opts.sub}</div>` : ""}
// 		</div>
// 	`);
// 	if (opts.onClick) {
// 		$card.on("mouseenter", () => $card.css("transform", "translateY(-2px)"));
// 		$card.on("mouseleave", () => $card.css("transform", "translateY(0)"));
// 		$card.on("click", opts.onClick);
// 	}
// 	return $card;
// }

// function render_pfd_trip_cards(report, d) {
// 	const $c = report._pfd.$trip;
// 	$c.empty();
// 	const cards = [
// 		{
// 			label: __("Total Trips"),
// 			value: d.total_trips,
// 			bg: "#eef0f2",
// 			fg: "#3b4353",
// 			icon: "🚚",
// 			onClick: () => report.set_filter_value("status", []),
// 		},
// 		{
// 			label: __("Ready to Dispatch"),
// 			value: d.ready_to_dispatch,
// 			bg: "#e3edfb",
// 			fg: "#1c5ab5",
// 			icon: "🕒",
// 			onClick: () => report.set_filter_value("status", ["Create", "Loading"]),
// 		},
// 		{
// 			label: __("In Transit"),
// 			value: d.in_transit,
// 			bg: "#fdecd2",
// 			fg: "#a15c07",
// 			icon: "🛣️",
// 			onClick: () => report.set_filter_value("status", ["Leave"]),
// 		},
// 		{
// 			label: __("At Site"),
// 			value: d.at_site,
// 			bg: "#dcf3f1",
// 			fg: "#106b63",
// 			icon: "📍",
// 			onClick: () => report.set_filter_value("status", ["Arrive"]),
// 		},
// 		{
// 			label: __("Delivered"),
// 			value: d.delivered,
// 			bg: "#dff5e3",
// 			fg: "#1e7d34",
// 			icon: "✅",
// 			onClick: () => report.set_filter_value("status", ["Delivered"]),
// 		},
// 		{
// 			label: __("Pending Trips"),
// 			value: d.pending_trips,
// 			bg: "#fbe2e0",
// 			fg: "#b5341c",
// 			icon: "⚠️",
// 			onClick: () => report.set_filter_value("status", ["Create", "Loading", "Leave", "Arrive"]),
// 		},
// 	];
// 	cards.forEach((c) => $c.append(pfd_card(c)));
// }

// function render_pfd_fleet_cards(report, d) {
// 	const $c = report._pfd.$fleet;
// 	$c.empty();
// 	const cards = [
// 		{ label: __("Total Trucks"), value: d.total_trucks, bg: "#ece7fb", fg: "#5b34b5", icon: "🚛" },
// 		{
// 			label: __("Active Trucks"),
// 			value: d.active_trucks,
// 			bg: "#e3edfb",
// 			fg: "#1c5ab5",
// 			icon: "⚙️",
// 			sub: __("In current filter"),
// 		},
// 		{
// 			label: __("Available Trucks"),
// 			value: d.available_trucks,
// 			bg: "#dff5e3",
// 			fg: "#1e7d34",
// 			icon: "🅿️",
// 			sub: __("In current filter"),
// 		},
// 	];
// 	cards.forEach((c) => $c.append(pfd_card(c)));
// }

// function render_pfd_fleet_overview_cards(report, d) {
// 	const $c = report._pfd.$fleetOverview;
// 	$c.empty();
// 	const cards = [
// 		{ label: __("Total Fleet"), value: d.total_fleet, bg: "#ece7fb", fg: "#5b34b5", icon: "🚛" },
// 		{
// 			label: __("Assigned"),
// 			value: d.assigned_trucks,
// 			bg: "#e3edfb",
// 			fg: "#1c5ab5",
// 			icon: "🔗",
// 			sub: __("Active project/customer assignment"),
// 		},
// 		{
// 			label: __("Unassigned"),
// 			value: d.unassigned_trucks,
// 			bg: "#fdecd2",
// 			fg: "#a15c07",
// 			icon: "⛔",
// 			sub: __("No active assignment"),
// 		},
// 		{
// 			label: __("Available Now"),
// 			value: d.available_now,
// 			bg: "#dff5e3",
// 			fg: "#1e7d34",
// 			icon: "🅿️",
// 			sub: __("Not on a live trip right now"),
// 		},
// 	];
// 	cards.forEach((c) => $c.append(pfd_card(c)));
// }

// function render_pfd_own_fleet_cards(report, d) {
// 	const $c = report._pfd.$ownFleet;
// 	$c.empty();
// 	const cards = [
// 		{
// 			label: __("Own Fleet"),
// 			value: d.own_total_fleet || 0,
// 			bg: "#e0f2fe",
// 			fg: "#0369a1",
// 			icon: "🏢",
// 			sub: __("Total own asset vehicles"),
// 		},
// 		{
// 			label: __("Own Assigned"),
// 			value: d.own_assigned_trucks || 0,
// 			bg: "#ede9fe",
// 			fg: "#6d28d9",
// 			icon: "🔗",
// 			sub: __("Own trucks assigned"),
// 		},
// 		{
// 			label: __("Own Active"),
// 			value: d.own_active_trucks || 0,
// 			bg: "#fef3c7",
// 			fg: "#b45309",
// 			icon: "⚙️",
// 			sub: __("Own trucks on trip"),
// 		},
// 		{
// 			label: __("Own Available"),
// 			value: d.own_available_now || 0,
// 			bg: "#dcfce7",
// 			fg: "#15803d",
// 			icon: "🅿️",
// 			sub: __("Own unassigned & ready"),
// 		},
// 	];
// 	cards.forEach((c) => $c.append(pfd_card(c)));
// }

// function render_pfd_pipeline(report, d) {
// 	const $p = report._pfd.$pipeline;
// 	$p.empty();
// 	const stages = d.pipeline;
// 	const colors = ["#c7cbd1", "#2a78d6", "#e0a239", "#1f9d92", "#2fa84f"];

// 	const $strip =$('<div style="display:flex; gap:2px;"></div>');
// 	stages.forEach((s, i) => {
// 		const flex = Math.max(s.value, 0.4);
// 		const radius =
// 			i === 0 ? "8px 0 0 8px" : i === stages.length - 1 ? "0 8px 8px 0" : "0";
// 		$strip.append(`
// 			<div style="flex:${flex}; background:${colors[i]}; color:#fff; padding:10px 8px; border-radius:${radius};">
// 				<div style="font-size:12px; opacity:0.9;">${s.label}</div>
// 				<div style="font-size:18px; font-weight:600;">${s.value}</div>
// 			</div>
// 		`);
// 	});
// 	$p.append($strip);
// }

// function render_pfd_donut(report, d) {
// 	const $d = report._pfd.$donut;
// 	$d.empty();
// 	const total = d.active_trucks + d.available_trucks || 1;
// 	const active_pct = Math.round((d.active_trucks / total) * 100);
// 	const available_pct = 100 - active_pct;

// 	const $chartWrap =$('<div style="width:150px; height:150px;"></div>');
// 	const $legend =$(`
// 		<div style="display:flex; flex-direction:column; gap:8px; font-size:13px;">
// 			<span><span style="display:inline-block; width:10px; height:10px; border-radius:2px; background:#2a78d6; margin-right:8px;"></span>${__("Active")} — ${d.active_trucks} (${active_pct}%)</span>
// 			<span><span style="display:inline-block; width:10px; height:10px; border-radius:2px; background:#e1e0d9; margin-right:8px;"></span>${__("Available")} — ${d.available_trucks} (${available_pct}%)</span>
// 		</div>
// 	`);
// 	$d.append($chartWrap).append($legend);

// 	new frappe.Chart($chartWrap[0], {
// 		data: {
// 			labels: [__("Active"), __("Available")],
// 			datasets: [{ values: [d.active_trucks, d.available_trucks] }],
// 		},
// 		type: "donut",
// 		height: 150,
// 		colors: ["#2a78d6", "#e1e0d9"],
// 		maxSlices: 2,
// 	});
// }

// function render_pfd_created_by(report, d) {
// 	const $c = report._pfd.$createdBy;
// 	$c.empty();
// 	const rows = d.created_by_breakdown || [];
// 	if (!rows.length) {
// 		$c.append(`<span class="text-muted small">${__("No waybills in the current filter")}</span>`);
// 		return;
// 	}
// 	rows.forEach((row) => {
// 		const $chip =$(`
// 			<div style="display:flex; align-items:center; gap:8px; background:#f4f5f7; border-radius:6px; padding:6px 10px; cursor:pointer;">
// 				<span style="font-size:12px; color:#3b4353;">${frappe.utils.escape_html(row.label)}</span>
// 				<span style="font-size:12px; font-weight:600; background:#fff; border-radius:10px; padding:1px 8px;">${row.value}</span>
// 			</div>
// 		`);
// 		$chip.on("mouseenter", () => $chip.css("background", "#e9ebee"));
// 		$chip.on("mouseleave", () => $chip.css("background", "#f4f5f7"));
// 		$chip.on("click", () => report.set_filter_value("created_by", row.owner));
// 		$c.append($chip);
// 	});
// }

// function bind_waybill_selection_events(report) {
// 	if (!report._selected_waybills) {
// 		report._selected_waybills = new Set();
// 	}

// 	const $wrapper = report.page.main.find(".report-wrapper");
// 	$wrapper.off("change.fleetWb").on("change.fleetWb", ".fleet-wb-select", function () {
// 		const wb = $(this).data("wb");
// 		if ($(this).is(":checked")) {
// 			report._selected_waybills.add(wb);
// 		} else {
// 			report._selected_waybills.delete(wb);
// 		}
// 		update_invoice_button_label(report);
// 	});

// 	update_invoice_button_label(report);
// }

// function setup_selection_buttons(report) {
// 	const group = __("Selection");

// 	report.page.add_inner_button(
// 		__("Select All Visible"),
// 		function () {
// 			if (!report.data || !report.data.length) return;
// 			const alreadyStaged = get_all_staged_waybills_set(report);

// 			report.data.forEach((row) => {
// 				if (row.waybill_number && !row._is_leg_row && !alreadyStaged.has(row.waybill_number)) {
// 					report._selected_waybills.add(row.waybill_number);
// 				}
// 			});

// 			report.page.main.find(".fleet-wb-select:not(:disabled)").prop("checked", true);
// 			update_invoice_button_label(report);

// 			frappe.show_alert({
// 				message: __("Selected {0} available waybill(s).", [report._selected_waybills.size]),
// 				indicator: "blue",
// 			});
// 		},
// 		group
// 	);

// 	report.page.add_inner_button(
// 		__("Clear Selection"),
// 		function () {
// 			report._selected_waybills.clear();
// 			report.page.main.find(".fleet-wb-select").prop("checked", false);
// 			update_invoice_button_label(report);
// 		},
// 		group
// 	);

// 	report.page.add_inner_button(
// 		__("Stage Batch (Custom Rate)"),
// 		function () {
// 			open_stage_batch_dialog(report);
// 		},
// 		group
// 	);
// }

// function update_invoice_button_label(report) {
// 	const selCount = report._selected_waybills ? report._selected_waybills.size : 0;
// 	const stagedBatches = report._staged_invoice_batches ? report._staged_invoice_batches.length : 0;

// 	if (report._create_invoice_btn) {
// 		if (stagedBatches > 0) {
// 			report._create_invoice_btn.html(
// 				`<i class="fa fa-file-text-o mr-1"></i> ${__("Create Invoice")} <span class="badge badge-light ml-1" style="color:#007fff; background:#fff;">${stagedBatches} Staged</span>`
// 			);
// 			report._create_invoice_btn.removeClass("btn-default").addClass("btn-primary");
// 		} else if (selCount > 0) {
// 			report._create_invoice_btn.html(
// 				`<i class="fa fa-file-text-o mr-1"></i> ${__("Create Invoice")} <span class="badge badge-light ml-1" style="color:#007fff; background:#fff;">${selCount}</span>`
// 			);
// 			report._create_invoice_btn.removeClass("btn-default").addClass("btn-primary");
// 		} else {
// 			report._create_invoice_btn.html(`<i class="fa fa-file-text-o mr-1"></i> ${__("Create Invoice")}`);
// 			report._create_invoice_btn.removeClass("btn-primary").addClass("btn-default");
// 		}
// 	}
// }

// function setup_staging_and_invoice_buttons(report) {
// 	report._create_invoice_btn = report.page.add_inner_button(__("Create Invoice"), function () {
// 		handle_create_invoice_dispatch(report);
// 	});
// }

// function setup_excel_export_button(report) {
// 	report.page.add_inner_button(
// 		__("Export Styled Excel"),
// 		function () {
// 			const filters = report.get_values ? report.get_values(true) : report.get_filter_values(true);
// 			const url = frappe.urllib.get_full_url(
// 				"/api/method/fleeto.fleeto.report.fleet_report.fleet_report.export_styled_excel?" +
// 				$.param({ filters: JSON.stringify(filters) })
// 			);
// 			window.open(url);
// 		},
// 		__("Actions")
// 	);
// }

// function open_stage_batch_dialog(report) {
// 	const rawSelected = Array.from(report._selected_waybills || []);
// 	if (!rawSelected.length) {
// 		frappe.msgprint({
// 			title: __("No Waybills Selected"),
// 			indicator: "orange",
// 			message: __("Please select waybills using the checkboxes first before staging a batch."),
// 		});
// 		return;
// 	}

// 	const alreadyStaged = get_all_staged_waybills_set(report);
// 	const freshSelected = rawSelected.filter((wb) => !alreadyStaged.has(wb));

// 	if (!freshSelected.length) {
// 		frappe.msgprint({
// 			title: __("Already Staged"),
// 			indicator: "orange",
// 			message: __("All selected waybills have already been added to earlier staged batches."),
// 		});
// 		return;
// 	}

// 	const dataRows = (report.data || []).filter((r) => !r._is_leg_row && freshSelected.includes(r.waybill_number));
// 	const deliveredWbs = dataRows.filter((r) => r.status === "Delivered").map((r) => r.waybill_number);
// 	const nonDeliveredWbs = dataRows.filter((r) => r.status !== "Delivered").map((r) => r.waybill_number);
// 	const hasNonDelivered = nonDeliveredWbs.length > 0;

// 	const customers = Array.from(new Set(dataRows.map((r) => r.customer).filter(Boolean)));
// 	const projects = Array.from(new Set(dataRows.map((r) => r.project_name_raw || r.project).filter(Boolean)));

// 	const customer = customers.length ? customers[0] : (report.get_filter_value("customer") || "");
// 	const project = projects.length ? projects[0] : (report.get_filter_value("projects") || "");

// 	const bulkPlates = (report.get_filter_value("vehicle_bulk") || "").trim();
// 	const defaultItemName = bulkPlates ? `Transport Service (${bulkPlates.substring(0, 30)}...)` : "Transport Service";

// 	const fields = [
// 		{
// 			fieldname: "customer",
// 			label: __("Customer"),
// 			fieldtype: "Link",
// 			options: "Customer",
// 			default: customer,
// 			reqd: 1,
// 		},
// 		{
// 			fieldname: "project",
// 			label: __("Project"),
// 			fieldtype: "Link",
// 			options: "Project",
// 			default: project,
// 			get_query: () => ({ filters: { customer: d.get_value("customer") || customer } }),
// 			reqd: 1,
// 		},
// 	];

// 	if (hasNonDelivered) {
// 		fields.push({
// 			fieldtype: "Section Break",
// 			label: __("Trip Status Validation"),
// 		});
// 		fields.push({
// 			fieldname: "status_warning_html",
// 			fieldtype: "HTML",
// 			options: `
// 				<div class="alert alert-warning p-2 small mb-2" style="border-radius:4px;">
// 					<i class="fa fa-info-circle mr-1"></i> Selection contains <strong>${nonDeliveredWbs.length}</strong> non-delivered trip(s) and <strong>${deliveredWbs.length}</strong> delivered trip(s).
// 				</div>
// 			`,
// 		});
// 		fields.push({
// 			fieldname: "exclude_non_delivered",
// 			label: __("Exclude Non-Delivered Trips (Keep only Delivered: {0})", [deliveredWbs.length]),
// 			fieldtype: "Check",
// 			default: 1,
// 			onchange: () => {
// 				const exclude = d.get_value("exclude_non_delivered");
// 				const targetCount = exclude ? deliveredWbs.length : freshSelected.length;
// 				d.set_df_property("batch_summary_html", "options", `
// 					<div class="small text-muted font-weight-bold mb-2">
// 						Staging <strong>${targetCount}</strong> Waybills into this batch.
// 					</div>
// 				`);
// 			},
// 		});
// 	}

// 	fields.push({ fieldtype: "Section Break", label: __("Item & Pricing Details") });
// 	fields.push({
// 		fieldname: "batch_summary_html",
// 		fieldtype: "HTML",
// 		options: `
// 			<div class="small text-muted font-weight-bold mb-2">
// 				Staging <strong>${hasNonDelivered ? deliveredWbs.length : freshSelected.length}</strong> Waybills into this batch.
// 			</div>
// 		`,
// 	});
// 	fields.push({
// 		fieldname: "item_name",
// 		label: __("Item / Service Description"),
// 		fieldtype: "Data",
// 		default: defaultItemName,
// 		reqd: 1,
// 	});
// 	fields.push({
// 		fieldname: "rate",
// 		label: __("Rate (SAR)"),
// 		fieldtype: "Currency",
// 		default: 1000,
// 		reqd: 1,
// 	});
// 	fields.push({
// 		fieldname: "uom",
// 		label: __("UOM"),
// 		fieldtype: "Link",
// 		options: "UOM",
// 		default: "Nos",
// 		reqd: 1,
// 	});
// 	fields.push({
// 		fieldname: "batch_note",
// 		label: __("Batch Reference / Vehicle Note"),
// 		fieldtype: "Data",
// 		default: bulkPlates || `Waybills: ${freshSelected.slice(0, 3).join(", ")}...`,
// 	});

// 	const d = new frappe.ui.Dialog({
// 		title: __("Stage Batch with Custom Pricing ({0} Waybills)", [freshSelected.length]),
// 		fields: fields,
// 		primary_action_label: __("Add to Invoice Staging"),
// 		primary_action: (values) => {
// 			let finalWbsToStage = freshSelected;

// 			if (hasNonDelivered && values.exclude_non_delivered) {
// 				finalWbsToStage = deliveredWbs;
// 				if (!finalWbsToStage.length) {
// 					frappe.msgprint(__("No Delivered waybills available in this selection. Uncheck 'Exclude Non-Delivered' or select delivered trips."));
// 					return;
// 				}
// 			}

// 			if (!report._staged_invoice_batches) {
// 				report._staged_invoice_batches = [];
// 			}

// 			report._staged_invoice_batches.push({
// 				customer: values.customer,
// 				project: values.project,
// 				item_name: values.item_name,
// 				rate: flt(values.rate),
// 				uom: values.uom || "Nos",
// 				qty: finalWbsToStage.length,
// 				waybills: finalWbsToStage,
// 				note: values.batch_note || "",
// 			});

// 			d.hide();
// 			report._selected_waybills.clear();
// 			update_invoice_button_label(report);
// 			report.refresh();

// 			frappe.show_alert({
// 				message: __("Batch staged! Total staged batches: {0}.", [
// 					report._staged_invoice_batches.length,
// 				]),
// 				indicator: "green",
// 			});
// 		},
// 	});

// 	d.show();
// }

// function handle_create_invoice_dispatch(report) {
// 	const staged = report._staged_invoice_batches || [];
// 	const currentSelected = Array.from(report._selected_waybills || []);
// 	const bulkPlates = (report.get_filter_value("vehicle_bulk") || "").trim();

// 	if (staged.length > 0) {
// 		open_staged_batches_review_dialog(report);
// 		return;
// 	}

// 	if (bulkPlates && currentSelected.length > 0) {
// 		frappe.confirm(
// 			__(
// 				"You have pasted vehicles into <b>Paste Vehicles / Plates</b>. Would you like to specify a custom Item Name, Rate, and UOM for these {0} waybill(s)?",
// 				[currentSelected.length]
// 			),
// 			() => open_stage_batch_dialog(report),
// 			() => execute_standard_project_pricing_invoice(report, currentSelected)
// 		);
// 		return;
// 	}

// 	if (!currentSelected.length) {
// 		frappe.msgprint({
// 			title: __("No Waybills Selected"),
// 			indicator: "orange",
// 			message: __("Please select waybills using the checkboxes or click <b>Stage Batch (Custom Rate)</b> under Selection."),
// 		});
// 		return;
// 	}

// 	execute_standard_project_pricing_invoice(report, currentSelected);
// }

// function open_staged_batches_review_dialog(report) {
// 	const staged = report._staged_invoice_batches || [];

// 	const customers = Array.from(new Set(staged.map((b) => b.customer).filter(Boolean)));
// 	if (customers.length > 1) {
// 		frappe.msgprint({
// 			title: __("Multiple Customers in Staged Batches"),
// 			indicator: "red",
// 			message: __("Staged batches contain multiple customers: <b>{0}</b>. Please clear or recreate batches for a single Customer.", [customers.join(", ")]),
// 		});
// 		return;
// 	}

// 	const customer = customers[0] || "";
// 	const project = staged[0].project || "";

// 	let tableHtml = `
// 		<div style="max-height: 260px; overflow-y: auto; border: 1px solid #e2e8f0; border-radius: 6px; margin-bottom: 12px;">
// 			<table class="table table-bordered table-sm mb-0" style="font-size: 12px;">
// 				<thead style="background: #f8fafc;">
// 					<tr>
// 						<th>#</th>
// 						<th>Item Description</th>
// 						<th class="text-center">Qty (Trips)</th>
// 						<th class="text-right">Rate (SAR)</th>
// 						<th class="text-right">Amount (SAR)</th>
// 						<th>Waybills / Note</th>
// 						<th class="text-center">Action</th>
// 					</tr>
// 				</thead>
// 				<tbody>
// 	`;

// 	let grandTotal = 0;
// 	staged.forEach((b, idx) => {
// 		const amt = b.qty * b.rate;
// 		grandTotal += amt;
// 		tableHtml += `
// 			<tr>
// 				<td>${idx + 1}</td>
// 				<td><strong>${frappe.utils.escape_html(b.item_name)}</strong></td>
// 				<td class="text-center">${b.qty}</td>
// 				<td class="text-right">${format_currency(b.rate)}</td>
// 				<td class="text-right font-weight-bold" style="color:#15803d;">${format_currency(amt)}</td>
// 				<td style="font-size:11px; color:#64748b;">${frappe.utils.escape_html(b.note || b.waybills.slice(0, 3).join(", "))}</td>
// 				<td class="text-center">
// 					<button type="button" class="btn btn-xs btn-outline-danger remove-staged-batch-btn" data-idx="${idx}">
// 						<i class="fa fa-trash"></i>
// 					</button>
// 				</td>
// 			</tr>
// 		`;
// 	});

// 	tableHtml += `
// 				</tbody>
// 				<tfoot style="background: #f1f5f9; font-weight: bold;">
// 					<tr>
// 						<td colspan="4" class="text-right">Total Invoice Amount:</td>
// 						<td class="text-right" style="color:#15803d;">${format_currency(grandTotal)}</td>
// 						<td colspan="2"></td>
// 					</tr>
// 				</tfoot>
// 			</table>
// 		</div>
// 	`;

// 	const d = new frappe.ui.Dialog({
// 		title: __("Review Staged Batches for Invoice ({0} Batches)", [staged.length]),
// 		size: "large",
// 		fields: [
// 			{ fieldtype: "HTML", fieldname: "batch_table_html" },
// 			{
// 				fieldname: "customer",
// 				label: __("Customer"),
// 				fieldtype: "Link",
// 				options: "Customer",
// 				default: customer,
// 				read_only: 1,
// 			},
// 			{
// 				fieldname: "project",
// 				label: __("Project"),
// 				fieldtype: "Link",
// 				options: "Project",
// 				default: project,
// 				reqd: 1,
// 			},
// 		],
// 		primary_action_label: __("Generate Final Sales Invoice"),
// 		primary_action: (values) => {
// 			if (!report._staged_invoice_batches || !report._staged_invoice_batches.length) {
// 				frappe.msgprint(__("No staged batches remaining."));
// 				d.hide();
// 				return;
// 			}

// 			d.hide();
// 			execute_create_staged_sales_invoice(report, values.customer, values.project, report._staged_invoice_batches);
// 		},
// 		secondary_action_label: __("Clear All Staged"),
// 		secondary_action: () => {
// 			report._staged_invoice_batches = [];
// 			update_invoice_button_label(report);
// 			report.refresh();
// 			d.hide();
// 			frappe.show_alert({ message: __("Staged invoice batches cleared."), indicator: "orange" });
// 		},
// 	});

// 	d.fields_dict.batch_table_html.$wrapper.html(tableHtml);

// 	d.$wrapper.find(".remove-staged-batch-btn").on("click", function () {
// 		const removeIdx = parseInt($(this).data("idx"));
// 		report._staged_invoice_batches.splice(removeIdx, 1);
// 		update_invoice_button_label(report);
// 		report.refresh();

// 		d.hide();
// 		if (report._staged_invoice_batches.length) {
// 			open_staged_batches_review_dialog(report);
// 		}
// 	});

// 	d.show();
// }

// function execute_create_staged_sales_invoice(report, customer, project, batches) {
// 	frappe.call({
// 		method: "fleeto.fleeto.report.fleet_report.fleet_report.create_sales_invoice_from_staged_batches",
// 		args: {
// 			customer: customer,
// 			project: project,
// 			batches: batches,
// 		},
// 		freeze: true,
// 		freeze_message: __("Creating Sales Invoice from staged batches..."),
// 		callback: (r) => {
// 			if (r.message && r.message.status === "success") {
// 				const invoice_name = r.message.sales_invoice;
// 				report._staged_invoice_batches = [];
// 				report._selected_waybills.clear();
// 				update_invoice_button_label(report);

// 				frappe.show_alert({
// 					message: __("Sales Invoice {0} created successfully.", [invoice_name]),
// 					indicator: "green",
// 				});

// 				frappe.set_route("Form", "Sales Invoice", invoice_name);
// 			}
// 		},
// 	});
// }

// function execute_standard_project_pricing_invoice(report, selected) {
// 	const dataRows = (report.data || []).filter((r) => !r._is_leg_row && selected.includes(r.waybill_number));
// 	const customers = Array.from(new Set(dataRows.map((r) => r.customer).filter(Boolean)));
// 	const projects = Array.from(new Set(dataRows.map((r) => r.project_name_raw || r.project).filter(Boolean)));

// 	const deliveredWbs = dataRows.filter((r) => r.status === "Delivered").map((r) => r.waybill_number);
// 	const nonDeliveredWbs = dataRows.filter((r) => r.status !== "Delivered").map((r) => r.waybill_number);
// 	const hasNonDelivered = nonDeliveredWbs.length > 0;

// 	if (customers.length > 1) {
// 		frappe.msgprint({
// 			title: __("Multiple Customers Selected"),
// 			indicator: "red",
// 			message: __("Selected waybills belong to multiple customers: <b>{0}</b>.<br>A Sales Invoice can only be created for a single Customer.", [customers.join(", ")]),
// 		});
// 		return;
// 	}

// 	const customer = customers.length === 1 ? customers[0] : (report.get_filter_value("customer") || "");
// 	const project = projects.length === 1 ? projects[0] : "";

// 	const fields = [
// 		{
// 			fieldname: "customer",
// 			label: __("Customer"),
// 			fieldtype: "Link",
// 			options: "Customer",
// 			default: customer,
// 			reqd: 1,
// 		},
// 		{
// 			fieldname: "project",
// 			label: __("Project"),
// 			fieldtype: "Link",
// 			options: "Project",
// 			default: project,
// 			get_query: () => ({ filters: { customer: d.get_value("customer") || customer } }),
// 			reqd: 1,
// 		},
// 	];

// 	if (hasNonDelivered) {
// 		fields.push({
// 			fieldtype: "Section Break",
// 			label: __("Trip Status Validation"),
// 		});
// 		fields.push({
// 			fieldname: "status_warning_html",
// 			fieldtype: "HTML",
// 			options: `
// 				<div class="alert alert-warning p-2 small mb-2" style="border-radius:4px;">
// 					<i class="fa fa-info-circle mr-1"></i> Selection contains <strong>${nonDeliveredWbs.length}</strong> non-delivered trip(s) and <strong>${deliveredWbs.length}</strong> delivered trip(s).
// 				</div>
// 			`,
// 		});
// 		fields.push({
// 			fieldname: "exclude_non_delivered",
// 			label: __("Exclude Non-Delivered Trips (Keep only Delivered: {0})", [deliveredWbs.length]),
// 			fieldtype: "Check",
// 			default: 1,
// 		});
// 	}

// 	const d = new frappe.ui.Dialog({
// 		title: __("Generate Invoice ({0} Waybills)", [selected.length]),
// 		fields: fields,
// 		primary_action_label: __("Generate Invoice"),
// 		primary_action: (values) => {
// 			let finalWbs = selected;
// 			if (hasNonDelivered && values.exclude_non_delivered) {
// 				finalWbs = deliveredWbs;
// 				if (!finalWbs.length) {
// 					frappe.msgprint(__("No Delivered waybills available in this selection."));
// 					return;
// 				}
// 			}

// 			d.hide();
// 			execute_create_sales_invoice_api(report, finalWbs, values.customer, values.project);
// 		},
// 	});

// 	d.show();
// }

// function execute_create_sales_invoice_api(report, waybill_ids, customer, project) {
// 	const filters = report.get_values ? report.get_values(true) : report.get_filter_values(true);

// 	frappe.call({
// 		method: "fleeto.fleeto.report.fleet_report.fleet_report.create_sales_invoice_from_report",
// 		args: {
// 			customer: customer,
// 			project: project,
// 			waybills: waybill_ids,
// 			from_date: filters.from_date || null,
// 			to_date: filters.to_date || null,
// 		},
// 		freeze: true,
// 		freeze_message: __("Building journey rates and creating Sales Invoice..."),
// 		callback: (r) => {
// 			if (r.message && r.message.status === "success") {
// 				const invoice_name = r.message.sales_invoice;
// 				report._selected_waybills.clear();
// 				update_invoice_button_label(report);

// 				frappe.show_alert({
// 					message: __("Sales Invoice {0} created successfully.", [invoice_name]),
// 					indicator: "green",
// 				});

// 				frappe.set_route("Form", "Sales Invoice", invoice_name);
// 			}
// 		},
// 	});
// }

// // function setup_column_picker_button(report) {
// // 	report.page.add_inner_button(__("Configure Columns"), function () {
// // 		const fields = (report.columns || [])
// // 			.filter((c) => c.fieldname !== "_select")
// // 			.map((c) => ({
// // 				label: c.label,
// // 				fieldname: c.fieldname,
// // 				checked: !c.hidden,
// // 			}));

// // 		const d = new frappe.ui.Dialog({
// // 			title: __("Show / Hide Report Columns"),
// // 			fields: [
// // 				{
// // 					fieldtype: "HTML",
// // 					fieldname: "col_list",
// // 				},
// // 			],
// // 			primary_action_label: __("Apply"),
// // 			primary_action: function () {
// // 				const selectedFields = [];
// // 				d.$wrapper.find("input[type='checkbox']:checked").each(function () {
// // 					selectedFields.push($(this).data("fieldname"));
// // 				});

// // 				report.columns.forEach((col) => {
// // 					if (col.fieldname !== "_select") {
// // 						col.hidden = selectedFields.includes(col.fieldname) ? 0 : 1;
// // 					}
// // 				});

// // 				if (report.datatable) {
// // 					report.datatable.destroy();
// // 					report.render_datatable();
// // 				}
// // 				d.hide();
// // 			},
// // 		});

// // 		let html = `<div style="max-height:360px; overflow-y:auto; display:grid; grid-template-columns:1fr 1fr; gap:8px;">`;
// // 		fields.forEach((f) => {
// // 			html += `
// // 				<label style="font-weight:400; font-size:12px; display:flex; align-items:center; gap:6px; cursor:pointer;">
// // 					<input type="checkbox" data-fieldname="${f.fieldname}" ${f.checked ? "checked" : ""}>
// // 					<span>${f.label}</span>
// // 				</label>
// // 			`;
// // 		});
// // 		html += `</div>`;

// // 		d.fields_dict.col_list.$wrapper.html(html);
// // 		d.show();
// // 	});
// // }

// Copyright (c) 2026, 2030ERP and contributors
// For license information, please see license.txt

const MATERIAL_COLUMNS = [
	"material_movement",
	"material",
	"weight",
	"pallet_qty",
	"truck_qty",
	"material_breakdown",
];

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
			fieldname: "waybill_number",
			label: __("Project Waybill"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				return frappe.db.get_link_options("Project Waybill", txt);
			},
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
			fieldname: "container_number",
			label: __("Container Number"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				return frappe.db.get_link_options("Waybill Container", txt);
			},
		},
		{
			fieldname: "operation_type",
			label: __("Operation Type"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				const opts = ["FULL CONTAINER", "EMPTY CONTAINER"];
				return opts
					.filter((o) => o.toLowerCase().includes((txt || "").toLowerCase()))
					.map((o) => ({ value: o, description: "" }));
			},
		},
		{
			fieldname: "route",
			label: __("Route"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				return frappe.db.get_link_options("Transport Route", txt);
			},
		},
		{
			fieldname: "loading",
			label: __("Loading Location"),
			fieldtype: "Data",
		},
		{
			fieldname: "off_loading",
			label: __("Off Loading Location"),
			fieldtype: "Data",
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
			label: __("Paste Vehicles / Plates"),
			fieldtype: "Small Text",
			placeholder: __("Paste comma-separated, newlines, or space-separated plates (e.g., 7875 XSA, 5003 XSA, 9972 RSA)"),
		},
		{
			fieldname: "hide_material_columns",
			label: __("Hide Material Columns"),
			fieldtype: "Check",
			default: 1,
			on_change: function () {
				frappe.query_report.refresh();
			},
		},
	],

	formatter: function (value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);

		if (data && data._is_leg_row) {
			if (column.fieldname === "_select") {
				return "";
			}
			if (column.fieldname === "route") {
				return `<div style="padding-left:16px; color:#2563eb; font-weight:600;">
					<i class="fa fa-level-up fa-rotate-90 text-muted mr-1"></i> ${frappe.utils.escape_html(data.route || "")}
				</div>`;
			}
			if (["loading_location", "off_loading_location", "activity"].includes(column.fieldname)) {
				return `<span style="color:#475569; font-size:11px;">${frappe.utils.escape_html(data[column.fieldname] || "")}</span>`;
			}
			if (["route_revenue", "route_lolo"].includes(column.fieldname)) {
				return `<span style="font-weight:600; color:#0f766e;">${value}</span>`;
			}
			return "";
		}

		if (column.fieldname === "_select" && data) {
			const report = frappe.query_report;
			const isStaged = is_waybill_already_staged(report, data.waybill_number);

			if (isStaged) {
				return `<div class="text-center" style="padding-top:2px;" title="${__("Already staged in an invoice batch")}">
					<span class="badge badge-warning" style="font-size:9px; padding:2px 4px; cursor:not-allowed;">✓ Staged</span>
				</div>`;
			}

			const checked = report._selected_waybills && report._selected_waybills.has(data.waybill_number);
			return `<div class="text-center" style="padding-top:2px;">
				<input type="checkbox" class="fleet-wb-select" 
					data-wb="${frappe.utils.escape_html(data.waybill_number)}" 
					data-customer="${frappe.utils.escape_html(data.customer || '')}" 
					data-project="${frappe.utils.escape_html(data.project_name_raw || data.project || '')}" 
					data-status="${frappe.utils.escape_html(data.status || '')}" 
					data-vehicle="${frappe.utils.escape_html(data.vehicle_name_raw || data.truck_number || '')}" 
					${checked ? "checked" : ""}>
			</div>`;
		}

		if (column.fieldname === "waybill_number" && data && data.waybill_number) {
			return `<a href="/app/project-waybill/${encodeURIComponent(data.waybill_number)}" target="_blank" style="font-weight:600; color:#2563eb; text-decoration:none;">${data.waybill_number}</a>`;
		}

		if (column.fieldname === "project" && data && data.project_name_raw) {
			return `<a href="/app/project/${encodeURIComponent(data.project_name_raw)}" target="_blank" style="color:#0f766e; font-weight:500; text-decoration:none;">${frappe.utils.escape_html(data.project)}</a>`;
		}

		if (column.fieldname === "customer" && data && data.customer) {
			return `<a href="/app/customer/${encodeURIComponent(data.customer)}" target="_blank" style="color:#1d4ed8; font-weight:500; text-decoration:none;">${frappe.utils.escape_html(data.customer)}</a>`;
		}

		if (column.fieldname === "booking_number" && data && data.booking_number) {
			return `<a href="/app/sales-order/${encodeURIComponent(data.booking_number)}" target="_blank" style="color:#7c3aed; font-weight:500; text-decoration:none;">${frappe.utils.escape_html(data.booking_number)}</a>`;
		}

		if (column.fieldname === "truck_number" && data && data.vehicle_name_raw) {
			return `<a href="/app/vehicle/${encodeURIComponent(data.vehicle_name_raw)}" target="_blank" style="color:#0369a1; font-weight:500; text-decoration:none;">${frappe.utils.escape_html(data.truck_number)}</a>`;
		}

		if (column.fieldname === "driver_name" && data && data.driver_name_raw) {
			return `<a href="/app/driver/${encodeURIComponent(data.driver_name_raw)}" target="_blank" style="color:#0284c7; font-weight:500; text-decoration:none;">${frappe.utils.escape_html(data.driver_name)}</a>`;
		}

		if (column.fieldname === "transporter_name" && data && data.transporter_name) {
			return `<a href="/app/supplier/${encodeURIComponent(data.transporter_name)}" target="_blank" style="color:#b45309; font-weight:500; text-decoration:none;">${frappe.utils.escape_html(data.transporter_name)}</a>`;
		}

		if (column.fieldname === "created_by" && data && data.owner_raw) {
			return `<a href="/app/user/${encodeURIComponent(data.owner_raw)}" target="_blank" style="color:#475569; text-decoration:none;">${frappe.utils.escape_html(data.created_by)}</a>`;
		}

		if (column.fieldname === "route" && data && data.legs_count > 1) {
			return `<span>${data.route || ""}</span> <span class="badge badge-info" style="font-size:10px; margin-left:4px; padding:2px 6px;">${data.legs_count} Legs</span>`;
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

		if (column.fieldname === "container_number" && data && data.container_number) {
			return `<span style="font-family:monospace; font-size:11px; background:#f1f5f9; padding:2px 5px; border-radius:3px; color:#334155;">${data.container_number}</span>`;
		}

		return value;
	},

	onload: function (report) {
		report._selected_waybills = new Set();
		report._staged_invoice_batches = [];

		build_pfd_dashboard(report);
		// setup_column_picker_button(report);
		setup_selection_buttons(report);
		setup_staging_and_invoice_buttons(report);
		setup_excel_export_button(report);
	},

	after_datatable_render: function () {
		const report = frappe.query_report;
		bind_waybill_selection_events(report);
	},
};

const PFD_METHOD =
	"fleeto.fleeto.report.fleet_report.fleet_report.get_dashboard_summary";

function is_waybill_already_staged(report, wb_name) {
	if (!report._staged_invoice_batches || !report._staged_invoice_batches.length) return false;
	return report._staged_invoice_batches.some((b) => (b.waybills || []).includes(wb_name));
}

function get_all_staged_waybills_set(report) {
	const set = new Set();
	(report._staged_invoice_batches || []).forEach((b) => {
		(b.waybills || []).forEach((wb) => set.add(wb));
	});
	return set;
}

function build_pfd_dashboard(report) {
	if (report.page.main.find(".pfd-dashboard").length) {
		refresh_pfd_dashboard(report);
		return;
	}

	const $dash = $(`
		<div class="pfd-dashboard" style="padding: 6px 0 16px;">
			<p class="text-muted small">${__("Trip status — click a card to filter this report")}</p>
			<div class="pfd-trip-cards" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(130px, 1fr)); gap:12px; margin-bottom:18px;"></div>

			<p class="text-muted small">${__("Fleet (Filtered)")}</p>
			<div class="pfd-fleet-cards" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(130px, 1fr)); gap:12px; margin-bottom:20px;"></div>

			<p style="font-size:15px; font-weight:500; margin:0 0 2px;">${__("Fleet Overview — All Trucks")}</p>
			<p style="font-size:12px; color:var(--text-muted); margin:0 0 12px;">${__("Company-wide totals · not affected by the filters above")}</p>
			<div class="pfd-fleet-overview-cards" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(130px, 1fr)); gap:12px; margin-bottom:20px;"></div>

			<p style="font-size:15px; font-weight:500; margin:0 0 2px;">${__("Own Fleet (Asset Trucks)")}</p>
			<p style="font-size:12px; color:var(--text-muted); margin:0 0 12px;">${__("Vehicles marked as Own Asset (custom_is_asset = 1)")}</p>
			<div class="pfd-own-fleet-cards" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(130px, 1fr)); gap:12px; margin-bottom:20px;"></div>

			<p class="text-muted small">${__("Trip pipeline")}</p>
			<div class="pfd-pipeline" style="margin-bottom: 20px;"></div>

			<p class="text-muted small">${__("Fleet utilization")}</p>
			<div class="pfd-donut" style="display:flex; align-items:center; gap:24px; margin-bottom: 20px;"></div>

			<p class="text-muted small">${__("Waybills by creator")}</p>
			<div class="pfd-created-by" style="display:flex; flex-wrap:wrap; gap:10px; margin-bottom: 20px;"></div>

			<hr style="margin-bottom: 16px;">
		</div>
	`);

	const $reportWrapper = report.page.main.find(".report-wrapper").first();
	if ($reportWrapper.length) {
		$dash.insertBefore($reportWrapper);
	} else {
		$dash.prependTo(report.page.main);
	}

	report._pfd = {
		$trip: $dash.find(".pfd-trip-cards"),
		$fleet: $dash.find(".pfd-fleet-cards"),
		$fleetOverview: $dash.find(".pfd-fleet-overview-cards"),
		$ownFleet: $dash.find(".pfd-own-fleet-cards"),
		$pipeline: $dash.find(".pfd-pipeline"),
		$donut: $dash.find(".pfd-donut"),
		$createdBy: $dash.find(".pfd-created-by"),
	};

	refresh_pfd_dashboard(report);
}

function refresh_pfd_dashboard(report) {
	if (!report._pfd) return;
	const filters = report.get_values ? report.get_values(true) : report.get_filter_values(true);
	frappe.call({
		method: PFD_METHOD,
		args: { filters: filters },
		callback: (r) => {
			if (!r.message) return;
			render_pfd_trip_cards(report, r.message);
			render_pfd_fleet_cards(report, r.message);
			render_pfd_fleet_overview_cards(report, r.message);
			render_pfd_own_fleet_cards(report, r.message);
			render_pfd_pipeline(report, r.message);
			render_pfd_donut(report, r.message);
			render_pfd_created_by(report, r.message);
		},
	});
}

function pfd_card(opts) {
	const $card = $(`
		<div class="pfd-card" style="background:${opts.bg}; color:${opts.fg}; border-radius:8px; padding:10px 12px; ${opts.onClick ? "cursor:pointer;" : ""} transition: transform .1s;">
			<div style="font-size:16px;">${opts.icon || ""}</div>
			<div style="font-size:12px; margin:6px 0 2px; opacity:0.9;">${opts.label}</div>
			<div style="font-size:19px; font-weight:600;">${opts.value}</div>
			${opts.sub ? `<div style="font-size:10px; opacity:0.8; margin-top:2px;">${opts.sub}</div>` : ""}
		</div>
	`);
	if (opts.onClick) {
		$card.on("mouseenter", () => $card.css("transform", "translateY(-2px)"));
		$card.on("mouseleave", () => $card.css("transform", "translateY(0)"));
		$card.on("click", opts.onClick);
	}
	return $card;
}

function render_pfd_trip_cards(report, d) {
	const $c = report._pfd.$trip;
	$c.empty();
	const cards = [
		{
			label: __("Total Trips"),
			value: d.total_trips,
			bg: "#eef0f2",
			fg: "#3b4353",
			icon: "🚚",
			onClick: () => report.set_filter_value("status", []),
		},
		{
			label: __("Ready to Dispatch"),
			value: d.ready_to_dispatch,
			bg: "#e3edfb",
			fg: "#1c5ab5",
			icon: "🕒",
			onClick: () => report.set_filter_value("status", ["Create", "Loading"]),
		},
		{
			label: __("In Transit"),
			value: d.in_transit,
			bg: "#fdecd2",
			fg: "#a15c07",
			icon: "🛣️",
			onClick: () => report.set_filter_value("status", ["Leave"]),
		},
		{
			label: __("At Site"),
			value: d.at_site,
			bg: "#dcf3f1",
			fg: "#106b63",
			icon: "📍",
			onClick: () => report.set_filter_value("status", ["Arrive"]),
		},
		{
			label: __("Delivered"),
			value: d.delivered,
			bg: "#dff5e3",
			fg: "#1e7d34",
			icon: "✅",
			onClick: () => report.set_filter_value("status", ["Delivered"]),
		},
		{
			label: __("Pending Trips"),
			value: d.pending_trips,
			bg: "#fbe2e0",
			fg: "#b5341c",
			icon: "⚠️",
			onClick: () => report.set_filter_value("status", ["Create", "Loading", "Leave", "Arrive"]),
		},
	];
	cards.forEach((c) => $c.append(pfd_card(c)));
}

function render_pfd_fleet_cards(report, d) {
	const $c = report._pfd.$fleet;
	$c.empty();
	const cards = [
		{ label: __("Total Trucks"), value: d.total_trucks, bg: "#ece7fb", fg: "#5b34b5", icon: "🚛" },
		{
			label: __("Active Trucks"),
			value: d.active_trucks,
			bg: "#e3edfb",
			fg: "#1c5ab5",
			icon: "⚙️",
			sub: __("In current filter"),
		},
		{
			label: __("Available Trucks"),
			value: d.available_trucks,
			bg: "#dff5e3",
			fg: "#1e7d34",
			icon: "🅿️",
			sub: __("In current filter"),
		},
	];
	cards.forEach((c) => $c.append(pfd_card(c)));
}

function render_pfd_fleet_overview_cards(report, d) {
	const $c = report._pfd.$fleetOverview;
	$c.empty();
	const cards = [
		{ label: __("Total Fleet"), value: d.total_fleet, bg: "#ece7fb", fg: "#5b34b5", icon: "🚛" },
		{
			label: __("Assigned"),
			value: d.assigned_trucks,
			bg: "#e3edfb",
			fg: "#1c5ab5",
			icon: "🔗",
			sub: __("Active project/customer assignment"),
		},
		{
			label: __("Unassigned"),
			value: d.unassigned_trucks,
			bg: "#fdecd2",
			fg: "#a15c07",
			icon: "⛔",
			sub: __("No active assignment"),
		},
		{
			label: __("Available Now"),
			value: d.available_now,
			bg: "#dff5e3",
			fg: "#1e7d34",
			icon: "🅿️",
			sub: __("Not on a live trip right now"),
		},
	];
	cards.forEach((c) => $c.append(pfd_card(c)));
}

function render_pfd_own_fleet_cards(report, d) {
	const $c = report._pfd.$ownFleet;
	$c.empty();
	const cards = [
		{
			label: __("Own Fleet"),
			value: d.own_total_fleet || 0,
			bg: "#e0f2fe",
			fg: "#0369a1",
			icon: "🏢",
			sub: __("Total own asset vehicles"),
		},
		{
			label: __("Own Assigned"),
			value: d.own_assigned_trucks || 0,
			bg: "#ede9fe",
			fg: "#6d28d9",
			icon: "🔗",
			sub: __("Own trucks assigned"),
		},
		{
			label: __("Own Active"),
			value: d.own_active_trucks || 0,
			bg: "#fef3c7",
			fg: "#b45309",
			icon: "⚙️",
			sub: __("Own trucks on trip"),
		},
		{
			label: __("Own Available"),
			value: d.own_available_now || 0,
			bg: "#dcfce7",
			fg: "#15803d",
			icon: "🅿️",
			sub: __("Own unassigned & ready"),
		},
	];
	cards.forEach((c) => $c.append(pfd_card(c)));
}

function render_pfd_pipeline(report, d) {
	const $p = report._pfd.$pipeline;
	$p.empty();
	const stages = d.pipeline;
	const colors = ["#c7cbd1", "#2a78d6", "#e0a239", "#1f9d92", "#2fa84f"];

	const $strip = $('<div style="display:flex; gap:2px;"></div>');
	stages.forEach((s, i) => {
		const flex = Math.max(s.value, 0.4);
		const radius =
			i === 0 ? "8px 0 0 8px" : i === stages.length - 1 ? "0 8px 8px 0" : "0";
		$strip.append(`
			<div style="flex:${flex}; background:${colors[i]}; color:#fff; padding:10px 8px; border-radius:${radius};">
				<div style="font-size:12px; opacity:0.9;">${s.label}</div>
				<div style="font-size:18px; font-weight:600;">${s.value}</div>
			</div>
		`);
	});
	$p.append($strip);
}

function render_pfd_donut(report, d) {
	const $d = report._pfd.$donut;
	$d.empty();
	const total = d.active_trucks + d.available_trucks || 1;
	const active_pct = Math.round((d.active_trucks / total) * 100);
	const available_pct = 100 - active_pct;

	const $chartWrap = $('<div style="width:150px; height:150px;"></div>');
	const $legend = $(`
		<div style="display:flex; flex-direction:column; gap:8px; font-size:13px;">
			<span><span style="display:inline-block; width:10px; height:10px; border-radius:2px; background:#2a78d6; margin-right:8px;"></span>${__("Active")} — ${d.active_trucks} (${active_pct}%)</span>
			<span><span style="display:inline-block; width:10px; height:10px; border-radius:2px; background:#e1e0d9; margin-right:8px;"></span>${__("Available")} — ${d.available_trucks} (${available_pct}%)</span>
		</div>
	`);
	$d.append($chartWrap).append($legend);

	new frappe.Chart($chartWrap[0], {
		data: {
			labels: [__("Active"), __("Available")],
			datasets: [{ values: [d.active_trucks, d.available_trucks] }],
		},
		type: "donut",
		height: 150,
		colors: ["#2a78d6", "#e1e0d9"],
		maxSlices: 2,
	});
}

function render_pfd_created_by(report, d) {
	const $c = report._pfd.$createdBy;
	$c.empty();
	const rows = d.created_by_breakdown || [];
	if (!rows.length) {
		$c.append(`<span class="text-muted small">${__("No waybills in the current filter")}</span>`);
		return;
	}
	rows.forEach((row) => {
		const $chip = $(`
			<div style="display:flex; align-items:center; gap:8px; background:#f4f5f7; border-radius:6px; padding:6px 10px; cursor:pointer;">
				<span style="font-size:12px; color:#3b4353;">${frappe.utils.escape_html(row.label)}</span>
				<span style="font-size:12px; font-weight:600; background:#fff; border-radius:10px; padding:1px 8px;">${row.value}</span>
			</div>
		`);
		$chip.on("mouseenter", () => $chip.css("background", "#e9ebee"));
		$chip.on("mouseleave", () => $chip.css("background", "#f4f5f7"));
		$chip.on("click", () => report.set_filter_value("created_by", row.owner));
		$c.append($chip);
	});
}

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
	const group = __("Selection");

	report.page.add_inner_button(
		__("Select All Visible"),
		function () {
			if (!report.data || !report.data.length) return;
			const alreadyStaged = get_all_staged_waybills_set(report);

			report.data.forEach((row) => {
				if (row.waybill_number && !row._is_leg_row && !alreadyStaged.has(row.waybill_number)) {
					report._selected_waybills.add(row.waybill_number);
				}
			});

			report.page.main.find(".fleet-wb-select:not(:disabled)").prop("checked", true);
			update_invoice_button_label(report);

			frappe.show_alert({
				message: __("Selected {0} available waybill(s).", [report._selected_waybills.size]),
				indicator: "blue",
			});
		},
		group
	);

	report.page.add_inner_button(
		__("Clear Selection"),
		function () {
			report._selected_waybills.clear();
			report.page.main.find(".fleet-wb-select").prop("checked", false);
			update_invoice_button_label(report);
		},
		group
	);

	report.page.add_inner_button(
		__("Stage Batch (Custom Rate)"),
		function () {
			open_stage_batch_dialog(report);
		},
		group
	);
}

function update_invoice_button_label(report) {
	const selCount = report._selected_waybills ? report._selected_waybills.size : 0;
	const stagedBatches = report._staged_invoice_batches ? report._staged_invoice_batches.length : 0;

	if (report._create_invoice_btn) {
		if (stagedBatches > 0) {
			report._create_invoice_btn.html(
				`<i class="fa fa-file-text-o mr-1"></i> ${__("Create Invoice")} <span class="badge badge-light ml-1" style="color:#007fff; background:#fff;">${stagedBatches} Staged</span>`
			);
			report._create_invoice_btn.removeClass("btn-default").addClass("btn-primary");
		} else if (selCount > 0) {
			report._create_invoice_btn.html(
				`<i class="fa fa-file-text-o mr-1"></i> ${__("Create Invoice")} <span class="badge badge-light ml-1" style="color:#007fff; background:#fff;">${selCount}</span>`
			);
			report._create_invoice_btn.removeClass("btn-default").addClass("btn-primary");
		} else {
			report._create_invoice_btn.html(`<i class="fa fa-file-text-o mr-1"></i> ${__("Create Invoice")}`);
			report._create_invoice_btn.removeClass("btn-primary").addClass("btn-default");
		}
	}
}

function setup_staging_and_invoice_buttons(report) {
	report._create_invoice_btn = report.page.add_inner_button(__("Create Invoice"), function () {
		handle_create_invoice_dispatch(report);
	});
}

function setup_excel_export_button(report) {
	report.page.add_inner_button(
		__("Export Styled Excel"),
		function () {
			const filters = report.get_values ? report.get_values(true) : report.get_filter_values(true);
			const url = frappe.urllib.get_full_url(
				"/api/method/fleeto.fleeto.report.fleet_report.fleet_report.export_styled_excel?" +
				$.param({ filters: JSON.stringify(filters) })
			);
			window.open(url);
		},
		__("Actions")
	);
}

function open_stage_batch_dialog(report) {
	const rawSelected = Array.from(report._selected_waybills || []);
	if (!rawSelected.length) {
		frappe.msgprint({
			title: __("No Waybills Selected"),
			indicator: "orange",
			message: __("Please select waybills using the checkboxes first before staging a batch."),
		});
		return;
	}

	const alreadyStaged = get_all_staged_waybills_set(report);
	const freshSelected = rawSelected.filter((wb) => !alreadyStaged.has(wb));

	if (!freshSelected.length) {
		frappe.msgprint({
			title: __("Already Staged"),
			indicator: "orange",
			message: __("All selected waybills have already been added to earlier staged batches."),
		});
		return;
	}

	const dataRows = (report.data || []).filter((r) => !r._is_leg_row && freshSelected.includes(r.waybill_number));
	const deliveredWbs = dataRows.filter((r) => r.status === "Delivered").map((r) => r.waybill_number);
	const nonDeliveredWbs = dataRows.filter((r) => r.status !== "Delivered").map((r) => r.waybill_number);
	const hasNonDelivered = nonDeliveredWbs.length > 0;

	// Calculate vehicle count
	const allVehiclesSet = new Set(dataRows.map((r) => r.vehicle_name_raw || r.truck_number).filter(Boolean));
	const deliveredVehiclesSet = new Set(
		dataRows.filter((r) => r.status === "Delivered").map((r) => r.vehicle_name_raw || r.truck_number).filter(Boolean)
	);

	const initialVehicleCount = hasNonDelivered ? deliveredVehiclesSet.size : allVehiclesSet.size;

	const customers = Array.from(new Set(dataRows.map((r) => r.customer).filter(Boolean)));
	const projects = Array.from(new Set(dataRows.map((r) => r.project_name_raw || r.project).filter(Boolean)));

	const customer = customers.length ? customers[0] : (report.get_filter_value("customer") || "");
	const project = projects.length ? projects[0] : (report.get_filter_value("projects") || "");

	const bulkPlates = (report.get_filter_value("vehicle_bulk") || "").trim();
	const defaultItemName = bulkPlates ? `Transport Service (${bulkPlates.substring(0, 30)}...)` : "Transport Service";

	const fields = [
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
			default: project,
			get_query: () => ({ filters: { customer: d.get_value("customer") || customer } }),
			reqd: 1,
		},
	];

	if (hasNonDelivered) {
		fields.push({
			fieldtype: "Section Break",
			label: __("Trip Status Validation"),
		});
		fields.push({
			fieldname: "status_warning_html",
			fieldtype: "HTML",
			options: `
				<div class="alert alert-warning p-2 small mb-2" style="border-radius:4px;">
					<i class="fa fa-info-circle mr-1"></i> Selection contains <strong>${nonDeliveredWbs.length}</strong> non-delivered trip(s) and <strong>${deliveredWbs.length}</strong> delivered trip(s).
				</div>
			`,
		});
		fields.push({
			fieldname: "exclude_non_delivered",
			label: __("Exclude Non-Delivered Trips (Keep only Delivered: {0})", [deliveredWbs.length]),
			fieldtype: "Check",
			default: 1,
			onchange: () => {
				const exclude = d.get_value("exclude_non_delivered");
				const targetWbs = exclude ? deliveredWbs : freshSelected;
				const targetVehicles = exclude ? deliveredVehiclesSet.size : allVehiclesSet.size;

				d.set_df_property("batch_summary_html", "options", `
					<div class="small text-muted font-weight-bold mb-2">
						Staging <strong>${targetWbs.length}</strong> Waybill(s) across <strong>${targetVehicles}</strong> Unique Vehicle(s) (Invoice Qty: ${targetVehicles}).
					</div>
				`);
				d.set_value("qty", targetVehicles);
			},
		});
	}

	fields.push({ fieldtype: "Section Break", label: __("Item & Pricing Details") });
	fields.push({
		fieldname: "batch_summary_html",
		fieldtype: "HTML",
		options: `
			<div class="small text-muted font-weight-bold mb-2">
				Staging <strong>${hasNonDelivered ? deliveredWbs.length : freshSelected.length}</strong> Waybill(s) across <strong>${initialVehicleCount}</strong> Unique Vehicle(s) (Invoice Qty: ${initialVehicleCount}).
			</div>
		`,
	});
	fields.push({
		fieldname: "item_name",
		label: __("Item / Service Description"),
		fieldtype: "Data",
		default: defaultItemName,
		reqd: 1,
	});
	fields.push({
		fieldname: "qty",
		label: __("Qty (Count of Vehicles)"),
		fieldtype: "Float",
		default: initialVehicleCount,
		read_only: 1,
		reqd: 1,
	});
	fields.push({
		fieldname: "rate",
		label: __("Rate (SAR)"),
		fieldtype: "Currency",
		default: 1000,
		reqd: 1,
	});
	fields.push({
		fieldname: "uom",
		label: __("UOM"),
		fieldtype: "Link",
		options: "UOM",
		default: "Nos",
		reqd: 1,
	});
	fields.push({
		fieldname: "batch_note",
		label: __("Batch Reference / Vehicle Note"),
		fieldtype: "Data",
		default: bulkPlates || `Waybills: ${freshSelected.slice(0, 3).join(", ")}...`,
	});

	const d = new frappe.ui.Dialog({
		title: __("Stage Batch with Custom Pricing"),
		fields: fields,
		primary_action_label: __("Add to Invoice Staging"),
		primary_action: (values) => {
			let finalWbsToStage = freshSelected;
			let vehicleCount = allVehiclesSet.size;

			if (hasNonDelivered && values.exclude_non_delivered) {
				finalWbsToStage = deliveredWbs;
				vehicleCount = deliveredVehiclesSet.size;
				if (!finalWbsToStage.length) {
					frappe.msgprint(__("No Delivered waybills available in this selection. Uncheck 'Exclude Non-Delivered' or select delivered trips."));
					return;
				}
			}

			if (!report._staged_invoice_batches) {
				report._staged_invoice_batches = [];
			}

			report._staged_invoice_batches.push({
				customer: values.customer,
				project: values.project,
				item_name: values.item_name,
				rate: flt(values.rate),
				uom: values.uom || "Nos",
				qty: flt(vehicleCount || 1), // Qty is count of vehicles
				waybills: finalWbsToStage,
				note: values.batch_note || "",
			});

			d.hide();
			report._selected_waybills.clear();
			update_invoice_button_label(report);
			report.refresh();

			frappe.show_alert({
				message: __("Batch staged! Total staged batches: {0}.", [
					report._staged_invoice_batches.length,
				]),
				indicator: "green",
			});
		},
	});

	d.show();
}

function handle_create_invoice_dispatch(report) {
	const staged = report._staged_invoice_batches || [];
	const currentSelected = Array.from(report._selected_waybills || []);
	const bulkPlates = (report.get_filter_value("vehicle_bulk") || "").trim();

	if (staged.length > 0) {
		open_staged_batches_review_dialog(report);
		return;
	}

	if (bulkPlates && currentSelected.length > 0) {
		frappe.confirm(
			__(
				"You have pasted vehicles into <b>Paste Vehicles / Plates</b>. Would you like to specify a custom Item Name, Rate, and UOM for these {0} waybill(s)?",
				[currentSelected.length]
			),
			() => open_stage_batch_dialog(report),
			() => execute_standard_project_pricing_invoice(report, currentSelected)
		);
		return;
	}

	if (!currentSelected.length) {
		frappe.msgprint({
			title: __("No Waybills Selected"),
			indicator: "orange",
			message: __("Please select waybills using the checkboxes or click <b>Stage Batch (Custom Rate)</b> under Selection."),
		});
		return;
	}

	execute_standard_project_pricing_invoice(report, currentSelected);
}

function open_staged_batches_review_dialog(report) {
	const staged = report._staged_invoice_batches || [];

	const customers = Array.from(new Set(staged.map((b) => b.customer).filter(Boolean)));
	if (customers.length > 1) {
		frappe.msgprint({
			title: __("Multiple Customers in Staged Batches"),
			indicator: "red",
			message: __("Staged batches contain multiple customers: <b>{0}</b>. Please clear or recreate batches for a single Customer.", [customers.join(", ")]),
		});
		return;
	}

	const customer = customers[0] || "";
	const project = staged[0].project || "";

	let tableHtml = `
		<div style="max-height: 260px; overflow-y: auto; border: 1px solid #e2e8f0; border-radius: 6px; margin-bottom: 12px;">
			<table class="table table-bordered table-sm mb-0" style="font-size: 12px;">
				<thead style="background: #f8fafc;">
					<tr>
						<th>#</th>
						<th>Item Description</th>
						<th class="text-center">Qty (Vehicles)</th>
						<th class="text-right">Rate (SAR)</th>
						<th class="text-right">Amount (SAR)</th>
						<th>Waybills / Note</th>
						<th class="text-center">Action</th>
					</tr>
				</thead>
				<tbody>
	`;

	let grandTotal = 0;
	staged.forEach((b, idx) => {
		const amt = b.qty * b.rate;
		grandTotal += amt;
		tableHtml += `
			<tr>
				<td>${idx + 1}</td>
				<td><strong>${frappe.utils.escape_html(b.item_name)}</strong></td>
				<td class="text-center font-weight-bold">${b.qty}</td>
				<td class="text-right">${format_currency(b.rate)}</td>
				<td class="text-right font-weight-bold" style="color:#15803d;">${format_currency(amt)}</td>
				<td style="font-size:11px; color:#64748b;">${frappe.utils.escape_html(b.note || b.waybills.slice(0, 3).join(", "))}</td>
				<td class="text-center">
					<button type="button" class="btn btn-xs btn-outline-danger remove-staged-batch-btn" data-idx="${idx}">
						<i class="fa fa-trash"></i>
					</button>
				</td>
			</tr>
		`;
	});

	tableHtml += `
				</tbody>
				<tfoot style="background: #f1f5f9; font-weight: bold;">
					<tr>
						<td colspan="4" class="text-right">Total Invoice Amount:</td>
						<td class="text-right" style="color:#15803d;">${format_currency(grandTotal)}</td>
						<td colspan="2"></td>
					</tr>
				</tfoot>
			</table>
		</div>
	`;

	const d = new frappe.ui.Dialog({
		title: __("Review Staged Batches for Invoice ({0} Batches)", [staged.length]),
		size: "large",
		fields: [
			{ fieldtype: "HTML", fieldname: "batch_table_html" },
			{
				fieldname: "customer",
				label: __("Customer"),
				fieldtype: "Link",
				options: "Customer",
				default: customer,
				read_only: 1,
			},
			{
				fieldname: "project",
				label: __("Project"),
				fieldtype: "Link",
				options: "Project",
				default: project,
				reqd: 1,
			},
		],
		primary_action_label: __("Generate Final Sales Invoice"),
		primary_action: (values) => {
			if (!report._staged_invoice_batches || !report._staged_invoice_batches.length) {
				frappe.msgprint(__("No staged batches remaining."));
				d.hide();
				return;
			}

			d.hide();
			execute_create_staged_sales_invoice(report, values.customer, values.project, report._staged_invoice_batches);
		},
		secondary_action_label: __("Clear All Staged"),
		secondary_action: () => {
			report._staged_invoice_batches = [];
			update_invoice_button_label(report);
			report.refresh();
			d.hide();
			frappe.show_alert({ message: __("Staged invoice batches cleared."), indicator: "orange" });
		},
	});

	d.fields_dict.batch_table_html.$wrapper.html(tableHtml);

	d.$wrapper.find(".remove-staged-batch-btn").on("click", function () {
		const removeIdx = parseInt($(this).data("idx"));
		report._staged_invoice_batches.splice(removeIdx, 1);
		update_invoice_button_label(report);
		report.refresh();

		d.hide();
		if (report._staged_invoice_batches.length) {
			open_staged_batches_review_dialog(report);
		}
	});

	d.show();
}

function execute_create_staged_sales_invoice(report, customer, project, batches) {
	frappe.call({
		method: "fleeto.fleeto.report.fleet_report.fleet_report.create_sales_invoice_from_staged_batches",
		args: {
			customer: customer,
			project: project,
			batches: batches,
		},
		freeze: true,
		freeze_message: __("Creating Sales Invoice from staged batches..."),
		callback: (r) => {
			if (r.message && r.message.status === "success") {
				const invoice_name = r.message.sales_invoice;
				report._staged_invoice_batches = [];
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

function execute_standard_project_pricing_invoice(report, selected) {
	const dataRows = (report.data || []).filter((r) => !r._is_leg_row && selected.includes(r.waybill_number));
	const customers = Array.from(new Set(dataRows.map((r) => r.customer).filter(Boolean)));
	const projects = Array.from(new Set(dataRows.map((r) => r.project_name_raw || r.project).filter(Boolean)));

	const deliveredWbs = dataRows.filter((r) => r.status === "Delivered").map((r) => r.waybill_number);
	const nonDeliveredWbs = dataRows.filter((r) => r.status !== "Delivered").map((r) => r.waybill_number);
	const hasNonDelivered = nonDeliveredWbs.length > 0;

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

	const fields = [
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
			default: project,
			get_query: () => ({ filters: { customer: d.get_value("customer") || customer } }),
			reqd: 1,
		},
	];

	if (hasNonDelivered) {
		fields.push({
			fieldtype: "Section Break",
			label: __("Trip Status Validation"),
		});
		fields.push({
			fieldname: "status_warning_html",
			fieldtype: "HTML",
			options: `
				<div class="alert alert-warning p-2 small mb-2" style="border-radius:4px;">
					<i class="fa fa-info-circle mr-1"></i> Selection contains <strong>${nonDeliveredWbs.length}</strong> non-delivered trip(s) and <strong>${deliveredWbs.length}</strong> delivered trip(s).
				</div>
			`,
		});
		fields.push({
			fieldname: "exclude_non_delivered",
			label: __("Exclude Non-Delivered Trips (Keep only Delivered: {0})", [deliveredWbs.length]),
			fieldtype: "Check",
			default: 1,
		});
	}

	const d = new frappe.ui.Dialog({
		title: __("Generate Invoice ({0} Waybills)", [selected.length]),
		fields: fields,
		primary_action_label: __("Generate Invoice"),
		primary_action: (values) => {
			let finalWbs = selected;
			if (hasNonDelivered && values.exclude_non_delivered) {
				finalWbs = deliveredWbs;
				if (!finalWbs.length) {
					frappe.msgprint(__("No Delivered waybills available in this selection."));
					return;
				}
			}

			d.hide();
			execute_create_sales_invoice_api(report, finalWbs, values.customer, values.project);
		},
	});

	d.show();
}

function execute_create_sales_invoice_api(report, waybill_ids, customer, project) {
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