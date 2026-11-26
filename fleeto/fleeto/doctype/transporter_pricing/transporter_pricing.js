frappe.ui.form.on("Transporter Pricing", {
	setup(frm) {
		frm.set_query("supplier", () => ({
			filters: { is_transporter: 1, disabled: 0 },
		}));
	},
	refresh(frm) {
		frm.set_df_property("rates", "hidden", 1);
		frm.set_df_property("section_rates", "hidden", 1);
		if (!frm.is_new()) {
			frm.set_df_property("supplier", "read_only", 1);
		}
		render_transporter_pricing_ui(frm);
	},
	supplier(frm) {
		render_transporter_pricing_ui(frm);
	},
});

const TP_CITY_SEP = " - ";

function tp_norm_trip(value) {
	const v = (value || "").trim();
	if (v === "OneWay" || v.toLowerCase() === "one way") return "One Way";
	if (v === "RoundTrip" || v.toLowerCase() === "round trip") return "Round Trip";
	return v || "One Way";
}

function tp_norm_op(value) {
	const v = (value || "").trim();
	if (!v) return "Empty";
	const lower = v.toLowerCase();
	if (lower === "empty") return "Empty";
	if (lower === "full") return "Full";
	return v;
}

function tp_compose_city_path(city_1, city_2, city_3, trip_category) {
	const trip = tp_norm_trip(trip_category);
	const c1 = (city_1 || "").trim();
	const c2 = (city_2 || "").trim();
	const c3 = (city_3 || "").trim();
	if (trip === "Round Trip") {
		return [c1, c2, c3].filter(Boolean).join(TP_CITY_SEP);
	}
	return [c1, c2].filter(Boolean).join(TP_CITY_SEP);
}

function tp_make_rate_key(trip_category, city_path, operation_type) {
	return [
		tp_norm_trip(trip_category),
		String(city_path || "")
			.trim()
			.toUpperCase(),
		tp_norm_op(operation_type),
	].join("|");
}

function render_transporter_pricing_ui(frm) {
	const wrap = frm.fields_dict.pricing_html && frm.fields_dict.pricing_html.$wrapper;
	if (!wrap) return;
	wrap.empty();

	const rates = frm.doc.rates || [];
	const cards = rates
		.map((row) => {
			const key = (row.rate_key || "").trim();
			const cities = [row.city_1, row.city_2, row.city_3]
				.filter(Boolean)
				.map((c) => frappe.utils.escape_html(c))
				.join(" → ");
			return `
			<div class="tp-rate-card" data-rate-key="${frappe.utils.escape_html(key)}"
				style="border:1px solid #e2e8f0; border-radius:8px; padding:12px 14px; background:#fff;">
				<div class="d-flex justify-content-between align-items-start gap-2 flex-wrap">
					<div>
						<div style="font-weight:800; color:#0f172a; font-size:13px;">
							${frappe.utils.escape_html(row.city_path || "-")}
						</div>
						<div class="text-muted small mt-1">
							${frappe.utils.escape_html(row.trip_category || "")}
							· ${frappe.utils.escape_html(row.operation_type || "")}
							· ${flt(row.km)} km
						</div>
						<div class="text-muted small">${cities}</div>
					</div>
					<div class="text-right">
						<div style="font-weight:800; font-size:15px; color:#0f172a;">
							${format_currency(flt(row.price))}
						</div>
						<div class="mt-2">
							<button type="button" class="btn btn-xs btn-default tp-edit-rate">${__("Edit")}</button>
							<button type="button" class="btn btn-xs btn-default tp-remove-rate">${__("Remove")}</button>
						</div>
					</div>
				</div>
			</div>`;
		})
		.join("");

	wrap.html(`
		<style>
			.tp-rate-grid { display:grid; gap:10px; }
		</style>
		<div class="d-flex justify-content-between align-items-center mb-2 flex-wrap gap-2">
			<div class="text-muted small">
				${__("One shared outsource price per city path (no route mapping).")}
			</div>
			<button type="button" class="btn btn-sm btn-primary tp-add-rate">
				${__("Add City Path Price")}
			</button>
		</div>
		<div class="tp-rate-grid">
			${
				cards ||
				`<div class="text-muted p-3 text-center" style="border:1px dashed #cbd5e1; border-radius:8px;">
					${__("No city path prices yet.")}
				</div>`
			}
		</div>
	`);

	wrap.find(".tp-add-rate").on("click", () => open_transporter_path_rate_dialog(frm));
	wrap.find(".tp-edit-rate").on("click", function () {
		const key = ($(this).closest(".tp-rate-card").attr("data-rate-key") || "").trim();
		const row = (frm.doc.rates || []).find((r) => (r.rate_key || "").trim() === key);
		open_transporter_path_rate_dialog(frm, row);
	});
	wrap.find(".tp-remove-rate").on("click", function () {
		const key = ($(this).closest(".tp-rate-card").attr("data-rate-key") || "").trim();
		remove_transporter_path_rate(frm, key);
	});
}

