frappe.provide("frappe.fleeto");

frappe.fleeto.format_yard_slot = function (block_code, row, bay, tier, row_count, bay_count) {
	const width = (count) => Math.max(2, String(Math.max(cint(count), 1)).length);
	return `${(block_code || "").trim().toUpperCase()}-${String(cint(row)).padStart(width(row_count), "0")}-${String(
		cint(bay)
	).padStart(width(bay_count), "0")}-${cint(tier)}`;
};

frappe.fleeto.bind_dialog_slot = function (dialog, get_container_type) {
	frappe.fleeto.bind_slot_fields(dialog, () => ({
		yard: (dialog.get_value("yard") || "").trim(),
		yard_block: dialog.get_value("yard_block"),
		yard_row: dialog.get_value("yard_row"),
		yard_bay: dialog.get_value("yard_bay"),
		yard_tier: dialog.get_value("yard_tier"),
		container_type: get_container_type ? get_container_type(dialog) : "",
		host: dialog,
		on_apply(slot) {
			dialog.set_value("yard_block", slot.yard_block);
			dialog.set_value("yard_row", slot.yard_row);
			dialog.set_value("yard_bay", slot.yard_bay);
			dialog.set_value("yard_tier", slot.yard_tier);
		},
	}));
};

frappe.fleeto.slot_type_from_rows = function (rows) {
	const sizes = (rows || []).map((row) => (row.size || row.container_type || "").trim()).filter(Boolean);
	if (sizes.some((size) => size.toUpperCase().startsWith("40"))) {
		return "40DC";
	}
	return sizes[0] || "20DC";
};

frappe.fleeto.bind_slot_fields = function (target, get_opts) {
	["yard_block", "yard_row", "yard_bay", "yard_tier"].forEach((fieldname) => {
		const field = target.fields_dict && target.fields_dict[fieldname];
		if (!field || !field.$wrapper || field.$wrapper.data("slot-dialog")) {
			return;
		}
		field.$wrapper.data("slot-dialog", 1);
		field.$wrapper.on("mousedown", (event) => {
			const opts = (get_opts && get_opts()) || null;
			if (opts && opts.locked) {
				event.preventDefault();
				event.stopPropagation();
				return;
			}
			if (!opts || !(opts.yard || "").trim()) {
				return;
			}
			if (opts.host && opts.host._yard_has_blocks === false) {
				return;
			}
			event.preventDefault();
			frappe.fleeto.open_yard_slot_dialog(opts);
		});
	});
};

frappe.fleeto.open_yard_slot_dialog = function (opts) {
	opts = opts || {};
	const yard = (opts.yard || "").trim();
	if (!yard) {
		return;
	}
	const host = opts.host || {};
	if (host._yard_slot_dialog) {
		host._slot_dialog_on_apply = opts.on_apply || null;
		host._slot_dialog_after_apply = opts.after_apply || null;
		host._yard_slot_dialog.show();
		if (typeof host._reload_yard_slot_suggestions === "function") {
			host._reload_yard_slot_suggestions(opts);
		}
		host._yard_slot_dialog.$wrapper.focus();
		return;
	}
	frappe.db
		.get_list("Yard Block", {
			filters: { yard },
			fields: ["name", "block_code", "row_count", "bay_count", "max_tier"],
			order_by: "block_code asc",
			limit: 200,
		})
		.then((blocks) => {
			host._yard_has_blocks = Boolean((blocks || []).length);
			if (!(blocks || []).length) {
				frappe.msgprint(__("No Yard Blocks for {0}.", [yard]));
				if (opts.on_empty) {
					opts.on_empty();
				}
				return;
			}
			frappe.fleeto._show_yard_slot_dialog(opts, blocks);
		})
		.catch(() => {
			host._yard_has_blocks = false;
			frappe.msgprint(__("Could not load Yard Blocks for {0}.", [yard]));
			if (opts.on_empty) {
				opts.on_empty();
			}
		});
};

