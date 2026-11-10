// (function () {
// 	const CT_PATH = "fleeto.fleeto.doctype.fleeto_container_transfer.fleeto_container_transfer";
// 	const CT_DOCTYPE = "Fleeto Container Transfer";
// 	const S2R = "Sender to Receiver";
// 	const R2S = "Receiver to Sender";

// 	const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
// 	const fe_short = (v) => (v === "Full" ? "F" : v === "Empty" ? "E" : "-");
// 	const form_link = (dt, name) =>
// 		`<a href="/app/${dt.toLowerCase().replace(/ /g, "-")}/${encodeURIComponent(name)}" target="_blank">${esc(name)}</a>`;

// 	const STYLE = `
// 	<style>
// 		.ct-wrap { display: flex; flex-direction: column; gap: 12px; padding-bottom: 24px; }
// 		.ct-card { background: var(--card-bg); border: 1px solid var(--border-color); border-radius: var(--border-radius-lg, 10px); padding: 14px 16px; }
// 		.ct-head-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
// 		.ct-grids { display: grid; grid-template-columns: minmax(0, 1fr) 120px minmax(0, 1fr); gap: 12px; align-items: start; }
// 		.ct-mid { display: flex; flex-direction: column; align-items: center; gap: 8px; padding-top: 70px; text-align: center; }
// 		.ct-mid-label { color: var(--text-muted); font-size: var(--text-sm); }
// 		.ct-scroll { max-height: 340px; overflow-y: auto; border-top: 1px solid var(--border-color); }
// 		.ct-table { width: 100%; font-size: var(--text-sm); }
// 		.ct-table th { color: var(--text-muted); font-weight: 500; padding: 5px 6px; position: sticky; top: 0; background: var(--card-bg); }
// 		.ct-table td { padding: 5px 6px; border-top: 1px solid var(--border-color); }
// 		.ct-in td { background: rgba(59, 130, 246, 0.12); border-top: 1px dashed #3b82f6; font-weight: 600; }
// 		.ct-out td { background: rgba(245, 158, 11, 0.12); }
// 		.ct-impact-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; }
// 		.ct-impact-grid ul { list-style: none; padding: 0; margin: 4px 0 0; }
// 		.ct-impact-grid li { padding: 3px 0; }
// 		.ct-dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 8px; }
// 		.ct-dot.orange { background: #f59e0b; }
// 		.ct-dot.red { background: #ef4444; }
// 		.ct-dot.green { background: #22c55e; }
// 		.ct-actions { display: flex; gap: 8px; }
// 		@media (max-width: 900px) {
// 			.ct-head-grid, .ct-impact-grid { grid-template-columns: 1fr; }
// 			.ct-grids { grid-template-columns: 1fr; }
// 			.ct-mid { padding-top: 0; flex-direction: row; justify-content: center; }
// 		}
// 	</style>`;

// 	frappe.pages["container-transfer"].on_page_load = function (wrapper) {
// 		const page = frappe.ui.make_app_page({
// 			parent: wrapper,
// 			title: __("Container Transfer"),
// 			single_column: true,
// 		});
// 		wrapper.ct = new ContainerTransferPage(page);
// 	};

// 	class ContainerTransferPage {
// 		constructor(page) {
// 			this.page = page;
// 			this.body = $(page.main);
// 			this.options = {};
// 			this.state = this.blank_state();
// 			this.impact = null;
// 			this.impact_loading = false;
// 			this.impact_timer = null;
// 			this.impact_seq = 0;

// 			this.page.set_secondary_action(__("New Transfer"), () => this.reset());
// 			this.make_layout();
// 			this.make_controls();
// 			this.bind_events();
// 			this.render_all();

// 			frappe.call({
// 				method: `${CT_PATH}.get_transfer_options`,
// 				callback: (r) => {
// 					this.options = r.message || {};
// 					this.apply_options();
// 				},
// 			});
// 		}

// 		// ----- state ---------------------------------------------------------
// 		blank_side() {
// 			// out = containers ticked and moved with the Move button (leaving this booking)
// 			return { booking: null, info: null, containers: [], tick: new Set(), out: [], search: "" };
// 		}

// 		blank_state() {
// 			return { name: null, type: "Move", side: { from: this.blank_side(), to: this.blank_side() }, routes: [] };
// 		}

// 		reset() {
// 			this.state = this.blank_state();
// 			this.impact = null;
// 			this.impact_loading = false;
// 			clearTimeout(this.impact_timer);
// 			this.c_from.set_value("");
// 			this.c_to.set_value("");
// 			this.c_reason.set_value("");
// 			this.c_date.set_value(frappe.datetime.get_today());
// 			this.apply_options();
// 			this.render_all();
// 		}

// 		// ----- layout --------------------------------------------------------
// 		make_layout() {
// 			this.body.html(`
// 				${STYLE}
// 				<div class="ct-wrap">
// 					<div class="ct-card">
// 						<div class="ct-head-grid">
// 							<div class="ct-f-type"></div>
// 							<div class="ct-f-from"></div>
// 							<div class="ct-f-to"></div>
// 							<div class="ct-f-date"></div>
// 						</div>
// 						<div class="ct-f-reason"></div>
// 						<div class="ct-status"></div>
// 					</div>
// 					<div class="ct-grids">
// 						<div class="ct-card ct-side" data-side="from"></div>
// 						<div class="ct-mid"></div>
// 						<div class="ct-card ct-side" data-side="to"></div>
// 					</div>
// 					<div class="ct-card ct-impact"></div>
// 					<div class="ct-actions">
// 						<button type="button" class="btn btn-default ct-save">${__("Save draft")}</button>
// 						<button type="button" class="btn btn-primary ct-submit">${__("Submit transfer")}</button>
// 					</div>
// 				</div>
// 			`);
// 		}

// 		make_controls() {
// 			const mk = (sel, df) => {
// 				const c = frappe.ui.form.make_control({
// 					parent: this.body.find(sel),
// 					df,
// 					render_input: true,
// 				});
// 				c.refresh();
// 				return c;
// 			};
// 			const booking_query = (other) => () => ({
// 				filters: { docstatus: ["<", 2], name: ["!=", this.state.side[other].booking || ""] },
// 			});

// 			this.c_type = mk(".ct-f-type", {
// 				fieldtype: "Select",
// 				fieldname: "transfer_type",
// 				label: __("Transfer Type"),
// 				options: "Move",
// 				default: "Move",
// 				change: () => this.on_type(),
// 			});
// 			this.c_from = mk(".ct-f-from", {
// 				fieldtype: "Link",
// 				fieldname: "from_booking",
// 				label: __("From Booking (Sender)"),
// 				options: "Sales Order",
// 				get_query: booking_query("to"),
// 				change: () => this.on_booking("from"),
// 			});
// 			this.c_to = mk(".ct-f-to", {
// 				fieldtype: "Link",
// 				fieldname: "to_booking",
// 				label: __("To Booking (Receiver)"),
// 				options: "Sales Order",
// 				get_query: booking_query("from"),
// 				change: () => this.on_booking("to"),
// 			});
// 			this.c_date = mk(".ct-f-date", {
// 				fieldtype: "Date",
// 				fieldname: "posting_date",
// 				label: __("Posting Date"),
// 				default: frappe.datetime.get_today(),
// 			});
// 			this.c_date.set_value(frappe.datetime.get_today());
// 			this.c_reason = mk(".ct-f-reason", {
// 				fieldtype: "Data",
// 				fieldname: "reason",
// 				label: __("Reason (mandatory)"),
// 				reqd: 1,
// 			});
// 		}

// 		apply_options() {
// 			const o = this.options || {};
// 			if (!("move" in o)) return;
// 			if (!o.move && !o.swap) {
// 				frappe.msgprint(__("Container Transfer is disabled in Fleeto Settings."));
// 				return;
// 			}
// 			const opts = [];
// 			if (o.move) opts.push("Move");
// 			if (o.swap) opts.push("Swap");
// 			this.c_type.df.options = opts.join("\n");
// 			this.c_type.set_options();
// 			this.state.type = opts[0];
// 			this.c_type.set_value(opts[0]);
// 			this.render_all();
// 		}

// 		bind_events() {
// 			this.body.on("change", ".ct-tick", (e) => {
// 				const el = e.currentTarget;
// 				const s = this.state.side[$(el).attr("data-side")];
// 				const c = $(el).attr("data-c");
// 				if (el.checked) s.tick.add(c);
// 				else s.tick.delete(c);
// 				this.render_mid();
// 			});
// 			this.body.on("input", ".ct-search", (e) => {
// 				const side = $(e.currentTarget).attr("data-side");
// 				this.state.side[side].search = e.currentTarget.value;
// 				this.render_rows(side);
// 			});
// 			this.body.on("click", ".ct-move", (e) => this.on_move($(e.currentTarget).attr("data-dir")));
// 			this.body.on("click", ".ct-routes", () => this.open_routes());
// 			this.body.on("click", ".ct-save", () => this.save(false));
// 			this.body.on("click", ".ct-submit", () => this.save(true));
// 		}

// 		// ----- control handlers ----------------------------------------------
// 		on_type() {
// 			const v = this.c_type.get_value() || "Move";
// 			if (v === this.state.type) return;
// 			this.state.type = v;
// 			if (v !== "Swap") {
// 				this.state.side.to.out = [];
// 				this.state.side.to.tick.clear();
// 			}
// 			this.render_all();
// 			this.schedule_impact();
// 		}

// 		on_booking(side) {
// 			const control = side === "from" ? this.c_from : this.c_to;
// 			const value = control.get_value() || null;
// 			const s = this.state.side[side];
// 			if (value === s.booking) return;
// 			// containers staged on either side depend on the bookings, so start that side again
// 			this.state.side[side] = this.blank_side();
// 			this.state.side[side].booking = value;
// 			this.state.routes = [];
// 			if (side === "from") this.state.side.to.tick.clear();
// 			this.state.side[side === "from" ? "to" : "from"].tick.clear();
// 			this.impact = null;
// 			this.render_all();
// 			if (!value) {
// 				this.schedule_impact();
// 				return;
// 			}
// 			frappe.call({
// 				method: `${CT_PATH}.get_booking_summary`,
// 				args: { booking: value },
// 				callback: (r) => {
// 					if (this.state.side[side].booking !== value) return;
// 					const sum = r.message || {};
// 					this.state.side[side].info = sum;
// 					this.state.side[side].containers = sum.containers || [];
// 					this.render_all();
// 				},
// 			});
// 		}

