const DAMAGE_ACTIVITIES = [
	"",
	"Damage Collection",
	"Damage Delivery",
	"Damage Return",
	"Damage Repair",
];

const STANDARD_ACTIVITIES = [
	"",
	"Empty Collection",
	"Empty Delivery",
	"Full Receive",
	"Full Collection",
	"Full Delivery",
	"Port Shuttling",
	"Pull Out",
	"Live Loading",
	"Backload",
];

const ALL_ACTIVITIES = [
	"",
	"Empty Collection",
	"Empty Delivery",
	"Full Receive",
	"Full Collection",
	"Full Delivery",
	"Port Shuttling",
	"Pull Out",
	"Damage Collection",
	"Damage Delivery",
	"Damage Return",
	"Damage Repair",
	"Live Loading",
	"Backload",
];

// Indicator colours (local copy so this file does not depend on another script)
const PWB_STATUS_COLORS = {
	Create: "gray",
	Loading: "orange",
	Leave: "blue",
	Arrive: "purple",
	Delivered: "green",
	Canceled: "red",
	Damaged: "red",
	Invoiced: "green",
};

// Save after a confirmed change.
// Skips the route/container filter dialog (a rename / re-rate does not need it).
function auto_save_waybill(frm) {
	frm.flags = frm.flags || {};
	frm.flags.route_validation_done = true;
	frm.flags.container_validation_done = true;
	if (frm.doc.docstatus === 1) return frm.save("Update");
	if (frm.doc.docstatus === 0) return frm.save();
	return Promise.resolve();
}

frappe.ui.form.on("Project Waybill", {
	onload(frm) {
		// A fresh document load always starts without a finished route/material selection
		frm.flags = frm.flags || {};
		frm.flags.modal_selection_completed = false;

		// ONLY auto-populate defaults and sync scope on BRAND NEW docs.
		// Running these on existing docs fires async DB calls that overwrite values post-save.
		if (frm.is_new()) {
			if (!frm.doc.company) {
				frm.set_value("company", frappe.defaults.get_user_default("Company"));
			}
			if (frm.doc.project) {
				sync_customer_from_assignment(frm);
			} else if (frm.doc.customer) {
				sync_project_from_assignment(frm);
			}
			if (frm.doc.vehicle && !frm.doc.driver) {
				set_driver_from_vehicle(frm);
			} else if (frm.doc.driver && !frm.doc.vehicle) {
				set_vehicle_from_driver(frm);
			}
			if (frm.doc.project) {
				sync_allow_branch_deliveries_from_project(frm);
				sync_custom_calculation_from_project(frm);
				sync_waybill_type_from_project(frm, () => sync_invoicing_status_from_project(frm));
			}
		} else {
			// For existing docs, just load the calculation setting into memory without touching fields
			sync_custom_calculation_from_project(frm);
		}

		set_fleet_queries(frm);
		apply_project_field_visibility(frm);

		if (frm.doc.docstatus === 1) {
			setup_unlock_button(frm);
			apply_grid_controls(frm);
			lock_submitted_child_rows(frm, "containers");
			lock_submitted_child_rows(frm, "route_details");
			set_yard_options(frm);
		}
	},

	setup(frm) {
		frm.flags = frm.flags || {};
		frm.flags.route_validation_done = false;
		frm.flags.container_validation_done = false;
		frm.flags.route_validation_in_progress = false;

		frm.set_query("project", () => ({
			filters: { custom_cstatus: ["!=", "Hold"] },
		}));
	},

	refresh(frm) {
		if (frm.doc.docstatus === 0) {
			const default_status = get_default_way_bill_status(frm);
			if ((frm.doc.status || "").trim() !== default_status) {
				silent_set_value(frm, "status", default_status);
			}
		}

		// Only recalculate totals quietly if doc is editable
		if (frm.doc.docstatus === 0) {
			calculate_trip_totals_silent(frm);
		}

		// Booking (Sales Order) routes -> used to filter/fill Route Details (works after submit too)
		load_booking_routes(frm, () => set_fleet_queries(frm));
		build_container_snapshot(frm);
		build_route_snapshot(frm);

		setup_trip_expense_actions(frm);
		setup_cm_chargeable_route_actions(frm);
		setup_chargeable_invoice_actions(frm);
		apply_closed_chargeable_edit_lock(frm);
		set_fleet_queries(frm);
		setup_way_bill_status_ui(frm);
		setup_waybill_cancel_ui(frm);
		fleeto.way_bill.set_form_indicator(frm);
		frm.toggle_display("truck_driver_assign", frm.doc.docstatus === 1);
		setup_diesel_tab_ui(frm);
		render_trip_expenses_html(frm);
		update_activity_options(frm);
		setup_activity_tooltips(frm);
		load_activity_descriptions(frm, function () {
			setup_activity_tooltips(frm);
			update_all_row_tooltips(frm);
			set_yard_options(frm);
		});

		frm.flags = frm.flags || {};
		frm.flags.route_validation_done = false;
		frm.flags.container_validation_done = false;
		frm.flags.route_validation_in_progress = false;

		if (frm.doc.docstatus === 0) {
			setup_sales_order_search(frm);
		}
		apply_project_field_visibility(frm);

		// Guarantee the form remains clean on refresh for saved documents
		if (!frm.is_new()) {
			frm.doc.__unsaved = 0;
			frm.page.clear_indicator();
		}

		frm.fields_dict["containers"].grid.wrapper.on(
			"keydown",
			'input[data-fieldname="container_number"]',
			function (e) {
				if (e.key === " " || e.code === "Space" || e.which === 32) {
					e.preventDefault();
					return false;
				}
			}
		);

		if (frm.doc.docstatus === 1) {
			setup_unlock_button(frm);
			apply_grid_controls(frm);
			lock_submitted_child_rows(frm, "containers");
			lock_submitted_child_rows(frm, "route_details");
		}

		show_missing_pod_issue(frm);

		frappe.db
			.get_single_value("Fleeto Settings", "advanced_updation_user_role")
			.then((role) => {
				const allowed_role = role || "System Manager";

				const waybill_fields = [
					"customer_po",
					"cro_number",
					"yard",
					"operation_type",
					"remarks",
					"delivery_number",
					"yard_location",
					"container_qty",
					"shipment_number",
					"weight",
					"material",
					"customer_name",
					"shipment_type",
					"truck_qty",
					"pallet_qty",
					"to_type",
					"shipping_line",
					"vessel",
					"voy",
					"pol",
					"plant",
					"vessel_departure_date",
					"driver",
					"driver_name",
					"truck_driver_assign",
					"driver_iqama_number",
					"driver_phone_number",
					"driver_salary_code",
					"outsource_transport",
					"vehicle",
				];

				// Filter only fields that exist and have allow_on_submit turned on
				const eligible_fields = waybill_fields.filter((fieldname) => {
					const df = frappe.meta.get_docfield(frm.doctype, fieldname);
					return df && df.allow_on_submit;
				});

				// Apply permission check
				eligible_fields.forEach((fieldname) => {
					setPostSubmitFieldPermission(frm, fieldname, allowed_role);
				});
			});

		update_petroapp_diesel_headline(frm);

		// Status indicator beside the Waybill ID (set last so nothing overrides it)
		set_status_indicator(frm);
		setTimeout(() => set_status_indicator(frm), 0);
		render_diesel_adjustment_summary(frm);
		hide_diesel_journal_amount(frm);
		lock_posted_diesel_adjustments(frm);
		build_diesel_adjustment_snapshot(frm);
		render_trip_money_adjustment_summary(frm);
		lock_posted_trip_money_adjustments(frm);
		build_trip_money_adjustment_snapshot(frm);
		setup_trip_money_adjustment_buttons(frm);
		load_project_expense_perm_settings(frm);
	},

	on_submit(frm) {
		maybe_prompt_trip_money_for_stage(frm, null, "Submit");
	},

	before_save(frm) {
		if (cint(frm.doc.docstatus) !== 1) {
			return;
		}
		if (!can_add_diesel_extra_deduction(frm) && diesel_extra_deduction_rows_were_removed(frm)) {
			frappe.msgprint({
				title: __("Not Allowed"),
				message: diesel_extra_deduction_blocked_message(frm),
				indicator: "red",
			});
			return false;
		}
		if (!can_add_trip_extra_deduction(frm) && trip_money_extra_deduction_rows_were_removed(frm)) {
			frappe.msgprint({
				title: __("Not Allowed"),
				message: __(
					"You are not allowed to add, change, or remove Extra or Deduction on this project."
				),
				indicator: "red",
			});
			return false;
		}
		if (frm._fleeto_diesel_adj_remove_confirmed) {
			frm._fleeto_diesel_adj_remove_confirmed = false;
		} else {
			const removed_diesel = get_removed_diesel_adjustment_expenses(frm);
			if (removed_diesel.length) {
				return new Promise((resolve, reject) => {
					confirm_removed_diesel_adjustments(frm, removed_diesel, resolve, reject);
				});
			}
		}
		if (frm._fleeto_trip_money_adj_remove_confirmed) {
			frm._fleeto_trip_money_adj_remove_confirmed = false;
			return;
		}
		const removed_tm = get_removed_trip_money_adjustment_claims(frm);
		if (!removed_tm.length) {
			return;
		}
		return new Promise((resolve, reject) => {
			confirm_removed_trip_money_adjustments(frm, removed_tm, resolve, reject);
		});
	},

	diesel_adjustments_add(frm, cdt, cdn) {
		const row = locals[cdt] && locals[cdt][cdn];
		if (!can_add_diesel_extra_deduction(frm)) {
			if (row) {
				frappe.model.clear_doc(cdt, cdn);
			}
			frm.refresh_field("diesel_adjustments");
			frappe.msgprint({
				title: __("Not Allowed"),
				message: diesel_extra_deduction_blocked_message(frm),
				indicator: "red",
			});
			return;
		}
		if (row && !row.added_by) {
			frappe.model.set_value(cdt, cdn, "added_by", frappe.session.user);
		}
		if (row && !(row.adjustment_type || "").trim()) {
			frappe.model.set_value(cdt, cdn, "adjustment_type", "Extra");
		}
		if (row) {
			frappe.model.set_value(
				cdt,
				cdn,
				"journal_amount",
				diesel_journal_cut_amount(row.amount)
			);
		}
		render_diesel_adjustment_summary(frm);
		update_petroapp_diesel_headline(frm);
		setup_diesel_adjustment_buttons(frm);
	},

	diesel_adjustments_remove(frm) {
		if (!can_add_diesel_extra_deduction(frm)) {
			frappe.msgprint({
				title: __("Not Allowed"),
				message: diesel_extra_deduction_blocked_message(frm),
				indicator: "red",
			});
			frm.reload_doc();
			return;
		}
		render_diesel_adjustment_summary(frm);
		update_petroapp_diesel_headline(frm);
		setup_diesel_adjustment_buttons(frm);
		frappe.show_alert({
			message: __("Save the waybill to cancel the linked diesel trip expense."),
			indicator: "orange",
		});
	},

	trip_money_adjustments_add(frm, cdt, cdn) {
		const row = locals[cdt] && locals[cdt][cdn];
		if (!can_add_trip_extra_deduction(frm)) {
			if (row) {
				frappe.model.clear_doc(cdt, cdn);
			}
			frm.refresh_field("trip_money_adjustments");
			frappe.msgprint({
				title: __("Not Allowed"),
				message: __(
					"You are not allowed to add, change, or remove Extra or Deduction on this project."
				),
				indicator: "red",
			});
			return;
		}
		if (row && !row.added_by) {
			frappe.model.set_value(cdt, cdn, "added_by", frappe.session.user);
		}
		if (row && !(row.adjustment_type || "").trim()) {
			frappe.model.set_value(cdt, cdn, "adjustment_type", "Extra");
		}
		render_trip_money_adjustment_summary(frm);
		setup_trip_money_adjustment_buttons(frm);
	},

	trip_money_adjustments_remove(frm) {
		if (!can_add_trip_extra_deduction(frm)) {
			frappe.msgprint({
				title: __("Not Allowed"),
				message: __(
					"You are not allowed to add, change, or remove Extra or Deduction on this project."
				),
				indicator: "red",
			});
			frm.reload_doc();
			return;
		}
		render_trip_money_adjustment_summary(frm);
		setup_trip_money_adjustment_buttons(frm);
		frappe.show_alert({
			message: __("Save the waybill to cancel the linked expense claim."),
			indicator: "orange",
		});
	},

	validate(frm) {
		if (!frm.is_new() || frm.doc.docstatus > 0 || frm.is_submitting) {
			return;
		}

		const after_chargeable_gate = () => {
			if (frm.flags.route_validation_done || frm.flags.modal_selection_completed) {
				return;
			}
			return handle_route_and_container_filtering(
				frm,
				frm.doc.route_details || [],
				frm.doc.containers || [],
				frm.doc.material_details || [],
			)
				.then((outcome) => {
					if (outcome === "blocked") {
						frappe.validated = false;
						return Promise.reject();
					}
					frm.flags.route_validation_done = true;
				})
				.catch((err) => {
					if (frappe.validated === false) {
						return Promise.reject(err);
					}
					console.error("Error in route/container validation:", err);
					frm.flags.route_validation_done = true;
				});
		};

		return ensure_open_chargeables_for_trip_waybill(frm).then(after_chargeable_gate);
	},

	before_submit(frm) {
		frm.flags = frm.flags || {};
		frm.flags.route_validation_done = true;
		frm.flags.container_validation_done = true;
	},

	before_cancel(frm) {
		if ((frm.doc.cancel_reason || "").trim()) {
			if (
				(frm.doc.cancel_reason || "").trim() === "Other" &&
				!(frm.doc.cancel_reason_detail || "").trim()
			) {
				frappe.throw(__("Please specify the cancel reason detail."));
			}
			return;
		}

		return new Promise((resolve, reject) => {
			prompt_waybill_cancel_reason(frm)
				.then(() => resolve())
				.catch(() => reject(__("Cancellation cancelled.")));
		});
	},

	// Row events of child tables fire on the PARENT doctype handler
	material_details_add(frm) {
		update_activity_options(frm);
	},

	material_details_remove(frm) {
		update_activity_options(frm);
	},

	route_details_add(frm) {
		update_activity_options(frm);
		if (frm.doc.docstatus === 0) {
			calculate_trip_totals_silent(frm, true);
		}
	},

	route_details_remove(frm) {
		update_activity_options(frm);
		if (frm.doc.docstatus === 0) {
			calculate_trip_totals_silent(frm, true);
		}
	},

	containers_add(frm) {
		update_container_qty(frm);
	},

	containers_remove(frm) {
		update_container_qty(frm);
	},

	route_branch_details_add(frm) {
		if (frm.doc.docstatus === 0) {
			calculate_trip_totals_silent(frm, true);
		}
	},

	route_branch_details_remove(frm) {
		if (frm.doc.docstatus === 0) {
			calculate_trip_totals_silent(frm, true);
		}
	},

	allow_branch_deliveries(frm) {
		clear_branch_deliveries_if_disabled(frm);
	},

	// Waybill Type drives the invoicing status:
	//   Non-chargeable -> Non-chargeable, Chargeable -> Uninvoiced
	waybill_type(frm) {
		apply_invoicing_status_from_waybill_type(frm);
		apply_monthly_chargeable_waybill_layout(frm);
		apply_project_field_visibility(frm);
	},

	driver(frm) {
		if (frm._fleeto_syncing_fleet) return;

		if (!frm.doc.driver) {
			frm._fleeto_syncing_fleet = true;
			frm.set_value({
				vehicle: "",
				transporter: "",
			}).then(() => {
				frm._fleeto_syncing_fleet = false;
				set_fleet_queries(frm);
			});
			return;
		}

		if (cint(frm.doc.outsource_transport)) {
			set_fleet_queries(frm);
			if (frm.doc.driver) {
				// Fleet Outsource Transport Import first, then the previous waybill;
				// the Vehicle master is only the last fallback for the transporter
				sync_outsource_fleet_reference(frm, "driver", () =>
					fetch_transporter_from_vehicle(frm)
				);
			}
			return;
		}

		set_vehicle_from_driver(frm);
	},

	// Transporter is fetched from the Vehicle master for BOTH
	// outsourced and internal vehicles (e.g. a vehicle just created from the waybill).
	vehicle(frm) {
		if (frm._fleeto_syncing_fleet) return;

		if (!frm.doc.vehicle) {
			frm._fleeto_syncing_fleet = true;
			frm.set_value({
				driver: "",
				transporter: "",
			}).then(() => {
				frm._fleeto_syncing_fleet = false;
				set_fleet_queries(frm);
			});
			return;
		}

		if (!cint(frm.doc.outsource_transport)) {
			set_driver_from_vehicle(frm);
			// Works for internal vehicles too
			fetch_transporter_from_vehicle(frm);
		} else {
			set_fleet_queries(frm);
			// Fleet Outsource Transport Import first, then the previous waybill;
			// the Vehicle master is only the last fallback, and only after that lookup finished
			sync_outsource_fleet_reference(frm, "vehicle", () =>
				fetch_transporter_from_vehicle(frm)
			);
		}
	},

	outsource_transport(frm) {
		frm._fleeto_syncing_fleet = true;
		frm.set_value("vehicle", "");
		if (cint(frm.doc.outsource_transport)) {
			frm.set_value("truck_driver_assign", "");
			frm.set_value("driver", "");
			frm.set_value("transporter", "");
		}
		frm._fleeto_syncing_fleet = false;

		set_fleet_queries(frm);
		setup_trip_expense_actions(frm);
		setup_cm_chargeable_route_actions(frm);
	},

	project(frm) {
		sync_customer_from_assignment(frm, () => {
			if (frm.doc.vehicle) {
				set_driver_from_vehicle(frm);
			} else if (frm.doc.driver) {
				set_vehicle_from_driver(frm);
			}
			set_fleet_queries(frm);
			clear_invalid_project_routes(frm);
			sync_allow_branch_deliveries_from_project(frm);
			sync_custom_calculation_from_project(frm);
			// Project.custom_waybill_type -> Waybill Type -> Invoicing Status
			sync_waybill_type_from_project(frm, () => sync_invoicing_status_from_project(frm));
		});

		apply_project_field_visibility(frm);
	},

	customer(frm) {
		if (frm._fleeto_syncing_scope) return;
		sync_project_from_assignment(frm, () => {
			if (frm.doc.vehicle) {
				set_driver_from_vehicle(frm);
			} else if (frm.doc.driver) {
				set_vehicle_from_driver(frm);
			}
			set_fleet_queries(frm);
			sync_custom_calculation_from_project(frm);
			sync_invoicing_status_from_project(frm);
		});
	},

	company(frm) {
		if (frm.doc.project) {
			sync_customer_from_assignment(frm, () => {
				set_fleet_queries(frm);
			});
			return;
		}
		if (frm.doc.customer) {
			sync_project_from_assignment(frm, () => {
				set_fleet_queries(frm);
			});
			return;
		}
		clear_fleet_if_scope_incomplete(frm);
		if (frm.doc.vehicle) {
			set_driver_from_vehicle(frm);
		} else if (frm.doc.driver) {
			set_vehicle_from_driver(frm);
		}
		set_fleet_queries(frm);
	},

	operation_type(frm) {
		set_fleet_queries(frm);
		refresh_route_rates_for_operation_type(frm);
	},

	operation_template(frm) {
		if (!frm.doc.operation_template) {
			frm.clear_table("route_details");
			frm.refresh_field("route_details");
			calculate_booking_route_totals(frm);
			return;
		}

		const project_val = frm.doc.custom_booking_project || frm.doc.project || "";

		frappe.call({
			method: "fleeto.api.project_booking.get_operation_template_route_details",
			args: {
				operation_template: frm.doc.operation_template,
				project: project_val,
				custom_booking_project: project_val,
			},
			freeze: true,
			freeze_message: __("Loading routes from Operation Template..."),
			callback(r) {
				const routes = r.message || [];
				frm.clear_table("route_details");

				routes.forEach((route) => {
					const row = frm.add_child("route_details");
					row.route_master = route.project_route;
					row.route_name = route.route_name;
					row.activity = route.activity || "";
					row.loading = route.loading;
					row.off_loading = route.off_loading;
					row.route_type = route.route_type;
					row.required_time = flt(route.required_time);
					row.km = flt(route.km);
					row.fuel_average = flt(route.fuel_average);
					row.diesel_liters = flt(route.diesel_liters);
					row.diesel_price = flt(route.diesel_price);
					row.diesel_amount = flt(route.diesel_amount);
					row.trip_amount = flt(route.trip_amount);
				});

				frm.refresh_field("route_details");
				refresh_route_rates_for_operation_type(frm);
				calculate_booking_route_totals(frm);
			},
		});
	},
	truck_qty: function (frm) {
		generate_material_rows(frm);
	},
	weight: function (frm) {
		generate_material_rows(frm);
	},
	material: function (frm) {
		generate_material_rows(frm);
	},
	pallet_qty: function (frm) {
		generate_material_rows(frm);
	},
	booking_number(frm) {
		load_booking_routes(frm, () => set_fleet_queries(frm), true);
	},
});

frappe.ui.form.on("Route Details", {
	// Route change on an already-saved row asks for confirmation, then auto-saves.
	route_master(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const snap = (frm._route_snapshot || {})[row.name];

		// A manual route pick replaces any inbound-mapped route, so forget the stored original
		if (frm._inbound_orig && !frm.flags.route_internal) {
			delete frm._inbound_orig[row.name];
		}

		// No confirmation for: internal resets, new rows, rows with no saved route, unchanged value
		if (
			frm.flags.route_internal ||
			!snap ||
			!snap.route_master ||
			row.route_master === snap.route_master
		) {
			process_route_master_change(frm, cdt, cdn);
			return;
		}

		if (frm._route_confirm_open) return;
		frm._route_confirm_open = true;

		frappe.confirm(
			__(
				"Change route from <b>{0}</b> to <b>{1}</b>?<br><br>Route rates will be replaced and the Waybill will be saved.",
				[snap.route_master, row.route_master || "-"]
			),
			() => {
				frm._route_confirm_open = false;
				process_route_master_change(frm, cdt, cdn, (ok) => {
					if (ok) auto_save_waybill(frm);
				});
			},
			() => {
				frm._route_confirm_open = false;
				revert_route_row(frm, cdt, cdn, snap);
			}
		);
	},

	km(frm, cdt, cdn) {
		if (project_uses_custom_calculation(frm)) {
			calculate_trip_totals_silent(frm, true);
			return;
		}
		calculate_row_fuel(frm, cdt, cdn);
	},

	fuel_average(frm, cdt, cdn) {
		if (project_uses_custom_calculation(frm)) return;
		calculate_row_fuel(frm, cdt, cdn);
	},

	diesel_price(frm, cdt, cdn) {
		if (project_uses_custom_calculation(frm)) return;
		calculate_row_fuel(frm, cdt, cdn);
	},

	trip_amount(frm) {
		calculate_trip_totals_silent(frm, true);
	},
	activity(frm, cdt, cdn) {
		update_activity_options(frm);

		let row = locals[cdt][cdn];
		if (!row) return;

		update_row_tooltip(frm, cdn, row.activity);

		// Inbound -> apply the Project's mapped inbound route for this leg's loading;
		// any other activity -> restore the original leg (material bookings only).
		// On an already-saved row this asks for confirmation and auto-saves.
		apply_inbound_mapping_on_activity_change(frm, cdt, cdn);

		if (!(row.activity || "").trim() && apply_empty_activity_booking_route(frm, row)) {
			return;
		}

		if (
			row.route_master &&
			should_fetch_project_route_rates_for_row(frm, row) &&
			!(frm.doc.material_details || []).length
		) {
			process_route_master_change(frm, cdt, cdn);
		}
	},
	route_type: function (frm, cdt, cdn) {
		const row = locals[cdt][cdn];

		// Guard: Prevent loop when resetting RoundTrip -> OneWay programmatically
		if (row._is_updating_type) {
			delete row._is_updating_type;
			return;
		}

		if (!row || row.route_type !== "RoundTrip") return;

		if (!row.loading || !row.off_loading) {
			row._is_updating_type = true;
			frappe.model.set_value(cdt, cdn, "route_type", "OneWay");
			frappe.msgprint({
				title: __("Missing Locations"),
				indicator: "orange",
				message: __(
					"Please select a route with valid Loading and Off Loading points before choosing RoundTrip."
				),
			});
			return;
		}

		const return_route = `${row.off_loading} &rarr; ${row.loading}`;

		// Confirmation prompt before proceeding
		frappe.confirm(
			__(
				"You selected <b>RoundTrip</b> for <b>{0} &rarr; {1}</b>.<br><br>" +
					"This will convert this leg to <b>OneWay</b> and create/append the return leg:<br>" +
					"<b style='color: var(--primary);'>{2}</b>.<br><br>" +
					"Do you want to continue?",
				[row.loading, row.off_loading, return_route]
			),
			// On Confirm:
			function () {
				execute_round_trip_conversion(frm, cdt, cdn, row);
			},
			// On Cancel: Revert selection back to OneWay
			function () {
				row._is_updating_type = true;
				frappe.model.set_value(cdt, cdn, "route_type", "OneWay");
			}
		);
	},
});

frappe.ui.form.on("Route Branch Detail", {
	km(frm, cdt, cdn) {
		calculate_branch_row_fuel(frm, cdt, cdn);
	},

	fuel_average(frm, cdt, cdn) {
		calculate_branch_row_fuel(frm, cdt, cdn);
	},

	diesel_price(frm, cdt, cdn) {
		calculate_branch_row_fuel(frm, cdt, cdn);
	},

	trip_amount(frm) {
		calculate_trip_totals_silent(frm, true);
	},
});

frappe.ui.form.on("Waybill Container", {
	container_number: function (frm, cdt, cdn) {
		let row = locals[cdt][cdn];
		if (row.container_number && /\s/.test(row.container_number)) {
			// Strip spaces; this re-triggers the handler with the clean value
			frappe.model.set_value(
				cdt,
				cdn,
				"container_number",
				row.container_number.replace(/\s+/g, "")
			);
			return;
		}
		confirm_container_change(frm, cdt, cdn);
	},

	container_type: function (frm, cdt, cdn) {
		confirm_container_change(frm, cdt, cdn);
	},
});

// ---------------- Project inbound route mapping (per loading location) ----------------
const INBOUND_ROUTES_METHOD =
	"fleeto.fleeto.report.material_booking_summary.material_booking_summary.get_project_inbound_routes";
const _inbound_map_cache = new Map();

// Returns { LOADING_UPPER: route_details } from Project > Inbound Routes table.
// Pass force = true to bypass the 60s cache.
async function get_project_inbound_map(project, force) {
	if (!project) return {};
	const hit = _inbound_map_cache.get(project);
	if (!force && hit && Date.now() - hit.ts < 60 * 1000) return hit.value;

	try {
		const res = await frappe.xcall(INBOUND_ROUTES_METHOD, { project: project });
		// Normalise keys so lookups never depend on the server's casing / spacing
		const value = {};
		Object.keys(res || {}).forEach((k) => {
			value[String(k).trim().toUpperCase()] = res[k];
		});
		_inbound_map_cache.set(project, { ts: Date.now(), value });
		return value;
	} catch (e) {
		// Do not cache failures, so the next toggle retries
		console.warn("Could not load project inbound routes", e);
		return {};
	}
}

function get_inbound_for_route(inbound_map, rt) {
	const key = String((rt && rt.loading) || "")
		.trim()
		.toUpperCase();
	return key ? (inbound_map || {})[key] || null : null;
}

// The server may name the route field differently; accept the usual candidates
function get_inbound_route_name(ib) {
	return ib.route || ib.project_route || ib.route_master || ib.transport_route || "";
}

function apply_inbound_to_route_obj(rt, ib) {
	const route = get_inbound_route_name(ib);
	rt.project_route = route;
	rt.route_master = route;
	rt.route_name = ib.route_name;
	rt.loading = ib.loading;
	rt.off_loading = ib.off_loading;
	rt.km = ib.km;
	rt.fuel_average = ib.fuel_average;
	rt.diesel_liters = ib.diesel_liters;
	rt.diesel_price = ib.diesel_price;
	rt.diesel_amount = ib.diesel_amount;
	rt.trip_amount = ib.trip_amount;
	rt.required_time = ib.required_time;
	rt.route_type = ib.route_type;
	rt.activity = "Inbound";
	rt._inbound_applied = true;
}

// Fields copied onto / restored from a Route Details form row when the inbound mapping is applied
const INBOUND_ROW_FIELDS = [
	"route_master",
	"route_name",
	"loading",
	"off_loading",
	"route_type",
	"required_time",
	"km",
	"fuel_average",
	"diesel_liters",
	"diesel_price",
	"diesel_amount",
	"trip_amount",
];

// Writes the mapped inbound route onto a Route Details form row.
// The original leg is remembered (per row) so it can be restored when activity is changed away from Inbound.
function apply_inbound_to_form_row(frm, row, ib) {
	frm._inbound_orig = frm._inbound_orig || {};
	if (!frm._inbound_orig[row.name]) {
		const orig = {};
		INBOUND_ROW_FIELDS.forEach((f) => (orig[f] = row[f]));
		frm._inbound_orig[row.name] = orig;
	}

	row.route_master = get_inbound_route_name(ib);
	row.route_name = ib.route_name;
	row.activity = "Inbound";
	row.loading = ib.loading;
	row.off_loading = ib.off_loading;
	row.route_type = ib.route_type;
	row.required_time = flt(ib.required_time);
	row.km = flt(ib.km);
	row.fuel_average = flt(ib.fuel_average);
	row.diesel_liters = flt(ib.diesel_liters);
	row.diesel_price = flt(ib.diesel_price);
	row.diesel_amount = flt(ib.diesel_amount);
	row.trip_amount = flt(ib.trip_amount);
}

// Route Details > activity changed on the form grid (material bookings, draft or saved):
//   Inbound        -> replace the leg with the Project's mapped inbound route for its loading
//   anything else  -> restore the original leg (or the booking route with that activity)
// New rows are changed silently. Rows already saved ask for confirmation, then the waybill is saved.
async function apply_inbound_mapping_on_activity_change(frm, cdt, cdn) {
	if (frm.doc.docstatus === 2 || !frm.doc.project) return;
	if (!(frm.doc.material_details || []).length) return;
	if (frm._activity_confirm_open || frm.flags.route_internal) return;

	const row = locals[cdt] && locals[cdt][cdn];
	if (!row) return;

	frm._inbound_orig = frm._inbound_orig || {};
	const act = (row.activity || "").trim().toLowerCase();
	const orig = frm._inbound_orig[row.name];

	// _route_snapshot only holds rows that already exist in the database
	const snap = (frm._route_snapshot || {})[row.name];
	const is_saved = !!snap;
	const snap_act = ((snap && snap.activity) || "").trim().toLowerCase();

	let plan = null; // what to apply once confirmed

	if (act === "inbound") {
		// Saved leg is already on its Inbound route: nothing to change
		if (is_saved && snap_act === "inbound" && !orig) return;

		const inbound_map = await get_project_inbound_map(frm.doc.project);

		// The user may have changed the activity again while the map was loading
		if ((row.activity || "").trim().toLowerCase() !== "inbound") return;

		// Always look up by the ORIGINAL leg's loading, so re-selecting Inbound is stable
		const ib = get_inbound_for_route(inbound_map, orig || row);
		if (!ib) return; // no mapping for this loading: keep the current route

		plan = () => apply_inbound_to_form_row(frm, row, ib);
	} else if (orig) {
		// Inbound was applied earlier in this session: restore the original leg
		plan = () => {
			INBOUND_ROW_FIELDS.forEach((f) => (row[f] = orig[f]));
			delete frm._inbound_orig[row.name];
		};
	} else if (is_saved && snap_act === "inbound") {
		// Saved with the inbound route and reloaded since, so the original leg is gone:
		// take the booking's route that carries the newly chosen activity
		const used = new Set(
			(frm.doc.route_details || [])
				.filter((r) => r.name !== row.name)
				.map((r) => (r.route_master || "").trim())
		);
		const matches = (frm._booking_routes || []).filter(
			(r) => (r.activity || "").trim().toLowerCase() === act
		);
		const src = matches.find((m) => !used.has((m.project_route || "").trim())) || matches[0];

		if (!src) {
			frappe.show_alert(
				{
					message: __(
						"No booking route found for activity <b>{0}</b>. Please pick the route manually.",
						[frappe.utils.escape_html(row.activity || "-")]
					),
					indicator: "orange",
				},
				6
			);
			return;
		}
		plan = () => {
			row.route_master = src.project_route || "";
			apply_booking_route_to_row(row, src);
		};
	}

	if (!plan) return;

	const finish = (save_after) => {
		plan();
		frm.refresh_field("route_details");
		update_row_tooltip(frm, row.name, row.activity);
		calculate_trip_totals_silent(frm, true);
		if (save_after) auto_save_waybill(frm);
	};

	// Unsaved row: apply straight away
	if (!is_saved) {
		finish(false);
		return;
	}

	// Saved row: confirm, then apply + auto-save
	frm._activity_confirm_open = true;
	frappe.confirm(
		__(
			"Change activity from <b>{0}</b> to <b>{1}</b>?<br><br>The route and its rates will be replaced and the Waybill will be saved.",
			[
				frappe.utils.escape_html(snap.activity || "-"),
				frappe.utils.escape_html(row.activity || "-"),
			]
		),
		() => {
			frm._activity_confirm_open = false;
			finish(true);
		},
		() => {
			frm._activity_confirm_open = false;
			row.activity = snap.activity || "";
			frm.refresh_field("route_details");
			update_row_tooltip(frm, row.name, row.activity);
		}
	);
}

// Used when the selection dialog is disabled ("skipped"): apply the mapping directly to the form rows
async function apply_inbound_override_to_form(frm) {
	if (!frm.doc.project || !(frm.doc.material_details || []).length) return;

	const inbound_map = await get_project_inbound_map(frm.doc.project);
	let changed = false;

	(frm.doc.route_details || []).forEach((row) => {
		if ((row.activity || "Inbound").trim().toLowerCase() !== "inbound") return;
		const ib = get_inbound_for_route(inbound_map, row);
		if (!ib) return;

		apply_inbound_to_form_row(frm, row, ib);
		changed = true;
	});

	if (changed) frm.refresh_field("route_details");
}

// ---------------- Route change helpers (confirm + auto-save) ----------------
function build_route_snapshot(frm) {
	frm._route_snapshot = {};
	(frm.doc.route_details || []).forEach((r) => {
		if (!r.name || (r.name || "").startsWith("new-")) return;
		const s = { route_master: r.route_master || "", activity: r.activity || "" };
		PROJECT_ROUTE_RATE_FIELDS.forEach((f) => (s[f] = r[f]));
		frm._route_snapshot[r.name] = s;
	});
}