function remove_transporter_path_rate(frm, rate_key) {
	const key = (rate_key || "").trim();
	if (!key) return;
	frm.doc.rates = (frm.doc.rates || []).filter((row) => (row.rate_key || "").trim() !== key);
	frm.refresh_field("rates");
	frm.dirty();
	render_transporter_pricing_ui(frm);
}

function open_transporter_path_rate_dialog(frm, existing) {
	const is_edit = !!(existing && (existing.rate_key || existing.city_path));
	const start_trip = tp_norm_trip(existing && existing.trip_category);

	const dialog = new frappe.ui.Dialog({
		title: is_edit ? __("Edit City Path Price") : __("Add City Path Price"),
		fields: [
			{
				fieldname: "trip_category",
				label: __("Trip"),
				fieldtype: "Select",
				options: "One Way\nRound Trip",
				reqd: 1,
				default: start_trip || "One Way",
				onchange() {
					toggle_transporter_city_3(dialog);
				},
			},
			{
				fieldname: "operation_type",
				label: __("Operation"),
				fieldtype: "Select",
				options: "Empty\nFull",
				reqd: 1,
				default: tp_norm_op(existing && existing.operation_type) || "Empty",
			},
			{
				fieldname: "km",
				label: __("Distance (km)"),
				fieldtype: "Float",
				default: flt(existing && existing.km),
				non_negative: 1,
			},
			{
				fieldname: "city_1",
				label: __("City 1"),
				fieldtype: "Link",
				options: "Transport City",
				reqd: 1,
				default: (existing && existing.city_1) || "",
			},
			{
				fieldname: "city_2",
				label: __("City 2"),
				fieldtype: "Link",
				options: "Transport City",
				reqd: 1,
				default: (existing && existing.city_2) || "",
			},
			{
				fieldname: "city_3",
				label: __("City 3"),
				fieldtype: "Link",
				options: "Transport City",
				default: (existing && existing.city_3) || "",
				description: __("For Round Trip, City 3 can differ from City 1."),
			},
			{
				fieldname: "price",
				label: __("Price"),
				fieldtype: "Currency",
				reqd: 1,
				default: flt(existing && existing.price),
				non_negative: 1,
				description: __("Shared outsource price for this city path."),
			},
		],
		primary_action_label: is_edit ? __("Update") : __("Add"),
		primary_action(values) {
			const trip = tp_norm_trip(values.trip_category);
			const op = tp_norm_op(values.operation_type);
			const city_1 = (values.city_1 || "").trim();
			const city_2 = (values.city_2 || "").trim();
			const city_3 = trip === "Round Trip" ? (values.city_3 || "").trim() : "";
			const price = flt(values.price);

			if (!city_1 || !city_2) {
				frappe.msgprint(__("Select City 1 and City 2."));
				return;
			}
			if (trip === "Round Trip" && !city_3) {
				frappe.msgprint(__("Select City 3 for Round Trip."));
				return;
			}
			if (price <= 0) {
				frappe.msgprint(__("Enter a price greater than zero."));
				return;
			}

			const city_path = tp_compose_city_path(city_1, city_2, city_3, trip);
			const rate_key = tp_make_rate_key(trip, city_path, op);
			const old_key = is_edit ? (existing.rate_key || "").trim() : "";

			if (
				(frm.doc.rates || []).some(
					(row) =>
						(row.rate_key || "").trim() === rate_key &&
						(row.rate_key || "").trim() !== old_key,
				)
			) {
				frappe.msgprint(__("This city path rate already exists."));
				return;
			}

			if (old_key) {
				frm.doc.rates = (frm.doc.rates || []).filter(
					(row) => (row.rate_key || "").trim() !== old_key,
				);
			}

			const rate_row = frm.add_child("rates");
			rate_row.rate_key = rate_key;
			rate_row.trip_category = trip;
			rate_row.operation_type = op;
			rate_row.city_1 = city_1;
			rate_row.city_2 = city_2;
			rate_row.city_3 = city_3;
			rate_row.city_path = city_path;
			rate_row.km = flt(values.km);
			rate_row.price = price;

			frm.refresh_field("rates");
			frm.dirty();
			dialog.hide();
			render_transporter_pricing_ui(frm);
			frappe.show_alert({
				message: is_edit ? __("City path price updated.") : __("City path price added."),
				indicator: "green",
			});
		},
	});

	dialog.show();
	toggle_transporter_city_3(dialog);
}

function toggle_transporter_city_3(dialog) {
	const trip = tp_norm_trip(dialog.get_value("trip_category"));
	dialog.set_df_property("city_3", "reqd", trip === "Round Trip" ? 1 : 0);
	dialog.set_df_property("city_3", "hidden", trip === "Round Trip" ? 0 : 1);
	if (trip !== "Round Trip") {
		dialog.set_value("city_3", "");
	}
}