// 		on_move(dir) {
// 			const src = dir === "s2r" ? "from" : "to";
// 			const s = this.state.side[src];
// 			// ticked containers become the containers leaving this booking (none ticked = clear)
// 			s.out = s.containers.map((c) => c.container_number).filter((n) => s.tick.has(n));
// 			this.state.routes = [];
// 			this.render_all();
// 			this.schedule_impact();
// 		}

// 		// ----- render --------------------------------------------------------
// 		render_all() {
// 			this.render_status();
// 			this.render_side("from");
// 			this.render_mid();
// 			this.render_side("to");
// 			this.render_impact();
// 			this.update_buttons();
// 		}

// 		render_status() {
// 			const bits = [];
// 			if (this.state.name) {
// 				bits.push(`${__("Draft")}: ${form_link(CT_DOCTYPE, this.state.name)}`);
// 			}
// 			if (this.impact && this.impact.route_changed) {
// 				bits.push(`<span class="indicator-pill orange">${__("Route changed")}</span>`);
// 			}
// 			this.body.find(".ct-status").html(bits.length ? `<div style="margin-top:8px">${bits.join(" &nbsp; ")}</div>` : "");
// 		}

// 		render_side(side) {
// 			const st = this.state;
// 			const s = st.side[side];
// 			const other = st.side[side === "from" ? "to" : "from"];
// 			const $card = this.body.find(`.ct-side[data-side="${side}"]`);
// 			const label = side === "from" ? __("Sender") : __("Receiver");

// 			if (!s.booking) {
// 				$card.html(`<div class="text-muted">${label}: ${__("select a booking")}</div>`);
// 				return;
// 			}
// 			const info = s.info || {};
// 			const selectable = side === "from" || st.type === "Swap";
// 			const incoming = other.out.length;

// 			$card.html(`
// 				<div><b>${label}: ${__("{0} containers of {1} booked", [s.containers.length, info.booked || 0])}</b>
// 					${incoming ? `<span class="text-muted"> (${__("+{0} incoming", [incoming])})</span>` : ""}</div>
// 				<div class="text-muted small" style="margin:2px 0 8px">
// 					${form_link("Sales Order", s.booking)}
// 					${info.customer ? " &middot; " + esc(info.customer) : ""}
// 					${info.project ? " &middot; " + form_link("Project", info.project) : ""}
// 					${info.shipping_line ? " &middot; " + esc(info.shipping_line) : ""}
// 				</div>
// 				<input type="text" class="form-control input-sm ct-search" data-side="${side}"
// 					placeholder="${__("Search container or activity")}" value="${esc(s.search)}" style="margin-bottom:8px">
// 				<div class="ct-scroll">
// 					<table class="ct-table">
// 						<thead><tr>
// 							${selectable ? `<th style="width:44px">${__("Move")}</th>` : ""}
// 							<th>${__("Container")}</th><th>${__("Last activity")}</th><th style="width:40px">${__("F/E")}</th>
// 						</tr></thead>
// 						<tbody class="ct-rows" data-side="${side}"></tbody>
// 					</table>
// 				</div>
// 			`);
// 			this.render_rows(side);
// 		}

// 		render_rows(side) {
// 			const st = this.state;
// 			const s = st.side[side];
// 			const other = st.side[side === "from" ? "to" : "from"];
// 			const selectable = side === "from" || st.type === "Swap";
// 			const term = (s.search || "").trim().toLowerCase();
// 			const match = (c) =>
// 				!term ||
// 				(c.container_number || "").toLowerCase().includes(term) ||
// 				(c.last_activity || "").toLowerCase().includes(term);
// 			const own_fe = fe_short((s.info || {}).full_empty);

// 			const own = s.containers.filter(match).map((c) => {
// 				const staged = s.out.includes(c.container_number);
// 				const checked = s.tick.has(c.container_number) ? "checked" : "";
// 				return `<tr class="${staged ? "ct-out" : ""}">
// 					${selectable ? `<td><input type="checkbox" class="ct-tick" data-side="${side}" data-c="${esc(c.container_number)}" ${checked}></td>` : ""}
// 					<td>${esc(c.container_number)}</td>
// 					<td class="text-muted">${esc(c.last_activity || "-")}</td>
// 					<td>${own_fe}</td></tr>`;
// 			});

// 			// containers arriving from the other booking
// 			const in_fe = fe_short((other.info || {}).full_empty);
// 			const arriving = other.out
// 				.filter((n) => !term || n.toLowerCase().includes(term))
// 				.map(
// 					(n) => `<tr class="ct-in">
// 					${selectable ? "<td></td>" : ""}
// 					<td>${esc(n)}</td><td>${__("Incoming")}</td><td>${in_fe}</td></tr>`
// 				);

// 			const rows = own.concat(arriving).join("");
// 			this.body
// 				.find(`.ct-rows[data-side="${side}"]`)
// 				.html(rows || `<tr><td colspan="4" class="text-muted">${__("No containers")}</td></tr>`);
// 		}

// 		render_mid() {
// 			const swap = this.state.type === "Swap";
// 			const word = swap ? __("Swap") : __("Move");
// 			const n_from = this.state.side.from.tick.size;
// 			const n_to = this.state.side.to.tick.size;
// 			this.body.find(".ct-mid").html(`
// 				<div class="ct-mid-label">${word}</div>
// 				<button type="button" class="btn btn-sm btn-default ct-move" data-dir="s2r">${word} &rarr; (${n_from})</button>
// 				${swap ? `<button type="button" class="btn btn-sm btn-default ct-move" data-dir="r2s">&larr; ${word} (${n_to})</button>` : ""}
// 			`);
// 		}

// 		render_impact() {
// 			const $box = this.body.find(".ct-impact");
// 			const im = this.impact;
// 			if (this.impact_loading) {
// 				$box.html(`<b>${__("Impact before submit")}</b><p class="text-muted" style="margin-top:6px">${__("Checking...")}</p>`);
// 				return;
// 			}
// 			if (!im) {
// 				$box.html(`<b>${__("Impact before submit")}</b>
// 					<p class="text-muted" style="margin-top:6px">${__("Select both bookings, tick containers and press Move to see the impact.")}</p>`);
// 				return;
// 			}

// 			const li = (cls, text) => `<li><span class="ct-dot ${cls}"></span>${esc(text)}</li>`;
// 			const on = [];
// 			on.push(__("{0} waybill(s) re-pointed to the receiver booking", [im.waybills.length]));
// 			if (im.repriced) on.push(__("Revenue and lolo re-priced for {0} route row(s) from the receiver route rate", [im.repriced]));
// 			if (im.mapped) on.push(__("{0} waybill route(s) switched to the selected receiver route", [im.mapped]));
// 			on.push(__("Trip money and diesel stay on the waybills"));
// 			on.push(__("Booking status and route flags re-run for both bookings"));
// 			Object.keys(im.new_rows || {}).forEach((b) => {
// 				on.push(__("{0} new container row(s) added to {1} and its container qty updated", [im.new_rows[b], b]));
// 			});

// 			const checks = [];
// 			(im.errors || []).forEach((e) => checks.push(li("red", __("Blocked: {0}", [e]))));
// 			(im.warnings || []).forEach((w) => checks.push(li("orange", w)));
// 			if (im.route_changed) checks.push(li("orange", __("Route changed: a waybill route is not on the receiver booking")));
// 			const c = im.counts || {};
// 			checks.push(
// 				`<li><span class="ct-dot green"></span>${esc(
// 					__("Receiver: {0} of {1} present, {2} free", [c.to_present || 0, c.to_booked || 0, c.to_free_slots || 0])
// 				)}</li>`
// 			);
// 			if (!(im.errors || []).length) checks.push(li("green", __("No blocking checks")));

// 			const routes_btn =
// 				im.route_changed && this.options.diff_routes
// 					? `<button type="button" class="btn btn-xs btn-default ct-routes" style="margin-top:8px">${__("Select Routes")}</button>`
// 					: "";

// 			$box.html(`
// 				<b>${__("Impact before submit")}</b>
// 				<div class="ct-impact-grid" style="margin-top:8px">
// 					<div><div class="text-muted">${__("On submit")}</div>
// 						<ul>${on.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div>
// 					<div><div class="text-muted">${__("Checks")}</div>
// 						<ul>${checks.join("")}</ul>${routes_btn}</div>
// 				</div>
// 			`);
// 		}

// 		update_buttons() {
// 			const d = this.build_data();
// 			const ready = d.from_booking && d.to_booking && d.containers.length;
// 			const blocked = this.impact && (this.impact.errors || []).length;
// 			this.body.find(".ct-save").prop("disabled", !ready);
// 			this.body.find(".ct-submit").prop("disabled", !ready || !!blocked || this.impact_loading);
// 		}

// 		// ----- impact --------------------------------------------------------
// 		build_data() {
// 			const f = this.state.side.from;
// 			const t = this.state.side.to;
// 			return {
// 				transfer_type: this.state.type,
// 				posting_date: this.c_date.get_value(),
// 				reason: this.c_reason.get_value(),
// 				from_booking: f.booking,
// 				to_booking: t.booking,
// 				containers: [
// 					...f.out.map((n) => ({ direction: S2R, container_number: n })),
// 					...t.out.map((n) => ({ direction: R2S, container_number: n })),
// 				],
// 				route_mapping: this.state.routes.map((r) => ({
// 					waybill_route: r.waybill_route,
// 					to_route_row: r.to_route_row,
// 				})),
// 			};
// 		}

// 		schedule_impact() {
// 			clearTimeout(this.impact_timer);
// 			const d = this.build_data();
// 			if (!d.from_booking || !d.to_booking || !d.containers.length) {
// 				this.impact_seq++;
// 				this.impact = null;
// 				this.impact_loading = false;
// 				this.render_status();
// 				this.render_impact();
// 				this.update_buttons();
// 				return;
// 			}
// 			this.impact_loading = true;
// 			this.render_impact();
// 			this.update_buttons();
// 			this.impact_timer = setTimeout(() => this.fetch_impact(), 350);
// 		}

// 		fetch_impact() {
// 			const d = this.build_data();
// 			const seq = ++this.impact_seq;
// 			frappe.call({
// 				method: `${CT_PATH}.get_page_impact`,
// 				args: { data: d },
// 				callback: (r) => {
// 					if (seq !== this.impact_seq) return;
// 					this.impact = r.message || null;
// 					this.impact_loading = false;
// 					this.render_status();
// 					this.render_impact();
// 					this.update_buttons();
// 				},
// 				error: () => {
// 					if (seq !== this.impact_seq) return;
// 					this.impact_loading = false;
// 					this.render_impact();
// 					this.update_buttons();
// 				},
// 			});
// 		}

