frappe.ui.form.on("Project", {
	onload(frm) {
		setup_project_route_queries(frm);
	},

	refresh(frm) {
		setup_project_route_queries(frm);

		if (frm.fields_dict.custom_assigned_trucks?.grid) {
			frm.fields_dict.custom_assigned_trucks.grid.wrapper.find(".grid-add-row").hide();
			frm.set_df_property("custom_assigned_trucks", "cannot_add_rows", true);
		}

		if (frm.is_new()) {
			return;
		}

		const viewLabel = __("View Fleet Truck Driver Assignments");
		const createLabel = __("Fleet Truck Driver Assign");

		frm.remove_custom_button(viewLabel, __("View"));
		frm.remove_custom_button(createLabel, __("Create"));

		frm.add_custom_button(
			viewLabel,
			() => {
				frappe.set_route("List", "Fleet Truck Driver Assign", { project: frm.doc.name });
			},
			__("View")
		);

		if (frm.doc.docstatus === 1) {
			frm.add_custom_button(
				createLabel,
				() => {
					frappe.model.open_mapped_doc({
						method: "fleeto.api.truck_driver_assign.create_truck_driver_assign_from_project",
						frm,
					});
				},
				__("Create")
			);
		}

		render_operations_route_details(frm);
	},
});

frappe.ui.form.on("Fleet Route", {
	transport_route(frm, cdt, cdn) {
		validate_unique_project_transport_route(frm, cdt, cdn);
	},
	km(frm, cdt, cdn) {
		calculate_project_route_row_fuel(frm, cdt, cdn);
	},
	fuel_average(frm, cdt, cdn) {
		calculate_project_route_row_fuel(frm, cdt, cdn);
	},
	diesel_price(frm, cdt, cdn) {
		calculate_project_route_row_fuel(frm, cdt, cdn);
	},
});

function setup_project_route_queries(frm) {
	frm.set_query("transport_route", "custom_fleeto_project_routes", () => ({
		query: "fleeto.api.project_route.global_transport_route_query",
		filters: {
			project: frm.doc.name || "",
		},
	}));
}

function validate_unique_project_transport_route(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	const transport_route = (row.transport_route || "").trim();
	if (!transport_route) {
		return;
	}

	const duplicates = (frm.doc.custom_fleeto_project_routes || []).filter(
		(item) => (item.transport_route || "").trim() === transport_route && item.name !== row.name
	);
	if (duplicates.length) {
		frappe.msgprint(__("This route is already configured on this project."));
		frappe.model.set_value(cdt, cdn, "transport_route", "");
	}
}

function calculate_project_route_row_fuel(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	fleeto.route_fuel_calc.calculate_row(row);
	frm.refresh_field("custom_fleeto_project_routes");
}

frappe.ui.form.on('Operations Table', {
    operation_template: function(frm, cdt, cdn) {
        let row = locals[cdt][cdn];

        if (!row.operation_template) {
            render_operations_route_details(frm);
            return;
        }

        // 1. Fetch the full Operation Template document
        frappe.db.get_doc('Operation Template', row.operation_template).then(template_doc => {
            const template_routes = (template_doc.routes || []).map(r => r.route_name).filter(Boolean);

            // 2. Collect existing transport routes from custom_fleeto_project_routes
            const project_routes = (frm.doc.custom_fleeto_project_routes || [])
                .map(r => r.transport_route)
                .filter(Boolean);

            // 3. Find routes in the template that are NOT in the project routes
            const missing_routes = template_routes.filter(r => !project_routes.includes(r));

            if (missing_routes.length > 0) {
                // Clear the invalid row selection
                frappe.model.set_value(cdt, cdn, 'operation_template', null);

                // Notify the user
                frappe.msgprint({
                    title: __('Route Not Available'),
                    indicator: 'red',
                    message: __(
                        `The selected Operation Template <b>${template_doc.title || template_doc.name}</b> contains routes that are not configured in Project Routes:<br><br>
                        <b>Missing Route(s):</b><br>
                        <ul>${missing_routes.map(r => `<li><b>${r}</b></li>`).join('')}</ul>
                        Please add these routes under Project Routes first.`
                    )
                });
            }

            // 4. Update the HTML preview
            render_operations_route_details(frm);
        });
    },

    custom_operations_remove: function(frm) {
        render_operations_route_details(frm);
    }
});

frappe.ui.form.on('Your Parent DocType', {
    refresh: function(frm) {
        render_operations_route_details(frm);
    },
    validate: function(frm) {
        // Optional safety check before saving
        return validate_all_operation_templates(frm);
    }
});

function validate_all_operation_templates(frm) {
    const rows = frm.doc.custom_operations || [];
    const template_names = rows.map(r => r.operation_template).filter(Boolean);

    if (template_names.length === 0) return;

    const project_routes = (frm.doc.custom_fleeto_project_routes || [])
        .map(r => r.transport_route)
        .filter(Boolean);

    const promises = template_names.map(name => frappe.db.get_doc('Operation Template', name));

    return Promise.all(promises).then(docs => {
        for (let doc of docs) {
            const template_routes = (doc.routes || []).map(r => r.route_name).filter(Boolean);
            const missing = template_routes.filter(r => !project_routes.includes(r));

            if (missing.length > 0) {
                frappe.throw({
                    title: __('Route Validation Failed'),
                    message: `Operation Template <b>${doc.title || doc.name}</b> contains routes not present in Project Routes: <b>${missing.join(', ')}</b>`
                });
            }
        }
    });
}

