frappe.pages["inbound-controller"].on_page_load = function (wrapper) {
	var page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Inbound Controller"),
		single_column: true,
	});
	$(wrapper).find(".page-head").hide();

	let currentFilter = "all";
	let hideCompleted = true;
	let isLive = true;
	let refreshTimer = null;
	let cachedData = null;
	let debounceTimer = null;
	let isInitialized = false;
	let reqId = 0;
	let containersDialog = null;
	let containersInbound = null;

	let projControl = null;
	let lineControl = null;
	let vesselControl = null;

	const CONTAINER_SIZES = ["20DC", "40DC", "20HC", "40HC"];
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

	const esc = (v) => frappe.utils.escape_html(String(v === undefined || v === null ? "" : v));
	const cint = (v) => {
		if (typeof window.cint === "function") {
			return window.cint(v);
		}
		let n = parseInt(v, 10);
		return isNaN(n) ? 0 : n;
	};

	const COL_STORAGE_KEY = "fleeto:inbound-controller:columns:v3";
	const COLUMN_DEFS = [
		{
			key: "status",
			label: "Status",
			required: true,
			default: true,
			width: "92px",
			full: true,
		},
		{ key: "name", label: "Inbound #", required: true, default: true, width: "110px" },
		{ key: "eta", label: "ETA", default: true, width: "88px" },
		{ key: "project", label: "Project", default: true, width: "minmax(90px, 1fr)" },
		{ key: "line", label: "Line", default: true, width: "minmax(90px, 1fr)" },
		{ key: "agent", label: "Agent Name", default: true, width: "minmax(90px, 1fr)" },
		{ key: "vessel", label: "Vessel / Voyage", default: true, width: "minmax(100px, 1.1fr)" },
		{ key: "expected", label: "Expected", default: false, width: "64px", num: true },
		{ key: "requested", label: "Requested", default: true, width: "72px", num: true },
		{ key: "received", label: "Received", default: true, width: "72px", num: true },
		{ key: "remaining", label: "Remaining", default: true, width: "64px", num: true },
		{ key: "removed", label: "Removed", default: false, width: "64px", num: true },
		{
			key: "progress",
			label: "Progress",
			default: true,
			width: "minmax(90px, .9fr)",
			full: true,
		},
		{ key: "repairs", label: "Work Orders", default: true, width: "88px" },
		{ key: "issues", label: "Issues", default: true, width: "56px", num: true },
		{
			key: "actions",
			label: "Actions",
			required: true,
			default: true,
			width: "148px",
			full: true,
		},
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
		const template = cols.map((c) => c.width).join(" ");
		$body.css("--ic-grid-cols", template);
	}

	$("#ic-page-styles").remove();
	if (!$("#ic-fonts").length) {
		$("head").append(
			`<link id="ic-fonts" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@500;600&display=swap" rel="stylesheet">`
		);
	}
	$("head").append(`
        <style id="ic-page-styles">
            .ic-wrapper { font-family: 'IBM Plex Sans', sans-serif; background: #f3f4f6; padding: 12px 14px; color: #1f272e; font-size: 12px; }
            .ic-mono { font-family: 'IBM Plex Mono', monospace; }
            .ic-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
            .ic-eyebrow { font-size: 10px; text-transform: uppercase; color: #5b6770; font-weight: 600; letter-spacing: .03em; }
            .ic-title { margin: 0; font-size: 18px; font-weight: 700; }
            .ic-head-actions { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
            .ic-live { background: #fff; border: 1px solid #d9dee3; border-radius: 999px; padding: 4px 10px; font-size: 12px; display: flex; align-items: center; gap: 6px; }
            .ic-dot-live { animation: iclivepulse 1.6s ease-out infinite; width: 8px; height: 8px; border-radius: 50%; background: #16a34a; display: inline-block; }
            @keyframes iclivepulse { 0% { box-shadow: 0 0 0 0 rgba(22,163,74,.55); } 100% { box-shadow: 0 0 0 8px rgba(22,163,74,0); } }
            .ic-btn { min-height: 28px; padding: 0 10px; border-radius: 6px; border: 1px solid #c3cad1; background: #fff; cursor: pointer; font-size: 12px; font-weight: 500; white-space: nowrap; transition: background .15s; display: inline-flex; align-items: center; justify-content: center; }
            .ic-btn:hover { background: #f8fafc; }
            .ic-btn:disabled { opacity: .5; cursor: not-allowed; }
            .ic-btn-primary { background: #1f6fd1; color: #fff; border: 0; font-weight: 600; }
            .ic-btn-primary:hover { background: #195bb0; }
            .ic-btn-outline { border: 1px solid #1f6fd1; color: #1f6fd1; font-weight: 600; }
            .ic-btn-danger { border: 1px solid #c45b6e; color: #8f1d49; }
            .ic-btn-active { background: #e8f1fb; border-color: #1f6fd1; color: #1f6fd1; font-weight: 600; }
            .ic-btn-sm { min-height: 24px; padding: 0 8px; font-size: 11px; text-decoration: none !important; color: inherit; }
            .ic-kpi-card.ic-kpi-click { cursor: pointer; }
            .ic-kpi-card.ic-kpi-click:hover { border-color: #1f6fd1; }
            .ic-quick-filters { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }

            .ic-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 10px; margin-bottom: 12px; }
            .ic-kpi-card { background: #fff; border: 1px solid #d9dee3; border-radius: 10px; padding: 9px 12px; display: flex; flex-direction: column; gap: 3px; min-width: 0; }
            .ic-kpi-label { font-size: 11px; color: #5b6770; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
            .ic-kpi-val { font-size: 20px; font-weight: 700; line-height: 1.15; }
            .ic-kpi-sub { font-size: 10px; color: #5b6770; }
            .ic-bar { height: 4px; background: #e6eaee; border-radius: 3px; overflow: hidden; }
            .ic-bar > div { height: 4px; }

            .ic-filters { background: #fff; border: 1px solid #d9dee3; border-radius: 10px; padding: 10px 12px; margin-bottom: 12px; }
            .ic-filter-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 8px; align-items: flex-end; }
            .ic-filter-grid label { font-size: 11px; color: #5b6770; margin: 0 0 2px; display: block; }
            .ic-filter-grid .form-control { height: 30px !important; font-size: 12px; border-radius: 6px; border: 1px solid #c3cad1; padding: 3px 8px; }
            .ic-filter-field .frappe-control,
            .ic-filter-field .form-group { margin: 0 !important; padding: 0 !important; }
            .ic-filter-field .clearfix,
            .ic-filter-field .help-box,
            .ic-filter-field .control-label,
            .ic-filter-field .control-value { display: none !important; }
            .ic-filter-field .control-input-wrapper,
            .ic-filter-field .control-input,
            .ic-filter-field .awesomplete { display: block !important; margin: 0 !important; padding: 0 !important; width: 100%; }
            .ic-filter-field input.form-control { height: 30px !important; margin: 0 !important; }
            .ic-filter-field .link-btn { top: 0 !important; height: 30px; display: flex; align-items: center; }
            .ic-filter-bottom { display: flex; justify-content: space-between; align-items: center; margin-top: 10px; gap: 8px; flex-wrap: wrap; }
            .ic-tabs { display: flex; gap: 4px; overflow-x: auto; max-width: 100%; padding-bottom: 2px; }

            .ic-table { background: #fff; border: 1px solid #d9dee3; border-radius: 10px; overflow: hidden; }
            .ic-grid-header, .ic-grid-row {
                display: grid;
                grid-template-columns: var(--ic-grid-cols, 92px 110px 88px minmax(90px, 1fr) minmax(90px, 1fr) minmax(90px, 1fr) minmax(100px, 1.1fr) 72px 72px 64px minmax(90px, .9fr) 88px 56px 110px);
                gap: 6px; align-items: center; padding: 8px 12px;
            }
            .ic-col-menu {
                position: absolute; z-index: 40; top: calc(100% + 6px); right: 0;
                background: #fff; border: 1px solid #d9dee3; border-radius: 10px;
                box-shadow: 0 8px 24px rgba(31, 39, 46, .12); min-width: 220px; padding: 8px;
            }
            .ic-col-menu-title { font-size: 10px; font-weight: 600; color: #5b6770; text-transform: uppercase; margin: 0 0 6px 4px; }
            .ic-col-item { display: flex; align-items: center; gap: 8px; padding: 5px 6px; border-radius: 6px; cursor: pointer; }
            .ic-col-item:hover { background: #f3f4f6; }
            .ic-col-item input { margin: 0; }
            .ic-col-item.disabled { opacity: .55; cursor: not-allowed; }
            .ic-col-actions { display: flex; gap: 6px; margin-top: 8px; padding-top: 8px; border-top: 1px solid #edf0f3; }
            .ic-col-wrap { position: relative; }
            .ic-grid-header { background: #eef1f4; font-size: 10px; font-weight: 600; color: #3d4b59; text-transform: uppercase; }
            .ic-grid-row { border-bottom: 1px solid #edf0f3; font-size: 12px; }
            .ic-grid-row > div { min-width: 0; overflow-wrap: anywhere; }
            .ic-num { text-align: center; }
            .ic-sub { font-size: 9px; color: #888; font-weight: 400; }
            .ic-pill { display: inline-block; padding: 2px 7px; border-radius: 999px; font-size: 10px; font-weight: 600; }
            .ic-prog { display: flex; align-items: center; gap: 5px; }
            .ic-prog .ic-bar { flex: 1; }
            .ic-actions { display: flex; gap: 4px; justify-content: center; flex-wrap: wrap; }
            .ic-empty { padding: 24px; text-align: center; color: #888; }

            .ic-wrapper, .ic-wrapper div, .ic-wrapper span, .ic-wrapper a, .ic-wrapper strong { font-size: 11px !important; line-height: 1.3 !important; }
            .ic-wrapper .ic-eyebrow { font-size: 9.5px !important; }
            .ic-wrapper .ic-title { font-size: 16px !important; line-height: 1.2 !important; }
            .ic-wrapper .ic-live, .ic-wrapper .ic-live * { font-size: 11px !important; }
            .ic-wrapper .ic-btn, .ic-wrapper .ic-filter-grid label, .ic-wrapper .ic-filter-grid .form-control { font-size: 11px !important; }
            .ic-wrapper .ic-btn-sm { font-size: 10.5px !important; min-width: 26px; }
            .ic-wrapper .ic-kpi-label { font-size: 10px !important; }
            .ic-wrapper .ic-kpi-val { font-size: 17px !important; line-height: 1.15 !important; }
            .ic-wrapper .ic-kpi-sub { font-size: 9.5px !important; }
            .ic-wrapper .ic-grid-header, .ic-wrapper .ic-grid-header div { font-size: 9.5px !important; }
            .ic-wrapper .ic-grid-row, .ic-wrapper .ic-grid-row div, .ic-wrapper .ic-grid-row a, .ic-wrapper .ic-grid-row span { font-size: 11px !important; }
            .ic-wrapper .ic-grid-row .ic-sub { font-size: 9px !important; }
            .ic-wrapper .ic-grid-row .ic-pill { font-size: 9px !important; white-space: nowrap; }
            .ic-wrapper .ic-grid-row .ic-prog span { font-size: 9.5px !important; }
            .ic-wrapper .ic-empty { font-size: 12px !important; }

            @media (max-width: 1279px) {
                .ic-grid-header { display: none; }
                #ic-rows-container { padding: 4px 0; }
                .ic-grid-row { grid-template-columns: repeat(3, minmax(0, 1fr)) !important; gap: 8px 10px; margin: 8px; padding: 10px; border: 1px solid #e3e7eb; border-radius: 8px; }
                .ic-grid-row > div[data-l]::before { content: attr(data-l); display: block; font-size: 9px; text-transform: uppercase; color: #8a95a0; margin-bottom: 1px; letter-spacing: .02em; }
                .ic-grid-row > .full { grid-column: 1 / -1; }
                .ic-num { text-align: left; }
                .ic-actions { justify-content: flex-start; }
            }
            @media (max-width: 640px) {
                .ic-wrapper { padding: 8px; }
                .ic-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
                .ic-filter-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
                .ic-grid-row { grid-template-columns: repeat(2, minmax(0, 1fr)) !important; }
                .ic-live-sub { display: none; }
                .ic-head-actions { width: 100%; }
                .ic-head-actions .ic-btn { flex: 1; }
                .ic-tabs { width: 100%; }
            }

            .ic-dlg-summary { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
            .ic-dlg-stat { flex: 1; min-width: 100px; border: 1px solid #d9dee3; border-radius: 8px; padding: 8px 10px; background: #fff; }
            .ic-dlg-stat .lbl { font-size: 11px; color: #5b6770; }
            .ic-dlg-stat .val { font-size: 18px; font-weight: 700; }
            .ic-dlg-toolbar { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 10px; }
            .ic-dlg-table-wrap { max-height: 420px; overflow: auto; border: 1px solid #d9dee3; border-radius: 8px; }
            .ic-dlg-table { width: 100%; margin: 0; font-size: 12px; }
            .ic-dlg-table th { background: #eef1f4; font-size: 10px; text-transform: uppercase; color: #3d4b59; white-space: nowrap; position: sticky; top: 0; }
            .ic-dlg-table td { vertical-align: middle !important; }
            .ic-tag { display: inline-block; padding: 1px 8px; border-radius: 999px; font-size: 10px; font-weight: 600; }
            .ic-tag-expected { background: #fff3d6; color: #7a4b00; }
            .ic-tag-received { background: #e4f5e9; color: #14653a; }
            .ic-tag-removed { background: #e9eef3; color: #5b6770; }
            .ic-tag-other { background: #fde7ef; color: #8f1d49; }
            .ic-issue { color: #8f1d49; font-size: 11px; }
        </style>
    `);

	let $body = $(`<div class="ic-wrapper"></div>`).appendTo(page.main);

	function getCurrentMonthDates() {
		if (frappe.datetime && frappe.datetime.month_start && frappe.datetime.month_end) {
			return { start: frappe.datetime.month_start(), end: frappe.datetime.month_end() };
		}
		let now = new Date();
		let y = now.getFullYear(),
			m = now.getMonth();
		let s = new Date(y, m, 1),
			e = new Date(y, m + 1, 0);
		let pad = (n) => String(n).padStart(2, "0");
		return {
			start: `${s.getFullYear()}-${pad(s.getMonth() + 1)}-${pad(s.getDate())}`,
			end: `${e.getFullYear()}-${pad(e.getMonth() + 1)}-${pad(e.getDate())}`,
		};
	}

	function initLayout() {
		let dates = getCurrentMonthDates();

		$body.html(`
            <div class="ic-head">
                <div>
                    <div class="ic-eyebrow">Yard Receive Report</div>
                    <h2 class="ic-title">Inbound Controller</h2>
                </div>
                <div class="ic-head-actions">
                    <div class="ic-live">
                        <span class="ic-dot-live"></span>
                        <strong id="ic-live-status-text" style="color:#14653a">LIVE</strong>
                        <span id="ic-live-sub-text" class="ic-live-sub" style="color:#5b6770">Auto-sync</span>
                    </div>
                    <button class="ic-btn" id="ic-btn-toggle-live">Pause Live</button>
                    <div class="ic-col-wrap">
                        <button class="ic-btn" id="ic-btn-columns" title="Show or hide table columns">Columns</button>
                        <div id="ic-col-menu" class="ic-col-menu" style="display:none;"></div>
                    </div>
                    <button class="ic-btn ic-btn-primary" id="ic-btn-export-xlsx">Export Excel</button>
                </div>
            </div>

            <div id="ic-kpis-container" class="ic-kpis"></div>

            <div class="ic-filters">
                <div class="ic-filter-grid">
                    <div><label>Start Date (ETA)</label><input type="date" id="ic-f-start" value="${dates.start}" class="form-control"></div>
                    <div><label>End Date (ETA)</label><input type="date" id="ic-f-end" value="${dates.end}" class="form-control"></div>
                    <div class="ic-filter-field"><label>Project</label><div id="ic-f-project-wrapper"></div></div>
                    <div class="ic-filter-field"><label>Shipping Line</label><div id="ic-f-line-wrapper"></div></div>
                    <div class="ic-filter-field"><label>Vessel</label><div id="ic-f-vessel-wrapper"></div></div>
                    <div><label>Search</label><input type="text" id="ic-f-search" placeholder="Inbound / voyage / vessel / container" class="form-control"></div>
                </div>
                <div class="ic-filter-bottom">
                    <div class="ic-quick-filters">
                        <button class="ic-btn" id="ic-btn-reset">Reset to Current Month</button>
                        <button class="ic-btn ic-btn-active" id="ic-btn-hide-completed" title="Hide completed inbound entries">Hide Completed</button>
                    </div>
                    <div id="ic-tab-group" class="ic-tabs"></div>
                </div>
            </div>

            <div class="ic-table">
                <div class="ic-grid-header" id="ic-grid-header"></div>
                <div id="ic-rows-container"><div class="ic-empty">Loading inbound entries...</div></div>
            </div>
        `);

		projControl = frappe.ui.form.make_control({
			parent: $("#ic-f-project-wrapper"),
			df: {
				fieldtype: "Link",
				options: "Project",
				fieldname: "project",
				placeholder: __("All Projects"),
				change: function () {
					if (isInitialized) fetchData();
				},
			},
			render_input: true,
		});

		lineControl = frappe.ui.form.make_control({
			parent: $("#ic-f-line-wrapper"),
			df: {
				fieldtype: "Link",
				options: "Project Shipping Line",
				fieldname: "line",
				placeholder: __("All Lines"),
				change: function () {
					if (isInitialized) fetchData();
				},
			},
			render_input: true,
		});

		vesselControl = frappe.ui.form.make_control({
			parent: $("#ic-f-vessel-wrapper"),
			df: {
				fieldtype: "Link",
				options: "Project Vessel",
				fieldname: "vessel",
				placeholder: __("All Vessels"),
				change: function () {
					if (isInitialized) fetchData();
				},
			},
			render_input: true,
		});

		$("#ic-f-start, #ic-f-end").on("change", fetchData);
		$("#ic-f-search").on("input", function () {
			clearTimeout(debounceTimer);
			debounceTimer = setTimeout(fetchData, 350);
		});
		$("#ic-f-search").on("keypress", function (e) {
			if (e.which === 13) {
				clearTimeout(debounceTimer);
				fetchData();
			}
		});

		$("#ic-btn-reset").on("click", function () {
			let d = getCurrentMonthDates();
			$("#ic-f-start").val(d.start);
			$("#ic-f-end").val(d.end);
			$("#ic-f-search").val("");
			if (projControl) projControl.set_value("");
			if (lineControl) lineControl.set_value("");
			if (vesselControl) vesselControl.set_value("");
			hideCompleted = true;
			currentFilter = "all";
			updateHideCompletedUI();
			fetchData();
		});

		$("#ic-btn-hide-completed").on("click", function () {
			hideCompleted = !hideCompleted;
			updateHideCompletedUI();
			if (cachedData) renderView(cachedData);
		});

		$("#ic-btn-toggle-live").on("click", function () {
			isLive = !isLive;
			updateLiveStatusUI();
		});

		$("#ic-btn-columns").on("click", function (e) {
			e.stopPropagation();
			const $menu = $("#ic-col-menu");
			if ($menu.is(":visible")) {
				$menu.hide();
				return;
			}
			renderColumnMenu();
			$menu.show();
		});

		$(document)
			.off("click.icCols")
			.on("click.icCols", function (e) {
				if (!$(e.target).closest(".ic-col-wrap").length) {
					$("#ic-col-menu").hide();
				}
			});

		$("#ic-btn-export-xlsx").on("click", exportToExcel);

		$body.on("click", ".ic-tab-btn", function () {
			currentFilter = $(this).data("tab");
			if (cachedData) renderView(cachedData);
		});

		$body.on("click", ".ic-kpi-goto", function () {
			const tab = $(this).data("tab");
			if (!tab) return;
			currentFilter = tab;
			if (cachedData) renderView(cachedData);
		});

		$body.on("click", ".ic-btn-containers", function () {
			openContainersDialog($(this).data("inbound"));
		});

		$body.on("click", ".ic-btn-create-release", function () {
			createReleaseOrderFromInbound($(this).data("inbound"));
		});

		updateHideCompletedUI();
		isInitialized = true;
	}

	function updateHideCompletedUI() {
		const $btn = $("#ic-btn-hide-completed");
		$btn.toggleClass("ic-btn-active", hideCompleted);
		$btn.text(hideCompleted ? "Hide Completed" : "Show Completed");
	}

	function updateLiveStatusUI() {
		$("#ic-btn-toggle-live").text(isLive ? "Pause Live" : "Resume Live");
		$("#ic-live-status-text")
			.text(isLive ? "LIVE" : "PAUSED")
			.css("color", isLive ? "#14653a" : "#8f1d49");
		$("#ic-live-sub-text").text(isLive ? "Auto-sync" : "Paused");
		$(".ic-dot-live").css("background", isLive ? "#16a34a" : "#8f1d49");
	}

	function fetchData() {
		let id = ++reqId;
		frappe.call({
			method: "fleeto.fleeto.page.inbound_controller.inbound_controller.get_inbound_report_data",
			args: {
				from_date: $("#ic-f-start").val(),
				to_date: $("#ic-f-end").val(),
				project: projControl ? projControl.get_value() : "",
				line: lineControl ? lineControl.get_value() : "",
				vessel: vesselControl ? vesselControl.get_value() : "",
				search_term: $("#ic-f-search").val(),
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

	function progressBar(p, color) {
		return `<div class="ic-bar"><div style="background:${color || "#1f6fd1"}; width:${
			p || 0
		}%"></div></div>`;
	}

	function kpiCard(label, value, color, extra) {
		return `<div class="ic-kpi-card">
            <span class="ic-kpi-label" title="${esc(label)}">${esc(label)}</span>
            <span class="ic-mono ic-kpi-val" ${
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
			const cls = c.required ? "ic-col-item disabled" : "ic-col-item";
			return `<label class="${cls}">
				<input type="checkbox" data-col="${esc(c.key)}" ${checked} ${disabled}>
				<span>${esc(c.label)}${c.required ? " *" : ""}</span>
			</label>`;
		}).join("");
		$("#ic-col-menu").html(`
			<div class="ic-col-menu-title">${__("Columns")}</div>
			${items}
			<div class="ic-col-actions">
				<button type="button" class="ic-btn ic-btn-sm" id="ic-col-reset">${__("Reset")}</button>
				<button type="button" class="ic-btn ic-btn-sm ic-btn-primary" id="ic-col-apply">${__(
					"Apply"
				)}</button>
			</div>
		`);
		$("#ic-col-reset")
			.off("click")
			.on("click", function () {
				saveVisibleColumns(
					COLUMN_DEFS.filter((c) => c.default || c.required).map((c) => c.key)
				);
				$("#ic-col-menu").hide();
				if (cachedData) renderView(cachedData);
			});
		$("#ic-col-apply")
			.off("click")
			.on("click", function () {
				const keys = [];
				$("#ic-col-menu input[data-col]").each(function () {
					if (this.checked) keys.push($(this).data("col"));
				});
				COLUMN_DEFS.forEach((c) => {
					if (c.required && !keys.includes(c.key)) keys.push(c.key);
				});
				saveVisibleColumns(keys);
				$("#ic-col-menu").hide();
				if (cachedData) renderView(cachedData);
			});
	}

	function renderGridHeader() {
		const cols = getActiveColumns();
		$("#ic-grid-header").html(
			cols
				.map((c) => {
					const cls = c.num ? ' class="ic-num"' : "";
					const style = c.key === "actions" ? ' style="text-align:center"' : "";
					return `<div${cls}${style}>${esc(c.label)}</div>`;
				})
				.join("")
		);
	}

	function renderRowCells(r) {
		const cells = {
			status: () => `<div class="full">
                    <span class="ic-pill" style="background:${esc(r.pill_bg)}; color:${esc(
				r.pill_fg
			)}">${esc(r.status_label)}</span>
                    ${
						cint(r.overdue) && r.kind !== "done" && r.status_label !== "OVERDUE"
							? `<span class="ic-pill" style="background:#fde7ef;color:#8f1d49;margin-left:4px;">OVERDUE</span>`
							: ""
					}
                </div>`,
			name: () => `<div data-l="Inbound #">
                    <div class="ic-mono" style="font-weight:600;">
                        <a href="/app/inbound-entry/${encodeURIComponent(
							r.name
						)}" target="_blank" style="color:#1f6fd1; text-decoration:none;">${esc(
				r.name
			)}</a>
                    </div>
                    <div class="ic-sub">${cint(r.docstatus) === 1 ? "Submitted" : "Draft"}</div>
                </div>`,
			eta: () => `<div data-l="ETA">
                    <div style="color:#5b6770;">${esc(r.eta_fmt || r.eta || "-")}</div>
                    <div class="ic-sub" style="color:${esc(
						r.days_color || "#5b6770"
					)}; font-weight:600;">${esc(r.days_label || "")}</div>
                </div>`,
			project: () => `<div data-l="Project">
                    ${
						r.project
							? `<a href="/app/project/${encodeURIComponent(
									r.project
							  )}" target="_blank" style="color:#1f6fd1; text-decoration:none; font-weight:600;">${esc(
									r.project_name || r.project
							  )}</a>`
							: "-"
					}
                    ${
						r.project && r.project_name && r.project_name !== r.project
							? `<div class="ic-sub">${esc(r.project)}</div>`
							: ""
					}
                </div>`,
			line: () => `<div data-l="Line" style="font-weight:500;">
                    ${
						r.line
							? `<a href="/app/customer/${encodeURIComponent(
									r.line
							  )}" target="_blank" style="color:inherit; text-decoration:none;">${esc(
									r.line
							  )}</a>`
							: "-"
					}
                </div>`,
			agent: () => `<div data-l="Agent Name" style="font-weight:500;">
                    ${
						r.agent
							? `<a href="/app/customer/${encodeURIComponent(
									r.agent
							  )}" target="_blank" style="color:inherit; text-decoration:none;">${esc(
									r.agent_name || r.agent
							  )}</a>`
							: "-"
					}
                    ${
						r.agent && r.agent_name && r.agent_name !== r.agent
							? `<div class="ic-sub">${esc(r.agent)}</div>`
							: ""
					}
                </div>`,
			vessel: () => `<div data-l="Vessel / Voyage">
                    <div>${esc(r.vessel || "-")}</div>
                    ${r.voyage ? `<div class="ic-sub">${esc(r.voyage)}</div>` : ""}
                </div>`,
			expected: () =>
				`<div data-l="Expected" class="ic-mono ic-num">${r.expected || 0}</div>`,
			requested: () =>
				`<div data-l="Requested" class="ic-mono ic-num">${r.requested || 0}</div>`,
			received: () =>
				`<div data-l="Received" class="ic-mono ic-num" style="color:#14653a; font-weight:600;">${
					r.received || 0
				}</div>`,
			remaining: () =>
				`<div data-l="Remaining" class="ic-mono ic-num">${r.remaining || 0}</div>`,
			removed: () => `<div data-l="Removed" class="ic-mono ic-num">${r.removed || 0}</div>`,
			progress: () => `<div class="full ic-prog" data-l="Progress">
                    <div class="ic-bar"><div style="background:${esc(
						r.bar_color || "#1f6fd1"
					)}; width:${r.pct || 0}%"></div></div>
                    <span style="font-size:10px; color:#5b6770">${r.received || 0}/${
				r.total_active || 0
			} · ${r.pct || 0}%</span>
                </div>`,
			repairs: () => `<div data-l="Work Orders">
                    ${
						cint(r.repair_total)
							? `<div class="ic-mono" style="font-weight:600;${
									cint(r.repair_pending) ? "color:#7a4b00;" : "color:#14653a;"
							  }">${r.repair_total}</div>
                        <div class="ic-sub">${r.repair_pending || 0} pending · ${
									r.repair_done || 0
							  } done</div>`
							: `<span style="color:#9aa5af;">-</span>`
					}
                </div>`,
			issues: () =>
				`<div data-l="Issues" class="ic-mono ic-num" style="${
					cint(r.issues_count) ? "color:#8f1d49;font-weight:600;" : ""
				}">${r.issues_count || 0}</div>`,
			actions: () => `<div class="full ic-actions">
                    <a href="/app/inbound-entry/${encodeURIComponent(
						r.name
					)}" target="_blank" class="ic-btn ic-btn-sm">Open</a>
                    <button class="ic-btn ic-btn-sm ic-btn-containers" data-inbound="${esc(
						r.name
					)}">Containers</button>
                    ${
						cint(r.received)
							? `<button class="ic-btn ic-btn-sm ic-btn-outline ic-btn-create-release" data-inbound="${esc(
									r.name
							  )}" title="${esc(
									__("Create Release Order from received containers")
							  )}">${__("Release")}</button>`
							: ""
					}
                </div>`,
		};
		return getActiveColumns()
			.map((c) => (cells[c.key] ? cells[c.key]() : ""))
			.join("");
	}

	function filterRows(allRows) {
		let rows = allRows || [];
		if (hideCompleted && currentFilter !== "done") {
			rows = rows.filter((r) => r.kind !== "done");
		}
		if (currentFilter === "all") return rows;
		if (currentFilter === "overdue") return rows.filter((r) => cint(r.overdue));
		if (currentFilter === "issues") return rows.filter((r) => cint(r.issues_count) > 0);
		return rows.filter((r) => r.kind === currentFilter);
	}

	function renderView(data) {
		let k = data.kpis || {};
		let allRows = data.rows || [];
		let rows = filterRows(allRows);

		let cnt = (kind) => allRows.filter((r) => r.kind === kind).length;
		let overdueN = allRows.filter((r) => cint(r.overdue)).length;
		let issuesN = allRows.filter((r) => cint(r.issues_count) > 0).length;
		let allVisibleN = hideCompleted
			? allRows.filter((r) => r.kind !== "done").length
			: allRows.length;

		$("#ic-kpis-container").html(
			kpiCard(
				"Total Entries",
				k.total || 0,
				"",
				`<span class="ic-kpi-sub">${k.done_count || 0} completed</span>`
			) +
				kpiCard(
					"Expected",
					k.expected || 0,
					"",
					`<span class="ic-kpi-sub">still to receive</span>`
				) +
				kpiCard("Received", k.received || 0, "#14653a") +
				kpiCard("Remaining", k.remaining || 0, "#8f1d49") +
				kpiCard("% Received", `${k.pct || 0}%`, "", progressBar(k.pct)) +
				`<div class="ic-kpi-card ic-kpi-click ic-kpi-goto" data-tab="overdue" title="Show overdue">
                    <span class="ic-kpi-label">Overdue</span>
                    <span class="ic-mono ic-kpi-val" ${k.overdue ? 'style="color:#8f1d49"' : ""}>${
					k.overdue || 0
				}</span>
                </div>` +
				`<div class="ic-kpi-card ic-kpi-click ic-kpi-goto" data-tab="issues" title="Show entries with issues">
                    <span class="ic-kpi-label">With Issues</span>
                    <span class="ic-mono ic-kpi-val" ${
						k.with_issues ? 'style="color:#8f1d49"' : ""
					}>${k.with_issues || 0}</span>
                </div>` +
				kpiCard(
					"Work Orders",
					k.repair_total || 0,
					cint(k.repair_pending) ? "#7a4b00" : "",
					`<span class="ic-kpi-sub">${k.repair_pending || 0} pending · ${
						k.repair_done || 0
					} done</span>`
				)
		);

		const tab = (key, label, n) =>
			`<button class="ic-btn ic-tab-btn ${
				currentFilter === key ? "ic-btn-primary" : ""
			}" data-tab="${key}">${label} (${n})</button>`;
		$("#ic-tab-group").html(
			tab("all", "All", allVisibleN) +
				tab("not", "Not Started", cnt("not")) +
				tab("prog", "In Progress", cnt("prog")) +
				tab("done", "Completed", cnt("done")) +
				tab("overdue", "Overdue", overdueN) +
				tab("issues", "Issues", issuesN)
		);

		renderGridHeader();

		if (!rows.length) {
			$("#ic-rows-container").html(
				`<div class="ic-empty">No inbound entries match the filter criteria.</div>`
			);
			applyGridTemplate();
			return;
		}

		$("#ic-rows-container").html(
			rows.map((r) => `<div class="ic-grid-row">${renderRowCells(r)}</div>`).join("")
		);
		applyGridTemplate();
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
			from_date: $("#ic-f-start").val(),
			to_date: $("#ic-f-end").val(),
			project: projControl ? projControl.get_value() : "",
			line: lineControl ? lineControl.get_value() : "",
			vessel: vesselControl ? vesselControl.get_value() : "",
			search_term: $("#ic-f-search").val(),
			kind: currentFilter,
			hide_completed: hideCompleted ? 1 : 0,
		};
		const url = frappe.urllib.get_full_url(
			"/api/method/fleeto.fleeto.page.inbound_controller.inbound_controller.export_inbound_excel?" +
				$.param(args)
		);
		window.open(url);
	}

	function statusTag(status) {
		const s = (status || "Expected").trim();
		let cls = "ic-tag-other";
		if (s === "Expected") cls = "ic-tag-expected";
		else if (s === "Received") cls = "ic-tag-received";
		else if (s === "Removed") cls = "ic-tag-removed";
		return `<span class="ic-tag ${cls}">${esc(s)}</span>`;
	}

	function openContainersDialog(inbound_entry) {
		containersInbound = inbound_entry;
		frappe.call({
			method: "fleeto.fleeto.page.inbound_controller.inbound_controller.get_inbound_entry_containers",
			args: { inbound_entry },
			freeze: true,
			callback(r) {
				if (!r.message) return;
				const d = r.message;
				if (containersDialog) {
					containersDialog.hide();
				}
				containersDialog = new frappe.ui.Dialog({
					title: __("Containers") + " · " + esc(d.name),
					size: "extra-large",
					fields: [{ fieldtype: "HTML", fieldname: "body" }],
				});
				renderContainersBody(d);
				containersDialog.show();
			},
		});
	}

	function refreshContainersDialog() {
		if (!containersInbound) return;
		frappe.call({
			method: "fleeto.fleeto.page.inbound_controller.inbound_controller.get_inbound_entry_containers",
			args: { inbound_entry: containersInbound },
			callback(r) {
				if (!r.message || !containersDialog) return;
				renderContainersBody(r.message);
			},
		});
		fetchData();
	}

	function renderContainersBody(d) {
		if (!containersDialog) return;
		const notCancelled = cint(d.docstatus) !== 2;
		const etaOk = cint(d.eta_ok);
		const addRestoreOk = notCancelled && etaOk;
		const removeOk = notCancelled;
		const createOk = cint(d.docstatus) === 1 && etaOk;
		const repairStatusTag = (c) => {
			if (!c.repair_name) {
				return `<span style="color:#9aa5af;">-</span>`;
			}
			const done = cint(c.repair_done);
			const bg = done ? "#e4f5e9" : "#fff3d6";
			const fg = done ? "#14653a" : "#7a4b00";
			return `<a href="/app/container-repair/${encodeURIComponent(
				c.repair_name
			)}" target="_blank" class="ic-tag" style="background:${bg};color:${fg};text-decoration:none;">${esc(
				c.repair_status || "Open"
			)}</a>
			<div class="ic-sub"><a href="/app/container-repair/${encodeURIComponent(
				c.repair_name
			)}" target="_blank" style="color:#1f6fd1;text-decoration:none;">${esc(
				c.repair_name
			)}</a></div>`;
		};

		const rows = (d.containers || [])
			.map((c) => {
				return `<tr>
					<td class="ic-mono">${esc(c.container_number)}</td>
					<td>${esc(c.size || "-")}</td>
					<td>${esc(c.type || "-")}</td>
					<td>${statusTag(c.status)}</td>
					<td>${repairStatusTag(c)}</td>
					<td class="ic-issue">${esc(c.issue_text || "")}</td>
				</tr>`;
			})
			.join("");

		const html = `
			<div style="margin-bottom:8px;color:#5b6770;font-size:12px;">
				${d.line ? `<b>${esc(d.line)}</b> · ` : ""}${esc(d.vessel || "-")}${
			d.voyage ? " · " + esc(d.voyage) : ""
		}
				· ETA ${esc(d.eta || "-")}
				${
					d.days_label
						? ` · <span style="color:${esc(
								d.days_color || "#5b6770"
						  )};font-weight:600;">${esc(d.days_label)}</span>`
						: ""
				}
				· ${cint(d.docstatus) === 1 ? "Submitted" : "Draft"}
			</div>
			<div class="ic-dlg-summary">
				<div class="ic-dlg-stat"><div class="lbl">${__(
					"Requested"
				)}</div><div class="val">${d.requested || 0}</div></div>
				<div class="ic-dlg-stat"><div class="lbl">${__(
					"Received"
				)}</div><div class="val" style="color:#14653a">${d.received || 0}</div></div>
				<div class="ic-dlg-stat"><div class="lbl">${__(
					"Remaining"
				)}</div><div class="val" style="color:#8f1d49">${d.remaining || 0}</div></div>
				<div class="ic-dlg-stat"><div class="lbl">${__("Removed")}</div><div class="val">${
			d.removed || 0
		}</div></div>
				<div class="ic-dlg-stat"><div class="lbl">${__("Issues")}</div><div class="val" style="${
			cint(d.issues_count) ? "color:#8f1d49" : ""
		}">${d.issues_count || 0}</div></div>
				<div class="ic-dlg-stat">
					<div class="lbl">${__("Work Orders")}</div>
					<div class="val" style="${
						cint(d.repair_pending)
							? "color:#7a4b00"
							: cint(d.repair_total)
							? "color:#14653a"
							: ""
					}">${d.repair_total || 0}</div>
					<div class="lbl" style="margin-top:2px;">${d.repair_pending || 0} pending · ${
			d.repair_done || 0
		} done</div>
				</div>
			</div>
			${
				!cint(d.eta_ok)
					? `<div class="alert alert-warning" style="font-size:12px;">${__(
							"E.T.A. is in the past. Update E.T.A. before add / restore / Create IN EIR."
					  )}</div>`
					: ""
			}
			<div class="ic-dlg-toolbar">
				<button type="button" class="ic-btn ic-btn-primary ic-act-add" ${
					addRestoreOk ? "" : "disabled"
				}>${__("Add Container")}</button>
				<button type="button" class="ic-btn ic-btn-danger ic-act-remove" ${
					removeOk ? "" : "disabled"
				}>${__("Remove")}</button>
				<button type="button" class="ic-btn ic-act-restore" ${addRestoreOk ? "" : "disabled"}>${__(
			"Restore"
		)}</button>
				<button type="button" class="ic-btn ic-btn-outline ic-act-create-eir" ${
					createOk ? "" : "disabled"
				}>${__("Create IN EIR")}</button>
				<button type="button" class="ic-btn ic-btn-outline ic-act-create-release" ${
					cint(d.received) ? "" : "disabled"
				} title="${esc(__("Create Release Order from received containers"))}">${__(
			"Create Release Order"
		)}</button>
				<a class="ic-btn" href="/app/inbound-entry/${encodeURIComponent(d.name)}" target="_blank">${__(
			"Open Form"
		)}</a>
			</div>
			<div class="ic-dlg-table-wrap">
				<table class="table table-bordered table-sm ic-dlg-table">
					<thead><tr>
						<th>${__("Container")}</th>
						<th>${__("Item Code")}</th>
						<th>${__("Type")}</th>
						<th>${__("Status")}</th>
						<th>${__("Work Order")}</th>
						<th>${__("Issues")}</th>
					</tr></thead>
					<tbody>${rows || `<tr><td colspan="6" class="text-muted">${__("No containers")}</td></tr>`}</tbody>
				</table>
			</div>
		`;
		containersDialog.fields_dict.body.$wrapper.html(html);
		const $w = containersDialog.fields_dict.body.$wrapper;
		$w.find(".ic-act-add").on("click", () => openAddContainersDialog(d.name));
		$w.find(".ic-act-remove").on("click", () => openRemoveContainersDialog(d.name));
		$w.find(".ic-act-restore").on("click", () => openRestoreContainersDialog(d.name));
		$w.find(".ic-act-create-eir").on("click", () => openCreateInEirDialog(d.name));
		$w.find(".ic-act-create-release").on("click", () => createReleaseOrderFromInbound(d.name));
	}

	function createReleaseOrderFromInbound(inbound_entry) {
		inbound_entry = (inbound_entry || "").trim();
		if (!inbound_entry) return;
		frappe.call({
			method: "fleeto.fleeto.page.inbound_controller.inbound_controller.create_release_order_from_inbound",
			args: { inbound_entry },
			freeze: true,
			freeze_message: __("Creating Release Order..."),
			callback(r) {
				if (!r.message || !r.message.name) return;
				frappe.show_alert({
					message: __("Release Order {0} created with {1} booked", [
						r.message.name,
						r.message.booked || 0,
					]),
					indicator: "green",
				});
				frappe.set_route("Form", "Release Order", r.message.name);
			},
		});
	}

	function openAddContainersDialog(inbound_entry) {
		const dialog = new frappe.ui.Dialog({
			title: __("Add Containers"),
			fields: [
				{
					fieldname: "rows",
					fieldtype: "Table",
					label: __("Containers"),
					reqd: 1,
					cannot_get_next_row: false,
					in_place_edit: true,
					data: [{ container_number: "", size: "", type: "" }],
					fields: [
						{
							fieldname: "container_number",
							label: __("Container Number"),
							fieldtype: "Data",
							in_list_view: 1,
							reqd: 1,
							columns: 3,
						},
						{
							fieldname: "size",
							label: __("Item Code"),
							fieldtype: "Select",
							options: CONTAINER_SIZES.join("\n"),
							in_list_view: 1,
							columns: 2,
						},
						{
							fieldname: "type",
							label: __("Type"),
							fieldtype: "Link",
							options: "Container Type",
							in_list_view: 1,
							reqd: 1,
							columns: 2,
						},
					],
				},
			],
			primary_action_label: __("Add"),
			primary_action(values) {
				const rows = (values.rows || [])
					.map((row) => ({
						container_number: (row.container_number || "").trim(),
						size: (row.size || "").trim(),
						type: (row.type || "").trim(),
					}))
					.filter((row) => row.container_number);
				if (!rows.length) {
					frappe.msgprint(__("Add at least one container."));
					return;
				}
				const missing_type = rows.filter((row) => !row.type);
				if (missing_type.length) {
					frappe.msgprint(__("Select Type for every container."));
					return;
				}
				dialog.hide();
				frappe.call({
					method: "fleeto.fleeto.doctype.inbound_entry.inbound_entry.add_inbound_containers",
					args: { inbound_entry, containers: rows },
					freeze: true,
					freeze_message: __("Adding containers..."),
					callback(r) {
						const data = r.message || {};
						const parts = [];
						if (data.added && data.added.length) {
							parts.push(__("Added {0}", [data.added.length]));
						}
						if (data.restored && data.restored.length) {
							parts.push(__("Restored {0}", [data.restored.length]));
						}
						frappe.show_alert({
							message: parts.join(" · ") || __("Updated"),
							indicator: "green",
						});
						refreshContainersDialog();
					},
				});
			},
		});
		dialog.show();
	}

	function openRemoveContainersDialog(inbound_entry) {
		frappe.call({
			method: "fleeto.fleeto.doctype.inbound_entry.inbound_entry.get_inbound_container_actions",
			args: { inbound_entry },
			freeze: true,
			callback(r) {
				const removable = (r.message || {}).removable || [];
				if (!removable.length) {
					frappe.msgprint(__("No Expected containers available to remove."));
					return;
				}
				const fields = [
					{ fieldname: "reason", label: __("Reason"), fieldtype: "Small Text" },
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
							if (cint(values[`c_${idx}`])) selected.push(row.container_number);
						});
						if (!selected.length) {
							frappe.msgprint(__("Select at least one container."));
							return;
						}
						dialog.hide();
						frappe.call({
							method: "fleeto.fleeto.doctype.inbound_entry.inbound_entry.remove_inbound_containers",
							args: {
								inbound_entry,
								containers: selected,
								reason: values.reason || "",
							},
							freeze: true,
							callback() {
								frappe.show_alert({
									message: __("Removed {0} container(s)", [selected.length]),
									indicator: "orange",
								});
								refreshContainersDialog();
							},
						});
					},
				});
				dialog.show();
			},
		});
	}

	function openRestoreContainersDialog(inbound_entry) {
		frappe.call({
			method: "fleeto.fleeto.doctype.inbound_entry.inbound_entry.get_inbound_container_actions",
			args: { inbound_entry },
			freeze: true,
			callback(r) {
				const restorable = (r.message || {}).restorable || [];
				if (!restorable.length) {
					frappe.msgprint(__("No removed containers to restore."));
					return;
				}
				const fields = [];
				restorable.forEach((row, idx) => {
					const meta = [];
					if (row.size) meta.push(row.size);
					if (row.removed_on) meta.push(frappe.datetime.str_to_user(row.removed_on));
					if (row.removal_reason) meta.push(row.removal_reason);
					fields.push({
						fieldname: `c_${idx}`,
						label: `${row.container_number}${
							meta.length ? ` · ${meta.join(" · ")}` : ""
						}`,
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
							if (cint(values[`c_${idx}`])) selected.push(row.container_number);
						});
						if (!selected.length) {
							frappe.msgprint(__("Select at least one container."));
							return;
						}
						dialog.hide();
						frappe.call({
							method: "fleeto.fleeto.doctype.inbound_entry.inbound_entry.restore_inbound_containers",
							args: { inbound_entry, containers: selected },
							freeze: true,
							callback() {
								frappe.show_alert({
									message: __("Restored {0} container(s)", [selected.length]),
									indicator: "green",
								});
								refreshContainersDialog();
							},
						});
					},
				});
				dialog.show();
			},
		});
	}

	function toggleDamageFields(dialog) {
		const condition = ((dialog.get_value && dialog.get_value("condition")) || "Sound").trim();
		const damaged = condition === "Damaged";
		if (dialog.fields_dict.damage_details) {
			dialog.set_df_property("damage_details", "hidden", damaged ? 0 : 1);
		}
		if (
			!damaged &&
			dialog.fields_dict.damage_details &&
			dialog.fields_dict.damage_details.grid
		) {
			dialog.fields_dict.damage_details.df.data = [];
			dialog.fields_dict.damage_details.grid.refresh();
		}
	}

	function openCreateInEirDialog(inbound_entry) {
		frappe.call({
			method: "fleeto.fleeto.doctype.inbound_entry.inbound_entry.get_selectable_containers",
			args: { inbound_entry },
			freeze: true,
			callback(r) {
				const result = r.message || {};
				const rows = result.containers || [];
				if (!rows.length) {
					frappe.msgprint(
						__(
							"No Expected containers left to create IN EIR for on this Inbound Entry."
						)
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

				const location_options = "\n" + INBOUND_DAMAGE_LOCATIONS.join("\n");
				const type_options = "\n" + INBOUND_DAMAGE_TYPES.join("\n");
				const table_data = rows.map((row) => ({
					container_number: row.container_number,
					size: row.size || "",
				}));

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
								toggleDamageFields(dialog);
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
							fieldname: "damage_details",
							label: __("Damage Details"),
							fieldtype: "Table",
							hidden: 1,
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
								inbound_entry,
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
								if (!created.length) return;
								frappe.show_alert({
									message: __("Submitted {0} IN EIR(s)", [created.length]),
									indicator: "green",
								});
								refreshContainersDialog();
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
													)}">${frappe.utils.escape_html(
														name
													)}</a></div>`
											)
											.join(""),
									});
								}
							},
						});
					},
				});

				toggleDamageFields(dialog);
				if (frappe.fleeto && frappe.fleeto.bind_dialog_slot) {
					frappe.fleeto.bind_dialog_slot(dialog, () =>
						frappe.fleeto.slot_type_from_rows(dialog.get_value("containers"))
					);
				}
				dialog.fields_dict.container_toolbar.$wrapper.html(`
					<div style="display:flex;align-items:center;justify-content:space-between;gap:12px;margin:0 0 8px;">
						<span class="text-muted" style="font-size:12px;">
							${__("Tick containers below. Selected ones get an IN EIR and become Received.")}
						</span>
						<span>
							<button type="button" class="btn btn-xs btn-default ic-select-all">${__("Select all")}</button>
							<button type="button" class="btn btn-xs btn-default ic-select-none" style="margin-left:4px;">${__(
								"Clear"
							)}</button>
						</span>
					</div>
				`);
				const set_all_checked = (checked) => {
					const grid = dialog.fields_dict.containers.grid;
					(grid.grid_rows || []).forEach((grid_row) => {
						grid_row.select(checked);
						if (grid_row.refresh_check) grid_row.refresh_check();
					});
				};
				dialog.fields_dict.container_toolbar.$wrapper
					.find(".ic-select-all")
					.on("click", () => set_all_checked(true));
				dialog.fields_dict.container_toolbar.$wrapper
					.find(".ic-select-none")
					.on("click", () => set_all_checked(false));
				dialog.show();
				dialog.$wrapper.find(".modal-dialog").css("max-width", "820px");
				setTimeout(() => set_all_checked(true), 0);
			},
		});
	}

	initLayout();
	fetchData();

	refreshTimer = setInterval(function () {
		if (!document.body.contains(wrapper)) {
			clearInterval(refreshTimer);
			return;
		}
		if (isLive && $(wrapper).is(":visible")) fetchData();
	}, 30000);

	$(wrapper).on("remove", function () {
		if (refreshTimer) clearInterval(refreshTimer);
	});
};
