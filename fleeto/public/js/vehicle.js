frappe.ui.form.on("Vehicle", {
	refresh(frm) {
		setup_mark_vehicle_available_button(frm);
		render_vehicle_petroapp(frm);
		frm.set_df_property("make", "reqd", 0);
		frm.set_df_property("model", "reqd", 0);
	},

	validate(frm) {
		const license_plate = (frm.doc.license_plate || "").trim();
		if (!license_plate) return;
		if (/^[0-9]+ [A-Z]{2,}$/.test(license_plate)) return;
		frappe.msgprint({
			title: __("Invalid License Plate"),
			indicator: "red",
			message: __(
				"License Plate must be like {0} (numbers, a space, then 2 or more capital letters).",
				["1324 ADB"]
			),
		});
		frappe.validated = false;
	},
	onload(frm) {
		frm.set_df_property("make", "reqd", 0);
		frm.set_df_property("model", "reqd", 0);
	},
});

function setup_mark_vehicle_available_button(frm) {
	const label = __("Mark Vehicle Available");
	frm.remove_custom_button(label);

	if (frm.is_new()) {
		return;
	}
	if (!(frappe.user.has_role("System Manager") || frappe.session.user === "Administrator")) {
		return;
	}
	if ((frm.doc.custom_fleet_status || "Available") === "Available") {
		return;
	}

	frm.add_custom_button(label, () => {
		frappe.confirm(
			__("Mark this vehicle as Available and clear the unavailable reason?"),
			() => {
				frappe.call({
					method: "fleeto.api.waybill_cancel.mark_vehicle_available",
					args: { vehicle: frm.doc.name },
					freeze: true,
					callback(r) {
						frappe.show_alert({
							message: r.message?.message || __("Vehicle marked as Available."),
							indicator: "green",
						});
						frm.reload_doc();
					},
				});
			}
		);
	});
}

function render_vehicle_petroapp(frm) {
	const field = frm.get_field("custom_petroapp_html");
	if (!field) return;
	if (frm.is_new()) {
		field.$wrapper.html(
			`<p class="text-muted">${__("Save the vehicle to load PetroApp.")}</p>`
		);
		return;
	}
	const vehicle = frm.doc.name;
	frappe.call({
		method: "fleeto.api.vehicle.get_vehicle_petroapp",
		args: { vehicle },
		callback(r) {
			if (!frm.doc || frm.doc.name !== vehicle || !field.$wrapper.closest("body").length) {
				return;
			}
			field.$wrapper.html(vehicle_petroapp_html(r.message || {}));
		},
	});
}

function vehicle_petroapp_html(data) {
	if (!data.exists) {
		return `<p class="text-muted">${esc_vehicle_text(vehicle_petroapp_empty(data))}</p>`;
	}
	const vehicle = data.vehicle || {};
	const consumption = data.consumption || {};
	const trips = data.active_trips || [];
	const caption = [data.environment, data.account].filter(Boolean).join(" · ");
	return `
		<div style="font-family:'IBM Plex Sans',sans-serif;color:#1f272e;">
			<div style="display:flex;justify-content:space-between;gap:8px;align-items:baseline;margin-bottom:8px;">
				<div style="font-size:12px;font-weight:600;color:#5b6770;">${__("Vehicle")}</div>
				<div style="font-size:11px;color:#5b6770;">${esc_vehicle_text(caption)}</div>
			</div>
			<div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-bottom:14px;">
				${vehicle_fact(__("ID"), vehicle.id)}
				${vehicle_fact(__("Plate"), vehicle.plate)}
				${vehicle_fact(__("Arabic plate"), vehicle.arabic_plate)}
				${vehicle_fact(__("Branch"), vehicle.branch)}
				${vehicle_fact(__("Brand"), vehicle.brand)}
				${vehicle_fact(__("Model"), vehicle.model)}
				${vehicle_fact(__("Type"), vehicle.type)}
				${vehicle_fact(__("Fuel"), vehicle.fuel)}
				${vehicle_fact(__("Year"), vehicle.year)}
				${vehicle_fact(__("Active"), vehicle_yes_no(vehicle.active))}
				${vehicle_fact(__("Odometer"), vehicle.odometer)}
				${vehicle_fact(__("Structure"), vehicle.structure_no)}
				${vehicle_fact(__("Chassis"), vehicle.chassis)}
				${vehicle_fact(__("Trip on vehicle"), vehicle.trip_number)}
			</div>
			<div style="font-size:12px;font-weight:600;color:#5b6770;margin-bottom:6px;">${__(
				"Consumption"
			)}</div>
			<div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;">
				${vehicle_metric(__("Max SAR"), vehicle_money(consumption.max_sar), "#1f6fd1")}
				${vehicle_metric(__("Current SAR"), vehicle_money(consumption.current_sar), "#9f1239")}
				${vehicle_metric(__("Max liters"), vehicle_number(consumption.max_liters), "#1f272e")}
				${vehicle_metric(__("Current liters"), vehicle_number(consumption.current_liters), "#1f272e")}
			</div>
			<div style="font-size:12px;color:#5b6770;margin:6px 0 14px;">
				${esc_vehicle_text(consumption.method || __("—"))}
				${consumption.consumption_type ? " · " + esc_vehicle_text(consumption.consumption_type) : ""}
			</div>
			<div style="font-size:12px;font-weight:600;color:#5b6770;margin-bottom:6px;">${__(
				"Active trips"
			)}</div>
			${vehicle_trips_html(trips)}
		</div>
	`;
}

