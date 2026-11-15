frappe.pages["movement-controller"].on_page_load = function (wrapper) {
	var page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Movement Controller"),
		single_column: true,
	});
	$(wrapper).find(".page-head").hide();

	let currentFilter = "all";
	let isLive = true;
	let refreshTimer = null;
	let cachedData = null;
	let debounceTimer = null;
	let isInitialized = false;
	let reqId = 0;
	let detailDialog = null;
	let pageCount = 100;
	let rowLimit = 100;

	let yardControl = null;
	let customerControl = null;
	let projectControl = null;

	const PAGING_VALUES = [100, 200, 300, 2500];
	const esc = (v) => frappe.utils.escape_html(String(v === undefined || v === null ? "" : v));
	const cint = (v) => {
		if (typeof window.cint === "function") {
			return window.cint(v);
		}
		let n = parseInt(v, 10);
		return isNaN(n) ? 0 : n;
	};

	const COL_STORAGE_KEY = "fleeto:movement-controller:columns:v2";
	const COLUMN_DEFS = [
		{
			key: "container",
			label: "Container",
			required: true,
			default: true,
			width: "190px",
			full: true,
		},
		{ key: "type", label: "Type", default: true, width: "64px" },
		{ key: "yard", label: "Current Yard", default: true, width: "130px" },
		{ key: "path", label: "Movement", default: true, width: "150px" },
		{ key: "dwell", label: "Dwell", default: true, width: "72px", num: true },
		{ key: "out_time", label: "OUT Time", default: true, width: "120px" },
		{ key: "in_time", label: "IN Time", default: true, width: "120px" },
		{ key: "out_eir", label: "OUT EIR", default: true, width: "110px" },
		{ key: "in_eir", label: "IN EIR", default: true, width: "110px" },
		{ key: "waybill", label: "Waybill", default: true, width: "130px" },
		{ key: "truck", label: "Truck", default: true, width: "90px" },
		{ key: "customer", label: "Customer", default: true, width: "120px" },
		{ key: "seal", label: "Seal", default: false, width: "90px" },
		{ key: "cro", label: "CRO", default: false, width: "100px" },
		{ key: "route", label: "Route", default: false, width: "140px" },
		{ key: "driver", label: "Driver", default: false, width: "120px" },
		{ key: "transporter", label: "Transporter", default: false, width: "120px" },
		{ key: "remarks", label: "Remarks", default: false, width: "140px" },
		{ key: "storage", label: "Storage", default: false, width: "80px", num: true },
	];

	let visibleColumns = loadVisibleColumns();

	function loadVisibleColumns() {
		const defaults = COLUMN_DEFS.filter((c) => c.default || c.required).map((c) => c.key);
		try {
			const raw = localStorage.getItem(COL_STORAGE_KEY);
			if (!raw) return defaults.slice();
			const saved = JSON.parse(raw);
			if (!Array.isArray(saved) || !saved.length) return defaults.slice();
			const allowed = new Set(COLUMN_DEFS.map((c) => c.key));
			const next = saved.filter((k) => allowed.has(k));
			COLUMN_DEFS.forEach((c) => {
				if (c.required && !next.includes(c.key)) next.push(c.key);
			});
			return next.length ? next : defaults.slice();
		} catch (e) {
			return defaults.slice();
		}
	}

	function saveVisibleColumns(keys) {
		visibleColumns = keys.slice();
		localStorage.setItem(COL_STORAGE_KEY, JSON.stringify(visibleColumns));
	}

	function getActiveColumns() {
		const set = new Set(visibleColumns);
		return COLUMN_DEFS.filter((c) => set.has(c.key) || c.required);
	}

	function applyGridTemplate() {
		const cols = getActiveColumns();
		$body.css("--mc-grid-cols", cols.map((c) => c.width).join(" "));
	}

	$("#mc-page-styles").remove();
	if (!$("#mc-fonts").length) {
		$("head").append(
			`<link id="mc-fonts" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@500;600&display=swap" rel="stylesheet">`
		);
	}
	$("head").append(`
        <style id="mc-page-styles">
            .mc-wrapper { font-family: 'IBM Plex Sans', sans-serif; background: #f3f4f6; padding: 12px 14px; color: #1f272e; font-size: 12px; }
            .mc-mono { font-family: 'IBM Plex Mono', monospace; }
            .mc-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
            .mc-eyebrow { font-size: 10px; text-transform: uppercase; color: #5b6770; font-weight: 600; letter-spacing: .03em; }
            .mc-title { margin: 0; font-size: 18px; font-weight: 700; }
            .mc-head-actions { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
            .mc-live { background: #fff; border: 1px solid #d9dee3; border-radius: 999px; padding: 4px 10px; font-size: 12px; display: flex; align-items: center; gap: 6px; }
            .mc-dot-live { animation: mclivepulse 1.6s ease-out infinite; width: 8px; height: 8px; border-radius: 50%; background: #16a34a; display: inline-block; }
            @keyframes mclivepulse { 0% { box-shadow: 0 0 0 0 rgba(22,163,74,.55); } 100% { box-shadow: 0 0 0 8px rgba(22,163,74,0); } }
            .mc-btn { min-height: 28px; padding: 0 10px; border-radius: 6px; border: 1px solid #c3cad1; background: #fff; cursor: pointer; font-size: 12px; font-weight: 500; white-space: nowrap; transition: background .15s; display: inline-flex; align-items: center; justify-content: center; text-decoration: none !important; color: inherit; }
            .mc-btn:hover { background: #f8fafc; }
            .mc-btn:disabled { opacity: .5; cursor: not-allowed; }
            .mc-btn-primary { background: #1f6fd1; color: #fff; border: 0; font-weight: 600; }
            .mc-btn-primary:hover { background: #195bb0; color: #fff; }
            .mc-btn-active { background: #e8f1fb; border-color: #1f6fd1; color: #1f6fd1; font-weight: 600; }
            .mc-btn-sm { min-height: 24px; padding: 0 8px; font-size: 11px; }
            .mc-btn-info { background: #e8f1fb; border-color: #1f6fd1; color: #1f6fd1; font-weight: 600; }
            .mc-kpi-card.mc-kpi-click { cursor: pointer; }
            .mc-kpi-card.mc-kpi-click:hover { border-color: #1f6fd1; }
            .mc-quick-filters { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
            .mc-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 10px; margin-bottom: 12px; }
            .mc-kpi-card { background: #fff; border: 1px solid #d9dee3; border-radius: 10px; padding: 9px 12px; display: flex; flex-direction: column; gap: 3px; min-width: 0; }
            .mc-kpi-label { font-size: 11px; color: #5b6770; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
            .mc-kpi-val { font-size: 20px; font-weight: 700; line-height: 1.15; }
            .mc-kpi-sub { font-size: 10px; color: #5b6770; }
            .mc-filters { position: relative; z-index: 30; background: #fff; border: 1px solid #d9dee3; border-radius: 10px; padding: 10px 12px; margin-bottom: 12px; overflow: visible; }
            .mc-filter-field .awesomplete > ul { z-index: 50 !important; background: #fff; }
            .mc-filter-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 8px; align-items: flex-end; }
            .mc-filter-grid label { font-size: 11px; color: #5b6770; margin: 0 0 2px; display: block; }
            .mc-filter-grid .form-control { height: 30px !important; font-size: 12px; border-radius: 6px; border: 1px solid #c3cad1; padding: 3px 8px; }
            .mc-filter-field .frappe-control, .mc-filter-field .form-group { margin: 0 !important; padding: 0 !important; }
            .mc-filter-field .clearfix, .mc-filter-field .help-box, .mc-filter-field .control-label, .mc-filter-field .control-value { display: none !important; }
            .mc-filter-field .control-input-wrapper, .mc-filter-field .control-input, .mc-filter-field .awesomplete { display: block !important; margin: 0 !important; padding: 0 !important; width: 100%; }
            .mc-filter-field input.form-control { height: 30px !important; margin: 0 !important; }
            .mc-filter-field .link-btn { top: 0 !important; height: 30px; display: flex; align-items: center; }
            .mc-filter-bottom { display: flex; justify-content: space-between; align-items: center; margin-top: 10px; gap: 8px; flex-wrap: wrap; }
            .mc-tabs { display: flex; gap: 4px; overflow-x: auto; max-width: 100%; padding-bottom: 2px; }
            .mc-table { background: #fff; border: 1px solid #d9dee3; border-radius: 10px; overflow-x: auto; overflow-y: hidden; }
            .mc-grid-header, .mc-grid-row { display: grid; grid-template-columns: var(--mc-grid-cols); gap: 6px; align-items: center; padding: 8px 12px; min-width: max-content; width: max-content; }
            .mc-grid-header > .mc-sticky-left,
            .mc-grid-row > .mc-sticky-left {
                position: sticky;
                left: 0;
                z-index: 6;
                align-self: stretch;
                display: flex;
                flex-direction: column;
                justify-content: center;
                align-items: stretch;
                margin-top: -8px;
                margin-bottom: -8px;
                padding: 8px 10px 8px 12px;
                box-shadow: 8px 0 10px -8px rgba(31, 39, 46, .28);
            }
            .mc-grid-header > .mc-sticky-left { background: #eef1f4; z-index: 8; }
            .mc-grid-row > .mc-sticky-left { background: #fff; }
            .mc-id-stack { display: flex; flex-direction: column; align-items: stretch; gap: 2px; min-width: 0; width: 100%; }
            .mc-id-top { display: flex; align-items: center; justify-content: space-between; gap: 6px; min-width: 0; }
            .mc-id-top .mc-mono { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
            .mc-id-stack .mc-pill-row { display: flex; flex-wrap: wrap; gap: 4px; align-items: center; }
            .mc-id-stack .mc-btn-detail { flex: 0 0 auto; padding: 1px 7px; line-height: 1.2; }
            .mc-col-menu { position: absolute; z-index: 40; top: calc(100% + 6px); right: 0; background: #fff; border: 1px solid #d9dee3; border-radius: 10px; box-shadow: 0 8px 24px rgba(31, 39, 46, .12); min-width: 220px; padding: 8px; }
            .mc-col-menu-title { font-size: 10px; font-weight: 600; color: #5b6770; text-transform: uppercase; margin: 0 0 6px 4px; }
            .mc-col-item { display: flex; align-items: center; gap: 8px; padding: 5px 6px; border-radius: 6px; cursor: pointer; }
            .mc-col-item:hover { background: #f3f4f6; }
            .mc-col-item input { margin: 0; }
            .mc-col-item.disabled { opacity: .55; cursor: not-allowed; }
            .mc-col-actions { display: flex; gap: 6px; margin-top: 8px; padding-top: 8px; border-top: 1px solid #edf0f3; }
            .mc-col-wrap { position: relative; }
            .mc-grid-header { background: #eef1f4; font-size: 10px; font-weight: 600; color: #3d4b59; text-transform: uppercase; }
            .mc-grid-row { border-bottom: 1px solid #edf0f3; font-size: 12px; }
            .mc-grid-row > div { min-width: 0; overflow-wrap: anywhere; }
            .mc-num { text-align: right; }
            .mc-sub { font-size: 9px; color: #888; font-weight: 400; }
            .mc-pill { display: inline-block; padding: 2px 7px; border-radius: 999px; font-size: 10px; font-weight: 600; }
            .mc-actions { display: flex; gap: 4px; justify-content: center; flex-wrap: wrap; }
            .mc-empty { padding: 24px; text-align: center; color: #888; }
            .mc-paging { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-top: 10px; padding: 8px 4px; }
            .mc-paging .btn-group { display: inline-flex; gap: 0; }
            .mc-wrapper, .mc-wrapper div, .mc-wrapper span, .mc-wrapper a, .mc-wrapper strong { font-size: 11px !important; line-height: 1.3 !important; }
            .mc-wrapper .mc-eyebrow { font-size: 9.5px !important; }
            .mc-wrapper .mc-title { font-size: 16px !important; line-height: 1.2 !important; }
            .mc-wrapper .mc-kpi-val { font-size: 17px !important; line-height: 1.15 !important; }
            .mc-wrapper .mc-btn-sm { font-size: 10.5px !important; }
            .mc-wrapper .mc-grid-header, .mc-wrapper .mc-grid-header div { font-size: 9.5px !important; }
            .mc-wrapper .mc-grid-row .mc-sub { font-size: 9px !important; }
            .mc-wrapper .mc-grid-row .mc-pill { font-size: 9px !important; white-space: nowrap; }
            @media (max-width: 1279px) {
                .mc-grid-header { display: none; }
                #mc-rows-container { padding: 4px 0; }
                .mc-grid-row { grid-template-columns: repeat(3, minmax(0, 1fr)) !important; gap: 8px 10px; margin: 8px; padding: 10px; border: 1px solid #e3e7eb; border-radius: 8px; }
                .mc-grid-row > div[data-l]::before { content: attr(data-l); display: block; font-size: 9px; text-transform: uppercase; color: #8a95a0; margin-bottom: 1px; letter-spacing: .02em; }
                .mc-grid-row > .full { grid-column: 1 / -1; }
                .mc-num { text-align: left; }
                .mc-actions { justify-content: flex-start; }
                .mc-grid-header > .mc-sticky-left,
                .mc-grid-row > .mc-sticky-left {
                    position: static;
                    box-shadow: none;
                    margin: 0;
                    padding: 0;
                    background: transparent;
                }
            }
            @media (max-width: 640px) {
                .mc-wrapper { padding: 8px; }
                .mc-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
                .mc-filter-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
                .mc-grid-row { grid-template-columns: repeat(2, minmax(0, 1fr)) !important; }
                .mc-live-sub { display: none; }
                .mc-head-actions { width: 100%; }
                .mc-head-actions .mc-btn { flex: 1; }
                .mc-tabs { width: 100%; }
            }
            .mc-dlg-summary { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
            .mc-dlg-stat { flex: 1; min-width: 100px; border: 1px solid #d9dee3; border-radius: 8px; padding: 8px 10px; background: #fff; }
            .mc-dlg-stat .lbl { font-size: 11px; color: #5b6770; }
            .mc-dlg-stat .val { font-size: 18px; font-weight: 700; }
            .mc-dlg-toolbar { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 10px; }
            .mc-dlg-table-wrap { max-height: 280px; overflow: auto; border: 1px solid #d9dee3; border-radius: 8px; margin-bottom: 12px; }
            .mc-dlg-table { width: 100%; margin: 0; font-size: 12px; }
            .mc-dlg-table th { background: #eef1f4; font-size: 10px; text-transform: uppercase; color: #3d4b59; white-space: nowrap; position: sticky; top: 0; }
            .mc-dlg-table td { vertical-align: middle !important; }
            .mc-section-title { font-size: 11px; font-weight: 600; color: #3d4b59; text-transform: uppercase; margin: 0 0 6px; }
        </style>
    `);

	let $body = $(`<div class="mc-wrapper"></div>`).appendTo(page.main);

	function makeLinkControl(parent, options, fieldname, placeholder) {
		return frappe.ui.form.make_control({
			parent: $(parent),
			df: {
				fieldtype: "Link",
				options,
				fieldname,
				placeholder,
				change: function () {
					if (isInitialized) {
						rowLimit = pageCount;
						fetchData();
					}
				},
			},
			render_input: true,
		});
	}

	function initLayout() {
		$body.html(`
            <div class="mc-head">
                <div>
                    <div class="mc-eyebrow">Yard Movement Queue</div>
                    <h2 class="mc-title">Movement Controller</h2>
                </div>
                <div class="mc-head-actions">
                    <div class="mc-live">
                        <span class="mc-dot-live"></span>
                        <strong id="mc-live-status-text" style="color:#14653a">LIVE</strong>
                        <span id="mc-live-sub-text" class="mc-live-sub" style="color:#5b6770">Auto-sync</span>
                    </div>
                    <button class="mc-btn" id="mc-btn-toggle-live">Pause Live</button>
                    <div class="mc-col-wrap">
                        <button class="mc-btn" id="mc-btn-columns" title="Show or hide table columns">Columns</button>
                        <div id="mc-col-menu" class="mc-col-menu" style="display:none;"></div>
                    </div>
                    <button class="mc-btn" id="mc-btn-open-report">Open Report</button>
                    <button class="mc-btn mc-btn-primary" id="mc-btn-export-xlsx">Export Excel</button>
                </div>
            </div>
            <div id="mc-kpis-container" class="mc-kpis"></div>
            <div class="mc-filters">
                <div class="mc-filter-grid">
                    <div class="mc-filter-field"><label>Yard</label><div id="mc-f-yard-wrapper"></div></div>
                    <div class="mc-filter-field"><label>Customer</label><div id="mc-f-customer-wrapper"></div></div>
                    <div class="mc-filter-field"><label>Project</label><div id="mc-f-project-wrapper"></div></div>
                    <div><label>Search</label><input type="text" id="mc-f-search" placeholder="Container / waybill / CRO / truck / driver" class="form-control"></div>
                </div>
                <div class="mc-filter-bottom">
                    <div class="mc-quick-filters">
                        <button class="mc-btn" id="mc-btn-reset">Reset Filters</button>
                    </div>
                    <div id="mc-tab-group" class="mc-tabs"></div>
                </div>
            </div>
            <div class="mc-table">
                <div class="mc-grid-header" id="mc-grid-header"></div>
                <div id="mc-rows-container"><div class="mc-empty">Loading movements...</div></div>
            </div>
            <div id="mc-paging" class="mc-paging list-paging-area level" style="display:none;"></div>
        `);

		yardControl = makeLinkControl("#mc-f-yard-wrapper", "Warehouse", "yard", __("All Yards"));
		customerControl = makeLinkControl(
			"#mc-f-customer-wrapper",
			"Customer",
			"customer",
			__("All Customers")
		);
		projectControl = makeLinkControl(
			"#mc-f-project-wrapper",
			"Project",
			"project",
			__("All Projects")
		);

		$("#mc-f-search").on("input", function () {
			clearTimeout(debounceTimer);
			debounceTimer = setTimeout(function () {
				rowLimit = pageCount;
				fetchData();
			}, 350);
		});
		$("#mc-btn-reset").on("click", function () {
			$("#mc-f-search").val("");
			if (yardControl) yardControl.set_value("");
			if (customerControl) customerControl.set_value("");
			if (projectControl) projectControl.set_value("");
			currentFilter = "all";
			pageCount = 100;
			rowLimit = 100;
			fetchData();
		});
		$("#mc-btn-toggle-live").on("click", function () {
			isLive = !isLive;
			updateLiveStatusUI();
		});
		$("#mc-btn-columns").on("click", function (e) {
			e.stopPropagation();
			const $menu = $("#mc-col-menu");
			if ($menu.is(":visible")) {
				$menu.hide();
				return;
			}
			renderColumnMenu();
			$menu.show();
		});
		$(document)
			.off("click.mcCols")
			.on("click.mcCols", function (e) {
				if (!$(e.target).closest(".mc-col-wrap").length) {
					$("#mc-col-menu").hide();
				}
			});
		$("#mc-btn-export-xlsx").on("click", exportToExcel);
		$("#mc-btn-open-report").on("click", openMovementReport);
		$body.on("click", ".mc-tab-btn", function () {
			currentFilter = $(this).data("tab");
			rowLimit = pageCount;
			if (cachedData) renderView(cachedData);
		});
		$body.on("click", ".mc-kpi-goto", function () {
			const tab = $(this).data("tab");
			if (!tab) return;
			currentFilter = tab;
			rowLimit = pageCount;
			if (cachedData) renderView(cachedData);
		});
		$body.on("click", ".mc-btn-detail", function () {
			openDetailDialog({
				container: $(this).data("container"),
				project_waybill: $(this).data("waybill"),
				out_eir: $(this).data("out-eir"),
				in_eir: $(this).data("in-eir"),
			});
		});
		$("#mc-paging").on("click", ".btn-paging", function () {
			pageCount = cint($(this).data("value")) || 100;
			rowLimit = pageCount;
			markPagingButtons();
			if (cachedData) renderView(cachedData);
		});
		$("#mc-paging").on("click", ".btn-more", function () {
			rowLimit = (cint(rowLimit) || pageCount) + pageCount;
			if (cachedData) renderView(cachedData);
		});
		$("#mc-paging").on("click", ".btn-show-all", function () {
			rowLimit = 0;
			if (cachedData) renderView(cachedData);
		});

		if (frappe.route_options) {
			const opts = frappe.route_options;
			if (opts.yard && yardControl) yardControl.set_value(opts.yard);
			if (opts.customer && customerControl) customerControl.set_value(opts.customer);
			if (opts.project && projectControl) projectControl.set_value(opts.project);
			if (opts.container_number) $("#mc-f-search").val(opts.container_number);
			if (opts.project_waybill) $("#mc-f-search").val(opts.project_waybill);
			frappe.route_options = null;
		}

		isInitialized = true;
	}

	function updateLiveStatusUI() {
		$("#mc-btn-toggle-live").text(isLive ? "Pause Live" : "Resume Live");
		$("#mc-live-status-text")
			.text(isLive ? "LIVE" : "PAUSED")
			.css("color", isLive ? "#14653a" : "#8f1d49");
		$("#mc-live-sub-text").text(isLive ? "Auto-sync" : "Paused");
		$(".mc-dot-live").css("background", isLive ? "#16a34a" : "#8f1d49");
	}

	function fetchData() {
		let id = ++reqId;
		frappe.call({
			method: "fleeto.fleeto.page.movement_controller.movement_controller.get_movement_report_data",
			args: {
				yard: yardControl ? yardControl.get_value() : "",
				customer: customerControl ? customerControl.get_value() : "",
				project: projectControl ? projectControl.get_value() : "",
				search_term: $("#mc-f-search").val(),
			},
			callback: function (r) {
				if (id !== reqId) return;
				if (r.message) {
					cachedData = r.message;
					renderView(r.message);
				}
			},
		});
	}

	function kpiCard(label, value, color, extra) {
		return `<div class="mc-kpi-card">
            <span class="mc-kpi-label" title="${esc(label)}">${esc(label)}</span>
            <span class="mc-mono mc-kpi-val" ${
				color ? `style="color:${color}"` : ""
			}>${value}</span>
            ${extra || ""}
        </div>`;
	}

	function renderColumnMenu() {
		const active = new Set(getActiveColumns().map((c) => c.key));
		const items = COLUMN_DEFS.map((c) => {
			const checked = active.has(c.key) ? "checked" : "";
			const disabled = c.required ? "disabled" : "";
			const cls = c.required ? "mc-col-item disabled" : "mc-col-item";
			return `<label class="${cls}">
				<input type="checkbox" data-col="${esc(c.key)}" ${checked} ${disabled}>
				<span>${esc(c.label)}${c.required ? " *" : ""}</span>
			</label>`;
		}).join("");
		$("#mc-col-menu").html(`
			<div class="mc-col-menu-title">${__("Columns")}</div>
			${items}
			<div class="mc-col-actions">
				<button type="button" class="mc-btn mc-btn-sm" id="mc-col-reset">${__("Reset")}</button>
				<button type="button" class="mc-btn mc-btn-sm mc-btn-primary" id="mc-col-apply">${__(
					"Apply"
				)}</button>
			</div>
		`);
		$("#mc-col-reset")
			.off("click")
			.on("click", function () {
				saveVisibleColumns(
					COLUMN_DEFS.filter((c) => c.default || c.required).map((c) => c.key)
				);
				$("#mc-col-menu").hide();
				if (cachedData) renderView(cachedData);
			});
		$("#mc-col-apply")
			.off("click")
			.on("click", function () {
				const keys = [];
				$("#mc-col-menu input[data-col]").each(function () {
					if (this.checked) keys.push($(this).data("col"));
				});
				COLUMN_DEFS.forEach((c) => {
					if (c.required && !keys.includes(c.key)) keys.push(c.key);
				});
				saveVisibleColumns(keys);
				$("#mc-col-menu").hide();
				if (cachedData) renderView(cachedData);
			});
	}

	function renderGridHeader() {
		const cols = getActiveColumns();
		$("#mc-grid-header").html(
			cols
				.map((c) => {
					if (c.key === "container") {
						return `<div class="mc-sticky-left">${esc(c.label)}</div>`;
					}
					const cls = c.num ? ' class="mc-num"' : "";
					return `<div${cls}>${esc(c.label)}</div>`;
				})
				.join("")
		);
	}

	function eirLink(name) {
		if (!name) return "-";
		return `<a class="mc-mono" href="/app/eir/${encodeURIComponent(
			name
		)}" target="_blank" style="color:#1f6fd1;text-decoration:none;">${esc(name)}</a>`;
	}

	function renderRowCells(r) {
		const dwell = cint(r.dwell_days);
		const inYard = (r.current_status || "") === "In Yard";
		const dwellColor = !inYard
			? "#8a95a0"
			: dwell >= 7
			? "#be123c"
			: dwell >= 3
			? "#ca8a04"
			: "#0f766e";
		const dwellText = inYard ? String(dwell) : "—";
		const cells = {
			container: () => `<div class="full mc-sticky-left" data-l="Container">
				<div class="mc-id-stack">
					<div class="mc-id-top">
						<div class="mc-mono" style="font-weight:600;white-space:nowrap;">${esc(
							r.container_number || "-"
						)}</div>
						<button type="button" class="mc-btn mc-btn-sm mc-btn-detail"
							data-container="${esc(r.container_number || "")}"
							data-waybill="${esc(r.project_waybill || "")}"
							data-out-eir="${esc(r.out_eir || "")}"
							data-in-eir="${esc(r.in_eir || "")}">Details</button>
					</div>
					<div class="mc-pill-row">
						<span class="mc-pill" style="background:${esc(r.pill_bg)};color:${esc(r.pill_fg)}">${esc(
				r.status_label || r.current_status || "-"
			)}</span>
						${
							cint(r.need_in)
								? `<span class="mc-pill" style="background:#fff1e7;color:#c2410c;">NEED IN</span>`
								: ""
						}
					</div>
				</div>
			</div>`,
			type: () => `<div data-l="Type">${esc(r.container_type || "-")}</div>`,
			yard: () => `<div data-l="Current Yard">${esc(r.current_yard || "-")}</div>`,
			path: () =>
				`<div data-l="Movement" class="mc-mono">${esc(r.movement_path || "-")}</div>`,
			dwell: () =>
				`<div data-l="Dwell" class="mc-mono mc-num" style="color:${dwellColor};font-weight:600;">${dwellText}</div>`,
			out_time: () =>
				`<div data-l="OUT Time">${esc(r.out_time_fmt || r.out_time || "-")}</div>`,
			in_time: () => `<div data-l="IN Time">${esc(r.in_time_fmt || r.in_time || "-")}</div>`,
			out_eir: () => `<div data-l="OUT EIR">${eirLink(r.out_eir)}</div>`,
			in_eir: () => `<div data-l="IN EIR">${eirLink(r.in_eir)}</div>`,
			waybill: () =>
				`<div data-l="Waybill">${
					r.project_waybill
						? `<a href="/app/project-waybill/${encodeURIComponent(
								r.project_waybill
						  )}" target="_blank" style="color:#1f6fd1;text-decoration:none;">${esc(
								r.project_waybill
						  )}</a>`
						: "-"
				}</div>`,
			truck: () => `<div data-l="Truck">${esc(r.vehicle || "-")}</div>`,
			customer: () => `<div data-l="Customer">${esc(r.customer || "-")}</div>`,
			seal: () => `<div data-l="Seal">${esc(r.container_seal || "-")}</div>`,
			cro: () => `<div data-l="CRO">${esc(r.cro_number || "-")}</div>`,
			route: () => `<div data-l="Route">${esc(r.routes || "-")}</div>`,
			driver: () => `<div data-l="Driver">${esc(r.driver_name || r.driver || "-")}</div>`,
			transporter: () => `<div data-l="Transporter">${esc(r.transporter || "-")}</div>`,
			remarks: () =>
				`<div data-l="Remarks">${esc(
					r.movement_remarks || r.waybill_remarks || "-"
				)}</div>`,
			storage: () =>
				`<div data-l="Storage" class="mc-num">${
					r.storage_price == null ? "-" : esc(r.storage_price)
				}</div>`,
		};
		return getActiveColumns()
			.map((c) => (cells[c.key] ? cells[c.key]() : ""))
			.join("");
	}

	function filterRows(allRows) {
		let rows = allRows || [];
		if (currentFilter === "all") return rows;
		if (currentFilter === "in_yard") return rows.filter((r) => r.current_status === "In Yard");
		if (currentFilter === "in_transit")
			return rows.filter((r) => r.current_status === "In Transit");
		if (currentFilter === "watch") return rows.filter((r) => cint(r.watch));
		if (currentFilter === "critical") return rows.filter((r) => cint(r.critical));
		if (currentFilter === "need_in") return rows.filter((r) => cint(r.need_in));
		return rows;
	}

	function pageRows(rows) {
		if (!rowLimit || rowLimit <= 0 || rows.length <= rowLimit) return rows;
		return rows.slice(0, rowLimit);
	}

	function markPagingButtons() {
		const $p = $("#mc-paging");
		$p.find(".btn-paging").removeClass("mc-btn-info");
		$p.find(`.btn-paging[data-value="${pageCount}"]`).addClass("mc-btn-info");
	}

	function updatePaging(filteredLen) {
		const $p = $("#mc-paging");
		if (!filteredLen) {
			$p.hide();
			return;
		}
		const shown = rowLimit <= 0 ? filteredLen : Math.min(rowLimit, filteredLen);
		const hasMore = rowLimit > 0 && shown < filteredLen;
		$p.html(`
			<div class="level-left">
				<div class="btn-group">
					${PAGING_VALUES.map(
						(v) =>
							`<button type="button" class="mc-btn mc-btn-sm btn-paging ${
								pageCount === v && rowLimit > 0 ? "mc-btn-info" : ""
							}" data-value="${v}">${v}</button>`
					).join("")}
				</div>
				<span class="text-muted" style="margin-left:10px;">${__("Showing {0} of {1}", [
					shown,
					filteredLen,
				])}</span>
			</div>
			<div class="level-right">
				<button type="button" class="mc-btn mc-btn-sm btn-more" style="${
					hasMore ? "" : "display:none;"
				}">${__("Show More")}</button>
				<button type="button" class="mc-btn mc-btn-sm btn-show-all" style="${
					hasMore ? "margin-left:8px;" : "display:none;"
				}">${__("Show All")}</button>
			</div>
		`);
		$p.show();
		markPagingButtons();
	}

	function renderView(data) {
		let k = data.kpis || {};
		let allRows = data.rows || [];
		let filtered = filterRows(allRows);
		let rows = pageRows(filtered);

		const cnt = {
			all: allRows.length,
			in_yard: allRows.filter((r) => r.current_status === "In Yard").length,
			in_transit: allRows.filter((r) => r.current_status === "In Transit").length,
			watch: allRows.filter((r) => cint(r.watch)).length,
			critical: allRows.filter((r) => cint(r.critical)).length,
			need_in: allRows.filter((r) => cint(r.need_in)).length,
		};

		$("#mc-kpis-container").html(
			kpiCard(
				"Containers",
				k.total || 0,
				"",
				`<span class="mc-kpi-sub">latest legs</span>`
			) +
				`<div class="mc-kpi-card mc-kpi-click mc-kpi-goto" data-tab="in_yard"><span class="mc-kpi-label">In Yard</span><span class="mc-mono mc-kpi-val" style="color:#0f766e">${
					k.in_yard || 0
				}</span></div>` +
				`<div class="mc-kpi-card mc-kpi-click mc-kpi-goto" data-tab="in_transit"><span class="mc-kpi-label">In Transit</span><span class="mc-mono mc-kpi-val" style="color:#c2410c">${
					k.in_transit || 0
				}</span></div>` +
				`<div class="mc-kpi-card mc-kpi-click mc-kpi-goto" data-tab="watch"><span class="mc-kpi-label">Watch 3-6d</span><span class="mc-mono mc-kpi-val" style="color:#ca8a04">${
					k.watch || 0
				}</span></div>` +
				`<div class="mc-kpi-card mc-kpi-click mc-kpi-goto" data-tab="critical"><span class="mc-kpi-label">Critical 7+d</span><span class="mc-mono mc-kpi-val" style="color:#be123c">${
					k.critical || 0
				}</span></div>` +
				`<div class="mc-kpi-card mc-kpi-click mc-kpi-goto" data-tab="need_in"><span class="mc-kpi-label">Need Following IN</span><span class="mc-mono mc-kpi-val" style="color:#c2410c">${
					k.need_in || 0
				}</span></div>`
		);

		const tab = (key, label, n) =>
			`<button class="mc-btn mc-tab-btn ${
				currentFilter === key ? "mc-btn-primary" : ""
			}" data-tab="${key}">${label} (${n})</button>`;
		$("#mc-tab-group").html(
			tab("all", "All", cnt.all) +
				tab("in_yard", "In Yard", cnt.in_yard) +
				tab("in_transit", "In Transit", cnt.in_transit) +
				tab("watch", "Watch", cnt.watch) +
				tab("critical", "Critical", cnt.critical) +
				tab("need_in", "Need IN", cnt.need_in)
		);

		renderGridHeader();
		updatePaging(filtered.length);

		if (!rows.length) {
			$("#mc-rows-container").html(
				`<div class="mc-empty">${__("No movements match the filter criteria.")}</div>`
			);
			applyGridTemplate();
			return;
		}

		$("#mc-rows-container").html(
			rows.map((r) => `<div class="mc-grid-row">${renderRowCells(r)}</div>`).join("")
		);
		applyGridTemplate();
	}

	function openMovementReport() {
		frappe.route_options = {
			yard: yardControl ? yardControl.get_value() : "",
			customer: customerControl ? customerControl.get_value() : "",
			project: projectControl ? projectControl.get_value() : "",
		};
		frappe.set_route("query-report", "Container Movement");
	}

	function exportToExcel() {
		if (!cachedData || !cachedData.rows || !cachedData.rows.length) {
			frappe.msgprint(__("No data available to export."));
			return;
		}
		if (!filterRows(cachedData.rows || []).length) {
			frappe.msgprint(__("No rows match the current tab filter."));
			return;
		}
		const args = {
			yard: yardControl ? yardControl.get_value() : "",
			customer: customerControl ? customerControl.get_value() : "",
			project: projectControl ? projectControl.get_value() : "",
			search_term: $("#mc-f-search").val(),
			kind: currentFilter,
		};
		const url = frappe.urllib.get_full_url(
			"/api/method/fleeto.fleeto.page.movement_controller.movement_controller.export_movement_excel?" +
				$.param(args)
		);
		window.open(url);
	}

	function openDetailDialog(opts) {
		frappe.call({
			method: "fleeto.fleeto.page.movement_controller.movement_controller.get_movement_leg_detail",
			args: opts,
			freeze: true,
			callback(r) {
				if (!r.message) return;
				const d = r.message;
				if (detailDialog) detailDialog.hide();
				detailDialog = new frappe.ui.Dialog({
					title: __("Movement") + " · " + esc(d.container_number || ""),
					size: "extra-large",
					fields: [{ fieldtype: "HTML", fieldname: "body" }],
				});
				renderDetailBody(d);
				detailDialog.show();
			},
		});
	}

	function promptWarehouse(title, primaryLabel) {
		return new Promise((resolve) => {
			const dialog = new frappe.ui.Dialog({
				title,
				fields: [
					{
						fieldname: "warehouse",
						fieldtype: "Link",
						options: "Warehouse",
						label: __("To Yard"),
						reqd: 1,
					},
				],
				primary_action_label: primaryLabel,
				primary_action(values) {
					dialog.hide();
					resolve((values.warehouse || "").trim());
				},
			});
			dialog.show();
		});
	}

	function createFollowingIn(outEir) {
		promptWarehouse(__("Create Following IN"), __("Create")).then((to_yard) => {
			if (!to_yard) return;
			frappe.call({
				method: "fleeto.fleeto.doctype.eir.eir.create_following_in",
				args: { out_eir: outEir, to_yard },
				freeze: true,
				freeze_message: __("Creating following IN..."),
				callback(r) {
					if (!r.message) return;
					frappe.show_alert({
						message: __("Following IN {0}", [r.message]),
						indicator: "green",
					});
					if (detailDialog) detailDialog.hide();
					fetchData();
					frappe.set_route("Form", "EIR", r.message);
				},
			});
		});
	}

	function createFollowingOut(inEir) {
		promptWarehouse(__("Create Following OUT"), __("Create")).then((destination) => {
			if (!destination) return;
			frappe.call({
				method: "fleeto.fleeto.doctype.eir.eir.create_following_out",
				args: { in_eir: inEir, destination },
				freeze: true,
				freeze_message: __("Creating following OUT..."),
				callback(r) {
					if (!r.message) return;
					frappe.show_alert({
						message: __("Following OUT {0}", [r.message]),
						indicator: "green",
					});
					if (detailDialog) detailDialog.hide();
					fetchData();
					frappe.set_route("Form", "EIR", r.message);
				},
			});
		});
	}

	function renderDetailBody(d) {
		if (!detailDialog) return;
		const toolbar = [];
		if (cint(d.can_create_following_in) && d.out_eir) {
			toolbar.push(
				`<button type="button" class="mc-btn mc-btn-primary mc-act-follow-in">${__(
					"Create Following IN"
				)}</button>`
			);
		}
		if (cint(d.can_create_following_out) && d.in_eir) {
			toolbar.push(
				`<button type="button" class="mc-btn mc-btn-primary mc-act-follow-out">${__(
					"Create Following OUT"
				)}</button>`
			);
		}
		if (d.out_eir) {
			toolbar.push(
				`<a class="mc-btn" href="/app/eir/${encodeURIComponent(
					d.out_eir
				)}" target="_blank">${__("Open OUT EIR")}</a>`
			);
		}
		if (d.in_eir) {
			toolbar.push(
				`<a class="mc-btn" href="/app/eir/${encodeURIComponent(
					d.in_eir
				)}" target="_blank">${__("Open IN EIR")}</a>`
			);
		}
		if (d.project_waybill) {
			toolbar.push(
				`<a class="mc-btn" href="/app/project-waybill/${encodeURIComponent(
					d.project_waybill
				)}" target="_blank">${__("Open Waybill")}</a>`
			);
		}
		toolbar.push(
			`<button type="button" class="mc-btn mc-act-report">${__("Open in Report")}</button>`
		);

		const followingBits = [];
		if (d.following_in) {
			followingBits.push(
				`${__("Following IN")}: <a href="/app/eir/${encodeURIComponent(
					d.following_in
				)}" target="_blank">${esc(d.following_in)}</a>`
			);
		}
		if (d.following_out) {
			followingBits.push(
				`${__("Following OUT")}: <a href="/app/eir/${encodeURIComponent(
					d.following_out
				)}" target="_blank">${esc(d.following_out)}</a>`
			);
		}

		const html = `
			<div style="margin-bottom:8px;color:#5b6770;font-size:12px;">
				<span class="mc-pill" style="background:${esc(d.pill_bg)};color:${esc(d.pill_fg)}">${esc(
			d.status_label || d.current_status || "-"
		)}</span>
				· <b class="mc-mono">${esc(d.container_number || "-")}</b>
				${d.container_type ? " · " + esc(d.container_type) : ""}
				${d.project_waybill ? " · " + esc(d.project_waybill) : ""}
				${d.customer ? " · " + esc(d.customer) : ""}
			</div>
			<div class="mc-dlg-summary">
				<div class="mc-dlg-stat"><div class="lbl">${__(
					"Current Yard"
				)}</div><div class="val" style="font-size:14px;">${esc(
			d.current_yard || "-"
		)}</div></div>
				<div class="mc-dlg-stat"><div class="lbl">${__("Dwell")}</div><div class="val">${cint(
			d.dwell_days
		)}</div></div>
				<div class="mc-dlg-stat"><div class="lbl">${__(
					"Movement"
				)}</div><div class="val" style="font-size:13px;">${esc(
			d.movement_path || "-"
		)}</div></div>
				<div class="mc-dlg-stat"><div class="lbl">${__(
					"Truck"
				)}</div><div class="val" style="font-size:13px;">${esc(
			d.vehicle || "-"
		)}</div></div>
			</div>
			<div class="mc-dlg-toolbar">${toolbar.join("")}</div>
			${
				followingBits.length
					? `<div style="margin-bottom:10px;color:#5b6770;">${followingBits.join(
							" · "
					  )}</div>`
					: ""
			}
			<div class="mc-section-title">${__("Gate Details")}</div>
			<div class="mc-dlg-table-wrap">
				<table class="table table-bordered table-sm mc-dlg-table">
					<thead><tr>
						<th>${__("Side")}</th><th>${__("EIR")}</th><th>${__("Yard")}</th><th>${__("Time")}</th><th>${__(
			"Driver"
		)}</th>
					</tr></thead>
					<tbody>
						<tr>
							<td>OUT</td>
							<td>${eirLink(d.out_eir)}</td>
							<td>${esc(d.out_yard || "-")}</td>
							<td>${esc(d.out_time_fmt || d.out_time || "-")}</td>
							<td>${esc(d.driver_name || d.driver || "-")}</td>
						</tr>
						<tr>
							<td>IN</td>
							<td>${eirLink(d.in_eir)}</td>
							<td>${esc(d.in_yard || "-")}</td>
							<td>${esc(d.in_time_fmt || d.in_time || "-")}</td>
							<td>${esc(d.driver_name || d.driver || "-")}</td>
						</tr>
					</tbody>
				</table>
			</div>
		`;
		const $wrap = detailDialog.fields_dict.body.$wrapper;
		$wrap.html(html);
		$wrap.find(".mc-act-follow-in").on("click", () => createFollowingIn(d.out_eir));
		$wrap.find(".mc-act-follow-out").on("click", () => createFollowingOut(d.in_eir));
		$wrap.find(".mc-act-report").on("click", () => {
			frappe.route_options = {
				container_number: d.container_number,
				project_waybill: d.project_waybill,
			};
			frappe.set_route("query-report", "Container Movement");
		});
	}

	function startLiveRefresh() {
		if (refreshTimer) clearInterval(refreshTimer);
		refreshTimer = setInterval(function () {
			if (isLive && !document.hidden) fetchData();
		}, 30000);
	}

	initLayout();
	updateLiveStatusUI();
	fetchData();
	startLiveRefresh();
};