function revert_route_row(frm, cdt, cdn, snap) {
	const row = locals[cdt][cdn];
	if (!row) return;
	Object.keys(snap).forEach((k) => (row[k] = snap[k]));
	frm.refresh_field("route_details");
	calculate_trip_totals_silent(frm, false);
}

function reject_route_selection(frm, cdt, cdn, message) {
	frappe.msgprint(message);
	frm.flags.route_internal = true; // stops the confirm from re-opening
	frappe.model.set_value(cdt, cdn, "route_master", "");
	frm.flags.route_internal = false;
}

function refresh_route_rates_for_operation_type(frm) {
	if (frm.doc.docstatus !== 0) {
		return;
	}
	const has_booking_routes = frm.doc.booking_number && (frm._booking_routes || []).length;

	(frm.doc.route_details || []).forEach((row) => {
		if (!row.route_master) return;
		// Booking rows keep the booking's rates; Damage rows are rated from the Project
		if (has_booking_routes && !is_damage_activity(row.activity)) return;
		process_route_master_change(frm, row.doctype, row.name);
	});
}

function should_fetch_project_route_rates_for_row(frm, row) {
	if (
		frm.doc.booking_number &&
		(frm._booking_routes || []).length &&
		!is_damage_activity(row.activity)
	) {
		return false;
	}
	return true;
}

function process_route_master_change(frm, cdt, cdn, on_done) {
	const done = (ok) => on_done && on_done(ok);
	const row = locals[cdt][cdn];

	// Clear rates if route_master is cleared
	if (!row.route_master) {
		clear_project_route_rates_on_row(cdt, cdn);
		calculate_trip_totals_silent(frm, true);
		done(false);
		return;
	}

	// ---- A) Booking linked: take everything from Sales Order > custom_route_details ----
	// Damage activities skip this and use the Project's routes (section B)
	if (
		frm.doc.booking_number &&
		(frm._booking_routes || []).length &&
		!is_damage_activity(row.activity)
	) {
		const src = pick_booking_route_row(frm, row);
		if (!src) {
			reject_route_selection(
				frm,
				cdt,
				cdn,
				__("Selected route does not belong to Booking {0}.", [frm.doc.booking_number])
			);
			done(false);
			return;
		}
		apply_booking_route_to_row(row, src);
		frm.refresh_field("route_details");
		update_activity_options(frm);
		calculate_trip_totals_silent(frm, true); // works for draft and submitted docs
		done(true);
		return;
	}

	// ---- B) Project / Customer logic (also used for Damage activities on a booking) ----
	if (!frm.doc.project && !frm.doc.customer) {
		reject_route_selection(
			frm,
			cdt,
			cdn,
			__("Select a Project or Customer before choosing a route.")
		);
		done(false);
		return;
	}

	const flags = check_master_flags(frm);

	if (frm.doc.project && !flags.allow_all_routes) {
		frappe.call({
			method: "fleeto.api.project_route.get_project_route_rates",
			args: {
				project: frm.doc.project,
				transport_route: row.route_master,
				operation_type: frm.doc.operation_type || "",
				operation_subtype: (row.activity || "").trim(),
			},
			callback(r) {
				handle_route_rate_response(
					frm,
					cdt,
					cdn,
					row,
					r.message || {},
					__("current Project"),
					done
				);
			},
		});
	} else if (frm.doc.customer && !flags.allow_all_routes && !frm.doc.project) {
		frappe.call({
			method: "fleeto.api.project_route.get_customer_route_rates",
			args: { customer: frm.doc.customer, transport_route: row.route_master },
			callback(r) {
				handle_route_rate_response(
					frm,
					cdt,
					cdn,
					row,
					r.message || {},
					__("current Customer"),
					done
				);
			},
		});
	} else {
		frappe.db.get_value(
			"Transport Route",
			row.route_master,
			["route_name", "activity", "loading", "off_loading", "route_type"],
			(rates) => {
				apply_booking_rates_to_row(frm, cdt, cdn, rates || {});
				done(true);
			}
		);
	}
	update_activity_options(frm);
}

function handle_route_rate_response(frm, cdt, cdn, row, rates, scope_label, on_done) {
	if (!rates.transport_route) {
		reject_route_selection(
			frm,
			cdt,
			cdn,
			__("Selected route does not belong to the {0}.").replace("{0}", scope_label)
		);
		on_done && on_done(false);
		return;
	}

	frm._fleeto_custom_calculation = cint(rates.custom_calculation);
	apply_project_route_rates_to_row(row, rates);
	const matched_activity = rates.activity || rates.operation_subtype || "";
	if (!row.activity && matched_activity) {
		row.activity = matched_activity;
	}
	frm.refresh_field("route_details");

	if (project_uses_custom_calculation(frm)) {
		if (frm.doc.docstatus === 0) {
			calculate_trip_totals_silent(frm, true);
		}
	} else {
		calculate_row_fuel(frm, cdt, cdn);
	}
	on_done && on_done(true);
}

// Allowed list for a given row (the row being edited never decides the family)
function get_allowed_activities(frm, current_row_name) {
	if ((frm.doc.material_details || []).length) {
		// Material bookings: only Inbound / Outbound / Direct
		return ["", "Inbound", "Outbound", "Direct"];
	}
	const other = (frm.doc.route_details || []).find(
		(r) => r.name !== current_row_name && (r.activity || "").trim()
	);
	if (!other) return ALL_ACTIVITIES;
	return other.activity.trim().startsWith("Damage") ? DAMAGE_ACTIVITIES : STANDARD_ACTIVITIES;
}

function update_activity_options(frm) {
	const grid = frm.fields_dict.route_details && frm.fields_dict.route_details.grid;
	if (!grid) return;

	// Default list for new rows / the grid-level docfield
	const opts = get_allowed_activities(frm, null).join("\n");
	grid.update_docfield_property("activity", "options", opts);

	// Always (re)bind the real filter on the <select> itself
	setup_activity_dropdown_filter(frm);
}

// Rebuild the options of the activity <select> just before it opens
function setup_activity_dropdown_filter(frm) {
	const $wrap = frm.fields_dict.route_details && frm.fields_dict.route_details.$wrapper;
	if (!$wrap) return;

	$wrap
		.off("focusin.act_opts mousedown.act_opts", 'select[data-fieldname="activity"]')
		.on(
			"focusin.act_opts mousedown.act_opts",
			'select[data-fieldname="activity"]',
			function () {
				const $sel = $(this);
				const docname = $sel.closest("[data-name]").attr("data-name");
				const allowed = get_allowed_activities(frm, docname);
				const current = $sel.val() || "";

				const existing = $sel
					.find("option")
					.map((i, o) => o.value)
					.get()
					.join("\n");
				if (existing === allowed.join("\n")) return;

				// Keep a legacy value visible so it is not silently blanked
				const list =
					current && !allowed.includes(current) ? allowed.concat(current) : allowed;
				const descriptions = frm._activity_descriptions || {};

				$sel.empty();
				list.forEach((act) => {
					const $o = $("<option>")
						.val(act)
						.text(act ? __(act) : "");
					if (act && descriptions[act]) $o.attr("title", descriptions[act]);
					$sel.append($o);
				});
				$sel.val(current);
			}
		);
}

function apply_booking_rates_to_row(frm, cdt, cdn, rates) {
	let row = locals[cdt][cdn];
	row.route_name = rates.route_name || "";
	const matched_activity = rates.activity || rates.operation_subtype || "";
	if (!row.activity && matched_activity) {
		row.activity = matched_activity;
	}
	row.loading = rates.loading || "";
	row.off_loading = rates.off_loading || "";
	row.route_type = rates.route_type || "";
	row.required_time = flt(rates.required_time);
	row.km = flt(rates.km);
	row.fuel_average = flt(rates.fuel_average);
	row.diesel_price = flt(rates.diesel_price);
	row.trip_amount = flt(rates.trip_amount);

	calculate_booking_row_fuel(frm, cdt, cdn);
}

function calculate_booking_row_fuel(frm, cdt, cdn) {
	let row = locals[cdt][cdn];
	const km = flt(row.km);
	const avg = flt(row.fuel_average);
	const price = flt(row.diesel_price);

	row.diesel_liters = avg > 0 ? flt(km / avg, 2) : 0;
	row.diesel_amount = flt(row.diesel_liters * price, 2);

	frm.refresh_field("route_details");
	calculate_booking_route_totals(frm);
}

// Fetch and cache descriptions from 'Activity Description' DocType
function load_activity_descriptions(frm, callback) {
	if (frm._activity_descriptions) {
		if (callback) callback();
		return;
	}

	frappe.db
		.get_list("Activity Description", {
			fields: ["activity", "description"],
			limit: 0,
		})
		.then((records) => {
			frm._activity_descriptions = {};
			(records || []).forEach((item) => {
				if (item.activity && item.description) {
					frm._activity_descriptions[item.activity] = item.description;
				}
			});

			if (callback) callback();
		});
}

// Bind hover listeners for select dropdown options and static grid cells
function setup_activity_tooltips(frm) {
	const table_field = "route_details";
	const $grid = frm.fields_dict[table_field]?.$wrapper;
	if (!$grid) return;

	// 1. Tooltips inside dropdown options
	$grid
		.off("mouseenter focus", 'select[data-fieldname="activity"]')
		.on("mouseenter focus", 'select[data-fieldname="activity"]', function () {
			const descriptions = frm._activity_descriptions || {};
			$(this)
				.find("option")
				.each(function () {
					const val = $(this).val();
					if (val && descriptions[val]) {
						$(this).attr("title", descriptions[val]);
					}
				});
		});

	// 2. Tooltips on static grid cells during hover
	$grid
		.off("mouseenter", 'div[data-fieldname="activity"]')
		.on("mouseenter", 'div[data-fieldname="activity"]', function () {
			const descriptions = frm._activity_descriptions || {};
			const current_text = $(this).text().trim();
			if (current_text && descriptions[current_text]) {
				$(this).attr("title", descriptions[current_text]);
			}
		});
}

// Update title attribute for a specific grid row
function update_row_tooltip(frm, cdn, activity_value) {
	const descriptions = frm._activity_descriptions || {};
	const grid_row = frm.fields_dict.route_details?.grid?.get_row(cdn);

	if (grid_row) {
		const desc = descriptions[activity_value] || "";
		$(grid_row.row).find('[data-fieldname="activity"]').attr("title", desc);
	}
}

// Initialize tooltips for all existing rows on load
function update_all_row_tooltips(frm) {
	const rows = frm.doc.route_details || [];
	rows.forEach((row) => {
		update_row_tooltip(frm, row.name, row.activity);
	});
}

// Updates field in local doc directly and refreshes the UI without triggering the form dirty tracker
function silent_set_value(frm, fieldname, value) {
	if (frm.doc[fieldname] !== value) {
		frm.doc[fieldname] = value;
		frm.refresh_field(fieldname);
	}
}

function get_way_bill_field_precision(frm, fieldname, fallback = 2) {
	const df = frm.fields_dict[fieldname]?.df;
	return df?.precision != null ? cint(df.precision) : fallback;
}

function project_uses_custom_calculation(frm) {
	return cint(frm._fleeto_custom_calculation);
}

const PROJECT_ROUTE_RATE_FIELDS = [
	"route_name",
	"loading",
	"off_loading",
	"route_type",
	"required_time",
	"km",
	"fuel_average",
	"diesel_price",
	"trip_amount",
	"diesel_liters",
	"diesel_amount",
	"revenue",
	"lolo",
];

function apply_project_route_rates_to_row(row, rates) {
	PROJECT_ROUTE_RATE_FIELDS.forEach((fieldname) => {
		if (!frappe.meta.has_field("Route Details", fieldname)) return;
		const value = rates[fieldname];
		row[fieldname] =
			value == null || value === ""
				? ["route_name", "loading", "off_loading", "route_type"].includes(fieldname)
					? ""
					: 0
				: value;
	});
}

function clear_project_route_rates_on_row(cdt, cdn) {
	PROJECT_ROUTE_RATE_FIELDS.forEach((fieldname) => {
		if (!frappe.meta.has_field("Route Details", fieldname)) return;
		frappe.model.set_value(
			cdt,
			cdn,
			fieldname,
			["route_name", "loading", "off_loading", "route_type"].includes(fieldname) ? "" : 0
		);
	});
}

function sync_custom_calculation_from_project(frm, callback) {
	if (!frm.doc.project) {
		frm._fleeto_custom_calculation = 0;
		if (callback) callback();
		return;
	}

	frappe.db.get_value("Project", frm.doc.project, "custom_custom_calculation", (r) => {
		frm._fleeto_custom_calculation = cint(r?.custom_custom_calculation);
		if (callback) callback();
	});
}

function calculate_row_fuel(frm, cdt, cdn) {
	let row = locals[cdt][cdn];
	const diesel_precision = get_way_bill_field_precision(frm, "total_diesel_cost", 2);
	fleeto.route_fuel_calc.calculate_row(row, diesel_precision);
	frm.refresh_field("route_details");
	if (frm.doc.docstatus === 0) {
		calculate_trip_totals_silent(frm, true);
	}
}

function calculate_branch_row_fuel(frm, cdt, cdn) {
	let row = locals[cdt][cdn];
	const diesel_precision = get_way_bill_field_precision(frm, "total_diesel_cost", 2);
	fleeto.route_fuel_calc.calculate_row(row, diesel_precision);
	frm.refresh_field("route_branch_details");
	if (frm.doc.docstatus === 0) {
		calculate_trip_totals_silent(frm, true);
	}
}

function calculate_trip_totals_silent(frm, mark_dirty = false) {
	const is_internal = cint(frm.doc.is_internal_supplier);
	const has_external_transporter = frm.doc.transporter && !is_internal;

	let total_km = 0;
	let total_diesel_amount = 0;
	let total_trip_sum = 0;
	const diesel_precision = get_way_bill_field_precision(frm, "total_diesel_cost", 2);
	const trip_amount_precision = get_way_bill_field_precision(frm, "total_trip_amount", 2);

	(frm.doc.route_details || []).forEach((row) => {
		total_km += flt(row.km);
		total_diesel_amount += flt(row.diesel_amount);
		total_trip_sum += flt(row.trip_amount);
	});

	if (frm.doc.allow_branch_deliveries) {
		(frm.doc.route_branch_details || []).forEach((row) => {
			total_km += flt(row.km);
			total_diesel_amount += flt(row.diesel_amount);
			total_trip_sum += flt(row.trip_amount);
		});
	}

	const calc_diesel = has_external_transporter ? 0 : flt(total_diesel_amount, diesel_precision);
	const calc_trip = has_external_transporter ? 0 : flt(total_trip_sum, trip_amount_precision);
	const calc_legs = (frm.doc.route_details || []).length;

	silent_set_value(frm, "total_trip_km", total_km);
	silent_set_value(frm, "legs", calc_legs);
	silent_set_value(frm, "total_diesel_cost", calc_diesel);
	silent_set_value(frm, "total_trip_amount", calc_trip);

	if (mark_dirty) {
		frm.dirty();
	}
}

function sync_allow_branch_deliveries_from_project(frm) {
	if (!frm.doc.project) {
		silent_set_value(frm, "allow_branch_deliveries", 0);
		clear_branch_deliveries_if_disabled(frm);
		return;
	}

	frappe.db.get_value("Project", frm.doc.project, "custom_allow_branch_deliveries", (r) => {
		silent_set_value(frm, "allow_branch_deliveries", cint(r?.custom_allow_branch_deliveries));
		clear_branch_deliveries_if_disabled(frm);
	});
}

// Waybill Type decides the invoicing status:
//   Non-chargeable -> Non-chargeable, Chargeable -> Uninvoiced.
// Invoiced waybills are never touched. Returns true when the waybill type decided the status.
function apply_invoicing_status_from_waybill_type(frm) {
	if ((frm.doc.invoicing_status || "") === "Invoiced") return false;

	const waybill_type = (frm.doc.waybill_type || "").trim();
	if (waybill_type === "Non-chargeable") {
		silent_set_value(frm, "invoicing_status", "Non-chargeable");
		return true;
	}
	if (waybill_type === "Chargeable") {
		silent_set_value(frm, "invoicing_status", "Uninvoiced");
		return true;
	}
	return false;
}

// Project.custom_waybill_type -> Waybill Type (draft only).
// Setting waybill_type fires its handler, which then updates the invoicing status.
function sync_waybill_type_from_project(frm, callback) {
	if (!frm.doc.project || frm.doc.docstatus !== 0) {
		callback && callback();
		return;
	}

	frappe.db.get_value("Project", frm.doc.project, "custom_waybill_type", (r) => {
		const waybill_type = (r && r.custom_waybill_type) || "";
		if ((frm.doc.waybill_type || "") === waybill_type) {
			callback && callback();
			return;
		}
		frm.set_value("waybill_type", waybill_type).then(() => callback && callback());
	});
}

function sync_invoicing_status_from_project(frm) {
	if ((frm.doc.invoicing_status || "") === "Invoiced") {
		return;
	}

	// Waybill Type decides first
	if (apply_invoicing_status_from_waybill_type(frm)) {
		return;
	}

	// Fallback: Project chargeable flag (only when Waybill Type is empty)
	if (!frm.doc.project) {
		return;
	}

	frappe.db.get_value("Project", frm.doc.project, "custom_is_chargeable", (r) => {
		if ((frm.doc.invoicing_status || "") === "Invoiced") {
			return;
		}
		if (!cint(r?.custom_is_chargeable)) {
			silent_set_value(frm, "invoicing_status", "Non-chargeable");
		} else if ((frm.doc.invoicing_status || "") === "Non-chargeable") {
			silent_set_value(frm, "invoicing_status", "Uninvoiced");
		}
	});
}

function clear_branch_deliveries_if_disabled(frm) {
	if (frm.doc.allow_branch_deliveries) return;
	if (!(frm.doc.route_branch_details || []).length) return;

	frm.clear_table("route_branch_details");
	frm.refresh_field("route_branch_details");
	if (frm.doc.docstatus === 0) {
		calculate_trip_totals_silent(frm, true);
	}
}

function get_diesel_tab_node(frm) {
	const diesel_tab = (frm.layout?.tabs || []).find(
		(tab) => tab.df.fieldname === "diesel_adjustment_tab"
	);
	if (!diesel_tab?.wrapper) return null;
	return diesel_tab.wrapper.jquery ? diesel_tab.wrapper.get(0) : diesel_tab.wrapper;
}

function is_chargeable_waybill(frm) {
	return (frm.doc.waybill_type || "").trim() === "Chargeable";
}

function get_diesel_tab(frm) {
	return (frm.layout?.tabs || []).find((tab) => tab.df?.fieldname === "diesel_adjustment_tab");
}

function set_form_tab_visibility(frm, fieldname, hide) {
	const tab = (frm.layout?.tabs || []).find((t) => t.df?.fieldname === fieldname);
	const df =
		tab?.df || frappe.meta.get_docfield("Project Waybill", fieldname, frm.doc?.name);
	if (df) {
		df.hidden = hide ? 1 : 0;
	}
	if (tab) {
		if (hide && typeof tab.is_active === "function" && tab.is_active()) {
			const other = (frm.layout?.tabs || []).find((t) => t !== tab && !t.hidden);
			if (other && typeof other.set_active === "function") {
				other.set_active();
			}
		}
		if (typeof tab.refresh === "function") {
			tab.refresh();
		} else if (typeof tab.toggle === "function") {
			tab.toggle(!hide);
		}
	}
	$(frm.wrapper)
		.find(`.form-tabs [data-fieldname="${fieldname}"]`)
		.closest(".nav-item")
		.toggleClass("hide", !!hide)
		.toggleClass("show", !hide);
}

function set_diesel_tab_visibility(frm) {
	set_form_tab_visibility(frm, "diesel_adjustment_tab", is_chargeable_waybill(frm));
}

function set_document_approve_tab_visibility(frm) {
	const hide =
		is_monthly_chargeable_waybill(frm) || is_container_movement_chargeable_waybill(frm);
	set_form_tab_visibility(frm, "tab_2_tab", hide);
}

function setup_diesel_tab_ui(frm) {
	set_diesel_tab_visibility(frm);
	if (is_chargeable_waybill(frm)) return;

	const tab_node = get_diesel_tab_node(frm);
	if (!tab_node) return;

	const diesel_tab = get_diesel_tab(frm);
	const tab_label = __("Trip and Diesel");
	if (diesel_tab) {
		diesel_tab.df.label = tab_label;
	}
	$(frm.wrapper).find('.form-tabs [data-fieldname="diesel_adjustment_tab"]').text(tab_label);

	$(tab_node).addClass("fleeto-diesel-tab");

	const section_wrapper = frm.fields_dict.section_break_expenses?.wrapper;
	const section_node = section_wrapper
		? section_wrapper.jquery
			? section_wrapper.get(0)
			: section_wrapper
		: null;
	const adj_wrapper = frm.fields_dict.diesel_adjustments?.wrapper;
	const adj_node = adj_wrapper ? (adj_wrapper.jquery ? adj_wrapper.get(0) : adj_wrapper) : null;
	const diesel_balance_wrapper = frm.fields_dict.section_break_diesel_balance?.wrapper;
	const diesel_balance_node = diesel_balance_wrapper
		? diesel_balance_wrapper.jquery
			? diesel_balance_wrapper.get(0)
			: diesel_balance_wrapper
		: null;
	const trip_money_section_wrapper =
		frm.fields_dict.section_break_trip_money_adjustments?.wrapper;
	const trip_money_section_node = trip_money_section_wrapper
		? trip_money_section_wrapper.jquery
			? trip_money_section_wrapper.get(0)
			: trip_money_section_wrapper
		: null;
	const trip_money_wrapper = frm.fields_dict.trip_money_adjustments?.wrapper;
	const trip_money_node = trip_money_wrapper
		? trip_money_wrapper.jquery
			? trip_money_wrapper.get(0)
			: trip_money_wrapper
		: null;
	const trip_money_balance_wrapper = frm.fields_dict.section_break_trip_money_balance?.wrapper;
	const trip_money_balance_node = trip_money_balance_wrapper
		? trip_money_balance_wrapper.jquery
			? trip_money_balance_wrapper.get(0)
			: trip_money_balance_wrapper
		: null;

	ensure_diesel_tab_shell(frm, tab_node);
	const shell_node = frm._fleeto_diesel_shell?.get?.(0);

	const append_in_order = (nodes) => {
		let anchor = null;
		nodes.filter(Boolean).forEach((node) => {
			if (!anchor) {
				if (tab_node.firstChild !== node) {
					tab_node.prepend(node);
				}
			} else if (anchor.nextSibling !== node) {
				anchor.after(node);
			}
			anchor = node;
		});
		return anchor;
	};

	append_in_order([
		shell_node,
		adj_node,
		diesel_balance_node,
		trip_money_section_node,
		trip_money_node,
		trip_money_balance_node,
		section_node,
	]);
	if (section_node) {
		const $head = $(section_node).find(".section-head").first();
		if ($head.length) {
			$head.text(__("Trip expenses"));
		}
	}
	tab_node.querySelectorAll(":scope > .empty-section").forEach((el) => el.remove());

	if (frm.fields_dict.trip_expenses_html) {
		frm.set_df_property("trip_expenses_html", "label", "");
	}
	apply_diesel_adjustments_field_chrome(frm);

	render_petroapp_diesel_consumption(frm);
	render_diesel_adjustment_summary(frm);
	hide_diesel_journal_amount(frm);
	style_diesel_adjustment_grid(frm);
	setup_diesel_adjustment_buttons(frm);
	render_trip_money_adjustment_summary(frm);
	style_trip_money_adjustment_grid(frm);
	setup_trip_money_adjustment_buttons(frm);
}

function apply_diesel_adjustments_field_chrome(frm) {
	const field = frm.fields_dict.diesel_adjustments;
	if (!field?.$wrapper) return;
	const label = __("Adjustments");
	const description = __("Add or remove diesel expense.");

	const meta_df = frappe.meta.get_docfield(
		"Project Waybill",
		"diesel_adjustments",
		frm.doc?.name
	);
	if (meta_df) {
		meta_df.label = label;
		meta_df.description = description;
	}
	if (field.df) {
		field.df.label = label;
		field.df.description = description;
	}

	const paint = () => {
		if (!frm.fields_dict.diesel_adjustments?.$wrapper) return;
		const $wrap = frm.fields_dict.diesel_adjustments.$wrapper;
		$wrap.find(".help-box, .fleeto-diesel-desc, .grid-description").remove();
		$wrap.children("p, .help-box, .text-muted, .small").each(function () {
			const text = ($(this).text() || "").trim();
			if (
				!text ||
				text === description ||
				text.includes("Post Adj") ||
				text.includes("extra diesel") ||
				text.includes("Add or remove diesel")
			) {
				$(this).remove();
			}
		});
		$wrap.find(".control-label").first().text(label);
		const $help = $('<p class="help-box small text-muted fleeto-diesel-desc"></p>').text(
			description
		);
		const $label = $wrap.find(".control-label").first();
		if ($label.length) {
			$label.after($help);
		} else {
			$wrap.prepend($help);
		}
	};

	paint();
	setTimeout(paint, 0);
	setTimeout(paint, 200);
}

function ensure_diesel_tab_shell(frm, tab_node) {
	let $shell = $(tab_node).children(".fleeto-diesel-shell");
	if (!$shell.length) {
		$shell = $('<div class="fleeto-diesel-shell"></div>');
		$(tab_node).prepend($shell);
	}
	if (!$shell.children(".fleeto-diesel-petroapp").length) {
		$shell.append('<div class="fleeto-diesel-petroapp"></div>');
	}
	$shell.children(".fleeto-diesel-totals").remove();
	frm._fleeto_diesel_shell = $shell;
}

const DIESEL_JOURNAL_DIVISOR = 1.15;

function diesel_journal_cut_amount(amount) {
	return flt(flt(amount) / DIESEL_JOURNAL_DIVISOR, 2);
}

function refresh_diesel_balance_fields(frm) {
	const totals = diesel_adjustment_totals(frm);
	const apply = (fieldname, value) => {
		if (!frm.fields_dict[fieldname]) return;
		if (flt(frm.doc[fieldname]) === flt(value)) return;
		frm.doc[fieldname] = value;
		frm.refresh_field(fieldname);
	};
	apply("diesel_original", totals.original);
	apply("diesel_extra", totals.extra);
	apply("diesel_deduction", totals.deduction);
	apply("diesel_final", totals.final);
}

function diesel_metric_html(label, value, tone) {
	return `<div class="fleeto-diesel-metric" data-tone="${frappe.utils.escape_html(
		tone || "muted"
	)}">
		<div class="fleeto-diesel-metric-label">${frappe.utils.escape_html(label)}</div>
		<div class="fleeto-diesel-metric-value">${value}</div>
	</div>`;
}

function render_petroapp_diesel_consumption(frm) {
	const $shell = frm._fleeto_diesel_shell;
	if (!$shell || !$shell.length) return;
	const $box = $shell.children(".fleeto-diesel-petroapp");
	if (frm.is_new()) {
		$box.empty().hide();
		return;
	}
	const waybill_name = frm.doc.name;
	frappe.call({
		method: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_waybill_petroapp_diesel_consumption",
		args: { waybill_name },
		callback(r) {
			if (!frm.doc || frm.doc.name !== waybill_name || !$box.closest("body").length) return;
			const data = r.message || {};
			if (!data.exists) {
				$box.empty().hide();
				return;
			}
			const money = (amount) =>
				amount == null ? __("—") : format_way_bill_currency(frm, amount);
			$box.show().html(
				`<div class="fleeto-diesel-panel">
						<div class="fleeto-diesel-panel-head">
							<div class="fleeto-diesel-panel-title">${__("PetroApp")}</div>
						</div>
						<div class="fleeto-diesel-metrics is-three">
							${diesel_metric_html(__("Max"), money(data.max), "primary")}
							${diesel_metric_html(__("Consumed"), money(data.consumed), "danger")}
							${diesel_metric_html(__("Remaining"), money(data.remaining), "success")}
						</div>
					</div>`
			);
		},
	});
}

function render_trip_expenses_html(frm) {
	const html_field = frm.get_field("trip_expenses_html");
	if (!html_field) return;

	if (frm.is_new()) {
		html_field.$wrapper.html(
			`<div class="fleeto-trip-expenses"><div class="fleeto-trip-expenses-card fleeto-trip-expenses-empty-card"><div class="fleeto-trip-expenses-empty"><div class="fleeto-trip-expenses-empty-title">${__(
				"Save the waybill first"
			)}</div><div class="fleeto-trip-expenses-empty-hint">${__(
				"Trip expenses appear here after the Project Waybill is saved."
			)}</div></div></div></div>`
		);
		return;
	}

	clearTimeout(frm._fleeto_trip_expenses_timer);
	frm._fleeto_trip_expenses_timer = setTimeout(() => {
		_load_trip_expenses_html(frm, html_field);
	}, 250);
}

function open_fleeto_doc_in_new_tab(doctype, name) {
	if (!doctype || !name) return;
	const url = frappe.utils.get_form_link(doctype, name);
	window.open(url, "_blank", "noopener,noreferrer");
}

function open_fleeto_expense_route(route) {
	if (!route) return;
	if (route.type === "form") {
		open_fleeto_doc_in_new_tab(route.doctype, route.name);
		return;
	}
	if (route.type === "list") {
		const slug = frappe.router.slug(route.doctype);
		const filters = route.filters || {};
		const params = new URLSearchParams();
		Object.keys(filters).forEach((key) => {
			const value = filters[key];
			if (value == null || value === "") return;
			params.set(key, value);
		});
		const query = params.toString();
		window.open(
			query ? `/app/${slug}?${query}` : `/app/${slug}`,
			"_blank",
			"noopener,noreferrer"
		);
	}
}

function bind_trip_expenses_interactions($wrap) {
	$wrap.find(".fleeto-expense-row").on("click", function (e) {
		if ($(e.target).closest(".fleeto-unpaid-link").length) return;
		open_fleeto_doc_in_new_tab($(this).data("doctype"), $(this).data("name"));
	});
	$wrap.find(".fleeto-expense-row").on("keydown", function (e) {
		if (e.key !== "Enter" && e.key !== " ") return;
		e.preventDefault();
		$(this).trigger("click");
	});
	$wrap.find(".fleeto-unpaid-link").on("click", function (e) {
		e.preventDefault();
		e.stopPropagation();
		open_fleeto_expense_route($(this).data("route"));
	});
}

function _load_trip_expenses_html(frm, html_field) {
	const way_bill_name = frm.doc.name;
	const closed = {};
	html_field.$wrapper.find("details.fleeto-trip-expenses-card[data-section]").each(function () {
		closed[this.getAttribute("data-section")] = !this.open;
	});

	frappe.call({
		method: "fleeto.api.trip_expense.get_trip_expenses_html",
		args: { way_bill_name },
		callback(r) {
			if (frm.doc.name !== way_bill_name) return;
			html_field.$wrapper.html(r.message || "");
			html_field.$wrapper
				.find("details.fleeto-trip-expenses-card[data-section]")
				.each(function () {
					const section = this.getAttribute("data-section");
					if (closed[section]) {
						this.open = false;
					}
				});
			bind_trip_expenses_interactions(html_field.$wrapper);
		},
	});
}

function get_suggested_trip_expense_amount(frm, expense_type) {
	const type = (expense_type || "").trim();
	if (type === "Diesel") return flt(frm.doc.total_diesel_cost);
	if (type === "Trip Money") return flt(frm.doc.total_trip_amount);
	return 0;
}

function prompt_create_trip_expense(frm, expenseTypes) {
	const defaultExpenseType = expenseTypes[0];
	const dialog = new frappe.ui.Dialog({
		title: __("Create Trip Expense"),
		fields: [
			{
				fieldname: "amount",
				label: __("Amount"),
				fieldtype: "Currency",
				reqd: 1,
				default: get_suggested_trip_expense_amount(frm, defaultExpenseType),
			},
			{
				fieldname: "expense_type",
				label: __("Expense Type"),
				fieldtype: "Select",
				options: expenseTypes.join("\n"),
				default: defaultExpenseType,
				reqd: 1,
				onchange() {
					const suggested = get_suggested_trip_expense_amount(
						frm,
						dialog.get_value("expense_type"),
					);
					if (suggested > 0) {
						dialog.set_value("amount", suggested);
					}
				},
			},
			{
				fieldname: "remarks",
				label: __("Remarks"),
				fieldtype: "Small Text",
			},
		],
		primary_action_label: __("Create"),
		primary_action(values) {
			const amount = flt(values.amount);
			if (amount <= 0) {
				frappe.msgprint(__("Amount must be greater than zero."));
				return;
			}

			fleeto.trip_expense_cap.check_and_confirm(
				{
					way_bill_name: frm.doc.name,
					amount,
					expense_type: values.expense_type,
				},
				() => {
					create_trip_expense_from_way_bill(frm, {
						amount,
						expense_type: values.expense_type,
						remarks: values.remarks,
					});
					dialog.hide();
				},
			);
		},
	});

	dialog.show();
}

function clear_chargeable_waybill_menu_buttons(frm) {
	const createLabel = __("Create Trip Expense");
	const viewLabel = __("View Trip Expenses");
	const claimsLabel = __("Expense Claims");
	const movementLabel = __("Container Movement");
	const checkRoutesLabel = __("Check / Update Routes");
	frm.remove_custom_button(createLabel, __("Create"));
	frm.remove_custom_button(createLabel);
	frm.remove_custom_button(__("EIR"), __("Create"));
	frm.remove_custom_button(__("EIR"));
	frm.remove_custom_button(viewLabel, __("View"));
	frm.remove_custom_button(viewLabel);
	frm.remove_custom_button(claimsLabel, __("View"));
	frm.remove_custom_button(claimsLabel);
	frm.remove_custom_button(movementLabel, __("View"));
	frm.remove_custom_button(movementLabel);
	frm.remove_custom_button(__("Update and Lock Tables"), __("Actions"));
	frm.remove_custom_button(__("Unlock Tables"), __("Actions"));
	frm.remove_custom_button(__("Mark Diesel Paid"), __("Pay"));
	frm.remove_custom_button(__("Mark Diesel Paid"));
	frm.remove_custom_button(checkRoutesLabel, __("Actions"));
	frm.remove_custom_button(checkRoutesLabel);
}

function style_cm_route_check_button(frm, has_updates) {
	const checkRoutesLabel = __("Check / Update Routes");
	const btn = frm.custom_buttons && frm.custom_buttons[checkRoutesLabel];
	if (!btn) return;
	btn.removeClass("btn-default btn-primary btn-secondary btn-danger btn-success");
	btn.addClass(has_updates ? "btn-danger" : "btn-success");
}

function clear_chargeable_invoice_button(frm) {
	const label = __("Create Invoice");
	frm.remove_custom_button(label);
}

