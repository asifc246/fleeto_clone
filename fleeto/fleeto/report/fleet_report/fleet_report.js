const MATERIAL_COLUMNS = [
	"material_movement",
	"material",
	"weight",
	"pallet_qty",
	"truck_qty",
	"material_breakdown",
];

// [fieldname, label] for the "Hide <column>" checkboxes
const HIDE_COLUMN_FILTERS = [
	["hide_to_type", "To Type"],
	["hide_shipping_line", "Shipping Line"],
	["hide_vessel", "Vessel"],
	["hide_voy", "Voyage (VOY)"],
	["hide_pol", "POL"],
	["hide_plant", "Plant"],
	["hide_vessel_departure_date", "Vessel Departure Date"],
];

// Always visible: from_date, to_date, projects, vehicle, driver, transporter, operation_type,
// route, activity, order_cr_number, status, transportation_system, vehicle_bulk.
// Everything listed here goes under the "More Filters" toggle.
const SECONDARY_FILTERS = [
	"waybill_number",
	"company",
	"customer",
	"project_type",
	"vehicle_group",
	"booking_number",
	"container_number",
	"loading",
	"off_loading",
	"pricing_rule",
	"created_by",
	"delivery_number",
	"shipment_number",
	"material",
	"material_movement",
	"invoicing_status",
	"trip_amount_status",
	"diesel_money_status",
	"show_legs",
	"show_material_columns",
	"show_revenue_lolo",
	...HIDE_COLUMN_FILTERS.map((f) => f[0]),
];

// Filters shown with a highlight (tinted box + accent bar + bold label)
const HIGHLIGHT_FILTERS = [
	"projects",
	"vehicle",
	"transporter",
	"operation_type",
	"route",
	"activity",
	"order_cr_number",
	"status",
	"transportation_system",
	"loading",
	"off_loading",
	"diesel_money_status",
	"trip_amount_status",
];

// Payment status options for Trip Amount (Expense Claim) and Diesel Money (Fleet Trip Expense)
const PAYMENT_STATUS_OPTIONS = ["Not Created", "Unpaid", "Partly Paid", "Paid"];

// ---------------------------------------------------------------------------
// Hard reload once each time the report is opened (closest JS equivalent of Ctrl+Shift+R)
// ---------------------------------------------------------------------------

const HARD_RELOAD_KEY = "fleet_report_hard_reloaded";
let hard_reload_route_bound = false;

function hard_reload_once() {
	if (!hard_reload_route_bound) {
		hard_reload_route_bound = true;
		// leaving the report re-arms the reload for the next time it's opened
		frappe.router.on("change", () => {
			const route = frappe.get_route();
			if (!(route[0] === "query-report" && route[1] === "Fleet Report")) {
				sessionStorage.removeItem(HARD_RELOAD_KEY);
			}
		});
	}

	if (sessionStorage.getItem(HARD_RELOAD_KEY)) return false;
	sessionStorage.setItem(HARD_RELOAD_KEY, "1");

	const tasks = [];
	if (window.caches) {
		tasks.push(caches.keys().then((ks) => Promise.all(ks.map((k) => caches.delete(k)))));
	}
	if (navigator.serviceWorker) {
		tasks.push(
			navigator.serviceWorker
				.getRegistrations()
				.then((rs) => Promise.all(rs.map((r) => r.unregister())))
		);
	}
	Promise.all(tasks)
		.catch(() => {})
		.finally(() => window.location.reload());
	return true;
}

function payment_status_options(txt) {
	return PAYMENT_STATUS_OPTIONS.filter((o) =>
		o.toLowerCase().includes((txt || "").toLowerCase())
	).map((o) => ({ value: o, description: "" }));
}

frappe.query_reports["Fleet Report"] = {
	// Order matters for the layout: the 12 primary filters come first (4 columns x 3 rows),
	// "Paste Vehicles / Plates" sits on the right, then the collapsible filters follow.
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
			fieldname: "operation_type",
			label: __("Operation Type"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				const opts = [
					"FULL CONTAINER",
					"EMPTY CONTAINER",
					"LIQUID",
					"POLYMERS",
					"PLANT_LIVE LOADING",
				];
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
			fieldname: "order_cr_number",
			label: __("Order / CR Number"),
			fieldtype: "Data",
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
			fieldname: "transportation_system",
			label: __("Transportation System"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				return frappe.db.get_link_options("Transportation system", txt);
			},
		},
		{
			fieldname: "vehicle_bulk",
			label: __("Paste Vehicles / Plates"),
			fieldtype: "Small Text",
			placeholder: __(
				"Paste comma-separated, newlines, or space-separated plates (e.g., 7875 XSA, 5003 XSA, 9972 RSA)"
			),
		},

		// ---- everything below lives under "More Filters" ----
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
			fieldname: "vehicle_group",
			label: __("Vehicle Group"),
			fieldtype: "Link",
			options: "Vehicle Group",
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
			fieldname: "invoicing_status",
			label: __("Invoicing Status"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				const options = ["Uninvoiced", "Invoiced", "Non-chargeable"];
				return options
					.filter((o) => o.toLowerCase().includes((txt || "").toLowerCase()))
					.map((o) => ({ value: o, description: "" }));
			},
		},
		{
			fieldname: "trip_amount_status",
			label: __("Trip Amount Status"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				return payment_status_options(txt);
			},
		},
		{
			fieldname: "diesel_money_status",
			label: __("Diesel Money Status"),
			fieldtype: "MultiSelectList",
			get_data: function (txt) {
				return ["Not Created", "Unpaid", "Paid"]
					.filter((o) => o.toLowerCase().includes((txt || "").toLowerCase()))
					.map((o) => ({ value: o, description: "" }));
			},
		},
		{
			fieldname: "show_legs",
			label: __("Show Multiple Legs"),
			fieldtype: "Check",
			default: 0,
			on_change: function () {
				frappe.query_report.refresh();
			},
		},
		{
			// NOTE: Frappe never sends unchecked Check filters to the server, so this has to be a
			// "Show" checkbox with default 0. (A "Hide ..." checkbox with default 1 can never be
			// switched off, which is why the material columns were not showing before.)
			fieldname: "show_material_columns",
			label: __("Show Material Columns"),
			fieldtype: "Check",
			default: 0,
			on_change: function () {
				frappe.query_report.refresh();
			},
		},
		{
			// Revenue and LOLO Charge are hidden by default (same "Show" pattern as above)
			fieldname: "show_revenue_lolo",
			label: __("Show Revenue & LOLO Charge"),
			fieldtype: "Check",
			default: 0,
			on_change: function () {
				frappe.query_report.refresh();
			},
		},
		...HIDE_COLUMN_FILTERS.map(([fieldname, label]) => ({
			fieldname: fieldname,
			label: __("Hide {0}", [label]),
			fieldtype: "Check",
			default: 0,
			on_change: function () {
				frappe.query_report.refresh();
			},
		})),
	],

	formatter: function (value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);

		if (data && data._is_leg_row) {
			if (column.fieldname === "_select") {
				return "";
			}
			if (column.fieldname === "route") {
				return `<div style="padding-left:16px; color:#2563eb; font-weight:600;">
					<i class="fa fa-level-up fa-rotate-90 text-muted mr-1"></i> ${frappe.utils.escape_html(
						data.route || ""
					)}
				</div>`;
			}
			if (
				["loading_location", "off_loading_location", "activity"].includes(column.fieldname)
			) {
				return `<span style="color:#475569; font-size:11px;">${frappe.utils.escape_html(
					data[column.fieldname] || ""
				)}</span>`;
			}
			if (["route_revenue", "route_lolo"].includes(column.fieldname)) {
				return `<span style="font-weight:600; color:#0f766e;">${value}</span>`;
			}
			return "";
		}

		if (["trip_amount_status", "diesel_money_status"].includes(column.fieldname) && data) {
			const st = data[column.fieldname] || "";
			if (!st) return "";
			const payStyle = {
				"Not Created": "background:#f1f5f9; color:#475569; border:1px solid #cbd5e1;",
				Unpaid: "background:#fffbeb; color:#b45309; border:1px solid #fde68a;",
				"Partly Paid": "background:#eff6ff; color:#1d4ed8; border:1px solid #bfdbfe;",
				Paid: "background:#f0fdf4; color:#15803d; border:1px solid #bbf7d0;",
			};
			return `<span style="display:inline-block; padding:2px 8px; border-radius:12px; font-size:11px; font-weight:600; ${
				payStyle[st] || "background:#f8fafc; color:#64748b;"
			}">${frappe.utils.escape_html(st)}</span>`;
		}

		if (column.fieldname === "_select" && data) {
			const report = frappe.query_report;
			const isStaged = is_waybill_already_staged(report, data.waybill_number);

			if (isStaged) {
				return `<div class="text-center" style="padding-top:2px;" title="${__(
					"Already staged in an invoice batch"
				)}">
					<span class="badge badge-warning" style="font-size:9px; padding:2px 4px; cursor:not-allowed;">✓ Staged</span>
				</div>`;
			}

			const checked =
				report._selected_waybills && report._selected_waybills.has(data.waybill_number);
			return `<div class="text-center" style="padding-top:2px;">
				<input type="checkbox" class="fleet-wb-select"
					data-wb="${frappe.utils.escape_html(data.waybill_number)}"
					data-customer="${frappe.utils.escape_html(data.customer || "")}"
					data-project="${frappe.utils.escape_html(data.project_name_raw || data.project || "")}"
					data-status="${frappe.utils.escape_html(data.status || "")}"
					data-vehicle="${frappe.utils.escape_html(data.vehicle_name_raw || data.truck_number || "")}"
					${checked ? "checked" : ""}>
			</div>`;
		}

		if (column.fieldname === "waybill_number" && data && data.waybill_number) {
			return `<a href="/app/project-waybill/${encodeURIComponent(
				data.waybill_number
			)}" target="_blank" style="font-weight:600; color:#2563eb; text-decoration:none;">${
				data.waybill_number
			}</a>`;
		}

		if (column.fieldname === "project" && data && data.project_name_raw) {
			return `<a href="/app/project/${encodeURIComponent(
				data.project_name_raw
			)}" target="_blank" style="color:#0f766e; font-weight:500; text-decoration:none;">${frappe.utils.escape_html(
				data.project
			)}</a>`;
		}

		if (column.fieldname === "customer" && data && data.customer) {
			return `<a href="/app/customer/${encodeURIComponent(
				data.customer
			)}" target="_blank" style="color:#1d4ed8; font-weight:500; text-decoration:none;">${frappe.utils.escape_html(
				data.customer
			)}</a>`;
		}

		if (column.fieldname === "booking_number" && data && data.booking_number) {
			return `<a href="/app/sales-order/${encodeURIComponent(
				data.booking_number
			)}" target="_blank" style="color:#7c3aed; font-weight:500; text-decoration:none;">${frappe.utils.escape_html(
				data.booking_number
			)}</a>`;
		}

		if (column.fieldname === "truck_number" && data && data.vehicle_name_raw) {
			return `<a href="/app/vehicle/${encodeURIComponent(
				data.vehicle_name_raw
			)}" target="_blank" style="color:#0369a1; font-weight:500; text-decoration:none;">${frappe.utils.escape_html(
				data.truck_number
			)}</a>`;
		}

		if (column.fieldname === "vehicle_group" && data && data.vehicle_group) {
			return `<a href="/app/vehicle-group/${encodeURIComponent(
				data.vehicle_group
			)}" target="_blank" style="color:#4f46e5; font-weight:500; text-decoration:none;">${frappe.utils.escape_html(
				data.vehicle_group
			)}</a>`;
		}

		if (column.fieldname === "driver_name" && data && data.driver_name_raw) {
			return `<a href="/app/driver/${encodeURIComponent(
				data.driver_name_raw
			)}" target="_blank" style="color:#0284c7; font-weight:500; text-decoration:none;">${frappe.utils.escape_html(
				data.driver_name
			)}</a>`;
		}

		if (column.fieldname === "transporter_name" && data && data.transporter_name) {
			return `<a href="/app/supplier/${encodeURIComponent(
				data.transporter_name
			)}" target="_blank" style="color:#b45309; font-weight:500; text-decoration:none;">${frappe.utils.escape_html(
				data.transporter_name
			)}</a>`;
		}

		if (column.fieldname === "created_by" && data && data.owner_raw) {
			return `<a href="/app/user/${encodeURIComponent(
				data.owner_raw
			)}" target="_blank" style="color:#475569; text-decoration:none;">${frappe.utils.escape_html(
				data.created_by
			)}</a>`;
		}

		if (column.fieldname === "route" && data && data.legs_count > 1) {
			return `<span>${
				data.route || ""
			}</span> <span class="badge badge-info" style="font-size:10px; margin-left:4px; padding:2px 6px;">${
				data.legs_count
			} Legs</span>`;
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

		if (column.fieldname === "invoicing_status" && data) {
			const st = data.invoicing_status || "";
			if (!st) return "";
			const invStyle = {
				Uninvoiced: "background:#fffbeb; color:#b45309; border:1px solid #fde68a;",
				Invoiced: "background:#f0fdf4; color:#15803d; border:1px solid #bbf7d0;",
				"Non-chargeable": "background:#f1f5f9; color:#475569; border:1px solid #cbd5e1;",
			};
			return `<span style="display:inline-block; padding:2px 8px; border-radius:12px; font-size:11px; font-weight:600; ${
				invStyle[st] || "background:#f8fafc; color:#64748b;"
			}">${frappe.utils.escape_html(st)}</span>`;
		}

		if (column.fieldname === "container_number" && data && data.container_number) {
			return `<span style="font-family:monospace; font-size:11px; background:#f1f5f9; padding:2px 5px; border-radius:3px; color:#334155;">${data.container_number}</span>`;
		}

		return value;
	},

	onload: function (report) {
		// Clear caches + reload once per open (see hard_reload_once)
		if (hard_reload_once()) return;

		report._selected_waybills = new Set();
		report._staged_invoice_batches = [];
		report._dashboard_enabled = false;

		build_pfd_dashboard(report);
		setup_selection_buttons(report);
		setup_staging_and_invoice_buttons(report);
		setup_excel_export_button(report);
		setup_prepared_report_toggle(report);
		setup_filter_layout(report);
		setup_more_filters_toggle(report);

		if (report.page && report.page.fields_dict) {
			Object.keys(report.page.fields_dict).forEach((fieldname) => {
				const field = report.page.fields_dict[fieldname];
				if (field && field.$input) {
					field.$input.on("change", () => {
						refresh_pfd_dashboard_debounced(report);
						update_more_filters_label(report);
					});
				}
			});
		}
	},

	after_datatable_render: function () {
		const report = frappe.query_report;
		bind_waybill_selection_events(report);
		refresh_pfd_dashboard_debounced(report);
		apply_more_filters_visibility(report);
		update_more_filters_label(report);
	},
};