frappe.fleeto._show_yard_slot_dialog = function (opts, blocks) {
	const host = opts.host || {};
	host._slot_dialog_on_apply = opts.on_apply || null;
	host._slot_dialog_after_apply = opts.after_apply || null;
	const yard = (opts.yard || "").trim();
	const container_type = (opts.container_type || "").trim();
	const span40 = container_type.toUpperCase().startsWith("40");
	let block_i = blocks.findIndex((block) => block.name === opts.yard_block);
	if (block_i < 0) {
		block_i = 0;
	}
	let row = Math.max(1, cint(opts.yard_row) || 1);
	let bay = Math.max(1, cint(opts.yard_bay) || 1);
	let tier = Math.max(1, cint(opts.yard_tier) || 1);
	let step = (opts.yard_block || "").trim() ? 1 : 0;
	let typed = "";
	let slot_check_seq = 0;
	let slot_warning = "";
	let checked_key = "";
	let slot_check_timer = null;
	let suggestions = [];
	let suggestions_loaded = false;

	const limits = () => {
		const block = blocks[block_i];
		const rows = Math.max(1, cint(block.row_count));
		const bays = Math.max(1, cint(block.bay_count));
		const tiers = Math.max(1, cint(block.max_tier));
		return { block, rows, bays, tiers, max_bay: span40 ? bays - 1 : bays };
	};
	const clamp = () => {
		const lim = limits();
		row = Math.min(Math.max(1, row), lim.rows);
		tier = Math.min(Math.max(1, tier), lim.tiers);
		if (lim.max_bay >= 1) {
			bay = Math.min(Math.max(1, bay), lim.max_bay);
		}
	};
	clamp();

	const dialog = new frappe.ui.Dialog({
		title: __("Yard slot"),
		fields: [{ fieldtype: "HTML", fieldname: "pad" }],
		primary_action_label: __("Set slot"),
		primary_action() {
			apply_slot();
		},
		secondary_action_label: __("Use suggestion"),
		secondary_action() {
			apply_top_suggestion();
		},
	});

	const jump_to_slot = (slot) => {
		const index = blocks.findIndex((block) => block.name === slot.yard_block);
		if (index < 0) {
			return false;
		}
		block_i = index;
		row = cint(slot.yard_row) || 1;
		bay = cint(slot.yard_bay) || 1;
		tier = cint(slot.yard_tier) || 1;
		step = 1;
		typed = "";
		slot_warning = "";
		checked_key = "";
		clamp();
		paint();
		return true;
	};

	const apply_top_suggestion = () => {
		if (!(suggestions || []).length) {
			frappe.show_alert({
				message: __("No free slot suggestion"),
				indicator: "orange",
			});
			return;
		}
		if (jump_to_slot(suggestions[0])) {
			apply_slot();
		}
	};

	const set_secondary_visible = (visible) => {
		const secondary = dialog.get_secondary_btn && dialog.get_secondary_btn();
		if (secondary && secondary.length) {
			if (visible) {
				secondary.show();
			} else {
				secondary.hide();
			}
		}
	};

	const apply_suggestion_payload = (payload) => {
		suggestions_loaded = true;
		payload = payload || {};
		suggestions = payload.suggestions || [];
		set_secondary_visible((suggestions || []).length > 0);
		if ((suggestions || []).length && !(opts.yard_block || "").trim()) {
			jump_to_slot(suggestions[0]);
			return;
		}
		paint();
	};

	const load_suggestions = (next_opts) => {
		const call_opts = next_opts || opts;
		suggestions_loaded = false;
		suggestions = [];
		set_secondary_visible(false);
		paint();
		frappe.call({
			method: "fleeto.fleeto.doctype.eir.eir.suggest_yard_slots",
			args: {
				yard: (call_opts.yard || yard || "").trim(),
				container_type: (call_opts.container_type || container_type || "").trim(),
				customer: call_opts.customer || opts.customer || "",
				preferred_block: call_opts.preferred_block || opts.preferred_block || "",
				exclude_eir: call_opts.eir || opts.eir || "",
				exclude_slots: call_opts.exclude_slots || opts.exclude_slots || [],
				limit: 5,
			},
			callback(r) {
				apply_suggestion_payload(r && r.message);
			},
			error() {
				apply_suggestion_payload({ suggestions: [] });
			},
		});
	};
	host._reload_yard_slot_suggestions = load_suggestions;

	const paint = () => {
		clamp();
		const lim = limits();
		const width = (count) => Math.max(2, String(Math.max(count, 1)).length);
		const code =
			lim.max_bay >= 1
				? `${lim.block.block_code}-${String(row).padStart(width(lim.rows), "0")}-${String(bay).padStart(
						width(lim.bays),
						"0"
				  )}-${tier}`
				: "";
		const cells = [
			{
				key: "block",
				label: __("Block"),
				value: lim.block.block_code || lim.block.name,
				range: "",
				n: 0,
				max: 0,
				wrap: true,
			},
			{
				key: "row",
				label: __("Row"),
				value: String(row),
				range: `1-${lim.rows}`,
				n: row,
				max: lim.rows,
			},
			{
				key: "bay",
				label: __("Bay"),
				value: lim.max_bay >= 1 ? String(bay) : "-",
				range: lim.max_bay >= 1 ? `1-${lim.max_bay}` : "",
				n: bay,
				max: lim.max_bay,
			},
			{
				key: "tier",
				label: __("Tier"),
				value: String(tier),
				range: `1-${lim.tiers}`,
				n: tier,
				max: lim.tiers,
			},
		];
		const steps = cells
			.map((cell, index) => {
				const active = index === step ? " is-active" : "";
				const up_off = cell.wrap || (cell.max >= 1 && cell.n < cell.max) ? "" : " disabled";
				const down_off = cell.wrap || (cell.max >= 1 && cell.n > 1) ? "" : " disabled";
				return `<div class="ys-step${active}" data-step="${index}">
					<span>${frappe.utils.escape_html(cell.label)}</span>
					<button type="button" class="ys-arrow ys-up" data-step="${index}"${up_off} aria-label="${frappe.utils.escape_html(
					__("Increase")
				)}">&#9650;</button>
					<strong>${frappe.utils.escape_html(cell.value)}</strong>
					<button type="button" class="ys-arrow ys-down" data-step="${index}"${down_off} aria-label="${frappe.utils.escape_html(
					__("Decrease")
				)}">&#9660;</button>
					<small>${frappe.utils.escape_html(cell.range)}</small>
				</div>`;
			})
			.join("");
		const slot_key = lim.max_bay >= 1 ? `${lim.block.name}|${row}|${bay}|${tier}|${container_type}` : "";
		if (slot_key !== checked_key) {
			slot_warning = "";
		}
		const used = slot_key && slot_key === checked_key ? slot_warning : "";
		const note = span40 ? __("A 40ft container also takes the next bay.") : "";
		const blocked = lim.max_bay < 1 ? __("This block cannot take a 40ft container.") : "";
		let suggest_html = "";
		if (!suggestions_loaded) {
			suggest_html = `<div class="ys-suggest"><p class="ys-suggest-title">${__("Loading suggestions...")}</p></div>`;
		} else if ((suggestions || []).length) {
			const items = suggestions
				.slice(0, 5)
				.map((slot, index) => {
					const why = (slot.reasons || []).slice(0, 2).join(" - ");
					return `<button type="button" class="ys-suggest-item" data-index="${index}">
						<span><strong>${frappe.utils.escape_html(slot.yard_location || "")}</strong>
						${why ? `<br><small>${frappe.utils.escape_html(why)}</small>` : ""}</span>
						<small>${__("Use")}</small>
					</button>`;
				})
				.join("");
			suggest_html = `<div class="ys-suggest">
				<p class="ys-suggest-title">${__("Suggested free slots")}</p>
				<div class="ys-suggest-list">${items}</div>
			</div>`;
		} else {
			suggest_html = `<div class="ys-suggest"><p class="ys-suggest-title">${__(
				"No free slot suggestions"
			)}</p></div>`;
		}
		dialog.fields_dict.pad.$wrapper.html(`
			<style>
				.ys-pad { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }
				.ys-step {
					display: flex; flex-direction: column; align-items: center; gap: 2px;
					min-height: 120px; padding: 8px 8px 10px; border-radius: 14px; border: 1px solid var(--border-color);
					background: var(--control-bg); text-align: center; cursor: pointer;
				}
				.ys-step span, .ys-step small { color: var(--text-muted); font-size: 12px; }
				.ys-step strong { font-size: 28px; line-height: 1.1; font-weight: 700; }
				.ys-step.is-active { border-color: #1d4ed8; box-shadow: 0 0 0 3px rgba(29, 78, 216, 0.18); }
				.ys-arrow {
					width: 100%; border: 0; background: transparent; color: #64748b;
					font-size: 11px; line-height: 1; padding: 5px 0; border-radius: 8px; cursor: pointer;
				}
				.ys-arrow:hover:not(:disabled) { background: rgba(15, 23, 42, 0.06); color: #0f172a; }
				.ys-arrow:disabled { opacity: 0.28; cursor: default; }
				.ys-code { margin: 14px 0 6px; font-size: 18px; font-weight: 700; letter-spacing: 0.04em; }
				.ys-code.is-used { color: #b45309; }
				.ys-help, .ys-note { color: var(--text-muted); font-size: 12px; margin: 0; }
				.ys-note { color: #b45309; margin-top: 6px; }
				.ys-used { color: #b45309; font-size: 13px; font-weight: 600; margin: 8px 0 0; }
				.ys-suggest { margin: 0 0 12px; }
				.ys-suggest-title { font-size: 12px; color: var(--text-muted); margin: 0 0 6px; }
				.ys-suggest-list { display: flex; flex-direction: column; gap: 4px; max-height: 160px; overflow: auto; }
				.ys-suggest-item {
					display: flex; justify-content: space-between; gap: 8px; align-items: center;
					width: 100%; border: 1px solid var(--border-color); border-radius: 8px;
					background: var(--control-bg); padding: 6px 10px; cursor: pointer; text-align: left;
				}
				.ys-suggest-item:hover { border-color: #1d4ed8; }
				.ys-suggest-item strong { font-size: 13px; }
				.ys-suggest-item small { color: var(--text-muted); font-size: 11px; }
			</style>
			${suggest_html}
			<div class="ys-pad">${steps}</div>
			<div class="ys-code${used ? " is-used" : ""}">${frappe.utils.escape_html(code || "-")}</div>
			<p class="ys-help">${__("Arrows change the value. Click a box to select it. Type a number, then Enter.")}</p>
			${used ? `<p class="ys-used">${frappe.utils.escape_html(used)}</p>` : ""}
			${note ? `<p class="ys-note">${frappe.utils.escape_html(note)}</p>` : ""}
			${blocked ? `<p class="ys-note">${frappe.utils.escape_html(blocked)}</p>` : ""}
		`);
		dialog.fields_dict.pad.$wrapper.find(".ys-up, .ys-down").on("click", function (event) {
			event.preventDefault();
			event.stopPropagation();
			if ($(this).prop("disabled")) {
				return;
			}
			step = cint($(this).attr("data-step"));
			bump($(this).hasClass("ys-up") ? 1 : -1);
			paint();
		});
		dialog.fields_dict.pad.$wrapper.find(".ys-step").on("click", function () {
			step = cint($(this).attr("data-step"));
			typed = "";
			paint();
		});
		dialog.fields_dict.pad.$wrapper.find(".ys-suggest-item").on("click", function (event) {
			event.preventDefault();
			const index = cint($(this).attr("data-index"));
			const slot = suggestions[index];
			if (slot) {
				jump_to_slot(slot);
			}
		});
		if (slot_key && slot_key !== checked_key) {
			schedule_slot_check(slot_key, lim);
		}
	};

	const schedule_slot_check = (slot_key, lim) => {
		if (slot_check_timer) {
			clearTimeout(slot_check_timer);
		}
		slot_check_timer = setTimeout(() => {
			const seq = ++slot_check_seq;
			frappe.call({
				method: "fleeto.fleeto.doctype.eir.eir.yard_slot_in_use",
				args: {
					yard,
					yard_block: lim.block.name,
					yard_row: row,
					yard_bay: bay,
					yard_tier: tier,
					container_type,
					eir: opts.eir || "",
					exclude_slots: opts.exclude_slots || [],
				},
				callback(r) {
					if (seq !== slot_check_seq || host._yard_slot_dialog !== dialog) {
						return;
					}
					checked_key = slot_key;
					const message = (r.message && r.message.message) || "";
					if (message === slot_warning) {
						return;
					}
					slot_warning = message;
					paint();
				},
			});
		}, 180);
	};

	const bump = (delta) => {
		typed = "";
		if (step === 0) {
			block_i = (block_i + delta + blocks.length) % blocks.length;
			clamp();
			return;
		}
		const lim = limits();
		if (step === 1) {
			row = Math.min(lim.rows, Math.max(1, row + delta));
		} else if (step === 2 && lim.max_bay >= 1) {
			bay = Math.min(lim.max_bay, Math.max(1, bay + delta));
		} else if (step === 3) {
			tier = Math.min(lim.tiers, Math.max(1, tier + delta));
		}
	};

	const type_number = (key) => {
		const lim = limits();
		const max = step === 1 ? lim.rows : step === 2 ? lim.max_bay : lim.tiers;
		if (max < 1) {
			return;
		}
		let next = cint(`${typed}${key}`);
		if (!typed || next > max || next < 1) {
			next = Math.max(1, cint(key));
		}
		if (next > max) {
			next = max;
		}
		typed = String(next);
		if (step === 1) {
			row = next;
		} else if (step === 2) {
			bay = next;
		} else {
			tier = next;
		}
	};

	const apply_slot = () => {
		const lim = limits();
		if (lim.max_bay < 1) {
			frappe.msgprint(__("Block {0} cannot take a 40ft container.", [lim.block.block_code]));
			return;
		}
		host._slot_dialog_dismissed = yard;
		const done = host._slot_dialog_on_apply;
		const after = host._slot_dialog_after_apply;
		host._slot_dialog_on_apply = null;
		host._slot_dialog_after_apply = null;
		const slot = {
			yard_block: lim.block.name,
			yard_row: row,
			yard_bay: bay,
			yard_tier: tier,
			block_code: lim.block.block_code,
			row_count: lim.rows,
			bay_count: lim.bays,
		};
		Promise.resolve(done ? done(slot) : null).then(() => {
			dialog.hide();
			if (after) {
				after();
			}
		});
	};

	dialog.onhide = () => {
		if (slot_check_timer) {
			clearTimeout(slot_check_timer);
		}
		slot_check_seq += 1;
		host._slot_dialog_on_apply = null;
		host._slot_dialog_after_apply = null;
		if (host._yard_slot_dialog === dialog) {
			host._yard_slot_dialog = null;
		}
	};
	dialog.$wrapper.attr("tabindex", "-1");
	dialog.$wrapper.on("keydown", (event) => {
		const key = event.key;
		if (key === "ArrowRight") {
			step = (step + 1) % 4;
			typed = "";
			event.preventDefault();
		} else if (key === "ArrowLeft") {
			step = (step + 3) % 4;
			typed = "";
			event.preventDefault();
		} else if (key === "ArrowUp") {
			bump(1);
			event.preventDefault();
		} else if (key === "ArrowDown") {
			bump(-1);
			event.preventDefault();
		} else if (key === "Enter") {
			event.preventDefault();
			apply_slot();
			return;
		} else if (step === 0 && /^[a-z0-9]$/i.test(key)) {
			const ch = key.toUpperCase();
			const next = blocks.findIndex(
				(block, index) => index > block_i && (block.block_code || "").toUpperCase().startsWith(ch)
			);
			const first = blocks.findIndex((block) => (block.block_code || "").toUpperCase().startsWith(ch));
			if (next >= 0) {
				block_i = next;
			} else if (first >= 0) {
				block_i = first;
			}
			typed = "";
			clamp();
			event.preventDefault();
		} else if (step > 0 && /^[0-9]$/.test(key)) {
			type_number(key);
			event.preventDefault();
		} else {
			return;
		}
		paint();
	});
	host._yard_slot_dialog = dialog;
	dialog.show();
	set_secondary_visible(false);
	paint();
	load_suggestions();
	dialog.$wrapper.focus();
};