function can_show_chargeable_create_invoice(frm) {
	if (frm.is_new() || cint(frm.doc.docstatus) !== 1) return false;
	if ((frm.doc.waybill_type || "").trim() !== "Chargeable") return false;
	if ((frm.doc.status || "").trim() !== "Closed") return false;
	if ((frm.doc.invoicing_status || "").trim() === "Invoiced") return false;
	const existing = (frm.doc.sales_invoice || "").trim();
	if (existing) return false;
	return true;
}

function run_create_chargeable_sales_invoice(frm) {
	frappe.call({
		method: "fleeto.api.monthly_chargeable.create_chargeable_waybill_sales_invoice",
		args: {
			waybill: frm.doc.name,
			waybills: [frm.doc.name],
		},
		freeze: true,
		freeze_message: __("Creating draft Sales Invoice..."),
		callback(r) {
			const result = r.message || {};
			const invoice = (result.sales_invoice || "").trim();
			frm.reload_doc().then(() => {
				const parts = [
					__("Draft Sales Invoice {0} created.", [invoice || "-"]),
				];
				const skipped = result.skipped || [];
				if (skipped.length) {
					parts.push(
						__("Skipped {0} already-invoiced/invalid waybill(s).", [
							skipped.length,
						]),
					);
				}
				frappe.show_alert({
					message: parts.join(" "),
					indicator: "green",
				});
				if (invoice) {
					frappe.set_route("Form", "Sales Invoice", invoice);
				}
			});
		},
	});
}

function format_undelivered_source_waybill_rows(rows) {
	const list = rows || [];
	if (!list.length) return "";
	return `<ul class="mb-0 pl-3">${list
		.map((row) => {
			const wb = frappe.utils.escape_html(row.waybill || "-");
			const status = frappe.utils.escape_html(row.status || "-");
			return `<li><b>${wb}</b> · ${__("Status")}: ${status}</li>`;
		})
		.join("")}</ul>`;
}

function open_chargeable_invoice_warn_dialog(frm, undelivered, incomplete_routes) {
	const undelivered_rows = undelivered || [];
	const incomplete = incomplete_routes || [];
	const sections = [
		`<div class="mb-3">${__(
			"There are warnings on this Chargeable. You can continue and create the draft Sales Invoice, or cancel.",
		)}</div>`,
	];
	if (undelivered_rows.length) {
		sections.push(`
			<div class="mb-2 font-weight-bold">${__("Source waybill(s) not Delivered")}</div>
			<div class="mb-3 p-2 rounded" style="background:#fef2f2; border:1px solid #fca5a5;">
				${format_undelivered_source_waybill_rows(undelivered_rows)}
			</div>
		`);
	}
	if (incomplete.length) {
		sections.push(`
			<div class="mb-2 font-weight-bold">${__("Incomplete route(s)")}</div>
			<div class="mb-0 p-2 rounded" style="background:#fff7ed; border:1px solid #fdba74;">
				${format_cm_route_preview_rows(incomplete)}
			</div>
		`);
	}
	const dialog = new frappe.ui.Dialog({
		title: __("Invoice warnings"),
		size: "large",
		fields: [{ fieldname: "summary", fieldtype: "HTML" }],
		primary_action_label: __("Continue"),
		primary_action() {
			dialog.hide();
			run_create_chargeable_sales_invoice(frm);
		},
		secondary_action_label: __("Cancel"),
		secondary_action() {
			dialog.hide();
		},
	});
	dialog.fields_dict.summary.$wrapper.html(sections.join(""));
	dialog.show();
}

function start_chargeable_create_invoice(frm) {
	if (frm.is_dirty()) {
		frappe.msgprint(__("Save the Project Waybill first."));
		return;
	}
	if (!can_show_chargeable_create_invoice(frm)) {
		frappe.msgprint(__("Create Invoice is only available for Closed Chargeable waybills."));
		return;
	}

	frappe.call({
		method: "fleeto.api.monthly_chargeable.check_chargeable_source_waybills_delivered",
		args: {
			waybill: frm.doc.name,
			waybills: [frm.doc.name],
		},
		freeze: true,
		freeze_message: __("Checking source waybills..."),
		callback(r) {
			const result = r.message || {};
			const undelivered = result.undelivered_source_waybills || [];
			const incomplete = result.incomplete_routes || [];
			if (undelivered.length || incomplete.length) {
				open_chargeable_invoice_warn_dialog(frm, undelivered, incomplete);
				return;
			}
			run_create_chargeable_sales_invoice(frm);
		},
	});
}

function setup_chargeable_invoice_actions(frm) {
	clear_chargeable_invoice_button(frm);
	if (!can_show_chargeable_create_invoice(frm)) return;

	const label = __("Create Invoice");
	frm.add_custom_button(label, () => start_chargeable_create_invoice(frm));
	const btn = frm.custom_buttons && frm.custom_buttons[label];
	if (btn) {
		btn.removeClass("btn-default btn-secondary").addClass("btn-primary");
	}
}

function is_closed_open_closed_chargeable(frm) {
	return (
		uses_open_closed_waybill_status(frm) &&
		cint(frm.doc.docstatus) === 1 &&
		(frm.doc.status || "").trim() === "Closed"
	);
}

function apply_closed_chargeable_edit_lock(frm) {
	if (!frm || frm.is_new()) return;
	if (!uses_open_closed_waybill_status(frm)) return;
	if (cint(frm.doc.docstatus) !== 1) return;

	if (!is_closed_open_closed_chargeable(frm)) {
		frm.enable_save();
		return;
	}

	frm.disable_save();
	[
		"monthly_items",
		"container_chargeable_items",
		"chargeable_route_details",
		"start",
		"end",
		"booking_number",
		"customer_po",
		"remarks",
		"vehicle",
		"driver",
		"transporter",
		"outsource_transport",
	].forEach((fieldname) => {
		if (!frm.fields_dict[fieldname]) return;
		frm.set_df_property(fieldname, "read_only", 1);
		const grid = frm.fields_dict[fieldname].grid;
		if (!grid) return;
		grid.cannot_add_rows = true;
		grid.cannot_delete_rows = true;
		if (typeof grid.update_docfield_property === "function") {
			(grid.docfields || []).forEach((df) => {
				if (!df || !df.fieldname) return;
				grid.update_docfield_property(df.fieldname, "read_only", 1);
			});
		}
		grid.refresh();
	});
}

function setup_cm_chargeable_route_actions(frm) {
	const checkRoutesLabel = __("Check / Update Routes");
	frm.remove_custom_button(checkRoutesLabel, __("Actions"));
	frm.remove_custom_button(checkRoutesLabel);
	if (frm.is_new() || frm.doc.docstatus === 2) return;
	if (!is_container_movement_chargeable_waybill(frm)) return;
	if (is_closed_open_closed_chargeable(frm)) return;

	frm.add_custom_button(checkRoutesLabel, () => open_cm_chargeable_route_check_dialog(frm));
	style_cm_route_check_button(frm, false);

	const token = (frm._cm_route_check_token = (frm._cm_route_check_token || 0) + 1);
	frappe.call({
		method: "fleeto.api.monthly_chargeable.get_cm_chargeable_route_check",
		args: { waybill: frm.doc.name },
		callback(r) {
			if (token !== frm._cm_route_check_token) return;
			const can_update = !!(r.message && r.message.can_update);
			const pending = (r.message && r.message.pending_routes) || [];
			style_cm_route_check_button(frm, can_update || pending.length > 0);
		},
		error() {
			if (token !== frm._cm_route_check_token) return;
			style_cm_route_check_button(frm, false);
		},
	});
}

function format_cm_route_preview_rows(routes) {
	const rows = routes || [];
	if (!rows.length) {
		return `<div class="text-muted">${__("No routes.")}</div>`;
	}
	return `<ul class="mb-0 pl-3">${rows
		.map((row) => {
			const route = frappe.utils.escape_html(row.route_name || row.route || "-");
			const activity = frappe.utils.escape_html(row.activity || "-");
			const loading = frappe.utils.escape_html(row.loading || "-");
			const off = frappe.utils.escape_html(row.off_loading || "-");
			const container = (row.container_number || row.container || "").trim();
			const container_txt = container
				? ` · ${frappe.utils.escape_html(container)}`
				: "";
			const source = (row.source_waybill || "").trim();
			const source_txt = source
				? ` · ${__("from")} ${frappe.utils.escape_html(source)}`
				: "";
			const done = cint(row.completed)
				? ` · <span style="color:#166534;font-weight:700;">${__("Completed")}</span>`
				: ` · <span style="color:#9a3412;font-weight:700;">${__("Pending")}</span>`;
			return `<li><b>${route}</b> · ${activity} · ${loading} → ${off}${container_txt}${source_txt}${done}</li>`;
		})
		.join("")}</ul>`;
}

function run_cm_chargeable_route_update(frm) {
	frappe.call({
		method: "fleeto.api.monthly_chargeable.update_cm_chargeable_routes_from_booking",
		args: { waybill: frm.doc.name },
		freeze: true,
		freeze_message: __("Updating completed routes..."),
		callback(res) {
			const result = res.message || {};
			frm.reload_doc().then(() => {
				const parts = [
					__("Marked {0} route(s) Completed.", [
						cint(result.routes_completed),
					]),
				];
				if (cint(result.booking_routes_added) || cint(result.route_count)) {
					parts.push(
						__("Added {0} route(s).", [
							cint(result.booking_routes_added) ||
								cint(result.route_count),
						]),
					);
				}
				if (cint(result.pending_count)) {
					parts.push(
						__("{0} still pending Delivered trip(s).", [
							cint(result.pending_count),
						]),
					);
				}
				frappe.show_alert({
					message: parts.join(" "),
					indicator: "green",
				});
			});
		},
	});
}

function open_cm_chargeable_route_check_dialog(frm) {
	if (frm.is_new() || frm.is_dirty()) {
		frappe.msgprint(__("Save the Project Waybill first."));
		return;
	}
	frappe.call({
		method: "fleeto.api.monthly_chargeable.get_cm_chargeable_route_check",
		args: { waybill: frm.doc.name },
		freeze: true,
		freeze_message: __("Checking completed routes..."),
		callback(r) {
			const ctx = r.message || {};
			const containers = (ctx.containers || [])
				.map((c) => frappe.utils.escape_html(c))
				.join(", ");
			const completable = ctx.completable_routes || [];
			const pending = ctx.pending_routes || [];
			const missing_booking = ctx.missing_booking_routes || [];
			const can_update = !!ctx.can_update;

			if (ctx.all_completed) {
				frappe.msgprint({
					title: __("Check / Update Routes"),
					indicator: "green",
					message: __(
						"All routes are Completed for container(s) {0}.",
						[containers || "-"],
					),
				});
				return;
			}

			const dialog = new frappe.ui.Dialog({
				title: __("Check / Update Routes"),
				size: "large",
				fields: [{ fieldname: "summary", fieldtype: "HTML" }],
				primary_action_label: can_update
					? __("Update Completed Routes")
					: __("Close"),
				primary_action() {
					dialog.hide();
					if (can_update) {
						run_cm_chargeable_route_update(frm);
					}
				},
			});

			const sections = [
				`<div class="mb-3">
					<div><b>${__("Containers")}:</b> ${containers || "-"}</div>
					<div><b>${__("Linked booking")}:</b> ${frappe.utils.escape_html(
						ctx.booking || "",
					)}</div>
				</div>`,
				`<div class="mb-2 font-weight-bold">${__("Current routes")}</div>
				<div class="mb-3 p-2 rounded" style="background:#f8fafc; border:1px solid #e2e8f0;">
					${format_cm_route_preview_rows(ctx.current_routes)}
				</div>`,
			];

			if (completable.length) {
				sections.push(`
					<div class="mb-2 font-weight-bold">${__(
						"Can mark Completed now (Delivered trip on same project + container)",
					)}</div>
					<div class="mb-3 p-2 rounded" style="background:#ecfdf3; border:1px solid #86efac;">
						${format_cm_route_preview_rows(completable)}
					</div>
				`);
			}
			if (missing_booking.length) {
				sections.push(`
					<div class="mb-2 font-weight-bold">${__("Missing booking routes")}</div>
					<div class="mb-3 p-2 rounded" style="background:#fff7ed; border:1px solid #fdba74;">
						${format_cm_route_preview_rows(missing_booking)}
					</div>
				`);
			}
			if (pending.length) {
				sections.push(`
					<div class="mb-2 font-weight-bold">${__(
						"Still pending (no Delivered trip on same project + container yet)",
					)}</div>
					<div class="mb-3 p-2 rounded" style="background:#fef2f2; border:1px solid #fca5a5;">
						${format_cm_route_preview_rows(pending)}
					</div>
				`);
			}

			sections.push(`
				<div class="text-muted small mt-2">${__(
					"Update Completed Routes marks Pending routes Completed from any Delivered trip Project Waybill on the same project and container (booking does not have to match), and adds any missing booking routes.",
				)}</div>
			`);

			dialog.fields_dict.summary.$wrapper.html(sections.join(""));
			dialog.show();
		},
	});
}

function setup_trip_expense_actions(frm) {
	if (frm.is_new() || frm.doc.docstatus === 2) return;

	const createLabel = __("Create Trip Expense");
	const viewLabel = __("View Trip Expenses");
	const movementLabel = __("Container Movement");
	const claimsLabel = __("Expense Claims");

	clear_chargeable_waybill_menu_buttons(frm);

	if ((frm.doc.waybill_type || "").trim() === "Chargeable") {
		return;
	}

	setup_diesel_adjustment_buttons(frm);

	frm.add_custom_button(
		viewLabel,
		() => {
			frappe.set_route("List", "Fleet Trip Expense", { way_bill: frm.doc.name });
		},
		__("View"),
	);
	frm.add_custom_button(
		claimsLabel,
		() => {
			frappe.set_route("List", "Expense Claim", { custom_project_waybill: frm.doc.name });
		},
		__("View"),
	);
	frm.add_custom_button(
		movementLabel,
		() => {
			frappe.route_options = { project_waybill: frm.doc.name };
			frappe.set_route("query-report", "Container Movement");
		},
		__("View"),
	);
	frm.add_custom_button(
		claimsLabel,
		() => {
			frappe.set_route("List", "Expense Claim", { custom_project_waybill: frm.doc.name });
		},
		__("View")
	);
	frm.add_custom_button(
		movementLabel,
		() => {
			frappe.route_options = { project_waybill: frm.doc.name };
			frappe.set_route("query-report", "Container Movement");
		},
		__("View")
	);

	if (frm.doc.docstatus !== 1) return;

	if (cint(frm.doc.outsource_transport)) {
		return;
	}

	frm.add_custom_button(
		createLabel,
		() => {
			frappe.call({
				method: "fleeto.api.trip_expense.get_trip_expense_type_options",
				args: { company: frm.doc.company || "" },
				callback(r) {
					const expenseTypes = (r.message || []).filter(
						(type) => (type || "").trim().toLowerCase() !== "diesel"
					);
					if (!expenseTypes.length) {
						frappe.msgprint(
							__(
								"No trip expense types available. Use Leave or Diesel Adjustments for diesel."
							)
						);
						return;
					}

					prompt_create_trip_expense(frm, expenseTypes);
				},
			});
		},
		__("Create"),
	);

	frm.remove_custom_button(__("Mark Diesel Paid"), __("Pay"));
	frm.remove_custom_button(__("Mark Diesel Paid"));
}

const WAY_BILL_STATUS_ORDER = ["Create", "Loading", "Leave", "Arrive", "Delivered"];
const MONTHLY_WAY_BILL_STATUS_ORDER = ["Open", "Closed"];
const WAY_BILL_TERMINAL_STATUSES = new Set([
	"Delivered",
	"Closed",
	"Canceled",
	"Completed",
	"Cancel",
]);
const WAY_BILL_STATUS_BUTTON_GROUP = __("Status");

function is_monthly_chargeable_waybill(frm, transport_system) {
	return (
		(transport_system || frm._fleeto_transportation_system || "").trim() === "Monthly Basic" &&
		(frm.doc.waybill_type || "").trim() === "Chargeable"
	);
}

function is_container_movement_chargeable_waybill(frm, transport_system) {
	return (
		(transport_system || frm._fleeto_transportation_system || "").trim() ===
			"Container Movement" && (frm.doc.waybill_type || "").trim() === "Chargeable"
	);
}

function is_container_movement_trip_waybill(frm, transport_system) {
	return (
		(transport_system || frm._fleeto_transportation_system || "").trim() ===
			"Container Movement" && (frm.doc.waybill_type || "").trim() !== "Chargeable"
	);
}

function get_trip_waybill_container_numbers(containers) {
	const out = [];
	const seen = {};
	(containers || []).forEach((row) => {
		const number = String((row && (row.container_number || row.container_no)) || "").trim();
		const key = number.toUpperCase();
		if (!number || seen[key]) return;
		seen[key] = true;
		out.push(number);
	});
	return out;
}

function ensure_open_chargeables_for_trip_waybill(frm, containers) {
	const numbers = get_trip_waybill_container_numbers(
		containers !== undefined ? containers : frm.doc.containers || [],
	);
	const project = (frm.doc.project || "").trim();
	if (!frm.is_new() || !numbers.length || !project) {
		return Promise.resolve(true);
	}
	if (
		frm._fleeto_transportation_system &&
		!is_container_movement_trip_waybill(frm)
	) {
		return Promise.resolve(true);
	}
	return frappe
		.xcall("fleeto.api.monthly_chargeable.check_containers_have_open_chargeable", {
			project,
			containers: numbers,
		})
		.then((out) => {
			const missing = (out && out.missing) || [];
			if (!(out && out.required) || !missing.length) {
				return true;
			}
			frappe.msgprint({
				title: __("Chargeable Required"),
				indicator: "orange",
				message: __(
					"Create an open Chargeable Project Waybill first for: {0}. Use Create → Chargeable Waybill on the booking.",
					[frappe.utils.escape_html(missing.join(", "))],
				),
			});
			frappe.validated = false;
			return Promise.reject();
		});
}

function uses_open_closed_waybill_status(frm, transport_system) {
	return (
		is_monthly_chargeable_waybill(frm, transport_system) ||
		is_container_movement_chargeable_waybill(frm, transport_system)
	);
}

function get_way_bill_status_order(frm) {
	return uses_open_closed_waybill_status(frm)
		? MONTHLY_WAY_BILL_STATUS_ORDER
		: WAY_BILL_STATUS_ORDER;
}

function get_default_way_bill_status(frm) {
	return uses_open_closed_waybill_status(frm) ? "Open" : "Create";
}

function get_next_way_bill_status(current_status, frm) {
	const order = frm ? get_way_bill_status_order(frm) : WAY_BILL_STATUS_ORDER;
	let current = (current_status || get_default_way_bill_status(frm)).trim();
	if (current === "Cancel") current = "Canceled";
	if (WAY_BILL_TERMINAL_STATUSES.has(current)) return null;

	const current_index = order.indexOf(current);
	if (current_index < 0 || current_index + 1 >= order.length) return null;

	return order[current_index + 1];
}

function clear_way_bill_status_buttons(frm) {
	const statuses = new Set([
		...WAY_BILL_STATUS_ORDER.slice(1),
		...MONTHLY_WAY_BILL_STATUS_ORDER.slice(1),
		"Canceled",
	]);
	statuses.forEach((status) => {
		frm.remove_custom_button(__(status), WAY_BILL_STATUS_BUTTON_GROUP);
	});
}

function setup_way_bill_status_ui(frm) {
	setup_way_bill_shortcuts(frm);
	frm.set_df_property("status", "read_only", 1);
	clear_way_bill_status_buttons(frm);

	if (frm.is_new() || frm.doc.docstatus !== 1) {
		const default_status = get_default_way_bill_status(frm);
		if ((frm.doc.status || "").trim() !== default_status && frm.doc.docstatus === 0) {
			silent_set_value(frm, "status", default_status);
		}
		return;
	}

	const next_status = get_next_way_bill_status(frm.doc.status, frm);
	if (next_status) {
		frm.add_custom_button(
			__(next_status),
			() => prompt_advance_way_bill_status(frm, next_status),
			WAY_BILL_STATUS_BUTTON_GROUP,
		);
	}

	frm.add_custom_button(
		__("Canceled"),
		() => cancel_waybill_with_reason(frm),
		WAY_BILL_STATUS_BUTTON_GROUP,
	);
}

function setup_waybill_cancel_ui(frm) {
	const has_reason = !!(frm.doc.cancel_reason || "").trim();
	frm.toggle_display("cancel_reason", has_reason || frm.doc.docstatus === 2);
	frm.toggle_display(
		"cancel_reason_detail",
		has_reason && (frm.doc.cancel_reason || "").trim() === "Other",
	);
}

function prompt_waybill_cancel_reason(frm) {
	return new Promise((resolve, reject) => {
		const dialog = new frappe.ui.Dialog({
			title: __("Cancel Project Waybill"),
			fields: [
				{
					fieldname: "cancel_reason",
					label: __("Cancel Reason"),
					fieldtype: "Select",
					options: [
						"",
						"Vehicle Breakdown",
						"Vehicle Total Loss",
						"Vehicle Accident",
						"Other",
					].join("\n"),
					reqd: 1,
					onchange() {
						const is_other = dialog.get_value("cancel_reason") === "Other";
						dialog.set_df_property("cancel_reason_detail", "reqd", is_other ? 1 : 0);
						dialog.set_df_property("cancel_reason_detail", "hidden", is_other ? 0 : 1);
						if (!is_other) {
							dialog.set_value("cancel_reason_detail", "");
						}
					},
				},
				{
					fieldname: "cancel_reason_detail",
					label: __("Cancel Reason Detail"),
					fieldtype: "Small Text",
					hidden: 1,
				},
			],
			primary_action_label: __("Continue"),
			primary_action(values) {
				const reason = (values.cancel_reason || "").trim();
				const detail = (values.cancel_reason_detail || "").trim();
				if (!reason) {
					frappe.msgprint(__("Cancel Reason is required."));
					return;
				}
				if (reason === "Other" && !detail) {
					frappe.msgprint(__("Please specify the cancel reason detail."));
					return;
				}

				dialog.hide();
				frappe.call({
					method: "fleeto.api.waybill_cancel.set_waybill_cancel_reason",
					args: {
						way_bill_name: frm.doc.name,
						cancel_reason: reason,
						cancel_reason_detail: detail,
					},
					freeze: true,
					callback(r) {
						frm.doc.cancel_reason = r.message?.cancel_reason || reason;
						frm.doc.cancel_reason_detail = r.message?.cancel_reason_detail || detail;
						frm.refresh_field("cancel_reason");
						frm.refresh_field("cancel_reason_detail");
						resolve(r.message);
					},
					error() {
						reject();
					},
				});
			},
		});

		dialog.$wrapper.on("hidden.bs.modal", () => {
			if (!(frm.doc.cancel_reason || "").trim()) {
				reject();
			}
		});

		dialog.show();
	});
}

function cancel_waybill_with_reason(frm) {
	frappe.confirm(__("Cancel this Project Waybill?"), () => {
		const run_cancel = () => {
			frm.savecancel();
		};

		if ((frm.doc.cancel_reason || "").trim()) {
			run_cancel();
			return;
		}

		prompt_waybill_cancel_reason(frm)
			.then(() => run_cancel())
			.catch(() => {});
	});
}

function prompt_advance_way_bill_status(frm, next_status, skip_confirm = false) {
	if (next_status === "Delivered") {
		prompt_pod_before_delivered(frm, next_status);
		return;
	}

	if (
		next_status === "Closed" &&
		is_container_movement_chargeable_waybill(frm)
	) {
		start_cm_chargeable_close(frm, skip_confirm);
		return;
	}

	if (skip_confirm) {
		handle_status_expense_prompts(frm, next_status);
		return;
	}

	const current_status = (frm.doc.status || get_default_way_bill_status(frm)).trim();
	frappe.confirm(
		__("Change Project Waybill status from {0} to {1}?", [current_status, next_status]),
		() => {
			handle_status_expense_prompts(frm, next_status);
		},
	);
}

function open_cm_close_undelivered_dialog(undelivered) {
	const dialog = new frappe.ui.Dialog({
		title: __("Deliver waybill(s) first"),
		fields: [{ fieldname: "summary", fieldtype: "HTML" }],
		primary_action_label: __("Close"),
		primary_action() {
			dialog.hide();
		},
	});
	dialog.fields_dict.summary.$wrapper.html(`
		<div class="mb-3">
			${__(
				"This Chargeable cannot be closed until all related trip Project Waybills are Delivered.",
			)}
		</div>
		<div class="mb-2 font-weight-bold">${__("Waybill(s) to deliver")}</div>
		<div class="mb-0 p-2 rounded" style="background:#fef2f2; border:1px solid #fca5a5;">
			${format_undelivered_source_waybill_rows(undelivered)}
		</div>
	`);
	dialog.show();
}

function run_cm_chargeable_route_update_then_recheck_close(frm) {
	frappe.call({
		method: "fleeto.api.monthly_chargeable.update_cm_chargeable_routes_from_booking",
		args: { waybill: frm.doc.name },
		freeze: true,
		freeze_message: __("Updating routes..."),
		callback() {
			frm.reload_doc().then(() => {
				start_cm_chargeable_close(frm, false);
			});
		},
	});
}

function open_cm_close_incomplete_routes_dialog(frm, incomplete_routes, can_force_close) {
	const routes = incomplete_routes || [];
	const dialog_opts = {
		title: can_force_close
			? __("Routes still incomplete")
			: __("Cannot close — routes incomplete"),
		size: "large",
		fields: [{ fieldname: "summary", fieldtype: "HTML" }],
		primary_action_label: __("Update Routes"),
		primary_action() {
			dialog.hide();
			run_cm_chargeable_route_update_then_recheck_close(frm);
		},
	};
	if (can_force_close) {
		dialog_opts.secondary_action_label = __("Close Anyway");
		dialog_opts.secondary_action = () => {
			dialog.hide();
			frappe.confirm(
				__(
					"Close this Chargeable even though some nonChargeable Routes are not completed yet?",
				),
				() => advance_way_bill_status(frm, "Closed"),
			);
		};
	}
	const dialog = new frappe.ui.Dialog(dialog_opts);
	const permission_note = can_force_close
		? __(
				"You are allowed to close with incomplete routes. Close Anyway keeps pending routes as-is.",
			)
		: __(
				"Only users listed under Allowed Incomplete-Route Close Users on the project (or Administrator / System Manager / Fleeto Manager) can close while routes are incomplete.",
			);
	dialog.fields_dict.summary.$wrapper.html(`
		<div class="mb-3">
			${__(
				"This Chargeable still has incomplete nonChargeable Routes. Complete them from Delivered trip Project Waybills on the same project and container before closing.",
			)}
		</div>
		<div class="mb-2 font-weight-bold">${__("Incomplete route(s)")}</div>
		<div class="mb-3 p-2 rounded" style="background:#fff7ed; border:1px solid #fdba74;">
			${format_cm_route_preview_rows(routes)}
		</div>
		<div class="text-muted small">${permission_note}</div>
	`);
	dialog.show();
}

function confirm_then_close_cm_chargeable(frm, skip_confirm) {
	if (skip_confirm) {
		advance_way_bill_status(frm, "Closed");
		return;
	}
	const current_status = (frm.doc.status || get_default_way_bill_status(frm)).trim();
	frappe.confirm(
		__("Change Project Waybill status from {0} to {1}?", [current_status, "Closed"]),
		() => advance_way_bill_status(frm, "Closed"),
	);
}

function start_cm_chargeable_close(frm, skip_confirm = false) {
	if (frm.is_dirty()) {
		frappe.msgprint(__("Save the Project Waybill first."));
		return;
	}
	frappe.call({
		method: "fleeto.api.monthly_chargeable.check_cm_chargeable_before_close",
		args: { waybill: frm.doc.name },
		freeze: true,
		freeze_message: __("Checking trip waybills before close..."),
		callback(r) {
			const result = r.message || {};
			const undelivered = result.undelivered_source_waybills || [];
			if (undelivered.length) {
				open_cm_close_undelivered_dialog(undelivered);
				return;
			}
			const incomplete =
				result.incomplete_routes || result.missing_routes || [];
			if (incomplete.length) {
				open_cm_close_incomplete_routes_dialog(
					frm,
					incomplete,
					cint(result.can_force_close),
				);
				return;
			}
			confirm_then_close_cm_chargeable(frm, skip_confirm);
		},
	});
}

function trigger_way_bill_status_shortcut(frm, skip_confirm) {
	// Only for submitted, non-terminal waybills, and not while a dialog is already open
	if (frm.is_new() || frm.doc.docstatus !== 1) return;
	if (frm.is_dirty && frm.is_dirty()) return;
	if (window.cur_dialog) return;

	const next_status = get_next_way_bill_status(frm.doc.status, frm);
	if (!next_status) return;

	prompt_advance_way_bill_status(frm, next_status, skip_confirm);
}

let way_bill_shortcut_handler = null;

function setup_way_bill_shortcuts(frm) {
	// Remove any old listener so refresh never stacks duplicates
	if (way_bill_shortcut_handler) {
		document.removeEventListener("keydown", way_bill_shortcut_handler, true);
	}

	way_bill_shortcut_handler = function (e) {
		if (e.key !== "F9" || e.repeat || e.shiftKey || e.altKey) return;

		// Only act when this waybill form is the one on screen
		if (!window.cur_frm || window.cur_frm !== frm) return;
		if (!frm.page || !frm.page.wrapper.is(":visible")) return;

		e.preventDefault();
		e.stopPropagation();

		const with_confirmation = e.ctrlKey || e.metaKey;
		trigger_way_bill_status_shortcut(frm, !with_confirmation);
	};

	// capture = true so it runs before the browser or other handlers
	document.addEventListener("keydown", way_bill_shortcut_handler, true);
}

function prompt_pod_before_delivered(frm, next_status) {
	const dialog = new frappe.ui.Dialog({
		title: __("Proof of Delivery (POD)"),
		fields: [
			{
				fieldname: "pod_note",
				fieldtype: "HTML",
				options: `<p class="text-muted">${__(
					"Was the POD received? You can upload the file now or later."
				)}</p>`,
			},
			{
				fieldname: "pod_attachment",
				label: __("Proof of Delivery (POD)"),
				fieldtype: "Attach",
				default: frm.doc.pod_attachment || "",
			},
		],
		primary_action_label: __("POD Received"),
		primary_action(values) {
			dialog.hide();
			advance_or_prompt_trip_money(frm, next_status, {
				pod_received: 1,
				pod_attachment: (values.pod_attachment || "").trim(),
			});
		},
	});

	dialog.set_secondary_action_label(__("POD Not Received"));
	dialog.set_secondary_action(() => {
		const pod_attachment = (dialog.get_value("pod_attachment") || "").trim();
		dialog.hide();
		advance_or_prompt_trip_money(frm, next_status, {
			pod_received: 0,
			pod_attachment,
		});
	});
	dialog.show();
}

function show_missing_pod_issue(frm) {
	if (frm.is_new() || !frm.dashboard) {
		return;
	}

	frm.dashboard.clear_headline();
	const status = (frm.doc.status || "").trim();
	if (status !== "Delivered" || cint(frm.doc.pod_received)) {
		return;
	}

	frm.dashboard.add_indicator(__("POD not received"), "red");
	const skipped_by = (frm.doc.pod_skipped_by || "").trim();
	const skipped_on = frm.doc.pod_skipped_on
		? frappe.datetime.str_to_user(frm.doc.pod_skipped_on)
		: "";
	let detail = "";
	if (skipped_by) {
		detail = skipped_on
			? __("Marked by {0} on {1}", [frappe.utils.escape_html(skipped_by), skipped_on])
			: __("Marked by {0}", [frappe.utils.escape_html(skipped_by)]);
	}
	frm.dashboard.set_headline(
		`<div style="margin-top:4px;"><strong>${__("POD not received")}</strong>${
			detail ? `<div class="text-muted" style="margin-top:4px;">${detail}</div>` : ""
		}</div>`,
		"red"
	);
}

function handle_status_expense_prompts(frm, next_status) {
	if (is_monthly_chargeable_waybill(frm) || cint(frm.doc.outsource_transport)) {
		advance_way_bill_status(frm, next_status);
		return;
	}
	if (next_status === "Leave") {
		if (flt(frm.doc.total_diesel_cost) <= 0) {
			advance_or_prompt_trip_money(frm, next_status);
			return;
		}
		prompt_diesel_before_leave(frm, next_status);
		return;
	}
	if (next_status === "Arrive" || next_status === "Delivered") {
		advance_or_prompt_trip_money(frm, next_status);
		return;
	}
	advance_way_bill_status(frm, next_status);
}

function get_frm_trip_money_on(frm) {
	return (frm._fleeto_trip_money_on || "Arrive").trim() || "Arrive";
}

function can_add_trip_extra_deduction(frm) {
	return frm._fleeto_can_add_extra_deduction !== false;
}

function can_add_diesel_extra_deduction(frm) {
	return frm._fleeto_can_add_diesel_extra_deduction !== false;
}

function diesel_extra_deduction_blocked_message(frm) {
	if ((frm.doc.status || "").trim() === "Delivered") {
		return __(
			"You are not allowed to add, change, or remove diesel Extra or Deduction after Delivered. Only users listed under Diesel Extra / Deduction After Delivered Users on the Project may do that."
		);
	}
	return __("You are not allowed to add, change, or remove Extra or Deduction on this project.");
}

function apply_expense_perm_settings(frm, settings) {
	settings = settings || {};
	frm._fleeto_trip_money_on = settings.trip_money_on || frm._fleeto_trip_money_on || "Arrive";
	if (settings.can_add_extra_deduction !== undefined) {
		frm._fleeto_can_add_extra_deduction = settings.can_add_extra_deduction !== false;
	}
	if (settings.can_add_diesel_extra_deduction !== undefined) {
		frm._fleeto_can_add_diesel_extra_deduction =
			settings.can_add_diesel_extra_deduction !== false;
	}
	if (settings.posts_to_petroapp !== undefined) {
		frm._fleeto_posts_to_petroapp = cint(settings.posts_to_petroapp);
	}
	apply_extra_deduction_adjustment_permissions(frm);
}

function load_project_expense_perm_settings(frm) {
	const project = (frm.doc.project || "").trim();
	if (!project) {
		frm._fleeto_trip_money_on = "Arrive";
		frm._fleeto_can_add_extra_deduction = true;
		frm._fleeto_can_add_diesel_extra_deduction = true;
		frm._fleeto_posts_to_petroapp = 0;
		apply_extra_deduction_adjustment_permissions(frm);
		return;
	}
	frappe.call({
		method: "fleeto.api.trip_expense.get_project_expense_perm_settings",
		args: { project, way_bill_name: frm.doc.name },
		callback(r) {
			apply_expense_perm_settings(frm, r.message || {});
			setup_diesel_adjustment_buttons(frm);
		},
	});
}