// 		// ----- route selection -----------------------------------------------
// 		open_routes() {
// 			frappe.call({
// 				method: `${CT_PATH}.get_page_route_data`,
// 				args: { data: this.build_data() },
// 				freeze: true,
// 				callback: (r) => {
// 					const data = r.message || {};
// 					if (!data.enabled) {
// 						frappe.msgprint(__("Enable 'Allow Transfer Between Different Routes' in Fleeto Settings."));
// 						return;
// 					}
// 					if (!(data.items || []).length) {
// 						frappe.msgprint(__("All waybill routes are already on the receiver booking."));
// 						return;
// 					}
// 					this.show_route_dialog(data.items, data.routes || {});
// 				},
// 			});
// 		}

// 		show_route_dialog(items, routes) {
// 			const options = {};
// 			Object.keys(routes).forEach((b) => {
// 				options[b] = (routes[b] || []).map((x, i) => ({ name: x.name, label: `${i + 1}. ${x.label}`, text: x.label }));
// 			});
// 			const select_options = (b) => "\n" + (options[b] || []).map((o) => o.label).join("\n");
// 			const label_of = (b, row_name) => {
// 				const o = (options[b] || []).find((x) => x.name === row_name);
// 				return o ? o.label : "";
// 			};
// 			const current = {};
// 			this.state.routes.forEach((r) => (current[r.waybill_route] = r.to_route_row));

// 			const destinations = [...new Set(items.map((i) => i.dst))];
// 			const fields = [
// 				{
// 					fieldname: "note",
// 					fieldtype: "HTML",
// 					options: `<p class="text-muted">${__("Pick the receiver booking route for each waybill route. Leave a row blank to keep its current route.")}</p>`,
// 				},
// 			];
// 			if (destinations.length === 1) {
// 				fields.push({
// 					fieldname: "apply_all",
// 					fieldtype: "Select",
// 					label: __("Use for all"),
// 					options: select_options(destinations[0]),
// 					change() {
// 						const v = this.get_value();
// 						if (!v) return;
// 						items.forEach((_it, i) => d.set_value(`m${i}`, v));
// 					},
// 				});
// 			}
// 			items.forEach((it, i) => {
// 				fields.push({
// 					fieldname: `m${i}`,
// 					fieldtype: "Select",
// 					label: `${it.waybill}: ${it.text}`,
// 					options: select_options(it.dst),
// 					default: label_of(it.dst, current[it.row] || it.selected),
// 				});
// 			});

// 			const d = new frappe.ui.Dialog({
// 				title: __("Select routes"),
// 				size: "large",
// 				fields,
// 				primary_action_label: __("Apply"),
// 				primary_action: (values) => {
// 					const rows = [];
// 					items.forEach((it, i) => {
// 						const label = values[`m${i}`];
// 						const opt = label ? (options[it.dst] || []).find((x) => x.label === label) : null;
// 						if (opt) rows.push({ waybill_route: it.row, to_route_row: opt.name });
// 					});
// 					this.state.routes = rows;
// 					d.hide();
// 					this.schedule_impact();
// 				},
// 			});
// 			d.show();
// 		}

// 		// ----- save / submit -------------------------------------------------
// 		save(submit) {
// 			const d = this.build_data();
// 			if (!d.from_booking || !d.to_booking || !d.containers.length) {
// 				frappe.msgprint(__("Select both bookings and move at least one container."));
// 				return;
// 			}
// 			if (!d.reason || !String(d.reason).trim()) {
// 				frappe.msgprint(__("Reason is mandatory."));
// 				return;
// 			}
// 			const run = () =>
// 				frappe.call({
// 					method: `${CT_PATH}.save_transfer`,
// 					args: { data: d, name: this.state.name, submit: submit ? 1 : 0 },
// 					freeze: true,
// 					freeze_message: submit ? __("Submitting transfer...") : __("Saving draft..."),
// 					callback: (r) => {
// 						const res = r.message || {};
// 						if (!res.name) return;
// 						this.state.name = res.name;
// 						if (res.docstatus === 1) {
// 							frappe.show_alert({ message: __("Transfer {0} submitted", [res.name]), indicator: "green" });
// 							frappe.set_route("Form", CT_DOCTYPE, res.name);
// 						} else {
// 							frappe.show_alert({ message: __("Draft {0} saved", [res.name]), indicator: "green" });
// 							this.render_status();
// 						}
// 					},
// 				});
// 			if (submit) {
// 				frappe.confirm(__("Submit this transfer? Waybills and container slots will be updated."), run);
// 			} else {
// 				run();
// 			}
// 		}
// 	}
// })();

// (function () {
// 	const CT_PATH = "fleeto.fleeto.doctype.fleeto_container_transfer.fleeto_container_transfer";
// 	const CT_DOCTYPE = "Fleeto Container Transfer";
// 	const S2R = "Sender to Receiver";
// 	const R2S = "Receiver to Sender";

// 	const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
// 	const fe_short = (v) => (v === "Full" ? "F" : v === "Empty" ? "E" : "-");
// 	const signed = (n) => (n > 0 ? `+${n}` : `${n}`);
// 	const form_link = (dt, name) =>
// 		`<a href="/app/${dt.toLowerCase().replace(/ /g, "-")}/${encodeURIComponent(name)}" target="_blank">${esc(name)}</a>`;

// 	const STYLE = `
// 	<style>
// 		.ct-wrap { display: flex; flex-direction: column; gap: 12px; padding-bottom: 24px; }
// 		.ct-card { background: var(--card-bg); border: 1px solid var(--border-color); border-radius: var(--border-radius-lg, 10px); padding: 14px 16px; }
// 		.ct-head-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
// 		.ct-grids { display: grid; grid-template-columns: minmax(0, 1fr) 120px minmax(0, 1fr); gap: 12px; align-items: start; }
// 		.ct-mid { display: flex; flex-direction: column; align-items: center; gap: 8px; padding-top: 70px; text-align: center; }
// 		.ct-mid-label { color: var(--text-muted); font-size: var(--text-sm); }
// 		.ct-scroll { max-height: 340px; overflow-y: auto; border-top: 1px solid var(--border-color); }
// 		.ct-table { width: 100%; font-size: var(--text-sm); }
// 		.ct-table th { color: var(--text-muted); font-weight: 500; padding: 5px 6px; position: sticky; top: 0; background: var(--card-bg); }
// 		.ct-table td { padding: 5px 6px; border-top: 1px solid var(--border-color); }
// 		.ct-in td { background: rgba(59, 130, 246, 0.12); border-top: 1px dashed #3b82f6; font-weight: 600; }
// 		.ct-out td { background: rgba(245, 158, 11, 0.12); }
// 		.ct-impact-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; }
// 		.ct-impact-grid ul { list-style: none; padding: 0; margin: 4px 0 0; }
// 		.ct-impact-grid li { padding: 3px 0; }
// 		.ct-dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 8px; }
// 		.ct-dot.orange { background: #f59e0b; }
// 		.ct-dot.red { background: #ef4444; }
// 		.ct-dot.green { background: #22c55e; }
// 		.ct-routes-card .ct-routes-table { width: 100%; font-size: var(--text-sm); margin-top: 8px; }
// 		.ct-routes-card .ct-routes-table th { color: var(--text-muted); font-weight: 500; padding: 5px 6px; }
// 		.ct-routes-card .ct-routes-table td { padding: 5px 6px; border-top: 1px solid var(--border-color); }
// 		.ct-actions { display: flex; gap: 8px; }
// 		@media (max-width: 900px) {
// 			.ct-head-grid, .ct-impact-grid { grid-template-columns: 1fr; }
// 			.ct-grids { grid-template-columns: 1fr; }
// 			.ct-mid { padding-top: 0; flex-direction: row; justify-content: center; }
// 		}
// 	</style>`;

// 	frappe.pages["container-transfer"].on_page_load = function (wrapper) {
// 		const page = frappe.ui.make_app_page({
// 			parent: wrapper,
// 			title: __("Container Transfer"),
// 			single_column: true,
// 		});
// 		wrapper.ct = new ContainerTransferPage(page);
// 	};

// 	class ContainerTransferPage {
// 		constructor(page) {
// 			this.page = page;
// 			this.body = $(page.main);
// 			this.options = {};
// 			this.state = this.blank_state();
// 			this.impact = null;
// 			this.impact_loading = false;
// 			this.impact_timer = null;
// 			this.impact_seq = 0;

// 			this.page.set_secondary_action(__("New Transfer"), () => this.reset());
// 			this.make_layout();
// 			this.make_controls();
// 			this.bind_events();
// 			this.render_all();

// 			frappe.call({
// 				method: `${CT_PATH}.get_transfer_options`,
// 				callback: (r) => {
// 					this.options = r.message || {};
// 					this.apply_options();
// 				},
// 			});
// 		}

// 		// ----- state ---------------------------------------------------------
// 		blank_side() {
// 			// out = containers ticked and moved with the Move button (leaving this booking)
// 			return { booking: null, info: null, containers: [], tick: new Set(), out: [], search: "" };
// 		}

// 		blank_state() {
// 			// routes = receiver routes picked with Select Routes:
// 			// { waybill_route, to_route_row, waybill, from_route, to_route }
// 			return { name: null, type: "Move", side: { from: this.blank_side(), to: this.blank_side() }, routes: [] };
// 		}

// 		reset() {
// 			this.state = this.blank_state();
// 			this.impact = null;
// 			this.impact_loading = false;
// 			clearTimeout(this.impact_timer);
// 			this.c_from.set_value("");
// 			this.c_to.set_value("");
// 			this.c_reason.set_value("");
// 			this.c_date.set_value(frappe.datetime.get_today());
// 			this.apply_options();
// 			this.render_all();
// 		}

// 		// ----- layout --------------------------------------------------------
// 		make_layout() {
// 			this.body.html(`
// 				${STYLE}
// 				<div class="ct-wrap">
// 					<div class="ct-card">
// 						<div class="ct-head-grid">
// 							<div class="ct-f-type"></div>
// 							<div class="ct-f-from"></div>
// 							<div class="ct-f-to"></div>
// 							<div class="ct-f-date"></div>
// 						</div>
// 						<div class="ct-f-reason"></div>
// 						<div class="ct-status"></div>
// 					</div>
// 					<div class="ct-grids">
// 						<div class="ct-card ct-side" data-side="from"></div>
// 						<div class="ct-mid"></div>
// 						<div class="ct-card ct-side" data-side="to"></div>
// 					</div>
// 					<div class="ct-card ct-impact"></div>
// 					<div class="ct-card ct-routes-card" style="display:none"></div>
// 					<div class="ct-actions">
// 						<button type="button" class="btn btn-default ct-save">${__("Save draft")}</button>
// 						<button type="button" class="btn btn-primary ct-submit">${__("Submit transfer")}</button>
// 					</div>
// 				</div>
// 			`);
// 		}