const PFD_METHOD = "fleeto.fleeto.report.fleet_report.fleet_report.get_dashboard_summary";

let pfd_refresh_timer = null;
function refresh_pfd_dashboard_debounced(report) {
	clearTimeout(pfd_refresh_timer);
	pfd_refresh_timer = setTimeout(() => {
		refresh_pfd_dashboard(report);
	}, 120);
}

function get_current_filters(report) {
	let filters = {};

	if (report.get_values) {
		try {
			filters = Object.assign({}, report.get_values() || {});
		} catch (e) {}
	}

	if (report.page && report.page.fields_dict) {
		Object.keys(report.page.fields_dict).forEach((k) => {
			const field = report.page.fields_dict[k];
			if (field && typeof field.get_value === "function") {
				const val = field.get_value();
				if (
					val !== undefined &&
					val !== null &&
					val !== "" &&
					!(Array.isArray(val) && !val.length)
				) {
					filters[k] = val;
				}
			}
		});
	}

	return filters;
}

// MultiSelectList filters return arrays; dialogs and API calls need a single value
function first_value(v) {
	if (Array.isArray(v)) return v.length ? v[0] : "";
	return v || "";
}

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

// Opens a blank tab synchronously inside the click handler (so popup blockers allow it)
function open_pending_tab() {
	const tab = window.open("", "_blank");
	try {
		if (tab) {
			tab.document.body.innerHTML = `<p style="font-family:sans-serif; padding:24px; color:#475569;">${__(
				"Creating invoice…"
			)}</p>`;
		}
	} catch (e) {}
	return tab;
}

// ---------------------------------------------------------------------------
// Filter layout (grid) and collapsible "More Filters" section
// ---------------------------------------------------------------------------

function setup_filter_layout(report) {
	if (!$("#fleet-report-filter-style").length) {
		$(`<style id="fleet-report-filter-style">
			.fleet-filter-grid:not(.hide) {
				display: grid !important;
				grid-template-columns: repeat(6, minmax(0, 1fr));
				gap: 2px 14px;
				margin: 0 !important;
				padding: 0 0 6px 0;
				align-items: start;
			}
			.fleet-filter-grid > * {
				width: auto !important;
				max-width: none !important;
				flex: none !important;
				float: none !important;
				min-width: 0;
				padding: 0 !important;
				margin: 0 0 4px 0 !important;
			}
			.fleet-filter-grid > .fleet-filter-bulk {
				grid-column: 5 / span 2;
				grid-row: 1 / span 3;
				position: relative;
				align-self: stretch;
				min-height: 96px;
			}
			.fleet-filter-grid > .fleet-filter-bulk textarea {
				position: absolute;
				top: 0;
				left: 0;
				width: 100%;
				height: 100% !important;
				min-height: 0 !important;
				resize: none;
			}
			.fleet-filter-grid > [data-fieldtype="Check"] {
				align-self: end;
			}
			.fleet-filter-grid > .fleet-filter-highlight {
				background: rgba(37, 99, 235, 0.40);
				border-left: 3px solid #2563eb;
				border-radius: 6px;
				padding: 4px 8px 2px 8px !important;
			}
			.fleet-filter-grid > .fleet-filter-highlight .control-label,
			.fleet-filter-grid > .fleet-filter-highlight label {
				font-weight: 600;
				color: #1d4ed8;
			}
			.fleet-filter-grid > .fleet-filter-highlight .form-control,
			.fleet-filter-grid > .fleet-filter-highlight .input-with-feedback {
				border-color: #93c5fd;
			}
			[data-theme="dark"] .fleet-filter-grid > .fleet-filter-highlight .control-label,
			[data-theme="dark"] .fleet-filter-grid > .fleet-filter-highlight label {
				color: #93c5fd;
			}
			@media (max-width: 991px) {
				.fleet-filter-grid:not(.hide) { grid-template-columns: repeat(2, minmax(0, 1fr)); }
				.fleet-filter-grid > .fleet-filter-bulk { grid-column: 1 / -1; grid-row: auto; }
			}
		</style>`).appendTo("head");
	}

	const anchor = report.page.fields_dict.from_date;
	if (!anchor || !anchor.$wrapper) return;

	const $container = anchor.$wrapper.parent();
	$container.addClass("fleet-filter-grid");
	report._filter_container = $container;

	const bulk = report.page.fields_dict.vehicle_bulk;
	if (bulk && bulk.$wrapper) {
		get_filter_item(report, bulk).addClass("fleet-filter-bulk");
	}

	HIGHLIGHT_FILTERS.forEach((fn) => {
		const f = report.page.fields_dict[fn];
		if (f && f.$wrapper) {
			get_filter_item(report, f).addClass("fleet-filter-highlight");
		}
	});
}

// The element that is a direct child of the filter container (what the grid lays out)
function get_filter_item(report, field) {
	const $container = report._filter_container;
	if ($container && $container.length) {
		const $item = field.$wrapper.parentsUntil($container).last();
		if ($item.length) return $item;
	}
	return field.$wrapper;
}

function apply_more_filters_visibility(report) {
	if (!report.page || !report.page.fields_dict) return;
	const open = !!report._more_filters_open;
	SECONDARY_FILTERS.forEach((fn) => {
		const field = report.page.fields_dict[fn];
		if (field && field.$wrapper) {
			get_filter_item(report, field).toggle(open);
		}
	});
}

function count_active_secondary_filters(report) {
	if (!report.page || !report.page.fields_dict) return 0;
	return SECONDARY_FILTERS.filter((fn) => {
		const field = report.page.fields_dict[fn];
		if (!field) return false;
		const val = field.get_value();
		if (field.df.fieldtype === "Check") return cint(val) !== cint(field.df.default);
		if (fn === "company") return false; // default company is always set
		return Array.isArray(val) ? val.length > 0 : !!val;
	}).length;
}

function update_more_filters_label(report) {
	if (!report._more_filters_btn) return;
	const n = count_active_secondary_filters(report);
	const icon = report._more_filters_open ? "fa-chevron-up" : "fa-chevron-down";
	report._more_filters_btn.html(
		`<i class="fa ${icon} mr-1"></i> ${__("More Filters")}${
			n ? ` <span class="badge badge-info ml-1">${n}</span>` : ""
		}`
	);
}