function get_project_posts_to_petroapp(frm, callback) {
	if (typeof frm._fleeto_posts_to_petroapp === "number") {
		callback(frm._fleeto_posts_to_petroapp);
		return;
	}
	const project = (frm.doc.project || "").trim();
	if (!project) {
		frm._fleeto_posts_to_petroapp = 0;
		callback(0);
		return;
	}
	frappe.call({
		method: "fleeto.api.trip_expense.get_project_expense_perm_settings",
		args: { project, way_bill_name: frm.doc.name },
		callback(r) {
			apply_expense_perm_settings(frm, r.message || {});
			callback(frm._fleeto_posts_to_petroapp);
		},
	});
}

function apply_grid_extra_deduction_permissions(frm, fieldname, allowed) {
	const grid = frm.fields_dict[fieldname]?.grid;
	if (!grid?.wrapper) return;
	grid.cannot_add_rows = !allowed;
	grid.cannot_delete_rows = !allowed;
	grid.wrapper.find(".grid-add-row, .grid-add-multiple-rows").toggle(allowed);
	grid.wrapper.find(".grid-remove-rows, .grid-delete-row").toggle(allowed);
	(grid.grid_rows || []).forEach((grid_row) => {
		if (!grid_row?.wrapper) return;
		grid_row.wrapper.find(".grid-delete-row, .btn-open-row .grid-delete-row").toggle(allowed);
		if (!allowed) {
			grid_row.wrapper.find(".grid-row-check input").prop("disabled", true);
		}
	});
}

function apply_extra_deduction_adjustment_permissions(frm) {
	apply_grid_extra_deduction_permissions(
		frm,
		"diesel_adjustments",
		can_add_diesel_extra_deduction(frm)
	);
	apply_grid_extra_deduction_permissions(
		frm,
		"trip_money_adjustments",
		can_add_trip_extra_deduction(frm)
	);
	lock_posted_diesel_adjustments(frm);
}

function apply_trip_money_adjustment_permissions(frm) {
	apply_extra_deduction_adjustment_permissions(frm);
}

function advance_or_prompt_trip_money(frm, next_status, options) {
	const stage = get_frm_trip_money_on(frm);
	if (
		stage === next_status &&
		flt(frm.doc.total_trip_amount) > 0 &&
		!cint(frm.doc.outsource_transport)
	) {
		prompt_trip_money_for_stage(frm, next_status, options);
		return;
	}
	advance_way_bill_status(frm, next_status, options);
}

function maybe_prompt_trip_money_for_stage(frm, next_status, stage) {
	const run = () => {
		if (cint(frm.doc.outsource_transport)) return;
		if (get_frm_trip_money_on(frm) !== stage) return;
		if (flt(frm.doc.total_trip_amount) <= 0) return;
		prompt_trip_money_for_stage(frm, next_status, null, stage);
	};
	if (frm._fleeto_trip_money_on) {
		run();
		return;
	}
	frappe.call({
		method: "fleeto.api.trip_expense.get_project_expense_perm_settings",
		args: { project: frm.doc.project, way_bill_name: frm.doc.name },
		callback(r) {
			apply_expense_perm_settings(frm, r.message || {});
			run();
		},
	});
}

function format_way_bill_currency(frm, amount) {
	return frappe.format(flt(amount), {
		fieldtype: "Currency",
		options: frm.doc.currency || frappe.defaults.get_default("currency"),
	});
}

function clear_diesel_adjustment_actions(frm) {
	const field = frm.fields_dict.diesel_adjustments;
	if (!field?.$wrapper) return;
	field.$wrapper.find(".fleeto-diesel-actions").remove();
}

function show_diesel_adjustment_action(frm, { label, hint, on_click, petroapp, save_first }) {
	const field = frm.fields_dict.diesel_adjustments;
	if (!field?.$wrapper) return;

	clear_diesel_adjustment_actions(frm);

	const $bar = $(
		`<div class="fleeto-diesel-actions is-visible" aria-live="polite">
			<div class="fleeto-diesel-actions-copy">
				<div class="fleeto-diesel-actions-hint"></div>
			</div>
			<button type="button" class="btn fleeto-diesel-actions-btn"></button>
		</div>`
	);
	$bar.toggleClass("is-petroapp", !!petroapp && !save_first);
	$bar.toggleClass("is-save-first", !!save_first);
	$bar.find(".fleeto-diesel-actions-hint").text(hint || "");
	const $btn = $bar.find(".fleeto-diesel-actions-btn");
	if (save_first) {
		$btn.remove();
	} else {
		$btn.text(label).toggleClass("is-petroapp", !!petroapp).on("click", on_click);
	}

	const $grid = field.$wrapper.find(".form-grid-container").first();
	if ($grid.length) {
		$bar.insertBefore($grid);
	} else {
		const $fallback = field.$wrapper.find(".form-grid").first();
		if ($fallback.length) {
			$bar.insertBefore($fallback);
		} else {
			field.$wrapper.append($bar);
		}
	}
}

function setup_diesel_adjustment_buttons(frm) {
	if (frm._fleeto_diesel_actions_setup) {
		clearTimeout(frm._fleeto_diesel_actions_setup);
	}
	frm._fleeto_diesel_actions_setup = setTimeout(() => {
		_setup_diesel_adjustment_buttons(frm);
	}, 50);
}

function _setup_diesel_adjustment_buttons(frm) {
	const grid = frm.fields_dict.diesel_adjustments?.grid;
	const adjsLabel = __("Post Adjustments");
	const petroappLabel = __("Post Adjustments to PetroApp");
	const legacyLabels = [
		__("Post Diesel Adjustments"),
		__("Post Adjs"),
		__("Post Adj to PetroApp"),
		__("Post Adjs to PetroApp"),
		adjsLabel,
		petroappLabel,
	];
	frm.remove_custom_button(adjsLabel);
	frm.remove_custom_button(petroappLabel);
	legacyLabels.forEach((label) => {
		frm.remove_custom_button(label);
		if (grid) remove_diesel_grid_button(grid, label);
	});
	clear_diesel_adjustment_actions(frm);
	if (frm.is_new() || frm.doc.docstatus !== 1) return;

	const drafts = diesel_adjustment_drafts(frm);
	if (drafts.length && frm.is_dirty()) {
		show_diesel_adjustment_action(frm, {
			label: "",
			hint: __("Save the waybill first, then post the pending adjustments."),
			save_first: true,
		});
		return;
	}

	const can_post_petroapp = () =>
		(frm.doc.status || "").trim() !== "Delivered" || can_add_diesel_extra_deduction(frm);
	const add_petroapp_btn = (will_create_trip) => {
		if (!can_post_petroapp()) {
			return;
		}
		show_diesel_adjustment_action(frm, {
			label: petroappLabel,
			hint: will_create_trip
				? __("Create the PetroApp trip if missing, then post pending diesel.")
				: __("Send pending diesel to PetroApp."),
			petroapp: true,
			on_click: () => prompt_post_adjustments_to_petroapp(frm),
		});
	};
	const add_adjs_btn = () => {
		show_diesel_adjustment_action(frm, {
			label: adjsLabel,
			hint: __("Create journals for pending extras and deductions."),
			petroapp: false,
			on_click: () => prompt_post_diesel_adjustments(frm),
		});
	};

	const setup_for_project = (posts_to_petroapp) => {
		if (drafts.length) {
			if (posts_to_petroapp) {
				const will_create_trip = drafts.some((row) => is_deferred_route_diesel_row(row));
				add_petroapp_btn(will_create_trip);
			} else {
				add_adjs_btn();
			}
			return;
		}
		if (!posts_to_petroapp || frm.is_dirty()) return;
		const waybill_name = frm.doc.name;
		frappe.call({
			method: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_diesel_adjustment_petroapp_pending",
			args: { waybill_name },
			callback(r) {
				if (!frm.doc || frm.doc.name !== waybill_name || frm.doc.docstatus !== 1) return;
				if (frm.is_dirty()) return;
				if (diesel_adjustment_drafts(frm).length) return;
				if (!cint(r.message?.count)) return;
				add_petroapp_btn(cint(r.message?.will_create_trip));
			},
		});
	};

	if (!frm.doc.project) {
		if (drafts.length) add_adjs_btn();
		return;
	}
	get_project_posts_to_petroapp(frm, (posts_to_petroapp) => {
		setup_for_project(cint(posts_to_petroapp));
	});
}

function remove_diesel_grid_button(grid, label) {
	const button = grid.custom_buttons?.[label];
	if (!button) return;
	button.remove();
	delete grid.custom_buttons[label];
}

function diesel_adjustment_drafts(frm) {
	return (frm.doc.diesel_adjustments || []).filter(
		(row) => (row.status || "Draft") !== "Posted" && flt(row.amount) > 0 && row.adjustment_type
	);
}

function set_petroapp_diesel_headline(frm, message, indicator) {
	if (!frm.dashboard) return;
	if (!message) {
		if (frm.dashboard.clear_headline) {
			frm.dashboard.clear_headline();
		} else if (frm.dashboard.set_headline_alert) {
			frm.dashboard.set_headline_alert("");
		}
		return;
	}
	frm.dashboard.set_headline(message, indicator || "blue");
}

function update_petroapp_diesel_headline(frm) {
	const status = (frm.doc.petroapp_sync_status || "").trim();
	if (status === "Failed") {
		const detail = (frm.doc.petroapp_response_message || "").trim();
		set_petroapp_diesel_headline(
			frm,
			detail ? __("PetroApp failed: {0}", [detail]) : __("PetroApp failed"),
			"red"
		);
		return;
	}
	if (status !== "Diesel posted to PetroApp") {
		set_petroapp_diesel_headline(frm, "");
		return;
	}

	const drafts = diesel_adjustment_drafts(frm).length;
	if (drafts > 0) {
		set_petroapp_diesel_headline(
			frm,
			drafts === 1
				? __("Diesel posted to PetroApp - 1 adjustment not posted yet")
				: __("Diesel posted to PetroApp - {0} adjustments not posted yet", [drafts]),
			"orange"
		);
		return;
	}

	if (frm.is_new() || !frm.doc.name) {
		set_petroapp_diesel_headline(frm, __("Diesel posted to PetroApp"), "green");
		return;
	}

	const waybill_name = frm.doc.name;
	const token = (frm._fleeto_petroapp_headline_token =
		(frm._fleeto_petroapp_headline_token || 0) + 1);
	frappe.call({
		method: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_diesel_adjustment_petroapp_pending",
		args: { waybill_name },
		callback(r) {
			if (!frm.doc || frm.doc.name !== waybill_name) return;
			if (frm._fleeto_petroapp_headline_token !== token) return;
			if (diesel_adjustment_drafts(frm).length) {
				update_petroapp_diesel_headline(frm);
				return;
			}
			const pending = cint(r.message?.count);
			if (pending > 0) {
				set_petroapp_diesel_headline(
					frm,
					pending === 1
						? __("Diesel posted to PetroApp - 1 adjustment still pending on PetroApp")
						: __(
								"Diesel posted to PetroApp - {0} adjustments still pending on PetroApp",
								[pending]
						  ),
					"orange"
				);
				return;
			}
			set_petroapp_diesel_headline(frm, __("Diesel posted to PetroApp"), "green");
		},
		error() {
			if (!frm.doc || frm.doc.name !== waybill_name) return;
			if (frm._fleeto_petroapp_headline_token !== token) return;
			set_petroapp_diesel_headline(frm, __("Diesel posted to PetroApp"), "green");
		},
	});
}

function post_diesel_adjustment_rows(frm, to_petroapp) {
	const run = () => {
		frappe.call({
			method: "fleeto.fleeto.doctype.project_waybill.project_waybill.post_waybill_diesel_adjustments",
			args: { waybill_name: frm.doc.name, to_petroapp: to_petroapp ? 1 : 0 },
			freeze: true,
			freeze_message: to_petroapp
				? __("Sending diesel adjustments to PetroApp...")
				: __("Posting diesel adjustments..."),
			callback(r) {
				frm.reload_doc();
				if (r.exc) {
					return;
				}
				frappe.show_alert({
					message: r.message?.message || __("Diesel adjustments posted."),
					indicator: "green",
				});
			},
		});
	};

	if (frm.is_dirty()) {
		frm.save().then(run);
		return;
	}
	run();
}

function prompt_post_diesel_adjustments(frm) {
	const drafts = diesel_adjustment_drafts(frm);
	if (!drafts.length) {
		frappe.msgprint(__("Add an extra or deduction row before posting."));
		return;
	}
	const totals = diesel_adjustment_totals(frm);
	const currency = frm.doc.currency || "SAR";
	const open_confirm = () => {
		frappe.confirm(
			__(
				"Post {0} diesel adjustment(s)?<br>Extra: <b>{1}</b><br>Deduction: <b>{2}</b><br><br>{3}",
				[
					drafts.length,
					format_currency(flt(totals.extra), currency),
					format_currency(flt(totals.deduction), currency),
					__("Confirm create journals for these adjustments?"),
				]
			),
			() => post_diesel_adjustment_rows(frm, 0)
		);
	};
	if (frm.is_dirty()) {
		frm.save().then(open_confirm);
		return;
	}
	open_confirm();
}

function prompt_post_adjustments_to_petroapp(frm) {
	if (
		(frm.doc.status || "").trim() === "Delivered" &&
		!can_add_diesel_extra_deduction(frm)
	) {
		frappe.msgprint({
			title: __("Not Allowed"),
			message: diesel_extra_deduction_blocked_message(frm),
			indicator: "red",
		});
		return;
	}
	const open_dialog = () => {
		frappe.call({
			method: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_diesel_adjustment_petroapp_preview",
			args: { waybill_name: frm.doc.name },
			freeze: true,
			freeze_message: __("Fetching current consumption from PetroApp..."),
			callback(r) {
				if (r.exc || !r.message) {
					frappe.msgprint({
						title: __("PetroApp Preview Failed"),
						message: __(
							"Could not load PetroApp diesel preview. Fix the error and try Post Adjustments to PetroApp again."
						),
						indicator: "red",
					});
					return;
				}
				const preview = r.message;
				if (!cint(preview.count)) {
					frappe.msgprint(__("No diesel adjustment is waiting for PetroApp."));
					return;
				}
				const currency = frm.doc.currency || "SAR";
				const money = (amount) =>
					amount == null ? __("-") : format_currency(amount, currency);
				const will_create_trip = cint(preview.will_create_trip);
				let trip_lines = "";
				if (will_create_trip) {
					const current_trip = preview.existing_trip_number
						? `<br>${__("Current trip")}: <b>${frappe.utils.escape_html(
								preview.existing_trip_number
						  )}</b>`
						: "";
					trip_lines =
						current_trip +
						`<br>${__("Current consumption")}: <b>${money(preview.consumed)}</b>` +
						`<br>${__("Route diesel")}: <b>${money(preview.route_diesel)}</b>` +
						`<br>${__("New trip max")}: <b>${money(preview.new_max)}</b>` +
						`<br><b>${__("PetroApp trip will be created.")}</b>`;
				} else if (preview.exists) {
					trip_lines = `<br>${__("Max")}: <b>${money(preview.max)}</b><br>${__(
						"Consumed"
					)}: <b>${money(preview.consumed)}</b><br>${__("Remaining")}: <b>${money(
						preview.remaining
					)}</b><br>${__("New max")}: <b>${money(preview.new_max)}</b>`;
				}
				frappe.confirm(
					__(
						"Vehicle <b>{0}</b> ({1})<br>Trip: <b>{2}</b>{3}<br>Extra: <b>{4}</b><br>Deduction: <b>{5}</b><br><br>{6}",
						[
							frappe.utils.escape_html(preview.vehicle || frm.doc.vehicle || ""),
							frappe.utils.escape_html(preview.plate || ""),
							frappe.utils.escape_html(preview.waybill || frm.doc.name),
							trip_lines,
							money(preview.extra),
							money(preview.deduction),
							will_create_trip
								? __(
										"Confirm create PetroApp trip and post diesel? Journals are created only after PetroApp accepts."
								  )
								: __(
										"Confirm send to PetroApp? Journals are created only after PetroApp accepts."
								  ),
						]
					),
					() => post_diesel_adjustment_rows(frm, 1)
				);
			},
		});
	};
	if (frm.is_dirty()) {
		frm.save().then(open_dialog);
		return;
	}
	open_dialog();
}

function is_deferred_route_diesel_row(row) {
	const type = String((row && row.adjustment_type) || "").trim();
	if (type === "Route Diesel" || type === "Diesel Trip Amount") {
		return true;
	}
	return String((row && row.remarks) || "")
		.trim()
		.startsWith("Route diesel deferred from Leave");
}

function diesel_adjustment_totals(frm) {
	let extra = 0;
	let deduction = 0;
	let unposted = 0;
	(frm.doc.diesel_adjustments || []).forEach((row) => {
		const amount = flt(row.amount);
		if (amount <= 0) {
			return;
		}
		const deferred = is_deferred_route_diesel_row(row);
		if (!deferred) {
			if ((row.adjustment_type || "") === "Deduction") {
				deduction += amount;
			} else if ((row.adjustment_type || "") === "Extra") {
				extra += amount;
			}
		}
		if ((row.status || "Draft") !== "Posted") {
			unposted += 1;
		}
	});
	const original = flt(frm.doc.total_diesel_cost);
	return {
		original: flt(original, 2),
		extra: flt(extra, 2),
		deduction: flt(deduction, 2),
		final: flt(original + extra - deduction, 2),
		unposted,
	};
}

function assert_diesel_deduction_not_below_zero(frm, row) {
	if (frm._fleeto_fixing_diesel_deduction) {
		return true;
	}
	const type = ((row && row.adjustment_type) || "").trim();
	if (type !== "Deduction") {
		return true;
	}
	const totals = diesel_adjustment_totals(frm);
	if (flt(totals.final) >= -0.00001) {
		return true;
	}
	const max_total = flt(totals.original + totals.extra, 2);
	const max_for_row = Math.max(
		flt(totals.original + totals.extra - totals.deduction + flt(row.amount), 2),
		0
	);
	const currency = frm.doc.currency || frappe.defaults.get_default("currency");
	const max_label = format_currency(max_total, currency);
	frappe.show_alert(
		{
			message: __(
				"Diesel Deduction cannot make Diesel Final less than zero. Maximum total deduction is {0}.",
				[max_label]
			),
			indicator: "red",
		},
		8
	);
	frm._fleeto_fixing_diesel_deduction = true;
	frappe.model
		.set_value(row.doctype, row.name, "amount", max_for_row)
		.then(() => {
			frm._fleeto_fixing_diesel_deduction = false;
			render_diesel_adjustment_summary(frm);
		})
		.catch(() => {
			frm._fleeto_fixing_diesel_deduction = false;
		});
	return false;
}

function render_diesel_adjustment_summary(frm) {
	refresh_diesel_balance_fields(frm);
	(frm.doc.diesel_adjustments || []).forEach((row) => {
		if (!row) return;
		const cut = diesel_journal_cut_amount(row.amount);
		if (flt(row.journal_amount) !== cut) {
			frappe.model.set_value(row.doctype, row.name, "journal_amount", cut);
		}
	});
}

function style_diesel_adjustment_grid(frm) {
	const field = frm.fields_dict.diesel_adjustments;
	const grid = field?.grid;
	if (!grid) return;

	field.$wrapper.addClass("fleeto-diesel-adjustments");
	if (grid.wrapper) {
		$(grid.wrapper).addClass("fleeto-diesel-adjustments-grid");
	}

	update_diesel_adjustment_type_options(frm);
	if (!grid._fleeto_diesel_formatters) {
		grid._fleeto_diesel_formatters = true;
		grid.update_docfield_property("status", "formatter", (value) => {
			const status = (value || "Draft").trim() || "Draft";
			const cls = status === "Posted" ? "is-posted" : "is-draft";
			return `<span class="fleeto-status-pill ${cls}">${frappe.utils.escape_html(
				__(status)
			)}</span>`;
		});
		grid.update_docfield_property("adjustment_type", "formatter", (value) => {
			const type = (value || "").trim();
			if (!type) return "";
			let cls = "is-extra";
			if (type === "Deduction") cls = "is-deduction";
			else if (type === "Route Diesel" || type === "Diesel Trip Amount") cls = "is-route";
			return `<span class="fleeto-type-pill ${cls}">${frappe.utils.escape_html(
				__(type)
			)}</span>`;
		});
	}

	(grid.grid_rows || []).forEach((row) => {
		if (row?.refresh) row.refresh();
	});
}

function count_route_diesel_rows(frm, exclude_name) {
	return (frm.doc.diesel_adjustments || []).filter((row) => {
		if (!row || (exclude_name && row.name === exclude_name)) {
			return false;
		}
		return is_deferred_route_diesel_row(row);
	}).length;
}

function update_diesel_adjustment_type_options(frm) {
	const grid = frm.fields_dict.diesel_adjustments?.grid;
	if (!grid?.update_docfield_property) {
		return;
	}
	grid.update_docfield_property("adjustment_type", "options", "Extra\nDeduction\nRoute Diesel");
}

function is_locked_diesel_adjustment_row(frm, row) {
	if (!row) {
		return false;
	}
	if ((row.status || "") === "Posted") {
		return true;
	}
	const snap = (frm._diesel_adjustment_snapshot || {})[row.name];
	return !!(snap && is_deferred_route_diesel_row(snap));
}

function is_locked_trip_money_adjustment_row(frm, row) {
	if (!row) {
		return false;
	}
	if ((row.status || "") === "Posted") {
		return true;
	}
	const snap = (frm._trip_money_adjustment_snapshot || {})[row.name];
	return !!(snap && is_deferred_trip_money_row(snap));
}

frappe.ui.form.on("Waybill Diesel Adjustment", {
	form_render(frm, cdt, cdn) {
		hide_diesel_journal_amount(frm);
		lock_posted_diesel_adjustments(frm);
	},
	amount(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (is_locked_diesel_adjustment_row(frm, row)) {
			revert_posted_adjustment_field(frm, "diesel_adjustments", row, "amount");
			return;
		}
		const type = ((row && row.adjustment_type) || "").trim();
		if ((type === "Extra" || type === "Deduction") && !can_add_diesel_extra_deduction(frm)) {
			revert_posted_adjustment_field(frm, "diesel_adjustments", row, "amount");
			frappe.msgprint({
				title: __("Not Allowed"),
				message: diesel_extra_deduction_blocked_message(frm),
				indicator: "red",
			});
			return;
		}
		if (!assert_diesel_deduction_not_below_zero(frm, row)) {
			return;
		}
		if (row) {
			frappe.model.set_value(
				cdt,
				cdn,
				"journal_amount",
				diesel_journal_cut_amount(row.amount)
			);
		}
		render_diesel_adjustment_summary(frm);
		update_petroapp_diesel_headline(frm);
		setup_diesel_adjustment_buttons(frm);
	},
	adjustment_type(frm, cdt, cdn) {
		const row = locals[cdt] && locals[cdt][cdn];
		if (is_locked_diesel_adjustment_row(frm, row)) {
			revert_posted_adjustment_field(frm, "diesel_adjustments", row, "adjustment_type");
			return;
		}
		const type = ((row && row.adjustment_type) || "").trim();
		if ((type === "Extra" || type === "Deduction") && !can_add_diesel_extra_deduction(frm)) {
			revert_posted_adjustment_field(frm, "diesel_adjustments", row, "adjustment_type");
			frappe.msgprint({
				title: __("Not Allowed"),
				message: diesel_extra_deduction_blocked_message(frm),
				indicator: "red",
			});
			return;
		}
		if (!assert_diesel_deduction_not_below_zero(frm, row)) {
			return;
		}
		if (type === "Route Diesel") {
			if (count_route_diesel_rows(frm, row.name) > 0) {
				frappe.model.set_value(cdt, cdn, "adjustment_type", "Extra");
				frappe.show_alert({
					message: __("Only one Route Diesel row is allowed."),
					indicator: "orange",
				});
			} else {
				if (flt(row.amount) <= 0 && flt(frm.doc.total_diesel_cost) > 0) {
					frappe.model.set_value(cdt, cdn, "amount", flt(frm.doc.total_diesel_cost));
				}
				if (!(row.remarks || "").trim()) {
					frappe.model.set_value(
						cdt,
						cdn,
						"remarks",
						__("Route diesel deferred from Leave")
					);
				}
			}
		}
		update_diesel_adjustment_type_options(frm);
		render_diesel_adjustment_summary(frm);
		update_petroapp_diesel_headline(frm);
		setup_diesel_adjustment_buttons(frm);
		lock_posted_diesel_adjustments(frm);
	},
	remarks(frm, cdt, cdn) {
		const row = locals[cdt] && locals[cdt][cdn];
		if (is_locked_diesel_adjustment_row(frm, row)) {
			revert_posted_adjustment_field(frm, "diesel_adjustments", row, "remarks");
		}
	},
});

function hide_diesel_journal_amount(frm) {
	const grid = frm.fields_dict.diesel_adjustments?.grid;
	if (!grid) {
		return;
	}
	if (grid.update_docfield_property) {
		grid.update_docfield_property("journal_amount", "hidden", 1);
		grid.update_docfield_property("journal_amount", "in_list_view", 0);
	}
	(grid.grid_rows || []).forEach((row) => {
		if (row?.toggle_display) {
			row.toggle_display("journal_amount", false);
		}
	});
}

function lock_posted_diesel_adjustments(frm) {
	const grid = frm.fields_dict.diesel_adjustments?.grid;
	if (!grid) {
		return;
	}
	const editable_fields = [
		"adjustment_type",
		"amount",
		"remarks",
		"added_by",
		"posted_by",
		"status",
		"journal_entry",
		"trip_expense",
	];
	(grid.grid_rows || []).forEach((row) => {
		if (!row?.doc || !row.toggle_editable) {
			return;
		}
		const posted = (row.doc.status || "") === "Posted";
		const deferred = is_deferred_route_diesel_row(row.doc);
		if (!posted && !deferred) {
			return;
		}
		editable_fields.forEach((fieldname) => {
			row.toggle_editable(fieldname, false);
		});
	});
}

function build_diesel_adjustment_snapshot(frm) {
	frm._diesel_adjustment_snapshot = {};
	(frm.doc.diesel_adjustments || []).forEach((row) => {
		if (!row.name) return;
		frm._diesel_adjustment_snapshot[row.name] = {
			trip_expense: (row.trip_expense || "").trim(),
			amount: flt(row.amount),
			adjustment_type: row.adjustment_type || "",
			remarks: row.remarks || "",
			status: row.status || "Draft",
		};
	});
}

function extra_deduction_rows_were_removed_from(snapshot, rows) {
	const current = {};
	(rows || []).forEach((row) => {
		if (row.name) current[row.name] = true;
	});
	for (const row_name of Object.keys(snapshot || {})) {
		if (current[row_name]) continue;
		const type = ((snapshot[row_name] || {}).adjustment_type || "").trim();
		if (type === "Extra" || type === "Deduction") {
			return true;
		}
	}
	return false;
}

function diesel_extra_deduction_rows_were_removed(frm) {
	return extra_deduction_rows_were_removed_from(
		frm._diesel_adjustment_snapshot || {},
		frm.doc.diesel_adjustments || []
	);
}

function trip_money_extra_deduction_rows_were_removed(frm) {
	return extra_deduction_rows_were_removed_from(
		frm._trip_money_adjustment_snapshot || {},
		frm.doc.trip_money_adjustments || []
	);
}

function extra_deduction_rows_were_removed(frm) {
	return (
		diesel_extra_deduction_rows_were_removed(frm) ||
		trip_money_extra_deduction_rows_were_removed(frm)
	);
}

function get_removed_diesel_adjustment_expenses(frm) {
	const snapshot = frm._diesel_adjustment_snapshot || {};
	const current = {};
	(frm.doc.diesel_adjustments || []).forEach((row) => {
		if (row.name) current[row.name] = true;
	});
	const removed = [];
	Object.keys(snapshot).forEach((row_name) => {
		if (current[row_name]) return;
		const snap = snapshot[row_name];
		if (!(snap.trip_expense || "").trim()) return;
		removed.push(snap);
	});
	return removed;
}

function confirm_removed_diesel_adjustments(frm, removed, resolve, reject) {
	const names = removed.map((row) => row.trip_expense).filter(Boolean);
	if (!names.length) {
		resolve();
		return;
	}

	let pending = names.length;
	const previews = [];
	const done = () => {
		pending -= 1;
		if (pending > 0) return;
		const undo_rows = previews.filter((p) => p && p.needs_undo);
		if (!undo_rows.length) {
			frappe.confirm(
				__("Save will cancel {0} linked diesel trip expense(s). Continue?", [
					names.length,
				]),
				() => {
					frm._fleeto_diesel_adj_remove_confirmed = true;
					resolve();
				},
				() => reject(__("Save cancelled."))
			);
			return;
		}
		const currency = frm.doc.currency || frappe.defaults.get_default("currency") || "SAR";
		const money = (amount) => format_currency(flt(amount), currency);
		const lines = undo_rows.map((p) => {
			const kind = p.is_adjustment ? __("Extra / deduction") : __("Route diesel");
			return `${kind} <b>${frappe.utils.escape_html(p.trip_expense)}</b>: ${money(
				p.amount
			)} → PetroApp ${money(p.reverse_amount)}`;
		});
		frappe.confirm(
			__("Saving will cancel these diesel expenses and undo PetroApp:<br>{0}<br><br>{1}", [
				lines.join("<br>"),
				__(
					"Confirm? PetroApp is updated first for Paid rows; if undo fails, cancel is blocked."
				),
			]),
			() => {
				frm._fleeto_diesel_adj_remove_confirmed = true;
				resolve();
			},
			() => reject(__("Save cancelled."))
		);
	};

	names.forEach((trip_expense_name) => {
		frappe.call({
			method: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_diesel_expense_petroapp_cancel_preview",
			args: { trip_expense_name },
			callback(r) {
				previews.push(r.message || {});
				done();
			},
			error() {
				previews.push({});
				done();
			},
		});
	});
}

function is_deferred_trip_money_row(row) {
	const type = String((row && row.adjustment_type) || "").trim();
	if (type === "Route Trip" || type === "Trip Amount") {
		return true;
	}
	return String((row && row.remarks) || "")
		.trim()
		.startsWith("Trip money deferred from");
}

function trip_money_adjustment_totals(frm) {
	let extra = 0;
	let deduction = 0;
	let unposted = 0;
	(frm.doc.trip_money_adjustments || []).forEach((row) => {
		const amount = flt(row.amount);
		if (amount <= 0) {
			return;
		}
		if (!is_deferred_trip_money_row(row)) {
			if ((row.adjustment_type || "") === "Deduction") {
				deduction += amount;
			} else if ((row.adjustment_type || "") === "Extra") {
				extra += amount;
			}
		}
		if ((row.status || "Draft") !== "Posted") {
			unposted += 1;
		}
	});
	const original = flt(frm.doc.total_trip_amount);
	return {
		original,
		extra: flt(extra, 2),
		deduction: flt(deduction, 2),
		final: flt(original + extra - deduction, 2),
		unposted,
	};
}

function refresh_trip_money_balance_fields(frm) {
	const totals = trip_money_adjustment_totals(frm);
	const apply = (fieldname, value) => {
		if (!frm.fields_dict[fieldname]) return;
		if (flt(frm.doc[fieldname]) === flt(value)) return;
		frm.doc[fieldname] = value;
		frm.refresh_field(fieldname);
	};
	apply("trip_money_original", totals.original);
	apply("trip_money_extra", totals.extra);
	apply("trip_money_deduction", totals.deduction);
	apply("trip_money_final", totals.final);
}

function render_trip_money_adjustment_summary(frm) {
	refresh_trip_money_balance_fields(frm);
}

function trip_money_adjustment_drafts(frm) {
	return (frm.doc.trip_money_adjustments || []).filter(
		(row) => flt(row.amount) > 0 && (row.status || "Draft") !== "Posted"
	);
}

function clear_trip_money_adjustment_actions(frm) {
	const field = frm.fields_dict.trip_money_adjustments;
	if (!field?.$wrapper) return;
	field.$wrapper.find(".fleeto-diesel-actions").remove();
}

function show_trip_money_adjustment_action(frm, { label, hint, on_click, save_first }) {
	const field = frm.fields_dict.trip_money_adjustments;
	if (!field?.$wrapper) return;
	clear_trip_money_adjustment_actions(frm);
	const $bar = $(`
		<div class="fleeto-diesel-actions is-visible">
			<div class="fleeto-diesel-actions-copy">
				<div class="fleeto-diesel-actions-hint"></div>
			</div>
			<button type="button" class="btn btn-primary btn-sm fleeto-diesel-actions-btn"></button>
		</div>
	`);
	$bar.toggleClass("is-save-first", !!save_first);
	$bar.find(".fleeto-diesel-actions-hint").text(hint || "");
	const $btn = $bar.find(".fleeto-diesel-actions-btn");
	if (save_first) {
		$btn.remove();
	} else {
		$btn.text(label).on("click", on_click);
	}
	const $grid = field.$wrapper.find(".form-grid-container").first();
	if ($grid.length) {
		$bar.insertBefore($grid);
	} else {
		const $fallback = field.$wrapper.find(".form-grid").first();
		if ($fallback.length) {
			$bar.insertBefore($fallback);
		} else {
			field.$wrapper.append($bar);
		}
	}
}

function setup_trip_money_adjustment_buttons(frm) {
	if (frm._fleeto_trip_money_actions_setup) {
		clearTimeout(frm._fleeto_trip_money_actions_setup);
	}
	frm._fleeto_trip_money_actions_setup = setTimeout(() => {
		_setup_trip_money_adjustment_buttons(frm);
	}, 50);
}

function _setup_trip_money_adjustment_buttons(frm) {
	const label = __("Post Trip Money Adjustments");
	frm.remove_custom_button(label);
	clear_trip_money_adjustment_actions(frm);
	if (frm.is_new() || frm.doc.docstatus !== 1) return;
	const drafts = trip_money_adjustment_drafts(frm);
	if (!drafts.length) return;
	if (frm.is_dirty()) {
		show_trip_money_adjustment_action(frm, {
			label: "",
			hint: __("Save the waybill first, then post the pending trip money adjustments."),
			save_first: true,
		});
		return;
	}
	show_trip_money_adjustment_action(frm, {
		label,
		hint: __("Create expense claims for pending extras and deductions."),
		on_click: () => post_trip_money_adjustment_rows(frm),
	});
}

function post_trip_money_adjustment_rows(frm) {
	const run = () => {
		frappe.call({
			method: "fleeto.fleeto.doctype.project_waybill.project_waybill.post_waybill_trip_money_adjustments",
			args: { waybill_name: frm.doc.name },
			freeze: true,
			freeze_message: __("Posting trip money adjustments..."),
			callback(r) {
				if (r.exc) return;
				frappe.show_alert({
					message: r.message?.message || __("Trip money adjustments posted."),
					indicator: "green",
				});
				frm.reload_doc();
			},
		});
	};
	if (frm.is_dirty()) {
		frm.save().then(run);
		return;
	}
	run();
}

