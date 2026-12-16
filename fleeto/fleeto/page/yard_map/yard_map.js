frappe.pages["yard-map"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Yard Map"),
		single_column: true,
	});

	page.add_field({
		fieldname: "yard",
		label: __("Yard"),
		fieldtype: "Link",
		options: "Warehouse",
		get_query() {
			return { filters: { is_group: 0 } };
		},
		change() {
			load_yard_map(page);
		},
	});
	page.add_field({
		fieldname: "block",
		label: __("Block"),
		fieldtype: "Select",
		options: "\n",
		change() {
			if (page._ym_setting_block) {
				return;
			}
			render_yard_map(page, page.yard_map_payload);
			highlight_container(page);
		},
	});
	page.add_field({
		fieldname: "container",
		label: __("Find container"),
		fieldtype: "Data",
		change() {
			highlight_container(page);
		},
	});

	page.main.addClass("yard-map-page");
	page.main.find("#yard-map-style").remove();
	page.main.append(yard_map_style());
	page.main.append(`<div class="ym-root"></div>`);
	page.yard_map_payload = null;
	render_yard_map(page, null);
};

function load_yard_map(page) {
	const yard = page.fields_dict.yard.get_value();
	if (!yard) {
		page.yard_map_payload = null;
		set_block_options(page, []);
		render_yard_map(page, null);
		return;
	}
	frappe.call({
		method: "fleeto.fleeto.page.yard_map.yard_map.get_yard_map",
		args: { yard },
		freeze: true,
		callback(r) {
			page.yard_map_payload = r.message || { blocks: [], occupied: [], unslotted: [] };
			set_block_options(page, page.yard_map_payload.blocks || []);
			render_yard_map(page, page.yard_map_payload);
			highlight_container(page);
		},
	});
}

function render_yard_map(page, data) {
	const root = page.main.find(".ym-root");
	if (!data) {
		root.html(`<div class="ym-empty">${__("Choose a yard to see its slots.")}</div>`);
		return;
	}
	const selected = ((page.fields_dict.block && page.fields_dict.block.get_value()) || "").trim();
	const blocks = (data.blocks || []).filter((block) => !selected || (block.block_code || block.name) === selected);
	const block_names = {};
	blocks.forEach((block) => {
		block_names[block.name] = true;
	});
	const occupied = (data.occupied || []).filter((row) => !selected || block_names[row.yard_block]);
	const unslotted = selected ? [] : data.unslotted || [];
	const bay_limits = {};
	blocks.forEach((block) => {
		bay_limits[block.name] = cint(block.bay_count);
	});
	const by_slot = build_slot_index(occupied, bay_limits);
	let capacity = 0;
	blocks.forEach((block) => {
		capacity += cint(block.row_count) * cint(block.bay_count) * Math.max(cint(block.max_tier), 1);
	});
	const used = Object.keys(by_slot).length;
	const free = Math.max(capacity - used, 0);
	const boards = blocks.length
		? blocks.map((block) => render_block(block, by_slot)).join("")
		: `<div class="ym-empty">${selected ? __("No block with that code.") : __("This yard has no blocks yet.")}</div>`;
	const loose = unslotted.length ? render_unslotted(unslotted) : "";

	root.html(`
		<div class="ym-stats">
			<div class="ym-stat ym-stat-free"><span>${free}</span><label>${__("Free slots")}</label></div>
			<div class="ym-stat ym-stat-busy"><span>${used}</span><label>${__("Occupied")}</label></div>
			<div class="ym-stat"><span>${unslotted.length}</span><label>${__("No slot")}</label></div>
		</div>
		<div class="ym-legend">
			<span class="ym-key"><i class="ym-swatch ym-swatch-free"></i>${__("Free")}</span>
			<span class="ym-key"><i class="ym-swatch ym-swatch-busy"></i>${__("Container in slot")}</span>
			<span class="ym-key"><i class="ym-swatch ym-swatch-conflict"></i>${__("Conflict")}</span>
		</div>
		${boards}
		${loose}
	`);
	root.find(".ym-busy, .ym-loose, .ym-conflict-line").on("click", function () {
		const name = $(this).attr("data-eir");
		if (name) {
			frappe.set_route("Form", "EIR", name);
		}
	});
}