function vehicle_petroapp_empty(data) {
	if (data.reason === "no_plate") {
		return __("Set a license plate to look up this vehicle in PetroApp.");
	}
	if (data.reason === "disabled") {
		return __("PetroApp integration is disabled.");
	}
	if (data.reason === "not_found") {
		return __("No PetroApp vehicle for plate {0}.", [data.plate || ""]);
	}
	if (data.reason === "error") {
		return __("Could not load PetroApp for this vehicle.");
	}
	return __("No PetroApp vehicle for this record.");
}

function vehicle_trips_html(trips) {
	if (!trips.length) {
		return `<p class="text-muted" style="margin:0;">${__(
			"No active trip on this vehicle."
		)}</p>`;
	}
	const head = [
		__("Trip"),
		__("Branch"),
		__("Start"),
		__("End"),
		__("Max"),
		__("Consumed"),
		__("Remaining"),
		__("Status"),
		__("Fuel"),
	]
		.map(
			(label) =>
				`<th style="text-align:left;padding:6px 8px;font-weight:600;">${esc_vehicle_text(
					label
				)}</th>`
		)
		.join("");
	const body = trips
		.map((trip) => {
			return `<tr>
				<td style="padding:6px 8px;">${vehicle_trip_link(trip)}</td>
				<td dir="auto" style="padding:6px 8px;unicode-bidi:isolate;">${esc_vehicle_text(trip.branch)}</td>
				<td style="padding:6px 8px;">${esc_vehicle_text(trip.start)}</td>
				<td style="padding:6px 8px;">${esc_vehicle_text(trip.end)}</td>
				<td style="padding:6px 8px;white-space:nowrap;">${esc_vehicle_text(vehicle_money(trip.max))}</td>
				<td style="padding:6px 8px;white-space:nowrap;">${esc_vehicle_text(
					vehicle_money(trip.consumed)
				)}</td>
				<td style="padding:6px 8px;white-space:nowrap;">${esc_vehicle_text(
					vehicle_money(trip.remaining)
				)}</td>
				<td style="padding:6px 8px;">${esc_vehicle_text(vehicle_trip_status(trip.active))}</td>
				<td style="padding:6px 8px;">${esc_vehicle_text(trip.fuel)}</td>
			</tr>`;
		})
		.join("");
	return `<div style="overflow:auto;border:1px solid #d9dee3;border-radius:6px;">
		<table style="width:100%;border-collapse:collapse;font-size:12px;">
			<thead style="background:#f3f4f6;color:#5b6770;"><tr>${head}</tr></thead>
			<tbody>${body}</tbody>
		</table>
	</div>`;
}

function vehicle_trip_link(trip) {
	const label = esc_vehicle_text(trip.trip_number);
	if (!trip.waybill) return label;
	const href = frappe.utils.get_form_link("Project Waybill", trip.waybill);
	return `<a href="${esc_vehicle_text(href)}">${label}</a>`;
}

function vehicle_trip_status(value) {
	const text = String(value == null ? "" : value).toLowerCase();
	if (text === "active" || text === "1" || text === "true") return __("Active");
	if (text === "inactive" || text === "0" || text === "false") return __("Inactive");
	if (value == null || value === "") return __("—");
	return String(value);
}

function vehicle_fact(label, value) {
	const shown = value == null || value === "" ? __("—") : value;
	return `<div style="min-width:0;">
		<div style="font-size:11px;color:#5b6770;">${esc_vehicle_text(label)}</div>
		<div dir="auto" style="font-size:13px;font-weight:600;overflow:hidden;text-overflow:ellipsis;unicode-bidi:isolate;">
			${esc_vehicle_text(shown)}
		</div>
	</div>`;
}

function vehicle_metric(label, value, color) {
	return `<div style="border:1px solid #d9dee3;border-radius:6px;padding:8px 10px;background:#fff;">
		<div style="font-size:11px;color:#5b6770;">${esc_vehicle_text(label)}</div>
		<div style="font-size:16px;font-weight:600;color:${color};">${esc_vehicle_text(value)}</div>
	</div>`;
}

function vehicle_yes_no(value) {
	if (value == null || value === "") return "";
	const text = String(value).toLowerCase();
	if (text === "1" || text === "true" || text === "yes") return __("Yes");
	if (text === "0" || text === "false" || text === "no") return __("No");
	return String(value);
}

function vehicle_money(amount) {
	if (amount == null || amount === "") return __("—");
	return format_currency(amount);
}

function vehicle_number(amount) {
	if (amount == null || amount === "") return __("—");
	return format_number(amount);
}

function esc_vehicle_text(value) {
	return frappe.utils.escape_html(value == null ? "" : String(value));
}