function count_route_trip_rows(frm, exclude_name) {
	return (frm.doc.trip_money_adjustments || []).filter((row) => {
		if (!row || (exclude_name && row.name === exclude_name)) {
			return false;
		}
		return is_deferred_trip_money_row(row);
	}).length;
}

function update_trip_money_adjustment_type_options(frm) {
	const grid = frm.fields_dict.trip_money_adjustments?.grid;
	if (!grid?.update_docfield_property) {
		return;
	}
	grid.update_docfield_property("adjustment_type", "options", "Extra\nDeduction\nRoute Trip");
}

function style_trip_money_adjustment_grid(frm) {
	const field = frm.fields_dict.trip_money_adjustments;
	const grid = field?.grid;
	if (!grid) return;
	field.$wrapper.addClass("fleeto-diesel-adjustments");
	update_trip_money_adjustment_type_options(frm);
	apply_trip_money_adjustment_permissions(frm);
	if (!grid._fleeto_trip_money_formatters) {
		grid._fleeto_trip_money_formatters = true;
		grid.update_docfield_property("status", "formatter", (value) => {
			const status = (value || "Draft").trim() || "Draft";
			const cls = status === "Posted" ? "is-posted" : "is-draft";
			return `<span class="fleeto-status-pill ${cls}">${frappe.utils.escape_html(
				__(status)
			)}</span>`;
		});
		grid.update_docfield_property("adjustment_type", "formatter", (value) => {
			const type = (value || "").trim();
			if (!type) return "";
			let cls = "is-extra";
			if (type === "Deduction") cls = "is-deduction";
			else if (type === "Route Trip" || type === "Trip Amount") cls = "is-route";
			return `<span class="fleeto-type-pill ${cls}">${frappe.utils.escape_html(
				__(type)
			)}</span>`;
		});
	}
	(grid.grid_rows || []).forEach((row) => {
		if (row?.refresh) row.refresh();
	});
}

function lock_posted_trip_money_adjustments(frm) {
	const grid = frm.fields_dict.trip_money_adjustments?.grid;
	if (!grid) return;
	const editable_fields = [
		"adjustment_type",
		"amount",
		"remarks",
		"added_by",
		"posted_by",
		"status",
		"expense_claim",
	];
	(grid.grid_rows || []).forEach((row) => {
		if (!row?.doc || !row.toggle_editable) {
			return;
		}
		const posted = (row.doc.status || "") === "Posted";
		const deferred = is_deferred_trip_money_row(row.doc);
		if (!posted && !deferred) {
			return;
		}
		editable_fields.forEach((fieldname) => {
			row.toggle_editable(fieldname, false);
		});
	});
}

function build_trip_money_adjustment_snapshot(frm) {
	frm._trip_money_adjustment_snapshot = {};
	(frm.doc.trip_money_adjustments || []).forEach((row) => {
		if (!row.name) return;
		frm._trip_money_adjustment_snapshot[row.name] = {
			expense_claim: (row.expense_claim || "").trim(),
			amount: flt(row.amount),
			adjustment_type: row.adjustment_type || "",
			remarks: row.remarks || "",
			status: row.status || "Draft",
		};
	});
}

function get_removed_trip_money_adjustment_claims(frm) {
	const snapshot = frm._trip_money_adjustment_snapshot || {};
	const current = {};
	(frm.doc.trip_money_adjustments || []).forEach((row) => {
		if (row.name) current[row.name] = true;
	});
	const removed = [];
	Object.keys(snapshot).forEach((row_name) => {
		if (current[row_name]) return;
		const snap = snapshot[row_name];
		if (!(snap.expense_claim || "").trim()) return;
		removed.push(snap);
	});
	return removed;
}

function confirm_removed_trip_money_adjustments(frm, removed, resolve, reject) {
	const names = removed.map((row) => row.expense_claim).filter(Boolean);
	if (!names.length) {
		resolve();
		return;
	}
	frappe.confirm(
		__("Save will cancel {0} linked expense claim(s). Continue?", [names.length]),
		() => {
			frm._fleeto_trip_money_adj_remove_confirmed = true;
			resolve();
		},
		() => reject(__("Save cancelled."))
	);
}

frappe.ui.form.on("Waybill Trip Money Adjustment", {
	form_render(frm) {
		lock_posted_trip_money_adjustments(frm);
	},
	amount(frm, cdt, cdn) {
		const row = locals[cdt] && locals[cdt][cdn];
		if (is_locked_trip_money_adjustment_row(frm, row)) {
			revert_posted_adjustment_field(frm, "trip_money_adjustments", row, "amount");
			return;
		}
		render_trip_money_adjustment_summary(frm);
		setup_trip_money_adjustment_buttons(frm);
	},
	adjustment_type(frm, cdt, cdn) {
		const row = locals[cdt] && locals[cdt][cdn];
		if (is_locked_trip_money_adjustment_row(frm, row)) {
			revert_posted_adjustment_field(frm, "trip_money_adjustments", row, "adjustment_type");
			return;
		}
		const type = ((row && row.adjustment_type) || "").trim();
		if (type === "Route Trip") {
			if (count_route_trip_rows(frm, row.name) > 0) {
				frappe.model.set_value(cdt, cdn, "adjustment_type", "Extra");
				frappe.show_alert({
					message: __("Only one Route Trip row is allowed."),
					indicator: "orange",
				});
			} else {
				if (flt(row.amount) <= 0 && flt(frm.doc.total_trip_amount) > 0) {
					frappe.model.set_value(cdt, cdn, "amount", flt(frm.doc.total_trip_amount));
				}
				if (!(row.remarks || "").trim()) {
					const stage = get_frm_trip_money_on(frm);
					frappe.model.set_value(
						cdt,
						cdn,
						"remarks",
						__("Trip money deferred from {0}", [stage])
					);
				}
			}
		}
		update_trip_money_adjustment_type_options(frm);
		render_trip_money_adjustment_summary(frm);
		setup_trip_money_adjustment_buttons(frm);
		lock_posted_trip_money_adjustments(frm);
	},
	remarks(frm, cdt, cdn) {
		const row = locals[cdt] && locals[cdt][cdn];
		if (is_locked_trip_money_adjustment_row(frm, row)) {
			revert_posted_adjustment_field(frm, "trip_money_adjustments", row, "remarks");
		}
	},
});

function revert_posted_adjustment_field(frm, tablefield, row, fieldname) {
	const snap_key =
		tablefield === "diesel_adjustments"
			? "_diesel_adjustment_snapshot"
			: "_trip_money_adjustment_snapshot";
	const snap = (frm[snap_key] || {})[row.name];
	const locked_message = __(
		"Route Diesel, Route Trip, and posted adjustments cannot be edited."
	);
	if (!snap || snap[fieldname] === undefined) {
		frappe.show_alert({
			message: locked_message,
			indicator: "orange",
		});
		lock_posted_diesel_adjustments(frm);
		lock_posted_trip_money_adjustments(frm);
		return;
	}
	const same =
		fieldname === "amount"
			? flt(row[fieldname]) === flt(snap[fieldname])
			: (row[fieldname] || "") === (snap[fieldname] || "");
	if (same) {
		return;
	}
	frappe.model.set_value(row.doctype, row.name, fieldname, snap[fieldname]);
	frappe.show_alert({
		message: locked_message,
		indicator: "orange",
	});
	lock_posted_diesel_adjustments(frm);
	lock_posted_trip_money_adjustments(frm);
}

function prompt_diesel_before_leave(frm, next_status) {
	if (!frm.doc.project) {
		prompt_create_diesel_then_leave(frm, next_status);
		return;
	}
	get_project_posts_to_petroapp(frm, (posts_to_petroapp) => {
		if (cint(posts_to_petroapp)) {
			confirm_leave_diesel_post(frm, next_status);
			return;
		}
		prompt_create_diesel_then_leave(frm, next_status);
	});
}

function prompt_create_diesel_then_leave(frm, next_status) {
	frappe.call({
		method: "fleeto.api.driver_payment.get_diesel_payment_status",
		args: { way_bill_name: frm.doc.name },
		callback(r) {
			const status = r.message || {};
			if (status.trip_expense_posted) {
				advance_or_prompt_trip_money(frm, next_status);
				return;
			}

			const diesel_amount = flt(frm.doc.total_diesel_cost);
			if (diesel_amount <= 0) {
				advance_or_prompt_trip_money(frm, next_status);
				return;
			}
			frappe.confirm(
				__(
					"Create Diesel Trip Expense for {0}? It will be added to Adjustments. Choose No to leave now and post route diesel later from Adjustments.",
					[format_way_bill_currency(frm, diesel_amount)]
				),
				() => {
					fleeto.trip_expense_cap.check_and_confirm(
						{
							way_bill_name: frm.doc.name,
							amount: diesel_amount,
							expense_type: "Diesel",
						},
						() =>
							create_diesel_draft_then_advance(frm, next_status, {
								amount: diesel_amount,
								remarks: __("Diesel expense on leave"),
							}),
					);
				},
				() => advance_or_prompt_trip_money(frm, next_status, { defer_route_diesel: 1 })
			);
		},
	});
}

function create_diesel_draft_then_advance(frm, next_status, payload) {
	frappe.call({
		method: "fleeto.api.trip_expense.create_diesel_draft_from_way_bill",
		args: {
			way_bill_name: frm.doc.name,
			amount: payload.amount,
			remarks: payload.remarks,
		},
		freeze: true,
		callback(res) {
			const trip_expense = (res.message && res.message.name) || "";
			if (trip_expense) {
				frappe.show_alert({
					message:
						res.message.message ||
						__("Diesel trip expense {0} created as draft.", [trip_expense]),
					indicator: "green",
				});
			}
			frappe.call({
				method: "fleeto.fleeto.doctype.project_waybill.project_waybill.queue_deferred_route_diesel",
				args: {
					waybill_name: frm.doc.name,
					trip_expense_name: trip_expense || null,
				},
				freeze: true,
				callback() {
					advance_or_prompt_trip_money(frm, next_status);
				},
			});
		},
	});
}

function confirm_leave_diesel_post(frm, next_status) {
	if (next_status !== "Leave") {
		advance_or_prompt_trip_money(frm, next_status);
		return;
	}
	if (frm.doc.petroapp_sync_status === "Diesel posted to PetroApp") {
		advance_or_prompt_trip_money(frm, next_status);
		return;
	}
	if (!frm.doc.project || !frm.doc.vehicle || flt(frm.doc.total_diesel_cost) <= 0) {
		advance_or_prompt_trip_money(frm, next_status);
		return;
	}

	get_project_posts_to_petroapp(frm, (posts_to_petroapp) => {
		if (!cint(posts_to_petroapp)) {
			prompt_create_diesel_then_leave(frm, next_status);
			return;
		}

		frappe.call({
			method: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_petroapp_diesel_allocation_preview",
			args: { waybill_name: frm.doc.name },
			freeze: true,
			freeze_message: __("Fetching current consumption from PetroApp..."),
			callback(preview_r) {
				if (preview_r.exc || !preview_r.message) {
					frappe.msgprint({
						title: __("PetroApp Preview Failed"),
						message: __(
							"Could not load PetroApp diesel preview for Leave. Choose Yes to leave and post route diesel later from Adjustments, or fix PetroApp and try again."
						),
						indicator: "orange",
					});
					frappe.confirm(
						__(
							"PetroApp preview failed. Leave now and post route diesel later from Adjustments?"
						),
						() =>
							advance_or_prompt_trip_money(frm, next_status, {
								defer_route_diesel: 1,
							})
					);
					return;
				}
				const preview = preview_r.message;
				const currency = frm.doc.currency || "SAR";
				const trip_txt = preview.existing_trip_number
					? `<br>${__("Current trip")}: <b>${frappe.utils.escape_html(
							preview.existing_trip_number
					  )}</b>`
					: "";
				const extra = flt(preview.extra);
				const deduction = flt(preview.deduction);
				const adj_lines = [];
				if (extra > 0) {
					adj_lines.push(`${__("Extra")}: <b>${format_currency(extra, currency)}</b>`);
				}
				if (deduction > 0) {
					adj_lines.push(
						`${__("Deduction")}: <b>${format_currency(deduction, currency)}</b>`
					);
				}
				const adj_txt = adj_lines.length ? `<br>${adj_lines.join("<br>")}` : "";
				frappe.confirm(
					__(
						"Vehicle <b>{0}</b> ({1}){2}<br>Current consumption: <b>{3}</b><br>Waybill diesel: <b>{4}</b>{5}<br>New trip max: <b>{6}</b><br><br>{7}",
						[
							frappe.utils.escape_html(preview.vehicle || frm.doc.vehicle),
							frappe.utils.escape_html(preview.plate || ""),
							trip_txt,
							format_currency(preview.current_consumption, currency),
							format_currency(preview.diesel_amount, currency),
							adj_txt,
							format_currency(preview.total_amount, currency),
							__(
								"Post to PetroApp now, or choose No to leave and post route diesel later from Adjustments."
							),
						]
					),
					() => advance_or_prompt_trip_money(frm, next_status),
					() => advance_or_prompt_trip_money(frm, next_status, { defer_route_diesel: 1 })
				);
			},
		});
	});
}

function prompt_trip_money_for_stage(frm, next_status, options, stage) {
	const advance_opts = options || {};
	const stage_label = stage || next_status || get_frm_trip_money_on(frm);
	frappe.call({
		method: "fleeto.api.trip_expense.get_trip_money_expense_status",
		args: { way_bill_name: frm.doc.name },
		callback(r) {
			const status = r.message || {};
			if (status.trip_expense_posted) {
				if (next_status) {
					advance_way_bill_status(frm, next_status, advance_opts);
				}
				return;
			}

			const suggested_amount = flt(status.suggested_amount || frm.doc.total_trip_amount);
			if (suggested_amount <= 0) {
				if (next_status) {
					advance_way_bill_status(frm, next_status, advance_opts);
				}
				return;
			}
			const dialog = new frappe.ui.Dialog({
				title: __("Create Trip Money"),
				fields: [
					{
						fieldname: "amount",
						label: __("Amount"),
						fieldtype: "Currency",
						reqd: 1,
						default: suggested_amount,
						description: __("Suggested trip amount: {0}", [
							format_way_bill_currency(frm, suggested_amount),
						]),
					},
					{
						fieldname: "remarks",
						label: __("Remarks"),
						fieldtype: "Small Text",
					},
				],
				primary_action_label: next_status
					? __("Create & Continue")
					: __("Create Trip Money"),
				primary_action(values) {
					const amount = flt(values.amount);
					if (amount <= 0) {
						frappe.msgprint(__("Amount must be greater than zero."));
						return;
					}

					fleeto.trip_expense_cap.check_and_confirm(
						{
							way_bill_name: frm.doc.name,
							amount,
							expense_type: "Trip Money",
						},
						() => {
							dialog.hide();
							if (next_status) {
								create_trip_expense_then_advance(frm, next_status, {
									amount,
									expense_type: "Trip Money",
									remarks: values.remarks,
								});
							} else {
								create_trip_expense_from_way_bill(frm, {
									amount,
									expense_type: "Trip Money",
									remarks: values.remarks,
								});
							}
						}
					);
				},
			});
			const defer_trip_money_later = () => {
				dialog.hide();
				queue_trip_money_adjustment_row(
					frm,
					{
						amount: suggested_amount,
						remarks: null,
					},
					null,
					() => {
						if (next_status) {
							advance_way_bill_status(frm, next_status, advance_opts);
						} else {
							frm.reload_doc();
						}
					}
				);
			};
			dialog.set_secondary_action_label(next_status ? __("Post later") : __("Later"));
			dialog.set_secondary_action(defer_trip_money_later);
			dialog.show();
		},
	});
}

function queue_trip_money_adjustment_row(frm, payload, claim_name, on_done) {
	frappe.call({
		method: "fleeto.fleeto.doctype.project_waybill.project_waybill.queue_deferred_trip_money",
		args: {
			waybill_name: frm.doc.name,
			expense_claim_name: claim_name || null,
			amount: payload.amount,
			remarks: payload.remarks || null,
		},
		freeze: true,
		callback(res) {
			if (res.message?.message) {
				frappe.show_alert({
					message: res.message.message,
					indicator: claim_name ? "green" : "orange",
				});
			}
			on_done && on_done(res.message || {});
		},
	});
}

function create_trip_expense_then_advance(frm, next_status, payload) {
	frappe.call({
		method: "fleeto.api.trip_expense.create_trip_expense_from_way_bill",
		args: {
			way_bill_name: frm.doc.name,
			amount: payload.amount,
			expense_type: payload.expense_type,
			remarks: payload.remarks,
		},
		freeze: true,
		callback(res) {
			const claim_name = res.message?.name || "";
			if (claim_name) {
				frappe.show_alert({
					message: res.message.message || __("Trip Expense {0} created.", [claim_name]),
					indicator: "green",
				});
			}
			queue_trip_money_adjustment_row(frm, payload, claim_name, () => {
				advance_way_bill_status(frm, next_status);
			});
		},
	});
}

function advance_way_bill_status(frm, next_status, options) {
	const opts = options || {};
	const args = {
		way_bill_name: frm.doc.name,
		new_status: next_status,
	};
	if ((opts.pod_attachment || "").trim()) {
		args.pod_attachment = opts.pod_attachment;
	}
	if (opts.pod_received === 0 || opts.pod_received === 1) {
		args.pod_received = opts.pod_received;
	}
	if (cint(opts.defer_route_diesel)) {
		args.defer_route_diesel = 1;
	}
	if (cint(opts.defer_trip_money)) {
		args.defer_trip_money = 1;
	}

	frappe.call({
		method: "fleeto.api.project_waybill.advance_way_bill_status",
		args,
		freeze: true,
		callback(r) {
			frappe.show_alert({
				message: __("Status updated to {0}", [next_status]),
				indicator: "green",
			});
			frm.reload_doc();
		},
	});
}

function create_trip_expense_from_way_bill(frm, payload) {
	frappe.call({
		method: "fleeto.api.trip_expense.create_trip_expense_from_way_bill",
		args: {
			way_bill_name: frm.doc.name,
			amount: payload.amount,
			expense_type: payload.expense_type,
			remarks: payload.remarks,
		},
		freeze: true,
		callback(res) {
			const tripExpenseName = res.message?.name;
			if (!tripExpenseName) return;
			frappe.show_alert({
				message: res.message.message || __("Trip Expense posted: {0}", [tripExpenseName]),
				indicator: "green",
			});
			queue_trip_money_adjustment_row(frm, payload, tripExpenseName, () => {
				render_trip_expenses_html(frm);
				frm.reload_doc();
			});
		},
	});
}

function apply_project_customer(frm, after_sync) {
	frm._fleeto_syncing_scope = true;
	frappe.db
		.get_value("Project", frm.doc.project, ["customer", "company"])
		.then((r) => {
			const details = (r && r.message) || {};
			return frappe.run_serially([
				() => frm.set_value("customer", details.customer || frm.doc.customer || ""),
				() =>
					details.company && details.company !== frm.doc.company
						? frm.set_value("company", details.company)
						: Promise.resolve(),
			]);
		})
		.then(() => {
			frm._fleeto_syncing_scope = false;
			set_fleet_queries(frm);
			after_sync && after_sync();
		});
}

function sync_customer_from_assignment(frm, after_sync) {
	if (frm._fleeto_syncing_scope) {
		after_sync && after_sync();
		return;
	}

	if (!frm.doc.project) {
		frm._fleeto_syncing_scope = true;
		frappe.run_serially([() => frm.set_value("customer", "")]).then(() => {
			clear_fleet_if_scope_incomplete(frm);
			frm._fleeto_syncing_scope = false;
			set_fleet_queries(frm);
			after_sync && after_sync();
		});
		return;
	}

	if (cint(frm.doc.outsource_transport)) {
		apply_project_customer(frm, after_sync);
		return;
	}

	frappe.call({
		method: "fleeto.api.truck_driver_assign.get_way_bill_scope_from_project",
		args: {
			project: frm.doc.project,
			company: frm.doc.company || "",
		},
		callback(r) {
			const details = r.message || {};
			frm._fleeto_syncing_scope = true;

			frappe
				.run_serially([
					() => frm.set_value("customer", details.customer || ""),
					() =>
						details.company && details.company !== frm.doc.company
							? frm.set_value("company", details.company)
							: Promise.resolve(),
				])
				.then(() => {
					if (!details.customer) {
						clear_fleet_if_scope_incomplete(frm);
						frappe.msgprint({
							title: __("No Active Assignment"),
							message: __(
								"No active Fleet Truck Driver Assignment was found for project {0}.",
								[frm.doc.project],
							),
							indicator: "orange",
						});
					}
					frm._fleeto_syncing_scope = false;
					set_fleet_queries(frm);
					after_sync && after_sync();
				});
		},
	});
}

function sync_project_from_assignment(frm, after_sync) {
	if (frm._fleeto_syncing_scope) {
		after_sync && after_sync();
		return;
	}

	if (!frm.doc.customer) {
		frm._fleeto_syncing_scope = true;
		frappe.run_serially([() => frm.set_value("project", "")]).then(() => {
			clear_fleet_if_scope_incomplete(frm);
			frm._fleeto_syncing_scope = false;
			set_fleet_queries(frm);
			after_sync && after_sync();
		});
		return;
	}

	if (frm.doc.project || cint(frm.doc.outsource_transport)) {
		after_sync && after_sync();
		return;
	}

	frappe.call({
		method: "fleeto.api.truck_driver_assign.get_way_bill_scope_from_customer",
		args: {
			customer: frm.doc.customer,
			company: frm.doc.company || "",
		},
		callback(r) {
			const details = r.message || {};
			frm._fleeto_syncing_scope = true;

			frappe
				.run_serially([
					() =>
						details.company && details.company !== frm.doc.company
							? frm.set_value("company", details.company)
							: Promise.resolve(),
				])
				.then(() => {
					if (!details.project) {
						clear_fleet_if_scope_incomplete(frm);
						frappe.msgprint({
							title: __("No Active Assignment"),
							message: __(
								"No active Fleet Truck Driver Assignment was found for customer {0}.",
								[frm.doc.customer],
							),
							indicator: "orange",
						});
					}
					frm._fleeto_syncing_scope = false;
					set_fleet_queries(frm);
					after_sync && after_sync();
				});
		},
	});
}

function clear_fleet_if_scope_incomplete(frm) {
	if (frm.doc.project && frm.doc.customer) return;
	frm._fleeto_syncing_fleet = true;
	frm.set_value("driver", "");
	frm.set_value("vehicle", "");
	frm._fleeto_syncing_fleet = false;
}

function clear_invalid_project_routes(frm) {
	if (frm.doc.docstatus === 1 || !frm.doc.project) return;

	const project = frm.doc.project;
	const invalid_rows = (frm.doc.route_details || []).filter((row) => row.route_master);
	if (!invalid_rows.length) return;

	frappe.call({
		method: "fleeto.api.project_route.get_project_routes",
		args: { project },
		callback(r) {
			const allowed = new Set((r.message || []).map((row) => row.name));
			let changed = false;

			(frm.doc.route_details || []).forEach((row) => {
				if (row.route_master && !allowed.has(row.route_master)) {
					row.route_master = "";
					row.km = 0;
					row.fuel_average = 0;
					row.diesel_liters = 0;
					row.diesel_price = 0;
					row.diesel_amount = 0;
					row.trip_amount = 0;
					changed = true;
				}
			});

			if (changed) {
				frm.refresh_field("route_details");
				calculate_trip_totals_silent(frm, true);
			}
		},
	});
}

function set_fleet_queries(frm) {
	// For child-table links Frappe passes (parentDoc, cdt, cdn): read the ROW from locals
	frm.set_query("route_master", "route_details", (doc, cdt, cdn) => {
		const row = (cdt && cdn && locals[cdt] && locals[cdt][cdn]) || {};
		const booking_routes = frm._booking_routes || [];
		const is_damage = is_damage_activity(row.activity);

		// Booking linked -> only routes from Sales Order > custom_route_details,
		// EXCEPT Damage activities, which use the Project's route list
		if (frm.doc.booking_number && booking_routes.length && !is_damage) {
			const names = [...new Set(booking_routes.map((r) => r.project_route).filter(Boolean))];
			return { filters: { name: ["in", names] } };
		}

		const { allow_all_routes } = check_master_flags(frm);

		if (allow_all_routes) {
			return {};
		}

		if (!frm.doc.project && !frm.doc.customer) {
			return {
				filters: {
					name: ["in", []],
				},
			};
		}

		return {
			query: "fleeto.api.project_route.waybill_route_query",
			filters: {
				project: frm.doc.project || "",
				customer: frm.doc.project ? "" : frm.doc.customer || "",
				// operation_type: frm.doc.operation_type || "",
			},
		};
	});

	// 2. Vehicle Query
	frm.set_query("vehicle", () => {
		if (cint(frm.doc.outsource_transport)) {
			return {
				query: "fleeto.api.truck_driver_assign.vehicle_query_for_way_bill",
				filters: {
					outsource_transport: 1,
				},
			};
		}

		if (is_monthly_chargeable_waybill(frm)) {
			return {
				query: "fleeto.api.truck_driver_assign.vehicle_query_for_way_bill",
				filters: {
					project: frm.doc.project || "",
					current_vehicle: frm.doc.vehicle || "",
					monthly_chargeable: 1,
				},
			};
		}

		const { allow_all_driver_vehicle } = check_master_flags(frm);

		// If allow-all is enabled, filter strictly by status availability
		if (allow_all_driver_vehicle) {
			return {
				filters: {
					custom_allocation_status: ["in", ["Available", ""]],
				},
			};
		}

		return {
			query: "fleeto.api.truck_driver_assign.vehicle_query_for_way_bill",
			filters: {
				project: frm.doc.project || "",
				customer: frm.doc.project ? "" : frm.doc.customer || "",
				company: frm.doc.company || "",
				current_vehicle: frm.doc.vehicle || "",
			},
		};
	});

	// 3. Driver Query
	frm.set_query("driver", () => {
		if (cint(frm.doc.outsource_transport)) {
			return {
				filters: {
					custom_driver_type: "Hired Employee",
				},
			};
		}

		const { allow_all_driver_vehicle } = check_master_flags(frm);

		// If allow-all is enabled, filter strictly by status availability
		if (allow_all_driver_vehicle) {
			return {
				filters: {
					custom_allocation_status: ["in", ["Available", ""]],
				},
			};
		}

		return {
			query: "fleeto.api.truck_driver_assign.driver_query_for_way_bill",
			filters: {
				project: frm.doc.project || "",
				customer: frm.doc.project ? "" : frm.doc.customer || "",
				company: frm.doc.company || "",
				current_driver: frm.doc.driver || "",
			},
		};
	});

	// 4. Operation Template Query
	frm.set_query("operation_template", () => {
		if (!frm.doc.project) {
			return { filters: { name: ["in", []] } };
		}
		return {
			query: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_project_operation_templates",
			filters: { project: frm.doc.project },
		};
	});

	// 5. Transporter Query
	if (cint(frm.doc.outsource_transport)) {
		frm.set_query("transporter", () => ({
			filters: {
				is_transporter: 1,
			},
		}));
	} else {
		frm.set_query("transporter", () => ({
			filters: {
				is_transporter: 1,
				supplier_group: "Subcontractors & Transport",
			},
		}));
	}
}

// Helper: Checks master flags prioritizing Project over Customer
function check_master_flags(frm) {
	let allow_all_routes = false;
	let allow_all_driver_vehicle = false;

	if (frm.doc.project) {
		frappe.call({
			method: "frappe.client.get_value",
			args: {
				doctype: "Project",
				filters: { name: frm.doc.project },
				fieldname: ["custom_allow_all_routes", "custom_allow_all_driver_and_vehicle"],
			},
			async: false,
			callback: function (r) {
				if (r.message) {
					allow_all_routes = Boolean(r.message.custom_allow_all_routes);
					allow_all_driver_vehicle = Boolean(
						r.message.custom_allow_all_driver_and_vehicle
					);
				}
			},
		});
	} else if (frm.doc.customer) {
		frappe.call({
			method: "frappe.client.get_value",
			args: {
				doctype: "Customer",
				filters: { name: frm.doc.customer },
				fieldname: ["custom_allow_all_routes", "custom_allow_all_driver_and_vehicle"],
			},
			async: false,
			callback: function (r) {
				if (r.message) {
					allow_all_routes = Boolean(r.message.custom_allow_all_routes);
					allow_all_driver_vehicle = Boolean(
						r.message.custom_allow_all_driver_and_vehicle
					);
				}
			},
		});
	}

	return { allow_all_routes, allow_all_driver_vehicle };
}

function apply_fleet_sync_result(frm, data, source_field) {
	if (data.belongs_to_scope === false) {
		frm._fleeto_syncing_fleet = true;
		if (source_field === "driver" || data.rejected_driver) {
			frm.set_value("driver", "");
		}
		if (source_field === "vehicle" || data.rejected_vehicle) {
			frm.set_value("vehicle", "");
		}
		frm._fleeto_syncing_fleet = false;
		set_fleet_queries(frm);
		frappe.msgprint({
			title: __("Not Assigned"),
			message:
				data.scope_message ||
				__("The selected driver or vehicle is not assigned to this project and customer."),
			indicator: "orange",
		});
		return;
	}

	const { allow_all_driver_vehicle } = check_master_flags(frm);

	frm._fleeto_syncing_fleet = true;

	if (source_field === "vehicle") {
		// Populate if driver is returned (either scoped assignment or general active assignment)
		if (data.driver) {
			frm.set_value("driver", data.driver);
		} else if (!allow_all_driver_vehicle) {
			frm.set_value("driver", "");
		}
	} else if (source_field === "driver") {
		// Populate if vehicle is returned
		if (data.vehicle) {
			frm.set_value("vehicle", data.vehicle);
		} else if (!allow_all_driver_vehicle) {
			frm.set_value("vehicle", "");
		}
	}

	// After submit the assignment link must follow the new vehicle / driver
	if (frm.doc.docstatus === 1 && !cint(frm.doc.outsource_transport)) {
		frm.set_value("truck_driver_assign", data.truck_driver_assign || "");
	}

	frm._fleeto_syncing_fleet = false;

	set_fleet_queries(frm);
	show_dispatch_availability_warning(data, frm);
}

function set_vehicle_from_driver(frm) {
	if (frm._fleeto_syncing_fleet) return;

	if (!frm.doc.driver) {
		set_fleet_queries(frm);
		return;
	}
	if (cint(frm.doc.outsource_transport)) {
		set_fleet_queries(frm);
		return;
	}
	// Must have at least project OR customer
	if (!frm.doc.project && !frm.doc.customer) {
		set_fleet_queries(frm);
		return;
	}

	frappe.call({
		method: "fleeto.api.truck_driver_assign.get_fleet_details_for_driver",
		args: {
			driver: frm.doc.driver,
			project: frm.doc.project || "",
			customer: frm.doc.customer || "",
			company: frm.doc.company || "",
			way_bill_name: frm.is_new() ? "" : frm.doc.name,
		},
		callback(r) {
			apply_fleet_sync_result(frm, r.message || {}, "driver");
		},
	});
}

function show_dispatch_availability_warning(data, frm) {
	if (!data || data.available_for_dispatch !== false) return;
	if (frm && is_monthly_chargeable_waybill(frm)) return;

	frappe.msgprint({
		title: __("Not Available for Dispatch"),
		message: data.dispatch_message || __("Selected fleet is not available for dispatch."),
		indicator: "orange",
	});
}

function set_driver_from_vehicle(frm) {
	if (!frm.doc.vehicle) {
		set_fleet_queries(frm);
		return;
	}
	if (cint(frm.doc.outsource_transport)) {
		set_fleet_queries(frm);
		return;
	}
	// Must have either project or customer
	if (!frm.doc.project && !frm.doc.customer) {
		set_fleet_queries(frm);
		return;
	}

	frappe.call({
		method: "fleeto.api.truck_driver_assign.get_fleet_details_for_vehicle",
		args: {
			vehicle: frm.doc.vehicle,
			project: frm.doc.project || "",
			customer: frm.doc.customer || "",
			company: frm.doc.company || "",
			way_bill_name: frm.is_new() ? "" : frm.doc.name,
			outsource_transport: cint(frm.doc.outsource_transport),
		},
		callback(r) {
			apply_fleet_sync_result(frm, r.message || {}, "vehicle");
		},
	});
}