function set_block_options(page, blocks) {
	const field = page.fields_dict.block;
	if (!field) {
		return;
	}
	const codes = [];
	(blocks || []).forEach((block) => {
		const code = block.block_code || block.name;
		if (code && !codes.includes(code)) {
			codes.push(code);
		}
	});
	const current = (field.get_value() || "").trim();
	page._ym_setting_block = true;
	field.df.options = `\n${codes.join("\n")}`;
	field.refresh();
	field.set_value(current && codes.includes(current) ? current : "");
	page._ym_setting_block = false;
}

function render_block(block, by_slot) {
	const rows = Math.max(cint(block.row_count), 0);
	const bays = Math.max(cint(block.bay_count), 0);
	const tiers = Math.max(cint(block.max_tier), 1);
	const code = block.block_code || block.name;
	let head = `<div class="ym-corner"></div>`;
	for (let bay = 1; bay <= bays; bay += 1) {
		head += `<div class="ym-colhead">${__("Bay")} ${bay}</div>`;
	}
	let body = "";
	for (let row = 1; row <= rows; row += 1) {
		body += `<div class="ym-rowhead">${__("Row")} ${row}</div>`;
		for (let bay = 1; bay <= bays; bay += 1) {
			let stack = "";
			for (let tier = tiers; tier >= 1; tier -= 1) {
				const cell = by_slot[slot_key(block.name, row, bay, tier)];
				const code_text = slot_code(code, row, bay, tier, rows, bays);
				stack += render_tier_chip(cell, tier, code_text);
			}
			body += `<div class="ym-cell"><div class="ym-stack">${stack}</div></div>`;
		}
	}
	return `<section class="ym-block">
		<header class="ym-block-head">
			<strong>${frappe.utils.escape_html(code)}</strong>
			<span>${__("{0} rows, {1} bays, tier {2}", [rows, bays, tiers])}</span>
		</header>
		<div class="ym-scroll">
			<div class="ym-grid" style="grid-template-columns: 72px repeat(${bays}, minmax(92px, 1fr));">
				${head}${body}
			</div>
		</div>
	</section>`;
}

function render_unslotted(rows) {
	const items = rows
		.map((row) => {
			const label = frappe.utils.escape_html(row.container_number || row.name);
			const extra = frappe.utils.escape_html(row.customer || "");
			return `<button type="button" class="ym-loose" data-eir="${frappe.utils.escape_html(
				row.name
			)}" data-container="${label}">${label}${extra ? `<small>${extra}</small>` : ""}</button>`;
		})
		.join("");
	return `<section class="ym-block">
		<header class="ym-block-head"><strong>${__("In the yard, no slot")}</strong></header>
		<div class="ym-loose-list">${items}</div>
	</section>`;
}

function highlight_container(page) {
	const root = page.main.find(".ym-root");
	const query = ((page.fields_dict.container && page.fields_dict.container.get_value()) || "").trim().toLowerCase();
	root.find(".ym-hit").removeClass("ym-hit");
	if (!query) {
		return;
	}
	const hits = root.find("[data-container]").filter(function () {
		return ($(this).attr("data-container") || "").toLowerCase().includes(query);
	});
	hits.addClass("ym-hit");
	if (hits.length) {
		hits.get(0).scrollIntoView({ behavior: "smooth", block: "center", inline: "center" });
	}
}