function render_operations_route_details(frm) {
    const rows = frm.doc.custom_operations || [];
    const template_names = rows
        .map(r => r.operation_template)
        .filter(Boolean);

    if (template_names.length === 0) {
        const emptyStateHtml = `
            <div style="border: 1px dashed var(--border-color); border-radius: 4px; padding: 8px; text-align: center; background: var(--bg-light-gray); font-size: 11px; color: var(--text-muted);">
                <span>🗺️ No Operation Template selected.</span>
            </div>
        `;
        frm.set_df_property('custom_operations_route_details', 'options', emptyStateHtml);
        frm.refresh_field('custom_operations_route_details');
        return;
    }

    const promises = template_names.map(name => frappe.db.get_doc('Operation Template', name));
    
    Promise.all(promises).then(docs => {
        let html = `<div style="display: flex; flex-direction: column; gap: 8px;">`;

        docs.forEach(doc => {
            const routeRows = (doc.routes || []).map((route, index) => {
                let typeBadge = 'background: rgba(108, 117, 125, 0.12); color: var(--text-color);';
                if (route.route_type === 'RoundTrip') typeBadge = 'background: rgba(13, 110, 253, 0.12); color: #0d6efd;';
                if (route.route_type === 'BackLoad') typeBadge = 'background: rgba(25, 135, 84, 0.12); color: #198754;';
                if (route.route_type === 'OneWay') typeBadge = 'background: rgba(255, 193, 7, 0.15); color: #b58105;';

                return `
                    <tr style="border-bottom: 1px solid var(--border-color); font-size: 11px;">
                        <td style="padding: 4px 8px; font-weight: 500; color: var(--text-color);">
                            <span style="display: inline-block; width: 14px; height: 14px; line-height: 14px; text-align: center; border-radius: 50%; background: var(--bg-gray); font-size: 9px; margin-right: 4px; color: var(--text-muted);">
                                ${index + 1}
                            </span>
                            ${route.route_name || '-'}
                        </td>
                        <td style="padding: 4px 8px; color: var(--text-color);">
                            <span style="color: #198754; font-size: 9px; vertical-align: middle;">●</span> ${route.loading || '-'}
                        </td>
                        <td style="padding: 4px 8px; color: var(--text-color);">
                            <span style="color: #dc3545; font-size: 9px; vertical-align: middle;">●</span> ${route.off_loading || '-'}
                        </td>
                        <td style="padding: 4px 8px;">
                            <span style="display: inline-block; padding: 1px 5px; border-radius: 3px; font-size: 10px; font-weight: 500; line-height: 1.2; ${typeBadge}">
                                ${route.route_type || '-'}
                            </span>
                        </td>
                        <td style="padding: 4px 8px; color: var(--text-muted); font-size: 10px;">
                            ${route.route_region || '-'}
                        </td>
                        <td style="padding: 4px 8px;">
                            <span style="display: inline-block; padding: 1px 5px; border-radius: 3px; font-size: 10px; background: var(--bg-gray); color: var(--text-color); line-height: 1.2;">
                                ${route.activity || '-'}
                            </span>
                        </td>
                    </tr>
                `;
            }).join('');

            html += `
                <div style="border: 1px solid var(--border-color); border-radius: 5px; background: var(--card-bg); overflow: hidden;">
                    <div style="padding: 4px 8px; background: var(--bg-light-gray); border-bottom: 1px solid var(--border-color); display: flex; align-items: center; justify-content: space-between;">
                        <span style="font-weight: 600; font-size: 11px; color: var(--text-color);">📋 ${doc.title || doc.name}</span>
                        <span style="font-size: 10px; padding: 1px 5px; border-radius: 3px; background: var(--bg-gray); color: var(--text-muted);">
                            ${(doc.routes || []).length} stage${(doc.routes || []).length === 1 ? '' : 's'}
                        </span>
                    </div>

                    <div style="overflow-x: auto;">
                        <table style="width: 100%; border-collapse: collapse; text-align: left;">
                            <thead>
                                <tr style="background: var(--bg-color); border-bottom: 1px solid var(--border-color); font-size: 10px; text-transform: uppercase; letter-spacing: 0.3px; color: var(--text-muted);">
                                    <th style="padding: 3px 8px; font-weight: 600;">Route</th>
                                    <th style="padding: 3px 8px; font-weight: 600;">Loading</th>
                                    <th style="padding: 3px 8px; font-weight: 600;">Off Loading</th>
                                    <th style="padding: 3px 8px; font-weight: 600;">Type</th>
                                    <th style="padding: 3px 8px; font-weight: 600;">Region</th>
                                    <th style="padding: 3px 8px; font-weight: 600;">Activity</th>
                                </tr>
                            </thead>
                            <tbody>
                                ${routeRows || `<tr><td colspan="6" style="padding: 6px; text-align: center; color: var(--text-muted); font-size: 10px;">No routes linked.</td></tr>`}
                            </tbody>
                        </table>
                    </div>
                </div>
            `;
        });

        html += `</div>`;

        frm.set_df_property('custom_operations_route_details', 'options', html);
        frm.refresh_field('custom_operations_route_details');
    });
}