function setup_sales_order_search(frm) {
	if (frm.doc.docstatus !== 0) {
		frm.page.page_actions.find(".pwb-so-header-search-container").remove();
		return;
	}

	const html_field_name = "order_number_or_booking_number_search";
	if (frm.fields_dict[html_field_name]) {
		frm.toggle_display(html_field_name, false);
	}

	frm.page.page_actions.find(".pwb-so-header-search-container").remove();

	const header_widget = $(`
		<div class="pwb-so-header-search-container" style="display: inline-flex; align-items: center; position: relative; margin-right: 8px;">
			<input type="text"
				   id="so_pwb_header_search_input"
				   class="form-control"
				   placeholder="Search Booking / CRO / Container..."
				   autocomplete="off"
				   style="height: 28px; width: 240px; font-size: 12px; padding: 4px 8px; border-radius: 4px;">
			<ul id="so_pwb_header_suggestions" class="dropdown-menu shadow"
				style="width: 520px; max-height: 320px; overflow-y: auto; overflow-x: hidden; display: none; position: absolute; top: 100%; right: 0; left: auto; z-index: 1050; margin-top: 4px; padding: 0;">
			</ul>
				</div>
	`);

	frm.page.page_actions.prepend(header_widget);

	const $input = header_widget.find("#so_pwb_header_search_input");
	const $list = header_widget.find("#so_pwb_header_suggestions");
	let currentFocus = -1;
	let searchTimeout = null;

	function load_so_into_waybill(selected_so, selected_cro) {
		$input.val(selected_so + (selected_cro ? ` (${selected_cro})` : ""));
		$list.hide();

		frappe.call({
			method: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_pending_so_details",
			args: {
				sales_order: selected_so,
				current_waybill: frm.doc.name,
			},
			freeze: true,
			freeze_message: __("Calculating pending routes, containers & materials..."),
			callback: async function (r) {
				if (!r.message) return;
				const data = r.message;
				const so = data.so;
				const pending_routes = data.pending_routes || [];
				let pending_containers = data.pending_containers || [];
				let pending_materials = data.pending_materials || [];

				const booking_project = (so.project || frm.doc.project || "").trim();
				const pending_numbers = get_trip_waybill_container_numbers(pending_containers);
				if (booking_project && pending_numbers.length) {
					const gate = await frappe.xcall(
						"fleeto.api.monthly_chargeable.check_containers_have_open_chargeable",
						{
							project: booking_project,
							containers: pending_numbers,
						},
					);
					const missing = (gate && gate.missing) || [];
					if (gate && gate.required && missing.length) {
						const miss = {};
						missing.forEach((n) => {
							miss[String(n || "").toUpperCase()] = true;
						});
						pending_containers = pending_containers.filter(
							(c) => !miss[String(c.container_number || "").toUpperCase()],
						);
						if (!pending_containers.length) {
							frappe.msgprint({
								title: __("Chargeable Required"),
								indicator: "orange",
								message: __(
									"Create an open Chargeable Project Waybill first for: {0}. Use Create → Chargeable Waybill on the booking, then load this booking again.",
									[frappe.utils.escape_html(missing.join(", "))],
								),
							});
							return;
						}
						frappe.msgprint({
							title: __("Chargeable Required"),
							indicator: "orange",
							message: __(
								"Skipped containers without an open chargeable: {0}. Loaded {1} container(s) that already have one.",
								[
									frappe.utils.escape_html(missing.join(", ")),
									pending_containers.length,
								],
							),
						});
					}
				}

				frm._fleeto_syncing_scope = true;
				frm._fleeto_syncing_fleet = true;

				try {
					await frm.set_value({
						customer: so.customer || "",
						company: so.company || "",
						project: so.project || "",
						customer_po: so.customer_po || "",
						total_trip_km: cint(so.total_trip_km || 0),
						total_diesel_cost: flt(so.total_diesel_cost || 0),
						total_trip_amount: flt(so.total_trip_amount || 0),
						legs: flt(so.legs || 0),
						operation_type: so.custom_operation_type
							? so.custom_operation_type.toUpperCase()
							: null,
						remarks: so.custom_remarks,
						to_type: so.custom_to_type,
						shipping_line: so.custom_shipping_line,
						vessel: so.custom_vessel,
						voy: so.custom_voy,
						pol: so.custom_pol,
						plant: so.custom_plant,
						vessel_departure_date: so.custom_vessel_departure_date,
						cro_number: so.custom_cro_number,
						weight: so.custom_weight,
						material: so.custom_material,
						shipment_type: so.custom_shipment_type,
						trailer_type: so.custom_trailer_type,
						truck_qty: so.custom_truck_qty,
						delivery_number: so.custom_delivery_number,
						shipment_number: so.custom_shipment_number,
					});

					if (frm.fields_dict["booking_number"]) {
						await frm.set_value("booking_number", selected_so);
					}

					if (frm.fields_dict["containers"]) {
						frm.clear_table("containers");
						pending_containers.forEach((c) => {
							let row = frm.add_child("containers");
							row.container_number = c.container_number;
							row.container_type = c.container_type || "20DC";
							row.container_weight = cint(c.container_weight || 1000);
							row.container_seal = c.container_seal;
						});
						frm.refresh_field("containers");
						await frm.set_value("container_qty", pending_containers.length);
					}

					if (frm.fields_dict["material_details"]) {
						frm.clear_table("material_details");
						pending_materials.forEach((m) => {
							let row = frm.add_child("material_details");
							row.material = m.material || "";
							row.customer_name = m.customer_name || "";
							row.qty = flt(m.qty);
							row.pallet_qty = flt(m.pallet_qty);
							row.unique_name = m.unique_name;
							row.material_in = cint(m.material_in);
							row.material_out = cint(m.material_out);
						});
						frm.refresh_field("material_details");
					}

					frm.clear_table("route_details");
					if (pending_routes.length > 0) {
						await frm.set_value("loading_location", pending_routes[0].loading || "");
						await frm.set_value(
							"delivery_location",
							pending_routes[pending_routes.length - 1].off_loading || "",
						);

						pending_routes.forEach((r) => {
							let row = frm.add_child("route_details");
							row.route_master = r.project_route || r.route_master || "";
							row.route_name = r.route_name || "";
							row.activity = r.activity || "";
							row.loading = r.loading || "";
							row.off_loading = r.off_loading || "";
							row.route_type = r.route_type || "OneWay";
							row.required_time = flt(r.required_time);
							row.km = flt(r.km);
							row.fuel_average = flt(r.fuel_average);
							row.diesel_liters = flt(r.diesel_liters);
							row.diesel_price = flt(r.diesel_price);
							row.diesel_amount = flt(r.diesel_amount);
							row.trip_amount = flt(r.trip_amount);
							row.shipment_number = r.shipment_number || "";
						});
					} else {
						await frm.set_value("loading_location", "");
						await frm.set_value("delivery_location", "");
					}
					frm.refresh_field("route_details");

					if (so.custom_operation_template && frm.fields_dict["operations"]) {
						frm.clear_table("operations");
						let op_row = frm.add_child("operations");
						op_row.operation_template = so.custom_operation_template;
						frm.refresh_field("operations");
					}
				} finally {
					frm._fleeto_syncing_scope = false;
					frm._fleeto_syncing_fleet = false;
				}

				// Rows were added with add_child (no add events), so refresh the activity dropdown options now
				update_activity_options(frm);

				if (pending_routes.length === 0) {
					frappe.msgprint({
						title: __("All Routes Completed"),
						message: __(
							"All routes for Project Booking <b>{0}</b> have been completed.",
							[selected_so],
						),
						indicator: "orange",
					});
					return;
				}

				const outcome = await handle_route_and_container_filtering(
					frm,
					pending_routes,
					pending_containers,
					pending_materials,
				);

				if (outcome === "skipped") {
					// Dialog disabled: apply the project's inbound route mapping directly, then recalc totals
					await apply_inbound_override_to_form(frm);
					calculate_trip_totals_silent(frm, true);
					frappe.show_alert({
						message: __(
							"Loaded {0} route(s), {1} container(s), {2} material line(s)",
							[
								pending_routes.length,
								pending_containers.length,
								pending_materials.length,
							]
						),
						indicator: "green",
					});
				}
			},
		});
	}

	function renderList(records, query = "") {
		$list.empty();
		currentFocus = -1;
		query = (query || "").toLowerCase().trim();

		if (!records || !records.length) {
			$list.append(
				'<li class="p-3 text-muted text-center" style="font-size: 12px;">No matching Sales Orders found</li>'
			);
		} else {
			records.forEach((r) => {
				const containers = r.container_numbers
					? r.container_numbers.split(", ").map((s) => s.trim())
					: [];
				let cro_tag = r.custom_order_number_or_cro_number
					? ` | Booking: <strong>${frappe.utils.escape_html(
							r.custom_order_number_or_cro_number
					  )}</strong>`
					: "";
				let cro_tag_og =
					r.custom_cro_number &&
					r.custom_cro_number !== r.custom_order_number_or_cro_number
						? ` | CRO: <strong>${frappe.utils.escape_html(
								r.custom_cro_number
						  )}</strong>`
						: "";
				let cust_tag = r.customer
					? `<span class="text-muted small" style="white-space: nowrap; margin-left: 8px;">(${frappe.utils.escape_html(
							r.customer
					  )})</span>`
					: "";
				let op_type_badge = r.custom_operation_type
					? `<span class="badge" style="font-size: 10px; font-weight: 600; background-color: #ebf5fa; color: #17548d; border: 1px solid rgba(23,84,141,0.15); margin-right: 6px; padding: 2px 5px; border-radius: 3px; white-space: nowrap;">${frappe.utils.escape_html(
							r.custom_operation_type
					  )}</span>`
					: "";

				let container_tags = "";
				if (containers.length) {
					let matched =
						query.length >= 2
							? containers.filter((c) => c.toLowerCase().includes(query))
							: [];
					if (matched.length) {
						let displayed_matches =
							matched.slice(0, 5).join(", ") +
							(matched.length > 5 ? ` +${matched.length - 5} more` : "");
						container_tags = `<div class="text-muted mt-1 text-truncate" style="font-size: 11px;">Matched: <span style="color: #0070e0; font-weight: 600;">${frappe.utils.escape_html(
							displayed_matches
						)}</span></div>`;
					} else {
						let displayed_all =
							containers.slice(0, 3).join(", ") +
							(containers.length > 3 ? ` +${containers.length - 3} more` : "");
						container_tags = `<div class="text-muted mt-1 text-truncate" style="font-size: 10.5px; opacity: 0.85;">Containers: ${frappe.utils.escape_html(
							displayed_all
						)}</div>`;
					}
				}

				$list.append(`
					<li style="border-bottom: 1px solid #f0f0f0;">
						<div class="dropdown-item py-2 px-3 d-flex align-items-center justify-content-between so-search-row"
							data-so="${r.name}"
							 data-cro="${frappe.utils.escape_html(r.custom_order_number_or_cro_number || "")}"
							 style="cursor: pointer; width: 100%;">
							<div style="flex: 1 1 auto; min-width: 0; padding-right: 12px;">
								<div style="display: flex; justify-content: space-between; align-items: center; width: 100%;">
									<div class="text-truncate" style="font-size: 12px; flex: 1 1 auto; min-width: 0;">
										${op_type_badge}
										<strong>${r.name}</strong>${cro_tag}${cro_tag_og}
									</div>
								${cust_tag}
								</div>
								${container_tags}
							</div>
							<button class="btn btn-xs btn-default btn-view-so-modal flex-shrink-0"
									data-so="${r.name}"
									title="View details popup"
									style="padding: 2px 8px; font-size: 11px; white-space: nowrap;">
								<i class="fa fa-eye"></i> View
							</button>
						</div>
						</li>
					`);
			});
		}
		$list.show();
	}

	function fetchAndRender(query = "") {
		frappe.call({
			method: "fleeto.fleeto.doctype.project_waybill.project_waybill.search_sales_orders_for_waybill",
			args: { search_text: query },
			callback: function (res) {
				renderList(res.message || [], query);
			},
		});
	}

	function setActiveItem(items) {
		items.removeClass("active");
		if (currentFocus >= 0 && currentFocus < items.length) {
			let activeItem = $(items[currentFocus]);
			activeItem.addClass("active");

			let container = $list[0];
			let elem = activeItem[0];
			let offsetTop = elem.offsetTop;
			let elemHeight = elem.offsetHeight;
			let containerHeight = container.clientHeight;

			if (offsetTop < container.scrollTop) {
				container.scrollTop = offsetTop;
			} else if (offsetTop + elemHeight > container.scrollTop + containerHeight) {
				container.scrollTop = offsetTop + elemHeight - containerHeight;
			}
		}
	}

	$input
		.off("click input keydown")
		.on("click", function () {
			fetchAndRender($(this).val().trim());
		})
		.on("input", function () {
			clearTimeout(searchTimeout);
			let val = $(this).val().trim();
			if (val.length > 0) {
				searchTimeout = setTimeout(() => {
					fetchAndRender(val);
				}, 250);
			} else {
				$list.hide();
			}
		})
		.on("keydown", function (e) {
			let items = $list.find(".so-search-row");

			if ($list.is(":visible") && items.length > 0) {
				if (e.key === "ArrowDown" || e.keyCode === 40) {
					e.preventDefault();
					currentFocus++;
					if (currentFocus >= items.length) currentFocus = 0;
					setActiveItem(items);
					return;
				} else if (e.key === "ArrowUp" || e.keyCode === 38) {
					e.preventDefault();
					currentFocus--;
					if (currentFocus < 0) currentFocus = items.length - 1;
					setActiveItem(items);
					return;
				} else if (e.key === "Enter" || e.keyCode === 13) {
					if (currentFocus > -1 && items[currentFocus]) {
						e.preventDefault();
						$(items[currentFocus]).trigger("click");
						return;
					}
				}
			}

			if (e.key === "Tab" || e.keyCode === 9 || e.key === "Escape" || e.keyCode === 27) {
				$list.hide();
			}
		});

	$list.off("mouseenter", ".so-search-row").on("mouseenter", ".so-search-row", function () {
		let items = $list.find(".so-search-row");
		items.removeClass("active");
		currentFocus = items.index(this);
		$(this).addClass("active");
	});

	$list.off("click", ".btn-view-so-modal").on("click", ".btn-view-so-modal", function (e) {
		e.preventDefault();
		e.stopPropagation();
		let so_name = $(this).data("so");
		$list.hide();
		show_so_details_modal(frm, so_name, function (selected_so, selected_cro) {
			load_so_into_waybill(selected_so, selected_cro);
		});
	});

	$list.off("click", ".so-search-row").on("click", ".so-search-row", function (e) {
		e.preventDefault();
		let selected_so = $(this).data("so");
		let selected_cro = $(this).data("cro");
		load_so_into_waybill(selected_so, selected_cro);
	});

	$(document)
		.off("click.pwb_so_header_search")
		.on("click.pwb_so_header_search", function (e) {
			if (!$(e.target).closest(header_widget).length) {
				$list.hide();
			}
		});
}

function get_route_key(r) {
	return [
		String(r.route_master || r.project_route || "")
			.trim()
			.toUpperCase(),
		String(r.activity || "")
			.trim()
			.toUpperCase(),
		String(r.loading || "")
			.trim()
			.toUpperCase(),
		String(r.off_loading || "")
			.trim()
			.toUpperCase(),
	].join("::");
}

function get_container_key(c) {
	return String(c.container_number || c.container_no || "")
		.trim()
		.toUpperCase();
}

function get_material_key(m) {
	let u_name = String(m.unique_name || "").trim();
	if (u_name) return u_name;

	let mat = String(m.material || "")
		.trim()
		.toUpperCase();
	let cust = String(m.customer_name || "")
		.trim()
		.toUpperCase();
	return `${mat}::${cust}`;
}

async function get_completed_pairs_for_booking(booking_number, current_docname) {
	let completed_container_pairs = new Map();
	let completed_material_pairs = new Map();
	let material_stages = new Map();

	if (!booking_number) {
		return {
			container_pairs: completed_container_pairs,
			material_pairs: completed_material_pairs,
			material_stages: material_stages,
		};
	}

	try {
		let so_doc = await frappe.db.get_doc("Sales Order", booking_number);
		let so_materials = so_doc.custom_material_details || so_doc.material_details || [];
		so_materials.forEach((sm) => {
			let u_key = get_material_key(sm);
			material_stages.set(u_key, {
				in: cint(sm.material_in) === 1,
				out: cint(sm.material_out) === 1,
			});
		});
	} catch (e) {
		console.warn("Could not load Project Booking materials", e);
	}

	let filters = {
		booking_number: booking_number,
		docstatus: ["!=", 2],
	};
	if (current_docname && !current_docname.startsWith("new-")) {
		filters["name"] = ["!=", current_docname];
	}

	let existing_waybills = await frappe.db.get_list("Project Waybill", {
		filters: filters,
		fields: ["name"],
	});

	for (let wb of existing_waybills) {
		let doc = await frappe.db.get_doc("Project Waybill", wb.name);
		let c_list = (doc.containers || []).map((c) => get_container_key(c)).filter(Boolean);
		let m_list = (doc.material_details || [])
			.map((m) => get_material_key(m))
			.filter((m) => m !== "::" && m !== "");

		(doc.route_details || []).forEach((r) => {
			let r_key = get_route_key(r);
			if (!r_key) return;

			if (c_list.length > 0) {
				c_list.forEach((c_no) =>
					completed_container_pairs.set(`${r_key}||${c_no}`, wb.name)
				);
			} else {
				completed_container_pairs.set(`${r_key}||__NO_CONTAINER__`, wb.name);
			}

			if (m_list.length > 0) {
				m_list.forEach((m_key) =>
					completed_material_pairs.set(`${r_key}||${m_key}`, wb.name)
				);
			}
		});

		(doc.material_details || []).forEach((m) => {
			let u_key = get_material_key(m);
			let existing = material_stages.get(u_key) || { in: false, out: false };
			if (cint(m.material_in) === 1) existing.in = true;
			if (cint(m.material_out) === 1) existing.out = true;
			material_stages.set(u_key, existing);
		});
	}

	return {
		container_pairs: completed_container_pairs,
		material_pairs: completed_material_pairs,
		material_stages: material_stages,
	};
}

function get_form_grid_records(frm, table_fieldname, default_records = null) {
	let grid = frm.fields_dict[table_fieldname]?.grid;
	let base_records =
		Array.isArray(default_records) && default_records.length
			? default_records
			: frm.doc[table_fieldname] || [];

	if (!grid) {
		return JSON.parse(JSON.stringify(base_records));
	}

	let selected_names = [];
	if (typeof grid.get_selected === "function") {
		selected_names = grid.get_selected() || [];
	}

	if (!selected_names.length && typeof grid.get_selected_children === "function") {
		let children = grid.get_selected_children() || [];
		selected_names = children.map((c) => c.name).filter(Boolean);
	}

	if (!selected_names.length && grid.wrapper) {
		grid.wrapper
			.find('.grid-row-check:checked, input[data-fieldname="select_row"]:checked')
			.each(function () {
				let row_doc_name = $(this).closest(".grid-row").data("name");
				if (row_doc_name) {
					selected_names.push(String(row_doc_name));
				}
			});
	}

	if (selected_names.length > 0) {
		let selected_set = new Set(selected_names.map(String));
		let matched = base_records.filter((r) => selected_set.has(String(r.name)));
		if (matched.length > 0) {
			return JSON.parse(JSON.stringify(matched));
		}
	}

	return JSON.parse(JSON.stringify(base_records));
}

// ===== row limit helpers (Fleeto Settings) =====
async function get_waybill_row_limits() {
	try {
		const r = await frappe.call({
			method: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_row_limits",
		});
		return r.message || { container_limits: {}, route_max_rows: 0 };
	} catch (e) {
		return { container_limits: {}, route_max_rows: 0 };
	}
}

// Returns an error message string, or null if the selection is within limits
function get_row_limit_error(limits, route_count, container_types) {
	limits = limits || { container_limits: {}, route_max_rows: 0 };
	const max_routes = cint(limits.route_max_rows);

	if (max_routes > 0 && route_count > max_routes) {
		return __("You selected {0} routes, but only {1} route(s) are allowed per Waybill.", [
			route_count,
			max_routes,
		]);
	}

	if (container_types.length && limits.container_limits) {
		const applicable = {};
		container_types.forEach((t) => {
			const key = String(t || "20DC")
				.trim()
				.toUpperCase();
			if (limits.container_limits[key]) applicable[key] = limits.container_limits[key];
		});
		const keys = Object.keys(applicable);
		if (keys.length) {
			const strictest = keys.reduce((a, b) => (applicable[a] <= applicable[b] ? a : b));
			const allowed = applicable[strictest];
			if (container_types.length > allowed) {
				return __(
					"You selected {0} container(s), but only {1} allowed when container type {2} is used.",
					[container_types.length, allowed, strictest]
				);
			}
		}
	}
	return null;
}
// ===== end row limit helpers =====

let CURRENT_SELECTION_DIALOG = null;