function build_slot_index(occupied, bay_limits) {
	const homes = {};
	occupied.forEach((row) => {
		const key = slot_key(row.yard_block, row.yard_row, row.yard_bay, row.yard_tier);
		if (!homes[key]) {
			homes[key] = [];
		}
		homes[key].push(row);
	});
	const by_slot = {};
	Object.keys(homes).forEach((key) => {
		by_slot[key] = empty_slot_cell();
		by_slot[key].items = homes[key].slice();
	});
	const spans = [];
	const overlaps = [];
	const spills = [];
	occupied.forEach((row) => {
		const span =
			cint(row.bay_span) || (String(row.container_type || "").toUpperCase().startsWith("40") ? 2 : 1);
		if (span < 2) {
			return;
		}
		const next_bay = cint(row.yard_bay) + 1;
		if (next_bay > (bay_limits[row.yard_block] || 0)) {
			return;
		}
		const own_key = slot_key(row.yard_block, row.yard_row, row.yard_bay, row.yard_tier);
		const next_key = slot_key(row.yard_block, row.yard_row, next_bay, row.yard_tier);
		const next_homes = (homes[next_key] || []).filter((item) => item.name !== row.name);
		if (next_homes.length) {
			overlaps.push({ row, own_key, next_key });
		} else if ((homes[own_key] || []).length === 1) {
			spans.push({ row, own_key, next_key });
		} else {
			spills.push({ row, own_key, next_key });
		}
	});
	spans.forEach((entry) => {
		const own = by_slot[entry.own_key];
		if (!by_slot[entry.next_key]) {
			by_slot[entry.next_key] = empty_slot_cell();
		}
		const next = by_slot[entry.next_key];
		own.span_role = "left";
		own.span_row = entry.row;
		next.span_role = "right";
		next.span_row = entry.row;
	});
	overlaps.forEach((entry) => {
		const own = by_slot[entry.own_key];
		if (!by_slot[entry.next_key]) {
			by_slot[entry.next_key] = empty_slot_cell();
		}
		const next = by_slot[entry.next_key];
		own.conflict = true;
		next.conflict = true;
		push_slot_item(next, entry.row);
	});
	spills.forEach((entry) => {
		if (!by_slot[entry.next_key]) {
			by_slot[entry.next_key] = empty_slot_cell();
		}
		push_slot_item(by_slot[entry.next_key], entry.row);
	});
	Object.keys(by_slot).forEach((key) => {
		if (by_slot[key].items.length > 1) {
			by_slot[key].conflict = true;
		}
	});
	return by_slot;
}

function empty_slot_cell() {
	return { items: [], conflict: false, span_role: "", span_row: null };
}

function push_slot_item(cell, row) {
	if (!cell.items.some((item) => item.name === row.name)) {
		cell.items.push(row);
	}
}

function render_tier_chip(cell, tier, code_text) {
	if (!cell || (!cell.items.length && !cell.span_row)) {
		return `<div class="ym-chip ym-free" title="${frappe.utils.escape_html(
			code_text
		)}"><span class="ym-tier">${tier}</span></div>`;
	}
	if (cell.span_role === "right" && cell.span_row && !cell.items.length) {
		return render_span_chip(cell.span_row, tier, code_text, " ym-span-right");
	}
	if (cell.span_role === "left" && cell.span_row && !cell.conflict) {
		return render_span_chip(cell.span_row, tier, code_text, " ym-span-left");
	}
	if (cell.conflict || cell.items.length > 1) {
		return render_conflict_chip(cell.items, tier, code_text);
	}
	const row = cell.items[0];
	const label = frappe.utils.escape_html(row.container_number || "");
	return `<button type="button" class="ym-chip ym-busy" data-eir="${frappe.utils.escape_html(
		row.name
	)}" data-container="${label}" title="${slot_tip(
		row,
		code_text
	)}"><span class="ym-box">${label}</span><span class="ym-tier">${tier}</span></button>`;
}

function render_span_chip(row, tier, code_text, span_class) {
	const label = frappe.utils.escape_html(row.container_number || "");
	const type_label = frappe.utils.escape_html(row.container_type || "");
	const box = span_class.indexOf("ym-span-left") >= 0 ? [label, type_label].filter(Boolean).join(" - ") : "";
	const pad = span_class.indexOf("ym-span-left") >= 0 ? `<span class="ym-span-pad"></span>` : "";
	return `<button type="button" class="ym-chip ym-busy${span_class}" data-eir="${frappe.utils.escape_html(
		row.name
	)}" data-container="${label}" title="${slot_tip(
		row,
		code_text
	)}">${pad}<span class="ym-box">${box}</span><span class="ym-tier">${tier}</span></button>`;
}