function setup_more_filters_toggle(report) {
	report._more_filters_open = false;
	report._more_filters_btn = report.page.add_inner_button(__("More Filters"), function () {
		report._more_filters_open = !report._more_filters_open;
		apply_more_filters_visibility(report);
		update_more_filters_label(report);
	});
	apply_more_filters_visibility(report);
	update_more_filters_label(report);
}

// ---------------------------------------------------------------------------
// Truck / waybill grouping helpers (used by invoice staging)
// ---------------------------------------------------------------------------

function build_truck_groups(report, waybills, prebuiltRowMap) {
	let rowMap = prebuiltRowMap;
	if (!rowMap) {
		rowMap = {};
		(report.data || []).forEach((r) => {
			if (!r._is_leg_row && r.waybill_number) rowMap[r.waybill_number] = r;
		});
	}
	const groups = {};
	waybills.forEach((wb) => {
		const r = rowMap[wb] || {};
		const key = r.vehicle_name_raw || r.truck_number || __("Unknown");
		if (!groups[key]) {
			groups[key] = { vehicle: key, truck_number: r.truck_number || key, waybills: [] };
		}
		groups[key].waybills.push(wb);
	});
	return Object.values(groups);
}

function render_truck_groups_html(groups) {
	if (!groups || !groups.length) {
		return `<div class="text-muted small">${__("No waybills")}</div>`;
	}
	return groups
		.map(
			(g) => `
			<div style="margin-bottom:5px; line-height:1.9;">
				<span class="badge badge-info" style="font-size:11px; padding:3px 7px;">🚛 ${frappe.utils.escape_html(
					g.truck_number
				)}</span>
				<span class="text-muted small">(${g.waybills.length})</span>
				${g.waybills
					.map(
						(w) =>
							`<span style="font-size:11px; font-family:monospace; background:#f1f5f9; padding:1px 6px; border-radius:3px; margin-right:3px; color:#334155;">${frappe.utils.escape_html(
								w
							)}</span>`
					)
					.join("")}
			</div>`
		)
		.join("");
}

// ---------------------------------------------------------------------------
// Dashboard (hidden by default; shown only to the role set in Fleeto Settings > Dashboard Cards Role)
// ---------------------------------------------------------------------------