// 		make_controls() {
// 			const mk = (sel, df) => {
// 				const c = frappe.ui.form.make_control({
// 					parent: this.body.find(sel),
// 					df,
// 					render_input: true,
// 				});
// 				c.refresh();
// 				return c;
// 			};
// 			const booking_query = (other) => () => ({
// 				filters: { docstatus: ["<", 2], name: ["!=", this.state.side[other].booking || ""] },
// 			});

// 			this.c_type = mk(".ct-f-type", {
// 				fieldtype: "Select",
// 				fieldname: "transfer_type",
// 				label: __("Transfer Type"),
// 				options: "Move",
// 				default: "Move",
// 				change: () => this.on_type(),
// 			});
// 			this.c_from = mk(".ct-f-from", {
// 				fieldtype: "Link",
// 				fieldname: "from_booking",
// 				label: __("From Booking (Sender)"),
// 				options: "Sales Order",
// 				get_query: booking_query("to"),
// 				change: () => this.on_booking("from"),
// 			});
// 			this.c_to = mk(".ct-f-to", {
// 				fieldtype: "Link",
// 				fieldname: "to_booking",
// 				label: __("To Booking (Receiver)"),
// 				options: "Sales Order",
// 				get_query: booking_query("from"),
// 				change: () => this.on_booking("to"),
// 			});
// 			this.c_date = mk(".ct-f-date", {
// 				fieldtype: "Date",
// 				fieldname: "posting_date",
// 				label: __("Posting Date"),
// 				default: frappe.datetime.get_today(),
// 			});
// 			this.c_date.set_value(frappe.datetime.get_today());
// 			this.c_reason = mk(".ct-f-reason", {
// 				fieldtype: "Data",
// 				fieldname: "reason",
// 				label: __("Reason (mandatory)"),
// 				reqd: 1,
// 			});
// 		}

// 		apply_options() {
// 			const o = this.options || {};
// 			if (!("move" in o)) return;
// 			if (!o.move && !o.swap) {
// 				frappe.msgprint(__("Container Transfer is disabled in Fleeto Settings."));
// 				return;
// 			}
// 			const opts = [];
// 			if (o.move) opts.push("Move");
// 			if (o.swap) opts.push("Swap");
// 			this.c_type.df.options = opts.join("\n");
// 			this.c_type.set_options();
// 			this.state.type = opts[0];
// 			this.c_type.set_value(opts[0]);
// 			this.render_all();
// 		}

// 		bind_events() {
// 			this.body.on("change", ".ct-tick", (e) => {
// 				const el = e.currentTarget;
// 				const s = this.state.side[$(el).attr("data-side")];
// 				const c = $(el).attr("data-c");
// 				if (el.checked) s.tick.add(c);
// 				else s.tick.delete(c);
// 				this.render_mid();
// 			});
// 			this.body.on("input", ".ct-search", (e) => {
// 				const side = $(e.currentTarget).attr("data-side");
// 				this.state.side[side].search = e.currentTarget.value;
// 				this.render_rows(side);
// 			});
// 			this.body.on("click", ".ct-move", (e) => this.on_move($(e.currentTarget).attr("data-dir")));
// 			this.body.on("click", ".ct-routes", () => this.open_routes());
// 			this.body.on("click", ".ct-routes-clear", () => {
// 				this.state.routes = [];
// 				this.render_routes();
// 				this.schedule_impact();
// 			});
// 			this.body.on("click", ".ct-save", () => this.save(false));
// 			this.body.on("click", ".ct-submit", () => this.save(true));
// 		}

// 		// ----- control handlers ----------------------------------------------
// 		on_type() {
// 			const v = this.c_type.get_value() || "Move";
// 			if (v === this.state.type) return;
// 			this.state.type = v;
// 			if (v !== "Swap") {
// 				this.state.side.to.out = [];
// 				this.state.side.to.tick.clear();
// 			}
// 			this.render_all();
// 			this.schedule_impact();
// 		}

// 		on_booking(side) {
// 			const control = side === "from" ? this.c_from : this.c_to;
// 			const value = control.get_value() || null;
// 			const s = this.state.side[side];
// 			if (value === s.booking) return;
// 			// containers staged on either side depend on the bookings, so start that side again
// 			this.state.side[side] = this.blank_side();
// 			this.state.side[side].booking = value;
// 			this.state.routes = [];
// 			this.state.side[side === "from" ? "to" : "from"].tick.clear();
// 			this.impact = null;
// 			this.render_all();
// 			if (!value) {
// 				this.schedule_impact();
// 				return;
// 			}
// 			frappe.call({
// 				method: `${CT_PATH}.get_booking_summary`,
// 				args: { booking: value },
// 				callback: (r) => {
// 					if (this.state.side[side].booking !== value) return;
// 					const sum = r.message || {};
// 					this.state.side[side].info = sum;
// 					this.state.side[side].containers = sum.containers || [];
// 					this.render_all();
// 				},
// 			});
// 		}

// 		on_move(dir) {
// 			const src = dir === "s2r" ? "from" : "to";
// 			const s = this.state.side[src];
// 			// ticked containers become the containers leaving this booking (none ticked = clear)
// 			s.out = s.containers.map((c) => c.container_number).filter((n) => s.tick.has(n));
// 			this.render_all();
// 			this.schedule_impact();
// 		}

// 		// ----- render --------------------------------------------------------
// 		render_all() {
// 			this.render_status();
// 			this.render_side("from");
// 			this.render_mid();
// 			this.render_side("to");
// 			this.render_impact();
// 			this.render_routes();
// 			this.update_buttons();
// 		}

// 		render_status() {
// 			const bits = [];
// 			if (this.state.name) {
// 				bits.push(`${__("Draft")}: ${form_link(CT_DOCTYPE, this.state.name)}`);
// 			}
// 			if (this.impact && this.impact.route_changed) {
// 				bits.push(`<span class="indicator-pill orange">${__("Route changed")}</span>`);
// 			}
// 			this.body.find(".ct-status").html(bits.length ? `<div style="margin-top:8px">${bits.join(" &nbsp; ")}</div>` : "");
// 		}

// 		render_side(side) {
// 			const st = this.state;
// 			const s = st.side[side];
// 			const other = st.side[side === "from" ? "to" : "from"];
// 			const $card = this.body.find(`.ct-side[data-side="${side}"]`);
// 			const label = side === "from" ? __("Sender") : __("Receiver");

// 			if (!s.booking) {
// 				$card.html(`<div class="text-muted">${label}: ${__("select a booking")}</div>`);
// 				return;
// 			}
// 			const info = s.info || {};
// 			const selectable = side === "from" || st.type === "Swap";
// 			const incoming = other.out.length;

// 			$card.html(`
// 				<div><b>${label}: ${__("{0} containers of {1} booked", [s.containers.length, info.booked || 0])}</b>
// 					${incoming ? `<span class="text-muted"> (${__("+{0} incoming", [incoming])})</span>` : ""}</div>
// 				<div class="text-muted small" style="margin:2px 0 8px">
// 					${form_link("Sales Order", s.booking)}
// 					${info.customer ? " &middot; " + esc(info.customer) : ""}
// 					${info.project ? " &middot; " + form_link("Project", info.project) : ""}
// 					${info.shipping_line ? " &middot; " + esc(info.shipping_line) : ""}
// 				</div>
// 				<input type="text" class="form-control input-sm ct-search" data-side="${side}"
// 					placeholder="${__("Search container or activity")}" value="${esc(s.search)}" style="margin-bottom:8px">
// 				<div class="ct-scroll">
// 					<table class="ct-table">
// 						<thead><tr>
// 							${selectable ? `<th style="width:44px">${__("Move")}</th>` : ""}
// 							<th>${__("Container")}</th><th>${__("Last activity")}</th><th style="width:40px">${__("F/E")}</th>
// 						</tr></thead>
// 						<tbody class="ct-rows" data-side="${side}"></tbody>
// 					</table>
// 				</div>
// 			`);
// 			this.render_rows(side);
// 		}

// 		render_rows(side) {
// 			const st = this.state;
// 			const s = st.side[side];
// 			const other = st.side[side === "from" ? "to" : "from"];
// 			const selectable = side === "from" || st.type === "Swap";
// 			const term = (s.search || "").trim().toLowerCase();
// 			const match = (c) =>
// 				!term ||
// 				(c.container_number || "").toLowerCase().includes(term) ||
// 				(c.last_activity || "").toLowerCase().includes(term);
// 			const own_fe = fe_short((s.info || {}).full_empty);

// 			const own = s.containers.filter(match).map((c) => {
// 				const staged = s.out.includes(c.container_number);
// 				const checked = s.tick.has(c.container_number) ? "checked" : "";
// 				return `<tr class="${staged ? "ct-out" : ""}">
// 					${selectable ? `<td><input type="checkbox" class="ct-tick" data-side="${side}" data-c="${esc(c.container_number)}" ${checked}></td>` : ""}
// 					<td>${esc(c.container_number)}</td>
// 					<td class="text-muted">${esc(c.last_activity || "-")}</td>
// 					<td>${own_fe}</td></tr>`;
// 			});

// 			// containers arriving from the other booking
// 			const in_fe = fe_short((other.info || {}).full_empty);
// 			const arriving = other.out
// 				.filter((n) => !term || n.toLowerCase().includes(term))
// 				.map(
// 					(n) => `<tr class="ct-in">
// 					${selectable ? "<td></td>" : ""}
// 					<td>${esc(n)}</td><td>${__("Incoming")}</td><td>${in_fe}</td></tr>`
// 				);

// 			const rows = own.concat(arriving).join("");
// 			this.body
// 				.find(`.ct-rows[data-side="${side}"]`)
// 				.html(rows || `<tr><td colspan="4" class="text-muted">${__("No containers")}</td></tr>`);
// 		}

// 		render_mid() {
// 			const swap = this.state.type === "Swap";
// 			const word = swap ? __("Swap") : __("Move");
// 			const n_from = this.state.side.from.tick.size;
// 			const n_to = this.state.side.to.tick.size;
// 			this.body.find(".ct-mid").html(`
// 				<div class="ct-mid-label">${word}</div>
// 				<button type="button" class="btn btn-sm btn-default ct-move" data-dir="s2r">${word} &rarr; (${n_from})</button>
// 				${swap ? `<button type="button" class="btn btn-sm btn-default ct-move" data-dir="r2s">&larr; ${word} (${n_to})</button>` : ""}
// 			`);
// 		}