function render_conflict_chip(items, tier, code_text) {
	const lines = items
		.map((row) => {
			const label = frappe.utils.escape_html(row.container_number || "");
			const type_label = frappe.utils.escape_html(row.container_type || "");
			const text = [label, type_label].filter(Boolean).join(" - ");
			return `<button type="button" class="ym-conflict-line" data-eir="${frappe.utils.escape_html(
				row.name
			)}" data-container="${label}">${text}</button>`;
		})
		.join("");
	const tip = frappe.utils.escape_html(
		items
			.map((row) => [row.container_number, row.container_type, row.yard_location || code_text].filter(Boolean).join(" - "))
			.join(" | ")
	);
	return `<div class="ym-chip ym-conflict" title="${tip}"><span class="ym-box">${lines}</span><span class="ym-conflict-tag">${__(
		"Conflict"
	)}</span><span class="ym-tier">${tier}</span></div>`;
}

function slot_tip(row, code_text) {
	return frappe.utils.escape_html(
		[row.container_number, row.customer, row.container_type, row.yard_location || code_text].filter(Boolean).join(" - ")
	);
}

function slot_key(block, row, bay, tier) {
	return `${block}|${cint(row)}|${cint(bay)}|${cint(tier)}`;
}

function slot_code(block, row, bay, tier, row_count, bay_count) {
	const row_width = Math.max(2, String(Math.max(row_count, 1)).length);
	const bay_width = Math.max(2, String(Math.max(bay_count, 1)).length);
	return `${block}-${String(row).padStart(row_width, "0")}-${String(bay).padStart(bay_width, "0")}-${tier}`;
}

function cint(value) {
	const number = parseInt(value, 10);
	return Number.isFinite(number) ? number : 0;
}