function build_pfd_dashboard(report) {
	if (report.page.main.find(".pfd-dashboard").length) {
		refresh_pfd_dashboard(report);
		return;
	}

	const $dash = $(`
		<div class="pfd-dashboard" style="padding: 6px 0 16px; display:none;">
			<p class="text-muted small">${__("Trip status — click a card to filter this report")}</p>
			<div class="pfd-trip-cards" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(130px, 1fr)); gap:12px; margin-bottom:18px;"></div>

			<p class="text-muted small">${__("Fleet (Filtered)")}</p>
			<div class="pfd-fleet-cards" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(130px, 1fr)); gap:12px; margin-bottom:20px;"></div>

			<p style="font-size:15px; font-weight:500; margin:0 0 2px;">${__(
				"Fleet Overview — All Trucks"
			)}</p>
			<p style="font-size:12px; color:var(--text-muted); margin:0 0 12px;">${__(
				"Company-wide totals · not affected by the filters above"
			)}</p>
			<div class="pfd-fleet-overview-cards" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(130px, 1fr)); gap:12px; margin-bottom:20px;"></div>

			<p style="font-size:15px; font-weight:500; margin:0 0 2px;">${__("Own Fleet (Asset Trucks)")}</p>
			<p style="font-size:12px; color:var(--text-muted); margin:0 0 12px;">${__(
				"Vehicles marked as Own Asset"
			)}</p>
			<div class="pfd-own-fleet-cards" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(130px, 1fr)); gap:12px; margin-bottom:20px;"></div>

			<div class="pfd-pipeline-row" style="display:flex; flex-wrap:wrap; align-items:flex-start; gap:24px; margin-bottom:20px;">
	<div style="flex:1 1 360px; min-width:0;">
		<p class="text-muted small">${__("Trip pipeline")}</p>
		<div class="pfd-pipeline" style="margin-bottom:20px;"></div>

		<p class="text-muted small pfd-created-by-title">${__("Waybills by creator")}</p>
		<div class="pfd-created-by" style="display:flex; flex-wrap:wrap; gap:10px; max-height:220px; overflow-y:auto;"></div>

		<div class="pfd-user-activity" style="margin-top:16px;"></div>
	</div>
	<div style="flex:0 0 460px; max-width:100%;">
		<p class="text-muted small">${__("Fleet utilization")}</p>
		<div class="pfd-donut" style="display:flex; align-items:center; gap:32px; padding:16px 24px; border:1px solid var(--border-color); border-radius:12px;"></div>
	</div>
</div>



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
		$wrapper: $dash,
		$trip: $dash.find(".pfd-trip-cards"),
		$fleet: $dash.find(".pfd-fleet-cards"),
		$fleetOverview: $dash.find(".pfd-fleet-overview-cards"),
		$ownFleet: $dash.find(".pfd-own-fleet-cards"),
		$pipeline: $dash.find(".pfd-pipeline"),
		$donut: $dash.find(".pfd-donut"),
		$createdBy: $dash.find(".pfd-created-by"),
		$createdByTitle: $dash.find(".pfd-created-by-title"),
		$userActivity: $dash.find(".pfd-user-activity"),
	};

	refresh_pfd_dashboard(report);
}

let pfd_request_seq = 0;

function refresh_pfd_dashboard(report) {
	if (!report._pfd) return;
	const filters = get_current_filters(report);
	const seq = ++pfd_request_seq; // only the latest request may render

	frappe.call({
		method: PFD_METHOD,
		args: {
			filters: JSON.stringify(filters),
		},
		headers: {
			"Cache-Control": "no-cache",
		},
		callback: (r) => {
			if (seq !== pfd_request_seq) return; // stale response, ignore
			if (!r.message) return;
			const d = r.message;

			// The server only returns the cards for the role set in Fleeto Settings
			report._dashboard_enabled = !!d.dashboard_enabled;
			if (!d.dashboard_enabled) {
				report._pfd.$wrapper.hide();
				return;
			}
			report._pfd.$wrapper.show();

			[
				render_pfd_trip_cards,
				render_pfd_fleet_cards,
				render_pfd_fleet_overview_cards,
				render_pfd_own_fleet_cards,
				render_pfd_pipeline,
				render_pfd_donut,
				render_pfd_created_by,
				render_pfd_user_activity,
			].forEach((fn) => {
				try {
					fn(report, d);
				} catch (e) {
					console.error("Dashboard render failed:", fn.name, e);
				}
			});
		},
		error: () => {
			if (seq !== pfd_request_seq) return;
			console.error("Dashboard summary failed");
		},
	});
}

function ensure_pfd_card_style() {
	if ($("#pfd-card-style").length) return;
	$(`<style id="pfd-card-style">
		.pfd-card {
			border: 1px solid transparent;
			border-radius: 12px;
			padding: 14px 16px;
			transition: transform .15s, border-color .15s, box-shadow .15s;
			position: relative;
		}
		.pfd-card.pfd-clickable { cursor: pointer; }
		.pfd-card.pfd-clickable:hover {
			transform: translateY(-2px);
			box-shadow: 0 4px 12px rgba(15, 23, 42, 0.12);
		}
		.pfd-card.pfd-active {
			border-color: var(--pfd-accent);
			box-shadow: 0 0 0 2px var(--pfd-accent);
		}
		.pfd-card-head { display: flex; align-items: center; gap: 10px; margin-bottom: 10px; }
		.pfd-card-icon {
			width: 34px; height: 34px; border-radius: 9px; flex: none;
			display: flex; align-items: center; justify-content: center; font-size: 17px;
			background: rgba(255, 255, 255, 0.55);
		}
		.pfd-card-label { font-size: 12.5px; line-height: 1.3; opacity: 0.9; }
		.pfd-card-value { font-size: 28px; font-weight: 600; line-height: 1.1; }
		.pfd-card-track {
			height: 4px; border-radius: 2px; margin: 10px 0 6px; overflow: hidden;
			background: rgba(255, 255, 255, 0.6);
		}
		.pfd-card-track > i { display: block; height: 100%; border-radius: 2px; background: var(--pfd-accent); }
		.pfd-card-sub { font-size: 11px; opacity: 0.8; min-height: 14px; margin-top: 8px; }
		.pfd-card-track + .pfd-card-sub { margin-top: 0; }
	</style>`).appendTo("head");
}

// opts: label, value, bg + fg (the card's own colours), icon, sub, pct (0-100 share bar),
// active (outlined as the current filter), onClick
function pfd_card(opts) {
	ensure_pfd_card_style();
	const value = opts.value !== undefined && opts.value !== null ? opts.value : 0;
	const hasPct = opts.pct !== undefined && opts.pct !== null;
	const pct = hasPct ? Math.max(0, Math.min(100, Math.round(opts.pct))) : 0;

	const $card = $(`
		<div class="pfd-card ${opts.onClick ? "pfd-clickable" : ""} ${opts.active ? "pfd-active" : ""}"
			style="background:${opts.bg}; color:${opts.fg}; --pfd-accent:${opts.fg};">
			<div class="pfd-card-head">
				<div class="pfd-card-icon">${opts.icon || ""}</div>
				<div class="pfd-card-label">${opts.label}</div>
			</div>
			<div class="pfd-card-value">${value}</div>
			${hasPct ? `<div class="pfd-card-track"><i style="width:${pct}%;"></i></div>` : ""}
			<div class="pfd-card-sub">${opts.sub || ""}</div>
		</div>
	`);
	if (opts.onClick) {
		$card.on("click", opts.onClick);
	}
	return $card;
}

function pfd_share(part, total) {
	total = flt(total);
	return total > 0 ? (flt(part) / total) * 100 : 0;
}

function pfd_share_text(part, total, what) {
	return `${Math.round(pfd_share(part, total))}% ${what}`;
}

function apply_status_filter_and_refresh(report, statusList) {
	report.set_filter_value("status", statusList);
	report.refresh();
}

// Is the status filter currently exactly this list? (empty list == no status filter)
function is_status_filter_active(report, statusList) {
	let current = report.get_filter_value("status") || [];
	if (!Array.isArray(current)) current = current ? [current] : [];
	if (current.length !== statusList.length) return false;
	const sorted = (a) => a.slice().sort().join("|");
	return sorted(current) === sorted(statusList);
}

function render_pfd_trip_cards(report, d) {
	const $c = report._pfd.$trip;
	$c.empty();
	const total = d.total_trips;
	const defs = [
		{
			label: __("Total Trips"),
			value: d.total_trips,
			bg: "#eef0f2",
			fg: "#3b4353",
			icon: "🚚",
			statuses: [],
			sub: __("All statuses"),
			pct: total ? 100 : 0,
		},
		{
			label: __("Ready to Dispatch"),
			value: d.ready_to_dispatch,
			bg: "#e3edfb",
			fg: "#1c5ab5",
			icon: "🕒",
			statuses: ["Create", "Loading"],
		},
		{
			label: __("In Transit"),
			value: d.in_transit,
			bg: "#fdecd2",
			fg: "#a15c07",
			icon: "🛣️",
			statuses: ["Leave"],
		},
		{
			label: __("At Site"),
			value: d.at_site,
			bg: "#dcf3f1",
			fg: "#106b63",
			icon: "📍",
			statuses: ["Arrive"],
		},
		{
			label: __("Delivered"),
			value: d.delivered,
			bg: "#dff5e3",
			fg: "#1e7d34",
			icon: "✅",
			statuses: ["Delivered"],
		},
		{
			label: __("Pending Trips"),
			value: d.pending_trips,
			bg: "#fbe2e0",
			fg: "#b5341c",
			icon: "⚠️",
			statuses: ["Create", "Loading", "Leave", "Arrive"],
		},
	];
	defs.forEach((c) => {
		if (c.pct === undefined) {
			c.pct = pfd_share(c.value, total);
			c.sub = pfd_share_text(c.value, total, __("of trips"));
		}
		c.active = is_status_filter_active(report, c.statuses);
		c.onClick = () => apply_status_filter_and_refresh(report, c.statuses);
		$c.append(pfd_card(c));
	});
}

function render_pfd_fleet_cards(report, d) {
	const $c = report._pfd.$fleet;
	$c.empty();
	const cards = [
		{
			label: __("Total Trucks"),
			value: d.total_trucks,
			bg: "#ece7fb",
			fg: "#5b34b5",
			icon: "🚛",
			sub: __("Active assignments"),
			pct: d.total_trucks ? 100 : 0,
		},
		{
			label: __("Active Trucks"),
			value: d.active_trucks,
			bg: "#e3edfb",
			fg: "#1c5ab5",
			icon: "⚙️",
			pct: pfd_share(d.active_trucks, d.total_trucks),
			sub: `${__("In current filter")} · ${pfd_share_text(
				d.active_trucks,
				d.total_trucks,
				__("utilization")
			)}`,
		},
		{
			label: __("Available Trucks"),
			value: d.available_trucks,
			bg: "#dff5e3",
			fg: "#1e7d34",
			icon: "🅿️",
			pct: pfd_share(d.available_trucks, d.total_trucks),
			sub: `${__("In current filter")} · ${pfd_share_text(
				d.available_trucks,
				d.total_trucks,
				__("idle")
			)}`,
		},
	];
	cards.forEach((c) => $c.append(pfd_card(c)));
}

function render_pfd_fleet_overview_cards(report, d) {
	const $c = report._pfd.$fleetOverview;
	$c.empty();
	const cards = [
		{
			label: __("Total Fleet"),
			value: d.total_fleet,
			bg: "#ece7fb",
			fg: "#5b34b5",
			icon: "🚛",
			sub: __("All vehicles"),
			pct: d.total_fleet ? 100 : 0,
		},
		{
			label: __("Assigned"),
			value: d.assigned_trucks,
			bg: "#e3edfb",
			fg: "#1c5ab5",
			icon: "🔗",
			pct: pfd_share(d.assigned_trucks, d.total_fleet),
			sub: __("Active project/customer assignment"),
		},
		{
			label: __("Unassigned"),
			value: d.unassigned_trucks,
			bg: "#fdecd2",
			fg: "#a15c07",
			icon: "⛔",
			pct: pfd_share(d.unassigned_trucks, d.total_fleet),
			sub: __("No active assignment"),
		},
		{
			label: __("Available Now"),
			value: d.available_now,
			bg: "#dff5e3",
			fg: "#1e7d34",
			icon: "🅿️",
			pct: pfd_share(d.available_now, d.total_fleet),
			sub: __("Not on a live trip right now"),
		},
	];
	cards.forEach((c) => $c.append(pfd_card(c)));
}

function render_pfd_own_fleet_cards(report, d) {
	const $c = report._pfd.$ownFleet;
	$c.empty();
	const own = d.own_total_fleet || 0;
	const cards = [
		{
			label: __("Own Fleet"),
			value: own,
			bg: "#e0f2fe",
			fg: "#0369a1",
			icon: "🏢",
			sub: __("Total own asset vehicles"),
			pct: own ? 100 : 0,
		},
		{
			label: __("Own Assigned"),
			value: d.own_assigned_trucks || 0,
			bg: "#ede9fe",
			fg: "#6d28d9",
			icon: "🔗",
			sub: __("Own trucks assigned"),
			pct: pfd_share(d.own_assigned_trucks, own),
		},
		{
			label: __("Own Active"),
			value: d.own_active_trucks || 0,
			bg: "#fef3c7",
			fg: "#b45309",
			icon: "⚙️",
			sub: __("Own trucks on trip"),
			pct: pfd_share(d.own_active_trucks, own),
		},
		{
			label: __("Own Available"),
			value: d.own_available_now || 0,
			bg: "#dcfce7",
			fg: "#15803d",
			icon: "🅿️",
			sub: __("Own unassigned & ready"),
			pct: pfd_share(d.own_available_now, own),
		},
	];
	cards.forEach((c) => $c.append(pfd_card(c)));
}

function render_pfd_pipeline(report, d) {
	const $p = report._pfd.$pipeline;
	$p.empty();
	const stages = d.pipeline || [];
	const colors = ["#c7cbd1", "#2a78d6", "#e0a239", "#1f9d92", "#2fa84f"];

	const $strip = $('<div style="display:flex; gap:2px;"></div>');
	stages.forEach((s, i) => {
		const flex = Math.max(s.value, 0.4);
		const radius = i === 0 ? "8px 0 0 8px" : i === stages.length - 1 ? "0 8px 8px 0" : "0";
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
	const active = flt(d.active_trucks);
	const available = flt(d.available_trucks);
	const total = active + available;
	const active_pct = total ? Math.round((active / total) * 100) : 0;
	const available_pct = total ? 100 - active_pct : 0;

	const R = 70;
	const C = 2 * Math.PI * R; // ring circumference

	// build the ring once, then only update values (keeps the fill animation smooth)
	if (!$d.find(".pfd-ring").length) {
		$d.html(`
			<div class="pfd-ring" style="width:170px; height:170px; flex:none;">
				<svg viewBox="0 0 180 180" width="170" height="170">
					<circle cx="90" cy="90" r="${R}" fill="none" stroke="#e2e8f0" stroke-width="16"></circle>
					<circle class="pfd-ring-fg" cx="90" cy="90" r="${R}" fill="none" stroke="#2a78d6"
						stroke-width="16" stroke-linecap="round"
						stroke-dasharray="0 ${C}" transform="rotate(-90 90 90)"
						style="transition: stroke-dasharray .6s ease;"></circle>
					<text class="pfd-ring-pct" x="90" y="92" text-anchor="middle" dominant-baseline="central"
						style="font-size:34px; font-weight:600; fill:var(--text-color);">0%</text>
					<text x="90" y="122" text-anchor="middle"
						style="font-size:11px; fill:var(--text-muted);">${__("Utilization")}</text>
				</svg>
			</div>
			<div class="pfd-donut-legend" style="display:flex; flex-direction:column; gap:14px; font-size:13px; min-width:0;"></div>
		`);
	}

	$d.find(".pfd-ring-fg").css("stroke-dasharray", `${(C * active_pct) / 100} ${C}`);
	$d.find(".pfd-ring-pct").text(`${active_pct}%`);

	$d.find(".pfd-donut-legend").html(`
		<div>
			<div style="display:flex; align-items:center; gap:8px;">
				<span style="width:10px; height:10px; border-radius:50%; background:#2a78d6;"></span>
				<span class="text-muted">${__("Active")}</span>
			</div>
			<div style="font-size:20px; font-weight:600; margin-left:18px;">${active} <span class="text-muted" style="font-size:12px; font-weight:400;">(${active_pct}%)</span></div>
		</div>
		<div>
			<div style="display:flex; align-items:center; gap:8px;">
				<span style="width:10px; height:10px; border-radius:50%; background:#cbd5e1;"></span>
				<span class="text-muted">${__("Available")}</span>
			</div>
			<div style="font-size:20px; font-weight:600; margin-left:18px;">${available} <span class="text-muted" style="font-size:12px; font-weight:400;">(${available_pct}%)</span></div>
		</div>
		<div class="text-muted small">${__("Total trucks")}: <b>${total}</b></div>
	`);
}

function render_pfd_created_by(report, d) {
	const $c = report._pfd.$createdBy;
	$c.empty();
	const rows = d.created_by_breakdown || [];

	// show how many creators are listed (all of them, no cap)
	if (report._pfd.$createdByTitle && report._pfd.$createdByTitle.length) {
		report._pfd.$createdByTitle.text(
			`${__("Waybills by creator")}${rows.length ? ` (${rows.length})` : ""}`
		);
	}

	if (!rows.length) {
		$c.append(
			`<span class="text-muted small">${__("No waybills in the current filter")}</span>`
		);
		return;
	}
	rows.forEach((row) => {
		const countVal = row.value !== undefined ? row.value : row.count || 0;
		const $chip = $(`
			<div style="display:flex; align-items:center; gap:8px; background:#f4f5f7; border-radius:6px; padding:6px 10px; cursor:pointer;">
				<span style="font-size:12px; color:#3b4353;">${frappe.utils.escape_html(row.label)}</span>
				<span style="font-size:12px; font-weight:600; background:#fff; border-radius:10px; padding:1px 8px;">${countVal}</span>
			</div>
		`);
		$chip.on("mouseenter", () => $chip.css("background", "#e9ebee"));
		$chip.on("mouseleave", () => $chip.css("background", "#f4f5f7"));
		$chip.on("click", () => {
			report.set_filter_value("created_by", row.owner);
			report.refresh();
		});
		$c.append($chip);
	});
}

// ---------------------------------------------------------------------------
// User activity (collapsible): FLEETO module-profile users, active vs silent
// ---------------------------------------------------------------------------

function ensure_pfd_user_style() {
	if ($("#pfd-user-style").length) return;
	$(`<style id="pfd-user-style">
		.pfd-ua details { border: 1px solid var(--border-color); border-radius: 10px; margin-bottom: 8px; background: var(--card-bg, #fff); }
		.pfd-ua details > summary {
			cursor: pointer; list-style: none; padding: 10px 14px; font-size: 13px; font-weight: 500;
			display: flex; align-items: center; gap: 8px; user-select: none;
		}
		.pfd-ua details > summary::-webkit-details-marker { display: none; }
		.pfd-ua details > summary .pfd-ua-caret { transition: transform .15s; font-size: 11px; opacity: .7; }
		.pfd-ua details[open] > summary .pfd-ua-caret { transform: rotate(90deg); }
		.pfd-ua .pfd-ua-body { padding: 4px 14px 12px; }
		.pfd-ua .pfd-ua-stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(110px, 1fr)); gap: 10px; margin-bottom: 12px; }
		.pfd-ua .pfd-ua-stat { border-radius: 10px; padding: 10px 12px; }
		.pfd-ua .pfd-ua-stat b { display: block; font-size: 22px; font-weight: 600; line-height: 1.1; }
		.pfd-ua .pfd-ua-stat span { font-size: 11.5px; opacity: .85; }
		.pfd-ua table { width: 100%; font-size: 12px; border-collapse: collapse; }
		.pfd-ua th { text-align: left; font-weight: 600; color: var(--text-muted); padding: 5px 8px; border-bottom: 1px solid var(--border-color); position: sticky; top: 0; background: var(--card-bg, #fff); }
		.pfd-ua td { padding: 5px 8px; border-bottom: 1px solid var(--border-color); }
		.pfd-ua th.num, .pfd-ua td.num { text-align: right; }
		.pfd-ua .pfd-ua-scroll { max-height: 260px; overflow-y: auto; }
		.pfd-ua tr.pfd-ua-click { cursor: pointer; }
		.pfd-ua tr.pfd-ua-click:hover td { background: #f4f5f7; }
		.pfd-ua .pfd-ua-proj { display: inline-block; background: #ecfdf5; color: #0f766e; border-radius: 10px; padding: 1px 8px; margin: 1px 3px 1px 0; font-size: 11px; white-space: nowrap; }
		.pfd-ua .pfd-ua-proj i { font-style: normal; font-weight: 600; opacity: .75; margin-left: 4px; }
	</style>`).appendTo("head");
}

function render_pfd_user_activity(report, d) {
	ensure_pfd_user_style();
	const $c = report._pfd.$userActivity;
	const ua = d.user_activity;
	const esc = frappe.utils.escape_html;

	if (!ua) {
		$c.empty();
		return;
	}

	// remember which sections the person opened so a refresh does not collapse them
	const state = (report._pfd_ua_open = report._pfd_ua_open || {});
	const openAttr = (key) => (state[key] ? "open" : "");

	const roleRows = (ua.role_wise || [])
		.map(
			(r) => `
			<tr>
				<td>${esc(r.role_profile)}</td>
				<td class="num">${r.total}</td>
				<td class="num" style="color:#15803d; font-weight:600;">${r.active}</td>
				<td class="num" style="color:#b45309; font-weight:600;">${r.silent}</td>
				<td class="num">${r.waybills}</td>
			</tr>`
		)
		.join("");

	const activeRows = (ua.active_users || [])
		.map(
			(u, i) => `
			<tr class="pfd-ua-click" data-user="${esc(u.name)}" title="${__(
				"Click to filter the report by this user"
			)}">
				<td>${i + 1}</td>
				<td>${esc(u.full_name)}</td>
				<td>${esc(u.role_profile)}</td>
				<td>${
					(u.projects || [])
						.map(
							(p) =>
								`<span class="pfd-ua-proj" title="${esc(p.project)}">${esc(
									p.project
								)}<i>${p.waybills}</i></span>`
						)
						.join("") || `<span class="text-muted">-</span>`
				}</td>
				<td class="num" style="font-weight:600;">${u.waybills}</td>
			</tr>`
		)
		.join("");

	const silentRows = (ua.silent_users || [])
		.map(
			(u, i) => `
			<tr>
				<td>${i + 1}</td>
				<td>${esc(u.full_name)}</td>
				<td>${esc(u.role_profile)}</td>
				<td class="num">0</td>
			</tr>`
		)
		.join("");

	const empty = (cols) => `<tr><td colspan="${cols}" class="text-muted">${__("None")}</td></tr>`;

	$c.html(`
		<div class="pfd-ua">
			<details data-key="main" ${openAttr("main")}>
				<summary>
					<span class="pfd-ua-caret">▶</span>
					<span>${__("User Activity")} · ${esc(ua.module_profile)} ${__("module profile")}</span>
					<span class="badge badge-info ml-1">${ua.total_users} ${__("users")}</span>
					<span class="badge badge-success ml-1">${ua.active_count} ${__("active")}</span>
					<span class="badge badge-warning ml-1">${ua.silent_count} ${__("silent")}</span>
				</summary>
				<div class="pfd-ua-body">
					<div class="pfd-ua-stats">
						<div class="pfd-ua-stat" style="background:#e0f2fe; color:#0369a1;"><b>${
							ua.total_users
						}</b><span>${__("Total users")}</span></div>
						<div class="pfd-ua-stat" style="background:#dcfce7; color:#15803d;"><b>${
							ua.active_count
						}</b><span>${__("Active users (created waybills)")}</span></div>
						<div class="pfd-ua-stat" style="background:#fef3c7; color:#b45309;"><b>${
							ua.silent_count
						}</b><span>${__("Silent users (no waybills)")}</span></div>
						<div class="pfd-ua-stat" style="background:#eef0f2; color:#3b4353;"><b>${
							ua.total_waybills
						}</b><span>${__("Waybills by these users")}</span></div>
					</div>
					<p class="text-muted small" style="margin-bottom:10px;">${__(
						"Counts follow the report filters above (date range, project, status, etc.). Active = created at least one waybill in the current filter; silent = none."
					)}</p>

					<details data-key="roles" ${openAttr("roles")}>
						<summary><span class="pfd-ua-caret">▶</span>${__(
							"Role Profile wise count"
						)} <span class="badge badge-light ml-1">${
		(ua.role_wise || []).length
	}</span></summary>
						<div class="pfd-ua-body">
							<div class="pfd-ua-scroll">
								<table>
									<thead><tr>
										<th>${__("Role Profile")}</th>
										<th class="num">${__("Users")}</th>
										<th class="num">${__("Active")}</th>
										<th class="num">${__("Silent")}</th>
										<th class="num">${__("Waybills")}</th>
									</tr></thead>
									<tbody>${roleRows || empty(5)}</tbody>
								</table>
							</div>
						</div>
					</details>

					<details data-key="active" ${openAttr("active")}>
						<summary><span class="pfd-ua-caret">▶</span>${__(
							"Active users"
						)} <span class="badge badge-success ml-1">${
		ua.active_count
	}</span></summary>
						<div class="pfd-ua-body">
							<div class="pfd-ua-scroll">
								<table>
									<thead><tr>
										<th>#</th>
										<th>${__("Name")}</th>
										<th>${__("Role Profile")}</th>
										<th>${__("Projects")}</th>
										<th class="num">${__("Waybills")}</th>
									</tr></thead>
									<tbody>${activeRows || empty(5)}</tbody>
								</table>
							</div>
						</div>
					</details>

					<details data-key="silent" ${openAttr("silent")}>
						<summary><span class="pfd-ua-caret">▶</span>${__(
							"Silent users"
						)} <span class="badge badge-warning ml-1">${
		ua.silent_count
	}</span></summary>
						<div class="pfd-ua-body">
							<div class="pfd-ua-scroll">
								<table>
									<thead><tr>
										<th>#</th>
										<th>${__("Name")}</th>
										<th>${__("Role Profile")}</th>
										<th class="num">${__("Waybills")}</th>
									</tr></thead>
									<tbody>${silentRows || empty(4)}</tbody>
								</table>
							</div>
						</div>
					</details>
				</div>
			</details>
		</div>
	`);

	$c.find("details").on("toggle", function () {
		state[$(this).attr("data-key")] = this.open;
	});

	$c.find("tr.pfd-ua-click").on("click", function () {
		report.set_filter_value("created_by", $(this).attr("data-user"));
		report.refresh();
	});
}

// ---------------------------------------------------------------------------
// Selection
// ---------------------------------------------------------------------------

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
				if (
					row.waybill_number &&
					!row._is_leg_row &&
					!alreadyStaged.has(row.waybill_number)
				) {
					report._selected_waybills.add(row.waybill_number);
				}
			});

			report.page.main.find(".fleet-wb-select:not(:disabled)").prop("checked", true);
			update_invoice_button_label(report);

			frappe.show_alert({
				message: __("Selected {0} available waybill(s).", [
					report._selected_waybills.size,
				]),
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

	report.page.add_inner_button(
		__("Review Staged Batches"),
		function () {
			if (!(report._staged_invoice_batches || []).length) {
				frappe.msgprint(
					__("No staged batches yet. Use <b>Stage Batch (Custom Rate)</b> first.")
				);
				return;
			}
			open_staged_batches_review_dialog(report);
		},
		group
	);
}

function update_invoice_button_label(report) {
	const selCount = report._selected_waybills ? report._selected_waybills.size : 0;
	const stagedBatches = report._staged_invoice_batches
		? report._staged_invoice_batches.length
		: 0;

	if (report._create_invoice_btn) {
		if (stagedBatches > 0) {
			report._create_invoice_btn.html(
				`<i class="fa fa-file-text-o mr-1"></i> ${__(
					"Create Invoice"
				)} <span class="badge badge-light ml-1" style="color:#007fff; background:#fff;">${stagedBatches} Staged</span>`
			);
			report._create_invoice_btn.removeClass("btn-default").addClass("btn-primary");
		} else if (selCount > 0) {
			report._create_invoice_btn.html(
				`<i class="fa fa-file-text-o mr-1"></i> ${__(
					"Create Invoice"
				)} <span class="badge badge-light ml-1" style="color:#007fff; background:#fff;">${selCount}</span>`
			);
			report._create_invoice_btn.removeClass("btn-default").addClass("btn-primary");
		} else {
			report._create_invoice_btn.html(
				`<i class="fa fa-file-text-o mr-1"></i> ${__("Create Invoice")}`
			);
			report._create_invoice_btn.removeClass("btn-primary").addClass("btn-default");
		}
	}
}

function setup_staging_and_invoice_buttons(report) {
	report._create_invoice_btn = report.page.add_inner_button(__("Create Invoice"), function () {
		handle_create_invoice_dispatch(report);
	});
}

const EXPORT_COLUMNS_METHOD =
	"fleeto.fleeto.report.fleet_report.fleet_report.get_export_column_options";
const EXPORT_COLUMNS_STORAGE_KEY = "fleet_report_export_columns";

function setup_excel_export_button(report) {
	report.page.add_inner_button(
		__("Export Excel"),
		function () {
			const filters = get_current_filters(report);
			const url = frappe.urllib.get_full_url(
				"/api/method/fleeto.fleeto.report.fleet_report.fleet_report.export_styled_excel?" +
					$.param({ filters: JSON.stringify(filters) })
			);
			window.open(url, "_blank");
		},
		__("Actions")
	);

	report.page.add_inner_button(
		__("Export Excel (Select Columns)"),
		function () {
			open_export_columns_dialog(report);
		},
		__("Actions")
	);

	// PDF of every dashboard card, headed "<from date> - <to date> Fleet Report"
	// (only for the role that can see the dashboard cards)
	report.page.add_inner_button(
		__("Export Dashboard PDF"),
		function () {
			if (!report._dashboard_enabled) {
				frappe.msgprint(__("You are not allowed to export the dashboard."));
				return;
			}
			const filters = get_current_filters(report);
			const url = frappe.urllib.get_full_url(
				"/api/method/fleeto.fleeto.report.fleet_report.fleet_report.export_dashboard_pdf?" +
					$.param({ filters: JSON.stringify(filters) })
			);
			window.open(url, "_blank");
		},
		__("Actions")
	);
}

// ---------------------------------------------------------------------------
// Prepared Report toggle (System Manager only; global setting for this report)
// ---------------------------------------------------------------------------

const PREPARED_STATE_METHOD =
	"fleeto.fleeto.report.fleet_report.fleet_report.get_prepared_report_state";
const PREPARED_SET_METHOD = "fleeto.fleeto.report.fleet_report.fleet_report.set_prepared_report";

function setup_prepared_report_toggle(report) {
	frappe.call({
		method: PREPARED_STATE_METHOD,
		callback: (r) => {
			const st = r.message || {};
			// only users who may change it get the button
			if (!st.can_toggle) return;

			const enabled = !!st.enabled;
			const label = enabled
				? __("Prepared Report: ON (click to turn off)")
				: __("Prepared Report: OFF (click to turn on)");

			report.page.add_inner_button(
				label,
				function () {
					frappe.confirm(
						enabled
							? __(
									"Turn OFF Prepared Report? The report will run live again for all users."
							  )
							: __(
									"Turn ON Prepared Report? The report will run in the background for all users."
							  ),
						() => {
							frappe.call({
								method: PREPARED_SET_METHOD,
								args: { enable: enabled ? 0 : 1 },
								freeze: true,
								freeze_message: __("Updating report setting..."),
								callback: () => {
									// reload so Frappe picks up the new report setting
									window.location.reload();
								},
							});
						}
					);
				},
				__("Actions")
			);
		},
	});
}

function load_saved_export_columns() {
	try {
		const raw = localStorage.getItem(EXPORT_COLUMNS_STORAGE_KEY);
		const parsed = raw ? JSON.parse(raw) : null;
		return Array.isArray(parsed) ? parsed : null;
	} catch (e) {
		return null;
	}
}

function save_export_columns(fieldnames) {
	try {
		localStorage.setItem(EXPORT_COLUMNS_STORAGE_KEY, JSON.stringify(fieldnames));
	} catch (e) {}
}

// Dialog with a checkbox per report column; the Excel file only contains the ticked ones
function open_export_columns_dialog(report) {
	const filters = get_current_filters(report);

	frappe.call({
		method: EXPORT_COLUMNS_METHOD,
		args: { filters: JSON.stringify(filters) },
		freeze: true,
		freeze_message: __("Loading columns..."),
		callback: (r) => {
			const cols = r.message || [];
			if (!cols.length) {
				frappe.msgprint(__("No columns available to export."));
				return;
			}

			// last pick wins (remembered in this browser); otherwise the columns currently shown
			const saved = load_saved_export_columns();
			const savedSet = saved ? new Set(saved) : null;
			const isChecked = (c) => (savedSet ? savedSet.has(c.fieldname) : !!c.default);

			const d = new frappe.ui.Dialog({
				title: __("Export Excel — Select Columns"),
				size: "large",
				fields: [
					{ fieldtype: "HTML", fieldname: "quick_actions" },
					{
						fieldname: "export_columns",
						fieldtype: "MultiCheck",
						label: __("Columns"),
						columns: 3,
						options: cols.map((c) => ({
							label: c.label,
							value: c.fieldname,
							checked: isChecked(c) ? 1 : 0,
						})),
					},
				],
				primary_action_label: __("Export"),
				primary_action: () => {
					// Read the ticked boxes straight from the DOM. get_checked_options() works from an
					// internal list that is not updated by Select All / Clear All, which is why every
					// column used to be exported.
					let picked = [];
					let boxesWithUnit = 0;
					d.fields_dict.export_columns.$wrapper.find(":checkbox").each(function () {
						const v = $(this).attr("data-unit");
						if (v === undefined) return;
						boxesWithUnit++;
						if ($(this).prop("checked")) picked.push(v);
					});
					if (!boxesWithUnit) {
						picked = d.fields_dict.export_columns.get_checked_options() || [];
					}
					if (!picked.length) {
						frappe.msgprint(__("Please select at least one column."));
						return;
					}

					save_export_columns(picked);

					const url = frappe.urllib.get_full_url(
						"/api/method/fleeto.fleeto.report.fleet_report.fleet_report.export_styled_excel?" +
							$.param({
								filters: JSON.stringify(filters),
								columns: JSON.stringify(picked),
							})
					);
					window.open(url, "_blank");
					d.hide();
				},
			});

			const defaultSet = new Set(cols.filter((c) => c.default).map((c) => c.fieldname));

			d.fields_dict.quick_actions.$wrapper.html(`
				<div style="display:flex; flex-wrap:wrap; align-items:center; gap:8px; margin-bottom:8px;">
					<button type="button" class="btn btn-xs btn-default fleet-exp-all">${__("Select All")}</button>
					<button type="button" class="btn btn-xs btn-default fleet-exp-none">${__("Clear All")}</button>
					<button type="button" class="btn btn-xs btn-default fleet-exp-visible">${__(
						"Visible Columns Only"
					)}</button>
					<span class="text-muted small fleet-exp-count"></span>
				</div>
			`);

			const $checks = () => d.fields_dict.export_columns.$wrapper.find(":checkbox");
			const update_count = () => {
				const n = $checks().filter(":checked").length;
				d.fields_dict.quick_actions.$wrapper
					.find(".fleet-exp-count")
					.text(__("{0} of {1} columns selected", [n, cols.length]));
			};
			const set_checks = (predicate) => {
				$checks().each(function () {
					$(this)
						.prop("checked", predicate($(this).attr("data-unit")))
						.trigger("change");
				});
				update_count();
			};

			const $qa = d.fields_dict.quick_actions.$wrapper;
			$qa.find(".fleet-exp-all").on("click", () => set_checks(() => true));
			$qa.find(".fleet-exp-none").on("click", () => set_checks(() => false));
			$qa.find(".fleet-exp-visible").on("click", () => set_checks((v) => defaultSet.has(v)));
			d.fields_dict.export_columns.$wrapper.on("change", ":checkbox", update_count);

			d.show();
			update_count();
		},
	});
}

// ---------------------------------------------------------------------------
// Invoice staging
// ---------------------------------------------------------------------------

async function open_stage_batch_dialog(report) {
	const rawSelected = Array.from(report._selected_waybills || []);
	if (!rawSelected.length) {
		frappe.msgprint({
			title: __("No Waybills Selected"),
			indicator: "orange",
			message: __(
				"Please select waybills using the checkboxes first before staging a batch."
			),
		});
		return;
	}

	const alreadyStaged = get_all_staged_waybills_set(report);
	const freshSelected = rawSelected.filter((wb) => !alreadyStaged.has(wb));

	if (!freshSelected.length) {
		frappe.msgprint({
			title: __("Already Staged"),
			indicator: "orange",
			message: __(
				"All selected waybills have already been added to earlier staged batches."
			),
		});
		return;
	}

	const freshSet = new Set(freshSelected);
	const dataRows = (report.data || []).filter(
		(r) => !r._is_leg_row && freshSet.has(r.waybill_number)
	);
	const rowByWb = {};
	dataRows.forEach((r) => (rowByWb[r.waybill_number] = r));
	const vehOf = (wb) => {
		const r = rowByWb[wb];
		return r ? r.vehicle_name_raw || r.truck_number || "" : "";
	};

	const deliveredWbs = dataRows
		.filter((r) => r.status === "Delivered")
		.map((r) => r.waybill_number);
	const nonDeliveredWbs = dataRows
		.filter((r) => r.status !== "Delivered")
		.map((r) => r.waybill_number);
	const hasNonDelivered = nonDeliveredWbs.length > 0;
	const deliveredSet = new Set(deliveredWbs);

	const customers = Array.from(new Set(dataRows.map((r) => r.customer).filter(Boolean)));
	const projects = Array.from(
		new Set(dataRows.map((r) => r.project_name_raw || r.project).filter(Boolean))
	);

	const customer = customers.length
		? customers[0]
		: first_value(report.get_filter_value("customer"));
	const project = projects.length
		? projects[0]
		: first_value(report.get_filter_value("projects"));

	const vehicleGroupFilter = report.get_filter_value("vehicle_group");
	let defaultItemName = "Transport Service";
	let defaultRate = 1000;

	if (vehicleGroupFilter) {
		const vgDoc = await frappe.db.get_value("Vehicle Group", vehicleGroupFilter, [
			"item_name",
			"rate",
		]);
		if (vgDoc && vgDoc.message) {
			if (vgDoc.message.item_name) {
				defaultItemName = vgDoc.message.item_name;
			}
			if (
				vgDoc.message.rate !== undefined &&
				vgDoc.message.rate !== null &&
				vgDoc.message.rate !== ""
			) {
				defaultRate = flt(vgDoc.message.rate);
			}
		}
	} else {
		const bulkPlates = (report.get_filter_value("vehicle_bulk") || "").trim();
		if (bulkPlates) {
			defaultItemName = `Transport Service (${bulkPlates.substring(0, 30)}...)`;
		}
	}

	let d = null;
	let lastMode = "Truck Based";

	// ---- helpers that depend on the dialog state ----

	// Which waybills (and which invoicing type) the batch will contain right now
	const get_effective = () => {
		const mode = d ? d.get_value("invoicing_mode") || "Truck Based" : "Truck Based";
		let wbs = freshSelected;
		if (d && mode === "Item Wise") {
			// the ticked list is the source of truth for Item Wise
			wbs = d.fields_dict.item_wise_waybills.get_checked_options() || [];
		} else if (hasNonDelivered) {
			const include = d ? d.get_value("include_non_delivered") : 0;
			if (!include) {
				wbs = wbs.filter((wb) => deliveredSet.has(wb));
			}
		}
		return { mode, wbs };
	};

	// Truck Based qty = number of unique trucks
	const compute_truck_qty = (wbs) => new Set(wbs.map((wb) => vehOf(wb) || wb)).size;

	// Tick / untick the non-delivered waybills in the Item Wise list
	const sync_item_wise_checks = () => {
		if (!d) return;
		const include = hasNonDelivered ? d.get_value("include_non_delivered") : 1;
		const target = freshSelected.filter((wb) => include || deliveredSet.has(wb));
		const targetSet = new Set(target);
		const ctrl = d.fields_dict.item_wise_waybills;
		try {
			if (typeof ctrl.set_value === "function") ctrl.set_value(target);
		} catch (e) {}
		ctrl.$wrapper.find(":checkbox").each(function () {
			const v = $(this).attr("data-unit");
			if (v !== undefined) $(this).prop("checked", targetSet.has(v));
		});
	};

	// Guarded: set_value / set_df_property below fire change events that call this function
	// again, and re-rendering the waybill checklist each time froze the page.
	let busy = false;
	let shownItemWise = null;
	const refresh_summary = () => {
		if (!d || busy) return;
		busy = true;
		try {
			const { mode, wbs } = get_effective();
			const isItemWise = mode === "Item Wise";
			const groups = build_truck_groups(report, wbs, rowByWb);

			if (shownItemWise !== isItemWise) {
				shownItemWise = isItemWise;
				d.set_df_property("item_wise_waybills", "hidden", isItemWise ? 0 : 1);
				d.set_df_property(
					"qty",
					"label",
					isItemWise ? __("Qty") : __("Qty (Count of Trucks)")
				);
				d.set_df_property("qty", "read_only", isItemWise ? 0 : 1);
			}

			if (!isItemWise) {
				const truckQty = compute_truck_qty(wbs);
				if (flt(d.get_value("qty")) !== truckQty) d.set_value("qty", truckQty);
			} else if (lastMode !== "Item Wise") {
				d.set_value("qty", 1); // default qty for Item Wise
			}
			lastMode = mode;

			const qty = isItemWise ? flt(d.get_value("qty")) || 1 : compute_truck_qty(wbs);

			d.fields_dict.batch_summary_html.$wrapper.html(`
				<div class="small text-muted font-weight-bold mb-2">
					Staging <strong>${wbs.length}</strong> Waybill(s) on <strong>${groups.length}</strong> Truck(s)
					&mdash; Invoice Qty: <strong>${qty}</strong>${isItemWise ? "" : " truck(s)"}.
				</div>
				<div style="max-height:170px; overflow-y:auto; border:1px solid #e2e8f0; border-radius:6px; padding:8px; background:#f8fafc;">
					${render_truck_groups_html(groups)}
				</div>
			`);
		} finally {
			busy = false;
		}
	};

	// change events from the dialog fields arrive in bursts: coalesce them into one refresh
	let refreshTimer = null;
	const refresh_summary_soon = () => {
		clearTimeout(refreshTimer);
		refreshTimer = setTimeout(refresh_summary, 60);
	};

	// ---- fields ----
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
			get_query: () => {
				const cust = d ? d.get_value("customer") : customer;
				return { filters: { customer: cust || customer } };
			},
			reqd: 1,
		},
		{ fieldtype: "Section Break", label: __("Invoicing Method") },
		{
			fieldname: "invoicing_mode",
			label: __("Invoicing Type"),
			fieldtype: "Select",
			options: "Truck Based\nItem Wise",
			default: "Truck Based",
			reqd: 1,
			description: __(
				"Truck Based: qty = number of trucks. Item Wise: choose the waybills, then enter item, qty (default 1), rate and UOM."
			),
			onchange: () => {
				if (!d) return;
				if (d.get_value("invoicing_mode") === "Item Wise") sync_item_wise_checks();
				refresh_summary_soon();
			},
		},
	];

	if (hasNonDelivered) {
		fields.push({
			fieldname: "include_non_delivered",
			label: __("Include Non-Delivered Trips ({0} of {1} selected are not delivered)", [
				nonDeliveredWbs.length,
				freshSelected.length,
			]),
			fieldtype: "Check",
			default: 0,
			description: __(
				"Unchecked: only Delivered waybills are staged. Checked: non-delivered waybills are included too."
			),
			onchange: () => {
				if (!d) return;
				if (d.get_value("invoicing_mode") === "Item Wise") sync_item_wise_checks();
				refresh_summary_soon();
			},
		});
	}

	fields.push({
		fieldname: "item_wise_waybills",
		label: __("Select Waybills for this Item"),
		fieldtype: "MultiCheck",
		columns: 2,
		hidden: 1,
		options: freshSelected.map((wb) => ({
			label: `${wb} · ${vehOf(wb) || "-"}${
				rowByWb[wb] && rowByWb[wb].status ? " · " + rowByWb[wb].status : ""
			}`,
			value: wb,
			checked: !hasNonDelivered || deliveredSet.has(wb) ? 1 : 0,
		})),
	});

	fields.push({ fieldtype: "Section Break", label: __("Item & Pricing Details") });
	fields.push({ fieldname: "batch_summary_html", fieldtype: "HTML", options: "" });
	fields.push({
		fieldname: "item_name",
		label: __("Item / Service Description"),
		fieldtype: "Data",
		default: defaultItemName,
		reqd: 1,
	});
	fields.push({
		fieldname: "qty",
		label: __("Qty (Count of Trucks)"),
		fieldtype: "Float",
		read_only: 1,
		reqd: 1,
		default: 1,
		onchange: () => refresh_summary_soon(),
	});
	fields.push({
		fieldname: "rate",
		label: __("Rate (SAR)"),
		fieldtype: "Currency",
		default: defaultRate,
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
		default: vehicleGroupFilter
			? `Vehicle Group: ${vehicleGroupFilter}`
			: report.get_filter_value("vehicle_bulk") ||
			  `Waybills: ${freshSelected.slice(0, 3).join(", ")}...`,
	});

	d = new frappe.ui.Dialog({
		title: __("Stage Batch with Custom Pricing"),
		size: "large",
		fields: fields,
		primary_action_label: __("Add to Invoice Staging"),
		primary_action: (values) => {
			const { mode, wbs } = get_effective();

			if (!wbs.length) {
				frappe.msgprint(
					mode !== "Item Wise" && hasNonDelivered && !values.include_non_delivered
						? __(
								"No Delivered waybills available in this selection. Tick 'Include Non-Delivered Trips' or select delivered trips."
						  )
						: __("Please select at least one waybill.")
				);
				return;
			}

			let qty;
			if (mode === "Item Wise") {
				qty = flt(values.qty);
				if (qty <= 0) {
					frappe.msgprint(__("Qty must be greater than zero."));
					return;
				}
			} else {
				qty = compute_truck_qty(wbs) || 1;
			}

			if (!report._staged_invoice_batches) {
				report._staged_invoice_batches = [];
			}

			report._staged_invoice_batches.push({
				mode: mode,
				customer: values.customer,
				project: values.project,
				item_name: values.item_name,
				rate: flt(values.rate),
				uom: values.uom || "Nos",
				qty: qty,
				waybills: wbs,
				trucks: build_truck_groups(report, wbs, rowByWb),
				note: values.batch_note || "",
			});

			d.hide();
			if (mode === "Item Wise") {
				// keep the un-chosen waybills selected so another item can be staged for them
				wbs.forEach((wb) => report._selected_waybills.delete(wb));
			} else {
				report._selected_waybills.clear();
			}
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
	d.fields_dict.item_wise_waybills.$wrapper.on("change", ":checkbox", refresh_summary_soon);
	refresh_summary();
}

// ---------------------------------------------------------------------------
// Create Invoice: creates the draft Sales Invoice immediately and opens it in a new tab
// ---------------------------------------------------------------------------

function handle_create_invoice_dispatch(report) {
	const staged = report._staged_invoice_batches || [];
	const currentSelected = Array.from(report._selected_waybills || []);

	// 1) Staged batches -> create the invoice straight from them
	if (staged.length > 0) {
		const customers = Array.from(new Set(staged.map((b) => b.customer).filter(Boolean)));
		if (customers.length > 1) {
			frappe.msgprint({
				title: __("Multiple Customers in Staged Batches"),
				indicator: "red",
				message: __(
					"Staged batches contain multiple customers: <b>{0}</b>. Please clear or recreate batches for a single Customer.",
					[customers.join(", ")]
				),
			});
			return;
		}

		const customer = customers[0] || first_value(report.get_filter_value("customer"));
		const project = staged[0].project || first_value(report.get_filter_value("projects"));

		if (!customer || !project) {
			// cannot work out customer / project automatically: ask once
			open_staged_batches_review_dialog(report);
			return;
		}

		const newTab = open_pending_tab();
		execute_create_staged_sales_invoice(report, customer, project, staged, null, newTab);
		return;
	}

	// 2) Plain selection -> project pricing rules
	if (!currentSelected.length) {
		frappe.msgprint({
			title: __("No Waybills Selected"),
			indicator: "orange",
			message: __(
				"Please select waybills using the checkboxes or click <b>Stage Batch (Custom Rate)</b> under Selection."
			),
		});
		return;
	}

	const dataRows = (report.data || []).filter(
		(r) => !r._is_leg_row && currentSelected.includes(r.waybill_number)
	);
	const customers = Array.from(new Set(dataRows.map((r) => r.customer).filter(Boolean)));
	const projects = Array.from(
		new Set(dataRows.map((r) => r.project_name_raw || r.project).filter(Boolean))
	);

	if (customers.length > 1) {
		frappe.msgprint({
			title: __("Multiple Customers Selected"),
			indicator: "red",
			message: __(
				"Selected waybills belong to multiple customers: <b>{0}</b>.<br>A Sales Invoice can only be created for a single Customer.",
				[customers.join(", ")]
			),
		});
		return;
	}

	// non-delivered trips are left out (use Stage Batch to include them deliberately)
	const nonDeliveredSet = new Set(
		dataRows.filter((r) => r.status !== "Delivered").map((r) => r.waybill_number)
	);
	const finalWbs = currentSelected.filter((wb) => !nonDeliveredSet.has(wb));

	if (!finalWbs.length) {
		frappe.msgprint({
			title: __("No Delivered Waybills"),
			indicator: "orange",
			message: __(
				"None of the selected waybills are Delivered. Use <b>Stage Batch (Custom Rate)</b> and tick <b>Include Non-Delivered Trips</b> to invoice them."
			),
		});
		return;
	}
	if (nonDeliveredSet.size) {
		frappe.show_alert({
			message: __("{0} non-delivered waybill(s) were left out of the invoice.", [
				nonDeliveredSet.size,
			]),
			indicator: "orange",
		});
	}

	const customer = customers[0] || first_value(report.get_filter_value("customer"));
	const project = projects[0] || first_value(report.get_filter_value("projects"));

	if (!customer || !project) {
		// cannot work out customer / project automatically: fall back to the small dialog
		execute_standard_project_pricing_invoice(report, currentSelected);
		return;
	}

	if (projects.length > 1) {
		frappe.show_alert({
			message: __("Selected waybills span {0} projects. Invoicing under {1}.", [
				projects.length,
				project,
			]),
			indicator: "orange",
		});
	}

	const newTab = open_pending_tab();
	execute_create_sales_invoice_api(report, finalWbs, customer, project, null, newTab);
}

function open_staged_batches_review_dialog(report) {
	const staged = report._staged_invoice_batches || [];

	const customers = Array.from(new Set(staged.map((b) => b.customer).filter(Boolean)));
	if (customers.length > 1) {
		frappe.msgprint({
			title: __("Multiple Customers in Staged Batches"),
			indicator: "red",
			message: __(
				"Staged batches contain multiple customers: <b>{0}</b>. Please clear or recreate batches for a single Customer.",
				[customers.join(", ")]
			),
		});
		return;
	}

	const customer = customers[0] || first_value(report.get_filter_value("customer"));
	const project = staged[0].project || first_value(report.get_filter_value("projects"));

	let tableHtml = `
		<div style="max-height: 340px; overflow-y: auto; border: 1px solid #e2e8f0; border-radius: 6px; margin-bottom: 12px;">
			<table class="table table-bordered table-sm mb-0" style="font-size: 12px;">
				<thead style="background: #f8fafc;">
					<tr>
						<th>#</th>
						<th>Item Description</th>
						<th>Invoicing Type</th>
						<th class="text-center">Qty</th>
						<th class="text-right">Rate (SAR)</th>
						<th class="text-right">Amount (SAR)</th>
						<th class="text-center">Action</th>
					</tr>
				</thead>
				<tbody>
	`;

	let grandTotal = 0;
	staged.forEach((b, idx) => {
		const amt = flt(b.qty) * flt(b.rate);
		grandTotal += amt;
		const mode = b.mode || "Truck Based";
		const modeBadge =
			mode === "Item Wise"
				? `<span class="badge badge-warning">${__("Item Wise")}</span>`
				: `<span class="badge badge-primary">${__("Truck Based")}</span>`;
		const qtyUnit =
			mode === "Item Wise"
				? ""
				: `<div class="text-muted" style="font-size:10px; font-weight:400;">${__(
						"trucks"
				  )}</div>`;
		const trucks =
			b.trucks && b.trucks.length ? b.trucks : build_truck_groups(report, b.waybills || []);

		tableHtml += `
			<tr>
				<td>${idx + 1}</td>
				<td><strong>${frappe.utils.escape_html(b.item_name)}</strong>
					<div class="text-muted" style="font-size:11px;">${frappe.utils.escape_html(b.uom || "")}${
			b.note ? " · " + frappe.utils.escape_html(b.note) : ""
		}</div>
				</td>
				<td>${modeBadge}</td>
				<td class="text-center font-weight-bold">${b.qty}${qtyUnit}</td>
				<td class="text-right">${format_currency(b.rate)}</td>
				<td class="text-right font-weight-bold" style="color:#15803d;">${format_currency(amt)}</td>
				<td class="text-center">
					<button type="button" class="btn btn-xs btn-outline-danger remove-staged-batch-btn" data-idx="${idx}">
						<i class="fa fa-trash"></i>
					</button>
				</td>
			</tr>
			<tr>
				<td></td>
				<td colspan="6" style="background:#f8fafc;">
					<div class="text-muted" style="font-size:11px; margin-bottom:3px;">${__("Trucks & Waybills")} (${
			trucks.length
		} ${__("trucks")}, ${(b.waybills || []).length} ${__("waybills")})</div>
					${render_truck_groups_html(trucks)}
				</td>
			</tr>
		`;
	});

	tableHtml += `
				</tbody>
				<tfoot style="background: #f1f5f9; font-weight: bold;">
					<tr>
						<td colspan="5" class="text-right">Total Invoice Amount:</td>
						<td class="text-right" style="color:#15803d;">${format_currency(grandTotal)}</td>
						<td></td>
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
				reqd: 1,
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

			const newTab = open_pending_tab();

			execute_create_staged_sales_invoice(
				report,
				values.customer,
				values.project,
				report._staged_invoice_batches,
				d,
				newTab
			);
		},
		secondary_action_label: __("Clear All Staged"),
		secondary_action: () => {
			report._staged_invoice_batches = [];
			update_invoice_button_label(report);
			report.refresh();
			d.hide();
			frappe.show_alert({
				message: __("Staged invoice batches cleared."),
				indicator: "orange",
			});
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

function execute_create_staged_sales_invoice(
	report,
	customer,
	project,
	batches,
	dialogInstance,
	newTab
) {
	frappe.call({
		method: "fleeto.fleeto.report.fleet_report.fleet_report.create_sales_invoice_from_staged_batches",
		args: {
			customer: customer,
			project: project,
			batches: batches,
		},
		freeze: true,
		freeze_message: __("Creating draft Sales Invoice..."),
		callback: (r) => {
			if (r.message && r.message.status === "success") {
				const invoice_name = r.message.sales_invoice;

				report._staged_invoice_batches = [];
				report._selected_waybills.clear();
				update_invoice_button_label(report);

				if (dialogInstance) {
					dialogInstance.hide();
				}

				frappe.show_alert({
					message: __("Draft Sales Invoice {0} created successfully.", [invoice_name]),
					indicator: "green",
				});

				const targetUrl = frappe.urllib.get_full_url(
					`/app/sales-invoice/${encodeURIComponent(invoice_name)}`
				);
				if (newTab && !newTab.closed) {
					newTab.location.href = targetUrl;
					newTab.focus();
				} else {
					window.open(targetUrl, "_blank");
				}

				report.refresh();
			} else {
				if (newTab && !newTab.closed) {
					newTab.close();
				}
			}
		},
		error: () => {
			if (newTab && !newTab.closed) {
				newTab.close();
			}
		},
	});
}

// Fallback dialog: only used when customer / project cannot be worked out from the selection
function execute_standard_project_pricing_invoice(report, selected) {
	const dataRows = (report.data || []).filter(
		(r) => !r._is_leg_row && selected.includes(r.waybill_number)
	);
	const customers = Array.from(new Set(dataRows.map((r) => r.customer).filter(Boolean)));
	const projects = Array.from(
		new Set(dataRows.map((r) => r.project_name_raw || r.project).filter(Boolean))
	);

	const deliveredWbs = dataRows
		.filter((r) => r.status === "Delivered")
		.map((r) => r.waybill_number);
	const nonDeliveredWbs = dataRows
		.filter((r) => r.status !== "Delivered")
		.map((r) => r.waybill_number);
	const hasNonDelivered = nonDeliveredWbs.length > 0;

	if (customers.length > 1) {
		frappe.msgprint({
			title: __("Multiple Customers Selected"),
			indicator: "red",
			message: __(
				"Selected waybills belong to multiple customers: <b>{0}</b>.<br>A Sales Invoice can only be created for a single Customer.",
				[customers.join(", ")]
			),
		});
		return;
	}

	const fallbackCustomer = customers.length
		? customers[0]
		: first_value(report.get_filter_value("customer"));
	const fallbackProject = projects.length
		? projects[0]
		: first_value(report.get_filter_value("projects"));

	let d = null;

	const fields = [
		{
			fieldname: "customer",
			label: __("Customer"),
			fieldtype: "Link",
			options: "Customer",
			default: fallbackCustomer,
			reqd: 1,
		},
		{
			fieldname: "project",
			label: __("Project"),
			fieldtype: "Link",
			options: "Project",
			default: fallbackProject,
			get_query: () => {
				const cust = d ? d.get_value("customer") : fallbackCustomer;
				return { filters: { customer: cust || fallbackCustomer } };
			},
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
			label: __("Exclude Non-Delivered Trips (Keep only Delivered: {0})", [
				deliveredWbs.length,
			]),
			fieldtype: "Check",
			default: 1,
		});
	}

	d = new frappe.ui.Dialog({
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

			const newTab = open_pending_tab();
			execute_create_sales_invoice_api(
				report,
				finalWbs,
				values.customer,
				values.project,
				d,
				newTab
			);
		},
	});

	d.show();
}

function execute_create_sales_invoice_api(
	report,
	waybill_ids,
	customer,
	project,
	dialogInstance,
	newTab
) {
	const filters = get_current_filters(report);

	frappe.call({
		method: "fleeto.fleeto.report.fleet_report.fleet_report.create_sales_invoice_from_report",
		args: {
			customer: customer,
			project: project,
			waybills: waybill_ids,
			from_date: (filters && filters.from_date) || null,
			to_date: (filters && filters.to_date) || null,
		},
		freeze: true,
		freeze_message: __("Building journey rates and creating Draft Sales Invoice..."),
		callback: (r) => {
			if (r.message && r.message.status === "success") {
				const invoice_name = r.message.sales_invoice;
				report._selected_waybills.clear();
				update_invoice_button_label(report);

				if (dialogInstance) {
					dialogInstance.hide();
				}

				frappe.show_alert({
					message: __("Draft Sales Invoice {0} created in a new tab.", [invoice_name]),
					indicator: "green",
				});

				const targetUrl = frappe.urllib.get_full_url(
					`/app/sales-invoice/${encodeURIComponent(invoice_name)}`
				);
				if (newTab && !newTab.closed) {
					newTab.location.href = targetUrl;
					newTab.focus();
				} else {
					window.open(targetUrl, "_blank");
				}

				report.refresh();
			} else {
				if (newTab && !newTab.closed) {
					newTab.close();
				}
			}
		},
		error: () => {
			if (newTab && !newTab.closed) {
				newTab.close();
			}
		},
	});
}