// 		render_impact() {
// 			const $box = this.body.find(".ct-impact");
// 			const im = this.impact;
// 			if (this.impact_loading) {
// 				$box.html(`<b>${__("Impact before submit")}</b><p class="text-muted" style="margin-top:6px">${__("Checking...")}</p>`);
// 				return;
// 			}
// 			if (!im) {
// 				$box.html(`<b>${__("Impact before submit")}</b>
// 					<p class="text-muted" style="margin-top:6px">${__("Select both bookings, tick containers and press Move to see the impact.")}</p>`);
// 				return;
// 			}

// 			const li = (cls, text) => `<li><span class="ct-dot ${cls}"></span>${esc(text)}</li>`;
// 			const on = [];
// 			on.push(__("{0} waybill(s) re-pointed to the receiver booking", [im.waybills.length]));
// 			if (im.repriced) on.push(__("Revenue and lolo re-priced for {0} route row(s) from the receiver route rate", [im.repriced]));
// 			if (im.mapped) on.push(__("{0} waybill route(s) switched to the selected receiver route", [im.mapped]));
// 			on.push(__("Trip money and diesel stay on the waybills"));
// 			on.push(__("Booking status and route flags re-run for both bookings"));
// 			Object.keys(im.new_rows || {}).forEach((b) => {
// 				on.push(__("{0} new container row(s) added to {1}", [im.new_rows[b], b]));
// 			});
// 			Object.keys(im.qty_delta || {}).forEach((b) => {
// 				on.push(__("Container qty of {0}: {1}", [b, signed(im.qty_delta[b])]));
// 			});

// 			const checks = [];
// 			(im.errors || []).forEach((e) => checks.push(li("red", __("Blocked: {0}", [e]))));
// 			(im.warnings || []).forEach((w) => checks.push(li("orange", w)));
// 			if (im.route_changed) checks.push(li("orange", __("Route changed: a waybill route is not on the receiver booking")));
// 			const c = im.counts || {};
// 			checks.push(
// 				li("green", __("Receiver: {0} of {1} present, {2} free", [c.to_present || 0, c.to_booked || 0, c.to_free_slots || 0]))
// 			);
// 			if (!(im.errors || []).length) checks.push(li("green", __("No blocking checks")));

// 			$box.html(`
// 				<b>${__("Impact before submit")}</b>
// 				<div class="ct-impact-grid" style="margin-top:8px">
// 					<div><div class="text-muted">${__("On submit")}</div>
// 						<ul>${on.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div>
// 					<div><div class="text-muted">${__("Checks")}</div>
// 						<ul>${checks.join("")}</ul></div>
// 				</div>
// 			`);
// 		}

// 		// Route selection card: shown when different routes are allowed in Fleeto Settings
// 		render_routes() {
// 			const $box = this.body.find(".ct-routes-card");
// 			const d = this.build_data();
// 			const ready = d.from_booking && d.to_booking && d.containers.length;
// 			if (!this.options.diff_routes || !ready) {
// 				$box.hide().empty();
// 				return;
// 			}
// 			const im = this.impact;
// 			const rows = this.state.routes;
// 			const needs = im && (im.mismatches || []).length;

// 			let body;
// 			if (rows.length) {
// 				body = `<table class="ct-routes-table">
// 					<thead><tr><th>${__("Waybill")}</th><th>${__("Current route")}</th><th>${__("Selected route (receiver)")}</th></tr></thead>
// 					<tbody>${rows
// 						.map(
// 							(r) => `<tr><td>${form_link("Project Waybill", r.waybill)}</td>
// 								<td>${esc(r.from_route)}</td><td>${esc(r.to_route)}</td></tr>`
// 						)
// 						.join("")}</tbody></table>`;
// 			} else if (this.impact_loading || !im) {
// 				body = `<p class="text-muted" style="margin:6px 0 0">${__("Checking...")}</p>`;
// 			} else if (needs) {
// 				body = `<p class="text-muted" style="margin:6px 0 0">${__(
// 					"{0} waybill route(s) are not on the receiver booking. Select a receiver route for each, or leave them to keep the current route.",
// 					[im.mismatches.length]
// 				)}</p>`;
// 			} else {
// 				body = `<p class="text-muted" style="margin:6px 0 0">${__("All waybill routes are already on the receiver booking.")}</p>`;
// 			}

// 			const can_select = needs || rows.length;
// 			$box.show().html(`
// 				<div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap">
// 					<b>${__("Route selection")}</b>
// 					<span>
// 						<button type="button" class="btn btn-xs btn-default ct-routes" ${can_select ? "" : "disabled"}>${__("Select Routes")}</button>
// 						${rows.length ? `<button type="button" class="btn btn-xs btn-default ct-routes-clear">${__("Clear selection")}</button>` : ""}
// 					</span>
// 				</div>
// 				${body}
// 			`);
// 		}

// 		update_buttons() {
// 			const d = this.build_data();
// 			const ready = d.from_booking && d.to_booking && d.containers.length;
// 			const blocked = this.impact && (this.impact.errors || []).length;
// 			this.body.find(".ct-save").prop("disabled", !ready);
// 			this.body.find(".ct-submit").prop("disabled", !ready || !!blocked || this.impact_loading);
// 		}

// 		// ----- impact --------------------------------------------------------
// 		build_data() {
// 			const f = this.state.side.from;
// 			const t = this.state.side.to;
// 			return {
// 				transfer_type: this.state.type,
// 				posting_date: this.c_date.get_value(),
// 				reason: this.c_reason.get_value(),
// 				from_booking: f.booking,
// 				to_booking: t.booking,
// 				containers: [
// 					...f.out.map((n) => ({ direction: S2R, container_number: n })),
// 					...t.out.map((n) => ({ direction: R2S, container_number: n })),
// 				],
// 				route_mapping: this.state.routes.map((r) => ({
// 					waybill_route: r.waybill_route,
// 					to_route_row: r.to_route_row,
// 				})),
// 			};
// 		}

// 		schedule_impact() {
// 			clearTimeout(this.impact_timer);
// 			const d = this.build_data();
// 			if (!d.from_booking || !d.to_booking || !d.containers.length) {
// 				this.impact_seq++;
// 				this.impact = null;
// 				this.impact_loading = false;
// 				this.render_status();
// 				this.render_impact();
// 				this.render_routes();
// 				this.update_buttons();
// 				return;
// 			}
// 			this.impact_loading = true;
// 			this.render_impact();
// 			this.render_routes();
// 			this.update_buttons();
// 			this.impact_timer = setTimeout(() => this.fetch_impact(), 350);
// 		}

// 		fetch_impact() {
// 			const d = this.build_data();
// 			const seq = ++this.impact_seq;
// 			frappe.call({
// 				method: `${CT_PATH}.get_page_impact`,
// 				args: { data: d },
// 				callback: (r) => {
// 					if (seq !== this.impact_seq) return;
// 					this.impact = r.message || null;
// 					this.impact_loading = false;
// 					// drop route selections whose waybill route is no longer in this transfer
// 					const valid = new Set(((this.impact && this.impact.mismatches) || []).map((m) => m.row));
// 					this.state.routes = this.state.routes.filter((x) => valid.has(x.waybill_route));
// 					this.render_status();
// 					this.render_impact();
// 					this.render_routes();
// 					this.update_buttons();
// 				},
// 				error: () => {
// 					if (seq !== this.impact_seq) return;
// 					this.impact_loading = false;
// 					this.render_impact();
// 					this.render_routes();
// 					this.update_buttons();
// 				},
// 			});
// 		}

// 		// ----- route selection -----------------------------------------------
// 		open_routes() {
// 			frappe.call({
// 				method: `${CT_PATH}.get_page_route_data`,
// 				args: { data: this.build_data() },
// 				freeze: true,
// 				callback: (r) => {
// 					const data = r.message || {};
// 					if (!data.enabled) {
// 						frappe.msgprint(__("Enable 'Allow Transfer Between Different Routes' in Fleeto Settings."));
// 						return;
// 					}
// 					if (!(data.items || []).length) {
// 						frappe.msgprint(__("All waybill routes are already on the receiver booking."));
// 						return;
// 					}
// 					this.show_route_dialog(data.items, data.routes || {});
// 				},
// 			});
// 		}

// 		show_route_dialog(items, routes) {
// 			// numbered labels keep every option unique even when a booking has two identical route rows
// 			const options = {};
// 			Object.keys(routes).forEach((b) => {
// 				options[b] = (routes[b] || []).map((x, i) => ({ name: x.name, label: `${i + 1}. ${x.label}`, text: x.label }));
// 			});
// 			const select_options = (b) => "\n" + (options[b] || []).map((o) => o.label).join("\n");
// 			const label_of = (b, row_name) => {
// 				const o = (options[b] || []).find((x) => x.name === row_name);
// 				return o ? o.label : "";
// 			};
// 			const current = {};
// 			this.state.routes.forEach((r) => (current[r.waybill_route] = r.to_route_row));

// 			const destinations = [...new Set(items.map((i) => i.dst))];
// 			const fields = [
// 				{
// 					fieldname: "note",
// 					fieldtype: "HTML",
// 					options: `<p class="text-muted">${__("Pick the receiver booking route for each waybill route. Leave a row blank to keep its current route.")}</p>`,
// 				},
// 			];
// 			if (destinations.length === 1) {
// 				fields.push({
// 					fieldname: "apply_all",
// 					fieldtype: "Select",
// 					label: __("Use for all"),
// 					options: select_options(destinations[0]),
// 					change() {
// 						const v = this.get_value();
// 						if (!v) return;
// 						items.forEach((_it, i) => d.set_value(`m${i}`, v));
// 					},
// 				});
// 			}
// 			items.forEach((it, i) => {
// 				fields.push({
// 					fieldname: `m${i}`,
// 					fieldtype: "Select",
// 					label: `${it.waybill}: ${it.text}`,
// 					options: select_options(it.dst),
// 					default: label_of(it.dst, current[it.row] || it.selected),
// 				});
// 			});

// 			const d = new frappe.ui.Dialog({
// 				title: __("Select routes"),
// 				size: "large",
// 				fields,
// 				primary_action_label: __("Apply"),
// 				primary_action: (values) => {
// 					const rows = [];
// 					items.forEach((it, i) => {
// 						const label = values[`m${i}`];
// 						const opt = label ? (options[it.dst] || []).find((x) => x.label === label) : null;
// 						if (opt) {
// 							rows.push({
// 								waybill_route: it.row,
// 								to_route_row: opt.name,
// 								waybill: it.waybill,
// 								from_route: it.text,
// 								to_route: opt.text,
// 							});
// 						}
// 					});
// 					this.state.routes = rows;
// 					d.hide();
// 					this.render_routes();
// 					this.schedule_impact();
// 				},
// 			});
// 			d.show();
// 		}

