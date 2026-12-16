frappe.pages["eir-controller"].on_page_load = function (wrapper) {
	var page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("EIR Controller"),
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
	let pageCount = 100;
	let rowLimit = 100;
	let lineControl = null;
	let yardControl = null;

	const PAGING_VALUES = [100, 200, 300, 2500];
	const DAMAGE_LOCATIONS = [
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
	const DAMAGE_TYPES = [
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

	const COL_STORAGE_KEY = "fleeto:eir-controller:columns:v1";
	const COLUMN_DEFS = [
		{ key: "job", label: "Job", required: true, default: true, width: "210px", full: true },
		{ key: "gate", label: "Gate", required: true, default: true, width: "78px" },
		{ key: "status", label: "Status", default: true, width: "110px" },
		{ key: "ref", label: "Source", default: true, width: "130px" },
		{ key: "party", label: "Line", default: true, width: "minmax(110px, 1fr)" },
		{ key: "yard", label: "Yard", default: true, width: "130px" },
		{ key: "when", label: "When", default: true, width: "120px" },
		{ key: "detail", label: "Size / Balance", default: true, width: "minmax(120px, 1fr)" },
		{ key: "vessel", label: "Vessel", default: true, width: "minmax(110px, 1fr)" },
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
		$body.css("--ec-grid-cols", cols.map((c) => c.width).join(" "));
	}

	$("#ec-page-styles").remove();
	if (!$("#ec-fonts").length) {
		$("head").append(
			`<link id="ec-fonts" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@500;600&display=swap" rel="stylesheet">`
		);
	}
	$("head").append(`
        <style id="ec-page-styles">
            .ec-wrapper { font-family: 'IBM Plex Sans', sans-serif; background: #f3f4f6; padding: 12px 14px; color: #1f272e; font-size: 12px; }
            .ec-mono { font-family: 'IBM Plex Mono', monospace; }
            .ec-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
            .ec-eyebrow { font-size: 10px; text-transform: uppercase; color: #5b6770; font-weight: 600; letter-spacing: .03em; }
            .ec-title { margin: 0; font-size: 18px; font-weight: 700; }
            .ec-head-actions { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
            .ec-live { background: #fff; border: 1px solid #d9dee3; border-radius: 999px; padding: 4px 10px; font-size: 12px; display: flex; align-items: center; gap: 6px; }
            .ec-dot-live { animation: eclivepulse 1.6s ease-out infinite; width: 8px; height: 8px; border-radius: 50%; background: #16a34a; display: inline-block; }
            @keyframes eclivepulse { 0% { box-shadow: 0 0 0 0 rgba(22,163,74,.55); } 100% { box-shadow: 0 0 0 8px rgba(22,163,74,0); } }
            .ec-btn { min-height: 28px; padding: 0 10px; border-radius: 6px; border: 1px solid #c3cad1; background: #fff; cursor: pointer; font-size: 12px; font-weight: 500; white-space: nowrap; transition: background .15s; display: inline-flex; align-items: center; justify-content: center; text-decoration: none !important; color: inherit; }
            .ec-btn:hover { background: #f8fafc; }
            .ec-btn:disabled { opacity: .5; cursor: not-allowed; }
            .ec-btn-primary { background: #1f6fd1; color: #fff; border: 0; font-weight: 600; }
            .ec-btn-primary:hover { background: #195bb0; color: #fff; }
            .ec-btn-sm { min-height: 24px; padding: 0 8px; font-size: 11px; }
            .ec-btn-info { background: #e8f1fb; border-color: #1f6fd1; color: #1f6fd1; font-weight: 600; }
            .ec-kpi-card.ec-kpi-click { cursor: pointer; }
            .ec-kpi-card.ec-kpi-click:hover { border-color: #1f6fd1; }
            .ec-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 10px; margin-bottom: 12px; }
            .ec-kpi-card { background: #fff; border: 1px solid #d9dee3; border-radius: 10px; padding: 9px 12px; display: flex; flex-direction: column; gap: 3px; min-width: 0; }
            .ec-kpi-label { font-size: 11px; color: #5b6770; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
            .ec-kpi-val { font-size: 20px; font-weight: 700; line-height: 1.15; }
            .ec-kpi-sub { font-size: 10px; color: #5b6770; }
            .ec-filters { position: relative; z-index: 30; background: #fff; border: 1px solid #d9dee3; border-radius: 10px; padding: 10px 12px; margin-bottom: 12px; overflow: visible; }
            .ec-filter-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 8px; align-items: flex-end; }
            .ec-filter-grid label { font-size: 11px; color: #5b6770; margin: 0 0 2px; display: block; }
            .ec-filter-grid .form-control { height: 30px !important; font-size: 12px; border-radius: 6px; border: 1px solid #c3cad1; padding: 3px 8px; }
            .ec-filter-field .frappe-control, .ec-filter-field .form-group { margin: 0 !important; padding: 0 !important; }
            .ec-filter-field .clearfix, .ec-filter-field .help-box, .ec-filter-field .control-label, .ec-filter-field .control-value { display: none !important; }
            .ec-filter-field .control-input-wrapper, .ec-filter-field .control-input, .ec-filter-field .awesomplete { display: block !important; margin: 0 !important; padding: 0 !important; width: 100%; }
            .ec-filter-field input.form-control { height: 30px !important; margin: 0 !important; }
            .ec-filter-field .link-btn { top: 0 !important; height: 30px; display: flex; align-items: center; }
            .ec-filter-field .awesomplete > ul { z-index: 50 !important; background: #fff; }
            .ec-filter-bottom { display: flex; justify-content: space-between; align-items: center; margin-top: 10px; gap: 8px; flex-wrap: wrap; }
            .ec-tabs { display: flex; gap: 4px; overflow-x: auto; max-width: 100%; padding-bottom: 2px; }
            .ec-table { background: #fff; border: 1px solid #d9dee3; border-radius: 10px; overflow-x: auto; overflow-y: hidden; }
            .ec-grid-header, .ec-grid-row { display: grid; grid-template-columns: var(--ec-grid-cols); gap: 6px; align-items: center; padding: 8px 12px; min-width: max-content; width: max-content; }
            .ec-grid-header { background: #eef1f4; font-size: 10px; font-weight: 600; color: #3d4b59; text-transform: uppercase; }
            .ec-grid-row { border-bottom: 1px solid #edf0f3; font-size: 12px; }
            .ec-grid-row > div { min-width: 0; overflow-wrap: anywhere; }
            .ec-sub { font-size: 9px; color: #888; font-weight: 400; }
            .ec-pill { display: inline-block; padding: 2px 7px; border-radius: 999px; font-size: 10px; font-weight: 600; }
            .ec-actions { display: flex; gap: 4px; justify-content: flex-start; flex-wrap: wrap; }
            .ec-empty { padding: 24px; text-align: center; color: #888; }
            .ec-paging { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-top: 10px; padding: 8px 4px; }
            .ec-paging .btn-group { display: inline-flex; gap: 0; }
            .ec-col-menu { position: absolute; z-index: 40; top: calc(100% + 6px); right: 0; background: #fff; border: 1px solid #d9dee3; border-radius: 10px; box-shadow: 0 8px 24px rgba(31, 39, 46, .12); min-width: 220px; padding: 8px; }
            .ec-col-menu-title { font-size: 10px; font-weight: 600; color: #5b6770; text-transform: uppercase; margin: 0 0 6px 4px; }
            .ec-col-item { display: flex; align-items: center; gap: 8px; padding: 5px 6px; border-radius: 6px; cursor: pointer; }
            .ec-col-item:hover { background: #f3f4f6; }
            .ec-col-item input { margin: 0; }
            .ec-col-item.disabled { opacity: .55; cursor: not-allowed; }
            .ec-col-actions { display: flex; gap: 6px; margin-top: 8px; padding-top: 8px; border-top: 1px solid #edf0f3; }
            .ec-col-wrap { position: relative; }
            .ec-wrapper, .ec-wrapper div, .ec-wrapper span, .ec-wrapper a, .ec-wrapper strong { font-size: 11px !important; line-height: 1.3 !important; }
            .ec-wrapper .ec-eyebrow { font-size: 9.5px !important; }
            .ec-wrapper .ec-title { font-size: 16px !important; line-height: 1.2 !important; }
            .ec-wrapper .ec-kpi-val { font-size: 17px !important; line-height: 1.15 !important; }
            .ec-wrapper .ec-btn-sm { font-size: 10.5px !important; }
            .ec-wrapper .ec-grid-header, .ec-wrapper .ec-grid-header div { font-size: 9.5px !important; }
            .ec-wrapper .ec-grid-row .ec-sub { font-size: 9px !important; }
            .ec-wrapper .ec-grid-row .ec-pill { font-size: 9px !important; white-space: nowrap; }
            @media (max-width: 1279px) {
                .ec-grid-header { display: none; }
                #ec-rows-container { padding: 4px 0; }
                .ec-grid-row { grid-template-columns: repeat(3, minmax(0, 1fr)) !important; gap: 8px 10px; margin: 8px; padding: 10px; border: 1px solid #e3e7eb; border-radius: 8px; width: auto; min-width: 0; }
                .ec-grid-row > div[data-l]::before { content: attr(data-l); display: block; font-size: 9px; text-transform: uppercase; color: #8a95a0; margin-bottom: 1px; letter-spacing: .02em; }
                .ec-grid-row > .full { grid-column: 1 / -1; }
            }
            @media (max-width: 640px) {
                .ec-wrapper { padding: 8px; }
                .ec-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
                .ec-filter-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
                .ec-grid-row { grid-template-columns: repeat(2, minmax(0, 1fr)) !important; }
                .ec-live-sub { display: none; }
                .ec-head-actions { width: 100%; }
                .ec-tabs { width: 100%; }
            }
        </style>
    `);

	let $body = $(`<div class="ec-wrapper"></div>`).appendTo(page.main);

	function makeLinkControl(parent, options, fieldname, placeholder, get_query) {
		return frappe.ui.form.make_control({
			parent: $(parent),
			df: {
				fieldtype: "Link",
				options,
				fieldname,
				placeholder,
				get_query,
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
            <div class="ec-head">
                <div>
                    <div class="ec-eyebrow">Gate Work Queue</div>
                    <h2 class="ec-title">EIR Controller</h2>
                </div>
                <div class="ec-head-actions">
                    <div class="ec-live">
                        <span class="ec-dot-live"></span>
                        <strong id="ec-live-status-text" style="color:#14653a">LIVE</strong>
                        <span id="ec-live-sub-text" class="ec-live-sub" style="color:#5b6770">Auto-sync</span>
                    </div>
                    <button class="ec-btn" id="ec-btn-toggle-live">Pause Live</button>
                    <div class="ec-col-wrap">
                        <button class="ec-btn" id="ec-btn-columns" title="Show or hide table columns">Columns</button>
                        <div id="ec-col-menu" class="ec-col-menu" style="display:none;"></div>
                    </div>
                    <button class="ec-btn ec-btn-primary" id="ec-btn-export-xlsx">Export Excel</button>
                </div>
            </div>
            <div id="ec-kpis-container" class="ec-kpis"></div>
            <div class="ec-filters">
                <div class="ec-filter-grid">
                    <div class="ec-filter-field"><label>Line</label><div id="ec-f-line-wrapper"></div></div>
                    <div class="ec-filter-field"><label>OUT Yard</label><div id="ec-f-yard-wrapper"></div></div>
                    <div><label>Search</label><input type="text" id="ec-f-search" placeholder="Container / inbound / release / vessel" class="form-control"></div>
                </div>
                <div class="ec-filter-bottom">
                    <div>
                        <button class="ec-btn" id="ec-btn-reset">Reset Filters</button>
                    </div>
                    <div id="ec-tab-group" class="ec-tabs"></div>
                </div>
            </div>
            <div class="ec-table">
                <div id="ec-grid-header" class="ec-grid-header"></div>
                <div id="ec-rows-container"></div>
            </div>
            <div id="ec-paging" class="ec-paging list-paging-area" style="display:none;"></div>
        `);

		lineControl = makeLinkControl(
			"#ec-f-line-wrapper",
			"Project Shipping Line",
			"line",
			__("All Lines")
		);
		yardControl = makeLinkControl(
			"#ec-f-yard-wrapper",
			"Warehouse",
			"yard",
			__("All Yards"),
			() => ({
				filters: { is_group: 0 },
			})
		);

		$("#ec-f-search").on("input", function () {
			clearTimeout(debounceTimer);
			debounceTimer = setTimeout(function () {
				rowLimit = pageCount;
				fetchData();
			}, 300);
		});
		$("#ec-btn-reset").on("click", function () {
			if (lineControl) lineControl.set_value("");
			if (yardControl) yardControl.set_value("");
			$("#ec-f-search").val("");
			currentFilter = "all";
			rowLimit = pageCount;
			fetchData();
		});
		$("#ec-btn-toggle-live").on("click", function () {
			isLive = !isLive;
			updateLiveStatusUI();
		});
		$("#ec-btn-columns").on("click", function (e) {
			e.stopPropagation();
			const $menu = $("#ec-col-menu");
			if ($menu.is(":visible")) {
				$menu.hide();
				return;
			}
			renderColumnMenu();
			$menu.show();
		});
		$(document).on("click.ecCols", function (e) {
			if (!$(e.target).closest("#ec-col-menu, #ec-btn-columns").length) {
				$("#ec-col-menu").hide();
			}
		});
		$("#ec-btn-export-xlsx").on("click", exportToExcel);
		$body.on("click", ".ec-tab-btn", function () {
			currentFilter = $(this).attr("data-tab") || "all";
			rowLimit = pageCount;
			if (cachedData) renderView(cachedData);
		});
		$body.on("click", ".ec-kpi-goto", function () {
			currentFilter = $(this).attr("data-tab") || "all";
			rowLimit = pageCount;
			if (cachedData) renderView(cachedData);
		});
		$body.on("click", ".ec-act", function () {
			const id = $(this).attr("data-id") || "";
			const act = $(this).attr("data-act") || "";
			const row = ((cachedData && cachedData.rows) || []).find((item) => item.id === id);
			if (!row) return;
			if (act === "create-in") openCreateInEirDialog(row);
			else if (act === "repair") openRepairDialog(row);
			else if (act === "create-release") confirmRelease(row);
			else if (act === "create-out") openCreateOutDialog(row);
		});
		$("#ec-paging").on("click", ".btn-paging", function () {
			pageCount = cint($(this).attr("data-value")) || 100;
			rowLimit = pageCount;
			if (cachedData) renderView(cachedData);
		});
		$("#ec-paging").on("click", ".btn-more", function () {
			rowLimit += pageCount;
			if (cachedData) renderView(cachedData);
		});
		$("#ec-paging").on("click", ".btn-show-all", function () {
			rowLimit = 0;
			if (cachedData) renderView(cachedData);
		});
		isInitialized = true;
	}

	function updateLiveStatusUI() {
		$("#ec-btn-toggle-live").text(isLive ? "Pause Live" : "Resume Live");
		$("#ec-live-status-text")
			.text(isLive ? "LIVE" : "PAUSED")
			.css("color", isLive ? "#14653a" : "#8f1d49");
		$("#ec-live-sub-text").text(isLive ? "Auto-sync" : "Paused");
		$(".ec-dot-live").css("background", isLive ? "#16a34a" : "#8f1d49");
	}

	function fetchData() {
		let id = ++reqId;
		frappe.call({
			method: "fleeto.fleeto.page.eir_controller.eir_controller.get_eir_ops_data",
			args: {
				line: lineControl ? lineControl.get_value() : "",
				yard: yardControl ? yardControl.get_value() : "",
				search_term: $("#ec-f-search").val(),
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

	function kpiCard(label, value, color, extra, tab) {
		return `<div class="ec-kpi-card ec-kpi-click ec-kpi-goto" data-tab="${esc(tab)}">
            <span class="ec-kpi-label" title="${esc(label)}">${esc(label)}</span>
            <span class="ec-mono ec-kpi-val" ${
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
			const cls = c.required ? "ec-col-item disabled" : "ec-col-item";
			return `<label class="${cls}">
				<input type="checkbox" data-col="${esc(c.key)}" ${checked} ${disabled}>
				<span>${esc(c.label)}${c.required ? " *" : ""}</span>
			</label>`;
		}).join("");
		$("#ec-col-menu").html(`
			<div class="ec-col-menu-title">${__("Columns")}</div>
			${items}
			<div class="ec-col-actions">
				<button type="button" class="ec-btn ec-btn-sm" id="ec-col-reset">${__("Reset")}</button>
				<button type="button" class="ec-btn ec-btn-sm ec-btn-primary" id="ec-col-apply">${__(
					"Apply"
				)}</button>
			</div>
		`);
		$("#ec-col-reset")
			.off("click")
			.on("click", function () {
				saveVisibleColumns(
					COLUMN_DEFS.filter((c) => c.default || c.required).map((c) => c.key)
				);
				$("#ec-col-menu").hide();
				if (cachedData) renderView(cachedData);
			});
		$("#ec-col-apply")
			.off("click")
			.on("click", function () {
				const keys = [];
				$("#ec-col-menu input[data-col]").each(function () {
					if (this.checked) keys.push($(this).data("col"));
				});
				COLUMN_DEFS.forEach((c) => {
					if (c.required && !keys.includes(c.key)) keys.push(c.key);
				});
				saveVisibleColumns(keys);
				$("#ec-col-menu").hide();
				if (cachedData) renderView(cachedData);
			});
	}

	function renderGridHeader() {
		const cols = getActiveColumns();
		$("#ec-grid-header").html(
			cols
				.map((c) => {
					return `<div>${esc(c.label)}</div>`;
				})
				.join("")
		);
	}

	function gatePill(gate) {
		const tone = {
			IN: ["#e8f1fb", "#1f6fd1"],
			REPAIR: ["#fde7ef", "#8f1d49"],
			RELEASE: ["#eef1f4", "#3d4b59"],
			OUT: ["#fff1e7", "#c2410c"],
		};
		const pair = tone[gate] || ["#eef1f4", "#3d4b59"];
		return `<span class="ec-pill" style="background:${pair[0]};color:${pair[1]}">${esc(
			gate || "-"
		)}</span>`;
	}

	function renderRowCells(r) {
		const cells = {
			job: () => `<div class="full" data-l="Job">
				<div class="ec-mono" style="font-weight:600;">${esc(r.job || "-")}</div>
				${r.detail_extra ? `<div class="ec-sub">${esc(r.detail_extra)}</div>` : ""}
			</div>`,
			gate: () => `<div data-l="Gate">${gatePill(r.gate)}</div>`,
			status: () =>
				`<div data-l="Status"><span class="ec-pill" style="background:${esc(
					r.pill_bg
				)};color:${esc(r.pill_fg)}">${esc(r.status_label || "-")}</span></div>`,
			ref: () => `<div data-l="Source" class="ec-mono">${esc(r.ref || "-")}</div>`,
			party: () =>
				`<div data-l="Line">${esc(r.party || "-")}${
					r.party_extra ? `<div class="ec-sub">${esc(r.party_extra)}</div>` : ""
				}</div>`,
			yard: () => `<div data-l="Yard">${esc(r.yard || "-")}</div>`,
			when: () =>
				`<div data-l="When">${esc(
					r.when_fmt || "-"
				)}<div class="ec-sub" style="color:${esc(r.days_color || "#5b6770")}">${esc(
					r.when_label || ""
				)}${r.days_label ? " · " + esc(r.days_label) : ""}</div></div>`,
			detail: () =>
				`<div data-l="Size / Balance">${esc(r.detail || "-")}${
					r.detail_extra ? `<div class="ec-sub">${esc(r.detail_extra)}</div>` : ""
				}</div>`,
			vessel: () =>
				`<div data-l="Vessel">${esc(r.vessel || "-")}${
					r.voyage ? `<div class="ec-sub">${esc(r.voyage)}</div>` : ""
				}</div>`,
			actions: () => {
				let label = "";
				let act = "";
				if (r.kind === "need_in") {
					label = __("Create IN");
					act = "create-in";
				} else if (r.kind === "repair") {
					label = __("Repair");
					act = "repair";
				} else if (r.kind === "need_release") {
					label = __("Create Release");
					act = "create-release";
				} else if (r.kind === "need_out") {
					label = __("Create OUT");
					act = "create-out";
				}
				if (!act) return `<div class="full ec-actions" data-l="Actions"></div>`;
				return `<div class="full ec-actions" data-l="Actions"><button type="button" class="ec-btn ec-btn-sm ec-btn-primary ec-act" data-act="${act}" data-id="${esc(
					r.id
				)}">${label}</button></div>`;
			},
		};
		return getActiveColumns()
			.map((c) => (cells[c.key] ? cells[c.key]() : ""))
			.join("");
	}

	function filterRows(allRows) {
		let rows = allRows || [];
		if (currentFilter === "need_in") return rows.filter((r) => r.kind === "need_in");
		if (currentFilter === "repair") return rows.filter((r) => r.kind === "repair");
		if (currentFilter === "need_release") return rows.filter((r) => r.kind === "need_release");
		if (currentFilter === "need_out") return rows.filter((r) => r.kind === "need_out");
		return rows;
	}

	function pageRows(rows) {
		if (!rowLimit || rowLimit <= 0 || rows.length <= rowLimit) return rows;
		return rows.slice(0, rowLimit);
	}

	function updatePaging(filteredLen) {
		const $p = $("#ec-paging");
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
							`<button type="button" class="ec-btn ec-btn-sm btn-paging ${
								pageCount === v && rowLimit > 0 ? "ec-btn-info" : ""
							}" data-value="${v}">${v}</button>`
					).join("")}
				</div>
				<span class="text-muted" style="margin-left:10px;">${__("Showing {0} of {1}", [
					shown,
					filteredLen,
				])}</span>
			</div>
			<div class="level-right">
				<button type="button" class="ec-btn ec-btn-sm btn-more" style="${
					hasMore ? "" : "display:none;"
				}">${__("Show More")}</button>
				<button type="button" class="ec-btn ec-btn-sm btn-show-all" style="${
					hasMore ? "margin-left:8px;" : "display:none;"
				}">${__("Show All")}</button>
			</div>
		`);
		$p.show();
	}

	function renderView(data) {
		let k = data.kpis || {};
		let allRows = data.rows || [];
		let filtered = filterRows(allRows);
		let rows = pageRows(filtered);
		const cnt = {
			all: allRows.length,
			need_in: allRows.filter((r) => r.kind === "need_in").length,
			repair: allRows.filter((r) => r.kind === "repair").length,
			need_release: allRows.filter((r) => r.kind === "need_release").length,
			need_out: allRows.filter((r) => r.kind === "need_out").length,
		};
		$("#ec-kpis-container").html(
			kpiCard("Open Jobs", k.total || 0, "", "", "all") +
				kpiCard("Need IN", k.need_in || 0, "#7a4b00", "", "need_in") +
				kpiCard("Repair", k.repair || 0, "#8f1d49", "", "repair") +
				kpiCard("Need Release", k.need_release || 0, "#1f6fd1", "", "need_release") +
				kpiCard("Need OUT", k.need_out || 0, "#c2410c", "", "need_out")
		);
		const tab = (key, label, n) =>
			`<button class="ec-btn ec-tab-btn ${
				currentFilter === key ? "ec-btn-primary" : ""
			}" data-tab="${key}">${label} (${n})</button>`;
		$("#ec-tab-group").html(
			tab("all", "All", cnt.all) +
				tab("need_in", "Need IN", cnt.need_in) +
				tab("repair", "Repair", cnt.repair) +
				tab("need_release", "Need Release", cnt.need_release) +
				tab("need_out", "Need OUT", cnt.need_out)
		);
		renderGridHeader();
		updatePaging(filtered.length);
		const note = cint(data.truncated)
			? `<div class="ec-empty" style="padding:8px 12px;text-align:left;">${__(
					"Showing the first 2500 open jobs. Narrow the line, yard, or search to see the rest."
			  )}</div>`
			: "";
		if (!rows.length) {
			$("#ec-rows-container").html(
				note + `<div class="ec-empty">${__("No open gate work matches the filter.")}</div>`
			);
			applyGridTemplate();
			return;
		}
		$("#ec-rows-container").html(
			note + rows.map((r) => `<div class="ec-grid-row">${renderRowCells(r)}</div>`).join("")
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
			line: lineControl ? lineControl.get_value() : "",
			yard: yardControl ? yardControl.get_value() : "",
			search_term: $("#ec-f-search").val(),
			kind: currentFilter,
		};
		const url = frappe.urllib.get_full_url(
			"/api/method/fleeto.fleeto.page.eir_controller.eir_controller.export_eir_ops_excel?" +
				$.param(args)
		);
		window.open(url);
	}

	function confirmRelease(row) {
		const inbound = row.inbound_entry || row.ref;
		frappe.confirm(
			__("Create and submit a Release Order for received containers on {0}?", [inbound]),
			() => {
				frappe.call({
					method: "fleeto.fleeto.page.eir_controller.eir_controller.create_and_submit_release_from_inbound",
					args: { inbound_entry: inbound },
					freeze: true,
					freeze_message: __("Submitting Release Order..."),
					callback(r) {
						if (!r.message || !r.message.name) return;
						frappe.show_alert({
							message: __("Release Order {0} submitted", [r.message.name]),
							indicator: "green",
						});
						fetchData();
					},
				});
			}
		);
	}

	function openRepairDialog(row) {
		frappe.call({
			method: "fleeto.fleeto.page.eir_controller.eir_controller.get_repair_work",
			args: { eir: row.eir },
			freeze: true,
			callback(r) {
				const work = r.message || {};
				const items = work.items || [];
				if (!items.length) {
					frappe.msgprint(__("This IN EIR has no damage lines to repair."));
					return;
				}
				const idx_options = items.map((item) => String(item.idx)).join("\n");
				const dialog = new frappe.ui.Dialog({
					title: __("Repair") + " - " + (work.container_number || row.job || ""),
					size: "large",
					fields: [
						{
							fieldname: "parts_warehouse",
							label: __("Parts Warehouse"),
							fieldtype: "Link",
							options: "Warehouse",
							default: work.parts_warehouse || row.yard || "",
							get_query: () => ({ filters: { is_group: 0 } }),
						},
						{ fieldtype: "Section Break", label: __("Damage") },
						{
							fieldname: "items",
							fieldtype: "Table",
							cannot_add_rows: true,
							cannot_delete_rows: true,
							in_place_edit: true,
							data: items.map((item) => ({
								idx: item.idx,
								location: item.location || "",
								damage_type: item.damage_type || "",
								hours: item.hours || 0,
							})),
							fields: [
								{
									fieldname: "idx",
									label: __("No."),
									fieldtype: "Int",
									read_only: 1,
									in_list_view: 1,
									columns: 1,
								},
								{
									fieldname: "location",
									label: __("Location"),
									fieldtype: "Data",
									read_only: 1,
									in_list_view: 1,
									columns: 3,
								},
								{
									fieldname: "damage_type",
									label: __("Damage"),
									fieldtype: "Data",
									read_only: 1,
									in_list_view: 1,
									columns: 3,
								},
								{
									fieldname: "hours",
									label: __("Hours"),
									fieldtype: "Float",
									in_list_view: 1,
									columns: 2,
								},
							],
						},
						{ fieldtype: "Section Break", label: __("Parts") },
						{
							fieldname: "parts",
							fieldtype: "Table",
							in_place_edit: true,
							data: (work.parts || []).map((part) => ({
								repair_item_idx: part.repair_item_idx,
								item_code: part.item_code,
								qty: part.qty || 1,
							})),
							fields: [
								{
									fieldname: "repair_item_idx",
									label: __("Damage No."),
									fieldtype: "Select",
									options: idx_options,
									in_list_view: 1,
									reqd: 1,
									columns: 2,
								},
								{
									fieldname: "item_code",
									label: __("Item"),
									fieldtype: "Link",
									options: "Item",
									in_list_view: 1,
									columns: 4,
									get_query: () => ({
										filters: { is_stock_item: 1, disabled: 0 },
									}),
								},
								{
									fieldname: "qty",
									label: __("Qty"),
									fieldtype: "Float",
									in_list_view: 1,
									default: 1,
									columns: 2,
								},
							],
						},
					],
					primary_action_label: __("Complete Repair"),
					primary_action(values) {
						const item_grid = dialog.fields_dict.items.grid;
						const part_grid = dialog.fields_dict.parts.grid;
						const item_rows =
							(item_grid.get_data ? item_grid.get_data() : values.items) || [];
						const part_rows =
							(part_grid.get_data ? part_grid.get_data() : values.parts) || [];
						dialog.hide();
						frappe.call({
							method: "fleeto.fleeto.page.eir_controller.eir_controller.complete_container_repair",
							args: {
								eir: row.eir,
								parts_warehouse: values.parts_warehouse || "",
								items: item_rows.map((item) => ({
									idx: item.idx,
									hours: item.hours || 0,
								})),
								parts: part_rows
									.filter((part) => (part.item_code || "").trim())
									.map((part) => ({
										repair_item_idx: part.repair_item_idx,
										item_code: part.item_code,
										qty: part.qty || 1,
									})),
							},
							freeze: true,
							freeze_message: __("Submitting repair..."),
							callback(res) {
								if (!res.message || !res.message.name) return;
								frappe.show_alert({
									message: __("Repair {0} submitted", [res.message.name]),
									indicator: "green",
								});
								fetchData();
							},
						});
					},
				});
				dialog.show();
			},
		});
	}

	function openCreateOutDialog(row) {
		frappe.call({
			method: "fleeto.fleeto.page.eir_controller.eir_controller.get_out_options",
			args: {
				container: row.job,
				inbound_entry: row.inbound_entry || row.ref,
			},
			freeze: true,
			callback(r) {
				const options = r.message || {};
				const orders = options.release_orders || [];
				if (!orders.length) {
					frappe.msgprint(
						__("No submitted Release Order has balance for this container size.")
					);
					return;
				}
				const order_options = orders
					.map((order) => order.name)
					.filter(Boolean)
					.join("\n");
				const by_name = {};
				orders.forEach((order) => {
					by_name[order.name] = order;
				});
				const dialog = new frappe.ui.Dialog({
					title: __("Create OUT") + " - " + (options.container_number || row.job || ""),
					fields: [
						{
							fieldname: "container_number",
							label: __("Container"),
							fieldtype: "Data",
							read_only: 1,
							default: options.container_number || row.job,
						},
						{
							fieldname: "container_type",
							label: __("Size"),
							fieldtype: "Data",
							read_only: 1,
							default: options.container_type || row.detail || "",
						},
						{ fieldtype: "Column Break" },
						{
							fieldname: "yard",
							label: __("Yard"),
							fieldtype: "Data",
							read_only: 1,
							default: options.yard || row.yard || "",
						},
						{
							fieldname: "customer",
							label: __("Customer"),
							fieldtype: "Data",
							read_only: 1,
							default: options.customer || row.customer || "",
						},
						{ fieldtype: "Section Break", label: __("Gate Out") },
						{
							fieldname: "release_order",
							label: __("Release Order"),
							fieldtype: "Select",
							options: order_options,
							reqd: 1,
							default: options.release_order || orders[0].name,
							onchange() {
								const chosen = by_name[dialog.get_value("release_order")];
								const yard = (dialog.get_value("yard") || "").trim();
								if (!chosen) return;
								const destination = (chosen.destination || "").trim();
								if (destination && destination !== yard) {
									dialog.set_value("destination", destination);
								}
							},
						},
						{
							fieldname: "destination",
							label: __("Destination"),
							fieldtype: "Link",
							options: "Warehouse",
							default: options.destination || "",
							get_query: () => ({ filters: { is_group: 0 } }),
						},
						{
							fieldname: "gate_out_time",
							label: __("Gate Out Time"),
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
					],
					primary_action_label: __("Create & Submit"),
					primary_action(values) {
						dialog.hide();
						frappe.call({
							method: "fleeto.fleeto.page.eir_controller.eir_controller.submit_out_from_controller",
							args: {
								container: options.container_number || row.job,
								inbound_entry: row.inbound_entry || row.ref,
								release_order: values.release_order,
								yard: values.yard || options.yard || "",
								destination: values.destination || "",
								gate_out_time: values.gate_out_time || "",
								transporter: values.transporter || "",
								vehicle: values.vehicle || "",
								driver: values.driver || "",
							},
							freeze: true,
							freeze_message: __("Submitting OUT EIR..."),
							callback(res) {
								if (!res.message || !res.message.name) return;
								frappe.show_alert({
									message: __("OUT EIR {0} submitted", [res.message.name]),
									indicator: "green",
								});
								fetchData();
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

	function openCreateInEirDialog(row) {
		const inbound_entry = row.inbound_entry || row.ref;
		const prefer = (row.job || "").trim();
		frappe.call({
			method: "fleeto.fleeto.doctype.inbound_entry.inbound_entry.get_selectable_containers",
			args: { inbound_entry },
			freeze: true,
			callback(r) {
				const result = r.message || {};
				const containers = result.containers || [];
				if (!containers.length && !prefer) {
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
				const location_options = "\n" + DAMAGE_LOCATIONS.join("\n");
				const type_options = "\n" + DAMAGE_TYPES.join("\n");
				const table_data = containers.map((item) => ({
					container_number: item.container_number,
					size: item.size || "",
				}));
				if (
					prefer &&
					!table_data.some(
						(item) =>
							(item.container_number || "").toUpperCase() === prefer.toUpperCase()
					)
				) {
					table_data.unshift({ container_number: prefer, size: row.detail || "" });
				}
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
							label: __("Containers ({0})", [table_data.length]),
						},
						{ fieldname: "container_toolbar", fieldtype: "HTML" },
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
							.map((item) => (item.container_number || "").trim())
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
							.map((item) => ({
								location: (item.location || "").trim(),
								damage_type: (item.damage_type || "").trim(),
								notes: (item.notes || "").trim(),
								photo: (item.photo || "").trim(),
							}))
							.filter(
								(item) =>
									item.location || item.damage_type || item.notes || item.photo
							);
						if (condition === "Damaged" && !damage_details.length) {
							frappe.msgprint(
								__("Add at least one damage line when Condition is Damaged.")
							);
							return;
						}
						dialog.hide();
						frappe.call({
							method: "fleeto.fleeto.page.eir_controller.eir_controller.submit_in_from_controller",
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
								fetchData();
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
							<button type="button" class="btn btn-xs btn-default ec-select-all">${__("Select all")}</button>
							<button type="button" class="btn btn-xs btn-default ec-select-none" style="margin-left:4px;">${__(
								"Clear"
							)}</button>
						</span>
					</div>
				`);
				const set_checked = (checked, only) => {
					const grid = dialog.fields_dict.containers.grid;
					(grid.grid_rows || []).forEach((grid_row) => {
						const number = (
							(grid_row.doc && grid_row.doc.container_number) ||
							""
						).trim();
						const on = only ? number.toUpperCase() === only.toUpperCase() : checked;
						grid_row.select(on);
						if (grid_row.refresh_check) grid_row.refresh_check();
					});
				};
				dialog.fields_dict.container_toolbar.$wrapper
					.find(".ec-select-all")
					.on("click", () => set_checked(true));
				dialog.fields_dict.container_toolbar.$wrapper
					.find(".ec-select-none")
					.on("click", () => set_checked(false));
				dialog.show();
				dialog.$wrapper.find(".modal-dialog").css("max-width", "820px");
				setTimeout(() => set_checked(false, prefer), 0);
			},
		});
	}

	function startLiveRefresh() {
		if (refreshTimer) clearInterval(refreshTimer);
		refreshTimer = setInterval(function () {
			if (!document.body.contains(wrapper)) {
				clearInterval(refreshTimer);
				return;
			}
			if (isLive && $(wrapper).is(":visible")) fetchData();
		}, 30000);
	}

	initLayout();
	updateLiveStatusUI();
	fetchData();
	startLiveRefresh();

	$(wrapper).on("remove", function () {
		if (refreshTimer) clearInterval(refreshTimer);
		$(document).off("click.ecCols");
	});
};
