frappe.provide("fleeto.damage");

fleeto.damage.LOCATIONS = [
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

fleeto.damage.TYPES = [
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

fleeto.damage.open_selection_dialog = function (opts) {
	opts = opts || {};
	let selected_location = null;
	let selected_type = null;

	const option_btn = (value, group) =>
		`<button type="button" class="btn btn-default fleeto-damage-opt" data-group="${group}" data-value="${frappe.utils.escape_html(
			value
		)}" style="display:block;width:100%;margin:0 0 6px;text-align:left;">
			${frappe.utils.escape_html(value)}
		</button>`;

	const dialog = new frappe.ui.Dialog({
		title: opts.title || __("Damage Selection"),
		size: "large",
		fields: [
			{
				fieldname: "summary",
				fieldtype: "HTML",
			},
			{
				fieldname: "picker",
				fieldtype: "HTML",
			},
			{
				fieldname: "photo",
				label: __("Photo"),
				fieldtype: "Attach Image",
			},
			{
				fieldname: "notes",
				label: __("Notes"),
				fieldtype: "Small Text",
			},
		],
		primary_action_label: __("Add"),
		primary_action(values) {
			if (!selected_location || !selected_type) {
				frappe.msgprint(__("Select Location and Damage Type."));
				return;
			}
			const notes = ((values && values.notes) || "").trim();
			const photo = ((values && values.photo) || "").trim();
			const payload = {
				location: selected_location,
				damage_type: selected_type,
				notes,
				photo,
			};
			const existing_rows =
				typeof opts.get_existing === "function" ? opts.get_existing() || [] : [];
			const existing = existing_rows.some((row) => {
				return (
					(row.location || "").trim() === selected_location &&
					(row.damage_type || "").trim() === selected_type
				);
			});
			const add_row = () => {
				if (typeof opts.on_add === "function") {
					opts.on_add(payload);
				}
				selected_location = null;
				selected_type = null;
				dialog.set_value("photo", "");
				dialog.set_value("notes", "");
				paint();
				render_summary();
				frappe.show_alert({
					message: __("Added {0} · {1}", [payload.location, payload.damage_type]),
					indicator: "green",
				});
			};
			if (existing) {
				frappe.confirm(
					__("Damage already added: {0} · {1}. Add again?", [
						selected_location,
						selected_type,
					]),
					() => add_row()
				);
				return;
			}
			add_row();
		},
		secondary_action_label: opts.done_label || __("Done"),
		secondary_action() {
			if (typeof opts.on_done === "function") {
				opts.on_done();
			}
			dialog.hide();
		},
	});

	const render_summary = () => {
		if (!dialog.fields_dict.summary) return;
		const rows = typeof opts.get_existing === "function" ? opts.get_existing() || [] : [];
		if (!rows.length) {
			dialog.fields_dict.summary.$wrapper.html(
				`<p class="text-muted" style="margin:0 0 10px;">${__(
					"No damage lines yet. Add one or more below."
				)}</p>`
			);
			return;
		}
		const items = rows
			.map(
				(r) =>
					`<li><strong>${frappe.utils.escape_html(
						r.location || ""
					)}</strong> · ${frappe.utils.escape_html(r.damage_type || "")}${
						r.notes
							? ` <span class="text-muted">(${frappe.utils.escape_html(
									r.notes
							  )})</span>`
							: ""
					}</li>`
			)
			.join("");
		dialog.fields_dict.summary.$wrapper.html(
			`<div style="margin:0 0 10px;"><div style="font-weight:600;margin-bottom:4px;">${__(
				"Added damage"
			)} (${rows.length})</div><ul style="margin:0;padding-left:18px;">${items}</ul></div>`
		);
	};

	dialog.fields_dict.picker.$wrapper.html(`
		<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;">
			<div>
				<div style="background:#f8d7e3;padding:8px 10px;font-weight:600;margin-bottom:8px;">
					${__("Location")}
				</div>
				<div class="fleeto-damage-locations">
					${fleeto.damage.LOCATIONS.map((v) => option_btn(v, "location")).join("")}
				</div>
			</div>
			<div>
				<div style="background:#f8d7e3;padding:8px 10px;font-weight:600;margin-bottom:8px;">
					${__("Damage Type")}
				</div>
				<div class="fleeto-damage-types">
					${fleeto.damage.TYPES.map((v) => option_btn(v, "type")).join("")}
				</div>
			</div>
		</div>
		<p class="text-muted" style="margin-top:10px;margin-bottom:8px;">
			${__("Select Location and Damage Type, optionally add Photo and Notes, then Add.")}
		</p>
	`);

	const $wrap = dialog.fields_dict.picker.$wrapper;
	const paint = () => {
		$wrap.find(".fleeto-damage-opt").each(function () {
			const $btn = $(this);
			const group = $btn.data("group");
			const value = $btn.data("value");
			const active =
				(group === "location" && value === selected_location) ||
				(group === "type" && value === selected_type);
			$btn.css({
				background: active ? "#ffe566" : "",
				"font-weight": active ? "600" : "",
			});
		});
	};

	$wrap.on("click", ".fleeto-damage-opt", function () {
		const group = $(this).data("group");
		const value = $(this).data("value");
		if (group === "location") {
			selected_location = value;
		} else {
			selected_type = value;
		}
		paint();
	});

	render_summary();
	dialog.show();
	dialog.$wrapper.find(".modal-dialog").css("max-width", "720px");
	return dialog;
};