function yard_map_style() {
	return `<style id="yard-map-style">
		.yard-map-page .ym-root { padding-bottom: 24px; }
		.yard-map-page .ym-empty { padding: 28px 8px; color: var(--text-muted); }
		.yard-map-page .ym-stats { display: flex; gap: 12px; margin: 4px 0 12px; flex-wrap: wrap; }
		.yard-map-page .ym-stat {
			min-width: 120px; padding: 12px 14px; border: 1px solid var(--border-color);
			border-radius: 12px; background: var(--card-bg);
		}
		.yard-map-page .ym-stat span { display: block; font-size: 22px; font-weight: 700; line-height: 1.1; }
		.yard-map-page .ym-stat label { color: var(--text-muted); font-size: 12px; margin: 0; }
		.yard-map-page .ym-stat-free span { color: #137333; }
		.yard-map-page .ym-stat-busy span { color: #1d4ed8; }
		.yard-map-page .ym-legend {
			display: flex; align-items: center; gap: 16px; margin-bottom: 14px;
			color: var(--text-muted); font-size: 12px; flex-wrap: wrap;
		}
		.yard-map-page .ym-key { display: inline-flex; align-items: center; gap: 6px; }
		.yard-map-page .ym-swatch {
			width: 14px; height: 14px; border-radius: 4px; display: inline-block; flex: 0 0 14px;
		}
		.yard-map-page .ym-swatch-free { background: #e7f6ee; border: 1px dashed #8dcea8; }
		.yard-map-page .ym-swatch-busy { background: #1d4ed8; }
		.yard-map-page .ym-swatch-conflict {
			background: #9a3412; border: 2px solid #f59e0b; box-sizing: border-box;
		}
		.yard-map-page .ym-block {
			margin-bottom: 18px; border: 1px solid var(--border-color); border-radius: 14px;
			background: var(--card-bg); overflow: hidden;
		}
		.yard-map-page .ym-block-head {
			display: flex; justify-content: space-between; gap: 12px; padding: 12px 14px;
			border-bottom: 1px solid var(--border-color);
		}
		.yard-map-page .ym-block-head span { color: var(--text-muted); font-size: 12px; }
		.yard-map-page .ym-scroll { overflow: auto; padding: 12px; }
		.yard-map-page .ym-grid {
			--ym-gap: 8px; --ym-pad: 4px; display: grid; gap: var(--ym-gap); align-items: end;
		}
		.yard-map-page .ym-colhead, .yard-map-page .ym-rowhead {
			font-size: 11px; font-weight: 650; color: var(--text-muted);
		}
		.yard-map-page .ym-rowhead { align-self: center; }
		.yard-map-page .ym-cell { background: var(--control-bg); border-radius: 10px; padding: var(--ym-pad); }
		.yard-map-page .ym-stack { display: flex; flex-direction: column; gap: 4px; }
		.yard-map-page .ym-chip {
			display: flex; align-items: center; justify-content: space-between; gap: 6px;
			min-height: 28px; border-radius: 7px; padding: 3px 6px; border: 1px solid transparent;
			font-size: 11px; line-height: 1.2; text-align: left;
		}
		.yard-map-page .ym-free {
			background: #e7f6ee; color: #137333; border-style: dashed; border-color: #8dcea8;
		}
		.yard-map-page .ym-chip.ym-busy { background: #1d4ed8; color: #fff; cursor: pointer; width: 100%; }
		.yard-map-page .ym-chip.ym-conflict {
			background: #9a3412; color: #fff; border-color: #f59e0b;
			box-shadow: inset 0 0 0 1px #fbbf24; width: 100%;
		}
		.yard-map-page .ym-chip.ym-conflict .ym-box {
			display: flex; flex-direction: column; gap: 2px; white-space: normal; flex: 1; min-width: 0;
		}
		.yard-map-page .ym-conflict-line {
			display: block; width: 100%; margin: 0; padding: 0; border: 0; background: transparent;
			color: inherit; font: inherit; font-weight: 650; line-height: 1.2; text-align: left;
			cursor: pointer; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
		}
		.yard-map-page .ym-conflict-tag {
			flex: 0 0 auto; align-self: center; font-size: 9px; font-weight: 700;
			letter-spacing: 0.03em; text-transform: uppercase; background: #f59e0b; color: #1c1000;
			border-radius: 4px; padding: 1px 4px;
		}
		.yard-map-page .ym-chip.ym-busy.ym-span-left {
			position: relative; z-index: 1; display: grid;
			grid-template-columns: 1fr minmax(0, auto) 1fr; align-items: center;
			width: calc(200% + var(--ym-pad) + var(--ym-gap) + var(--ym-pad));
			margin-right: calc(-100% - var(--ym-pad) - var(--ym-gap) - var(--ym-pad));
			border-radius: 7px;
		}
		.yard-map-page .ym-chip.ym-busy.ym-span-left .ym-box { text-align: center; }
		.yard-map-page .ym-chip.ym-busy.ym-span-left .ym-tier { justify-self: end; }
		.yard-map-page .ym-chip.ym-busy.ym-span-right .ym-box,
		.yard-map-page .ym-chip.ym-busy.ym-span-right .ym-tier { visibility: hidden; }
		.yard-map-page .ym-box { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 650; }
		.yard-map-page .ym-tier { opacity: 0.8; font-size: 10px; }
		.yard-map-page .ym-hit { outline: 2px solid #f59e0b; outline-offset: 1px; }
		.yard-map-page .ym-loose-list { display: flex; flex-wrap: wrap; gap: 8px; padding: 12px; }
		.yard-map-page .ym-loose {
			border: 1px solid var(--border-color); background: var(--control-bg);
			border-radius: 10px; padding: 8px 10px; text-align: left;
		}
		.yard-map-page .ym-loose small { display: block; color: var(--text-muted); }
		[data-theme="dark"] .yard-map-page .ym-free { background: #143026; color: #8ee0b0; border-color: #2f6b4f; }
		[data-theme="dark"] .yard-map-page .ym-chip.ym-busy,
		[data-theme="dark"] .yard-map-page .ym-swatch-busy { background: #3b6fe8; }
		[data-theme="dark"] .yard-map-page .ym-chip.ym-conflict,
		[data-theme="dark"] .yard-map-page .ym-swatch-conflict { background: #7f1d1d; border-color: #fbbf24; }
		[data-theme="dark"] .yard-map-page .ym-swatch-free { background: #143026; border-color: #2f6b4f; }
		[data-theme="dark"] .yard-map-page .ym-stat-free span { color: #8ee0b0; }
		[data-theme="dark"] .yard-map-page .ym-stat-busy span { color: #93b4ff; }
	</style>`;
}
