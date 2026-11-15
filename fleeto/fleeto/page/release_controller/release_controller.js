frappe.pages["release-controller"].on_page_load = function (wrapper) {
	var page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Release Controller"),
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
	let detailDialog = null;

	let lineControl = null;
	let vesselControl = null;
	let shipperControl = null;
	let destinationControl = null;

	const esc = (v) => frappe.utils.escape_html(String(v === undefined || v === null ? "" : v));
	const cint = (v) => {
		if (typeof window.cint === "function") {
			return window.cint(v);
		}
		let n = parseInt(v, 10);
		return isNaN(n) ? 0 : n;
	};

	const COL_STORAGE_KEY = "fleeto:release-controller:columns:v1";
	const COLUMN_DEFS = [
		{
			key: "status",
			label: "Status",
			required: true,
			default: true,
			width: "92px",
			full: true,
		},
		{ key: "name", label: "Release #", required: true, default: true, width: "110px" },
		{ key: "fta", label: "F.T.A", default: true, width: "88px" },
		{ key: "line", label: "Line", default: true, width: "minmax(90px, 1fr)" },
		{ key: "shipper", label: "Shipper", default: true, width: "minmax(90px, 1fr)" },
		{ key: "destination", label: "Destination", default: false, width: "minmax(90px, 1fr)" },
		{ key: "vessel", label: "Vessel / Voyage", default: true, width: "minmax(100px, 1.1fr)" },
		{ key: "booked", label: "Booked", default: true, width: "64px", num: true },
		{ key: "released", label: "Released", default: true, width: "64px", num: true },
		{ key: "balance", label: "Balance", default: true, width: "64px", num: true },
		{
			key: "progress",
			label: "Progress",
			default: true,
			width: "minmax(90px, .9fr)",
			full: true,
		},
		{ key: "out_eirs", label: "OUT", default: true, width: "56px", num: true },
		{
			key: "actions",
			label: "Actions",
			required: true,
			default: true,
			width: "110px",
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
		$body.css("--rc-grid-cols", cols.map((c) => c.width).join(" "));
	}

	$("#rc-page-styles").remove();
	if (!$("#rc-fonts").length) {
		$("head").append(
			`<link id="rc-fonts" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@500;600&display=swap" rel="stylesheet">`
		);
	}
	$("head").append(`
        <style id="rc-page-styles">
            .rc-wrapper { font-family: 'IBM Plex Sans', sans-serif; background: #f3f4f6; padding: 12px 14px; color: #1f272e; font-size: 12px; }
            .rc-mono { font-family: 'IBM Plex Mono', monospace; }
            .rc-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
            .rc-eyebrow { font-size: 10px; text-transform: uppercase; color: #5b6770; font-weight: 600; letter-spacing: .03em; }
            .rc-title { margin: 0; font-size: 18px; font-weight: 700; }
            .rc-head-actions { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
            .rc-live { background: #fff; border: 1px solid #d9dee3; border-radius: 999px; padding: 4px 10px; font-size: 12px; display: flex; align-items: center; gap: 6px; }
            .rc-dot-live { animation: rclivepulse 1.6s ease-out infinite; width: 8px; height: 8px; border-radius: 50%; background: #16a34a; display: inline-block; }
            @keyframes rclivepulse { 0% { box-shadow: 0 0 0 0 rgba(22,163,74,.55); } 100% { box-shadow: 0 0 0 8px rgba(22,163,74,0); } }
            .rc-btn { min-height: 28px; padding: 0 10px; border-radius: 6px; border: 1px solid #c3cad1; background: #fff; cursor: pointer; font-size: 12px; font-weight: 500; white-space: nowrap; transition: background .15s; display: inline-flex; align-items: center; justify-content: center; text-decoration: none !important; color: inherit; }
            .rc-btn:hover { background: #f8fafc; }
            .rc-btn:disabled { opacity: .5; cursor: not-allowed; }
            .rc-btn-primary { background: #1f6fd1; color: #fff; border: 0; font-weight: 600; }
            .rc-btn-primary:hover { background: #195bb0; color: #fff; }
            .rc-btn-active { background: #e8f1fb; border-color: #1f6fd1; color: #1f6fd1; font-weight: 600; }
            .rc-btn-sm { min-height: 24px; padding: 0 8px; font-size: 11px; }
            .rc-kpi-card.rc-kpi-click { cursor: pointer; }
            .rc-kpi-card.rc-kpi-click:hover { border-color: #1f6fd1; }
            .rc-quick-filters { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }

            .rc-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 10px; margin-bottom: 12px; }
            .rc-kpi-card { background: #fff; border: 1px solid #d9dee3; border-radius: 10px; padding: 9px 12px; display: flex; flex-direction: column; gap: 3px; min-width: 0; }
            .rc-kpi-label { font-size: 11px; color: #5b6770; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
            .rc-kpi-val { font-size: 20px; font-weight: 700; line-height: 1.15; }
            .rc-kpi-sub { font-size: 10px; color: #5b6770; }
            .rc-bar { height: 4px; background: #e6eaee; border-radius: 3px; overflow: hidden; }
            .rc-bar > div { height: 4px; }

            .rc-filters { background: #fff; border: 1px solid #d9dee3; border-radius: 10px; padding: 10px 12px; margin-bottom: 12px; }
            .rc-filter-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 8px; align-items: flex-end; }
            .rc-filter-grid label { font-size: 11px; color: #5b6770; margin: 0 0 2px; display: block; }
            .rc-filter-grid .form-control { height: 30px !important; font-size: 12px; border-radius: 6px; border: 1px solid #c3cad1; padding: 3px 8px; }
            .rc-filter-field .frappe-control,
            .rc-filter-field .form-group { margin: 0 !important; padding: 0 !important; }
            .rc-filter-field .clearfix,
            .rc-filter-field .help-box,
            .rc-filter-field .control-label,
            .rc-filter-field .control-value { display: none !important; }
            .rc-filter-field .control-input-wrapper,
            .rc-filter-field .control-input,
            .rc-filter-field .awesomplete { display: block !important; margin: 0 !important; padding: 0 !important; width: 100%; }
            .rc-filter-field input.form-control { height: 30px !important; margin: 0 !important; }
            .rc-filter-field .link-btn { top: 0 !important; height: 30px; display: flex; align-items: center; }
            .rc-filter-bottom { display: flex; justify-content: space-between; align-items: center; margin-top: 10px; gap: 8px; flex-wrap: wrap; }
            .rc-tabs { display: flex; gap: 4px; overflow-x: auto; max-width: 100%; padding-bottom: 2px; }

            .rc-table { background: #fff; border: 1px solid #d9dee3; border-radius: 10px; overflow: hidden; }
            .rc-grid-header, .rc-grid-row {
                display: grid;
                grid-template-columns: var(--rc-grid-cols, 92px 110px 88px minmax(90px, 1fr) minmax(90px, 1fr) minmax(100px, 1.1fr) 64px 64px 64px minmax(90px, .9fr) 56px 110px);
                gap: 6px; align-items: center; padding: 8px 12px;
            }
            .rc-col-menu {
                position: absolute; z-index: 40; top: calc(100% + 6px); right: 0;
                background: #fff; border: 1px solid #d9dee3; border-radius: 10px;
                box-shadow: 0 8px 24px rgba(31, 39, 46, .12); min-width: 220px; padding: 8px;
            }
            .rc-col-menu-title { font-size: 10px; font-weight: 600; color: #5b6770; text-transform: uppercase; margin: 0 0 6px 4px; }
            .rc-col-item { display: flex; align-items: center; gap: 8px; padding: 5px 6px; border-radius: 6px; cursor: pointer; }
            .rc-col-item:hover { background: #f3f4f6; }
            .rc-col-item input { margin: 0; }
            .rc-col-item.disabled { opacity: .55; cursor: not-allowed; }
            .rc-col-actions { display: flex; gap: 6px; margin-top: 8px; padding-top: 8px; border-top: 1px solid #edf0f3; }
            .rc-col-wrap { position: relative; }
            .rc-grid-header { background: #eef1f4; font-size: 10px; font-weight: 600; color: #3d4b59; text-transform: uppercase; }
            .rc-grid-row { border-bottom: 1px solid #edf0f3; font-size: 12px; }
            .rc-grid-row > div { min-width: 0; overflow-wrap: anywhere; }
            .rc-num { text-align: right; }
            .rc-sub { font-size: 9px; color: #888; font-weight: 400; }
            .rc-pill { display: inline-block; padding: 2px 7px; border-radius: 999px; font-size: 10px; font-weight: 600; }
            .rc-prog { display: flex; align-items: center; gap: 5px; }
            .rc-prog .rc-bar { flex: 1; }
            .rc-actions { display: flex; gap: 4px; justify-content: center; flex-wrap: wrap; }
            .rc-empty { padding: 24px; text-align: center; color: #888; }

            .rc-wrapper, .rc-wrapper div, .rc-wrapper span, .rc-wrapper a, .rc-wrapper strong { font-size: 11px !important; line-height: 1.3 !important; }
            .rc-wrapper .rc-eyebrow { font-size: 9.5px !important; }
            .rc-wrapper .rc-title { font-size: 16px !important; line-height: 1.2 !important; }
            .rc-wrapper .rc-kpi-val { font-size: 17px !important; line-height: 1.15 !important; }
            .rc-wrapper .rc-btn-sm { font-size: 10.5px !important; }
            .rc-wrapper .rc-grid-header, .rc-wrapper .rc-grid-header div { font-size: 9.5px !important; }
            .rc-wrapper .rc-grid-row .rc-sub { font-size: 9px !important; }
            .rc-wrapper .rc-grid-row .rc-pill { font-size: 9px !important; white-space: nowrap; }

            @media (max-width: 1279px) {
                .rc-grid-header { display: none; }
                #rc-rows-container { padding: 4px 0; }
                .rc-grid-row { grid-template-columns: repeat(3, minmax(0, 1fr)) !important; gap: 8px 10px; margin: 8px; padding: 10px; border: 1px solid #e3e7eb; border-radius: 8px; }
                .rc-grid-row > div[data-l]::before { content: attr(data-l); display: block; font-size: 9px; text-transform: uppercase; color: #8a95a0; margin-bottom: 1px; letter-spacing: .02em; }
                .rc-grid-row > .full { grid-column: 1 / -1; }
                .rc-num { text-align: left; }
                .rc-actions { justify-content: flex-start; }
            }
            @media (max-width: 640px) {
                .rc-wrapper { padding: 8px; }
                .rc-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
                .rc-filter-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
                .rc-grid-row { grid-template-columns: repeat(2, minmax(0, 1fr)) !important; }
                .rc-live-sub { display: none; }
                .rc-head-actions { width: 100%; }
                .rc-head-actions .rc-btn { flex: 1; }
                .rc-tabs { width: 100%; }
            }

            .rc-dlg-summary { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
            .rc-dlg-stat { flex: 1; min-width: 100px; border: 1px solid #d9dee3; border-radius: 8px; padding: 8px 10px; background: #fff; }
            .rc-dlg-stat .lbl { font-size: 11px; color: #5b6770; }
            .rc-dlg-stat .val { font-size: 18px; font-weight: 700; }
            .rc-dlg-toolbar { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 10px; }
            .rc-dlg-table-wrap { max-height: 280px; overflow: auto; border: 1px solid #d9dee3; border-radius: 8px; margin-bottom: 12px; }
            .rc-dlg-table { width: 100%; margin: 0; font-size: 12px; }
            .rc-dlg-table th { background: #eef1f4; font-size: 10px; text-transform: uppercase; color: #3d4b59; white-space: nowrap; position: sticky; top: 0; }
            .rc-dlg-table td { vertical-align: middle !important; }
            .rc-section-title { font-size: 11px; font-weight: 600; color: #3d4b59; text-transform: uppercase; margin: 0 0 6px; }
        </style>
    `);

	let $body = $(`<div class="rc-wrapper"></div>`).appendTo(page.main);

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

	function makeLinkControl(parent, options, fieldname, placeholder) {
		return frappe.ui.form.make_control({
			parent: $(parent),
			df: {
				fieldtype: "Link",
				options,
				fieldname,
				placeholder,
				change: function () {
					if (isInitialized) fetchData();
				},
			},
			render_input: true,
		});
	}

	function initLayout() {
		let dates = getCurrentMonthDates();

		$body.html(`
            <div class="rc-head">
                <div>
                    <div class="rc-eyebrow">Yard Release Report</div>
                    <h2 class="rc-title">Release Controller</h2>
                </div>
                <div class="rc-head-actions">
                    <div class="rc-live">
                        <span class="rc-dot-live"></span>
                        <strong id="rc-live-status-text" style="color:#14653a">LIVE</strong>
                        <span id="rc-live-sub-text" class="rc-live-sub" style="color:#5b6770">Auto-sync</span>
                    </div>
                    <button class="rc-btn" id="rc-btn-toggle-live">Pause Live</button>
                    <div class="rc-col-wrap">
                        <button class="rc-btn" id="rc-btn-columns" title="Show or hide table columns">Columns</button>
                        <div id="rc-col-menu" class="rc-col-menu" style="display:none;"></div>
                    </div>
                    <button class="rc-btn rc-btn-primary" id="rc-btn-export-xlsx">Export Excel</button>
                </div>
            </div>

            <div id="rc-kpis-container" class="rc-kpis"></div>

            <div class="rc-filters">
                <div class="rc-filter-grid">
                    <div><label>Start Date (F.T.A)</label><input type="date" id="rc-f-start" value="${dates.start}" class="form-control"></div>
                    <div><label>End Date (F.T.A)</label><input type="date" id="rc-f-end" value="${dates.end}" class="form-control"></div>
                    <div class="rc-filter-field"><label>Shipping Line</label><div id="rc-f-line-wrapper"></div></div>
                    <div class="rc-filter-field"><label>Shipper</label><div id="rc-f-shipper-wrapper"></div></div>
                    <div class="rc-filter-field"><label>Vessel</label><div id="rc-f-vessel-wrapper"></div></div>
                    <div class="rc-filter-field"><label>Destination</label><div id="rc-f-destination-wrapper"></div></div>
                    <div><label>Search</label><input type="text" id="rc-f-search" placeholder="CRO / RelOrder No / voyage / vessel / line" class="form-control"></div>
                </div>
                <div class="rc-filter-bottom">
                    <div class="rc-quick-filters">
                        <button class="rc-btn" id="rc-btn-reset">Reset to Current Month</button>
                        <button class="rc-btn rc-btn-active" id="rc-btn-hide-completed" title="Hide completed release orders">Hide Completed</button>
                    </div>
                    <div id="rc-tab-group" class="rc-tabs"></div>
                </div>
            </div>

            <div class="rc-table">
                <div class="rc-grid-header" id="rc-grid-header"></div>
                <div id="rc-rows-container"><div class="rc-empty">Loading release orders...</div></div>
            </div>
        `);

		lineControl = makeLinkControl(
			"#rc-f-line-wrapper",
			"Project Shipping Line",
			"line",
			__("All Lines")
		);
		shipperControl = makeLinkControl(
			"#rc-f-shipper-wrapper",
			"Customer",
			"shipper",
			__("All Shippers")
		);
		vesselControl = makeLinkControl(
			"#rc-f-vessel-wrapper",
			"Project Vessel",
			"vessel",
			__("All Vessels")
		);
		destinationControl = makeLinkControl(
			"#rc-f-destination-wrapper",
			"Warehouse",
			"destination",
			__("All Destinations")
		);

		$("#rc-f-start, #rc-f-end").on("change", fetchData);
		$("#rc-f-search").on("input", function () {
			clearTimeout(debounceTimer);
			debounceTimer = setTimeout(fetchData, 350);
		});
		$("#rc-f-search").on("keypress", function (e) {
			if (e.which === 13) {
				clearTimeout(debounceTimer);
				fetchData();
			}
		});

		$("#rc-btn-reset").on("click", function () {
			let d = getCurrentMonthDates();
			$("#rc-f-start").val(d.start);
			$("#rc-f-end").val(d.end);
			$("#rc-f-search").val("");
			if (lineControl) lineControl.set_value("");
			if (shipperControl) shipperControl.set_value("");
			if (vesselControl) vesselControl.set_value("");
			if (destinationControl) destinationControl.set_value("");
			hideCompleted = true;
			currentFilter = "all";
			updateHideCompletedUI();
			fetchData();
		});

		$("#rc-btn-hide-completed").on("click", function () {
			hideCompleted = !hideCompleted;
			updateHideCompletedUI();
			if (cachedData) renderView(cachedData);
		});

		$("#rc-btn-toggle-live").on("click", function () {
			isLive = !isLive;
			updateLiveStatusUI();
		});

		$("#rc-btn-columns").on("click", function (e) {
			e.stopPropagation();
			const $menu = $("#rc-col-menu");
			if ($menu.is(":visible")) {
				$menu.hide();
				return;
			}
			renderColumnMenu();
			$menu.show();
		});

		$(document)
			.off("click.rcCols")
			.on("click.rcCols", function (e) {
				if (!$(e.target).closest(".rc-col-wrap").length) {
					$("#rc-col-menu").hide();
				}
			});

		$("#rc-btn-export-xlsx").on("click", exportToExcel);

		$body.on("click", ".rc-tab-btn", function () {
			currentFilter = $(this).data("tab");
			if (cachedData) renderView(cachedData);
		});

		$body.on("click", ".rc-kpi-goto", function () {
			const tab = $(this).data("tab");
			if (!tab) return;
			currentFilter = tab;
			if (cachedData) renderView(cachedData);
		});

		$body.on("click", ".rc-btn-detail", function () {
			openDetailDialog($(this).data("release"));
		});

		updateHideCompletedUI();
		isInitialized = true;
	}

	function updateHideCompletedUI() {
		const $btn = $("#rc-btn-hide-completed");
		$btn.toggleClass("rc-btn-active", hideCompleted);
		$btn.text(hideCompleted ? "Hide Completed" : "Show Completed");
	}

	function updateLiveStatusUI() {
		$("#rc-btn-toggle-live").text(isLive ? "Pause Live" : "Resume Live");
		$("#rc-live-status-text")
			.text(isLive ? "LIVE" : "PAUSED")
			.css("color", isLive ? "#14653a" : "#8f1d49");
		$("#rc-live-sub-text").text(isLive ? "Auto-sync" : "Paused");
		$(".rc-dot-live").css("background", isLive ? "#16a34a" : "#8f1d49");
	}

	function fetchData() {
		let id = ++reqId;
		frappe.call({
			method: "fleeto.fleeto.page.release_controller.release_controller.get_release_report_data",
			args: {
				from_date: $("#rc-f-start").val(),
				to_date: $("#rc-f-end").val(),
				line: lineControl ? lineControl.get_value() : "",
				shipper: shipperControl ? shipperControl.get_value() : "",
				vessel: vesselControl ? vesselControl.get_value() : "",
				destination: destinationControl ? destinationControl.get_value() : "",
				search_term: $("#rc-f-search").val(),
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
		return `<div class="rc-bar"><div style="background:${color || "#1f6fd1"}; width:${
			p || 0
		}%"></div></div>`;
	}

	function kpiCard(label, value, color, extra) {
		return `<div class="rc-kpi-card">
            <span class="rc-kpi-label" title="${esc(label)}">${esc(label)}</span>
            <span class="rc-mono rc-kpi-val" ${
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
			const cls = c.required ? "rc-col-item disabled" : "rc-col-item";
			return `<label class="${cls}">
				<input type="checkbox" data-col="${esc(c.key)}" ${checked} ${disabled}>
				<span>${esc(c.label)}${c.required ? " *" : ""}</span>
			</label>`;
		}).join("");
		$("#rc-col-menu").html(`
			<div class="rc-col-menu-title">${__("Columns")}</div>
			${items}
			<div class="rc-col-actions">
				<button type="button" class="rc-btn rc-btn-sm" id="rc-col-reset">${__("Reset")}</button>
				<button type="button" class="rc-btn rc-btn-sm rc-btn-primary" id="rc-col-apply">${__(
					"Apply"
				)}</button>
			</div>
		`);
		$("#rc-col-reset")
			.off("click")
			.on("click", function () {
				saveVisibleColumns(
					COLUMN_DEFS.filter((c) => c.default || c.required).map((c) => c.key)
				);
				$("#rc-col-menu").hide();
				if (cachedData) renderView(cachedData);
			});
		$("#rc-col-apply")
			.off("click")
			.on("click", function () {
				const keys = [];
				$("#rc-col-menu input[data-col]").each(function () {
					if (this.checked) keys.push($(this).data("col"));
				});
				COLUMN_DEFS.forEach((c) => {
					if (c.required && !keys.includes(c.key)) keys.push(c.key);
				});
				saveVisibleColumns(keys);
				$("#rc-col-menu").hide();
				if (cachedData) renderView(cachedData);
			});
	}

	function renderGridHeader() {
		const cols = getActiveColumns();
		$("#rc-grid-header").html(
			cols
				.map((c) => {
					const cls = c.num ? ' class="rc-num"' : "";
					const style = c.key === "actions" ? ' style="text-align:center"' : "";
					return `<div${cls}${style}>${esc(c.label)}</div>`;
				})
				.join("")
		);
	}

	function renderRowCells(r) {
		const cells = {
			status: () => `<div class="full">
                    <span class="rc-pill" style="background:${esc(r.pill_bg)}; color:${esc(
				r.pill_fg
			)}">${esc(r.status_label)}</span>
                    ${
						cint(r.overdue) && r.kind !== "done" && r.status_label !== "OVERDUE"
							? `<span class="rc-pill" style="background:#fde7ef;color:#8f1d49;margin-left:4px;">OVERDUE</span>`
							: ""
					}
                </div>`,
			name: () => `<div data-l="Release #">
                    <div class="rc-mono" style="font-weight:600;">
                        <a href="/app/release-order/${encodeURIComponent(
							r.name
						)}" target="_blank" style="color:#1f6fd1; text-decoration:none;">${esc(
				r.name
			)}</a>
                    </div>
                    <div class="rc-sub">${
						r.release_order_no ? esc(r.release_order_no) + " · " : ""
					}${cint(r.docstatus) === 1 ? "Submitted" : "Draft"}</div>
                </div>`,
			fta: () => `<div data-l="F.T.A">
                    <div style="color:#5b6770;">${esc(r.fta_fmt || r.fta || "-")}</div>
                    <div class="rc-sub" style="color:${esc(
						r.days_color || "#5b6770"
					)}; font-weight:600;">${esc(r.days_label || "")}</div>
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
			shipper: () => `<div data-l="Shipper">${esc(r.shipper || "-")}</div>`,
			destination: () => `<div data-l="Destination">${esc(r.destination || "-")}</div>`,
			vessel: () => `<div data-l="Vessel / Voyage">
                    <div>${esc(r.vessel || "-")}</div>
                    ${r.voyage ? `<div class="rc-sub">${esc(r.voyage)}</div>` : ""}
                </div>`,
			booked: () =>
				`<div data-l="Booked" class="rc-mono rc-num" style="font-weight:600;">${
					r.booked || 0
				}</div>`,
			released: () =>
				`<div data-l="Released" class="rc-mono rc-num" style="color:#14653a; font-weight:600;">${
					r.released || 0
				}</div>`,
			balance: () =>
				`<div data-l="Balance" class="rc-mono rc-num" style="${
					cint(r.balance) ? "color:#8f1d49;font-weight:600;" : ""
				}">${r.balance || 0}</div>`,
			progress: () => `<div class="full rc-prog" data-l="Progress">
                    <div class="rc-bar"><div style="background:${esc(
						r.bar_color || "#1f6fd1"
					)}; width:${r.pct || 0}%"></div></div>
                    <span style="font-size:10px; color:#5b6770">${r.released || 0}/${
				r.booked || 0
			} · ${r.pct || 0}%</span>
                </div>`,
			out_eirs: () =>
				`<div data-l="OUT EIRs" class="rc-mono rc-num">${r.out_eir_count || 0}</div>`,
			actions: () => `<div class="full rc-actions">
                    <a href="/app/release-order/${encodeURIComponent(
						r.name
					)}" target="_blank" class="rc-btn rc-btn-sm">Open</a>
                    <button class="rc-btn rc-btn-sm rc-btn-detail" data-release="${esc(
						r.name
					)}">Details</button>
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
		return rows.filter((r) => r.kind === currentFilter);
	}

	function renderView(data) {
		let k = data.kpis || {};
		let allRows = data.rows || [];
		let rows = filterRows(allRows);

		let cnt = (kind) => allRows.filter((r) => r.kind === kind).length;
		let overdueN = allRows.filter((r) => cint(r.overdue)).length;
		let allVisibleN = hideCompleted
			? allRows.filter((r) => r.kind !== "done").length
			: allRows.length;

		$("#rc-kpis-container").html(
			kpiCard(
				"Total Orders",
				k.total || 0,
				"",
				`<span class="rc-kpi-sub">${k.done_count || 0} completed</span>`
			) +
				kpiCard(
					"Booked",
					k.booked || 0,
					"",
					`<span class="rc-kpi-sub">containers</span>`
				) +
				kpiCard("Released", k.released || 0, "#14653a") +
				kpiCard("Balance", k.balance || 0, "#8f1d49") +
				kpiCard("% Released", `${k.pct || 0}%`, "", progressBar(k.pct)) +
				`<div class="rc-kpi-card rc-kpi-click rc-kpi-goto" data-tab="overdue" title="Show overdue">
                    <span class="rc-kpi-label">Overdue</span>
                    <span class="rc-mono rc-kpi-val" ${k.overdue ? 'style="color:#8f1d49"' : ""}>${
					k.overdue || 0
				}</span>
                </div>` +
				kpiCard(
					"OUT EIRs",
					k.out_eir_count || 0,
					"",
					`<span class="rc-kpi-sub">linked gate-outs</span>`
				)
		);

		const tab = (key, label, n) =>
			`<button class="rc-btn rc-tab-btn ${
				currentFilter === key ? "rc-btn-primary" : ""
			}" data-tab="${key}">${label} (${n})</button>`;
		$("#rc-tab-group").html(
			tab("all", "All", allVisibleN) +
				tab("not", "Not Started", cnt("not")) +
				tab("prog", "In Progress", cnt("prog")) +
				tab("done", "Completed", cnt("done")) +
				tab("overdue", "Overdue", overdueN)
		);

		renderGridHeader();

		if (!rows.length) {
			$("#rc-rows-container").html(
				`<div class="rc-empty">No release orders match the filter criteria.</div>`
			);
			applyGridTemplate();
			return;
		}

		$("#rc-rows-container").html(
			rows.map((r) => `<div class="rc-grid-row">${renderRowCells(r)}</div>`).join("")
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
			from_date: $("#rc-f-start").val(),
			to_date: $("#rc-f-end").val(),
			line: lineControl ? lineControl.get_value() : "",
			shipper: shipperControl ? shipperControl.get_value() : "",
			vessel: vesselControl ? vesselControl.get_value() : "",
			destination: destinationControl ? destinationControl.get_value() : "",
			search_term: $("#rc-f-search").val(),
			kind: currentFilter,
			hide_completed: hideCompleted ? 1 : 0,
		};
		const url = frappe.urllib.get_full_url(
			"/api/method/fleeto.fleeto.page.release_controller.release_controller.export_release_excel?" +
				$.param(args)
		);
		window.open(url);
	}

	function openDetailDialog(release_order) {
		frappe.call({
			method: "fleeto.fleeto.page.release_controller.release_controller.get_release_order_detail",
			args: { release_order },
			freeze: true,
			callback(r) {
				if (!r.message) return;
				const d = r.message;
				if (detailDialog) {
					detailDialog.hide();
				}
				detailDialog = new frappe.ui.Dialog({
					title: __("Release Order") + " · " + esc(d.name),
					size: "extra-large",
					fields: [{ fieldtype: "HTML", fieldname: "body" }],
				});
				renderDetailBody(d);
				detailDialog.show();
			},
		});
	}

	function renderDetailBody(d) {
		if (!detailDialog) return;
		const qtyRows = (d.quantities || [])
			.map(
				(q) => `<tr>
				<td>${esc(q.size || "-")}</td>
				<td>${esc(q.equipment_type || "-")}</td>
				<td class="text-right rc-mono">${q.booked_qty || 0}</td>
				<td class="text-right rc-mono" style="color:#14653a">${q.released_qty || 0}</td>
				<td class="text-right rc-mono" style="${
					cint(q.balance_qty) ? "color:#8f1d49;font-weight:600;" : ""
				}">${q.balance_qty || 0}</td>
			</tr>`
			)
			.join("");

		const eirRows = (d.eirs || [])
			.map(
				(e) => `<tr>
				<td class="rc-mono"><a href="/app/eir/${encodeURIComponent(
					e.name
				)}" target="_blank" style="color:#1f6fd1;text-decoration:none;">${esc(
					e.name
				)}</a></td>
				<td class="rc-mono">${esc(e.container_number || "-")}</td>
				<td>${esc(e.container_type || "-")}</td>
				<td>${esc(e.yard || "-")}</td>
				<td>${esc(e.destination || "-")}</td>
				<td>${cint(e.docstatus) === 1 ? "Submitted" : "Draft"}</td>
				<td>${esc(e.gate_out_time || "-")}</td>
			</tr>`
			)
			.join("");

		const html = `
			<div style="margin-bottom:8px;color:#5b6770;font-size:12px;">
				${d.line ? `<b>${esc(d.line)}</b> · ` : ""}${esc(d.shipper || "-")}
				· ${esc(d.vessel || "-")}${d.voyage ? " · " + esc(d.voyage) : ""}
				· F.T.A ${esc(d.fta || "-")}
				${
					d.days_label
						? ` · <span style="color:${esc(
								d.days_color || "#5b6770"
						  )};font-weight:600;">${esc(d.days_label)}</span>`
						: ""
				}
				· ${cint(d.docstatus) === 1 ? "Submitted" : "Draft"}
				${d.release_order_no ? " · RelOrder " + esc(d.release_order_no) : ""}
			</div>
			<div class="rc-dlg-summary">
				<div class="rc-dlg-stat"><div class="lbl">${__("Booked")}</div><div class="val">${
			d.booked || 0
		}</div></div>
				<div class="rc-dlg-stat"><div class="lbl">${__(
					"Released"
				)}</div><div class="val" style="color:#14653a">${d.released || 0}</div></div>
				<div class="rc-dlg-stat"><div class="lbl">${__(
					"Balance"
				)}</div><div class="val" style="color:#8f1d49">${d.balance || 0}</div></div>
				<div class="rc-dlg-stat"><div class="lbl">${__("OUT EIRs")}</div><div class="val">${
			d.out_eir_count || 0
		}</div></div>
			</div>
			<div class="rc-dlg-toolbar">
				<a class="rc-btn rc-btn-primary" href="/app/release-order/${encodeURIComponent(
					d.name
				)}" target="_blank">${__("Open Form")}</a>
			</div>
			<div class="rc-section-title">${__("Booked Quantity")}</div>
			<div class="rc-dlg-table-wrap">
				<table class="table table-bordered table-sm rc-dlg-table">
					<thead><tr>
						<th>${__("Size")}</th>
						<th>${__("Type")}</th>
						<th class="text-right">${__("Booked")}</th>
						<th class="text-right">${__("Released")}</th>
						<th class="text-right">${__("Balance")}</th>
					</tr></thead>
					<tbody>${
						qtyRows ||
						`<tr><td colspan="5" class="text-muted">${__(
							"No quantity rows"
						)}</td></tr>`
					}</tbody>
				</table>
			</div>
			<div class="rc-section-title">${__("OUT EIRs")}</div>
			<div class="rc-dlg-table-wrap">
				<table class="table table-bordered table-sm rc-dlg-table">
					<thead><tr>
						<th>${__("EIR")}</th>
						<th>${__("Container")}</th>
						<th>${__("Size")}</th>
						<th>${__("Yard")}</th>
						<th>${__("Destination")}</th>
						<th>${__("Status")}</th>
						<th>${__("Gate Out")}</th>
					</tr></thead>
					<tbody>${
						eirRows ||
						`<tr><td colspan="7" class="text-muted">${__(
							"No OUT EIRs linked"
						)}</td></tr>`
					}</tbody>
				</table>
			</div>
		`;
		detailDialog.fields_dict.body.$wrapper.html(html);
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