// 		// ----- save / submit -------------------------------------------------
// 		save(submit) {
// 			const d = this.build_data();
// 			if (!d.from_booking || !d.to_booking || !d.containers.length) {
// 				frappe.msgprint(__("Select both bookings and move at least one container."));
// 				return;
// 			}
// 			if (!d.reason || !String(d.reason).trim()) {
// 				frappe.msgprint(__("Reason is mandatory."));
// 				return;
// 			}
// 			const run = () =>
// 				frappe.call({
// 					method: `${CT_PATH}.save_transfer`,
// 					args: { data: d, name: this.state.name, submit: submit ? 1 : 0 },
// 					freeze: true,
// 					freeze_message: submit ? __("Submitting transfer...") : __("Saving draft..."),
// 					callback: (r) => {
// 						const res = r.message || {};
// 						if (!res.name) return;
// 						this.state.name = res.name;
// 						if (res.docstatus === 1) {
// 							frappe.show_alert({ message: __("Transfer {0} submitted", [res.name]), indicator: "green" });
// 							frappe.set_route("Form", CT_DOCTYPE, res.name);
// 						} else {
// 							frappe.show_alert({ message: __("Draft {0} saved", [res.name]), indicator: "green" });
// 							this.render_status();
// 						}
// 					},
// 				});
// 			if (submit) {
// 				frappe.confirm(__("Submit this transfer? Waybills and container slots will be updated."), run);
// 			} else {
// 				run();
// 			}
// 		}
// 	}
// })();