function show_multi_selection_dialog(
	frm,
	routes,
	containers,
	materials,
	container_pairs,
	material_pairs,
	mode,
	material_stages = new Map(),
	fleet_context = {}
) {
	return new Promise((resolve) => {
		if (CURRENT_SELECTION_DIALOG && CURRENT_SELECTION_DIALOG.display) {
			resolve("already_open");
			return;
		}

		const is_material_mode = mode === "material";

		// Restrict activities to ONLY Inbound, Outbound, Direct for Material mode
		const material_activities = ["Inbound", "Outbound", "Direct"];
		const standard_container_activities = [
			"Empty Collection",
			"Empty Delivery",
			"Full Receive",
			"Full Collection",
			"Full Delivery",
			"Port Shuttling",
			"Pull Out",
			"Damage Collection",
			"Damage Delivery",
			"Damage Return",
			"Damage Repair",
			"Live Loading",
			"Backload",
		];

		const allowed_activities = is_material_mode
			? material_activities
			: standard_container_activities;

		const master_flags = { allow_all_routes: false, allow_all_driver_vehicle: false };
		if (typeof check_master_flags === "function") {
			Object.assign(master_flags, check_master_flags(frm));
		}

		function is_pair_billed(r, item) {
			if (is_material_mode) {
				let m_key = item ? get_material_key(item) : "__NO_MATERIAL__";
				return material_pairs.has(`${get_route_key(r)}||${m_key}`);
			} else {
				let c_key = item ? get_container_key(item) : "__NO_CONTAINER__";
				return container_pairs.has(`${get_route_key(r)}||${c_key}`);
			}
		}

		// Per-loading inbound route override (material mode only)
		const inbound_map = is_material_mode ? frm._inbound_map || {} : {};
		if (is_material_mode) {
			const any_in_done_pre = materials.some(
				(m) => (material_stages.get(get_material_key(m)) || {}).in
			);
			const default_act_pre = any_in_done_pre ? "Outbound" : "Inbound";

			routes.forEach((rt) => {
				rt._orig = Object.assign({}, rt); // snapshot so we can restore on activity change
				const act = (rt.activity || default_act_pre).trim().toLowerCase();
				if (act !== "inbound") return;
				const ib = get_inbound_for_route(inbound_map, rt);
				if (ib) apply_inbound_to_route_obj(rt, ib);
			});
		}

		// -------------------------------------------------------------
		// 1. ROUTES SECTION
		// -------------------------------------------------------------
		let route_rows_html = "";
		let routes_header_html = "";

		if (is_material_mode) {
			let any_in_done = false;
			materials.forEach((m) => {
				let stage = material_stages.get(get_material_key(m)) || { in: false, out: false };
				if (stage.in) any_in_done = true;
			});

			route_rows_html = routes
				.map((r, index) => {
					let route_val = frappe.utils.escape_html(
						r.route_master || r.project_route || r.route_name || ""
					);
					let default_act = any_in_done ? "Outbound" : "Inbound";
					let activity_val = (r.activity || default_act).trim();
					let loading = frappe.utils.escape_html(r.loading || "-");
					let off_loading = frappe.utils.escape_html(r.off_loading || "-");
					let row_id = r.name || String(index);

					// Only Inbound, Outbound, Direct options
					let activity_options = allowed_activities
						.map(
							(act) =>
								`<option value="${act}" ${
									act.toLowerCase() === activity_val.toLowerCase()
										? "selected"
										: ""
								}>${act}</option>`
						)
						.join("");

					return `
						<tr class="modal-route-row route-table-row" data-id="${row_id}">
							<td style="text-align: center; vertical-align: middle;">
								<input type="checkbox" class="route-select-chk" data-id="${row_id}" style="cursor: pointer; width: 16px; height: 16px;">
							</td>
							<td class="route-idx" style="text-align: center; vertical-align: middle;">${index + 1}</td>
							<td style="vertical-align: middle; width: 230px;" class="route-link-control-cell" data-id="${row_id}" data-initial-value="${route_val}"></td>
							<td style="vertical-align: middle; width: 140px;">
								<select class="form-control form-control-xs route-activity-select" data-id="${row_id}" style="height: 28px; font-size: 12px; font-weight: 500;">
									<option value="">${__("-- Select Activity --")}</option>
									${activity_options}
								</select>
							</td>
							<td style="vertical-align: middle;" class="route-path-cell">${loading} ➔ ${off_loading}</td>
							<td style="text-align: right; vertical-align: middle;" class="route-diesel-cell">${format_currency(
								flt(r.diesel_amount)
							)}</td>
							<td style="text-align: right; vertical-align: middle;" class="route-trip-cell">${format_currency(
								flt(r.trip_amount)
							)}</td>
						</tr>
					`;
				})
				.join("");

			routes_header_html = `
				<div class="d-flex justify-content-between align-items-center mb-1">
					<strong style="font-size: 13px;">${__("Routes")} (${routes.length})</strong>
					<span class="text-muted small">${__("Check the route leg to include in this Waybill")}</span>
				</div>
			`;
		} else {
			// Container Mode Route Rows
			route_rows_html = routes
				.map((r, index) => {
					let route_name = frappe.utils.escape_html(
						r.route_name || r.route_master || `Route #${index + 1}`
					);
					let loading = frappe.utils.escape_html(r.loading || "-");
					let off_loading = frappe.utils.escape_html(r.off_loading || "-");
					let activity = frappe.utils.escape_html(r.activity || "-");
					let row_id = r.name || String(index);
					let search_text =
						`${route_name} ${loading} ${off_loading} ${activity}`.toLowerCase();

					return `
						<tr class="route-table-row modal-route-row" data-id="${row_id}" data-search="${search_text}">
					<td style="text-align: center; vertical-align: middle;">
						<input type="checkbox" class="route-select-chk" data-id="${row_id}" style="cursor: pointer; width: 16px; height: 16px;">
					</td>
					<td class="route-idx" style="text-align: center; vertical-align: middle;">${index + 1}</td>
					<td style="font-weight: 500; vertical-align: middle;">${route_name}</td>
					<td style="vertical-align: middle;">${loading} ➔ ${off_loading}</td>
					<td style="vertical-align: middle;"><span class="badge badge-light border">${activity}</span></td>
							<td style="text-align: right; vertical-align: middle;">${format_currency(
								flt(r.diesel_amount)
							)}</td>
					<td style="text-align: right; vertical-align: middle;">${format_currency(flt(r.trip_amount))}</td>
				</tr>
			`;
				})
				.join("");

			routes_header_html = `
				<div class="d-flex justify-content-between align-items-center mb-1">
					<strong style="font-size: 13px;">${__("Routes")} (<span id="route_count_label">${
				routes.length
			}</span>)</strong>
					<div class="d-flex align-items-center" style="gap: 8px;">
						<input type="text" id="route_search_box" class="form-control form-control-xs" placeholder="${__(
							"Filter routes..."
						)}" style="width: 200px; height: 26px; font-size: 12px;">
						<button type="button" class="btn btn-primary btn-xs" id="btn_filter_secondary_by_selected_routes">
							<i class="fa fa-filter"></i> ${__("Remove Billed Containers for Selected Route(s)")}
						</button>
					</div>
				</div>
			`;
		}

		// -------------------------------------------------------------
		// 2. SECONDARY ITEMS (MATERIALS VS CONTAINERS)
		// -------------------------------------------------------------
		let secondary_rows_html = "";
		let secondary_header_html = "";
		let secondary_top_bar_html = "";

		if (is_material_mode) {
			secondary_rows_html = materials
				.map((m, index) => {
					let material_name = frappe.utils.escape_html(m.material || "-");
					let customer = frappe.utils.escape_html(m.customer_name || "-");
					let unique_id = frappe.utils.escape_html(m.unique_name || "");
					let row_id = m.unique_name || m.name || String(index);

					let stage = material_stages.get(get_material_key(m)) || {
						in: false,
						out: false,
					};
					let is_done_in = stage.in;
					let is_done_out = stage.out;

					let prev_v = m.previous_vehicle_info || {};
					let prev_vehicle_no = prev_v.vehicle || fleet_context.in_vehicle || "";
					let prev_driver_code = prev_v.driver || fleet_context.in_driver || "";
					let prev_driver_name =
						prev_v.driver_name ||
						fleet_context.in_driver_name ||
						prev_driver_code ||
						"";
					let prev_transporter =
						prev_v.transporter || fleet_context.in_transporter || "";
					let prev_wb_name = prev_v.waybill || "";

					let fleet_info_html = "";
					if (prev_vehicle_no) {
						fleet_info_html = `
							<div class="mt-1 p-1 bg-light border rounded" style="font-size: 11px; line-height: 1.35;">
								<div><i class="fa fa-truck text-muted mr-1"></i><strong>${prev_vehicle_no}</strong> ${
							prev_wb_name
								? `<span class="badge badge-light border text-muted">${prev_wb_name}</span>`
								: ""
						}</div>
								${
									prev_driver_name
										? `<div class="text-secondary"><i class="fa fa-user text-muted mr-1"></i>${prev_driver_name}</div>`
										: ""
								}
								<div class="mt-1 pt-1 border-top">
									<label style="cursor: pointer; margin-bottom: 0; font-size: 11px; font-weight: normal; color: var(--primary);">
										<input type="checkbox" class="chk-row-assign-fleet"
											data-vehicle="${prev_vehicle_no}"
											data-driver="${prev_driver_code}"
											data-driver-name="${prev_driver_name}"
											data-transporter="${prev_transporter}"
											style="cursor: pointer; vertical-align: middle;">
										${__("Assign this Fleet")}
									</label>
								</div>
							</div>
						`;
					} else {
						fleet_info_html = `<div class="text-muted small mt-1">- ${__(
							"No previous fleet"
						)} -</div>`;
					}

					let in_checkbox_html = is_done_in
						? `<input type="checkbox" disabled checked style="cursor: not-allowed;"><br><span class="badge badge-success" style="font-size: 8px;">Done</span>`
						: `<input type="checkbox" class="material-in-chk" data-id="${row_id}" style="cursor: pointer;">`;

					let out_checkbox_html = is_done_out
						? `<input type="checkbox" disabled checked style="cursor: not-allowed;"><br><span class="badge badge-success" style="font-size: 8px;">Done</span>`
						: `<input type="checkbox" class="material-out-chk" data-id="${row_id}" style="cursor: pointer;">`;

					let search_text =
						`${material_name} ${customer} ${unique_id} ${prev_vehicle_no} ${prev_driver_name}`.toLowerCase();

					return `
						<tr class="modal-material-row secondary-table-row" data-id="${row_id}" data-search="${search_text}">
						<td style="text-align: center; vertical-align: middle;">
								<input type="checkbox" class="material-select-chk secondary-select-chk" data-id="${row_id}" style="cursor: pointer; width: 16px; height: 16px;">
						</td>
						<td class="item-idx" style="text-align: center; vertical-align: middle;">${index + 1}</td>
							<td style="font-weight: 500; vertical-align: middle;">
								${material_name}
								${unique_id ? `<br><small class="text-muted">(${unique_id})</small>` : ""}
							</td>
							<td style="vertical-align: middle;">
								<span class="font-weight-bold text-dark">${customer}</span>
								${fleet_info_html}
							</td>
							<td style="text-align: center; vertical-align: middle;" class="in-cell">${in_checkbox_html}</td>
							<td style="text-align: center; vertical-align: middle;" class="out-cell">${out_checkbox_html}</td>
						<td style="text-align: right; vertical-align: middle;">${flt(m.qty)}</td>
						<td style="text-align: right; vertical-align: middle;">${flt(m.pallet_qty)}</td>
					</tr>
				`;
				})
				.join("");

			secondary_header_html = `
				<tr>
					<th style="width: 35px; text-align: center;"><input type="checkbox" id="modal_select_all_materials" style="cursor: pointer;"></th>
					<th style="width: 35px; text-align: center;">#</th>
					<th style="width: 170px;">${__("Material")}</th>
					<th style="width: 240px;">${__("Customer & Previous Fleet")}</th>
					<th style="width: 65px; text-align: center;">${__("In")}</th>
					<th style="width: 65px; text-align: center;">${__("Out")}</th>
					<th style="width: 75px; text-align: right;">${__("Qty")}</th>
					<th style="width: 75px; text-align: right;">${__("Pallets")}</th>
				</tr>
			`;

			secondary_top_bar_html = `
				<div class="d-flex justify-content-between align-items-center mb-1">
					<strong style="font-size: 13px;">${__("Materials")} (<span id="secondary_count_label">${
				materials.length
			}</span>)</strong>
					<div class="d-flex align-items-center" style="gap: 8px;">
						<input type="text" id="secondary_search_box" class="form-control form-control-xs" placeholder="${__(
							"Filter material, vehicle, driver..."
						)}" style="width: 250px; height: 26px; font-size: 12px;">
					</div>
				</div>
			`;
		} else {
			// Container Mode Secondary Rows (container number AND seal are editable)
			secondary_rows_html = containers
				.map((c, index) => {
					let container_no = frappe.utils.escape_html(
						c.container_number || c.container_no || ""
					);
					let container_type = frappe.utils.escape_html(c.container_type || "-");
					let container_seal = frappe.utils.escape_html(c.container_seal || "");
					let row_id = c.name || String(index);
					let search_text =
						`${container_no} ${container_type} ${container_seal}`.toLowerCase();

					return `
						<tr class="modal-container-row secondary-table-row" data-id="${row_id}" data-search="${search_text}">
						<td style="text-align: center; vertical-align: middle;">
								<input type="checkbox" class="container-select-chk secondary-select-chk" data-id="${row_id}" style="cursor: pointer; width: 16px; height: 16px;">
						</td>
						<td class="item-idx" style="text-align: center; vertical-align: middle;">${index + 1}</td>
						<td style="vertical-align: middle;">
								<input type="text" class="form-control form-control-xs container-no-input" data-id="${row_id}" value="${container_no}" placeholder="${__(
						"Enter Container No"
					)}" style="height: 28px; font-size: 12px;">
						</td>
						<td style="vertical-align: middle;">${container_type}</td>
						<td style="text-align: right; vertical-align: middle;">${cint(c.container_weight || 0)} KG</td>
						<td style="vertical-align: middle;">
								<input type="text" class="form-control form-control-xs container-seal-input" data-id="${row_id}" value="${container_seal}" placeholder="${__(
						"Enter Seal No"
					)}" style="height: 28px; font-size: 12px;">
						</td>
					</tr>
				`;
				})
				.join("");

			secondary_header_html = `
				<tr>
					<th style="width: 35px; text-align: center;"><input type="checkbox" id="modal_select_all_containers" style="cursor: pointer;"></th>
					<th style="width: 35px; text-align: center;">#</th>
					<th style="width: 220px;">${__("Container Number")}</th>
					<th>${__("Type")}</th>
					<th style="width: 100px; text-align: right;">${__("Weight")}</th>
					<th style="width: 160px;">${__("Seal")}</th>
				</tr>
			`;

			secondary_top_bar_html = `
				<div class="d-flex justify-content-between align-items-center mb-1">
					<strong style="font-size: 13px;">${__("Containers")} (<span id="secondary_count_label">${
				containers.length
			}</span>)</strong>
					<div class="d-flex align-items-center" style="gap: 8px;">
						<input type="text" id="secondary_search_box" class="form-control form-control-xs" placeholder="${__(
							"Filter container no..."
						)}" style="width: 200px; height: 26px; font-size: 12px;">
						<button type="button" class="btn btn-info btn-xs text-white" id="btn_filter_routes_by_selected_secondary">
							<i class="fa fa-filter"></i> ${__("Remove Billed Routes for Selected Container(s)")}
						</button>
					</div>
				</div>
			`;
		}

		const combined_html = `
			<style>
				.table-visible {
					overflow: visible !important;
					min-height: 140px;
					border: 1px solid var(--border-color, #d1d8dd);
					border-radius: 4px;
				}
				.table-visible .dropdown-menu { z-index: 1060 !important; }
			</style>

			<div class="alert alert-info py-2 px-3 mb-2 d-flex justify-content-between align-items-center" style="font-size: 12px;">
				<div><strong>Booking:</strong> ${frappe.utils.escape_html(frm.doc.booking_number || "-")}</div>
				<div><strong>Customer:</strong> ${frappe.utils.escape_html(frm.doc.customer || "-")}</div>
			</div>

			<!-- Routes Section -->
			<div class="mb-3">
				${routes_header_html}
				<div class="${is_material_mode ? "table-visible" : ""}" style="${
			!is_material_mode
				? "max-height: 180px; overflow-y: auto; border: 1px solid var(--border-color, #d1d8dd); border-radius: 4px;"
				: ""
		}">
					<table class="table table-bordered table-sm table-hover mb-0" style="font-size: 12px;">
						<thead style="background: var(--table-header-bg, #f8f9fa); position: sticky; top: 0; z-index: 1;">
							<tr>
								<th style="width: 35px; text-align: center;"><input type="checkbox" id="modal_select_all_routes" style="cursor: pointer;"></th>
								<th style="width: 35px; text-align: center;">#</th>
								<th style="${is_material_mode ? "width: 230px;" : ""}">${
			is_material_mode ? __("Project Route") : __("Route Name")
		}</th>
								<th>${is_material_mode ? __("Activity") : __("Path (From ➔ To)")}</th>
								<th>${is_material_mode ? __("Path (From ➔ To)") : __("Activity")}</th>
								<th style="width: 95px; text-align: right;">${__("Diesel Amt")}</th>
								<th style="width: 95px; text-align: right;">${__("Trip Amt")}</th>
							</tr>
						</thead>
						<tbody id="routes_table_body">${
							route_rows_html ||
							`<tr><td colspan="7" class="text-center text-muted py-2">${__(
								"No routes available"
							)}</td></tr>`
						}</tbody>
					</table>
				</div>
			</div>

			<!-- Secondary Section -->
			<div>
				${secondary_top_bar_html}
				<div style="max-height: 230px; overflow-y: auto; border: 1px solid var(--border-color, #d1d8dd); border-radius: 4px;">
					<table class="table table-bordered table-sm table-hover mb-0" style="font-size: 12px;">
						<thead style="background: var(--table-header-bg, #f8f9fa); position: sticky; top: 0; z-index: 1;">
							${secondary_header_html}
						</thead>
						<tbody id="secondary_table_body">${
							secondary_rows_html ||
							`<tr><td colspan="8" class="text-center text-muted py-2">No ${
								is_material_mode ? "materials" : "containers"
							} available</td></tr>`
						}</tbody>
					</table>
				</div>
			</div>
		`;

		let settled = false;
		const settle = (val) => {
			if (settled) return;
			settled = true;
			CURRENT_SELECTION_DIALOG = null;
			frm._filter_dialog_active = false;
			resolve(val);
		};

		let d = new frappe.ui.Dialog({
			title: is_material_mode
				? __("Filter & Retain Routes / Materials")
				: __("Filter & Retain Routes / Containers"),
			size: "large",
			fields: [{ fieldtype: "HTML", fieldname: "selection_area", options: combined_html }],
			primary_action_label: __("Apply Selection"),
			primary_action() {
				let selected_route_ids = [];
				d.$wrapper.find(".route-select-chk:checked").each(function () {
					selected_route_ids.push(String($(this).data("id")));
				});

				let selected_secondary_ids = [];
				d.$wrapper.find(".secondary-select-chk:checked").each(function () {
					selected_secondary_ids.push(String($(this).data("id")));
				});

				if (!selected_route_ids.length) {
					frappe.msgprint(__("Please select at least one route."));
					return;
				}
				if (!selected_secondary_ids.length) {
					frappe.msgprint(
						is_material_mode
							? __("Please select at least one material.")
							: __("Please select at least one container.")
					);
					return;
				}

				// ===== row limit validation (Fleeto Settings) =====
				const selected_container_types = is_material_mode
					? []
					: containers
							.filter((c, idx) =>
								selected_secondary_ids.includes(String(c.name || idx))
							)
							.map((c) => c.container_type);

				const limit_error = get_row_limit_error(
					frm._row_limits,
					selected_route_ids.length,
					selected_container_types
				);
				if (limit_error) {
					frappe.msgprint({
						title: __("Row Limit Exceeded"),
						indicator: "red",
						message: limit_error,
					});
					return;
				}
				// ===== end row limit validation =====

				let selected_activity = "";
				if (is_material_mode) {
					d.$wrapper.find(".modal-route-row").each(function () {
						let r_id = String($(this).find(".route-select-chk").data("id"));
						if (selected_route_ids.includes(r_id)) {
							selected_activity = (
								$(this).find(".route-activity-select").val() || ""
							)
								.trim()
								.toLowerCase();
						}
					});

					// Validate activity against material in/out
					let validation_error = null;
					d.$wrapper.find(".modal-material-row").each(function () {
						let m_id = String($(this).find(".material-select-chk").data("id"));
						if (selected_secondary_ids.includes(m_id)) {
							let is_in =
								$(this).find(".material-in-chk").is(":checked") &&
								!$(this).find(".material-in-chk").is(":disabled");
							let is_out =
								$(this).find(".material-out-chk").is(":checked") &&
								!$(this).find(".material-out-chk").is(":disabled");

							if (selected_activity === "inbound") {
								if (!is_in && !is_out) {
									validation_error = __(
										"For <b>Inbound</b> activity, <b>Material In</b> must be selected."
									);
									return false;
								}
								if (is_out) {
									validation_error = __(
										"For <b>Inbound</b> activity, <b>Material Out</b> cannot be selected."
									);
									return false;
								}
							} else if (selected_activity === "outbound") {
								if (!is_out && !is_in) {
									validation_error = __(
										"For <b>Outbound</b> activity, <b>Material Out</b> must be selected."
									);
									return false;
								}
								if (is_in) {
									validation_error = __(
										"For <b>Outbound</b> activity, <b>Material In</b> cannot be selected."
									);
									return false;
								}
							} else if (selected_activity === "direct") {
								if (!is_in || !is_out) {
									validation_error = __(
										"For <b>Direct</b> activity, both <b>Material In</b> and <b>Material Out</b> must be selected."
									);
									return false;
								}
							}
						}
					});

					if (validation_error) {
						frappe.msgprint({
							title: __("Validation Error"),
							indicator: "red",
							message: validation_error,
						});
						return;
					}
				}

				// Collect selected materials
				let kept_materials = [];
				if (is_material_mode) {
					d.$wrapper.find(".modal-material-row").each(function () {
						let m_id = String($(this).find(".material-select-chk").data("id"));
						if (selected_secondary_ids.includes(m_id)) {
							let matched_m = materials.find(
								(m, idx) => String(m.unique_name || m.name || idx) === m_id
							);
							if (matched_m) {
								let copy_m = Object.assign({}, matched_m);
								copy_m.material_in = $(this)
									.find(".material-in-chk")
									.is(":checked")
									? 1
									: 0;
								copy_m.material_out = $(this)
									.find(".material-out-chk")
									.is(":checked")
									? 1
									: 0;
								kept_materials.push(copy_m);
							}
						}
					});
				}

				// Collect selected routes
				let kept_routes = [];
				d.$wrapper.find(".modal-route-row").each(function () {
					let r_id = String($(this).find(".route-select-chk").data("id"));
					if (selected_route_ids.includes(r_id)) {
						let matched_r = routes.find((r, idx) => String(r.name || idx) === r_id);
						if (matched_r) {
							let copy_r = Object.assign({}, matched_r);
							if (is_material_mode) {
								copy_r.activity =
									$(this).find(".route-activity-select").val() ||
									copy_r.activity;
							}
							kept_routes.push(copy_r);
						}
					}
				});

				// Collect selected containers (number + seal)
				let kept_containers = [];
				if (!is_material_mode) {
					let container_validation_err = null;
					d.$wrapper.find(".modal-container-row").each(function () {
						let c_id = String($(this).find(".container-select-chk").data("id"));
						if (selected_secondary_ids.includes(c_id)) {
							let matched_c = containers.find(
								(c, idx) => String(c.name || idx) === c_id
							);
							if (matched_c) {
								let input_val = (
									$(this).find(".container-no-input").val() || ""
								).trim();
								if (!input_val) {
									container_validation_err = __(
										"Container Number cannot be empty for selected containers."
									);
									return false;
								}
								let seal_val = (
									$(this).find(".container-seal-input").val() || ""
								).trim();

								let copy_c = Object.assign({}, matched_c);
								copy_c.container_number = input_val;
								copy_c.container_no = input_val;
								copy_c.container_seal = seal_val;
								kept_containers.push(copy_c);
							}
						}
					});

					if (container_validation_err) {
						frappe.msgprint({
							title: __("Validation Error"),
							indicator: "red",
							message: container_validation_err,
						});
						return;
					}
				}

				// Collect Fleet from checked row checkbox in table
				let final_fleet = null;
				if (is_material_mode) {
					let $checked_fleet_box = d.$wrapper
						.find(".chk-row-assign-fleet:checked")
						.first();
					if ($checked_fleet_box.length) {
						final_fleet = {
							vehicle: $checked_fleet_box.data("vehicle") || "",
							driver: $checked_fleet_box.data("driver") || "",
							driver_name: $checked_fleet_box.data("driver-name") || "",
							transporter: $checked_fleet_box.data("transporter") || "",
							outsource_transport: 0,
						};
					}
				}

				apply_records_to_form(
					frm,
					kept_routes,
					kept_containers,
					kept_materials,
					selected_activity,
					final_fleet
				);

				frm.flags.modal_selection_completed = true;

				d.hide();
				settle("applied");
			},
		});

		d.$wrapper.on("hidden.bs.modal", () => {
			settle("blocked");
		});

		CURRENT_SELECTION_DIALOG = d;

		// -------------------------------------------------------------
		// 3. EVENT LISTENERS
		// -------------------------------------------------------------
		function refresh_row_indices() {
			d.$wrapper.find(".route-table-row:visible").each(function (i) {
				$(this)
					.find(".route-idx")
					.text(i + 1);
			});
			d.$wrapper
				.find("#route_count_label")
				.text(d.$wrapper.find(".route-table-row:visible").length);

			d.$wrapper.find(".secondary-table-row:visible").each(function (i) {
				$(this)
					.find(".item-idx")
					.text(i + 1);
			});
			d.$wrapper
				.find("#secondary_count_label")
				.text(d.$wrapper.find(".secondary-table-row:visible").length);
		}

		if (is_material_mode) {
			const route_ctrls = {};

			const refresh_route_row = (r_id, rt) => {
				const $row = d.$wrapper.find(".modal-route-row").filter(function () {
					return String($(this).data("id")) === r_id;
				});
				$row.find(".route-path-cell").text(
					`${rt.loading || "-"} ➔ ${rt.off_loading || "-"}`
				);
				$row.find(".route-diesel-cell").text(format_currency(flt(rt.diesel_amount)));
				$row.find(".route-trip-cell").text(format_currency(flt(rt.trip_amount)));
				$row.find(".route-activity-select").val(rt.activity || "");

				// Update the Project Route link control without firing its change handler
				// (that handler would re-fetch the Transport Route master and overwrite the mapped values)
				const ctrl = route_ctrls[r_id];
				if (ctrl) {
					const val = rt.route_master || rt.project_route || "";
					ctrl._silent = true;
					ctrl.set_input(val);
					if (ctrl.$input) ctrl.$input.val(val);
					ctrl.last_value = val;
					ctrl._silent = false;
				}
			};

			// Search for Material, Customer, Unique Name, Vehicle, Driver
			d.$wrapper.on("input", "#secondary_search_box", function () {
				let q = ($(this).val() || "").toLowerCase().trim();
				d.$wrapper.find(".modal-material-row").each(function () {
					let match = !q || $(this).data("search").includes(q);
					$(this).toggle(match);
				});
				refresh_row_indices();
			});

			// Mutual exclusivity for Assign Fleet checkboxes across rows
			d.$wrapper.on("change", ".chk-row-assign-fleet", function () {
				if ($(this).is(":checked")) {
					d.$wrapper.find(".chk-row-assign-fleet").not(this).prop("checked", false);
				}
			});

			const sync_materials_with_route_activity = (activity) => {
				activity = (activity || "").trim().toLowerCase();

				d.$wrapper.find(".modal-material-row").each(function () {
					let is_selected = $(this).find(".material-select-chk").is(":checked");
					if (!is_selected) return;

					let $in = $(this).find(".material-in-chk");
					let $out = $(this).find(".material-out-chk");

					if (activity === "inbound") {
						if (!$in.is(":disabled")) $in.prop("checked", true);
						if (!$out.is(":disabled")) $out.prop("checked", false);
					} else if (activity === "outbound") {
						if (!$out.is(":disabled")) $out.prop("checked", true);
						if (!$in.is(":disabled")) $in.prop("checked", false);
					} else if (activity === "direct") {
						if (!$in.is(":disabled")) $in.prop("checked", true);
						if (!$out.is(":disabled")) $out.prop("checked", true);
					}
				});
			};

			// When Route Activity changes: apply the mapped inbound route for Inbound,
			// restore the original route otherwise, then sync Material In/Out
			d.$wrapper.on("change", ".route-activity-select", async function () {
				const val = $(this).val() || "";
				const act = val.trim().toLowerCase();
				const r_id = String($(this).data("id"));
				const rt = routes.find((r, idx) => String(r.name || idx) === r_id);

				if (rt) {
					if (!rt._orig) rt._orig = Object.assign({}, rt);

					if (act === "inbound") {
						// Always look up by the ORIGINAL leg's loading
						let ib = get_inbound_for_route(inbound_map, rt._orig);
						if (!ib) {
							// map may be empty/stale: reload bypassing the cache
							const fresh = await get_project_inbound_map(frm.doc.project, true);
							ib = get_inbound_for_route(fresh, rt._orig);
							if (!ib) {
								console.log(
									"Inbound map:",
									fresh,
									"looked for:",
									rt._orig.loading
								);
							}
						}

						if (ib) {
							apply_inbound_to_route_obj(rt, ib);
						} else {
							rt.activity = val;
							frappe.show_alert(
								{
									message: __(
										"No inbound route is mapped for loading <b>{0}</b> in this Project.",
										[frappe.utils.escape_html(rt._orig.loading || "-")]
									),
									indicator: "orange",
								},
								5
							);
						}
						refresh_route_row(r_id, rt);
					} else {
						if (rt._inbound_applied) {
							Object.assign(rt, rt._orig); // restore the original route
							rt._inbound_applied = false;
						}
						rt.activity = val;
						refresh_route_row(r_id, rt);
					}
				}

				sync_materials_with_route_activity(val);
			});

			// When a material row is checked, inherit the current activity's check rule
			d.$wrapper.on("change", ".material-select-chk", function () {
				let $row = $(this).closest(".modal-material-row");
				let is_checked = $(this).is(":checked");
				let current_act = (d.$wrapper.find(".route-activity-select").val() || "")
					.trim()
					.toLowerCase();

				let $in = $row.find(".material-in-chk");
				let $out = $row.find(".material-out-chk");

				if (is_checked) {
					if (current_act === "inbound") {
						if (!$in.is(":disabled")) $in.prop("checked", true);
						if (!$out.is(":disabled")) $out.prop("checked", false);
					} else if (current_act === "outbound") {
						if (!$out.is(":disabled")) $out.prop("checked", true);
						if (!$in.is(":disabled")) $in.prop("checked", false);
					} else if (current_act === "direct") {
						if (!$in.is(":disabled")) $in.prop("checked", true);
						if (!$out.is(":disabled")) $out.prop("checked", true);
					}
				} else {
					if (!$in.is(":disabled")) $in.prop("checked", false);
					if (!$out.is(":disabled")) $out.prop("checked", false);
				}
			});

			d.$wrapper.on("change", ".material-in-chk", function () {
				let current_act = (d.$wrapper.find(".route-activity-select").val() || "")
					.trim()
					.toLowerCase();
				if (current_act !== "direct" && $(this).is(":checked")) {
					let $out = $(this).closest("tr").find(".material-out-chk");
					if (!$out.is(":disabled")) $out.prop("checked", false);
				}
			});

			d.$wrapper.on("change", ".material-out-chk", function () {
				let current_act = (d.$wrapper.find(".route-activity-select").val() || "")
					.trim()
					.toLowerCase();
				if (current_act !== "direct" && $(this).is(":checked")) {
					let $in = $(this).closest("tr").find(".material-in-chk");
					if (!$in.is(":disabled")) $in.prop("checked", false);
				}
			});

			d.$wrapper.on("change", "#modal_select_all_materials", function () {
				const checked = $(this).is(":checked");
				d.$wrapper
					.find(".material-select-chk:visible")
					.prop("checked", checked)
					.trigger("change");
			});

			// Route Link Control
			d.$wrapper.find(".route-link-control-cell").each(function () {
				const $cell = $(this);
				const r_id = String($cell.data("id"));
				const initial_val = $cell.data("initial-value") || "";

				const route_ctrl = frappe.ui.form.make_control({
					parent: $cell[0],
					df: {
						fieldtype: "Link",
						options: "Transport Route",
						fieldname: "route_master",
						placeholder: __("Select Route..."),
						only_input: true,
					},
					render_input: true,
				});

				// Initial value must not fire the change handler (it would overwrite mapped values)
				route_ctrl._silent = true;
				route_ctrl.set_value(initial_val);
				route_ctrl._silent = false;
				route_ctrls[r_id] = route_ctrl;
				if (route_ctrl.$input)
					route_ctrl.$input.css({ height: "28px", "font-size": "12px" });

				route_ctrl.change = function () {
					if (this._silent) return;
					const chosen_route = (this.get_value() || "").trim();
					let matched_r = routes.find((r, idx) => String(r.name || idx) === r_id);

					// Nothing really changed (blur / programmatic set): don't overwrite mapped values
					if (
						matched_r &&
						chosen_route === (matched_r.route_master || matched_r.project_route || "")
					) {
						return;
					}

					const $row = $cell.closest(".modal-route-row");

					if (matched_r) {
						matched_r.project_route = chosen_route;
						matched_r.route_master = chosen_route;
						matched_r.route_name = chosen_route;
					}

					if (!chosen_route) return;

					frappe.db.get_value(
						"Transport Route",
						chosen_route,
						[
							"loading",
							"off_loading",
							"activity",
							"diesel_amount",
							"trip_amount",
							"km",
							"diesel_liters",
							"diesel_price",
						],
						(rates) => {
							rates = rates || {};
							$row.find(".route-path-cell").text(
								`${rates.loading || "-"} ➔ ${rates.off_loading || "-"}`
							);
							$row.find(".route-diesel-cell").text(
								format_currency(flt(rates.diesel_amount))
							);
							$row.find(".route-trip-cell").text(
								format_currency(flt(rates.trip_amount))
							);

							if (matched_r) {
								matched_r.loading = rates.loading || "";
								matched_r.off_loading = rates.off_loading || "";
								matched_r.diesel_amount = flt(rates.diesel_amount);
								matched_r.trip_amount = flt(rates.trip_amount);
								matched_r.km = flt(rates.km);
								matched_r.diesel_liters = flt(rates.diesel_liters);
								matched_r.diesel_price = flt(rates.diesel_price);
							}

							// If route activity matches allowed material activities, set and sync
							if (rates.activity && material_activities.includes(rates.activity)) {
								$row.find(".route-activity-select").val(rates.activity);
								if (matched_r) matched_r.activity = rates.activity;
								sync_materials_with_route_activity(rates.activity);
							}
						}
					);
				};
			});
		} else {
			// Container Search & Filters
			d.$wrapper.on("input", "#route_search_box", function () {
				let q = ($(this).val() || "").toLowerCase().trim();
				d.$wrapper.find(".route-table-row").each(function () {
					let match = !q || $(this).data("search").includes(q);
					$(this).toggle(match);
				});
				refresh_row_indices();
			});

			d.$wrapper.on("input", "#secondary_search_box", function () {
				let q = ($(this).val() || "").toLowerCase().trim();
				d.$wrapper.find(".secondary-table-row").each(function () {
					let match = !q || $(this).attr("data-search").includes(q);
					$(this).toggle(match);
				});
				refresh_row_indices();
			});

			d.$wrapper.on("change", "#modal_select_all_containers", function () {
				d.$wrapper
					.find(".container-select-chk:visible")
					.prop("checked", $(this).is(":checked"));
			});

			d.$wrapper.on("click", "#btn_filter_secondary_by_selected_routes", function () {
				let selected_route_ids = [];
				d.$wrapper.find(".route-select-chk:checked").each(function () {
					selected_route_ids.push(String($(this).data("id")));
				});

				if (!selected_route_ids.length) {
					frappe.msgprint(__("Please check at least one route first."));
					return;
				}

				let active_routes = routes.filter((r, idx) =>
					selected_route_ids.includes(String(r.name || idx))
				);
				let removed_count = 0;

				d.$wrapper.find(".secondary-table-row").each(function () {
					let $row = $(this);
					let item_id = String($row.find(".secondary-select-chk").data("id"));
					let item = containers.find((c, idx) => String(c.name || idx) === item_id);

					if (item && active_routes.every((r) => is_pair_billed(r, item))) {
						$row.remove();
						let c_key = get_container_key(item);
						containers = containers.filter((c) => get_container_key(c) !== c_key);
						removed_count++;
					}
				});

				refresh_row_indices();
				frappe.show_alert(
					{
						message: __(
							`Removed ${removed_count} container(s) already waybilled for selected route(s)`
						),
						indicator: removed_count ? "orange" : "green",
					},
					3
				);
			});

			d.$wrapper.on("click", "#btn_filter_routes_by_selected_secondary", function () {
				let selected_secondary_ids = [];
				d.$wrapper.find(".secondary-select-chk:checked").each(function () {
					selected_secondary_ids.push(String($(this).data("id")));
				});

				if (!selected_secondary_ids.length) {
					frappe.msgprint(__("Please check at least one container first."));
					return;
				}

				let active_items = containers.filter((c, idx) =>
					selected_secondary_ids.includes(String(c.name || idx))
				);
				let removed_count = 0;

				d.$wrapper.find(".route-table-row").each(function () {
					let $row = $(this);
					let r_id = String($row.find(".route-select-chk").data("id"));
					let route = routes.find((r, idx) => String(r.name || idx) === r_id);

					if (route && active_items.every((item) => is_pair_billed(route, item))) {
						$row.remove();
						let r_key = get_route_key(route);
						routes = routes.filter((r) => get_route_key(r) !== r_key);
						removed_count++;
					}
				});

				refresh_row_indices();
				frappe.show_alert(
					{
						message: __(
							`Removed ${removed_count} route(s) already waybilled for selected container(s)`
						),
						indicator: removed_count ? "orange" : "green",
					},
					3
				);
			});

			d.$wrapper.on("input", ".container-no-input", function () {
				let val = $(this).val();
				if (/\s/.test(val)) {
					$(this).val(val.replace(/\s+/g, ""));
				}
			});
		}

		// Common route select all
		d.$wrapper.on("change", "#modal_select_all_routes", function () {
			d.$wrapper.find(".route-select-chk:visible").prop("checked", $(this).is(":checked"));
		});

		d.show();
	});
}

function apply_records_to_form(
	frm,
	kept_routes,
	kept_containers,
	kept_materials = [],
	selected_activity = "",
	fleet_data = null
) {
	// 1. Sync Fleet Data to Waybill Form (ONLY APPLIED IF CHECKED FOR MATERIALS)
	if (fleet_data) {
		frm.set_value({
			vehicle: fleet_data.vehicle || "",
			driver: fleet_data.driver || "",
			driver_name: fleet_data.driver_name || "",
			transporter: fleet_data.transporter || "",
			outsource_transport: fleet_data.outsource_transport || 0,
		});
	}

	// 2. Set Routes
	if (kept_routes && kept_routes.length > 0) {
		frm.clear_table("route_details");
		let total_km = 0,
			total_diesel = 0,
			total_trip = 0;

		kept_routes.forEach((r) => {
			let row = frm.add_child("route_details");
			row.route_master = r.route_master || r.project_route || "";
			row.route_name = r.route_name || r.route_master || "";
			row.activity = r.activity || "";
			row.loading = r.loading || "";
			row.off_loading = r.off_loading || "";
			row.route_type = r.route_type || "OneWay";
			row.required_time = flt(r.required_time);
			row.km = flt(r.km);
			row.fuel_average = flt(r.fuel_average);
			row.diesel_liters = flt(r.diesel_liters);
			row.diesel_price = flt(r.diesel_price);
			row.diesel_amount = flt(r.diesel_amount);
			row.trip_amount = flt(r.trip_amount);
			row.shipment_number = r.shipment_number || "";
			row.container_number = r.container_number || "";

			total_km += flt(r.km);
			total_diesel += flt(r.diesel_amount);
			total_trip += flt(r.trip_amount);
		});

		frm.set_value("loading_location", kept_routes[0].loading || "");
		frm.set_value("delivery_location", kept_routes[kept_routes.length - 1].off_loading || "");
		frm.set_value("total_trip_km", cint(total_km));
		frm.set_value("total_diesel_cost", flt(total_diesel, 2));
		frm.set_value("total_trip_amount", flt(total_trip, 2));
		frm.set_value("legs", kept_routes.length);
	}

	// 3. Set Containers (container_seal comes from the dialog's editable Seal input)
	if (kept_containers && kept_containers.length > 0) {
		frm.clear_table("containers");
		kept_containers.forEach((c) => {
			let row = frm.add_child("containers");
			row.container_number = c.container_number || c.container_no || "";
			row.container_type = c.container_type || "";
			row.container_weight = flt(c.container_weight || 0);
			row.container_seal = c.container_seal || "";
			row.shipment_number = c.shipment_number || "";
		});
		frm.set_value("container_qty", kept_containers.length);
	}

	// 4. Set Materials
	if (kept_materials && kept_materials.length > 0 && frm.fields_dict["material_details"]) {
		frm.clear_table("material_details");
		kept_materials.forEach((m) => {
			let row = frm.add_child("material_details");
			row.unique_name = m.unique_name || m.name || "";
			row.material = m.material || "";
			row.customer_name = m.customer_name || "";
			row.qty = flt(m.qty);
			row.pallet_qty = flt(m.pallet_qty);
			row.material_in = cint(m.material_in);
			row.material_out = cint(m.material_out);
		});

		// 5. Set Material Movement
		if (frm.fields_dict["material_movement"]) {
			const act = (selected_activity || "").toLowerCase();
			if (act === "direct") {
				frm.set_value("material_movement", "Direct");
			} else if (act === "outbound") {
				frm.set_value("material_movement", "Material-Out");
			} else if (act === "inbound") {
				frm.set_value("material_movement", "Material-In");
			}
		}
	}

	["route_details", "containers", "material_details"].forEach((field) => {
		let grid = frm.fields_dict[field]?.grid;
		if (grid && typeof grid.clear_all_rows_selection === "function") {
			grid.clear_all_rows_selection();
		}
		frm.refresh_field(field);
	});

	update_activity_options(frm);

	// Flag selection completed so saving does not re-open the modal!
	frm.flags.modal_selection_completed = true;
	frm.dirty();
}

function sync_dialog_outsource_fleet_reference(vehicle, driver, d) {
	frappe.call({
		method: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_previous_outsource_fleet_by_reference",
		args: {
			vehicle: vehicle,
			driver: driver,
			current_waybill: "",
		},
		callback: function (r) {
			if (r && r.message) {
				d._fleeto_syncing_fleet = true;
				if (vehicle && r.message.driver && d._driver_ctrl) {
					d._driver_ctrl.set_value(r.message.driver);
					d.$wrapper.find("#modal_driver_name_display").val(r.message.driver_name || "");
				}
				if (driver && r.message.vehicle && d._vehicle_ctrl) {
					d._vehicle_ctrl.set_value(r.message.vehicle);
				}
				if (r.message.transporter && d._transporter_ctrl) {
					d._transporter_ctrl.set_value(r.message.transporter);
				}
				d._fleeto_syncing_fleet = false;
			}
		},
	});
}

async function handle_route_and_container_filtering(
	frm,
	routes = null,
	containers = null,
	materials = null
) {
	if (frm._filter_dialog_active) {
		return "already_open";
	}

	if (!(await is_selection_dialog_enabled(frm))) {
		frm.flags.modal_selection_completed = true;
		return "skipped";
	}

	routes = get_form_grid_records(frm, "route_details", routes);
	containers = get_form_grid_records(frm, "containers", containers);
	materials = get_form_grid_records(frm, "material_details", materials);

	const mode =
		containers.length > 0 ? "container" : materials.length > 0 ? "material" : "route_only";

	if (!routes.length && !containers.length && !materials.length) {
		frappe.msgprint(__("No routes, containers, or materials available on the form."));
		return "blocked";
	}

	// 1. Fetch completed stage pairs
	let { container_pairs, material_pairs, material_stages } =
		await get_completed_pairs_for_booking(frm.doc.booking_number, frm.doc.name);

	// ------------------------------------------------------------------
	// AUTO-FILTER SHORTCUTS (container / route-only modes only)
	// Material mode always needs the dialog for In/Out + activity + fleet.
	// ------------------------------------------------------------------
	if (mode !== "material") {
		const is_pair_billed = (r, item) => {
			if (mode === "container") {
				const c_key = item ? get_container_key(item) : "__NO_CONTAINER__";
				return container_pairs.has(`${get_route_key(r)}||${c_key}`);
			}
			return false;
		};

		// Case A: single route, multiple containers -> drop containers already billed for that route
		if (mode === "container" && routes.length === 1 && containers.length > 1) {
			const single_route = routes[0];
			const remaining = containers.filter((c) => !is_pair_billed(single_route, c));

			if (!remaining.length) {
				frappe.msgprint({
					title: __("Cannot Save"),
					message: __("All containers have already been waybilled for this route."),
					indicator: "red",
				});
				return "blocked";
			}
			containers = remaining;
		}

		// Case B: single container, multiple routes -> drop routes already billed for that container
		if (mode === "container" && containers.length === 1 && routes.length > 1) {
			const single_item = containers[0];
			const remaining_routes = routes.filter((r) => !is_pair_billed(r, single_item));

			if (!remaining_routes.length) {
				frappe.msgprint({
					title: __("Cannot Save"),
					message: __("All routes have already been waybilled for this container."),
					indicator: "red",
				});
				return "blocked";
			}
			routes = remaining_routes;
		}

		// Case C: nothing ambiguous left (<=1 route and <=1 container) -> apply directly, no dialog
		if (routes.length <= 1 && containers.length <= 1) {
			apply_records_to_form(frm, routes, containers, [], "", null);
			frm.flags.modal_selection_completed = true;
			return "applied";
		}
	}
	// ------------------------------------------------------------------

	// 2. Fetch previous fleet info from the earlier Waybill (Material-In)
	let fleet_context = {
		in_vehicle: "",
		in_driver: "",
		in_driver_name: "",
		in_transporter: "",
	};

	if (frm.doc.booking_number) {
		try {
			const prev_wb_list = await frappe.db.get_list("Project Waybill", {
				filters: {
					booking_number: frm.doc.booking_number,
					name: ["!=", frm.doc.name || ""],
					docstatus: ["!=", 2],
				},
				fields: ["name", "vehicle", "driver", "driver_name", "transporter"],
				order_by: "creation asc",
				limit: 1,
			});

			if (prev_wb_list && prev_wb_list.length > 0) {
				const prev_wb = prev_wb_list[0];
				fleet_context.in_vehicle = prev_wb.vehicle || "";
				fleet_context.in_driver = prev_wb.driver || "";
				fleet_context.in_driver_name = prev_wb.driver_name || "";
				fleet_context.in_transporter = prev_wb.transporter || "";
			}
		} catch (e) {
			console.warn("Could not load previous fleet info", e);
		}
	}

	frm._row_limits = await get_waybill_row_limits();
	frm._inbound_map = mode === "material" ? await get_project_inbound_map(frm.doc.project) : {};
	frm._filter_dialog_active = true;

	return show_multi_selection_dialog(
		frm,
		routes,
		containers,
		materials,
		container_pairs,
		material_pairs,
		mode,
		material_stages,
		fleet_context
	);
}

// Master switch (Fleeto Settings) + per-project checkbox
async function is_selection_dialog_enabled(frm) {
	const master = await frappe.db.get_single_value(
		"Fleeto Settings",
		"waybill_route_container_filter"
	);
	if (!cint(master)) return false;

	// No project (customer-only waybill): master switch decides
	if (!frm.doc.project) return true;

	// Cache per project to avoid a DB call on every save
	frm._selection_dialog_cache = frm._selection_dialog_cache || {};
	if (frm._selection_dialog_cache[frm.doc.project] !== undefined) {
		return frm._selection_dialog_cache[frm.doc.project];
	}

	const r = await frappe.db.get_value(
		"Project",
		frm.doc.project,
		"custom_enable_waybill_selection_dialog"
	);
	const enabled = cint(r?.message?.custom_enable_waybill_selection_dialog);
	frm._selection_dialog_cache[frm.doc.project] = enabled;
	return enabled;
}

function update_container_qty(frm) {
	const count = (frm.doc.containers || []).length;
	silent_set_value(frm, "container_qty", count);
}

const MONTHLY_CHARGEABLE_HIDE_SECTIONS = [
	"section_break_tezx",
	"goods_details_section",
	"section_break_klpk",
	"section_break_branch_deliveries",
	"section_break_zjiu",
	"section_break_route",
	"section_break_kpis",
	"column_break_kpis",
	"column_break_lhhd",
	"loading_arrival_time",
	"loading_departure_time",
	"delivery_arrival_time",
	"delivery_departure_time",
	"actual_loading_duration",
	"actual_delivery_duration",
	"total_billable_hours",
];

const MONTHLY_CHARGEABLE_SHOW_FIELDS = [
	"transportion_system_section",
	"start",
	"end",
	"monthly_items",
	"container_chargeable_items",
	"chargeable_route_details",
	"section_break_fleet",
];

function set_table_field_label(frm, fieldname, label) {
	const field = frm.fields_dict[fieldname];
	if (!field) return;
	if (field.df) field.df.label = label;
	const meta_df = frappe.meta.get_docfield("Project Waybill", fieldname, frm.doc?.name);
	if (meta_df) meta_df.label = label;
	frm.set_df_property(fieldname, "label", label);
	const $label =
		(field.grid && field.grid.wrapper && field.grid.wrapper.find("label.control-label").first()) ||
		(field.$wrapper && field.$wrapper.find(".grid-field > label.control-label").first());
	if ($label && $label.length) {
		$label.text(label);
	}
}

function set_monthly_items_table_label(frm) {
	set_table_field_label(frm, "monthly_items", __("Monthly Items"));
}

function set_container_chargeable_items_table_label(frm) {
	if (!frm.fields_dict.container_chargeable_items) return;
	set_table_field_label(frm, "container_chargeable_items", __("Pricing"));
}

function set_chargeable_route_details_table_label(frm) {
	if (!frm.fields_dict.chargeable_route_details) return;
	set_table_field_label(frm, "chargeable_route_details", __("nonChargeable Routes"));
}