(function () {
	const CT_PATH = "fleeto.fleeto.doctype.fleeto_container_transfer.fleeto_container_transfer";
	const CT_DOCTYPE = "Fleeto Container Transfer";
	const S2R = "Sender to Receiver";
	const R2S = "Receiver to Sender";

	const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
	const fe_short = (v) => (v === "Full" ? "F" : v === "Empty" ? "E" : "-");
	const signed = (n) => (n > 0 ? `+${n}` : `${n}`);
	const form_link = (dt, name) =>
		`<a href="/app/${dt.toLowerCase().replace(/ /g, "-")}/${encodeURIComponent(name)}" target="_blank">${esc(name)}</a>`;

	const STYLE = `
	<style>
		.ct-wrap { display: flex; flex-direction: column; gap: 12px; padding-bottom: 24px; }
		.ct-card { background: var(--card-bg); border: 1px solid var(--border-color); border-radius: var(--border-radius-lg, 10px); padding: 14px 16px; }
		.ct-head-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
		.ct-grids { display: grid; grid-template-columns: minmax(0, 1fr) 120px minmax(0, 1fr); gap: 12px; align-items: start; }
		.ct-mid { display: flex; flex-direction: column; align-items: center; gap: 8px; padding-top: 70px; text-align: center; }
		.ct-mid-label { color: var(--text-muted); font-size: var(--text-sm); }
		.ct-scroll { max-height: 340px; overflow-y: auto; border-top: 1px solid var(--border-color); }
		.ct-table { width: 100%; font-size: var(--text-sm); }
		.ct-table th { color: var(--text-muted); font-weight: 500; padding: 5px 6px; position: sticky; top: 0; background: var(--card-bg); }
		.ct-table td { padding: 5px 6px; border-top: 1px solid var(--border-color); }
		.ct-in td { background: rgba(59, 130, 246, 0.12); border-top: 1px dashed #3b82f6; font-weight: 600; }
		.ct-out td { background: rgba(245, 158, 11, 0.12); }
		.ct-impact-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; }
		.ct-impact-grid ul { list-style: none; padding: 0; margin: 4px 0 0; }
		.ct-impact-grid li { padding: 3px 0; }
		.ct-dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 8px; }
		.ct-dot.orange { background: #f59e0b; }
		.ct-dot.red { background: #ef4444; }
		.ct-dot.green { background: #22c55e; }
		.ct-actions { display: flex; gap: 8px; }

		.ct-details { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 4px 14px; font-size: var(--text-sm); margin-bottom: 8px; }
		.ct-details .k { color: var(--text-muted); display: block; font-size: var(--text-xs); }
		.ct-details .v { word-break: break-word; }
		.ct-sub { margin-bottom: 8px; }
		.ct-sub > summary { cursor: pointer; font-weight: 500; margin-bottom: 4px; }
		.ct-sub table { width: 100%; font-size: var(--text-sm); }
		.ct-sub th { color: var(--text-muted); font-weight: 500; padding: 3px 6px; }
		.ct-sub td { padding: 3px 6px; border-top: 1px solid var(--border-color); }
		.ct-rg { display: grid; grid-template-columns: minmax(0, 1fr) 24px minmax(0, 1.2fr); gap: 8px; align-items: center; padding: 10px 0; border-top: 1px solid var(--border-color); }
		.ct-rg .arrow { text-align: center; color: var(--text-muted); }
		.ct-rg .cur small { display: block; color: var(--text-muted); }
		.ct-rg .st { font-size: var(--text-xs); margin-top: 4px; }
		.ct-rg .st.change { color: #16a34a; }
		.ct-rg .st.keep { color: var(--text-muted); }
		@media (max-width: 900px) {
			.ct-head-grid, .ct-impact-grid { grid-template-columns: 1fr; }
			.ct-grids { grid-template-columns: 1fr; }
			.ct-mid { padding-top: 0; flex-direction: row; justify-content: center; }
			.ct-details { grid-template-columns: 1fr; }
			.ct-rg { grid-template-columns: 1fr; }
			.ct-rg .arrow { display: none; }
		}
	</style>`;

	frappe.pages["container-transfer"].on_page_load = function (wrapper) {
		const page = frappe.ui.make_app_page({
			parent: wrapper,
			title: __("Container Transfer"),
			single_column: true,
		});
		wrapper.ct = new ContainerTransferPage(page);
	};

	class ContainerTransferPage {
		constructor(page) {
			this.page = page;
			this.body = $(page.main);
			this.options = {};
			this.state = this.blank_state();
			this.impact = null;
			this.impact_loading = false;
			this.impact_timer = null;
			this.impact_seq = 0;
			this.route_data = null;

			this.page.set_secondary_action(__("New Transfer"), () => this.reset());
			this.make_layout();
			this.make_controls();
			this.bind_events();
			this.render_all();

			frappe.call({
				method: `${CT_PATH}.get_transfer_options`,
				callback: (r) => {
					this.options = r.message || {};
					this.apply_options();
				},
			});
		}

		// ----- state ---------------------------------------------------------
		blank_side() {
			// out = containers ticked and moved with the Move button (leaving this booking)
			return { booking: null, info: null, containers: [], tick: new Set(), out: [], search: "" };
		}

		blank_state() {
			// routes = receiver routes picked in the Route selection card:
			// { waybill_route, to_route_row, waybill, from_route, to_route }
			return { name: null, type: "Move", side: { from: this.blank_side(), to: this.blank_side() }, routes: [] };
		}

		reset() {
			this.state = this.blank_state();
			this.impact = null;
			this.route_data = null;
			this.impact_loading = false;
			clearTimeout(this.impact_timer);
			this.c_from.set_value("");
			this.c_to.set_value("");
			this.c_reason.set_value("");
			this.c_date.set_value(frappe.datetime.get_today());
			this.apply_options();
			this.render_all();
		}

		// ----- layout --------------------------------------------------------
		make_layout() {
			this.body.html(`
				${STYLE}
				<div class="ct-wrap">
					<div class="ct-card">
						<div class="ct-head-grid">
							<div class="ct-f-type"></div>
							<div class="ct-f-from"></div>
							<div class="ct-f-to"></div>
							<div class="ct-f-date"></div>
						</div>
						<div class="ct-f-reason"></div>
						<div class="ct-status"></div>
					</div>
					<div class="ct-grids">
						<div class="ct-card ct-side" data-side="from"></div>
						<div class="ct-mid"></div>
						<div class="ct-card ct-side" data-side="to"></div>
					</div>
					<div class="ct-card ct-impact"></div>
					<div class="ct-card ct-routes-card" style="display:none"></div>
					<div class="ct-actions">
						<button type="button" class="btn btn-default ct-save">${__("Save draft")}</button>
						<button type="button" class="btn btn-primary ct-submit">${__("Submit transfer")}</button>
					</div>
				</div>
			`);
		}

		make_controls() {
			const mk = (sel, df) => {
				const c = frappe.ui.form.make_control({
					parent: this.body.find(sel),
					df,
					render_input: true,
				});
				c.refresh();
				return c;
			};
			const booking_query = (other) => () => ({
				filters: { docstatus: ["<", 2], name: ["!=", this.state.side[other].booking || ""] },
			});

			this.c_type = mk(".ct-f-type", {
				fieldtype: "Select",
				fieldname: "transfer_type",
				label: __("Transfer Type"),
				options: "Move",
				default: "Move",
				change: () => this.on_type(),
			});
			this.c_from = mk(".ct-f-from", {
				fieldtype: "Link",
				fieldname: "from_booking",
				label: __("From Booking (Sender)"),
				options: "Sales Order",
				get_query: booking_query("to"),
				change: () => this.on_booking("from"),
			});
			this.c_to = mk(".ct-f-to", {
				fieldtype: "Link",
				fieldname: "to_booking",
				label: __("To Booking (Receiver)"),
				options: "Sales Order",
				get_query: booking_query("from"),
				change: () => this.on_booking("to"),
			});
			this.c_date = mk(".ct-f-date", {
				fieldtype: "Date",
				fieldname: "posting_date",
				label: __("Posting Date"),
				default: frappe.datetime.get_today(),
			});
			this.c_date.set_value(frappe.datetime.get_today());
			this.c_reason = mk(".ct-f-reason", {
				fieldtype: "Data",
				fieldname: "reason",
				label: __("Reason (mandatory)"),
				reqd: 1,
			});
		}

		apply_options() {
			const o = this.options || {};
			if (!("move" in o)) return;
			if (!o.move && !o.swap) {
				frappe.msgprint(__("Container Transfer is disabled in Fleeto Settings."));
				return;
			}
			const opts = [];
			if (o.move) opts.push("Move");
			if (o.swap) opts.push("Swap");
			this.c_type.df.options = opts.join("\n");
			this.c_type.set_options();
			this.state.type = opts[0];
			this.c_type.set_value(opts[0]);
			this.render_all();
		}

		bind_events() {
			this.body.on("change", ".ct-tick", (e) => {
				const el = e.currentTarget;
				const s = this.state.side[$(el).attr("data-side")];
				const c = $(el).attr("data-c");
				if (el.checked) s.tick.add(c);
				else s.tick.delete(c);
				this.render_mid();
			});
			this.body.on("input", ".ct-search", (e) => {
				const side = $(e.currentTarget).attr("data-side");
				this.state.side[side].search = e.currentTarget.value;
				this.render_rows(side);
			});
			this.body.on("click", ".ct-move", (e) => this.on_move($(e.currentTarget).attr("data-dir")));
			this.body.on("change", ".ct-route-pick", (e) =>
				this.pick_route(parseInt($(e.currentTarget).attr("data-g"), 10), e.currentTarget.value)
			);
			this.body.on("click", ".ct-routes-suggest", () => this.apply_suggestions());
			this.body.on("click", ".ct-routes-clear", () => {
				this.state.routes = [];
				this.render_routes();
				this.schedule_impact();
			});
			this.body.on("click", ".ct-save", () => this.save(false));
			this.body.on("click", ".ct-submit", () => this.save(true));
		}

		// ----- control handlers ----------------------------------------------
		on_type() {
			const v = this.c_type.get_value() || "Move";
			if (v === this.state.type) return;
			this.state.type = v;
			if (v !== "Swap") {
				this.state.side.to.out = [];
				this.state.side.to.tick.clear();
			}
			this.render_all();
			this.schedule_impact();
		}

		on_booking(side) {
			const control = side === "from" ? this.c_from : this.c_to;
			const value = control.get_value() || null;
			const s = this.state.side[side];
			if (value === s.booking) return;

			// different routes are not allowed unless Fleeto Settings says so: refuse the booking right away
			const other = this.state.side[side === "from" ? "to" : "from"].booking;
			if (value && other && !this.options.diff_routes) {
				frappe.call({
					method: `${CT_PATH}.check_booking_routes`,
					args: {
						from_booking: side === "from" ? value : other,
						to_booking: side === "from" ? other : value,
					},
					callback: (r) => {
						const res = r.message || {};
						if (res.ok) {
							this.apply_booking(side, value);
							return;
						}
						frappe.msgprint({ title: __("Different routes"), message: esc(res.message), indicator: "red" });
						// put the previous booking back (same value as the state, so nothing else runs)
						control.set_value(s.booking || "");
					},
				});
				return;
			}
			this.apply_booking(side, value);
		}

		apply_booking(side, value) {
			// containers staged on either side depend on the bookings, so start that side again
			this.state.side[side] = this.blank_side();
			this.state.side[side].booking = value;
			this.state.routes = [];
			this.state.side[side === "from" ? "to" : "from"].tick.clear();
			this.impact = null;
			this.route_data = null;
			this.render_all();
			if (!value) {
				this.schedule_impact();
				return;
			}
			frappe.call({
				method: `${CT_PATH}.get_booking_summary`,
				args: { booking: value },
				callback: (r) => {
					if (this.state.side[side].booking !== value) return;
					const sum = r.message || {};
					this.state.side[side].info = sum;
					this.state.side[side].containers = sum.containers || [];
					this.render_all();
				},
			});
		}

		on_move(dir) {
			const src = dir === "s2r" ? "from" : "to";
			const s = this.state.side[src];
			// ticked containers become the containers leaving this booking (none ticked = clear)
			s.out = s.containers.map((c) => c.container_number).filter((n) => s.tick.has(n));
			this.render_all();
			this.schedule_impact();
		}

		// ----- render --------------------------------------------------------
		render_all() {
			this.render_status();
			this.render_side("from");
			this.render_mid();
			this.render_side("to");
			this.render_impact();
			this.render_routes();
			this.update_buttons();
		}

		render_status() {
			const bits = [];
			if (this.state.name) {
				bits.push(`${__("Draft")}: ${form_link(CT_DOCTYPE, this.state.name)}`);
			}
			if (this.impact && this.impact.route_changed) {
				bits.push(`<span class="indicator-pill orange">${__("Route changed")}</span>`);
			}
			this.body.find(".ct-status").html(bits.length ? `<div style="margin-top:8px">${bits.join(" &nbsp; ")}</div>` : "");
		}

		// booking header fields and booking routes of one side
		details_html(info) {
			const details = info.details || [];
			if (!details.length) return "";
			const fmt = (d) => {
				if (!d.value) return "-";
				if (d.fieldtype === "Date") return esc(frappe.datetime.str_to_user(d.value));
				return esc(d.value);
			};
			const grid = details
				.map((d) => `<div><span class="k">${esc(d.label)}</span><span class="v">${fmt(d)}</span></div>`)
				.join("");
			const routes = info.routes || [];
			const route_rows = routes
				.map(
					(r, i) => `<tr><td>${i + 1}</td><td>${esc(r.route_name || "-")}</td><td>${esc(r.activity || "-")}</td>
						<td>${esc(r.loading || "-")} &rarr; ${esc(r.off_loading || "-")}</td></tr>`
				)
				.join("");
			return `
				<details class="ct-sub" open>
					<summary>${__("Booking details")}</summary>
					<div class="ct-details">${grid}</div>
				</details>
				<details class="ct-sub">
					<summary>${__("Booking routes")} (${routes.length})</summary>
					${
						routes.length
							? `<table><thead><tr><th>#</th><th>${__("Route")}</th><th>${__("Activity")}</th><th>${__("Loading")} &rarr; ${__("Off-loading")}</th></tr></thead><tbody>${route_rows}</tbody></table>`
							: `<span class="text-muted">${__("No routes")}</span>`
					}
				</details>`;
		}

		render_side(side) {
			const st = this.state;
			const s = st.side[side];
			const other = st.side[side === "from" ? "to" : "from"];
			const $card = this.body.find(`.ct-side[data-side="${side}"]`);
			const label = side === "from" ? __("Sender") : __("Receiver");

			if (!s.booking) {
				$card.html(`<div class="text-muted">${label}: ${__("select a booking")}</div>`);
				return;
			}
			const info = s.info || {};
			const selectable = side === "from" || st.type === "Swap";
			const incoming = other.out.length;

			$card.html(`
				<div><b>${label}: ${__("{0} containers of {1} booked", [s.containers.length, info.booked || 0])}</b>
					${incoming ? `<span class="text-muted"> (${__("+{0} incoming", [incoming])})</span>` : ""}</div>
				<div class="text-muted small" style="margin:2px 0 8px">
					${form_link("Sales Order", s.booking)}
					${info.customer ? " &middot; " + esc(info.customer) : ""}
					${info.project ? " &middot; " + form_link("Project", info.project) : ""}
					${info.shipping_line ? " &middot; " + esc(info.shipping_line) : ""}
				</div>
				${this.details_html(info)}
				<input type="text" class="form-control input-sm ct-search" data-side="${side}"
					placeholder="${__("Search container or activity")}" value="${esc(s.search)}" style="margin-bottom:8px">
				<div class="ct-scroll">
					<table class="ct-table">
						<thead><tr>
							${selectable ? `<th style="width:44px">${__("Move")}</th>` : ""}
							<th>${__("Container")}</th><th>${__("Last activity")}</th><th style="width:40px">${__("F/E")}</th>
						</tr></thead>
						<tbody class="ct-rows" data-side="${side}"></tbody>
					</table>
				</div>
			`);
			this.render_rows(side);
		}

		render_rows(side) {
			const st = this.state;
			const s = st.side[side];
			const other = st.side[side === "from" ? "to" : "from"];
			const selectable = side === "from" || st.type === "Swap";
			const term = (s.search || "").trim().toLowerCase();
			const match = (c) =>
				!term ||
				(c.container_number || "").toLowerCase().includes(term) ||
				(c.last_activity || "").toLowerCase().includes(term);
			const own_fe = fe_short((s.info || {}).full_empty);

			const own = s.containers.filter(match).map((c) => {
				const staged = s.out.includes(c.container_number);
				const checked = s.tick.has(c.container_number) ? "checked" : "";
				return `<tr class="${staged ? "ct-out" : ""}">
					${selectable ? `<td><input type="checkbox" class="ct-tick" data-side="${side}" data-c="${esc(c.container_number)}" ${checked}></td>` : ""}
					<td>${esc(c.container_number)}</td>
					<td class="text-muted">${esc(c.last_activity || "-")}</td>
					<td>${own_fe}</td></tr>`;
			});

			// containers arriving from the other booking
			const in_fe = fe_short((other.info || {}).full_empty);
			const arriving = other.out
				.filter((n) => !term || n.toLowerCase().includes(term))
				.map(
					(n) => `<tr class="ct-in">
					${selectable ? "<td></td>" : ""}
					<td>${esc(n)}</td><td>${__("Incoming")}</td><td>${in_fe}</td></tr>`
				);

			const rows = own.concat(arriving).join("");
			this.body
				.find(`.ct-rows[data-side="${side}"]`)
				.html(rows || `<tr><td colspan="4" class="text-muted">${__("No containers")}</td></tr>`);
		}

		render_mid() {
			const swap = this.state.type === "Swap";
			const word = swap ? __("Swap") : __("Move");
			const n_from = this.state.side.from.tick.size;
			const n_to = this.state.side.to.tick.size;
			this.body.find(".ct-mid").html(`
				<div class="ct-mid-label">${word}</div>
				<button type="button" class="btn btn-sm btn-default ct-move" data-dir="s2r">${word} &rarr; (${n_from})</button>
				${swap ? `<button type="button" class="btn btn-sm btn-default ct-move" data-dir="r2s">&larr; ${word} (${n_to})</button>` : ""}
			`);
		}

		render_impact() {
			const $box = this.body.find(".ct-impact");
			const im = this.impact;
			if (this.impact_loading) {
				$box.html(`<b>${__("Impact before submit")}</b><p class="text-muted" style="margin-top:6px">${__("Checking...")}</p>`);
				return;
			}
			if (!im) {
				$box.html(`<b>${__("Impact before submit")}</b>
					<p class="text-muted" style="margin-top:6px">${__("Select both bookings, tick containers and press Move to see the impact.")}</p>`);
				return;
			}

			const li = (cls, text) => `<li><span class="ct-dot ${cls}"></span>${esc(text)}</li>`;
			const on = [];
			on.push(__("{0} waybill(s) re-pointed to the receiver booking", [im.waybills.length]));
			if (im.repriced) on.push(__("Revenue and lolo re-priced for {0} route row(s) from the receiver route rate", [im.repriced]));
			if (im.mapped) on.push(__("{0} waybill route(s) switched to the selected receiver route", [im.mapped]));
			on.push(__("Trip money and diesel stay on the waybills"));
			on.push(__("Booking status and route flags re-run for both bookings"));
			Object.keys(im.new_rows || {}).forEach((b) => {
				on.push(__("{0} new container row(s) added to {1}", [im.new_rows[b], b]));
			});
			Object.keys(im.qty_delta || {}).forEach((b) => {
				on.push(__("Container qty of {0}: {1}", [b, signed(im.qty_delta[b])]));
			});

			const checks = [];
			(im.errors || []).forEach((e) => checks.push(li("red", __("Blocked: {0}", [e]))));
			(im.warnings || []).forEach((w) => checks.push(li("orange", w)));
			if (im.route_changed) checks.push(li("orange", __("Route changed: a waybill route is not on the receiver booking")));
			const c = im.counts || {};
			checks.push(
				li("green", __("Receiver: {0} of {1} present, {2} free", [c.to_present || 0, c.to_booked || 0, c.to_free_slots || 0]))
			);
			if (!(im.errors || []).length) checks.push(li("green", __("No blocking checks")));

			$box.html(`
				<b>${__("Impact before submit")}</b>
				<div class="ct-impact-grid" style="margin-top:8px">
					<div><div class="text-muted">${__("On submit")}</div>
						<ul>${on.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div>
					<div><div class="text-muted">${__("Checks")}</div>
						<ul>${checks.join("")}</ul></div>
				</div>
			`);
		}

		// ----- route selection (inline card) ---------------------------------
		load_route_data(seq) {
			frappe.call({
				method: `${CT_PATH}.get_page_route_data`,
				args: { data: this.build_data() },
				callback: (r) => {
					if (seq !== this.impact_seq) return;
					this.route_data = r.message || null;
					this.render_routes();
				},
			});
		}

		// best receiver route for a waybill route: same activity, loading, off-loading and route name
		suggest_for(item, routes) {
			const same = (a, b) => (a || "").trim().toLowerCase() === (b || "").trim().toLowerCase();
			let best = null;
			let best_score = 0;
			(routes || []).forEach((r) => {
				const score =
					(same(r.activity, item.activity) ? 3 : 0) +
					(same(r.loading, item.loading) ? 2 : 0) +
					(same(r.off_loading, item.off_loading) ? 2 : 0) +
					(same(r.route_name, item.route_name) ? 1 : 0);
				if (score > best_score) {
					best_score = score;
					best = r;
				}
			});
			return best_score >= 3 ? best : null; // ignore weak matches
		}

		// waybill routes that look the same are shown once, so the client picks once per group
		route_groups() {
			const data = this.route_data;
			if (!data) return [];
			const map = {};
			(data.items || []).forEach((it) => {
				const key = `${it.dst}|${it.text}`;
				(map[key] = map[key] || { dst: it.dst, text: it.text, sample: it, rows: [] }).rows.push(it);
			});
			return Object.values(map);
		}

		group_selection(g) {
			const chosen = this.state.routes.find((x) => g.rows.some((r) => r.row === x.waybill_route));
			return chosen ? chosen.to_route_row : "";
		}

		pick_route(gi, value) {
			const g = this.route_groups()[gi];
			if (!g) return;
			const ids = new Set(g.rows.map((r) => r.row));
			this.state.routes = this.state.routes.filter((x) => !ids.has(x.waybill_route));
			if (value) {
				const opt = ((this.route_data.routes || {})[g.dst] || []).find((r) => r.name === value);
				g.rows.forEach((it) =>
					this.state.routes.push({
						waybill_route: it.row,
						to_route_row: value,
						waybill: it.waybill,
						from_route: it.text,
						to_route: opt ? opt.label : "",
					})
				);
			}
			this.render_routes();
			this.schedule_impact();
		}

		apply_suggestions() {
			this.route_groups().forEach((g, gi) => {
				if (this.group_selection(g)) return; // never overwrite a choice the user made
				const s = this.suggest_for(g.sample, (this.route_data.routes || {})[g.dst]);
				if (s) this.pick_route(gi, s.name);
			});
		}

		render_routes() {
			const $box = this.body.find(".ct-routes-card");
			const d = this.build_data();
			const ready = d.from_booking && d.to_booking && d.containers.length;
			if (!this.options.diff_routes || !ready) {
				$box.hide().empty();
				return;
			}
			const head = (extra) => `
				<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
					<b>${__("Route selection")}</b><span>${extra || ""}</span>
				</div>`;
			const note = (text) => `<p class="text-muted" style="margin:6px 0 0">${text}</p>`;

			if (!this.impact) {
				$box.show().html(head() + note(__("Checking...")));
				return;
			}
			const need = (this.impact.mismatches || []).length;
			if (!need) {
				$box.show().html(head() + note(__("All waybill routes are already on the receiver booking. Nothing to change.")));
				return;
			}
			const groups = this.route_groups();
			if (!groups.length) {
				$box.show().html(head() + note(__("Checking...")));
				return;
			}

			const rows = groups
				.map((g, gi) => {
					const routes = (this.route_data.routes || {})[g.dst] || [];
					const sel = this.group_selection(g);
					const sug = this.suggest_for(g.sample, routes);
					const opts =
						`<option value="">${__("Keep current route")}</option>` +
						routes
							.map(
								(r, i) =>
									`<option value="${esc(r.name)}" ${r.name === sel ? "selected" : ""}>${i + 1}. ${esc(r.label)}${
										sug && sug.name === r.name ? " (" + __("suggested") + ")" : ""
									}</option>`
							)
							.join("");
					const n = g.rows.length;
					return `<div class="ct-rg">
						<div class="cur"><b>${esc(g.text)}</b>
							<small>${__("{0} waybill(s)", [n])}: ${esc(g.rows.slice(0, 3).map((r) => r.waybill).join(", "))}${n > 3 ? " ..." : ""}</small></div>
						<div class="arrow">&rarr;</div>
						<div><select class="form-control input-sm ct-route-pick" data-g="${gi}">${opts}</select>
							<div class="st ${sel ? "change" : "keep"}">${sel ? "&#10003; " + __("Will change to the selected route") : __("Will keep its current route")}</div></div>
					</div>`;
				})
				.join("");

			const any_sug = groups.some(
				(g) => !this.group_selection(g) && this.suggest_for(g.sample, (this.route_data.routes || {})[g.dst])
			);
			$box.show().html(
				head(
					`${any_sug ? `<button type="button" class="btn btn-xs btn-default ct-routes-suggest">${__("Apply suggestions")}</button>` : ""}
					 ${this.state.routes.length ? `<button type="button" class="btn btn-xs btn-default ct-routes-clear">${__("Clear selection")}</button>` : ""}`
				) +
					note(
						__(
							"These waybill routes are not on the receiver booking. Choose the receiver route each one should use, or keep the current route."
						)
					) +
					rows
			);
		}

		update_buttons() {
			const d = this.build_data();
			const ready = d.from_booking && d.to_booking && d.containers.length;
			const blocked = this.impact && (this.impact.errors || []).length;
			this.body.find(".ct-save").prop("disabled", !ready);
			this.body.find(".ct-submit").prop("disabled", !ready || !!blocked || this.impact_loading);
		}

		// ----- impact --------------------------------------------------------
		build_data() {
			const f = this.state.side.from;
			const t = this.state.side.to;
			return {
				transfer_type: this.state.type,
				posting_date: this.c_date.get_value(),
				reason: this.c_reason.get_value(),
				from_booking: f.booking,
				to_booking: t.booking,
				containers: [
					...f.out.map((n) => ({ direction: S2R, container_number: n })),
					...t.out.map((n) => ({ direction: R2S, container_number: n })),
				],
				route_mapping: this.state.routes.map((r) => ({
					waybill_route: r.waybill_route,
					to_route_row: r.to_route_row,
				})),
			};
		}

		schedule_impact() {
			clearTimeout(this.impact_timer);
			const d = this.build_data();
			if (!d.from_booking || !d.to_booking || !d.containers.length) {
				this.impact_seq++;
				this.impact = null;
				this.route_data = null;
				this.impact_loading = false;
				this.render_status();
				this.render_impact();
				this.render_routes();
				this.update_buttons();
				return;
			}
			this.impact_loading = true;
			this.render_impact();
			this.render_routes();
			this.update_buttons();
			this.impact_timer = setTimeout(() => this.fetch_impact(), 350);
		}

		fetch_impact() {
			const d = this.build_data();
			const seq = ++this.impact_seq;
			frappe.call({
				method: `${CT_PATH}.get_page_impact`,
				args: { data: d },
				callback: (r) => {
					if (seq !== this.impact_seq) return;
					this.impact = r.message || null;
					this.impact_loading = false;
					// drop route selections whose waybill route is no longer in this transfer
					const valid = new Set(((this.impact && this.impact.mismatches) || []).map((m) => m.row));
					this.state.routes = this.state.routes.filter((x) => valid.has(x.waybill_route));
					// load the receiver routes for the selection card only when needed
					const need = this.options.diff_routes && this.impact && (this.impact.mismatches || []).length;
					if (need) this.load_route_data(seq);
					else this.route_data = null;
					this.render_status();
					this.render_impact();
					this.render_routes();
					this.update_buttons();
				},
				error: () => {
					if (seq !== this.impact_seq) return;
					this.impact_loading = false;
					this.render_impact();
					this.render_routes();
					this.update_buttons();
				},
			});
		}

		// ----- save / submit -------------------------------------------------
		save(submit) {
			const d = this.build_data();
			if (!d.from_booking || !d.to_booking || !d.containers.length) {
				frappe.msgprint(__("Select both bookings and move at least one container."));
				return;
			}
			if (!d.reason || !String(d.reason).trim()) {
				frappe.msgprint(__("Reason is mandatory."));
				return;
			}
			const run = () =>
				frappe.call({
					method: `${CT_PATH}.save_transfer`,
					args: { data: d, name: this.state.name, submit: submit ? 1 : 0 },
					freeze: true,
					freeze_message: submit ? __("Submitting transfer...") : __("Saving draft..."),
					callback: (r) => {
						const res = r.message || {};
						if (!res.name) return;
						this.state.name = res.name;
						if (res.docstatus === 1) {
							frappe.show_alert({ message: __("Transfer {0} submitted", [res.name]), indicator: "green" });
							frappe.set_route("Form", CT_DOCTYPE, res.name);
						} else {
							frappe.show_alert({ message: __("Draft {0} saved", [res.name]), indicator: "green" });
							this.render_status();
						}
					},
				});
			if (submit) {
				frappe.confirm(__("Submit this transfer? Waybills and container slots will be updated."), run);
			} else {
				run();
			}
		}
	}
})();