function apply_monthly_chargeable_waybill_layout(frm, transport_system) {
	if (transport_system !== undefined && transport_system !== null) {
		frm._fleeto_transportation_system = (transport_system || "").trim();
	}

	const apply = (system) => {
		const is_monthly = is_monthly_chargeable_waybill(frm, system);
		const is_cm_chargeable =
			(system || "").trim() === "Container Movement" &&
			(frm.doc.waybill_type || "").trim() === "Chargeable";
		set_diesel_tab_visibility(frm);
		set_document_approve_tab_visibility(frm);
		const project_hidden = frm._fleeto_project_hidden_waybill_fields || {};
		const is_chargeable = is_chargeable_waybill(frm);
		["vehicle", "driver", "truck_driver_assign", "transporter", "outsource_transport"].forEach(
			(fieldname) => {
				if (!frm.fields_dict[fieldname]) return;
				if (is_cm_chargeable) {
					frm.set_df_property(fieldname, "reqd", 0);
					frm.set_df_property(fieldname, "hidden", 1);
					return;
				}
				const meta = frappe.meta.get_docfield("Project Waybill", fieldname) || {};
				const fleet_optional =
					is_chargeable && (fieldname === "vehicle" || fieldname === "driver");
				frm.set_df_property(fieldname, "reqd", fleet_optional ? 0 : cint(meta.reqd));
				frm.set_df_property(
					fieldname,
					"hidden",
					project_hidden[fieldname] ? 1 : cint(meta.hidden),
				);
			},
		);
		MONTHLY_CHARGEABLE_SHOW_FIELDS.forEach((fieldname) => {
			if (!frm.fields_dict[fieldname]) return;
			if (fieldname === "section_break_fleet") {
				if (is_cm_chargeable) {
					frm.set_df_property(fieldname, "hidden", 1);
					return;
				}
				if (is_monthly && !project_hidden[fieldname]) {
					frm.set_df_property(fieldname, "hidden", 0);
				}
				return;
			}
			if (
				fieldname === "monthly_items" ||
				fieldname === "container_chargeable_items" ||
				fieldname === "transportion_system_section" ||
				fieldname === "chargeable_route_details"
			) {
				if (fieldname === "chargeable_route_details") {
					if (is_cm_chargeable) {
						frm.set_df_property(
							fieldname,
							"hidden",
							project_hidden[fieldname] ? 1 : 0,
						);
					} else {
						frm.set_df_property(fieldname, "hidden", 1);
					}
					return;
				}
				if (fieldname === "monthly_items") {
					frm.set_df_property(
						fieldname,
						"hidden",
						is_monthly && !project_hidden[fieldname] ? 0 : 1,
					);
					return;
				}
				if (fieldname === "container_chargeable_items") {
					frm.set_df_property(
						fieldname,
						"hidden",
						is_cm_chargeable && !project_hidden[fieldname] ? 0 : 1,
					);
					return;
				}
				if (is_monthly || is_cm_chargeable) {
					frm.set_df_property(fieldname, "hidden", project_hidden[fieldname] ? 1 : 0);
					return;
				}
			}
			if (fieldname === "start" || fieldname === "end") {
				if (is_cm_chargeable && !is_monthly) {
					frm.set_df_property(
						fieldname,
						"hidden",
						project_hidden[fieldname] ? 1 : 0,
					);
					if (fieldname === "end" && is_closed_open_closed_chargeable(frm)) {
						frm.set_df_property(fieldname, "read_only", 1);
					}
					return;
				}
			}
			if (is_monthly) {
				frm.set_df_property(fieldname, "hidden", project_hidden[fieldname] ? 1 : 0);
			} else {
				const meta_hidden = cint(
					frappe.meta.get_docfield("Project Waybill", fieldname)?.hidden,
				);
				frm.set_df_property(
					fieldname,
					"hidden",
					project_hidden[fieldname] ? 1 : meta_hidden,
				);
			}
		});
		MONTHLY_CHARGEABLE_HIDE_SECTIONS.forEach((fieldname) => {
			if (!frm.fields_dict[fieldname]) return;
			if (is_monthly || is_cm_chargeable) {
				frm.set_df_property(fieldname, "hidden", 1);
				return;
			}
			const meta_hidden = cint(
				frappe.meta.get_docfield("Project Waybill", fieldname)?.hidden,
			);
			frm.set_df_property(fieldname, "hidden", project_hidden[fieldname] ? 1 : meta_hidden);
		});

		if (is_cm_chargeable) {
			[
				"route_details",
				"allow_branch_deliveries",
				"section_break_baoi",
				"operations",
				"section_break_zjiu",
				"total_trip_km",
				"total_trip_amount",
				"total_diesel_cost",
				"legs",
				"remarks",
				"movement_remarks",
			].forEach((fieldname) => {
				if (!frm.fields_dict[fieldname]) return;
				frm.set_df_property(fieldname, "hidden", 1);
			});
			if (frm.fields_dict.chargeable_route_details) {
				frm.set_df_property(
					"chargeable_route_details",
					"hidden",
					project_hidden.chargeable_route_details ? 1 : 0,
				);
			}
		} else if (frm.fields_dict.chargeable_route_details) {
			frm.set_df_property("chargeable_route_details", "hidden", 1);
		}

		["containers", "container_qty"].forEach((fieldname) => {
			if (!frm.fields_dict[fieldname]) return;
			if (is_cm_chargeable) {
				frm.set_df_property(fieldname, "hidden", 1);
				return;
			}
			const meta_hidden = cint(
				frappe.meta.get_docfield("Project Waybill", fieldname)?.hidden,
			);
			frm.set_df_property(fieldname, "hidden", project_hidden[fieldname] ? 1 : meta_hidden);
		});

		["invoicing_status", "sales_invoice"].forEach((fieldname) => {
			if (!frm.fields_dict[fieldname]) return;
			if (is_monthly || is_cm_chargeable) {
				frm.set_df_property(fieldname, "hidden", 0);
				return;
			}
			const meta_hidden = cint(
				frappe.meta.get_docfield("Project Waybill", fieldname)?.hidden,
			);
			frm.set_df_property(fieldname, "hidden", project_hidden[fieldname] ? 1 : meta_hidden);
		});

		if (frm.fields_dict.monthly_items) {
			set_monthly_items_table_label(frm);
		}
		if (frm.fields_dict.container_chargeable_items) {
			set_container_chargeable_items_table_label(frm);
		}
		if (is_cm_chargeable) {
			set_chargeable_route_details_table_label(frm);
		}

		if (typeof set_fleet_queries === "function") {
			set_fleet_queries(frm);
		}
		setup_cm_chargeable_route_actions(frm);
		setup_chargeable_invoice_actions(frm);
		apply_closed_chargeable_edit_lock(frm);
	};

	if (
		frm._fleeto_transportation_system !== undefined &&
		frm._fleeto_transportation_system !== null
	) {
		apply(frm._fleeto_transportation_system);
		return;
	}
	if (!(frm.doc.project || "").trim()) {
		frm._fleeto_transportation_system = "";
		apply("");
		return;
	}
	frappe.db.get_value("Project", frm.doc.project, "custom_transportation_system", (r) => {
		frm._fleeto_transportation_system = (r && r.custom_transportation_system) || "";
		apply(frm._fleeto_transportation_system);
	});
}

function apply_project_field_visibility(frm) {
	reset_all_fields_visibility(frm);
	set_diesel_tab_visibility(frm);

	if (!frm.doc.project) {
		frm._fleeto_transportation_system = "";
		frm._fleeto_project_hidden_waybill_fields = {};
		apply_monthly_chargeable_waybill_layout(frm, "");
		return;
	}

	frappe.db.get_doc("Project", frm.doc.project).then((project_doc) => {
		frm._fleeto_transportation_system = (
			project_doc.custom_transportation_system || ""
		).trim();

		// 1. Handle Hidden Fields
		const rows = project_doc.custom_hidden_waybill_fields || [];
		const project_hidden = {};
		rows.forEach((row) => {
			const target_field = row.field;
			if (!target_field) return;
			project_hidden[target_field] = true;
			if (frm.fields_dict[target_field]) {
				frm.set_df_property(target_field, "hidden", 1);
			}
		});

		// 2. Handle Mandatory Waybill Fields
		const mandatory_fields = parse_multiselect_fields(
			project_doc.custom_mandatory_waybill_fields
		);
		mandatory_fields.forEach((fieldname) => {
			if (frm.fields_dict[fieldname]) {
				frm.set_df_property(fieldname, "reqd", 1);
			}
		});

		// 3. Monthly Basic + Chargeable layout
		apply_monthly_chargeable_waybill_layout(frm, frm._fleeto_transportation_system);
		setup_way_bill_status_ui(frm);
		const default_status = get_default_way_bill_status(frm);
		if (frm.doc.docstatus === 0 && (frm.doc.status || "").trim() !== default_status) {
			silent_set_value(frm, "status", default_status);
		}
	});
}

function reset_all_fields_visibility(frm) {
	const meta = frappe.get_meta("Project Waybill");
	meta.fields.forEach((df) => {
		// Restore default hidden state
		if (!df.hidden) {
			frm.set_df_property(df.fieldname, "hidden", 0);
		}
		// Restore default mandatory state
		frm.set_df_property(df.fieldname, "reqd", df.reqd || 0);
	});
}

/**
 * Handles both Standard MultiSelect (string) and Table MultiSelect (array)
 */
function parse_multiselect_fields(value) {
	if (!value) return [];

	if (typeof value === "string") {
		return value
			.split(",")
			.map((f) => f.trim())
			.filter(Boolean);
	}

	if (Array.isArray(value)) {
		return value.map((row) => row.field || row.value || row.fieldname).filter(Boolean);
	}

	return [];
}

function calculate_booking_route_totals(frm) {
	const is_internal = cint(frm.doc.is_internal_supplier);
	const has_external_transporter = frm.doc.transporter && !is_internal;

	let total_km = 0;
	let total_diesel_amount = 0;
	let total_trip_sum = 0;
	const rows = frm.doc.route_details || [];

	rows.forEach((row) => {
		total_km += flt(row.km);
		total_diesel_amount += flt(row.diesel_amount);
		total_trip_sum += flt(row.trip_amount);
	});

	frm.refresh_field("route_details");

	// Always calculate distance and leg count
	silent_set_value(frm, "custom_total_trip_km", total_km);
	silent_set_value(frm, "total_trip_km", total_km);
	silent_set_value(frm, "custom_legs", rows.length);
	silent_set_value(frm, "legs", rows.length);

	// Only set costs if internal or no transporter
	const diesel_cost = has_external_transporter ? 0 : flt(total_diesel_amount, 2);
	const trip_amt = has_external_transporter ? 0 : flt(total_trip_sum, 2);

	silent_set_value(frm, "custom_total_diesel_cost", diesel_cost);
	silent_set_value(frm, "total_diesel_cost", diesel_cost);
	silent_set_value(frm, "custom_total_trip_amount", trip_amt);
	silent_set_value(frm, "total_trip_amount", trip_amt);
}

async function generate_material_rows(frm) {
	const truck_qty = flt(frm.doc.truck_qty);
	const total_weight = flt(frm.doc.weight);
	const material = frm.doc.material;
	const pallet_qty = frm.doc.pallet_qty;

	// Run only when valid positive truck qty is provided
	if (truck_qty <= 0) return;

	// Check the setting: only distribute weight into qty when enabled
	const distribute_weight = cint(
		await frappe.db.get_single_value("Fleeto Settings", "material_weight_qty_distribution")
	);

	// Clear existing rows to avoid duplicate appending
	frm.clear_table("material_details");

	const split_weight = distribute_weight && total_weight ? total_weight / truck_qty : 0;

	for (let i = 0; i < truck_qty; i++) {
		let row = frm.add_child("material_details");
		row.material = material;
		row.pallet_qty = pallet_qty;
		if (distribute_weight) {
			row.qty = flt(split_weight, 2); // rounded to 2 decimal places
		}
		if (frm.doc.customer) {
			row.customer_name = frm.doc.customer_name || frm.doc.customer;
		}
	}

	frm.refresh_field("material_details");
	update_activity_options(frm);
}

function setup_unlock_button(frm) {
	if (frm.doc.docstatus !== 1) return;

	frm.remove_custom_button(__("Update and Lock Tables"), __("Actions"));
	frm.remove_custom_button(__("Unlock Tables"), __("Actions"));

	if ((frm.doc.waybill_type || "").trim() === "Chargeable") {
		return;
	}

	frm.add_custom_button(
		__("Update and Lock Tables"),
		() => {
			frappe.confirm(__("Lock existing rows and allow adding new rows?"), () => {
				frappe.call({
					method: "fleeto.fleeto.doctype.project_waybill.project_waybill.flag_submitted_child_records",
					args: {
						docname: frm.doc.name,
						doctype: frm.doc.doctype,
					},
					freeze: true,
					freeze_message: __("Locking existing records..."),
					callback: function (r) {
						if (r.message) {
							frm.custom_tables_unlocked = true;
							refresh_after_lock_change(
								frm,
								__("Existing rows locked. Adding new rows enabled.")
							);
						}
					},
				});
			});
		},
		__("Actions")
	);

	frm.add_custom_button(
		__("Unlock Tables"),
		() => {
			frappe.confirm(__("Are you sure you want to unlock all existing rows?"), () => {
				frappe.call({
					method: "fleeto.fleeto.doctype.project_waybill.project_waybill.unflag_submitted_child_records",
					args: {
						docname: frm.doc.name,
						doctype: frm.doc.doctype,
					},
					freeze: true,
					freeze_message: __("Unlocking records..."),
					callback: function (r) {
						if (r.message) {
							frm.custom_tables_unlocked = true;
							refresh_after_lock_change(
								frm,
								__("Child rows unlocked successfully.")
							);
						}
					},
				});
			});
		},
		__("Actions")
	);
}

function refresh_after_lock_change(frm, message) {
	return frm.reload_doc().then(() => {
		apply_grid_controls(frm);
		lock_submitted_child_rows(frm, "containers");
		lock_submitted_child_rows(frm, "route_details");
		["containers", "route_details"].forEach((f) => {
			const g = frm.fields_dict[f]?.grid;
			if (g) g.refresh();
		});
		frappe.show_alert({ message: message, indicator: "green" });
	});
}

function apply_grid_controls(frm) {
	const tables = ["containers", "route_details"];

	tables.forEach((fieldname) => {
		const field = frm.get_field(fieldname);
		if (!field || !field.grid) return;

		const grid = field.grid;
		if (!grid || !grid.wrapper) return;

		grid.cannot_add_rows = false;
		grid.cannot_delete_rows = false;
		grid.static_rows = false;

		grid.wrapper.find(".grid-add-row").removeClass("hidden").show();

		(grid.grid_rows || []).forEach((grid_row) => {
			if (!grid_row || !grid_row.doc) return;
			const is_locked = Boolean(grid_row.doc.is_submitted_record);

			(grid.docfields || []).forEach((df) => {
				if (df.fieldname !== "is_submitted_record" && grid_row.toggle_editable) {
					grid_row.toggle_editable(df.fieldname, !is_locked);
				}
			});

			if (is_locked && grid_row.wrapper) {
				grid_row.wrapper.find(".grid-row-check input").prop("disabled", true);
			}

			if (grid_row.grid_form && grid_row.grid_form.set_df_property) {
				(grid.docfields || []).forEach((df) => {
					if (df.fieldname !== "is_submitted_record") {
						grid_row.grid_form.set_df_property(
							df.fieldname,
							"read_only",
							is_locked ? 1 : 0
						);
					}
				});
			}
		});

		if (!grid._row_open_hooked) {
			grid._row_open_hooked = true;
			grid.wrapper.on("click", ".grid-row-open", function () {
				const docname = $(this).closest(".grid-row").attr("data-name");
				const row = grid.get_row(docname);
				if (!row || !row.grid_form) return;

				const is_locked = Boolean(row.doc.is_submitted_record);
				(grid.docfields || []).forEach((df) => {
					if (df.fieldname !== "is_submitted_record") {
						row.grid_form.set_df_property(
							df.fieldname,
							"read_only",
							is_locked ? 1 : 0
						);
					}
				});
				row.grid_form.refresh();
			});
		}

		grid.refresh();
	});
}

function lock_submitted_child_rows(frm, table_fieldname) {
	const grid = frm.fields_dict[table_fieldname]?.grid;
	if (!grid || !grid.wrapper) return;

	function enforce_lock() {
		(grid.grid_rows || []).forEach((row) => {
			if (!row || !row.doc || !row.row) return;
			const $check = row.row.find(".grid-row-check");

			if (cint(row.doc.is_submitted_record)) {
				// LOCKED: block selection
				row._select_locked = true;
				row.select = function () {
					this.wrapper.removeClass("grid-row-selected");
					this.row.find(".grid-row-check").prop("checked", false);
					return false;
				};
				$check.prop("checked", false).prop("disabled", true).css({
					"pointer-events": "none",
					opacity: "0.3",
					cursor: "not-allowed",
				});
				row.wrapper.removeClass("grid-row-selected");
			} else if (row._select_locked) {
				// UNLOCKED: undo everything the lock did
				delete row.select; // falls back to the original prototype method
				row._select_locked = false;
				$check.prop("disabled", false).css({
					"pointer-events": "",
					opacity: "",
					cursor: "",
				});
			}
		});

		const valid_checked = grid.wrapper.find(".grid-row-check:checked:not(:disabled)").length;
		if (valid_checked === 0) {
			grid.wrapper.find(".grid-delete-row").hide();
		}
	}

	// Always point to the latest closure (avoids stale/stacked handlers)
	grid._enforce_lock = enforce_lock;

	grid.wrapper
		.off("change.lock_header")
		.on("change.lock_header", ".grid-header .grid-row-check", function () {
			setTimeout(() => grid._enforce_lock && grid._enforce_lock(), 0);
		});

	// Patch grid.refresh only ONCE (the old code wrapped it again on every refresh)
	if (!grid._lock_refresh_patched) {
		grid._lock_refresh_patched = true;
		const original_refresh = grid.refresh.bind(grid);
		grid.refresh = function () {
			original_refresh.apply(grid, arguments);
			grid._enforce_lock && grid._enforce_lock();
		};
	}

	enforce_lock();
}

// Fetch the transporter from the Vehicle master (works for outsourced AND internal vehicles,
// including a vehicle that was just created from the waybill).
function fetch_transporter_from_vehicle(frm) {
	if (!frm.doc.vehicle || frm.doc.transporter) return;
	const vehicle = frm.doc.vehicle;

	frappe.db.get_value("Vehicle", vehicle, "custom_transporter").then((r) => {
		const transporter = r?.message?.custom_transporter;
		// Bail if the user changed things while the request was in flight
		if (!transporter || frm.doc.vehicle !== vehicle || frm.doc.transporter) return;
		frm.set_value("transporter", transporter);
	});
}

// Looks up driver / vehicle / transporter for an outsourced waybill.
// Server priority: 1) Fleet Outsource Transport Import, 2) previous outsourced waybill
// (the more recent one wins; on the same date the import wins).
// `on_done` runs once the lookup is finished, whether or not anything was found.
function sync_outsource_fleet_reference(frm, source_field, on_done) {
	const done = () => {
		if (typeof on_done === "function") on_done();
	};

	frappe.call({
		method: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_previous_outsource_fleet_by_reference",
		args: {
			vehicle: source_field === "vehicle" ? frm.doc.vehicle : null,
			driver: source_field === "driver" ? frm.doc.driver : null,
			current_waybill: frm.doc.name || "",
		},
		callback: function (r) {
			const data = (r && r.message) || {};
			if (!data.vehicle && !data.driver && !data.transporter) {
				done();
				return;
			}

			const updates = {};
			if (source_field === "vehicle" && data.driver && !frm.doc.driver) {
				updates.driver = data.driver;
			}
			if (source_field === "driver" && data.vehicle && !frm.doc.vehicle) {
				updates.vehicle = data.vehicle;
			}
			if (data.transporter && !frm.doc.transporter) {
				updates.transporter = data.transporter;
			}

			if (!Object.keys(updates).length) {
				done();
				return;
			}

			frm._fleeto_syncing_fleet = true;
			frm.set_value(updates).then(() => {
				frm._fleeto_syncing_fleet = false;
				set_fleet_queries(frm);
				frappe.show_alert(
					{
						message: __("Fleet details taken from {0} {1}", [
							__(data.source || ""),
							data.source_name || "",
						]),
						indicator: "blue",
					},
					5
				);
				done();
			});
		},
		error: function () {
			done();
		},
	});
}

function execute_round_trip_conversion(frm, cdt, cdn, row) {
	frappe.call({
		method: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_or_create_reverse_route",
		args: {
			project_name: frm.doc.custom_booking_project || frm.doc.project,
			row_data: row,
		},
		freeze: true,
		freeze_message: __("Setting up return route..."),
		callback: function (r) {
			if (!r.exc && r.message && r.message.status === "success") {
				const row_payload = r.message.row;
				const table_field = row.parentfield || "route_details";

				// 1. Reset current row from RoundTrip -> OneWay
				row._is_updating_type = true;
				frappe.model.set_value(cdt, cdn, "route_type", "OneWay");

				// 2. Backfill metrics if original row was missing them
				if (!row.km && row_payload.km) {
					frappe.model.set_value(cdt, cdn, "km", row_payload.km);
					frappe.model.set_value(cdt, cdn, "fuel_average", row_payload.fuel_average);
					frappe.model.set_value(cdt, cdn, "diesel_liters", row_payload.diesel_liters);
					frappe.model.set_value(cdt, cdn, "diesel_price", row_payload.diesel_price);
					frappe.model.set_value(cdt, cdn, "diesel_amount", row_payload.diesel_amount);
					frappe.model.set_value(cdt, cdn, "trip_amount", row_payload.trip_amount);
					frappe.model.set_value(cdt, cdn, "required_time", row_payload.required_time);
				}

				// 3. Append the return leg directly into the route table
				frm.add_child(table_field, row_payload);

				// 4. Refresh grid and mark document dirty
				frm.refresh_field(table_field);
				frm.dirty();

				// 5. Navigate to the last page so the new row is visible
				const grid = frm.fields_dict[table_field]?.grid;
				if (grid && grid.grid_pagination) {
					grid.grid_pagination.go_to_last_page_to_show_new_row();
				}

				frappe.show_alert(
					{
						message: __("Added return leg: <b>{0}</b>", [row_payload.project_route]),
						indicator: "green",
					},
					4
				);
			} else {
				// If call failed, revert back to OneWay
				row._is_updating_type = true;
				frappe.model.set_value(cdt, cdn, "route_type", "OneWay");
			}
		},
	});
}

function show_so_details_modal(frm, so_name, on_select_callback) {
	frappe.model.with_doc("Sales Order", so_name, function () {
		let so = frappe.get_doc("Sales Order", so_name);
		if (!so) return;

		// Container rows
		let containers_html =
			(so.custom_containers || [])
				.map(
					(c, i) => `
			<tr>
				<td style="padding: 4px 8px;">${i + 1}</td>
				<td style="padding: 4px 8px;"><strong>${c.container_number || "-"}</strong></td>
				<td style="padding: 4px 8px;">${c.container_type || "-"}</td>
				<td style="padding: 4px 8px;">${c.container_seal || "-"}</td>
				<td style="padding: 4px 8px;">${c.container_weight || 0} kg</td>
			</tr>
		`
				)
				.join("") ||
			'<tr><td colspan="5" class="text-muted text-center py-2">No Containers</td></tr>';

		// Route rows
		let routes_html =
			(so.custom_route_details || [])
				.map(
					(r, i) => `
			<tr>
				<td style="padding: 4px 8px;">${i + 1}</td>
				<td style="padding: 4px 8px;">${r.activity || "-"}</td>
				<td style="padding: 4px 8px;">${r.loading || "-"} &rarr; ${r.off_loading || "-"}</td>
				<td style="padding: 4px 8px;">${r.route_type || "-"}</td>
				<td style="padding: 4px 8px; text-align: right;">${format_currency(r.trip_amount || 0)}</td>
			</tr>
		`
				)
				.join("") ||
			'<tr><td colspan="5" class="text-muted text-center py-2">No Routes</td></tr>';

		let content = `
			<div style="font-size: 12.5px;">
				<div class="row" style="margin-bottom: 12px;">
					<div class="col-xs-6 col-sm-4"><strong>Customer:</strong> ${frappe.utils.escape_html(
						so.customer || "-"
					)}</div>
					<div class="col-xs-6 col-sm-4"><strong>Project:</strong> ${frappe.utils.escape_html(
						so.custom_project_name || so.custom_booking_project || "-"
					)}</div>
					<div class="col-xs-6 col-sm-4"><strong>Operation:</strong> <span class="badge badge-info">${frappe.utils.escape_html(
						so.custom_operation_type || "-"
					)}</span></div>
					<div class="col-xs-6 col-sm-4 mt-2"><strong>Booking / Order:</strong> ${frappe.utils.escape_html(
						so.custom_order_number_or_cro_number || "-"
					)}</div>
					<div class="col-xs-6 col-sm-4 mt-2"><strong>CRO Number:</strong> ${frappe.utils.escape_html(
						so.custom_cro_number || "-"
					)}</div>
				</div>

				<h6 class="text-muted font-weight-bold" style="margin-top: 15px; margin-bottom: 6px;">CONTAINERS (${
					(so.custom_containers || []).length
				})</h6>
				<div style="max-height: 140px; overflow-y: auto; border: 1px solid var(--border-color, #e2e8f0); border-radius: 4px;">
					<table class="table table-bordered table-condensed table-striped" style="margin-bottom: 0; font-size: 11.5px;">
						<thead>
							<tr class="text-muted">
								<th style="width: 30px; padding: 4px 8px;">#</th>
								<th style="padding: 4px 8px;">Container No</th>
								<th style="padding: 4px 8px;">Type</th>
								<th style="padding: 4px 8px;">Seal</th>
								<th style="padding: 4px 8px;">Weight</th>
							</tr>
						</thead>
						<tbody>${containers_html}</tbody>
					</table>
				</div>

				<h6 class="text-muted font-weight-bold" style="margin-top: 15px; margin-bottom: 6px;">ROUTES (${
					(so.custom_route_details || []).length
				})</h6>
				<div style="max-height: 140px; overflow-y: auto; border: 1px solid var(--border-color, #e2e8f0); border-radius: 4px;">
					<table class="table table-bordered table-condensed table-striped" style="margin-bottom: 0; font-size: 11.5px;">
						<thead>
							<tr class="text-muted">
								<th style="width: 30px; padding: 4px 8px;">#</th>
								<th style="padding: 4px 8px;">Activity</th>
								<th style="padding: 4px 8px;">Route</th>
								<th style="padding: 4px 8px;">Type</th>
								<th style="padding: 4px 8px; text-align: right;">Amount</th>
							</tr>
						</thead>
						<tbody>${routes_html}</tbody>
					</table>
				</div>
			</div>
		`;

		let dialog = new frappe.ui.Dialog({
			title: __("Project Booking Details: {0}", [so_name]),
			fields: [{ fieldtype: "HTML", fieldname: "details_html", options: content }],
			primary_action_label: __("Load into Form"),
			primary_action: function () {
				dialog.hide();
				if (typeof on_select_callback === "function") {
					on_select_callback(so_name, so.custom_order_number_or_cro_number);
				}
			},
		});

		dialog.show();
	});
}

function set_yard_options(frm, fieldname = "yard") {
	frappe.call({
		method: "frappe.client.get_list",
		args: {
			doctype: "Yard",
			fields: ["name"],
			limit_page_length: 0,
			order_by: "name asc",
		},
		callback: function (r) {
			if (r && r.message) {
				// Prepend an empty string so the field can be blank/cleared
				const options = [""].concat(r.message.map((row) => row.name));

				// Apply options to the DocField property
				frm.set_df_property(fieldname, "options", options.join("\n"));
				frm.refresh_field(fieldname);
			}
		},
	});
}

function setPostSubmitFieldPermission(frm, fieldname, allowedRole) {
	if (frm.doc.docstatus === 1) {
		const canEdit = frappe.user.has_role(allowedRole);
		frm.set_df_property(fieldname, "read_only", canEdit ? 0 : 1);
		frm.refresh_field(fieldname);
	}
}

function set_status_indicator(frm) {
	if (frm.is_new() || !frm.page) return;
	if (frm.is_dirty()) return; // let Frappe show "Not Saved"

	let status = (frm.doc.status || "Create").trim();
	if (frm.doc.docstatus === 2) status = "Canceled";

	frm.page.set_indicator(__(status), PWB_STATUS_COLORS[status] || "gray");
}

// ---------------- Booking routes (Sales Order > custom_route_details) ----------------
function load_booking_routes(frm, callback, force) {
	const booking = frm.doc.booking_number;

	if (!booking) {
		frm._booking_routes = [];
		frm._booking_routes_for = "";
		callback && callback();
		return;
	}

	if (!force && frm._booking_routes_for === booking) {
		callback && callback();
		return;
	}

	frappe.call({
		method: "fleeto.fleeto.doctype.project_waybill.project_waybill.get_booking_routes",
		args: { booking_number: booking },
		callback(r) {
			frm._booking_routes = r.message || [];
			frm._booking_routes_for = booking;
			callback && callback();
		},
		error() {
			frm._booking_routes = [];
			callback && callback();
		},
	});
}

function apply_empty_activity_booking_route(frm, row) {
	if (!frm.doc.booking_number || !(frm._booking_routes || []).length || !row) {
		return false;
	}
	const matches = (frm._booking_routes || []).filter(
		(r) => !(r.activity || "").trim()
	);
	if (!matches.length) {
		return false;
	}
	const same_route = matches.find(
		(r) => (r.project_route || "") === (row.route_master || "")
	);
	const used = new Set(
		(frm.doc.route_details || [])
			.filter((r) => r.name !== row.name)
			.map((r) => (r.route_master || "").trim())
	);
	const src =
		same_route ||
		matches.find((m) => !used.has((m.project_route || "").trim())) ||
		matches[0];
	row.route_master = src.project_route || "";
	apply_booking_route_to_row(row, src);
	frm.refresh_field("route_details");
	update_row_tooltip(frm, row.name, row.activity);
	update_activity_options(frm);
	calculate_trip_totals_silent(frm, true);
	return true;
}

// If the same route appears twice on the booking (different activities),
// prefer the one whose activity is not already used in this table.
function pick_booking_route_row(frm, row) {
	const matches = (frm._booking_routes || []).filter(
		(r) => (r.project_route || "") === row.route_master
	);
	if (!matches.length) return null;

	const used = new Set(
		(frm.doc.route_details || [])
			.filter((r) => r.name !== row.name && r.route_master === row.route_master)
			.map((r) => (r.activity || "").trim().toUpperCase())
	);
	return matches.find((m) => !used.has((m.activity || "").trim().toUpperCase())) || matches[0];
}

function apply_booking_route_to_row(row, src) {
	row.route_name = src.route_name || src.project_route || "";
	row.activity = src.activity || "";
	row.loading = src.loading || "";
	row.off_loading = src.off_loading || "";
	row.route_type = src.route_type || "OneWay";
	row.required_time = flt(src.required_time);
	row.km = flt(src.km);
	row.fuel_average = flt(src.fuel_average);
	row.diesel_liters = flt(src.diesel_liters);
	row.diesel_price = flt(src.diesel_price);
	row.diesel_amount = flt(src.diesel_amount);
	row.trip_amount = flt(src.trip_amount);
}

// ---------------- Container change -> confirm Sales Order update + auto-save ----------------
function build_container_snapshot(frm) {
	frm._container_snapshot = {};
	(frm.doc.containers || []).forEach((c) => {
		if (!c.name || (c.name || "").startsWith("new-")) return;
		frm._container_snapshot[c.name] = {
			container_number: (c.container_number || "").trim(),
			container_type: c.container_type || "",
		};
	});
}

function revert_container_row(frm, cdt, cdn, snap) {
	frm.flags.reverting_container = true;
	return frappe.model
		.set_value(cdt, cdn, {
			container_number: snap.container_number,
			container_type: snap.container_type,
		})
		.then(() => {
			frm.flags.reverting_container = false;
			frm.refresh_field("containers");
		});
}

function confirm_container_change(frm, cdt, cdn) {
	if (frm.flags.reverting_container || frm._container_confirm_open) return;

	const row = locals[cdt][cdn];
	const booking = frm.doc.booking_number;
	if (!row || !booking) return;

	const snap = (frm._container_snapshot || {})[row.name];
	if (!snap || !snap.container_number) return; // new row / blank slot: handled by the normal save sync

	const new_no = (row.container_number || "").trim();
	const new_type = row.container_type || "";
	if (new_no === snap.container_number && new_type === snap.container_type) return;

	if (!new_no) {
		frappe.msgprint(__("Container Number cannot be empty."));
		revert_container_row(frm, cdt, cdn, snap);
		return;
	}

	const changes = [];
	if (new_no !== snap.container_number) {
		changes.push(
			__("Container Number: <b>{0}</b> &rarr; <b>{1}</b>", [snap.container_number, new_no])
		);
	}
	if (new_type !== snap.container_type) {
		changes.push(
			__("Container Type: <b>{0}</b> &rarr; <b>{1}</b>", [
				snap.container_type || "-",
				new_type || "-",
			])
		);
	}

	frm._container_confirm_open = true;
	frappe.confirm(
		__(
			"Update this container in Project Booking <b>{0}</b> as well?<br><br>{1}<br><br>The Waybill will be saved.",
			[booking, changes.join("<br>")]
		),
		() => {
			frm._container_confirm_open = false;
			frappe.call({
				method: "fleeto.fleeto.doctype.project_waybill.project_waybill.update_sales_order_container",
				args: {
					booking_number: booking,
					old_number: snap.container_number,
					new_number: new_no,
					new_type: new_type,
				},
				freeze: true,
				freeze_message: __("Updating Project Booking..."),
				callback(r) {
					if (r.message && r.message.status === "success") {
						frm._container_snapshot[row.name] = {
							container_number: new_no,
							container_type: new_type,
						};
						frappe.show_alert(
							{
								message: __("Project Booking {0} updated.", [booking]),
								indicator: "green",
							},
							4
						);
						auto_save_waybill(frm); // save the Waybill right after the booking is updated
					} else {
						revert_container_row(frm, cdt, cdn, snap);
					}
				},
				error() {
					revert_container_row(frm, cdt, cdn, snap);
				},
			});
		},
		() => {
			// "No": keep Waybill and Sales Order consistent by reverting the edit
			frm._container_confirm_open = false;
			revert_container_row(frm, cdt, cdn, snap);
		}
	);
}

// Any "Damage ..." activity (Collection / Delivery / Return / Repair)
function is_damage_activity(activity) {
	return (activity || "").trim().startsWith("Damage");
}
