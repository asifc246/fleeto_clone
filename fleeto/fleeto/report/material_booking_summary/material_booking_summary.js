// /* =====================================================================
//  * Material Booking Summary - Report JS
//  * Includes:
//  *  - Master flags cache with custom_require_material_in_before_out
//  *  - Driver Iqama, Phone & In/Out Transporter Telemetry
//  *  - In-memory TTL caches for fleet & Sales Order metadata
//  *  - Debounced + de-duplicated fleet change handlers
//  *  - Parallel fetching for waybills, pending data, and master flags
//  * ===================================================================== */

// const MBS_CACHE_TTL = 60 * 1000;
// const MBS_SO_TTL = 30 * 1000;

// const _mbs_flags_cache = new Map();
// const _mbs_fleet_cache = new Map();
// const _mbs_so_cache = new Map();

// function mbs_cache_get(map, key, ttl) {
//     const hit = map.get(key);
//     if (hit && Date.now() - hit.ts < ttl) return hit.value;
//     if (hit) map.delete(key);
//     return null;
// }

// function mbs_cache_set(map, key, value) {
//     map.set(key, { ts: Date.now(), value: value });
//     return value;
// }

// frappe.query_reports["Material Booking Summary"] = {
//     filters: [
//         {
//             fieldname: "from_date",
//             label: __("From Date"),
//             fieldtype: "Date",
//             "default": frappe.datetime.month_start()
//         },
//         {
//             fieldname: "to_date",
//             label: __("To Date"),
//             fieldtype: "Date",
//             "default": frappe.datetime.get_today()
//         },
//         {
//             fieldname: "project",
//             label: __("Project"),
//             fieldtype: "Link",
//             options: "Project",
//             default: "PROJ-0011"
//         },
//         {
//             fieldname: "sales_order",
//             label: __("Sales Order"),
//             fieldtype: "Link",
//             options: "Sales Order",
//             get_query: () => {
//                 const project = frappe.query_report.get_filter_value("project");
//                 if (project) {
//                     return {
//                         filters: {
//                             custom_booking_project: project
//                         }
//                     };
//                 }
//                 return {};
//             }
//         },
//         {
//             fieldname: "custom_order_number_or_cro_number",
//             label: __("Order / CRO No"),
//             fieldtype: "Data"
//         },
//         {
//             fieldname: "custom_shipment_number",
//             label: __("Shipment Number"),
//             fieldtype: "Data"
//         },
//         {
//             fieldname: "custom_delivery_number",
//             label: __("Sales Order Number"),
//             fieldtype: "Data"
//         },
//         {
//             fieldname: "customer",
//             label: __("Customer"),
//             fieldtype: "Link",
//             options: "Customer"
//         }
//     ],

//     formatter: function(value, row, column, data, default_formatter) {
//         if (column.fieldname === "sales_order_display" && data && data.sales_order_display) {
//             return data.sales_order_display;
//         }

//         if (column.fieldname === "action_btns" && data && data.action_btns) {
//             return data.action_btns;
//         }

//         value = default_formatter(value, row, column, data);

//         const text_override_fields = [
//             "waybill_in", "waybill_out", 
//             "driver_in", "driver_out", 
//             "vehicle_in", "vehicle_out",
//             "driver_iqama_in", "driver_iqama_out",
//             "driver_phone_in", "driver_phone_out",
//             "transporter_in", "transporter_out"
//         ];

//         if (text_override_fields.includes(column.fieldname) && data && data[column.fieldname]) {
//             return data[column.fieldname];
//         }

//         if (column.fieldname === "operation_activity_in" && data && data.operation_activity_in) {
//             return `<span class="badge badge-info">${data.operation_activity_in}</span>`;
//         }

//         if (column.fieldname === "operation_activity_out" && data && data.operation_activity_out) {
//             return `<span class="badge badge-primary">${data.operation_activity_out}</span>`;
//         }

//         if (["in_status", "out_status"].includes(column.fieldname) && data && data[column.fieldname]) {
//             if (data[column.fieldname] === "Completed") {
//                 return `<span class="indicator-pill green">${__("Completed")}</span>`;
//             } else if (data[column.fieldname] === "Pending") {
//                 return `<span class="indicator-pill orange">${__("Pending")}</span>`;
//             }
//         }

//         if (["in_balance_qty", "out_balance_qty"].includes(column.fieldname) && data && data[column.fieldname] !== null && data[column.fieldname] !== undefined) {
//             const num = parseInt(data[column.fieldname]);
//             if (num > 0) {
//                 return `<span style="color: #d97706; font-weight: 700;">${num}</span>`;
//             } else {
//                 return `<span style="color: #16a34a; font-weight: 600;">0</span>`;
//             }
//         }

//         if (["in_completed_qty", "out_completed_qty"].includes(column.fieldname) && data && data[column.fieldname] !== null && data[column.fieldname] !== undefined) {
//             return `<span style="color: #2563eb; font-weight: 700;">${data[column.fieldname]}</span>`;
//         }

//         return value;
//     },

//     onload: function(report) {

//         if (!$("#booking_interactive_dashboard_container").length) {
//             $(report.page.main).find(".report-wrapper").before(`
//                 <div id="booking_interactive_dashboard_container" style="padding: 12px 15px 0 15px;"></div>
//             `);
//         }

//         // =====================================================================
//         // CUSTOM EXCEL EXPORT BUTTON
//         // =====================================================================
//         report.page.add_inner_button(__("Excel Export"), function() {
//             const filters = report.get_values();
            
//             // Build direct download URL passing all active filters
//             // Note: Update the module path below to match your app structure
//             const method = "fleeto.fleeto.report.material_booking_summary.material_booking_summary.export_custom_excel";
//             const download_url = `/api/method/${method}?filters=${encodeURIComponent(JSON.stringify(filters))}`;

//             // Trigger file download
//             window.open(download_url, "_blank");
//         }, __("Export"));

//         report.page.add_inner_button(__("Excel Export Requested"), function() {
//             const filters = report.get_values();
//             const method = "fleeto.fleeto.report.material_booking_summary.material_booking_summary.export_template_excel";
//             const download_url = `/api/method/${method}?filters=${encodeURIComponent(JSON.stringify(filters))}`;
//             window.open(download_url, "_blank");
//         }, __("Export"));

//         _mbs_fleet_cache.clear();
//         _mbs_so_cache.clear();


//         if (!$("#booking_interactive_dashboard_container").length) {
//             $(report.page.main).find(".report-wrapper").before(`
//                 <div id="booking_interactive_dashboard_container" style="padding: 12px 15px 0 15px;"></div>
//             `);
//         }

//         _mbs_fleet_cache.clear();
//         _mbs_so_cache.clear();

//         $(document).off("click.select_dashboard_row").on("click.select_dashboard_row", ".dt-row", function(e) {
//             if ($(e.target).closest(".dispatch-booking-btn, .btn-view-dashboard-row, a").length) return;

//             const row_idx = $(this).data("row-index");
//             if (row_idx !== undefined && report.data && report.data[row_idx]) {
//                 $(".dt-row").removeClass("row-selected-active");
//                 $(this).addClass("row-selected-active");

//                 let selected_so = report.data[row_idx].sales_order || report.data[row_idx]._parent_so;
//                 if (!selected_so) {
//                     for (let i = row_idx; i >= 0; i--) {
//                         if (report.data[i].sales_order) {
//                             selected_so = report.data[i].sales_order;
//                             break;
//                         }
//                     }
//                 }
//                 if (selected_so) {
//                     report._active_dashboard_so = selected_so;
//                     load_and_render_booking_dashboard(selected_so, report);
//                 }
//             }
//         });

//         $(document).off("click.view_dashboard_row").on("click.view_dashboard_row", ".btn-view-dashboard-row", function(e) {
//             e.preventDefault();
//             e.stopPropagation();

//             const order_name = $(this).data("order");
//             if (order_name) {
//                 const $row = $(this).closest(".dt-row");
//                 $(".dt-row").removeClass("row-selected-active");
//                 $row.addClass("row-selected-active");

//                 report._active_dashboard_so = order_name;
//                 load_and_render_booking_dashboard(order_name, report);
//                 $('html, body').animate({
//                     scrollTop: $("#booking_interactive_dashboard_container").offset().top - 80
//                 }, 300);
//             }
//         });

//         $(document).off("click.dispatch_booking").on("click.dispatch_booking", ".dispatch-booking-btn", function(e) {
//             e.preventDefault();
//             e.stopPropagation();
//             const btn = $(this);
//             const order_name = btn.data("order");
//             const movement = btn.data("movement") || "Material-In";
//             const unique_name = btn.data("unique-name") || "";
//             const has_any_waybill = parseInt(btn.data("has-any-waybill") || 0) === 1;

//             const in_driver = btn.data("in-driver") || "";
//             const in_driver_name = btn.data("in-driver-name") || "";
//             const in_vehicle = btn.data("in-vehicle") || "";
//             const in_transporter = btn.data("in-transporter") || "";

//             open_dynamic_waybill_modal(order_name, movement, unique_name, {
//                 has_any_waybill: has_any_waybill,
//                 in_driver: in_driver,
//                 in_driver_name: in_driver_name,
//                 in_vehicle: in_vehicle,
//                 in_transporter: in_transporter
//             }, report);
//         });
//     },

//     after_datatable_render: function() {
//         const report = frappe.query_report;
//         if (!report) return;

//         if (report.data && report.data.length > 0) {
//             const active_so = report._active_dashboard_so;
//             const so_still_exists = active_so && report.data.some(d => d.sales_order === active_so || d._parent_so === active_so);

//             if (active_so && so_still_exists) {
//                 load_and_render_booking_dashboard(active_so, report);
//             } else {
//                 report._active_dashboard_so = null;
//                 render_global_summary_dashboard(report);
//             }
//         } else {
//             report._active_dashboard_so = null;
//             $("#booking_interactive_dashboard_container").html(`
//                 <div style="background: #ffffff; border: 1px dashed #cbd5e1; border-radius: 8px; padding: 24px; text-align: center; color: #64748b; margin-bottom: 14px;">
//                     <i class="fa fa-filter" style="font-size: 24px; margin-bottom: 8px; opacity: 0.5;"></i>
//                     <p style="margin: 0; font-size: 13px; font-weight: 600;">${__("No bookings match the selected filters.")}</p>
//                 </div>
//             `);
//         }
//     }
// };

// /**
//  * DEFAULT VIEW: Renders all Sales Orders combined
//  */
// function render_global_summary_dashboard(report) {
//     const container = $("#booking_interactive_dashboard_container");
//     if (!container.length || !report.data || !report.data.length) return;

//     let total_est = 0;
//     let total_in_done = 0;
//     let total_out_done = 0;
//     let total_bal = 0;
//     let total_weight = 0;
//     let total_pallets = 0;

//     const orders_map = new Map();
//     const unique_customers = new Set();
//     const unique_projects = new Set();

//     report.data.forEach(r => {
//         const so_id = r.sales_order || r._parent_so;
//         if (!so_id) return;

//         total_weight += flt(r.qty || 0);
//         total_pallets += flt(r.pallet_qty || 0);

//         if (r.project_name && r.project_name !== "-") unique_projects.add(r.project_name);
//         if (r.material_customer_name && r.material_customer_name !== "-") unique_customers.add(r.material_customer_name);

//         if (!orders_map.has(so_id)) {
//             orders_map.set(so_id, {
//                 so_name: so_id,
//                 project: r.project_name || "-",
//                 customer: r.material_customer_name || "-",
//                 booking_date: r.booking_date || "-",
//                 est: cint(r.in_est_qty || 1),
//                 in_done: cint(r.in_completed_qty || 0),
//                 out_done: cint(r.out_completed_qty || 0),
//                 bal: cint(r.in_balance_qty || 0),
//                 materials: []
//             });
//             total_est += cint(r.in_est_qty || 1);
//             total_in_done += cint(r.in_completed_qty || 0);
//             total_out_done += cint(r.out_completed_qty || 0);
//             total_bal += cint(r.in_balance_qty || 0);
//         }

//         const match_in = (r.waybill_in || "").match(/app\/project-waybill\/([^'"]+)/);
//         const wb_in_id = match_in ? match_in[1] : "";

//         const match_out = (r.waybill_out || "").match(/app\/project-waybill\/([^'"]+)/);
//         const wb_out_id = match_out ? match_out[1] : "";

//         const op_in_str = (r.operation_activity_in || "").trim().toLowerCase();
//         const op_out_str = (r.operation_activity_out || "").trim().toLowerCase();

//         const is_direct = Boolean(
//             (wb_in_id && wb_out_id && wb_in_id === wb_out_id) &&
//             (op_in_str === "direct" || op_out_str === "direct")
//         );

//         orders_map.get(so_id).materials.push({
//             material: r.material || "General Cargo",
//             qty: flt(r.qty || 0),
//             pallet_qty: flt(r.pallet_qty || 0),
//             is_direct: is_direct,
//             direct_wb: r.waybill_in || r.waybill_out,
//             in_wb: r.waybill_in,
//             out_wb: r.waybill_out,
//             in_veh: r.vehicle_in || "-",
//             out_veh: r.vehicle_out || "-",
//             in_drv: r.driver_in || "-",
//             out_drv: r.driver_out || "-",
//             in_transporter: r.transporter_in || "-",
//             out_transporter: r.transporter_out || "-",
//             in_iqama: r.driver_iqama_in || "-",
//             out_iqama: r.driver_iqama_out || "-",
//             in_phone: r.driver_phone_in || "-",
//             out_phone: r.driver_phone_out || "-"
//         });
//     });

//     const in_pct = total_est > 0 ? Math.min(Math.round((total_in_done / total_est) * 100), 100) : 0;
//     const out_pct = total_est > 0 ? Math.min(Math.round((total_out_done / total_est) * 100), 100) : 0;
//     const total_pct = Math.round((in_pct + out_pct) / 2);

//     let all_orders_cards_html = "";
//     orders_map.forEach(ord => {
//         let mat_list_html = ord.materials.map((m, idx) => {
//             if (m.is_direct) {
//                 return `
//                     <div style="background: #faf5ff; border: 1px solid #e9d5ff; border-radius: 6px; padding: 6px 10px; margin-bottom: 5px; font-size: 11px;">
//                         <div style="display: flex; justify-content: space-between; align-items: center;">
//                             <strong>#${idx + 1} ${frappe.utils.escape_html(m.material)}</strong>
//                             <span class="badge" style="background: #7c3aed; color: #fff; font-size: 9px; padding: 2px 5px;">DIRECT</span>
//                         </div>
//                         <div style="color: #475569; margin-top: 3px;">
//                             Waybill: ${m.direct_wb || "-"} • Transporter: <strong>${frappe.utils.escape_html(m.in_transporter)}</strong><br>
//                             Truck: <strong>${frappe.utils.escape_html(m.in_veh)}</strong> • Driver: <strong>${frappe.utils.escape_html(m.in_drv)}</strong> 
//                             (${frappe.utils.escape_html(m.in_phone)} / Iqama: ${frappe.utils.escape_html(m.in_iqama)})
//                         </div>
//                     </div>
//                 `;
//             }
//             return `
//                 <div style="background: #ffffff; border: 1px solid #e2e8f0; border-radius: 6px; padding: 6px 10px; margin-bottom: 5px; font-size: 11px;">
//                     <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 3px;">
//                         <strong>#${idx + 1} ${frappe.utils.escape_html(m.material)}</strong>
//                         <span style="color: #64748b; font-size: 10px;">${format_number(m.qty)} KG • ${m.pallet_qty} P</span>
//                     </div>
//                     <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 4px; font-size: 10.5px;">
//                         <div style="background: #f0fdf4; padding: 4px 6px; border-radius: 4px; border: 1px solid #bbf7d0;">
//                             <span style="color: #166534; font-weight: 600;">In:</span> ${m.in_wb ? `${m.in_wb} (${m.in_veh})` : '<span class="text-muted">Pending</span>'}<br>
//                             ${m.in_wb ? `<small style="color: #475569;">Tr: ${frappe.utils.escape_html(m.in_transporter)} • ${frappe.utils.escape_html(m.in_drv)} (${frappe.utils.escape_html(m.in_phone)})</small>` : ''}
//                         </div>
//                         <div style="background: #eff6ff; padding: 4px 6px; border-radius: 4px; border: 1px solid #bfdbfe;">
//                             <span style="color: #1e40af; font-weight: 600;">Out:</span> ${m.out_wb ? `${m.out_wb} (${m.out_veh})` : '<span class="text-muted">Pending</span>'}<br>
//                             ${m.out_wb ? `<small style="color: #475569;">Tr: ${frappe.utils.escape_html(m.out_transporter)} • ${frappe.utils.escape_html(m.out_drv)} (${frappe.utils.escape_html(m.out_phone)})</small>` : ''}
//                         </div>
//                     </div>
//                 </div>
//             `;
//         }).join("");

//         all_orders_cards_html += `
//             <div style="background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px 12px; margin-bottom: 8px;">
//                 <div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #e2e8f0; padding-bottom: 5px; margin-bottom: 7px;">
//                     <div>
//                         <button class="btn btn-xs btn-info btn-view-dashboard-row" data-order="${ord.so_name}" style="padding: 1px 6px; font-size: 10px; font-weight: 700; margin-right: 5px;">
//                             <i class="fa fa-eye"></i> Focus
//                         </button>
//                         <strong style="font-size: 12px; color: #0f172a;">${ord.so_name}</strong>
//                         <span style="font-size: 11px; color: #64748b; margin-left: 4px;">(${ord.customer})</span>
//                     </div>
//                     <span style="font-size: 10.5px; font-weight: 600; color: #475569;">
//                         Done: ${ord.in_done} In / ${ord.out_done} Out of ${ord.est}
//                     </span>
//                 </div>
//                 ${mat_list_html}
//             </div>
//         `;
//     });

//     const html = `
//         <style>
//             .bd-card-box { background: #ffffff; border-radius: 8px; border: 1px solid #e2e8f0; box-shadow: 0 1px 3px rgba(0,0,0,0.03); }
//             .bd-stat-title { font-size: 11px; text-transform: uppercase; font-weight: 700; color: #64748b; letter-spacing: 0.5px; }
//             .bd-stat-value { font-size: 20px; font-weight: 800; color: #0f172a; margin-top: 2px; }
//             .bd-lbl { font-size: 11px; color: #64748b; font-weight: 600; }
//             .bd-val { font-size: 12px; color: #1e293b; font-weight: 600; }
//             .row-selected-active { background-color: #f0f7ff !important; outline: 1px solid #3b82f6; }
//         </style>

//         <div id="booking_dashboard_wrapper" style="margin-bottom: 14px;">
//             <div style="background: linear-gradient(135deg, #1e293b, #0f172a); color: #ffffff; border-radius: 10px; padding: 13px 18px; margin-bottom: 12px; box-shadow: 0 3px 10px rgba(15, 23, 42, 0.08);">
//                 <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;">
//                     <div>
//                         <div style="display: flex; align-items: center; gap: 8px;">
//                             <span class="badge badge-primary" style="font-size: 9.5px; padding: 2px 6px; border-radius: 4px; font-weight: 700;">FILTERED VIEW</span>
//                             <h4 style="margin: 0; font-size: 17px; font-weight: 800; color: #ffffff;">Operational Summary (${orders_map.size} Orders)</h4>
//                         </div>
//                         <div style="margin-top: 3px; font-size: 12px; color: #94a3b8;">
//                             <span>Active Projects: <strong>${Array.from(unique_projects).join(", ") || "-"}</strong></span>
//                         </div>
//                     </div>
//                 </div>
//             </div>

//             <div class="row" style="margin: 0 -5px 12px -5px;">
//                 <div class="col-md-3" style="padding: 0 5px;">
//                     <div class="bd-card-box" style="padding: 12px;">
//                         <div class="bd-stat-title">${__("Overall Dispatch Progress")}</div>
//                         <div class="bd-stat-value text-primary">${total_pct}%</div>
//                         <div class="progress" style="height: 6px; margin-top: 6px; border-radius: 3px; background: #f1f5f9;">
//                             <div class="progress-bar bg-primary" style="width: ${total_pct}%;"></div>
//                         </div>
//                         <div style="font-size: 10px; color: #64748b; margin-top: 5px;">${format_number(total_weight)} Total KG Across Orders</div>
//                     </div>
//                 </div>

//                 <div class="col-md-3" style="padding: 0 5px;">
//                     <div class="bd-card-box" style="padding: 12px;">
//                         <div class="bd-stat-title">${__("Total Planned Capacity")}</div>
//                         <div class="bd-stat-value">${total_est} <span style="font-size: 12px; font-weight: 500; color: #64748b;">Loads / Trucks</span></div>
//                         <div style="font-size: 10.5px; color: #64748b; margin-top: 10px;">Orders: <strong>${orders_map.size} Filtered Bookings</strong></div>
//                     </div>
//                 </div>

//                 <div class="col-md-3" style="padding: 0 5px;">
//                     <div class="bd-card-box" style="padding: 12px;">
//                         <div class="bd-stat-title">${__("Total Dispatched Trips")}</div>
//                         <div class="bd-stat-value text-success">${total_in_done + total_out_done} <span style="font-size: 12px; font-weight: 500; color: #64748b;">Completed</span></div>
//                         <div style="font-size: 10.5px; color: #64748b; margin-top: 10px;"><strong>${total_in_done}</strong> Inbound • <strong>${total_out_done}</strong> Outbound</div>
//                     </div>
//                 </div>

//                 <div class="col-md-3" style="padding: 0 5px;">
//                     <div class="bd-card-box" style="padding: 12px; border-left: 4px solid #f59e0b;">
//                         <div class="bd-stat-title">${__("Total Remaining Balance")}</div>
//                         <div class="bd-stat-value text-warning">${total_bal} <span style="font-size: 12px; font-weight: 500; color: #64748b;">Pending</span></div>
//                         <div style="font-size: 10.5px; color: #64748b; margin-top: 10px;">${__("Across filtered orders")}</div>
//                     </div>
//                 </div>
//             </div>

//             <div class="row" style="margin: 0 -5px;">
//                 <div class="col-md-5" style="padding: 0 5px;">
//                     <div class="bd-card-box" style="padding: 14px; margin-bottom: 10px;">
//                         <h5 style="font-size: 12.5px; font-weight: 700; color: #0f172a; margin: 0 0 10px 0;">
//                             <i class="fa fa-refresh text-primary mr-1"></i> ${__("Cumulative Movement Stages")}
//                         </h5>
//                         <div style="margin-bottom: 10px;">
//                             <div style="display: flex; justify-content: space-between; font-size: 11.5px; margin-bottom: 3px;">
//                                 <strong>${__("Total Material In (Receiving)")}</strong>
//                                 <span><strong>${total_in_done}</strong> / ${total_est} Trips (${in_pct}%)</span>
//                             </div>
//                             <div class="progress" style="height: 6px; border-radius: 3px; background: #f1f5f9;">
//                                 <div class="progress-bar bg-info" style="width: ${in_pct}%;"></div>
//                             </div>
//                         </div>
//                         <div>
//                             <div style="display: flex; justify-content: space-between; font-size: 11.5px; margin-bottom: 3px;">
//                                 <strong>${__("Total Material Out (Delivery)")}</strong>
//                                 <span><strong>${total_out_done}</strong> / ${total_est} Trips (${out_pct}%)</span>
//                             </div>
//                             <div class="progress" style="height: 6px; border-radius: 3px; background: #f1f5f9;">
//                                 <div class="progress-bar bg-success" style="width: ${out_pct}%;"></div>
//                             </div>
//                         </div>
//                     </div>

//                     <div class="bd-card-box" style="padding: 14px;">
//                         <h5 style="font-size: 12.5px; font-weight: 700; color: #0f172a; margin: 0 0 10px 0;">
//                             <i class="fa fa-sliders text-primary mr-1"></i> ${__("Summary Fleet Metrics")}
//                         </h5>
//                         <div class="row" style="font-size: 11.5px;">
//                             <div class="col-6 mb-2">
//                                 <div class="bd-lbl">${__("Total Bookings")}</div>
//                                 <div class="bd-val">${orders_map.size} Orders</div>
//                             </div>
//                             <div class="col-6 mb-2">
//                                 <div class="bd-lbl">${__("Total Weight")}</div>
//                                 <div class="bd-val">${format_number(total_weight)} KG</div>
//                             </div>
//                             <div class="col-6 mb-2">
//                                 <div class="bd-lbl">${__("Total Pallets")}</div>
//                                 <div class="bd-val">${total_pallets} Units</div>
//                             </div>
//                             <div class="col-6 mb-2">
//                                 <div class="bd-lbl">${__("Customers")}</div>
//                                 <div class="bd-val">${unique_customers.size} Unique</div>
//                             </div>
//                         </div>
//                     </div>
//                 </div>

//                 <div class="col-md-7" style="padding: 0 5px;">
//                     <div class="bd-card-box" style="padding: 14px; height: 100%;">
//                         <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
//                             <h5 style="font-size: 12.5px; font-weight: 700; color: #0f172a; margin: 0;">
//                                 <i class="fa fa-truck text-muted mr-1"></i> ${__("Filtered Bookings Pipeline")} (${orders_map.size})
//                             </h5>
//                             <span class="text-muted small">${__("Click 'Focus' or 'View' to inspect")}</span>
//                         </div>
//                         <div style="max-height: 420px; overflow-y: auto; padding-right: 2px;">
//                             ${all_orders_cards_html}
//                         </div>
//                     </div>
//                 </div>
//             </div>
//         </div>
//     `;

//     container.html(html);

//     container.find("#btn_back_to_global_dash").on("click", function() {
//         report._active_dashboard_so = null;
//         $(".dt-row").removeClass("row-selected-active");
//         render_global_summary_dashboard(report);
//     });
// }

// /**
//  * Cached Sales Order fetch
//  */
// async function get_cached_sales_order(sales_order_id) {
//     const cached = mbs_cache_get(_mbs_so_cache, sales_order_id, MBS_SO_TTL);
//     if (cached) return cached;

//     try {
//         const full_so = await frappe.db.get_doc("Sales Order", sales_order_id);
//         return mbs_cache_set(_mbs_so_cache, sales_order_id, full_so || {});
//     } catch (e) {
//         console.warn("Could not retrieve sales order metadata:", e);
//         return {};
//     }
// }

// /**
//  * SINGLE ORDER VIEW: Builds dashboard telemetry when a specific Sales Order is selected
//  */
// async function load_and_render_booking_dashboard(sales_order_id, report) {
//     const container = $("#booking_interactive_dashboard_container");
//     if (!container.length) return;

//     const header_row = (report.data || []).find(r => r.sales_order === sales_order_id) || {};

//     const est_trucks = cint(header_row.in_est_qty || 1);
//     const cmpl_in_trucks = cint(header_row.in_completed_qty || 0);
//     const cmpl_out_trucks = cint(header_row.out_completed_qty || 0);
//     const bal_trucks = cint(header_row.in_balance_qty || 0);

//     const in_progress = est_trucks > 0 ? Math.min(Math.round((cmpl_in_trucks / est_trucks) * 100), 100) : 0;
//     const out_progress = est_trucks > 0 ? Math.min(Math.round((cmpl_out_trucks / est_trucks) * 100), 100) : 0;
//     const wt_progress = Math.round((in_progress + out_progress) / 2);

//     let total_qty = 0;
//     let total_pallets = 0;
//     const materials_pipeline = [];

//     (report.data || []).forEach(r => {
//         const belongs_to_so = (r.sales_order === sales_order_id) || (r._parent_so === sales_order_id);
//         if (!belongs_to_so) return;

//         total_qty += flt(r.qty || 0);
//         total_pallets += flt(r.pallet_qty || 0);

//         const match_in = (r.waybill_in || "").match(/app\/project-waybill\/([^'"]+)/);
//         const wb_in_id = match_in ? match_in[1] : "";

//         const match_out = (r.waybill_out || "").match(/app\/project-waybill\/([^'"]+)/);
//         const wb_out_id = match_out ? match_out[1] : "";

//         const op_in_str = (r.operation_activity_in || "").trim().toLowerCase();
//         const op_out_str = (r.operation_activity_out || "").trim().toLowerCase();

//         const is_direct = Boolean(
//             (wb_in_id && wb_out_id && wb_in_id === wb_out_id) &&
//             (op_in_str === "direct" || op_out_str === "direct")
//         );

//         const direct_wb_link = r.waybill_in || r.waybill_out;

//         materials_pipeline.push({
//             material: r.material || "General Cargo",
//             customer_name: r.material_customer_name || "-",
//             qty: flt(r.qty || 0),
//             pallet_qty: flt(r.pallet_qty || 0),
//             unique_name: r.unique_name || "",
//             is_direct: is_direct,

//             direct: {
//                 has_run: is_direct && !!direct_wb_link,
//                 waybill: direct_wb_link,
//                 vehicle: r.vehicle_in || r.vehicle_out || "-",
//                 driver: r.driver_in || r.driver_out || "-",
//                 driver_phone: r.driver_phone_in || r.driver_phone_out || "-",
//                 driver_iqama: r.driver_iqama_in || r.driver_iqama_out || "-",
//                 transporter: r.transporter_in || r.transporter_out || "-",
//                 loading: r.loading_in || r.loading_out || "-",
//                 offloading: r.offloading_in || r.offloading_out || "-",
//                 route_activity: r.route_activity_in || r.route_activity_out || "Direct",
//                 date: r.posting_date_in ? `${r.posting_date_in} ${r.posting_time_in || ""}` : "-"
//             },

//             inbound: {
//                 has_run: !is_direct && !!wb_in_id,
//                 waybill: r.waybill_in,
//                 vehicle: r.vehicle_in || "-",
//                 driver: r.driver_in || "-",
//                 driver_phone: r.driver_phone_in || "-",
//                 driver_iqama: r.driver_iqama_in || "-",
//                 transporter: r.transporter_in || "-",
//                 loading: r.loading_in || "-",
//                 offloading: r.offloading_in || "-",
//                 route_activity: r.route_activity_in || r.operation_activity_in || "Inbound",
//                 date: r.posting_date_in ? `${r.posting_date_in} ${r.posting_time_in || ""}` : "-"
//             },

//             outbound: {
//                 has_run: !is_direct && !!wb_out_id,
//                 waybill: r.waybill_out,
//                 vehicle: r.vehicle_out || "-",
//                 driver: r.driver_out || "-",
//                 driver_phone: r.driver_phone_out || "-",
//                 driver_iqama: r.driver_iqama_out || "-",
//                 transporter: r.transporter_out || "-",
//                 loading: r.loading_out || "-",
//                 offloading: r.offloading_out || "-",
//                 route_activity: r.route_activity_out || r.operation_activity_out || "Outbound",
//                 date: r.posting_date_out ? `${r.posting_date_out} ${r.posting_time_out || ""}` : "-"
//             }
//         });
//     });

//     const so_meta = await get_cached_sales_order(sales_order_id);

//     if (report._active_dashboard_so && report._active_dashboard_so !== sales_order_id) return;

//     const final_weight = flt(so_meta.custom_weight || total_qty);
//     const final_pallets = flt(so_meta.custom_pallet_qty || total_pallets);

//     const payload = {
//         so: {
//             name: sales_order_id,
//             customer: so_meta.customer || "-",
//             customer_name: header_row.customer_name || so_meta.customer_name || so_meta.customer,
//             custom_booking_project: so_meta.custom_booking_project || "",
//             custom_project_name: header_row.project_name || so_meta.custom_project_name || so_meta.custom_booking_project,
//             custom_order_number_or_cro_number: header_row.cro_or_order_no || so_meta.custom_order_number_or_cro_number,
//             custom_cro_number: header_row.cro_number || so_meta.custom_cro_number,
//             custom_shipment_number: header_row.shipment_number || so_meta.custom_shipment_number || "-",
//             custom_delivery_number: header_row.delivery_number || so_meta.custom_delivery_number || "-",
//             customer_po: so_meta.customer_po || "-",
//             custom_trailer_type: so_meta.custom_trailer_type || "FLAT BED",
//             custom_weight: final_weight,
//             custom_pallet_qty: final_pallets,
//             custom_truck_qty: so_meta.custom_truck_qty || 1,
//             custom_booking_date: header_row.booking_date || so_meta.custom_booking_date || so_meta.transaction_date,
//             transaction_date: so_meta.transaction_date || "-",
//             delivery_date: so_meta.delivery_date || "-",
//             status: so_meta.status || "Draft",
//             custom_operation_type: so_meta.custom_operation_type || header_row.operation_type || "-",
//             custom_shipment_type: so_meta.custom_shipment_type || header_row.shipment_type || "-",
//             custom_yard: so_meta.custom_yard || header_row.yard || "-",
//             custom_plant: so_meta.custom_plant || header_row.plant || "-",
//             custom_shipping_line: so_meta.custom_shipping_line || "-",
//             custom_pol: so_meta.custom_pol || "-",
//             custom_remarks: so_meta.custom_remarks || "-",
//             items: so_meta.items || [],
//             custom_booking_materials: so_meta.booking_material_details || []
//         },
//         stats: {
//             wt_progress: wt_progress,
//             est_trucks: est_trucks,
//             cmpl_trucks: cmpl_in_trucks + cmpl_out_trucks,
//             cmpl_in_trucks: cmpl_in_trucks,
//             cmpl_out_trucks: cmpl_out_trucks,
//             bal_trucks: bal_trucks,
//             in_progress: in_progress,
//             out_progress: out_progress,
//             est_wt: final_weight,
//             cmpl_wt: final_weight * (wt_progress / 100)
//         },
//         loading_place: header_row.loading_in || header_row.loading_out || header_row.plant || so_meta.custom_plant || "-",
//         discharge_place: header_row.offloading_in || header_row.offloading_out || header_row.yard || so_meta.custom_yard || "-",
//         activity: header_row.operation_activity_in || header_row.operation_activity_out || header_row.operation_type || "Standard",
//         materials_pipeline: materials_pipeline
//     };

//     render_dashboard_panel(payload, report);
// }

// /**
//  * Renders the dashboard HTML for a focused single Sales Order
//  */
// function render_dashboard_panel(payload, report) {
//     const container = $("#booking_interactive_dashboard_container");
//     if (!payload || !payload.so) {
//         container.empty();
//         return;
//     }

//     const so = payload.so;
//     const stats = payload.stats || {};
//     const materials = payload.materials_pipeline || [];

//     const display_order_no = so.custom_order_number_or_cro_number ? `${so.name} (${so.custom_order_number_or_cro_number})` : so.name;
//     const customer_name = so.customer_name || "-";
//     const project_name = so.custom_project_name || "-";

//     let material_cards_html = "";
//     if (materials.length) {
//         material_cards_html = materials.map((m, idx) => {
//             if (m.is_direct) {
//                 const d = m.direct;
//                 return `
//                     <div style="background: #ffffff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 11px 13px; margin-bottom: 9px; box-shadow: 0 1px 3px rgba(0,0,0,0.02);">
//                         <div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #f1f5f9; padding-bottom: 6px; margin-bottom: 8px;">
//                             <div>
//                                 <span style="font-weight: 700; color: #0f172a; font-size: 12.5px;">#${idx + 1} ${frappe.utils.escape_html(m.material)}</span>
//                                 <span style="font-size: 11px; color: #64748b; margin-left: 5px;">(${format_number(m.qty)} Qty • ${m.pallet_qty} Pallets)</span>
//                             </div>
//                             <span class="badge" style="background: #7c3aed; color: #fff; font-size: 10px; padding: 2px 7px; border-radius: 4px; font-weight: 700;">
//                                 <i class="fa fa-exchange mr-1"></i> DIRECT MOVEMENT
//                             </span>
//                         </div>
//                         ${d.has_run ? `
//                             <div style="background: #faf5ff; border: 1px solid #e9d5ff; border-radius: 6px; padding: 8px 10px; font-size: 11.5px;">
//                                 <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">
//                                     <div><strong>Waybill:</strong> ${d.waybill}</div>
//                                     <span class="badge badge-secondary" style="font-size: 10px;">${frappe.utils.escape_html(d.route_activity)}</span>
//                                 </div>
//                                 <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 4px; color: #475569; margin-top: 5px;">
//                                     <div><i class="fa fa-truck text-muted mr-1"></i> <strong>Vehicle:</strong> ${frappe.utils.escape_html(d.vehicle)}</div>
//                                     <div><i class="fa fa-building text-muted mr-1"></i> <strong>Transporter:</strong> ${frappe.utils.escape_html(d.transporter)}</div>
//                                     <div><i class="fa fa-user text-muted mr-1"></i> <strong>Driver:</strong> ${frappe.utils.escape_html(d.driver)}</div>
//                                     <div><i class="fa fa-phone text-muted mr-1"></i> <strong>Phone:</strong> ${frappe.utils.escape_html(d.driver_phone)}</div>
//                                     <div><i class="fa fa-id-card text-muted mr-1"></i> <strong>Iqama:</strong> ${frappe.utils.escape_html(d.driver_iqama)}</div>
//                                     <div style="grid-column: span 2;"><i class="fa fa-map-marker text-muted mr-1"></i> <strong>Route:</strong> ${frappe.utils.escape_html(d.loading)} ➔ ${frappe.utils.escape_html(d.offloading)}</div>
//                                 </div>
//                             </div>
//                         ` : `
//                             <div style="text-align: center; padding: 8px; color: #94a3b8; font-size: 11px; background: #f8fafc; border-radius: 6px;">
//                                 Direct movement pending dispatch.
//                             </div>
//                         `}
//                     </div>
//                 `;
//             }

//             const in_info = m.inbound;
//             const out_info = m.outbound;

//             return `
//                 <div style="background: #ffffff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 11px 13px; margin-bottom: 9px; box-shadow: 0 1px 3px rgba(0,0,0,0.02);">
//                     <div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #f1f5f9; padding-bottom: 6px; margin-bottom: 8px;">
//                         <div>
//                             <span style="font-weight: 700; color: #0f172a; font-size: 12.5px;">#${idx + 1} ${frappe.utils.escape_html(m.material)}</span>
//                             <span style="font-size: 11px; color: #64748b; margin-left: 5px;">(${format_number(m.qty)} Qty • ${m.pallet_qty} Pallets)</span>
//                         </div>
//                         <span style="font-size: 11px; color: #64748b;">${frappe.utils.escape_html(m.customer_name)}</span>
//                     </div>

//                     <div class="row" style="margin: 0 -4px;">
//                         <div class="col-6" style="padding: 0 4px;">
//                             <div style="background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 6px; padding: 7px 9px; font-size: 11px; height: 100%;">
//                                 <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">
//                                     <strong style="color: #166534;"><i class="fa fa-arrow-down mr-1"></i> Material In</strong>
//                                     ${in_info.has_run ? '<span class="badge badge-success" style="font-size: 9px;">Done</span>' : '<span class="badge badge-warning" style="font-size: 9px;">Pending</span>'}
//                                 </div>
//                                 ${in_info.has_run ? `
//                                     <div style="margin-bottom: 3px;"><strong>Waybill:</strong> ${in_info.waybill}</div>
//                                     <div style="color: #334155;"><i class="fa fa-truck text-muted mr-1"></i> ${frappe.utils.escape_html(in_info.vehicle)} • <i class="fa fa-building text-muted mr-1"></i> ${frappe.utils.escape_html(in_info.transporter)}</div>
//                                     <div style="color: #334155;"><i class="fa fa-user text-muted mr-1"></i> ${frappe.utils.escape_html(in_info.driver)} (${frappe.utils.escape_html(in_info.driver_phone)})</div>
//                                     <div style="color: #334155;"><i class="fa fa-id-card text-muted mr-1"></i> Iqama: ${frappe.utils.escape_html(in_info.driver_iqama)}</div>
//                                     <div style="color: #64748b; font-size: 10px; margin-top: 2px;">${frappe.utils.escape_html(in_info.loading)} ➔ ${frappe.utils.escape_html(in_info.offloading)}</div>
//                                 ` : `
//                                     <div style="color: #94a3b8; font-size: 10.5px; padding: 12px 0; text-align: center;">Inbound Pending</div>
//                                 `}
//                             </div>
//                         </div>

//                         <div class="col-6" style="padding: 0 4px;">
//                             <div style="background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 6px; padding: 7px 9px; font-size: 11px; height: 100%;">
//                                 <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">
//                                     <strong style="color: #1e40af;"><i class="fa fa-arrow-up mr-1"></i> Material Out</strong>
//                                     ${out_info.has_run ? '<span class="badge badge-primary" style="font-size: 9px;">Done</span>' : '<span class="badge badge-warning" style="font-size: 9px;">Pending</span>'}
//                                 </div>
//                                 ${out_info.has_run ? `
//                                     <div style="margin-bottom: 3px;"><strong>Waybill:</strong> ${out_info.waybill}</div>
//                                     <div style="color: #334155;"><i class="fa fa-truck text-muted mr-1"></i> ${frappe.utils.escape_html(out_info.vehicle)} • <i class="fa fa-building text-muted mr-1"></i> ${frappe.utils.escape_html(out_info.transporter)}</div>
//                                     <div style="color: #334155;"><i class="fa fa-user text-muted mr-1"></i> ${frappe.utils.escape_html(out_info.driver)} (${frappe.utils.escape_html(out_info.driver_phone)})</div>
//                                     <div style="color: #334155;"><i class="fa fa-id-card text-muted mr-1"></i> Iqama: ${frappe.utils.escape_html(out_info.driver_iqama)}</div>
//                                     <div style="color: #64748b; font-size: 10px; margin-top: 2px;">${frappe.utils.escape_html(out_info.loading)} ➔ ${frappe.utils.escape_html(out_info.offloading)}</div>
//                                 ` : `
//                                     <div style="color: #94a3b8; font-size: 10.5px; padding: 12px 0; text-align: center;">Outbound Pending</div>
//                                 `}
//                             </div>
//                         </div>
//                     </div>
//                 </div>
//             `;
//         }).join("");
//     } else {
//         material_cards_html = `
//             <div style="text-align: center; padding: 35px 10px; color: #94a3b8;">
//                 <i class="fa fa-cubes" style="font-size: 26px; margin-bottom: 6px; opacity: 0.35;"></i>
//                 <p style="margin: 0; font-size: 12px;">No material records found for this booking.</p>
//             </div>
//         `;
//     }

//     const html = `
//         <style>
//             .bd-card-box { background: #ffffff; border-radius: 8px; border: 1px solid #e2e8f0; box-shadow: 0 1px 3px rgba(0,0,0,0.02); }
//             .bd-stat-title { font-size: 11px; text-transform: uppercase; font-weight: 700; color: #64748b; letter-spacing: 0.5px; }
//             .bd-stat-value { font-size: 20px; font-weight: 800; color: #0f172a; margin-top: 2px; }
//             .bd-lbl { font-size: 11px; color: #64748b; font-weight: 600; }
//             .bd-val { font-size: 12px; color: #1e293b; font-weight: 600; }
//             .row-selected-active { background-color: #f0f7ff !important; outline: 1px solid #3b82f6; }
//         </style>

//         <div id="booking_dashboard_wrapper" style="margin-bottom: 14px;">
//             <div style="background: linear-gradient(135deg, #1e293b, #0f172a); color: #ffffff; border-radius: 10px; padding: 13px 18px; margin-bottom: 12px; box-shadow: 0 3px 10px rgba(15, 23, 42, 0.08);">
//                 <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;">
//                     <div>
//                         <div style="display: flex; align-items: center; gap: 8px;">
//                             <span class="badge badge-warning" style="font-size: 9.5px; padding: 2px 6px; border-radius: 4px; font-weight: 700;">ACTIVE BOOKING</span>
//                             <h4 style="margin: 0; font-size: 17px; font-weight: 800; color: #ffffff;">${frappe.utils.escape_html(display_order_no)}</h4>
//                             <span class="badge badge-info" style="font-size: 10.5px; padding: 3px 7px;">${frappe.utils.escape_html(so.status)}</span>
//                         </div>
//                         <div style="margin-top: 3px; font-size: 12px; color: #94a3b8;">
//                             <strong>${frappe.utils.escape_html(customer_name)}</strong> • <span>Project: ${frappe.utils.escape_html(project_name)}</span>
//                         </div>
//                     </div>

//                     <div style="display: flex; align-items: center; gap: 8px;">
//                         <button class="btn btn-default btn-xs" id="btn_back_to_global_dash" style="font-weight: 600; background: #475569; color: #fff; border: 1px solid #64748b; border-radius: 5px; padding: 4px 10px;">
//                             <i class="fa fa-th-large mr-1"></i> ${__("Show All Bookings")}
//                         </button>
//                         <a href="/app/sales-order/${so.name}" target="_blank" class="btn btn-default btn-xs" style="font-weight: 600; background: #334155; color: #fff; border: 1px solid #475569; border-radius: 5px; padding: 4px 12px;">
//                             <i class="fa fa-external-link"></i> ${__("Open Project Booking")}
//                         </a>
//                     </div>
//                 </div>
//             </div>

//             <div class="row" style="margin: 0 -5px 12px -5px;">
//                 <div class="col-md-3" style="padding: 0 5px;">
//                     <div class="bd-card-box" style="padding: 12px;">
//                         <div class="bd-stat-title">${__("Dispatch Progress")}</div>
//                         <div class="bd-stat-value text-primary">${stats.wt_progress}%</div>
//                         <div class="progress" style="height: 6px; margin-top: 6px; border-radius: 3px; background: #f1f5f9;">
//                             <div class="progress-bar bg-primary" style="width: ${stats.wt_progress}%;"></div>
//                         </div>
//                         <div style="font-size: 10px; color: #64748b; margin-top: 5px;">${format_number(stats.cmpl_wt)} of ${format_number(stats.est_wt)} KG</div>
//                     </div>
//                 </div>

//                 <div class="col-md-3" style="padding: 0 5px;">
//                     <div class="bd-card-box" style="padding: 12px;">
//                         <div class="bd-stat-title">${__("Planned Capacity")}</div>
//                         <div class="bd-stat-value">${stats.est_trucks} <span style="font-size: 12px; font-weight: 500; color: #64748b;">Loads / Trucks</span></div>
//                         <div style="font-size: 10.5px; color: #64748b; margin-top: 10px;">Trailer: <strong>${frappe.utils.escape_html(so.custom_trailer_type)}</strong></div>
//                     </div>
//                 </div>

//                 <div class="col-md-3" style="padding: 0 5px;">
//                     <div class="bd-card-box" style="padding: 12px;">
//                         <div class="bd-stat-title">${__("Dispatched Trips")}</div>
//                         <div class="bd-stat-value text-success">${stats.cmpl_trucks} <span style="font-size: 12px; font-weight: 500; color: #64748b;">Completed</span></div>
//                         <div style="font-size: 10.5px; color: #64748b; margin-top: 10px;"><strong>${stats.cmpl_in_trucks}</strong> Inbound • <strong>${stats.cmpl_out_trucks}</strong> Outbound</div>
//                     </div>
//                 </div>

//                 <div class="col-md-3" style="padding: 0 5px;">
//                     <div class="bd-card-box" style="padding: 12px; border-left: 4px solid #f59e0b;">
//                         <div class="bd-stat-title">${__("Remaining Balance")}</div>
//                         <div class="bd-stat-value text-warning">${stats.bal_trucks} <span style="font-size: 12px; font-weight: 500; color: #64748b;">Pending</span></div>
//                         <div style="font-size: 10.5px; color: #64748b; margin-top: 10px;">${__("Available for scheduling")}</div>
//                     </div>
//                 </div>
//             </div>

//             <div class="row" style="margin: 0 -5px;">
//                 <div class="col-md-5" style="padding: 0 5px;">
//                     <div class="bd-card-box" style="padding: 14px; margin-bottom: 10px;">
//                         <h5 style="font-size: 12.5px; font-weight: 700; color: #0f172a; margin: 0 0 10px 0;">
//                             <i class="fa fa-refresh text-primary mr-1"></i> ${__("Movement Stages")}
//                         </h5>
//                         <div style="margin-bottom: 10px;">
//                             <div style="display: flex; justify-content: space-between; font-size: 11.5px; margin-bottom: 3px;">
//                                 <strong>${__("Material In (Receiving)")}</strong>
//                                 <span><strong>${stats.cmpl_in_trucks}</strong> / ${stats.est_trucks} Trips (${stats.in_progress}%)</span>
//                             </div>
//                             <div class="progress" style="height: 6px; border-radius: 3px; background: #f1f5f9;">
//                                 <div class="progress-bar bg-info" style="width: ${stats.in_progress}%;"></div>
//                             </div>
//                         </div>
//                         <div>
//                             <div style="display: flex; justify-content: space-between; font-size: 11.5px; margin-bottom: 3px;">
//                                 <strong>${__("Material Out (Delivery)")}</strong>
//                                 <span><strong>${stats.cmpl_out_trucks}</strong> / ${stats.est_trucks} Trips (${stats.out_progress}%)</span>
//                             </div>
//                             <div class="progress" style="height: 6px; border-radius: 3px; background: #f1f5f9;">
//                                 <div class="progress-bar bg-success" style="width: ${stats.out_progress}%;"></div>
//                             </div>
//                         </div>
//                     </div>

//                     <div class="bd-card-box" style="padding: 14px;">
//                         <h5 style="font-size: 12.5px; font-weight: 700; color: #0f172a; margin: 0 0 10px 0;">
//                             <i class="fa fa-info-circle text-primary mr-1"></i> ${__("Sales Order Profile & Details")}
//                         </h5>
//                         <div class="row" style="font-size: 11.5px;">
//                             <div class="col-6 mb-2">
//                                 <div class="bd-lbl">${__("Operation Type")}</div>
//                                 <div class="bd-val">${frappe.utils.escape_html(so.custom_operation_type)}</div>
//                             </div>
//                             <div class="col-6 mb-2">
//                                 <div class="bd-lbl">${__("Trailer Type")}</div>
//                                 <div class="bd-val">${frappe.utils.escape_html(so.custom_trailer_type)}</div>
//                             </div>
//                             <div class="col-6 mb-2">
//                                 <div class="bd-lbl">${__("Order / CRO No")}</div>
//                                 <div class="bd-val">${frappe.utils.escape_html(so.custom_order_number_or_cro_number || "-")}</div>
//                             </div>
//                             <div class="col-6 mb-2">
//                                 <div class="bd-lbl">${__("CRO Number")}</div>
//                                 <div class="bd-val">${frappe.utils.escape_html(so.custom_cro_number || "-")}</div>
//                             </div>
//                             <div class="col-6 mb-2">
//                                 <div class="bd-lbl">${__("Shipment Number")}</div>
//                                 <div class="bd-val">${frappe.utils.escape_html(so.custom_shipment_number || "-")}</div>
//                             </div>
//                             <div class="col-6 mb-2">
//                                 <div class="bd-lbl">${__("Sales Order Number")}</div>
//                                 <div class="bd-val">${frappe.utils.escape_html(so.custom_delivery_number || "-")}</div>
//                             </div>
//                             <div class="col-6 mb-2">
//                                 <div class="bd-lbl">${__("Loading")}</div>
//                                 <div class="bd-val">${frappe.utils.escape_html(payload.loading_place)}</div>
//                             </div>
//                             <div class="col-6 mb-2">
//                                 <div class="bd-lbl">${__("Off-loading")}</div>
//                                 <div class="bd-val">${frappe.utils.escape_html(payload.discharge_place)}</div>
//                             </div>
//                             <div class="col-6 mb-2">
//                                 <div class="bd-lbl">${__("Customer PO")}</div>
//                                 <div class="bd-val">${frappe.utils.escape_html(so.customer_po || "-")}</div>
//                             </div>
//                             <div class="col-6 mb-2">
//                                 <div class="bd-lbl">${__("Shipment Type")}</div>
//                                 <div class="bd-val">${frappe.utils.escape_html(so.custom_shipment_type || "-")}</div>
//                             </div>
//                             <div class="col-6 mb-2">
//                                 <div class="bd-lbl">${__("Weight & Pallets")}</div>
//                                 <div class="bd-val">${format_number(so.custom_weight || 0)} KG (${so.custom_pallet_qty || 0} P)</div>
//                             </div>
//                             <div class="col-6 mb-2">
//                                 <div class="bd-lbl">${__("Booking Date")}</div>
//                                 <div class="bd-val">${so.custom_booking_date || "-"}</div>
//                             </div>
//                         </div>
//                     </div>
//                 </div>

//                 <div class="col-md-7" style="padding: 0 5px;">
//                     <div class="bd-card-box" style="padding: 14px; height: 100%;">
//                         <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
//                             <h5 style="font-size: 12.5px; font-weight: 700; color: #0f172a; margin: 0;">
//                                 <i class="fa fa-truck text-muted mr-1"></i> ${__("Material In / Out & Direct Pipeline")} (${materials.length})
//                             </h5>
//                             <a href="/app/project-waybill?booking_number=${so.name}" target="_blank" style="font-size: 11px; font-weight: 600;">${__("View All Waybills")}</a>
//                         </div>
//                         <div style="max-height: 420px; overflow-y: auto; padding-right: 2px;">
//                             ${material_cards_html}
//                         </div>
//                     </div>
//                 </div>
//             </div>
//         </div>
//     `;

//     container.html(html);

//     container.find("#btn_back_to_global_dash").on("click", function() {
//         report._active_dashboard_so = null;
//         $(".dt-row").removeClass("row-selected-active");
//         render_global_summary_dashboard(report);
//     });
// }

// /**
//  * Fetch completed In/Out stages for a booking in parallel.
//  */
// async function fetch_completed_stages(sales_order_id) {
//     const completed_stages = new Map();
//     try {
//         const existing_wb_list = await frappe.db.get_list("Project Waybill", {
//             filters: { booking_number: sales_order_id, docstatus: ["!=", 2] },
//             fields: ["name"],
//             limit: 0
//         });

//         const docs = await Promise.all(
//             (existing_wb_list || []).map(wb =>
//                 frappe.db.get_doc("Project Waybill", wb.name).catch(() => null)
//             )
//         );

//         docs.forEach(wb_doc => {
//             if (!wb_doc) return;
//             (wb_doc.material_details || []).forEach(m => {
//                 const u_key = (m.unique_name || "").trim() || `${(m.material || "").trim().toUpperCase()}::${(m.customer_name || "").trim().toUpperCase()}`;
//                 let stage = completed_stages.get(u_key) || { in: false, out: false };
//                 if (cint(m.material_in) === 1) stage.in = true;
//                 if (cint(m.material_out) === 1) stage.out = true;
//                 completed_stages.set(u_key, stage);
//             });
//         });
//     } catch (e) {
//         console.warn("Error fetching existing waybills:", e);
//     }
//     return completed_stages;
// }

// /**
//  * Dynamic Modal matching project_waybill.js logic, outsource transport, and fleet queries
//  */
// async function open_dynamic_waybill_modal(sales_order_id, target_movement, target_unique_name, fleet_context, report) {
//     frappe.dom.freeze(__("Verifying booking & loading pending details..."));

//     const filter_project = (frappe.query_report && frappe.query_report.get_filter_value("project")) || "";
//     if (filter_project) get_master_flags(filter_project, "");

//     let completed_stages, data;
//     try {
//         [completed_stages, data] = await Promise.all([
//             fetch_completed_stages(sales_order_id),
//             frappe.xcall("fleeto.fleeto.doctype.project_waybill.project_waybill.get_pending_so_details", {
//                 sales_order: sales_order_id,
//                 current_waybill: "new-project-waybill-1"
//             })
//         ]);
//     } catch (e) {
//         frappe.dom.unfreeze();
//         console.error(e);
//         return;
//     }

//     if (!data) {
//         frappe.dom.unfreeze();
//         frappe.msgprint(__("No pending items found for {0}", [sales_order_id]));
//         return;
//     }

//     const res_so = data.so || {};
//     const routes = data.pending_routes || [];
//     const materials = data.pending_materials || [];
//     const containers = data.pending_containers || [];

//     const is_inbound = target_movement.toLowerCase().includes("in");
//     const is_outbound = target_movement.toLowerCase().includes("out");

//     const so_project = res_so.project || res_so.custom_booking_project || "";
//     const so_customer = res_so.customer || "";
//     const company_val = res_so.company || "";

//     const master_flags = await get_master_flags(so_project, so_customer);

//     frappe.dom.unfreeze();

//     const standard_activities = ["Inbound", "Outbound", "Direct"];

//     let route_rows_html = routes.map((rt, idx) => {
//         const rt_name = rt.project_route || rt.route_master || rt.route_name || "";
//         let activity_val = is_outbound ? "Outbound" : (rt.activity || "Inbound").trim();

//         const all_acts = Array.from(new Set([...standard_activities, activity_val].filter(Boolean)));
//         const activity_options = all_acts.map(act =>
//             `<option value="${act}" ${act.toLowerCase() === activity_val.toLowerCase() ? "selected" : ""}>${act}</option>`
//         ).join("");

//         return `
//             <tr class="modal-route-row" data-idx="${idx}">
//                 <td style="text-align: center; vertical-align: middle;">
//                     <input type="checkbox" class="route-select-chk" data-idx="${idx}" ${idx === 0 ? "checked" : ""} style="cursor: pointer;">
//                 </td>
//                 <td style="text-align: center; vertical-align: middle;">${idx + 1}</td>
//                 <td style="vertical-align: middle; width: 230px;" class="route-link-cell" data-idx="${idx}" data-initial-value="${frappe.utils.escape_html(rt_name)}"></td>
//                 <td style="vertical-align: middle; width: 140px;">
//                     <select class="form-control form-control-xs route-activity-select" data-idx="${idx}" style="height: 28px; font-size: 12px; font-weight: 500;">
//                         <option value="">${__("-- Select --")}</option>
//                         ${activity_options}
//                     </select>
//                 </td>
//                 <td style="vertical-align: middle;" class="route-path-cell">${frappe.utils.escape_html(rt.loading || "-")} ➔ ${frappe.utils.escape_html(rt.off_loading || "-")}</td>
//                 <td style="text-align: right; vertical-align: middle;" class="route-diesel-cell">${format_currency(flt(rt.diesel_amount))}</td>
//                 <td style="text-align: right; vertical-align: middle;" class="route-trip-cell">${format_currency(flt(rt.trip_amount))}</td>
//             </tr>
//         `;
//     }).join("") || `<tr><td colspan="7" class="text-center text-muted py-2">${__("No pending routes")}</td></tr>`;

//     let material_rows_html = materials.map((m, idx) => {
//         const unique_id = (m.unique_name || "").trim();
//         const u_key = unique_id || `${(m.material || "").trim().toUpperCase()}::${(m.customer_name || "").trim().toUpperCase()}`;
//         const stage = completed_stages.get(u_key) || { in: false, out: false };

//         const is_done_in = stage.in;
//         const is_done_out = stage.out;

//         const is_target_item = target_unique_name ? (unique_id === target_unique_name) : (idx === 0);

//         let in_checkbox = is_done_in
//             ? `<input type="checkbox" disabled checked style="cursor: not-allowed;"><br><span class="badge badge-success" style="font-size: 8px;">Done</span>`
//             : `<input type="checkbox" class="material-in-chk" data-idx="${idx}" ${is_target_item && is_inbound ? "checked" : ""} style="cursor: pointer;">`;

//         const out_blocked_hint = (master_flags.require_in_before_out && !is_done_in && !is_done_out)
//             ? `<br><span class="badge badge-warning" style="font-size: 8px;" title="${__("Material In must be completed first")}">${__("In pending")}</span>`
//             : "";

//         const can_initial_check_out = is_target_item && is_outbound && (!master_flags.require_in_before_out || is_done_in);

//         let out_checkbox = is_done_out
//             ? `<input type="checkbox" disabled checked style="cursor: not-allowed;"><br><span class="badge badge-success" style="font-size: 8px;">Done</span>`
//             : `<input type="checkbox" class="material-out-chk" data-idx="${idx}" ${can_initial_check_out ? "checked" : ""} style="cursor: pointer;">${out_blocked_hint}`;

//         return `
//             <tr class="modal-material-row" data-idx="${idx}" data-in-done="${is_done_in ? 1 : 0}">
//                 <td style="text-align: center; vertical-align: middle;">
//                     <input type="checkbox" class="material-select-chk" data-idx="${idx}" ${is_target_item ? "checked" : ""} style="cursor: pointer;">
//                 </td>
//                 <td style="text-align: center; vertical-align: middle;">${idx + 1}</td>
//                 <td style="vertical-align: middle;">
//                     <strong>${frappe.utils.escape_html(m.material || "-")}</strong>
//                     ${unique_id ? `<br><small class="text-muted">(${frappe.utils.escape_html(unique_id)})</small>` : ""}
//                 </td>
//                 <td style="vertical-align: middle;">${frappe.utils.escape_html(m.customer_name || "-")}</td>
//                 <td style="text-align: center; vertical-align: middle;" class="in-cell">${in_checkbox}</td>
//                 <td style="text-align: center; vertical-align: middle;" class="out-cell">${out_checkbox}</td>
//                 <td style="text-align: right; vertical-align: middle;">${flt(m.qty)}</td>
//                 <td style="text-align: right; vertical-align: middle;">${flt(m.pallet_qty)}</td>
//             </tr>
//         `;
//     }).join("") || `<tr><td colspan="8" class="text-center text-muted py-2">${__("No materials available")}</td></tr>`;

//     let fleet_checkbox_html = "";
//     const has_prev_fleet = fleet_context.in_driver || fleet_context.in_vehicle;
//     if (has_prev_fleet) {
//         fleet_checkbox_html = `
//             <div class="custom-control custom-checkbox mb-2" style="font-size: 12px;">
//                 <input type="checkbox" class="custom-control-input" id="chk_assign_common_fleet" checked>
//                 <label class="custom-control-label font-weight-bold text-primary" for="chk_assign_common_fleet" style="cursor: pointer;">
//                     <i class="fa fa-truck mr-1"></i> ${__("Assign previous fleet from Material-In (Vehicle: {0}, Driver: {1})", [
//                         fleet_context.in_vehicle || "-",
//                         fleet_context.in_driver_name || fleet_context.in_driver || "-"
//                     ])}
//                 </label>
//             </div>
//         `;
//     }

//     const combined_dialog_html = `
//         <style>
//             .table-visible { overflow: visible !important; border: 1px solid var(--border-color, #d1d8dd); border-radius: 4px; }
//             .table-visible .dropdown-menu { z-index: 1060 !important; }
//             .fleet-input-card { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px; padding: 10px 12px; margin-bottom: 12px; }
//             .fleet-busy { opacity: 0.6; pointer-events: none; }
//         </style>

//         <div class="alert alert-info py-2 px-3 mb-2 d-flex justify-content-between align-items-center" style="font-size: 12px;">
//             <div><strong>Booking:</strong> ${frappe.utils.escape_html(sales_order_id)}</div>
//             <div><strong>Customer:</strong> ${frappe.utils.escape_html(so_customer || "-")}</div>
//         </div>

//         ${fleet_checkbox_html}

//         <div class="fleet-input-card">
//             <div class="d-flex justify-content-between align-items-center mb-2">
//                 <strong style="font-size: 12.5px; color: #334155;">
//                     <i class="fa fa-id-card text-primary mr-1"></i> ${__("Fleet & Transporter Details")}
//                 </strong>
//                 <div class="custom-control custom-checkbox">
//                     <input type="checkbox" class="custom-control-input" id="chk_outsource_transport">
//                     <label class="custom-control-label font-weight-bold text-dark" for="chk_outsource_transport" style="cursor: pointer; font-size: 11.5px;">
//                         ${__("Outsource Transport")}
//                     </label>
//                 </div>
//             </div>
//             <div class="row">
//                 <div class="col-md-3">
//                     <label style="font-size: 11px; font-weight: 600; margin-bottom: 2px;">${__("Vehicle")}</label>
//                     <div id="fleet_vehicle_ctrl_wrapper"></div>
//                 </div>
//                 <div class="col-md-3">
//                     <label style="font-size: 11px; font-weight: 600; margin-bottom: 2px;">${__("Driver ID")}</label>
//                     <div id="fleet_driver_ctrl_wrapper"></div>
//                 </div>
//                 <div class="col-md-3">
//                     <label style="font-size: 11px; font-weight: 600; margin-bottom: 2px;">${__("Driver Name")}</label>
//                     <input type="text" id="modal_driver_name_display" class="form-control" readonly placeholder="${__("Driver Name")}" style="height: 28px; font-size: 12px; margin-top: 20px; background: #fff;">
//                 </div>
//                 <div class="col-md-3">
//                     <label style="font-size: 11px; font-weight: 600; margin-bottom: 2px;">${__("Transporter")}</label>
//                     <div id="fleet_transporter_ctrl_wrapper"></div>
//                 </div>
//             </div>
//         </div>

//         <div class="mb-3">
//             <div class="d-flex justify-content-between align-items-center mb-1">
//                 <strong style="font-size: 13px;">${__("Routes")} (${routes.length})</strong>
//                 <span class="text-muted small">${__("Check the route legs to include in this Waybill")}</span>
//             </div>
//             <div class="table-visible">
//                 <table class="table table-bordered table-sm table-hover mb-0" style="font-size: 12px;">
//                     <thead style="background: var(--table-header-bg, #f8f9fa);">
//                         <tr>
//                             <th style="width: 35px; text-align: center;"><input type="checkbox" id="modal_select_all_routes"></th>
//                             <th style="width: 35px; text-align: center;">#</th>
//                             <th style="width: 230px;">${__("Project Route")}</th>
//                             <th style="width: 140px;">${__("Activity")}</th>
//                             <th>${__("Path (From ➔ To)")}</th>
//                             <th style="width: 95px; text-align: right;">${__("Diesel Amt")}</th>
//                             <th style="width: 95px; text-align: right;">${__("Trip Amt")}</th>
//                         </tr>
//                     </thead>
//                     <tbody>${route_rows_html}</tbody>
//                 </table>
//             </div>
//         </div>

//         <div>
//             <div class="d-flex justify-content-between align-items-center mb-1">
//                 <strong style="font-size: 13px;">${__("Materials")} (${materials.length})</strong>
//                 <span class="text-muted small">${__("Check the material row to include in this Waybill")}</span>
//             </div>
//             <div style="max-height: 200px; overflow-y: auto; border: 1px solid var(--border-color, #d1d8dd); border-radius: 4px;">
//                 <table class="table table-bordered table-sm table-hover mb-0" style="font-size: 12px;">
//                     <thead style="background: var(--table-header-bg, #f8f9fa); position: sticky; top: 0; z-index: 1;">
//                         <tr>
//                             <th style="width: 35px; text-align: center;"><input type="checkbox" id="modal_select_all_materials"></th>
//                             <th style="width: 35px; text-align: center;">#</th>
//                             <th>${__("Material")}</th>
//                             <th>${__("Customer Name")}</th>
//                             <th style="width: 65px; text-align: center;">${__("In")}</th>
//                             <th style="width: 65px; text-align: center;">${__("Out")}</th>
//                             <th style="width: 80px; text-align: right;">${__("Qty")}</th>
//                             <th style="width: 80px; text-align: right;">${__("Pallets")}</th>
//                         </tr>
//                     </thead>
//                     <tbody>${material_rows_html}</tbody>
//                 </table>
//             </div>
//         </div>
//     `;

//     const d = new frappe.ui.Dialog({
//         title: __("Create Waybill - {0}", [sales_order_id]),
//         size: "large",
//         fields: [{ fieldtype: "HTML", fieldname: "selection_area", options: combined_dialog_html }],
//         primary_action_label: __("Create Waybill Now"),
//         primary_action: function() {
//             let selected_route_indices = [];
//             d.$wrapper.find(".route-select-chk:checked").each(function() {
//                 selected_route_indices.push(parseInt($(this).data("idx")));
//             });

//             let selected_mat_indices = [];
//             d.$wrapper.find(".material-select-chk:checked").each(function() {
//                 selected_mat_indices.push(parseInt($(this).data("idx")));
//             });

//             if (!selected_route_indices.length) {
//                 frappe.msgprint(__("Please select at least one route."));
//                 return;
//             }
//             if (materials.length && !selected_mat_indices.length) {
//                 frappe.msgprint(__("Please select at least one material."));
//                 return;
//             }

//             let selected_activity = "";
//             d.$wrapper.find(".modal-route-row").each(function() {
//                 let idx = parseInt($(this).find(".route-select-chk").data("idx"));
//                 if (selected_route_indices.includes(idx)) {
//                     selected_activity = ($(this).find(".route-activity-select").val() || "").trim().toLowerCase();
//                 }
//             });

//             let validation_error = null;
//             d.$wrapper.find(".modal-material-row").each(function() {
//                 let idx = parseInt($(this).find(".material-select-chk").data("idx"));
//                 if (selected_mat_indices.includes(idx)) {
//                     let is_in = $(this).find(".material-in-chk").is(":checked") && !$(this).find(".material-in-chk").is(":disabled");
//                     let is_out = $(this).find(".material-out-chk").is(":checked") && !$(this).find(".material-out-chk").is(":disabled");

//                     if (master_flags.require_in_before_out && is_out && !is_in) {
//                         const in_done_before = parseInt($(this).attr("data-in-done")) === 1;
//                         if (!in_done_before) {
//                             const mat_label = $(this).find("strong").first().text();
//                             validation_error = __("Material Out is not allowed for <b>{0}</b> because Material In is not completed yet.", [mat_label]);
//                             return false;
//                         }
//                     }

//                     if (selected_activity === "inbound") {
//                         if (!is_in && !is_out) {
//                             validation_error = __("For <b>Inbound</b> activity, <b>Material In</b> must be selected.");
//                             return false;
//                         }
//                         if (is_out) {
//                             validation_error = __("For <b>Inbound</b> activity, <b>Material Out</b> cannot be selected.");
//                             return false;
//                         }
//                     } else if (selected_activity === "outbound") {
//                         if (!is_out && !is_in) {
//                             validation_error = __("For <b>Outbound</b> activity, <b>Material Out</b> must be selected.");
//                             return false;
//                         }
//                         if (is_in) {
//                             validation_error = __("For <b>Outbound</b> activity, <b>Material In</b> cannot be selected.");
//                             return false;
//                         }
//                     } else if (selected_activity === "direct") {
//                         if (!is_in || !is_out) {
//                             validation_error = __("For <b>Direct</b> activity, both <b>Material In</b> and <b>Material Out</b> must be selected.");
//                             return false;
//                         }
//                     }
//                 }
//             });

//             if (validation_error) {
//                 frappe.msgprint({ title: __("Validation Error"), indicator: "red", message: validation_error });
//                 return;
//             }

//             const final_vehicle = (d._vehicle_ctrl?.get_value() || "").trim();
//             const final_driver = (d._driver_ctrl?.get_value() || "").trim();
//             const final_driver_name = d.$wrapper.find("#modal_driver_name_display").val() || "";
//             const final_transporter = (d._transporter_ctrl?.get_value() || "").trim();
//             const is_outsource = d.$wrapper.find("#chk_outsource_transport").is(":checked") ? 1 : 0;

//             let final_materials = [];
//             d.$wrapper.find(".modal-material-row").each(function() {
//                 let idx = parseInt($(this).find(".material-select-chk").data("idx"));
//                 if (selected_mat_indices.includes(idx)) {
//                     let m = Object.assign({}, materials[idx]);
//                     m.material_in = $(this).find(".material-in-chk").is(":checked") ? 1 : 0;
//                     m.material_out = $(this).find(".material-out-chk").is(":checked") ? 1 : 0;
//                     final_materials.push(m);
//                 }
//             });

//             let final_routes = [];
//             d.$wrapper.find(".modal-route-row").each(function() {
//                 let idx = parseInt($(this).find(".route-select-chk").data("idx"));
//                 if (selected_route_indices.includes(idx)) {
//                     let r = Object.assign({}, routes[idx]);
//                     r.activity = $(this).find(".route-activity-select").val() || r.activity;
//                     final_routes.push(r);
//                 }
//             });

//             d.hide();

//             create_waybill_in_background(sales_order_id, selected_activity, {
//                 res_so: res_so,
//                 selected_routes: final_routes,
//                 selected_materials: final_materials,
//                 containers: containers,
//                 vehicle: final_vehicle,
//                 driver: final_driver,
//                 driver_name: final_driver_name,
//                 transporter: final_transporter,
//                 outsource_transport: is_outsource
//             }, report);
//         }
//     });

//     d._fleeto_syncing_fleet = false;
//     d._fleet_state = { vehicle: "", driver: "", veh_req: 0, drv_req: 0 };

//     const $veh_wrap = d.$wrapper.find("#fleet_vehicle_ctrl_wrapper");
//     const $drv_wrap = d.$wrapper.find("#fleet_driver_ctrl_wrapper");
//     const $drv_name = d.$wrapper.find("#modal_driver_name_display");

//     function set_busy($el, busy) {
//         $el.toggleClass("fleet-busy", !!busy);
//     }

//     function set_fleet_values(vals) {
//         d._fleeto_syncing_fleet = true;
//         try {
//             if (vals.vehicle !== undefined && d._vehicle_ctrl) {
//                 d._vehicle_ctrl.set_input(vals.vehicle || "");
//                 d._fleet_state.vehicle = vals.vehicle || "";
//             }
//             if (vals.driver !== undefined && d._driver_ctrl) {
//                 d._driver_ctrl.set_input(vals.driver || "");
//                 d._fleet_state.driver = vals.driver || "";
//             }
//             if (vals.driver_name !== undefined) {
//                 $drv_name.val(vals.driver_name || "");
//             }
//             if (vals.transporter !== undefined && d._transporter_ctrl) {
//                 d._transporter_ctrl.set_input(vals.transporter || "");
//             }
//         } finally {
//             d._fleeto_syncing_fleet = false;
//         }
//     }

//     function is_outsource_checked() {
//         return d.$wrapper.find("#chk_outsource_transport").is(":checked");
//     }

//     async function modal_apply_fleet_sync_result(sync_data, source_field) {
//         sync_data = sync_data || {};

//         if (sync_data.belongs_to_scope === false) {
//             const clear = {};
//             if (source_field === "driver" || sync_data.rejected_driver) {
//                 clear.driver = "";
//                 clear.driver_name = "";
//             }
//             if (source_field === "vehicle" || sync_data.rejected_vehicle) {
//                 clear.vehicle = "";
//             }
//             set_fleet_values(clear);

//             frappe.msgprint({
//                 title: __("Not Assigned"),
//                 message: sync_data.scope_message || __("The selected driver or vehicle is not assigned to this project and customer."),
//                 indicator: "orange"
//             });
//             return;
//         }

//         if (source_field === "vehicle") {
//             if (sync_data.driver) {
//                 set_fleet_values({ driver: sync_data.driver, driver_name: sync_data.driver_name || "" });
//             } else if (!master_flags.allow_all_driver_vehicle) {
//                 set_fleet_values({ driver: "", driver_name: "" });
//             }

//             if (sync_data.transporter && d._transporter_ctrl && !d._transporter_ctrl.get_value()) {
//                 set_fleet_values({ transporter: sync_data.transporter });
//             }
//         } else if (source_field === "driver") {
//             if (sync_data.vehicle) {
//                 set_fleet_values({ vehicle: sync_data.vehicle });
//             } else if (!master_flags.allow_all_driver_vehicle) {
//                 set_fleet_values({ vehicle: "" });
//             }
//         }

//         if (sync_data.available_for_dispatch === false) {
//             frappe.msgprint({
//                 title: __("Not Available for Dispatch"),
//                 message: sync_data.dispatch_message || __("Selected fleet is not available for dispatch."),
//                 indicator: "orange"
//             });
//         }
//     }

//     // Vehicle Link Control
//     d._vehicle_ctrl = frappe.ui.form.make_control({
//         parent: $veh_wrap[0],
//         df: {
//             fieldtype: "Link",
//             options: "Vehicle",
//             fieldname: "modal_vehicle",
//             placeholder: __("Select Vehicle..."),
//             only_input: true,
//             get_query: () => {
//                 if (is_outsource_checked()) {
//                     return {
//                         query: "fleeto.api.truck_driver_assign.vehicle_query_for_way_bill",
//                         filters: { outsource_transport: 1 }
//                     };
//                 }

//                 if (master_flags.allow_all_driver_vehicle) {
//                     return {
//                         filters: {
//                             custom_allocation_status: ["in", ["Available", ""]]
//                         }
//                     };
//                 }

//                 return {
//                     query: "fleeto.api.truck_driver_assign.vehicle_query_for_way_bill",
//                     filters: {
//                         project: so_project || "",
//                         customer: so_project ? "" : (so_customer || ""),
//                         company: company_val || "",
//                         current_vehicle: d._vehicle_ctrl ? (d._vehicle_ctrl.get_value() || "") : ""
//                     }
//                 };
//             }
//         },
//         render_input: true
//     });
//     if (d._vehicle_ctrl.$input) d._vehicle_ctrl.$input.css({ height: "28px", "font-size": "12px" });

//     const on_vehicle_change = frappe.utils.debounce(async () => {
//         if (d._fleeto_syncing_fleet) return;

//         const veh = (d._vehicle_ctrl.get_value() || "").trim();
//         if (veh === d._fleet_state.vehicle) return;
//         d._fleet_state.vehicle = veh;

//         if (!veh) {
//             if (!master_flags.allow_all_driver_vehicle) {
//                 set_fleet_values({ driver: "", driver_name: "" });
//             }
//             set_fleet_values({ transporter: "" });
//             return;
//         }

//         if (is_outsource_checked()) {
//             sync_outsource_fleet_reference(veh, null, d, set_fleet_values);
//             return;
//         }

//         if (!so_project && !so_customer) return;

//         const req_id = ++d._fleet_state.veh_req;
//         const key = ["veh", veh, so_project, so_customer, company_val].join("|");

//         set_busy($veh_wrap, true);
//         try {
//             let res = mbs_cache_get(_mbs_fleet_cache, key, MBS_CACHE_TTL);
//             if (!res) {
//                 const [fleet, veh_row] = await Promise.all([
//                     frappe.xcall("fleeto.api.truck_driver_assign.get_fleet_details_for_vehicle", {
//                         vehicle: veh,
//                         project: so_project || "",
//                         customer: so_customer || "",
//                         company: company_val || "",
//                         way_bill_name: "",
//                         outsource_transport: 0
//                     }),
//                     frappe.db.get_value("Vehicle", veh, "custom_transporter")
//                 ]);
//                 res = {
//                     fleet: fleet || {},
//                     transporter: veh_row && veh_row.message && veh_row.message.custom_transporter
//                 };
//                 mbs_cache_set(_mbs_fleet_cache, key, res);
//             }

//             if (req_id !== d._fleet_state.veh_req) return;

//             const fleet = Object.assign({}, res.fleet);
//             if (res.transporter && !fleet.transporter) fleet.transporter = res.transporter;

//             await modal_apply_fleet_sync_result(fleet, "vehicle");
//         } catch (e) {
//             console.error(e);
//         } finally {
//             if (req_id === d._fleet_state.veh_req) set_busy($veh_wrap, false);
//         }
//     }, 250);

//     d._vehicle_ctrl.change = on_vehicle_change;

//     // Driver Link Control
//     d._driver_ctrl = frappe.ui.form.make_control({
//         parent: $drv_wrap[0],
//         df: {
//             fieldtype: "Link",
//             options: "Driver",
//             fieldname: "modal_driver",
//             placeholder: __("Select Driver..."),
//             only_input: true,
//             get_query: () => {
//                 if (is_outsource_checked()) {
//                     return { filters: { custom_driver_type: "Hired Employee" } };
//                 }

//                 if (master_flags.allow_all_driver_vehicle) {
//                     return {
//                         filters: {
//                             custom_allocation_status: ["in", ["Available", ""]]
//                         }
//                     };
//                 }

//                 return {
//                     query: "fleeto.api.truck_driver_assign.driver_query_for_way_bill",
//                     filters: {
//                         project: so_project || "",
//                         customer: so_project ? "" : (so_customer || ""),
//                         company: company_val || "",
//                         current_driver: d._driver_ctrl ? (d._driver_ctrl.get_value() || "") : ""
//                     }
//                 };
//             }
//         },
//         render_input: true
//     });
//     if (d._driver_ctrl.$input) d._driver_ctrl.$input.css({ height: "28px", "font-size": "12px" });

//     const on_driver_change = frappe.utils.debounce(async () => {
//         if (d._fleeto_syncing_fleet) return;

//         const drv = (d._driver_ctrl.get_value() || "").trim();
//         if (drv === d._fleet_state.driver) return;
//         d._fleet_state.driver = drv;

//         if (!drv) {
//             if (!master_flags.allow_all_driver_vehicle) {
//                 set_fleet_values({ vehicle: "" });
//             }
//             set_fleet_values({ driver_name: "" });
//             return;
//         }

//         if (is_outsource_checked()) {
//             frappe.db.get_value("Driver", drv, ["driver_name", "full_name"]).then((r) => {
//                 const row = r && r.message;
//                 if (row && (d._driver_ctrl.get_value() || "").trim() === drv) {
//                     $drv_name.val(row.driver_name || row.full_name || "");
//                 }
//             });
//             sync_outsource_fleet_reference(null, drv, d, set_fleet_values);
//             return;
//         }

//         const req_id = ++d._fleet_state.drv_req;
//         const key = ["drv", drv, so_project, so_customer, company_val].join("|");

//         set_busy($drv_wrap, true);
//         try {
//             let res = mbs_cache_get(_mbs_fleet_cache, key, MBS_CACHE_TTL);
//             if (!res) {
//                 const fleet_promise = (so_project || so_customer)
//                     ? frappe.xcall("fleeto.api.truck_driver_assign.get_fleet_details_for_driver", {
//                         driver: drv,
//                         project: so_project || "",
//                         customer: so_customer || "",
//                         company: company_val || "",
//                         way_bill_name: "",
//                         outsource_transport: 0
//                     })
//                     : Promise.resolve({});

//                 const [fleet, drv_row] = await Promise.all([
//                     fleet_promise,
//                     frappe.db.get_value("Driver", drv, ["driver_name", "full_name"])
//                 ]);

//                 const row = (drv_row && drv_row.message) || {};
//                 res = {
//                     fleet: fleet || {},
//                     driver_name: row.driver_name || row.full_name || ""
//                 };
//                 mbs_cache_set(_mbs_fleet_cache, key, res);
//             }

//             if (req_id !== d._fleet_state.drv_req) return;

//             $drv_name.val(res.driver_name || "");

//             if (so_project || so_customer) {
//                 await modal_apply_fleet_sync_result(res.fleet, "driver");
//             }
//         } catch (e) {
//             console.error(e);
//         } finally {
//             if (req_id === d._fleet_state.drv_req) set_busy($drv_wrap, false);
//         }
//     }, 250);

//     d._driver_ctrl.change = on_driver_change;

//     // Transporter Link Control
//     d._transporter_ctrl = frappe.ui.form.make_control({
//         parent: d.$wrapper.find("#fleet_transporter_ctrl_wrapper")[0],
//         df: {
//             fieldtype: "Link",
//             options: "Supplier",
//             fieldname: "modal_transporter",
//             placeholder: __("Select Transporter..."),
//             only_input: true,
//             get_query: () => {
//                 if (is_outsource_checked()) {
//                     return {
//                         filters: { is_transporter: 1 }
//                     };
//                 }
//                 return {
//                     filters: {
//                         is_transporter: 1,
//                         supplier_group: "Subcontractors & Transport"
//                     }
//                 };
//             }
//         },
//         render_input: true
//     });
//     if (d._transporter_ctrl.$input) d._transporter_ctrl.$input.css({ height: "28px", "font-size": "12px" });

//     d.$wrapper.on("change", "#chk_outsource_transport", function() {
//         set_fleet_values({ vehicle: "", driver: "", driver_name: "", transporter: "" });
//     });

//     function apply_common_fleet(on) {
//         if (on) {
//             set_fleet_values({
//                 vehicle: fleet_context.in_vehicle || "",
//                 driver: fleet_context.in_driver || "",
//                 driver_name: fleet_context.in_driver_name || "",
//                 transporter: fleet_context.in_transporter || ""
//             });
//         } else {
//             set_fleet_values({ vehicle: "", driver: "", driver_name: "", transporter: "" });
//         }
//     }

//     d.$wrapper.on("change", "#chk_assign_common_fleet", function() {
//         apply_common_fleet($(this).is(":checked"));
//     });

//     // Route Master Link Controls
//     d.$wrapper.find(".route-link-cell").each(function() {
//         const $cell = $(this);
//         const idx = parseInt($cell.data("idx"));
//         const initial_val = $cell.data("initial-value") || "";

//         const route_ctrl = frappe.ui.form.make_control({
//             parent: $cell[0],
//             df: {
//                 fieldtype: "Link",
//                 options: "Transport Route",
//                 fieldname: "route_master",
//                 placeholder: __("Select Route..."),
//                 only_input: true,
//                 get_query: () => {
//                     if (master_flags.allow_all_routes) return {};
//                     if (!so_project && !so_customer) return { filters: { name: ["in", []] } };
//                     return {
//                         query: "fleeto.api.project_route.waybill_route_query",
//                         filters: {
//                             project: so_project || "",
//                             customer: so_project ? "" : (so_customer || "")
//                         }
//                     };
//                 }
//             },
//             render_input: true
//         });

//         route_ctrl.set_input(initial_val);
//         if (route_ctrl.$input) {
//             route_ctrl.$input.css({ height: "28px", "font-size": "12px", "font-weight": "500" });
//         }

//         route_ctrl.change = function() {
//             const chosen_route = (this.get_value() || "").trim();
//             const $row = $cell.closest(".modal-route-row");
//             let target_r = routes[idx];

//             if (target_r) {
//                 target_r.project_route = chosen_route;
//                 target_r.route_master = chosen_route;
//                 target_r.route_name = chosen_route;
//             }

//             if (!chosen_route) return;

//             function apply_rates(rates) {
//                 $row.find(".route-path-cell").text(`${rates.loading || "-"} ➔ ${rates.off_loading || "-"}`);
//                 $row.find(".route-diesel-cell").text(format_currency(flt(rates.diesel_amount || 0)));
//                 $row.find(".route-trip-cell").text(format_currency(flt(rates.trip_amount || 0)));

//                 if (target_r) {
//                     target_r.loading = rates.loading || "";
//                     target_r.off_loading = rates.off_loading || "";
//                     target_r.diesel_amount = flt(rates.diesel_amount || 0);
//                     target_r.trip_amount = flt(rates.trip_amount || 0);
//                     target_r.km = flt(rates.km || 0);
//                     target_r.diesel_liters = flt(rates.diesel_liters || 0);
//                     target_r.diesel_price = flt(rates.diesel_price || 0);
//                     target_r.fuel_average = flt(rates.fuel_average || 0);
//                 }

//                 if (rates.activity && !is_outbound) {
//                     $row.find(".route-activity-select").val(rates.activity);
//                     if (target_r) target_r.activity = rates.activity;
//                     sync_materials_with_route_activity(rates.activity);
//                 }
//             }

//             if (so_project) {
//                 frappe.xcall("fleeto.api.project_route.get_project_route_rates", {
//                     project: so_project,
//                     transport_route: chosen_route
//                 }).then((rates) => apply_rates(rates || {}));
//             } else {
//                 frappe.db.get_value(
//                     "Transport Route",
//                     chosen_route,
//                     ["route_name", "activity", "loading", "off_loading", "route_type"]
//                 ).then((r) => apply_rates((r && r.message) || {}));
//             }
//         };
//     });

//     function sync_materials_with_route_activity(activity) {
//         activity = (activity || "").trim().toLowerCase();
//         d.$wrapper.find(".modal-material-row").each(function() {
//             let is_selected = $(this).find(".material-select-chk").is(":checked");
//             if (!is_selected) return;

//             let $in =$(this).find(".material-in-chk");
//             let $out =$(this).find(".material-out-chk");

//             if (activity === "inbound") {
//                 if (!$in.is(":disabled")) $in.prop("checked", true);
//                 if (!$out.is(":disabled")) $out.prop("checked", false);
//             } else if (activity === "outbound") {
//                 const in_done = parseInt($(this).attr("data-in-done")) === 1;
//                 const can_out = !master_flags.require_in_before_out || in_done;
//                 if (!$out.is(":disabled")) $out.prop("checked", can_out);
//                 if (!$in.is(":disabled")) $in.prop("checked", false);
//             } else if (activity === "direct") {
//                 if (!$in.is(":disabled")) $in.prop("checked", true);
//                 if (!$out.is(":disabled")) $out.prop("checked", true);
//             }
//         });
//     }

//     d.$wrapper.on("change", ".route-activity-select", function() {
//         sync_materials_with_route_activity($(this).val());
//     });

//     d.$wrapper.on("change", ".material-in-chk", function() {
//         let current_act = (d.$wrapper.find(".route-activity-select").val() || "").trim().toLowerCase();
//         if (current_act !== "direct" && $(this).is(":checked")) {
//             let $out =$(this).closest("tr").find(".material-out-chk");
//             if (!$out.is(":disabled")) $out.prop("checked", false);
//         }
//     });

//     d.$wrapper.on("change", ".material-out-chk", function() {
//         let current_act = (d.$wrapper.find(".route-activity-select").val() || "").trim().toLowerCase();
//         if (current_act !== "direct" && $(this).is(":checked")) {
//             let $in =$(this).closest("tr").find(".material-in-chk");
//             if (!$in.is(":disabled")) $in.prop("checked", false);
//         }
//     });

//     d.$wrapper.on("change", ".material-select-chk", function() {
//         let $row =$(this).closest(".modal-material-row");
//         let is_checked = $(this).is(":checked");
//         let current_act = (d.$wrapper.find(".route-activity-select").val() || target_movement).trim().toLowerCase();

//         let $in =$row.find(".material-in-chk");
//         let $out =$row.find(".material-out-chk");

//         if (is_checked) {
//             if (current_act === "inbound") {
//                 if (!$in.is(":disabled")) $in.prop("checked", true);
//                 if (!$out.is(":disabled")) $out.prop("checked", false);
//             } else if (current_act === "outbound") {
//                 const in_done = parseInt($row.attr("data-in-done")) === 1;
//                 const can_out = !master_flags.require_in_before_out || in_done;
//                 if (!$out.is(":disabled")) $out.prop("checked", can_out);
//                 if (!$in.is(":disabled")) $in.prop("checked", false);
//             } else if (current_act === "direct") {
//                 if (!$in.is(":disabled")) $in.prop("checked", true);
//                 if (!$out.is(":disabled")) $out.prop("checked", true);
//             }
//         } else {
//             if (!$in.is(":disabled")) $in.prop("checked", false);
//             if (!$out.is(":disabled")) $out.prop("checked", false);
//         }
//     });

//     d.$wrapper.on("change", "#modal_select_all_routes", function() {
//         d.$wrapper.find(".route-select-chk").prop("checked", $(this).is(":checked"));
//     });

//     d.$wrapper.on("change", "#modal_select_all_materials", function() {
//         const checked = $(this).is(":checked");
//         d.$wrapper.find(".material-select-chk").prop("checked", checked).trigger("change");
//     });

//     d.show();

//     if (has_prev_fleet && d.$wrapper.find("#chk_assign_common_fleet").is(":checked")) {
//         apply_common_fleet(true);
//     }

//     if (is_outbound) {
//         sync_materials_with_route_activity("outbound");
//     }
// }

// function get_master_flags(project, customer) {
//     const default_flags = {
//         allow_all_routes: false,
//         allow_all_driver_vehicle: false,
//         require_in_before_out: false
//     };

//     let doctype = "";
//     let name = "";
//     if (project) {
//         doctype = "Project";
//         name = project;
//     } else if (customer) {
//         doctype = "Customer";
//         name = customer;
//     } else {
//         return Promise.resolve(default_flags);
//     }

//     const key = `${doctype}::${name}`;
//     if (_mbs_flags_cache.has(key)) return _mbs_flags_cache.get(key);

//     const fields = ["custom_allow_all_routes", "custom_allow_all_driver_and_vehicle"];
//     if (doctype === "Project") fields.push("custom_require_material_in_before_out");

//     const promise = frappe.db.get_value(doctype, name, fields).then((r) => {
//         const m = (r && r.message) || {};
//         return {
//             allow_all_routes: Boolean(cint(m.custom_allow_all_routes)),
//             allow_all_driver_vehicle: Boolean(cint(m.custom_allow_all_driver_and_vehicle)),
//             require_in_before_out: Boolean(cint(m.custom_require_material_in_before_out))
//         };
//     }).catch((e) => {
//         console.warn("Could not load master flags", e);
//         _mbs_flags_cache.delete(key);
//         return default_flags;
//     });

//     _mbs_flags_cache.set(key, promise);
//     return promise;
// }

// function sync_outsource_fleet_reference(vehicle, driver, d, set_fleet_values) {
//     frappe.xcall("fleeto.fleeto.doctype.project_waybill.project_waybill.get_previous_outsource_fleet_by_reference", {
//         vehicle: vehicle,
//         driver: driver,
//         current_waybill: ""
//     }).then((msg) => {
//         if (!msg) return;

//         const vals = {};
//         if (vehicle && msg.driver) {
//             vals.driver = msg.driver;
//             vals.driver_name = msg.driver_name || "";
//         }
//         if (driver && msg.vehicle) {
//             vals.vehicle = msg.vehicle;
//         }
//         if (msg.transporter) {
//             vals.transporter = msg.transporter;
//         }
//         set_fleet_values(vals);
//     }).catch((e) => console.error(e));
// }

// function create_waybill_in_background(sales_order_id, selected_activity, context, report) {
//     frappe.dom.freeze(__("Creating Project Waybill..."));

//     const res_so = context.res_so || {};
//     const selected_routes = context.selected_routes || [];
//     const selected_materials = context.selected_materials || [];
//     const containers = context.containers || [];

//     let final_movement = "Material-In";
//     if (selected_activity === "direct") {
//         final_movement = "Direct";
//     } else if (selected_activity === "outbound") {
//         final_movement = "Material-Out";
//     }

//     let total_km = 0, total_diesel = 0, total_trip = 0;
//     let route_details_rows = [];

//     selected_routes.forEach(r => {
//         const km = flt(r.km);
//         const diesel = flt(r.diesel_amount);
//         const trip = flt(r.trip_amount);
//         total_km += km;
//         total_diesel += diesel;
//         total_trip += trip;

//         route_details_rows.push({
//             doctype: "Route Details",
//             route_master: r.project_route || r.route_master || "",
//             route_name: r.route_name || "",
//             activity: r.activity || (final_movement === "Direct" ? "Direct" : (final_movement === "Material-Out" ? "Outbound" : "Inbound")),
//             loading: r.loading || "",
//             off_loading: r.off_loading || "",
//             route_type: r.route_type || "OneWay",
//             required_time: flt(r.required_time),
//             km: km,
//             fuel_average: flt(r.fuel_average),
//             diesel_liters: flt(r.diesel_liters),
//             diesel_price: flt(r.diesel_price),
//             diesel_amount: diesel,
//             trip_amount: trip,
//             shipment_number: r.shipment_number || ""
//         });
//     });

//     let material_details_rows = [];
//     selected_materials.forEach(m => {
//         material_details_rows.push({
//             doctype: "Waybill Material Details",
//             material: m.material || "",
//             customer_name: m.customer_name || "",
//             qty: flt(m.qty),
//             pallet_qty: flt(m.pallet_qty),
//             unique_name: m.unique_name,
//             material_in: cint(m.material_in),
//             material_out: cint(m.material_out)
//         });
//     });

//     const waybill_doc = {
//         doctype: "Project Waybill",
//         booking_number: sales_order_id,
//         material_movement: final_movement,
//         customer: res_so.customer || "",
//         company: res_so.company || "",
//         project: res_so.project || res_so.custom_booking_project || "",
//         project_name: res_so.custom_project_name || "",
//         customer_po: res_so.customer_po || "",
//         cro_number: res_so.custom_cro_number || res_so.custom_order_number_or_cro_number || "",
//         delivery_number: res_so.custom_delivery_number || "",
//         remarks: res_so.custom_project_name || res_so.custom_remarks || "",
//         trailer_type: res_so.custom_trailer_type || "FLAT BED",
//         material: res_so.custom_material || "",
//         weight: flt(res_so.custom_weight || 0),
//         truck_qty: cint(res_so.custom_truck_qty || 1),
//         pallet_qty: cint(res_so.custom_pallet_qty || 0),
//         operation_type: res_so.custom_operation_type ? res_so.custom_operation_type.toUpperCase() : "FULL CONTAINER",
//         shipment_number:res_so.custom_shipment_number || "",

//         vehicle: context.vehicle || "",
//         driver: context.driver || "",
//         driver_name: context.driver_name || "",
//         transporter: context.transporter || "",
//         outsource_transport: cint(context.outsource_transport || 0),

//         total_trip_km: cint(total_km),
//         total_diesel_cost: flt(total_diesel, 2),
//         total_trip_amount: flt(total_trip, 2),
//         legs: selected_routes.length,
//         loading_location: selected_routes.length ? selected_routes[0].loading || "" : "",
//         delivery_location: selected_routes.length ? selected_routes[selected_routes.length - 1].off_loading || "" : "",

//         route_details: route_details_rows,
//         material_details: material_details_rows
//     };

//     frappe.call({
//         method: "frappe.client.insert",
//         args: { doc: waybill_doc },
//         callback: function(r) {
//             frappe.dom.unfreeze();
//             if (r.message && r.message.name) {
//                 const pwb_name = r.message.name;
//                 frappe.show_alert({
//                     message: __("Project Waybill <a href='/app/project-waybill/{0}'><b>{0}</b></a> created successfully.", [pwb_name]),
//                     indicator: "green"
//                 }, 7);

//                 _mbs_fleet_cache.clear();
//                 _mbs_so_cache.clear();

//                 if (report) {
//                     report.refresh();
//                 }
//             }
//         },
//         error: function(err) {
//             frappe.dom.unfreeze();
//             frappe.msgprint({
//                 title: __("Failed to Create Waybill"),
//                 indicator: "red",
//                 message: (err && err.message) || __("An error occurred while saving the Project Waybill.")
//             });
//         }
//     });
// }

/* =====================================================================
 * Material Booking Summary - Report JS
 * Includes:
 *  - Cache-busting Hard Reload (Ctrl + Shift + R behavior) on report enter
 *  - Master flags cache with custom_require_material_in_before_out
 *  - Driver Iqama, Phone & In/Out Transporter Telemetry
 *  - In-memory TTL caches for fleet & Sales Order metadata
 *  - Debounced + de-duplicated fleet change handlers
 *  - Parallel fetching for waybills, pending data, and master flags
 *  - custom_loading and custom_off_loading fields after Plant
 * ===================================================================== */

const MBS_CACHE_TTL = 60 * 1000;
const MBS_SO_TTL = 30 * 1000;

const _mbs_flags_cache = new Map();
const _mbs_fleet_cache = new Map();
const _mbs_so_cache = new Map();

function mbs_cache_get(map, key, ttl) {
    const hit = map.get(key);
    if (hit && Date.now() - hit.ts < ttl) return hit.value;
    if (hit) map.delete(key);
    return null;
}

function mbs_cache_set(map, key, value) {
    map.set(key, { ts: Date.now(), value: value });
    return value;
}

frappe.query_reports["Material Booking Summary"] = {
    filters: [
        {
            fieldname: "from_date",
            label: __("From Date"),
            fieldtype: "Date",
            "default": frappe.datetime.month_start()
        },
        {
            fieldname: "to_date",
            label: __("To Date"),
            fieldtype: "Date",
            "default": frappe.datetime.get_today()
        },
        {
            fieldname: "project",
            label: __("Project"),
            fieldtype: "Link",
            options: "Project",
            default: "PROJ-0011"
        },
        {
            fieldname: "sales_order",
            label: __("Sales Order"),
            fieldtype: "Link",
            options: "Sales Order",
            get_query: () => {
                const project = frappe.query_report.get_filter_value("project");
                if (project) {
                    return {
                        filters: {
                            custom_booking_project: project
                        }
                    };
                }
                return {};
            }
        },
        {
            fieldname: "custom_order_number_or_cro_number",
            label: __("Order / CRO No"),
            fieldtype: "Data"
        },
        {
            fieldname: "custom_shipment_number",
            label: __("Shipment Number"),
            fieldtype: "Data"
        },
        {
            fieldname: "custom_delivery_number",
            label: __("Sales Order Number"),
            fieldtype: "Data"
        },
        {
            fieldname: "customer",
            label: __("Customer"),
            fieldtype: "Link",
            options: "Customer"
        }
    ],

    formatter: function(value, row, column, data, default_formatter) {
        if (column.fieldname === "sales_order_display" && data && data.sales_order_display) {
            return data.sales_order_display;
        }

        if (column.fieldname === "action_btns" && data && data.action_btns) {
            return data.action_btns;
        }

        value = default_formatter(value, row, column, data);

        const text_override_fields = [
            "waybill_in", "waybill_out", 
            "driver_in", "driver_out", 
            "vehicle_in", "vehicle_out",
            "driver_iqama_in", "driver_iqama_out",
            "driver_phone_in", "driver_phone_out",
            "transporter_in", "transporter_out",
            "so_loading", "so_off_loading"
        ];

        if (text_override_fields.includes(column.fieldname) && data && data[column.fieldname]) {
            return data[column.fieldname];
        }

        if (column.fieldname === "operation_activity_in" && data && data.operation_activity_in) {
            return `<span class="badge badge-info">${data.operation_activity_in}</span>`;
        }

        if (column.fieldname === "operation_activity_out" && data && data.operation_activity_out) {
            return `<span class="badge badge-primary">${data.operation_activity_out}</span>`;
        }

        if (["in_status", "out_status"].includes(column.fieldname) && data && data[column.fieldname]) {
            if (data[column.fieldname] === "Completed") {
                return `<span class="indicator-pill green">${__("Completed")}</span>`;
            } else if (data[column.fieldname] === "Pending") {
                return `<span class="indicator-pill orange">${__("Pending")}</span>`;
            }
        }

        if (["in_balance_qty", "out_balance_qty"].includes(column.fieldname) && data && data[column.fieldname] !== null && data[column.fieldname] !== undefined) {
            const num = parseInt(data[column.fieldname]);
            if (num > 0) {
                return `<span style="color: #d97706; font-weight: 700;">${num}</span>`;
            } else {
                return `<span style="color: #16a34a; font-weight: 600;">0</span>`;
            }
        }

        if (["in_completed_qty", "out_completed_qty"].includes(column.fieldname) && data && data[column.fieldname] !== null && data[column.fieldname] !== undefined) {
            return `<span style="color: #2563eb; font-weight: 700;">${data[column.fieldname]}</span>`;
        }

        return value;
    },

    onload: function(report) {
        // =====================================================================
        // HARD RELOAD / CACHE-BUST LOGIC (Ctrl + Shift + R behavior)
        // =====================================================================
        const reload_token = "mbs_hard_reloaded";
        if (!sessionStorage.getItem(reload_token)) {
            sessionStorage.setItem(reload_token, "true");
            const url = new URL(window.location.href);
            url.searchParams.set("_bust", Date.now());
            window.location.replace(url.href);
            return;
        }

        // Clean up token when leaving the report so returning forces a reload again
        window.addEventListener("beforeunload", function() {
            sessionStorage.removeItem(reload_token);
        });

        // Clear in-memory caches and Frappe model tables
        _mbs_flags_cache.clear();
        _mbs_fleet_cache.clear();
        _mbs_so_cache.clear();

        if (frappe.model && frappe.model.clear_table) {
            frappe.model.clear_table("Project Waybill");
            frappe.model.clear_table("Sales Order");
        }

        if (!$("#booking_interactive_dashboard_container").length) {
            $(report.page.main).find(".report-wrapper").before(`
                <div id="booking_interactive_dashboard_container" style="padding: 12px 15px 0 15px;"></div>
            `);
        }

        // =====================================================================
        // CUSTOM EXCEL EXPORT BUTTONS
        // =====================================================================
        report.page.add_inner_button(__("Excel Export"), function() {
            const filters = report.get_values();
            const method = "fleeto.fleeto.report.material_booking_summary.material_booking_summary.export_custom_excel";
            const download_url = `/api/method/${method}?filters=${encodeURIComponent(JSON.stringify(filters))}`;
            window.open(download_url, "_blank");
        }, __("Export"));

        report.page.add_inner_button(__("Excel Export Requested"), function() {
            const filters = report.get_values();
            const method = "fleeto.fleeto.report.material_booking_summary.material_booking_summary.export_template_excel";
            const download_url = `/api/method/${method}?filters=${encodeURIComponent(JSON.stringify(filters))}`;
            window.open(download_url, "_blank");
        }, __("Export"));

        $(document).off("click.select_dashboard_row").on("click.select_dashboard_row", ".dt-row", function(e) {
            if ($(e.target).closest(".dispatch-booking-btn, .btn-view-dashboard-row, a").length) return;

            const row_idx = $(this).data("row-index");
            if (row_idx !== undefined && report.data && report.data[row_idx]) {
                $(".dt-row").removeClass("row-selected-active");
                $(this).addClass("row-selected-active");

                let selected_so = report.data[row_idx].sales_order || report.data[row_idx]._parent_so;
                if (!selected_so) {
                    for (let i = row_idx; i >= 0; i--) {
                        if (report.data[i].sales_order) {
                            selected_so = report.data[i].sales_order;
                            break;
                        }
                    }
                }
                if (selected_so) {
                    report._active_dashboard_so = selected_so;
                    load_and_render_booking_dashboard(selected_so, report);
                }
            }
        });

        $(document).off("click.view_dashboard_row").on("click.view_dashboard_row", ".btn-view-dashboard-row", function(e) {
            e.preventDefault();
            e.stopPropagation();

            const order_name = $(this).data("order");
            if (order_name) {
                const $row =$(this).closest(".dt-row");
                $(".dt-row").removeClass("row-selected-active");
                $row.addClass("row-selected-active");

                report._active_dashboard_so = order_name;
                load_and_render_booking_dashboard(order_name, report);
                $('html, body').animate({
                    scrollTop: $("#booking_interactive_dashboard_container").offset().top - 80
                }, 300);
            }
        });

        $(document).off("click.dispatch_booking").on("click.dispatch_booking", ".dispatch-booking-btn", function(e) {
            e.preventDefault();
            e.stopPropagation();
            const btn = $(this);
            const order_name = btn.data("order");
            const movement = btn.data("movement") || "Material-In";
            const unique_name = btn.data("unique-name") || "";
            const has_any_waybill = parseInt(btn.data("has-any-waybill") || 0) === 1;

            const in_driver = btn.data("in-driver") || "";
            const in_driver_name = btn.data("in-driver-name") || "";
            const in_vehicle = btn.data("in-vehicle") || "";
            const in_transporter = btn.data("in-transporter") || "";

            open_dynamic_waybill_modal(order_name, movement, unique_name, {
                has_any_waybill: has_any_waybill,
                in_driver: in_driver,
                in_driver_name: in_driver_name,
                in_vehicle: in_vehicle,
                in_transporter: in_transporter
            }, report);
        });
    },

    after_datatable_render: function() {
        const report = frappe.query_report;
        if (!report) return;

        if (report.data && report.data.length > 0) {
            const active_so = report._active_dashboard_so;
            const so_still_exists = active_so && report.data.some(d => d.sales_order === active_so || d._parent_so === active_so);

            if (active_so && so_still_exists) {
                load_and_render_booking_dashboard(active_so, report);
            } else {
                report._active_dashboard_so = null;
                render_global_summary_dashboard(report);
            }
        } else {
            report._active_dashboard_so = null;
            $("#booking_interactive_dashboard_container").html(`
                <div style="background: #ffffff; border: 1px dashed #cbd5e1; border-radius: 8px; padding: 24px; text-align: center; color: #64748b; margin-bottom: 14px;">
                    <i class="fa fa-filter" style="font-size: 24px; margin-bottom: 8px; opacity: 0.5;"></i>
                    <p style="margin: 0; font-size: 13px; font-weight: 600;">${__("No bookings match the selected filters.")}</p>
                </div>
            `);
        }
    }
};

/**
 * DEFAULT VIEW: Renders all Sales Orders combined
 */
function render_global_summary_dashboard(report) {
    const container = $("#booking_interactive_dashboard_container");
    if (!container.length || !report.data || !report.data.length) return;

    let total_est = 0;
    let total_in_done = 0;
    let total_out_done = 0;
    let total_bal = 0;
    let total_weight = 0;
    let total_pallets = 0;

    const orders_map = new Map();
    const unique_customers = new Set();
    const unique_projects = new Set();

    report.data.forEach(r => {
        const so_id = r.sales_order || r._parent_so;
        if (!so_id) return;

        total_weight += flt(r.qty || 0);
        total_pallets += flt(r.pallet_qty || 0);

        if (r.project_name && r.project_name !== "-") unique_projects.add(r.project_name);
        if (r.material_customer_name && r.material_customer_name !== "-") unique_customers.add(r.material_customer_name);

        if (!orders_map.has(so_id)) {
            orders_map.set(so_id, {
                so_name: so_id,
                project: r.project_name || "-",
                customer: r.material_customer_name || "-",
                booking_date: r.booking_date || "-",
                est: cint(r.in_est_qty || 1),
                in_done: cint(r.in_completed_qty || 0),
                out_done: cint(r.out_completed_qty || 0),
                bal: cint(r.in_balance_qty || 0),
                materials: []
            });
            total_est += cint(r.in_est_qty || 1);
            total_in_done += cint(r.in_completed_qty || 0);
            total_out_done += cint(r.out_completed_qty || 0);
            total_bal += cint(r.in_balance_qty || 0);
        }

        const match_in = (r.waybill_in || "").match(/app\/project-waybill\/([^'"]+)/);
        const wb_in_id = match_in ? match_in[1] : "";

        const match_out = (r.waybill_out || "").match(/app\/project-waybill\/([^'"]+)/);
        const wb_out_id = match_out ? match_out[1] : "";

        const op_in_str = (r.operation_activity_in || "").trim().toLowerCase();
        const op_out_str = (r.operation_activity_out || "").trim().toLowerCase();

        const is_direct = Boolean(
            (wb_in_id && wb_out_id && wb_in_id === wb_out_id) &&
            (op_in_str === "direct" || op_out_str === "direct")
        );

        orders_map.get(so_id).materials.push({
            material: r.material || "General Cargo",
            qty: flt(r.qty || 0),
            pallet_qty: flt(r.pallet_qty || 0),
            is_direct: is_direct,
            direct_wb: r.waybill_in || r.waybill_out,
            in_wb: r.waybill_in,
            out_wb: r.waybill_out,
            in_veh: r.vehicle_in || "-",
            out_veh: r.vehicle_out || "-",
            in_drv: r.driver_in || "-",
            out_drv: r.driver_out || "-",
            in_transporter: r.transporter_in || "-",
            out_transporter: r.transporter_out || "-",
            in_iqama: r.driver_iqama_in || "-",
            out_iqama: r.driver_iqama_out || "-",
            in_phone: r.driver_phone_in || "-",
            out_phone: r.driver_phone_out || "-"
        });
    });

    const in_pct = total_est > 0 ? Math.min(Math.round((total_in_done / total_est) * 100), 100) : 0;
    const out_pct = total_est > 0 ? Math.min(Math.round((total_out_done / total_est) * 100), 100) : 0;
    const total_pct = Math.round((in_pct + out_pct) / 2);

    let all_orders_cards_html = "";
    orders_map.forEach(ord => {
        let mat_list_html = ord.materials.map((m, idx) => {
            if (m.is_direct) {
                return `
                    <div style="background: #faf5ff; border: 1px solid #e9d5ff; border-radius: 6px; padding: 6px 10px; margin-bottom: 5px; font-size: 11px;">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <strong>#${idx + 1} ${frappe.utils.escape_html(m.material)}</strong>
                            <span class="badge" style="background: #7c3aed; color: #fff; font-size: 9px; padding: 2px 5px;">DIRECT</span>
                        </div>
                        <div style="color: #475569; margin-top: 3px;">
                            Waybill: ${m.direct_wb || "-"} • Transporter: <strong>${frappe.utils.escape_html(m.in_transporter)}</strong><br>
                            Truck: <strong>${frappe.utils.escape_html(m.in_veh)}</strong> • Driver: <strong>${frappe.utils.escape_html(m.in_drv)}</strong> 
                            (${frappe.utils.escape_html(m.in_phone)} / Iqama: ${frappe.utils.escape_html(m.in_iqama)})
                        </div>
                    </div>
                `;
            }
            return `
                <div style="background: #ffffff; border: 1px solid #e2e8f0; border-radius: 6px; padding: 6px 10px; margin-bottom: 5px; font-size: 11px;">
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 3px;">
                        <strong>#${idx + 1} ${frappe.utils.escape_html(m.material)}</strong>
                        <span style="color: #64748b; font-size: 10px;">${format_number(m.qty)} KG • ${m.pallet_qty} P</span>
                    </div>
                    <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 4px; font-size: 10.5px;">
                        <div style="background: #f0fdf4; padding: 4px 6px; border-radius: 4px; border: 1px solid #bbf7d0;">
                            <span style="color: #166534; font-weight: 600;">In:</span> ${m.in_wb ? `${m.in_wb} (${m.in_veh})` : '<span class="text-muted">Pending</span>'}<br>
                            ${m.in_wb ? `<small style="color: #475569;">Tr: ${frappe.utils.escape_html(m.in_transporter)} • ${frappe.utils.escape_html(m.in_drv)} (${frappe.utils.escape_html(m.in_phone)})</small>` : ''}
                        </div>
                        <div style="background: #eff6ff; padding: 4px 6px; border-radius: 4px; border: 1px solid #bfdbfe;">
                            <span style="color: #1e40af; font-weight: 600;">Out:</span> ${m.out_wb ? `${m.out_wb} (${m.out_veh})` : '<span class="text-muted">Pending</span>'}<br>
                            ${m.out_wb ? `<small style="color: #475569;">Tr: ${frappe.utils.escape_html(m.out_transporter)} • ${frappe.utils.escape_html(m.out_drv)} (${frappe.utils.escape_html(m.out_phone)})</small>` : ''}
                        </div>
                    </div>
                </div>
            `;
        }).join("");

        all_orders_cards_html += `
            <div style="background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px 12px; margin-bottom: 8px;">
                <div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #e2e8f0; padding-bottom: 5px; margin-bottom: 7px;">
                    <div>
                        <button class="btn btn-xs btn-info btn-view-dashboard-row" data-order="${ord.so_name}" style="padding: 1px 6px; font-size: 10px; font-weight: 700; margin-right: 5px;">
                            <i class="fa fa-eye"></i> Focus
                        </button>
                        <strong style="font-size: 12px; color: #0f172a;">${ord.so_name}</strong>
                        <span style="font-size: 11px; color: #64748b; margin-left: 4px;">(${ord.customer})</span>
                    </div>
                    <span style="font-size: 10.5px; font-weight: 600; color: #475569;">
                        Done: ${ord.in_done} In / ${ord.out_done} Out of ${ord.est}
                    </span>
                </div>
                ${mat_list_html}
            </div>
        `;
    });

    const html = `
        <style>
            .bd-card-box { background: #ffffff; border-radius: 8px; border: 1px solid #e2e8f0; box-shadow: 0 1px 3px rgba(0,0,0,0.03); }
            .bd-stat-title { font-size: 11px; text-transform: uppercase; font-weight: 700; color: #64748b; letter-spacing: 0.5px; }
            .bd-stat-value { font-size: 20px; font-weight: 800; color: #0f172a; margin-top: 2px; }
            .bd-lbl { font-size: 11px; color: #64748b; font-weight: 600; }
            .bd-val { font-size: 12px; color: #1e293b; font-weight: 600; }
            .row-selected-active { background-color: #f0f7ff !important; outline: 1px solid #3b82f6; }
        </style>

        <div id="booking_dashboard_wrapper" style="margin-bottom: 14px;">
            <div style="background: linear-gradient(135deg, #1e293b, #0f172a); color: #ffffff; border-radius: 10px; padding: 13px 18px; margin-bottom: 12px; box-shadow: 0 3px 10px rgba(15, 23, 42, 0.08);">
                <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;">
                    <div>
                        <div style="display: flex; align-items: center; gap: 8px;">
                            <span class="badge badge-primary" style="font-size: 9.5px; padding: 2px 6px; border-radius: 4px; font-weight: 700;">FILTERED VIEW</span>
                            <h4 style="margin: 0; font-size: 17px; font-weight: 800; color: #ffffff;">Operational Summary (${orders_map.size} Orders)</h4>
                        </div>
                        <div style="margin-top: 3px; font-size: 12px; color: #94a3b8;">
                            <span>Active Projects: <strong>${Array.from(unique_projects).join(", ") || "-"}</strong></span>
                        </div>
                    </div>
                </div>
            </div>

            <div class="row" style="margin: 0 -5px 12px -5px;">
                <div class="col-md-3" style="padding: 0 5px;">
                    <div class="bd-card-box" style="padding: 12px;">
                        <div class="bd-stat-title">${__("Overall Dispatch Progress")}</div>
                        <div class="bd-stat-value text-primary">${total_pct}%</div>
                        <div class="progress" style="height: 6px; margin-top: 6px; border-radius: 3px; background: #f1f5f9;">
                            <div class="progress-bar bg-primary" style="width: ${total_pct}%;"></div>
                        </div>
                        <div style="font-size: 10px; color: #64748b; margin-top: 5px;">${format_number(total_weight)} Total KG Across Orders</div>
                    </div>
                </div>

                <div class="col-md-3" style="padding: 0 5px;">
                    <div class="bd-card-box" style="padding: 12px;">
                        <div class="bd-stat-title">${__("Total Planned Capacity")}</div>
                        <div class="bd-stat-value">${total_est} <span style="font-size: 12px; font-weight: 500; color: #64748b;">Loads / Trucks</span></div>
                        <div style="font-size: 10.5px; color: #64748b; margin-top: 10px;">Orders: <strong>${orders_map.size} Filtered Bookings</strong></div>
                    </div>
                </div>

                <div class="col-md-3" style="padding: 0 5px;">
                    <div class="bd-card-box" style="padding: 12px;">
                        <div class="bd-stat-title">${__("Total Dispatched Trips")}</div>
                        <div class="bd-stat-value text-success">${total_in_done + total_out_done} <span style="font-size: 12px; font-weight: 500; color: #64748b;">Completed</span></div>
                        <div style="font-size: 10.5px; color: #64748b; margin-top: 10px;"><strong>${total_in_done}</strong> Inbound • <strong>${total_out_done}</strong> Outbound</div>
                    </div>
                </div>

                <div class="col-md-3" style="padding: 0 5px;">
                    <div class="bd-card-box" style="padding: 12px; border-left: 4px solid #f59e0b;">
                        <div class="bd-stat-title">${__("Total Remaining Balance")}</div>
                        <div class="bd-stat-value text-warning">${total_bal} <span style="font-size: 12px; font-weight: 500; color: #64748b;">Pending</span></div>
                        <div style="font-size: 10.5px; color: #64748b; margin-top: 10px;">${__("Across filtered orders")}</div>
                    </div>
                </div>
            </div>

            <div class="row" style="margin: 0 -5px;">
                <div class="col-md-5" style="padding: 0 5px;">
                    <div class="bd-card-box" style="padding: 14px; margin-bottom: 10px;">
                        <h5 style="font-size: 12.5px; font-weight: 700; color: #0f172a; margin: 0 0 10px 0;">
                            <i class="fa fa-refresh text-primary mr-1"></i> ${__("Cumulative Movement Stages")}
                        </h5>
                        <div style="margin-bottom: 10px;">
                            <div style="display: flex; justify-content: space-between; font-size: 11.5px; margin-bottom: 3px;">
                                <strong>${__("Total Material In (Receiving)")}</strong>
                                <span><strong>${total_in_done}</strong> / ${total_est} Trips (${in_pct}%)</span>
                            </div>
                            <div class="progress" style="height: 6px; border-radius: 3px; background: #f1f5f9;">
                                <div class="progress-bar bg-info" style="width: ${in_pct}%;"></div>
                            </div>
                        </div>
                        <div>
                            <div style="display: flex; justify-content: space-between; font-size: 11.5px; margin-bottom: 3px;">
                                <strong>${__("Total Material Out (Delivery)")}</strong>
                                <span><strong>${total_out_done}</strong> / ${total_est} Trips (${out_pct}%)</span>
                            </div>
                            <div class="progress" style="height: 6px; border-radius: 3px; background: #f1f5f9;">
                                <div class="progress-bar bg-success" style="width: ${out_pct}%;"></div>
                            </div>
                        </div>
                    </div>

                    <div class="bd-card-box" style="padding: 14px;">
                        <h5 style="font-size: 12.5px; font-weight: 700; color: #0f172a; margin: 0 0 10px 0;">
                            <i class="fa fa-sliders text-primary mr-1"></i> ${__("Summary Fleet Metrics")}
                        </h5>
                        <div class="row" style="font-size: 11.5px;">
                            <div class="col-6 mb-2">
                                <div class="bd-lbl">${__("Total Bookings")}</div>
                                <div class="bd-val">${orders_map.size} Orders</div>
                            </div>
                            <div class="col-6 mb-2">
                                <div class="bd-lbl">${__("Total Weight")}</div>
                                <div class="bd-val">${format_number(total_weight)} KG</div>
                            </div>
                            <div class="col-6 mb-2">
                                <div class="bd-lbl">${__("Total Pallets")}</div>
                                <div class="bd-val">${total_pallets} Units</div>
                            </div>
                            <div class="col-6 mb-2">
                                <div class="bd-lbl">${__("Customers")}</div>
                                <div class="bd-val">${unique_customers.size} Unique</div>
                            </div>
                        </div>
                    </div>
                </div>

                <div class="col-md-7" style="padding: 0 5px;">
                    <div class="bd-card-box" style="padding: 14px; height: 100%;">
                        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
                            <h5 style="font-size: 12.5px; font-weight: 700; color: #0f172a; margin: 0;">
                                <i class="fa fa-truck text-muted mr-1"></i> ${__("Filtered Bookings Pipeline")} (${orders_map.size})
                            </h5>
                            <span class="text-muted small">${__("Click 'Focus' or 'View' to inspect")}</span>
                        </div>
                        <div style="max-height: 420px; overflow-y: auto; padding-right: 2px;">
                            ${all_orders_cards_html}
                        </div>
                    </div>
                </div>
            </div>
        </div>
    `;

    container.html(html);

    container.find("#btn_back_to_global_dash").on("click", function() {
        report._active_dashboard_so = null;
        $(".dt-row").removeClass("row-selected-active");
        render_global_summary_dashboard(report);
    });
}

/**
 * Cached Sales Order fetch
 */
async function get_cached_sales_order(sales_order_id) {
    const cached = mbs_cache_get(_mbs_so_cache, sales_order_id, MBS_SO_TTL);
    if (cached) return cached;

    try {
        const full_so = await frappe.db.get_doc("Sales Order", sales_order_id);
        return mbs_cache_set(_mbs_so_cache, sales_order_id, full_so || {});
    } catch (e) {
        console.warn("Could not retrieve sales order metadata:", e);
        return {};
    }
}

/**
 * SINGLE ORDER VIEW: Builds dashboard telemetry when a specific Sales Order is selected
 */
async function load_and_render_booking_dashboard(sales_order_id, report) {
    const container = $("#booking_interactive_dashboard_container");
    if (!container.length) return;

    const header_row = (report.data || []).find(r => r.sales_order === sales_order_id) || {};

    const est_trucks = cint(header_row.in_est_qty || 1);
    const cmpl_in_trucks = cint(header_row.in_completed_qty || 0);
    const cmpl_out_trucks = cint(header_row.out_completed_qty || 0);
    const bal_trucks = cint(header_row.in_balance_qty || 0);

    const in_progress = est_trucks > 0 ? Math.min(Math.round((cmpl_in_trucks / est_trucks) * 100), 100) : 0;
    const out_progress = est_trucks > 0 ? Math.min(Math.round((cmpl_out_trucks / est_trucks) * 100), 100) : 0;
    const wt_progress = Math.round((in_progress + out_progress) / 2);

    let total_qty = 0;
    let total_pallets = 0;
    const materials_pipeline = [];

    (report.data || []).forEach(r => {
        const belongs_to_so = (r.sales_order === sales_order_id) || (r._parent_so === sales_order_id);
        if (!belongs_to_so) return;

        total_qty += flt(r.qty || 0);
        total_pallets += flt(r.pallet_qty || 0);

        const match_in = (r.waybill_in || "").match(/app\/project-waybill\/([^'"]+)/);
        const wb_in_id = match_in ? match_in[1] : "";

        const match_out = (r.waybill_out || "").match(/app\/project-waybill\/([^'"]+)/);
        const wb_out_id = match_out ? match_out[1] : "";

        const op_in_str = (r.operation_activity_in || "").trim().toLowerCase();
        const op_out_str = (r.operation_activity_out || "").trim().toLowerCase();

        const is_direct = Boolean(
            (wb_in_id && wb_out_id && wb_in_id === wb_out_id) &&
            (op_in_str === "direct" || op_out_str === "direct")
        );

        const direct_wb_link = r.waybill_in || r.waybill_out;

        materials_pipeline.push({
            material: r.material || "General Cargo",
            customer_name: r.material_customer_name || "-",
            qty: flt(r.qty || 0),
            pallet_qty: flt(r.pallet_qty || 0),
            unique_name: r.unique_name || "",
            is_direct: is_direct,

            direct: {
                has_run: is_direct && !!direct_wb_link,
                waybill: direct_wb_link,
                vehicle: r.vehicle_in || r.vehicle_out || "-",
                driver: r.driver_in || r.driver_out || "-",
                driver_phone: r.driver_phone_in || r.driver_phone_out || "-",
                driver_iqama: r.driver_iqama_in || r.driver_iqama_out || "-",
                transporter: r.transporter_in || r.transporter_out || "-",
                loading: r.loading_in || r.loading_out || "-",
                offloading: r.offloading_in || r.offloading_out || "-",
                route_activity: r.route_activity_in || r.route_activity_out || "Direct",
                date: r.posting_date_in ? `${r.posting_date_in} ${r.posting_time_in || ""}` : "-"
            },

            inbound: {
                has_run: !is_direct && !!wb_in_id,
                waybill: r.waybill_in,
                vehicle: r.vehicle_in || "-",
                driver: r.driver_in || "-",
                driver_phone: r.driver_phone_in || "-",
                driver_iqama: r.driver_iqama_in || "-",
                transporter: r.transporter_in || "-",
                loading: r.loading_in || "-",
                offloading: r.offloading_in || "-",
                route_activity: r.route_activity_in || r.operation_activity_in || "Inbound",
                date: r.posting_date_in ? `${r.posting_date_in} ${r.posting_time_in || ""}` : "-"
            },

            outbound: {
                has_run: !is_direct && !!wb_out_id,
                waybill: r.waybill_out,
                vehicle: r.vehicle_out || "-",
                driver: r.driver_out || "-",
                driver_phone: r.driver_phone_out || "-",
                driver_iqama: r.driver_iqama_out || "-",
                transporter: r.transporter_out || "-",
                loading: r.loading_out || "-",
                offloading: r.offloading_out || "-",
                route_activity: r.route_activity_out || r.operation_activity_out || "Outbound",
                date: r.posting_date_out ? `${r.posting_date_out} ${r.posting_time_out || ""}` : "-"
            }
        });
    });

    const so_meta = await get_cached_sales_order(sales_order_id);

    if (report._active_dashboard_so && report._active_dashboard_so !== sales_order_id) return;

    const final_weight = flt(so_meta.custom_weight || total_qty);
    const final_pallets = flt(so_meta.custom_pallet_qty || total_pallets);

    const payload = {
        so: {
            name: sales_order_id,
            customer: so_meta.customer || "-",
            customer_name: header_row.customer_name || so_meta.customer_name || so_meta.customer,
            custom_booking_project: so_meta.custom_booking_project || "",
            custom_project_name: header_row.project_name || so_meta.custom_project_name || so_meta.custom_booking_project,
            custom_order_number_or_cro_number: header_row.cro_or_order_no || so_meta.custom_order_number_or_cro_number,
            custom_cro_number: header_row.cro_number || so_meta.custom_cro_number,
            custom_shipment_number: header_row.shipment_number || so_meta.custom_shipment_number || "-",
            custom_delivery_number: header_row.delivery_number || so_meta.custom_delivery_number || "-",
            customer_po: so_meta.customer_po || "-",
            custom_trailer_type: so_meta.custom_trailer_type || "FLAT BED",
            custom_weight: final_weight,
            custom_pallet_qty: final_pallets,
            custom_truck_qty: so_meta.custom_truck_qty || 1,
            custom_booking_date: header_row.booking_date || so_meta.custom_booking_date || so_meta.transaction_date,
            transaction_date: so_meta.transaction_date || "-",
            delivery_date: so_meta.delivery_date || "-",
            status: so_meta.status || "Draft",
            custom_operation_type: so_meta.custom_operation_type || header_row.operation_type || "-",
            custom_shipment_type: so_meta.custom_shipment_type || header_row.shipment_type || "-",
            custom_yard: so_meta.custom_yard || header_row.yard || "-",
            custom_plant: so_meta.custom_plant || header_row.plant || "-",
            custom_loading: so_meta.custom_loading || header_row.so_loading || "-",
            custom_off_loading: so_meta.custom_off_loading || header_row.so_off_loading || "-",
            custom_shipping_line: so_meta.custom_shipping_line || "-",
            custom_pol: so_meta.custom_pol || "-",
            custom_remarks: so_meta.custom_remarks || "-",
            items: so_meta.items || [],
            custom_booking_materials: so_meta.booking_material_details || []
        },
        stats: {
            wt_progress: wt_progress,
            est_trucks: est_trucks,
            cmpl_trucks: cmpl_in_trucks + cmpl_out_trucks,
            cmpl_in_trucks: cmpl_in_trucks,
            cmpl_out_trucks: cmpl_out_trucks,
            bal_trucks: bal_trucks,
            in_progress: in_progress,
            out_progress: out_progress,
            est_wt: final_weight,
            cmpl_wt: final_weight * (wt_progress / 100)
        },
        loading_place: so_meta.custom_loading || header_row.so_loading || header_row.loading_in || header_row.plant || "-",
        discharge_place: so_meta.custom_off_loading || header_row.so_off_loading || header_row.offloading_out || header_row.yard || "-",
        activity: header_row.operation_activity_in || header_row.operation_activity_out || header_row.operation_type || "Standard",
        materials_pipeline: materials_pipeline
    };

    render_dashboard_panel(payload, report);
}

/**
 * Renders the dashboard HTML for a focused single Sales Order
 */
function render_dashboard_panel(payload, report) {
    const container = $("#booking_interactive_dashboard_container");
    if (!payload || !payload.so) {
        container.empty();
        return;
    }

    const so = payload.so;
    const stats = payload.stats || {};
    const materials = payload.materials_pipeline || [];

    const display_order_no = so.custom_order_number_or_cro_number ? `${so.name} (${so.custom_order_number_or_cro_number})` : so.name;
    const customer_name = so.customer_name || "-";
    const project_name = so.custom_project_name || "-";

    let material_cards_html = "";
    if (materials.length) {
        material_cards_html = materials.map((m, idx) => {
            if (m.is_direct) {
                const d = m.direct;
                return `
                    <div style="background: #ffffff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 11px 13px; margin-bottom: 9px; box-shadow: 0 1px 3px rgba(0,0,0,0.02);">
                        <div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #f1f5f9; padding-bottom: 6px; margin-bottom: 8px;">
                            <div>
                                <span style="font-weight: 700; color: #0f172a; font-size: 12.5px;">#${idx + 1} ${frappe.utils.escape_html(m.material)}</span>
                                <span style="font-size: 11px; color: #64748b; margin-left: 5px;">(${format_number(m.qty)} Qty • ${m.pallet_qty} Pallets)</span>
                            </div>
                            <span class="badge" style="background: #7c3aed; color: #fff; font-size: 10px; padding: 2px 7px; border-radius: 4px; font-weight: 700;">
                                <i class="fa fa-exchange mr-1"></i> DIRECT MOVEMENT
                            </span>
                        </div>
                        ${d.has_run ? `
                            <div style="background: #faf5ff; border: 1px solid #e9d5ff; border-radius: 6px; padding: 8px 10px; font-size: 11.5px;">
                                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">
                                    <div><strong>Waybill:</strong> ${d.waybill}</div>
                                    <span class="badge badge-secondary" style="font-size: 10px;">${frappe.utils.escape_html(d.route_activity)}</span>
                                </div>
                                <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 4px; color: #475569; margin-top: 5px;">
                                    <div><i class="fa fa-truck text-muted mr-1"></i> <strong>Vehicle:</strong> ${frappe.utils.escape_html(d.vehicle)}</div>
                                    <div><i class="fa fa-building text-muted mr-1"></i> <strong>Transporter:</strong> ${frappe.utils.escape_html(d.transporter)}</div>
                                    <div><i class="fa fa-user text-muted mr-1"></i> <strong>Driver:</strong> ${frappe.utils.escape_html(d.driver)}</div>
                                    <div><i class="fa fa-phone text-muted mr-1"></i> <strong>Phone:</strong> ${frappe.utils.escape_html(d.driver_phone)}</div>
                                    <div><i class="fa fa-id-card text-muted mr-1"></i> <strong>Iqama:</strong> ${frappe.utils.escape_html(d.driver_iqama)}</div>
                                    <div style="grid-column: span 2;"><i class="fa fa-map-marker text-muted mr-1"></i> <strong>Route:</strong> ${frappe.utils.escape_html(d.loading)} ➔${frappe.utils.escape_html(d.offloading)}</div>
                                </div>
                            </div>
                        ` : `
                            <div style="text-align: center; padding: 8px; color: #94a3b8; font-size: 11px; background: #f8fafc; border-radius: 6px;">
                                Direct movement pending dispatch.
                            </div>
                        `}
                    </div>
                `;
            }

            const in_info = m.inbound;
            const out_info = m.outbound;

            return `
                <div style="background: #ffffff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 11px 13px; margin-bottom: 9px; box-shadow: 0 1px 3px rgba(0,0,0,0.02);">
                    <div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #f1f5f9; padding-bottom: 6px; margin-bottom: 8px;">
                        <div>
                            <span style="font-weight: 700; color: #0f172a; font-size: 12.5px;">#${idx + 1} ${frappe.utils.escape_html(m.material)}</span>
                            <span style="font-size: 11px; color: #64748b; margin-left: 5px;">(${format_number(m.qty)} Qty • ${m.pallet_qty} Pallets)</span>
                        </div>
                        <span style="font-size: 11px; color: #64748b;">${frappe.utils.escape_html(m.customer_name)}</span>
                    </div>

                    <div class="row" style="margin: 0 -4px;">
                        <div class="col-6" style="padding: 0 4px;">
                            <div style="background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 6px; padding: 7px 9px; font-size: 11px; height: 100%;">
                                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">
                                    <strong style="color: #166534;"><i class="fa fa-arrow-down mr-1"></i> Material In</strong>
                                    ${in_info.has_run ? '<span class="badge badge-success" style="font-size: 9px;">Done</span>' : '<span class="badge badge-warning" style="font-size: 9px;">Pending</span>'}
                                </div>
                                ${in_info.has_run ? `
                                    <div style="margin-bottom: 3px;"><strong>Waybill:</strong> ${in_info.waybill}</div>
                                    <div style="color: #334155;"><i class="fa fa-truck text-muted mr-1"></i> ${frappe.utils.escape_html(in_info.vehicle)} • <i class="fa fa-building text-muted mr-1"></i> ${frappe.utils.escape_html(in_info.transporter)}</div>
                                    <div style="color: #334155;"><i class="fa fa-user text-muted mr-1"></i> ${frappe.utils.escape_html(in_info.driver)} (${frappe.utils.escape_html(in_info.driver_phone)})</div>
                                    <div style="color: #334155;"><i class="fa fa-id-card text-muted mr-1"></i> Iqama: ${frappe.utils.escape_html(in_info.driver_iqama)}</div>
                                    <div style="color: #64748b; font-size: 10px; margin-top: 2px;">${frappe.utils.escape_html(in_info.loading)} ➔${frappe.utils.escape_html(in_info.offloading)}</div>
                                ` : `
                                    <div style="color: #94a3b8; font-size: 10.5px; padding: 12px 0; text-align: center;">Inbound Pending</div>
                                `}
                            </div>
                        </div>

                        <div class="col-6" style="padding: 0 4px;">
                            <div style="background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 6px; padding: 7px 9px; font-size: 11px; height: 100%;">
                                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">
                                    <strong style="color: #1e40af;"><i class="fa fa-arrow-up mr-1"></i> Material Out</strong>
                                    ${out_info.has_run ? '<span class="badge badge-primary" style="font-size: 9px;">Done</span>' : '<span class="badge badge-warning" style="font-size: 9px;">Pending</span>'}
                                </div>
                                ${out_info.has_run ? `
                                    <div style="margin-bottom: 3px;"><strong>Waybill:</strong> ${out_info.waybill}</div>
                                    <div style="color: #334155;"><i class="fa fa-truck text-muted mr-1"></i> ${frappe.utils.escape_html(out_info.vehicle)} • <i class="fa fa-building text-muted mr-1"></i> ${frappe.utils.escape_html(out_info.transporter)}</div>
                                    <div style="color: #334155;"><i class="fa fa-user text-muted mr-1"></i> ${frappe.utils.escape_html(out_info.driver)} (${frappe.utils.escape_html(out_info.driver_phone)})</div>
                                    <div style="color: #334155;"><i class="fa fa-id-card text-muted mr-1"></i> Iqama: ${frappe.utils.escape_html(out_info.driver_iqama)}</div>
                                    <div style="color: #64748b; font-size: 10px; margin-top: 2px;">${frappe.utils.escape_html(out_info.loading)} ➔${frappe.utils.escape_html(out_info.offloading)}</div>
                                ` : `
                                    <div style="color: #94a3b8; font-size: 10.5px; padding: 12px 0; text-align: center;">Outbound Pending</div>
                                `}
                            </div>
                        </div>
                    </div>
                </div>
            `;
        }).join("");
    } else {
        material_cards_html = `
            <div style="text-align: center; padding: 35px 10px; color: #94a3b8;">
                <i class="fa fa-cubes" style="font-size: 26px; margin-bottom: 6px; opacity: 0.35;"></i>
                <p style="margin: 0; font-size: 12px;">No material records found for this booking.</p>
            </div>
        `;
    }

    const html = `
        <style>
            .bd-card-box { background: #ffffff; border-radius: 8px; border: 1px solid #e2e8f0; box-shadow: 0 1px 3px rgba(0,0,0,0.02); }
            .bd-stat-title { font-size: 11px; text-transform: uppercase; font-weight: 700; color: #64748b; letter-spacing: 0.5px; }
            .bd-stat-value { font-size: 20px; font-weight: 800; color: #0f172a; margin-top: 2px; }
            .bd-lbl { font-size: 11px; color: #64748b; font-weight: 600; }
            .bd-val { font-size: 12px; color: #1e293b; font-weight: 600; }
            .row-selected-active { background-color: #f0f7ff !important; outline: 1px solid #3b82f6; }
        </style>

        <div id="booking_dashboard_wrapper" style="margin-bottom: 14px;">
            <div style="background: linear-gradient(135deg, #1e293b, #0f172a); color: #ffffff; border-radius: 10px; padding: 13px 18px; margin-bottom: 12px; box-shadow: 0 3px 10px rgba(15, 23, 42, 0.08);">
                <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;">
                    <div>
                        <div style="display: flex; align-items: center; gap: 8px;">
                            <span class="badge badge-warning" style="font-size: 9.5px; padding: 2px 6px; border-radius: 4px; font-weight: 700;">ACTIVE BOOKING</span>
                            <h4 style="margin: 0; font-size: 17px; font-weight: 800; color: #ffffff;">${frappe.utils.escape_html(display_order_no)}</h4>
                            <span class="badge badge-info" style="font-size: 10.5px; padding: 3px 7px;">${frappe.utils.escape_html(so.status)}</span>
                        </div>
                        <div style="margin-top: 3px; font-size: 12px; color: #94a3b8;">
                            <strong>${frappe.utils.escape_html(customer_name)}</strong> • <span>Project: ${frappe.utils.escape_html(project_name)}</span>
                        </div>
                    </div>

                    <div style="display: flex; align-items: center; gap: 8px;">
                        <button class="btn btn-default btn-xs" id="btn_back_to_global_dash" style="font-weight: 600; background: #475569; color: #fff; border: 1px solid #64748b; border-radius: 5px; padding: 4px 10px;">
                            <i class="fa fa-th-large mr-1"></i> ${__("Show All Bookings")}
                        </button>
                        <a href="/app/sales-order/${so.name}" target="_blank" class="btn btn-default btn-xs" style="font-weight: 600; background: #334155; color: #fff; border: 1px solid #475569; border-radius: 5px; padding: 4px 12px;">
                            <i class="fa fa-external-link"></i> ${__("Open Project Booking")}
                        </a>
                    </div>
                </div>
            </div>

            <div class="row" style="margin: 0 -5px 12px -5px;">
                <div class="col-md-3" style="padding: 0 5px;">
                    <div class="bd-card-box" style="padding: 12px;">
                        <div class="bd-stat-title">${__("Dispatch Progress")}</div>
                        <div class="bd-stat-value text-primary">${stats.wt_progress}%</div>
                        <div class="progress" style="height: 6px; margin-top: 6px; border-radius: 3px; background: #f1f5f9;">
                            <div class="progress-bar bg-primary" style="width: ${stats.wt_progress}%;"></div>
                        </div>
                        <div style="font-size: 10px; color: #64748b; margin-top: 5px;">${format_number(stats.cmpl_wt)} of ${format_number(stats.est_wt)} KG</div>
                    </div>
                </div>

                <div class="col-md-3" style="padding: 0 5px;">
                    <div class="bd-card-box" style="padding: 12px;">
                        <div class="bd-stat-title">${__("Planned Capacity")}</div>
                        <div class="bd-stat-value">${stats.est_trucks} <span style="font-size: 12px; font-weight: 500; color: #64748b;">Loads / Trucks</span></div>
                        <div style="font-size: 10.5px; color: #64748b; margin-top: 10px;">Trailer: <strong>${frappe.utils.escape_html(so.custom_trailer_type)}</strong></div>
                    </div>
                </div>

                <div class="col-md-3" style="padding: 0 5px;">
                    <div class="bd-card-box" style="padding: 12px;">
                        <div class="bd-stat-title">${__("Dispatched Trips")}</div>
                        <div class="bd-stat-value text-success">${stats.cmpl_trucks} <span style="font-size: 12px; font-weight: 500; color: #64748b;">Completed</span></div>
                        <div style="font-size: 10.5px; color: #64748b; margin-top: 10px;"><strong>${stats.cmpl_in_trucks}</strong> Inbound • <strong>${stats.cmpl_out_trucks}</strong> Outbound</div>
                    </div>
                </div>

                <div class="col-md-3" style="padding: 0 5px;">
                    <div class="bd-card-box" style="padding: 12px; border-left: 4px solid #f59e0b;">
                        <div class="bd-stat-title">${__("Remaining Balance")}</div>
                        <div class="bd-stat-value text-warning">${stats.bal_trucks} <span style="font-size: 12px; font-weight: 500; color: #64748b;">Pending</span></div>
                        <div style="font-size: 10.5px; color: #64748b; margin-top: 10px;">${__("Available for scheduling")}</div>
                    </div>
                </div>
            </div>

            <div class="row" style="margin: 0 -5px;">
                <div class="col-md-5" style="padding: 0 5px;">
                    <div class="bd-card-box" style="padding: 14px; margin-bottom: 10px;">
                        <h5 style="font-size: 12.5px; font-weight: 700; color: #0f172a; margin: 0 0 10px 0;">
                            <i class="fa fa-refresh text-primary mr-1"></i> ${__("Movement Stages")}
                        </h5>
                        <div style="margin-bottom: 10px;">
                            <div style="display: flex; justify-content: space-between; font-size: 11.5px; margin-bottom: 3px;">
                                <strong>${__("Material In (Receiving)")}</strong>
                                <span><strong>${stats.cmpl_in_trucks}</strong> / ${stats.est_trucks} Trips (${stats.in_progress}%)</span>
                            </div>
                            <div class="progress" style="height: 6px; border-radius: 3px; background: #f1f5f9;">
                                <div class="progress-bar bg-info" style="width: ${stats.in_progress}%;"></div>
                            </div>
                        </div>
                        <div>
                            <div style="display: flex; justify-content: space-between; font-size: 11.5px; margin-bottom: 3px;">
                                <strong>${__("Material Out (Delivery)")}</strong>
                                <span><strong>${stats.cmpl_out_trucks}</strong> / ${stats.est_trucks} Trips (${stats.out_progress}%)</span>
                            </div>
                            <div class="progress" style="height: 6px; border-radius: 3px; background: #f1f5f9;">
                                <div class="progress-bar bg-success" style="width: ${stats.out_progress}%;"></div>
                            </div>
                        </div>
                    </div>

                    <div class="bd-card-box" style="padding: 14px;">
                        <h5 style="font-size: 12.5px; font-weight: 700; color: #0f172a; margin: 0 0 10px 0;">
                            <i class="fa fa-info-circle text-primary mr-1"></i> ${__("Sales Order Profile & Details")}
                        </h5>
                        <div class="row" style="font-size: 11.5px;">
                            <div class="col-6 mb-2">
                                <div class="bd-lbl">${__("Operation Type")}</div>
                                <div class="bd-val">${frappe.utils.escape_html(so.custom_operation_type)}</div>
                            </div>
                            <div class="col-6 mb-2">
                                <div class="bd-lbl">${__("Trailer Type")}</div>
                                <div class="bd-val">${frappe.utils.escape_html(so.custom_trailer_type)}</div>
                            </div>
                            <div class="col-6 mb-2">
                                <div class="bd-lbl">${__("Order / CRO No")}</div>
                                <div class="bd-val">${frappe.utils.escape_html(so.custom_order_number_or_cro_number || "-")}</div>
                            </div>
                            <div class="col-6 mb-2">
                                <div class="bd-lbl">${__("CRO Number")}</div>
                                <div class="bd-val">${frappe.utils.escape_html(so.custom_cro_number || "-")}</div>
                            </div>
                            <div class="col-6 mb-2">
                                <div class="bd-lbl">${__("Shipment Number")}</div>
                                <div class="bd-val">${frappe.utils.escape_html(so.custom_shipment_number || "-")}</div>
                            </div>
                            <div class="col-6 mb-2">
                                <div class="bd-lbl">${__("Sales Order Number")}</div>
                                <div class="bd-val">${frappe.utils.escape_html(so.custom_delivery_number || "-")}</div>
                            </div>
                            <div class="col-6 mb-2">
                                <div class="bd-lbl">${__("Plant")}</div>
                                <div class="bd-val">${frappe.utils.escape_html(so.custom_plant || "-")}</div>
                            </div>
                            <div class="col-6 mb-2">
                                <div class="bd-lbl">${__("Yard")}</div>
                                <div class="bd-val">${frappe.utils.escape_html(so.custom_yard || "-")}</div>
                            </div>
                            <div class="col-6 mb-2">
                                <div class="bd-lbl">${__("Loading")}</div>
                                <div class="bd-val">${frappe.utils.escape_html(so.custom_loading || "-")}</div>
                            </div>
                            <div class="col-6 mb-2">
                                <div class="bd-lbl">${__("Off-loading")}</div>
                                <div class="bd-val">${frappe.utils.escape_html(so.custom_off_loading || "-")}</div>
                            </div>
                            <div class="col-6 mb-2">
                                <div class="bd-lbl">${__("Customer PO")}</div>
                                <div class="bd-val">${frappe.utils.escape_html(so.customer_po || "-")}</div>
                            </div>
                            <div class="col-6 mb-2">
                                <div class="bd-lbl">${__("Shipment Type")}</div>
                                <div class="bd-val">${frappe.utils.escape_html(so.custom_shipment_type || "-")}</div>
                            </div>
                            <div class="col-6 mb-2">
                                <div class="bd-lbl">${__("Weight & Pallets")}</div>
                                <div class="bd-val">${format_number(so.custom_weight || 0)} KG (${so.custom_pallet_qty || 0} P)</div>
                            </div>
                            <div class="col-6 mb-2">
                                <div class="bd-lbl">${__("Booking Date")}</div>
                                <div class="bd-val">${so.custom_booking_date || "-"}</div>
                            </div>
                        </div>
                    </div>
                </div>

                <div class="col-md-7" style="padding: 0 5px;">
                    <div class="bd-card-box" style="padding: 14px; height: 100%;">
                        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
                            <h5 style="font-size: 12.5px; font-weight: 700; color: #0f172a; margin: 0;">
                                <i class="fa fa-truck text-muted mr-1"></i> ${__("Material In / Out & Direct Pipeline")} (${materials.length})
                            </h5>
                            <a href="/app/project-waybill?booking_number=${so.name}" target="_blank" style="font-size: 11px; font-weight: 600;">${__("View All Waybills")}</a>
                        </div>
                        <div style="max-height: 420px; overflow-y: auto; padding-right: 2px;">
                            ${material_cards_html}
                        </div>
                    </div>
                </div>
            </div>
        </div>
    `;

    container.html(html);

    container.find("#btn_back_to_global_dash").on("click", function() {
        report._active_dashboard_so = null;
        $(".dt-row").removeClass("row-selected-active");
        render_global_summary_dashboard(report);
    });
}

/**
 * Fetch completed In/Out stages for a booking in parallel.
 */
async function fetch_completed_stages(sales_order_id) {
    const completed_stages = new Map();
    try {
        const existing_wb_list = await frappe.db.get_list("Project Waybill", {
            filters: { booking_number: sales_order_id, docstatus: ["!=", 2] },
            fields: ["name"],
            limit: 0
        });

        const docs = await Promise.all(
            (existing_wb_list || []).map(wb =>
                frappe.db.get_doc("Project Waybill", wb.name).catch(() => null)
            )
        );

        docs.forEach(wb_doc => {
            if (!wb_doc) return;
            (wb_doc.material_details || []).forEach(m => {
                const u_key = (m.unique_name || "").trim() || `${(m.material || "").trim().toUpperCase()}::${(m.customer_name || "").trim().toUpperCase()}`;
                let stage = completed_stages.get(u_key) || { in: false, out: false };
                if (cint(m.material_in) === 1) stage.in = true;
                if (cint(m.material_out) === 1) stage.out = true;
                completed_stages.set(u_key, stage);
            });
        });
    } catch (e) {
        console.warn("Error fetching existing waybills:", e);
    }
    return completed_stages;
}

/**
 * Dynamic Modal matching project_waybill.js logic, outsource transport, and fleet queries
 */
async function open_dynamic_waybill_modal(sales_order_id, target_movement, target_unique_name, fleet_context, report) {
    frappe.dom.freeze(__("Verifying booking & loading pending details..."));

    const filter_project = (frappe.query_report && frappe.query_report.get_filter_value("project")) || "";
    if (filter_project) get_master_flags(filter_project, "");

    let completed_stages, data;
    try {
        [completed_stages, data] = await Promise.all([
            fetch_completed_stages(sales_order_id),
            frappe.xcall("fleeto.fleeto.doctype.project_waybill.project_waybill.get_pending_so_details", {
                sales_order: sales_order_id,
                current_waybill: "new-project-waybill-1"
            })
        ]);
    } catch (e) {
        frappe.dom.unfreeze();
        console.error(e);
        return;
    }

    if (!data) {
        frappe.dom.unfreeze();
        frappe.msgprint(__("No pending items found for {0}", [sales_order_id]));
        return;
    }

    const res_so = data.so || {};
    const routes = data.pending_routes || [];
    const materials = data.pending_materials || [];
    const containers = data.pending_containers || [];

    const is_inbound = target_movement.toLowerCase().includes("in");
    const is_outbound = target_movement.toLowerCase().includes("out");

    const so_project = res_so.project || res_so.custom_booking_project || "";
    const so_customer = res_so.customer || "";
    const company_val = res_so.company || "";

    const master_flags = await get_master_flags(so_project, so_customer);

    frappe.dom.unfreeze();

    const standard_activities = ["Inbound", "Outbound", "Direct"];

    let route_rows_html = routes.map((rt, idx) => {
        const rt_name = rt.project_route || rt.route_master || rt.route_name || "";
        let activity_val = is_outbound ? "Outbound" : (rt.activity || "Inbound").trim();

        const all_acts = Array.from(new Set([...standard_activities, activity_val].filter(Boolean)));
        const activity_options = all_acts.map(act =>
            `<option value="${act}" ${act.toLowerCase() === activity_val.toLowerCase() ? "selected" : ""}>${act}</option>`
        ).join("");

        return `
            <tr class="modal-route-row" data-idx="${idx}">
                <td style="text-align: center; vertical-align: middle;">
                    <input type="checkbox" class="route-select-chk" data-idx="${idx}" ${idx === 0 ? "checked" : ""} style="cursor: pointer;">
                </td>
                <td style="text-align: center; vertical-align: middle;">${idx + 1}</td>
                <td style="vertical-align: middle; width: 230px;" class="route-link-cell" data-idx="${idx}" data-initial-value="${frappe.utils.escape_html(rt_name)}"></td>
                <td style="vertical-align: middle; width: 140px;">
                    <select class="form-control form-control-xs route-activity-select" data-idx="${idx}" style="height: 28px; font-size: 12px; font-weight: 500;">
                        <option value="">${__("-- Select --")}</option>
                        ${activity_options}
                    </select>
                </td>
                <td style="vertical-align: middle;" class="route-path-cell">${frappe.utils.escape_html(rt.loading || "-")} ➔ ${frappe.utils.escape_html(rt.off_loading || "-")}</td>
                <td style="text-align: right; vertical-align: middle;" class="route-diesel-cell">${format_currency(flt(rt.diesel_amount))}</td>
                <td style="text-align: right; vertical-align: middle;" class="route-trip-cell">${format_currency(flt(rt.trip_amount))}</td>
            </tr>
        `;
    }).join("") || `<tr><td colspan="7" class="text-center text-muted py-2">${__("No pending routes")}</td></tr>`;

    let material_rows_html = materials.map((m, idx) => {
        const unique_id = (m.unique_name || "").trim();
        const u_key = unique_id || `${(m.material || "").trim().toUpperCase()}::${(m.customer_name || "").trim().toUpperCase()}`;
        const stage = completed_stages.get(u_key) || { in: false, out: false };

        const is_done_in = stage.in;
        const is_done_out = stage.out;

        const is_target_item = target_unique_name ? (unique_id === target_unique_name) : (idx === 0);

        let in_checkbox = is_done_in
            ? `<input type="checkbox" disabled checked style="cursor: not-allowed;"><br><span class="badge badge-success" style="font-size: 8px;">Done</span>`
            : `<input type="checkbox" class="material-in-chk" data-idx="${idx}" ${is_target_item && is_inbound ? "checked" : ""} style="cursor: pointer;">`;

        const out_blocked_hint = (master_flags.require_in_before_out && !is_done_in && !is_done_out)
            ? `<br><span class="badge badge-warning" style="font-size: 8px;" title="${__("Material In must be completed first")}">${__("In pending")}</span>`
            : "";

        const can_initial_check_out = is_target_item && is_outbound && (!master_flags.require_in_before_out || is_done_in);

        let out_checkbox = is_done_out
            ? `<input type="checkbox" disabled checked style="cursor: not-allowed;"><br><span class="badge badge-success" style="font-size: 8px;">Done</span>`
            : `<input type="checkbox" class="material-out-chk" data-idx="${idx}" ${can_initial_check_out ? "checked" : ""} style="cursor: pointer;">${out_blocked_hint}`;

        return `
            <tr class="modal-material-row" data-idx="${idx}" data-in-done="${is_done_in ? 1 : 0}">
                <td style="text-align: center; vertical-align: middle;">
                    <input type="checkbox" class="material-select-chk" data-idx="${idx}" ${is_target_item ? "checked" : ""} style="cursor: pointer;">
                </td>
                <td style="text-align: center; vertical-align: middle;">${idx + 1}</td>
                <td style="vertical-align: middle;">
                    <strong>${frappe.utils.escape_html(m.material || "-")}</strong>
                    ${unique_id ? `<br><small class="text-muted">(${frappe.utils.escape_html(unique_id)})</small>` : ""}
                </td>
                <td style="vertical-align: middle;">${frappe.utils.escape_html(m.customer_name || "-")}</td>
                <td style="text-align: center; vertical-align: middle;" class="in-cell">${in_checkbox}</td>
                <td style="text-align: center; vertical-align: middle;" class="out-cell">${out_checkbox}</td>
                <td style="text-align: right; vertical-align: middle;">${flt(m.qty)}</td>
                <td style="text-align: right; vertical-align: middle;">${flt(m.pallet_qty)}</td>
            </tr>
        `;
    }).join("") || `<tr><td colspan="8" class="text-center text-muted py-2">${__("No materials available")}</td></tr>`;

    let fleet_checkbox_html = "";
    const has_prev_fleet = fleet_context.in_driver || fleet_context.in_vehicle;
    if (has_prev_fleet) {
        fleet_checkbox_html = `
            <div class="custom-control custom-checkbox mb-2" style="font-size: 12px;">
                <input type="checkbox" class="custom-control-input" id="chk_assign_common_fleet" checked>
                <label class="custom-control-label font-weight-bold text-primary" for="chk_assign_common_fleet" style="cursor: pointer;">
                    <i class="fa fa-truck mr-1"></i> ${__("Assign previous fleet from Material-In (Vehicle: {0}, Driver: {1})", [
                        fleet_context.in_vehicle || "-",
                        fleet_context.in_driver_name || fleet_context.in_driver || "-"
                    ])}
                </label>
            </div>
        `;
    }

    const combined_dialog_html = `
        <style>
            .table-visible { overflow: visible !important; border: 1px solid var(--border-color, #d1d8dd); border-radius: 4px; }
            .table-visible .dropdown-menu { z-index: 1060 !important; }
            .fleet-input-card { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px; padding: 10px 12px; margin-bottom: 12px; }
            .fleet-busy { opacity: 0.6; pointer-events: none; }
        </style>

        <div class="alert alert-info py-2 px-3 mb-2 d-flex justify-content-between align-items-center" style="font-size: 12px;">
            <div><strong>Booking:</strong> ${frappe.utils.escape_html(sales_order_id)}</div>
            <div><strong>Customer:</strong> ${frappe.utils.escape_html(so_customer || "-")}</div>
        </div>

        ${fleet_checkbox_html}

        <div class="fleet-input-card">
            <div class="d-flex justify-content-between align-items-center mb-2">
                <strong style="font-size: 12.5px; color: #334155;">
                    <i class="fa fa-id-card text-primary mr-1"></i> ${__("Fleet & Transporter Details")}
                </strong>
                <div class="custom-control custom-checkbox">
                    <input type="checkbox" class="custom-control-input" id="chk_outsource_transport">
                    <label class="custom-control-label font-weight-bold text-dark" for="chk_outsource_transport" style="cursor: pointer; font-size: 11.5px;">
                        ${__("Outsource Transport")}
                    </label>
                </div>
            </div>
            <div class="row">
                <div class="col-md-3">
                    <label style="font-size: 11px; font-weight: 600; margin-bottom: 2px;">${__("Vehicle")}</label>
                    <div id="fleet_vehicle_ctrl_wrapper"></div>
                </div>
                <div class="col-md-3">
                    <label style="font-size: 11px; font-weight: 600; margin-bottom: 2px;">${__("Driver ID")}</label>
                    <div id="fleet_driver_ctrl_wrapper"></div>
                </div>
                <div class="col-md-3">
                    <label style="font-size: 11px; font-weight: 600; margin-bottom: 2px;">${__("Driver Name")}</label>
                    <input type="text" id="modal_driver_name_display" class="form-control" readonly placeholder="${__("Driver Name")}" style="height: 28px; font-size: 12px; margin-top: 20px; background: #fff;">
                </div>
                <div class="col-md-3">
                    <label style="font-size: 11px; font-weight: 600; margin-bottom: 2px;">${__("Transporter")}</label>
                    <div id="fleet_transporter_ctrl_wrapper"></div>
                </div>
            </div>
        </div>

        <div class="mb-3">
            <div class="d-flex justify-content-between align-items-center mb-1">
                <strong style="font-size: 13px;">${__("Routes")} (${routes.length})</strong>
                <span class="text-muted small">${__("Check the route legs to include in this Waybill")}</span>
            </div>
            <div class="table-visible">
                <table class="table table-bordered table-sm table-hover mb-0" style="font-size: 12px;">
                    <thead style="background: var(--table-header-bg, #f8f9fa);">
                        <tr>
                            <th style="width: 35px; text-align: center;"><input type="checkbox" id="modal_select_all_routes"></th>
                            <th style="width: 35px; text-align: center;">#</th>
                            <th style="width: 230px;">${__("Project Route")}</th>
                            <th style="width: 140px;">${__("Activity")}</th>
                            <th>${__("Path (From ➔ To)")}</th>
                            <th style="width: 95px; text-align: right;">${__("Diesel Amt")}</th>
                            <th style="width: 95px; text-align: right;">${__("Trip Amt")}</th>
                        </tr>
                    </thead>
                    <tbody>${route_rows_html}</tbody>
                </table>
            </div>
        </div>

        <div>
            <div class="d-flex justify-content-between align-items-center mb-1">
                <strong style="font-size: 13px;">${__("Materials")} (${materials.length})</strong>
                <span class="text-muted small">${__("Check the material row to include in this Waybill")}</span>
            </div>
            <div style="max-height: 200px; overflow-y: auto; border: 1px solid var(--border-color, #d1d8dd); border-radius: 4px;">
                <table class="table table-bordered table-sm table-hover mb-0" style="font-size: 12px;">
                    <thead style="background: var(--table-header-bg, #f8f9fa); position: sticky; top: 0; z-index: 1;">
                        <tr>
                            <th style="width: 35px; text-align: center;"><input type="checkbox" id="modal_select_all_materials"></th>
                            <th style="width: 35px; text-align: center;">#</th>
                            <th>${__("Material")}</th>
                            <th>${__("Customer Name")}</th>
                            <th style="width: 65px; text-align: center;">${__("In")}</th>
                            <th style="width: 65px; text-align: center;">${__("Out")}</th>
                            <th style="width: 80px; text-align: right;">${__("Qty")}</th>
                            <th style="width: 80px; text-align: right;">${__("Pallets")}</th>
                        </tr>
                    </thead>
                    <tbody>${material_rows_html}</tbody>
                </table>
            </div>
        </div>
    `;

    const d = new frappe.ui.Dialog({
        title: __("Create Waybill - {0}", [sales_order_id]),
        size: "large",
        fields: [{ fieldtype: "HTML", fieldname: "selection_area", options: combined_dialog_html }],
        primary_action_label: __("Create Waybill Now"),
        primary_action: function() {
            let selected_route_indices = [];
            d.$wrapper.find(".route-select-chk:checked").each(function() {
                selected_route_indices.push(parseInt($(this).data("idx")));
            });

            let selected_mat_indices = [];
            d.$wrapper.find(".material-select-chk:checked").each(function() {
                selected_mat_indices.push(parseInt($(this).data("idx")));
            });

            if (!selected_route_indices.length) {
                frappe.msgprint(__("Please select at least one route."));
                return;
            }
            if (materials.length && !selected_mat_indices.length) {
                frappe.msgprint(__("Please select at least one material."));
                return;
            }

            let selected_activity = "";
            d.$wrapper.find(".modal-route-row").each(function() {
                let idx = parseInt($(this).find(".route-select-chk").data("idx"));
                if (selected_route_indices.includes(idx)) {
                    selected_activity = ($(this).find(".route-activity-select").val() || "").trim().toLowerCase();
                }
            });

            let validation_error = null;
            d.$wrapper.find(".modal-material-row").each(function() {
                let idx = parseInt($(this).find(".material-select-chk").data("idx"));
                if (selected_mat_indices.includes(idx)) {
                    let is_in = $(this).find(".material-in-chk").is(":checked") && !$(this).find(".material-in-chk").is(":disabled");
                    let is_out = $(this).find(".material-out-chk").is(":checked") && !$(this).find(".material-out-chk").is(":disabled");

                    if (master_flags.require_in_before_out && is_out && !is_in) {
                        const in_done_before = parseInt($(this).attr("data-in-done")) === 1;
                        if (!in_done_before) {
                            const mat_label = $(this).find("strong").first().text();
                            validation_error = __("Material Out is not allowed for <b>{0}</b> because Material In is not completed yet.", [mat_label]);
                            return false;
                        }
                    }

                    if (selected_activity === "inbound") {
                        if (!is_in && !is_out) {
                            validation_error = __("For <b>Inbound</b> activity, <b>Material In</b> must be selected.");
                            return false;
                        }
                        if (is_out) {
                            validation_error = __("For <b>Inbound</b> activity, <b>Material Out</b> cannot be selected.");
                            return false;
                        }
                    } else if (selected_activity === "outbound") {
                        if (!is_out && !is_in) {
                            validation_error = __("For <b>Outbound</b> activity, <b>Material Out</b> must be selected.");
                            return false;
                        }
                        if (is_in) {
                            validation_error = __("For <b>Outbound</b> activity, <b>Material In</b> cannot be selected.");
                            return false;
                        }
                    } else if (selected_activity === "direct") {
                        if (!is_in || !is_out) {
                            validation_error = __("For <b>Direct</b> activity, both <b>Material In</b> and <b>Material Out</b> must be selected.");
                            return false;
                        }
                    }
                }
            });

            if (validation_error) {
                frappe.msgprint({ title: __("Validation Error"), indicator: "red", message: validation_error });
                return;
            }

            const final_vehicle = (d._vehicle_ctrl?.get_value() || "").trim();
            const final_driver = (d._driver_ctrl?.get_value() || "").trim();
            const final_driver_name = d.$wrapper.find("#modal_driver_name_display").val() || "";
            const final_transporter = (d._transporter_ctrl?.get_value() || "").trim();
            const is_outsource = d.$wrapper.find("#chk_outsource_transport").is(":checked") ? 1 : 0;

            let final_materials = [];
            d.$wrapper.find(".modal-material-row").each(function() {
                let idx = parseInt($(this).find(".material-select-chk").data("idx"));
                if (selected_mat_indices.includes(idx)) {
                    let m = Object.assign({}, materials[idx]);
                    m.material_in = $(this).find(".material-in-chk").is(":checked") ? 1 : 0;
                    m.material_out = $(this).find(".material-out-chk").is(":checked") ? 1 : 0;
                    final_materials.push(m);
                }
            });

            let final_routes = [];
            d.$wrapper.find(".modal-route-row").each(function() {
                let idx = parseInt($(this).find(".route-select-chk").data("idx"));
                if (selected_route_indices.includes(idx)) {
                    let r = Object.assign({}, routes[idx]);
                    r.activity = $(this).find(".route-activity-select").val() || r.activity;
                    final_routes.push(r);
                }
            });

            d.hide();

            create_waybill_in_background(sales_order_id, selected_activity, {
                res_so: res_so,
                selected_routes: final_routes,
                selected_materials: final_materials,
                containers: containers,
                vehicle: final_vehicle,
                driver: final_driver,
                driver_name: final_driver_name,
                transporter: final_transporter,
                outsource_transport: is_outsource
            }, report);
        }
    });

    d._fleeto_syncing_fleet = false;
    d._fleet_state = { vehicle: "", driver: "", veh_req: 0, drv_req: 0 };

    const $veh_wrap = d.$wrapper.find("#fleet_vehicle_ctrl_wrapper");
    const $drv_wrap = d.$wrapper.find("#fleet_driver_ctrl_wrapper");
    const $drv_name = d.$wrapper.find("#modal_driver_name_display");

    function set_busy($el, busy) {
        $el.toggleClass("fleet-busy", !!busy);
    }

    function set_fleet_values(vals) {
        d._fleeto_syncing_fleet = true;
        try {
            if (vals.vehicle !== undefined && d._vehicle_ctrl) {
                d._vehicle_ctrl.set_input(vals.vehicle || "");
                d._fleet_state.vehicle = vals.vehicle || "";
            }
            if (vals.driver !== undefined && d._driver_ctrl) {
                d._driver_ctrl.set_input(vals.driver || "");
                d._fleet_state.driver = vals.driver || "";
            }
            if (vals.driver_name !== undefined) {
                $drv_name.val(vals.driver_name || "");
            }
            if (vals.transporter !== undefined && d._transporter_ctrl) {
                d._transporter_ctrl.set_input(vals.transporter || "");
            }
        } finally {
            d._fleeto_syncing_fleet = false;
        }
    }

    function is_outsource_checked() {
        return d.$wrapper.find("#chk_outsource_transport").is(":checked");
    }

    async function modal_apply_fleet_sync_result(sync_data, source_field) {
        sync_data = sync_data || {};

        if (sync_data.belongs_to_scope === false) {
            const clear = {};
            if (source_field === "driver" || sync_data.rejected_driver) {
                clear.driver = "";
                clear.driver_name = "";
            }
            if (source_field === "vehicle" || sync_data.rejected_vehicle) {
                clear.vehicle = "";
            }
            set_fleet_values(clear);

            frappe.msgprint({
                title: __("Not Assigned"),
                message: sync_data.scope_message || __("The selected driver or vehicle is not assigned to this project and customer."),
                indicator: "orange"
            });
            return;
        }

        if (source_field === "vehicle") {
            if (sync_data.driver) {
                set_fleet_values({ driver: sync_data.driver, driver_name: sync_data.driver_name || "" });
            } else if (!master_flags.allow_all_driver_vehicle) {
                set_fleet_values({ driver: "", driver_name: "" });
            }

            if (sync_data.transporter && d._transporter_ctrl && !d._transporter_ctrl.get_value()) {
                set_fleet_values({ transporter: sync_data.transporter });
            }
        } else if (source_field === "driver") {
            if (sync_data.vehicle) {
                set_fleet_values({ vehicle: sync_data.vehicle });
            } else if (!master_flags.allow_all_driver_vehicle) {
                set_fleet_values({ vehicle: "" });
            }
        }

        if (sync_data.available_for_dispatch === false) {
            frappe.msgprint({
                title: __("Not Available for Dispatch"),
                message: sync_data.dispatch_message || __("Selected fleet is not available for dispatch."),
                indicator: "orange"
            });
        }
    }

    // Vehicle Link Control
    d._vehicle_ctrl = frappe.ui.form.make_control({
        parent: $veh_wrap[0],
        df: {
            fieldtype: "Link",
            options: "Vehicle",
            fieldname: "modal_vehicle",
            placeholder: __("Select Vehicle..."),
            only_input: true,
            get_query: () => {
                if (is_outsource_checked()) {
                    return {
                        query: "fleeto.api.truck_driver_assign.vehicle_query_for_way_bill",
                        filters: { outsource_transport: 1 }
                    };
                }

                if (master_flags.allow_all_driver_vehicle) {
                    return {
                        filters: {
                            custom_allocation_status: ["in", ["Available", ""]]
                        }
                    };
                }

                return {
                    query: "fleeto.api.truck_driver_assign.vehicle_query_for_way_bill",
                    filters: {
                        project: so_project || "",
                        customer: so_project ? "" : (so_customer || ""),
                        company: company_val || "",
                        current_vehicle: d._vehicle_ctrl ? (d._vehicle_ctrl.get_value() || "") : ""
                    }
                };
            }
        },
        render_input: true
    });
    if (d._vehicle_ctrl.$input) d._vehicle_ctrl.$input.css({ height: "28px", "font-size": "12px" });

    const on_vehicle_change = frappe.utils.debounce(async () => {
        if (d._fleeto_syncing_fleet) return;

        const veh = (d._vehicle_ctrl.get_value() || "").trim();
        if (veh === d._fleet_state.vehicle) return;
        d._fleet_state.vehicle = veh;

        if (!veh) {
            if (!master_flags.allow_all_driver_vehicle) {
                set_fleet_values({ driver: "", driver_name: "" });
            }
            set_fleet_values({ transporter: "" });
            return;
        }

        if (is_outsource_checked()) {
            sync_outsource_fleet_reference(veh, null, d, set_fleet_values);
            return;
        }

        if (!so_project && !so_customer) return;

        const req_id = ++d._fleet_state.veh_req;
        const key = ["veh", veh, so_project, so_customer, company_val].join("|");

        set_busy($veh_wrap, true);
        try {
            let res = mbs_cache_get(_mbs_fleet_cache, key, MBS_CACHE_TTL);
            if (!res) {
                const [fleet, veh_row] = await Promise.all([
                    frappe.xcall("fleeto.api.truck_driver_assign.get_fleet_details_for_vehicle", {
                        vehicle: veh,
                        project: so_project || "",
                        customer: so_customer || "",
                        company: company_val || "",
                        way_bill_name: "",
                        outsource_transport: 0
                    }),
                    frappe.db.get_value("Vehicle", veh, "custom_transporter")
                ]);
                res = {
                    fleet: fleet || {},
                    transporter: veh_row && veh_row.message && veh_row.message.custom_transporter
                };
                mbs_cache_set(_mbs_fleet_cache, key, res);
            }

            if (req_id !== d._fleet_state.veh_req) return;

            const fleet = Object.assign({}, res.fleet);
            if (res.transporter && !fleet.transporter) fleet.transporter = res.transporter;

            await modal_apply_fleet_sync_result(fleet, "vehicle");
        } catch (e) {
            console.error(e);
        } finally {
            if (req_id === d._fleet_state.veh_req) set_busy($veh_wrap, false);
        }
    }, 250);

    d._vehicle_ctrl.change = on_vehicle_change;

    // Driver Link Control
    d._driver_ctrl = frappe.ui.form.make_control({
        parent: $drv_wrap[0],
        df: {
            fieldtype: "Link",
            options: "Driver",
            fieldname: "modal_driver",
            placeholder: __("Select Driver..."),
            only_input: true,
            get_query: () => {
                if (is_outsource_checked()) {
                    return { filters: { custom_driver_type: "Hired Employee" } };
                }

                if (master_flags.allow_all_driver_vehicle) {
                    return {
                        filters: {
                            custom_allocation_status: ["in", ["Available", ""]]
                        }
                    };
                }

                return {
                    query: "fleeto.api.truck_driver_assign.driver_query_for_way_bill",
                    filters: {
                        project: so_project || "",
                        customer: so_project ? "" : (so_customer || ""),
                        company: company_val || "",
                        current_driver: d._driver_ctrl ? (d._driver_ctrl.get_value() || "") : ""
                    }
                };
            }
        },
        render_input: true
    });
    if (d._driver_ctrl.$input) d._driver_ctrl.$input.css({ height: "28px", "font-size": "12px" });

    const on_driver_change = frappe.utils.debounce(async () => {
        if (d._fleeto_syncing_fleet) return;

        const drv = (d._driver_ctrl.get_value() || "").trim();
        if (drv === d._fleet_state.driver) return;
        d._fleet_state.driver = drv;

        if (!drv) {
            if (!master_flags.allow_all_driver_vehicle) {
                set_fleet_values({ vehicle: "" });
            }
            set_fleet_values({ driver_name: "" });
            return;
        }

        if (is_outsource_checked()) {
            frappe.db.get_value("Driver", drv, ["driver_name", "full_name"]).then((r) => {
                const row = r && r.message;
                if (row && (d._driver_ctrl.get_value() || "").trim() === drv) {
                    $drv_name.val(row.driver_name || row.full_name || "");
                }
            });
            sync_outsource_fleet_reference(null, drv, d, set_fleet_values);
            return;
        }

        const req_id = ++d._fleet_state.drv_req;
        const key = ["drv", drv, so_project, so_customer, company_val].join("|");

        set_busy($drv_wrap, true);
        try {
            let res = mbs_cache_get(_mbs_fleet_cache, key, MBS_CACHE_TTL);
            if (!res) {
                const fleet_promise = (so_project || so_customer)
                    ? frappe.xcall("fleeto.api.truck_driver_assign.get_fleet_details_for_driver", {
                        driver: drv,
                        project: so_project || "",
                        customer: so_customer || "",
                        company: company_val || "",
                        way_bill_name: "",
                        outsource_transport: 0
                    })
                    : Promise.resolve({});

                const [fleet, drv_row] = await Promise.all([
                    fleet_promise,
                    frappe.db.get_value("Driver", drv, ["driver_name", "full_name"])
                ]);

                const row = (drv_row && drv_row.message) || {};
                res = {
                    fleet: fleet || {},
                    driver_name: row.driver_name || row.full_name || ""
                };
                mbs_cache_set(_mbs_fleet_cache, key, res);
            }

            if (req_id !== d._fleet_state.drv_req) return;

            $drv_name.val(res.driver_name || "");

            if (so_project || so_customer) {
                await modal_apply_fleet_sync_result(res.fleet, "driver");
            }
        } catch (e) {
            console.error(e);
        } finally {
            if (req_id === d._fleet_state.drv_req) set_busy($drv_wrap, false);
        }
    }, 250);

    d._driver_ctrl.change = on_driver_change;

    // Transporter Link Control
    d._transporter_ctrl = frappe.ui.form.make_control({
        parent: d.$wrapper.find("#fleet_transporter_ctrl_wrapper")[0],
        df: {
            fieldtype: "Link",
            options: "Supplier",
            fieldname: "modal_transporter",
            placeholder: __("Select Transporter..."),
            only_input: true,
            get_query: () => {
                if (is_outsource_checked()) {
                    return {
                        filters: { is_transporter: 1 }
                    };
                }
                return {
                    filters: {
                        is_transporter: 1,
                        supplier_group: "Subcontractors & Transport"
                    }
                };
            }
        },
        render_input: true
    });
    if (d._transporter_ctrl.$input) d._transporter_ctrl.$input.css({ height: "28px", "font-size": "12px" });

    d.$wrapper.on("change", "#chk_outsource_transport", function() {
        set_fleet_values({ vehicle: "", driver: "", driver_name: "", transporter: "" });
    });

    function apply_common_fleet(on) {
        if (on) {
            set_fleet_values({
                vehicle: fleet_context.in_vehicle || "",
                driver: fleet_context.in_driver || "",
                driver_name: fleet_context.in_driver_name || "",
                transporter: fleet_context.in_transporter || ""
            });
        } else {
            set_fleet_values({ vehicle: "", driver: "", driver_name: "", transporter: "" });
        }
    }

    d.$wrapper.on("change", "#chk_assign_common_fleet", function() {
        apply_common_fleet($(this).is(":checked"));
    });

    // Route Master Link Controls
    d.$wrapper.find(".route-link-cell").each(function() {
        const $cell = $(this);
        const idx = parseInt($cell.data("idx"));
        const initial_val = $cell.data("initial-value") || "";

        const route_ctrl = frappe.ui.form.make_control({
            parent: $cell[0],
            df: {
                fieldtype: "Link",
                options: "Transport Route",
                fieldname: "route_master",
                placeholder: __("Select Route..."),
                only_input: true,
                get_query: () => {
                    if (master_flags.allow_all_routes) return {};
                    if (!so_project && !so_customer) return { filters: { name: ["in", []] } };
                    return {
                        query: "fleeto.api.project_route.waybill_route_query",
                        filters: {
                            project: so_project || "",
                            customer: so_project ? "" : (so_customer || "")
                        }
                    };
                }
            },
            render_input: true
        });

        route_ctrl.set_input(initial_val);
        if (route_ctrl.$input) {
            route_ctrl.$input.css({ height: "28px", "font-size": "12px", "font-weight": "500" });
        }

        route_ctrl.change = function() {
            const chosen_route = (this.get_value() || "").trim();
            const $row = $cell.closest(".modal-route-row");
            let target_r = routes[idx];

            if (target_r) {
                target_r.project_route = chosen_route;
                target_r.route_master = chosen_route;
                target_r.route_name = chosen_route;
            }

            if (!chosen_route) return;

            function apply_rates(rates) {
                $row.find(".route-path-cell").text(`${rates.loading || "-"} ➔ ${rates.off_loading || "-"}`);
                $row.find(".route-diesel-cell").text(format_currency(flt(rates.diesel_amount || 0)));
                $row.find(".route-trip-cell").text(format_currency(flt(rates.trip_amount || 0)));

                if (target_r) {
                    target_r.loading = rates.loading || "";
                    target_r.off_loading = rates.off_loading || "";
                    target_r.diesel_amount = flt(rates.diesel_amount || 0);
                    target_r.trip_amount = flt(rates.trip_amount || 0);
                    target_r.km = flt(rates.km || 0);
                    target_r.diesel_liters = flt(rates.diesel_liters || 0);
                    target_r.diesel_price = flt(rates.diesel_price || 0);
                    target_r.fuel_average = flt(rates.fuel_average || 0);
                }

                if (rates.activity && !is_outbound) {
                    $row.find(".route-activity-select").val(rates.activity);
                    if (target_r) target_r.activity = rates.activity;
                    sync_materials_with_route_activity(rates.activity);
                }
            }

            if (so_project) {
                frappe.xcall("fleeto.api.project_route.get_project_route_rates", {
                    project: so_project,
                    transport_route: chosen_route
                }).then((rates) => apply_rates(rates || {}));
            } else {
                frappe.db.get_value(
                    "Transport Route",
                    chosen_route,
                    ["route_name", "activity", "loading", "off_loading", "route_type"]
                ).then((r) => apply_rates((r && r.message) || {}));
            }
        };
    });

    function sync_materials_with_route_activity(activity) {
        activity = (activity || "").trim().toLowerCase();
        d.$wrapper.find(".modal-material-row").each(function() {
            let is_selected = $(this).find(".material-select-chk").is(":checked");
            if (!is_selected) return;

            let $in = $(this).find(".material-in-chk");
            let $out = $(this).find(".material-out-chk");

            if (activity === "inbound") {
                if (!$in.is(":disabled")) $in.prop("checked", true);
                if (!$out.is(":disabled")) $out.prop("checked", false);
            } else if (activity === "outbound") {
                const in_done = parseInt($(this).attr("data-in-done")) === 1;
                const can_out = !master_flags.require_in_before_out || in_done;
                if (!$out.is(":disabled")) $out.prop("checked", can_out);
                if (!$in.is(":disabled")) $in.prop("checked", false);
            } else if (activity === "direct") {
                if (!$in.is(":disabled")) $in.prop("checked", true);
                if (!$out.is(":disabled")) $out.prop("checked", true);
            }
        });
    }

    d.$wrapper.on("change", ".route-activity-select", function() {
        sync_materials_with_route_activity($(this).val());
    });

    d.$wrapper.on("change", ".material-in-chk", function() {
        let current_act = (d.$wrapper.find(".route-activity-select").val() || "").trim().toLowerCase();
        if (current_act !== "direct" && $(this).is(":checked")) {
            let $out = $(this).closest("tr").find(".material-out-chk");
            if (!$out.is(":disabled")) $out.prop("checked", false);
        }
    });

    d.$wrapper.on("change", ".material-out-chk", function() {
        let current_act = (d.$wrapper.find(".route-activity-select").val() || "").trim().toLowerCase();
        if (current_act !== "direct" && $(this).is(":checked")) {
            let $in = $(this).closest("tr").find(".material-in-chk");
            if (!$in.is(":disabled")) $in.prop("checked", false);
        }
    });

    d.$wrapper.on("change", ".material-select-chk", function() {
        let $row = $(this).closest(".modal-material-row");
        let is_checked = $(this).is(":checked");
        let current_act = (d.$wrapper.find(".route-activity-select").val() || target_movement).trim().toLowerCase();

        let $in = $row.find(".material-in-chk");
        let $out = $row.find(".material-out-chk");

        if (is_checked) {
            if (current_act === "inbound") {
                if (!$in.is(":disabled")) $in.prop("checked", true);
                if (!$out.is(":disabled")) $out.prop("checked", false);
            } else if (current_act === "outbound") {
                const in_done = parseInt($row.attr("data-in-done")) === 1;
                const can_out = !master_flags.require_in_before_out || in_done;
                if (!$out.is(":disabled")) $out.prop("checked", can_out);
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

    d.$wrapper.on("change", "#modal_select_all_routes", function() {
        d.$wrapper.find(".route-select-chk").prop("checked", $(this).is(":checked"));
    });

    d.$wrapper.on("change", "#modal_select_all_materials", function() {
        const checked = $(this).is(":checked");
        d.$wrapper.find(".material-select-chk").prop("checked", checked).trigger("change");
    });

    d.show();

    if (has_prev_fleet && d.$wrapper.find("#chk_assign_common_fleet").is(":checked")) {
        apply_common_fleet(true);
    }

    if (is_outbound) {
        sync_materials_with_route_activity("outbound");
    }
}

function get_master_flags(project, customer) {
    const default_flags = {
        allow_all_routes: false,
        allow_all_driver_vehicle: false,
        require_in_before_out: false
    };

    let doctype = "";
    let name = "";
    if (project) {
        doctype = "Project";
        name = project;
    } else if (customer) {
        doctype = "Customer";
        name = customer;
    } else {
        return Promise.resolve(default_flags);
    }

    const key = `${doctype}::${name}`;
    if (_mbs_flags_cache.has(key)) return _mbs_flags_cache.get(key);

    const fields = ["custom_allow_all_routes", "custom_allow_all_driver_and_vehicle"];
    if (doctype === "Project") fields.push("custom_require_material_in_before_out");

    const promise = frappe.db.get_value(doctype, name, fields).then((r) => {
        const m = (r && r.message) || {};
        return {
            allow_all_routes: Boolean(cint(m.custom_allow_all_routes)),
            allow_all_driver_vehicle: Boolean(cint(m.custom_allow_all_driver_and_vehicle)),
            require_in_before_out: Boolean(cint(m.custom_require_material_in_before_out))
        };
    }).catch((e) => {
        console.warn("Could not load master flags", e);
        _mbs_flags_cache.delete(key);
        return default_flags;
    });

    _mbs_flags_cache.set(key, promise);
    return promise;
}

function sync_outsource_fleet_reference(vehicle, driver, d, set_fleet_values) {
    frappe.xcall("fleeto.fleeto.doctype.project_waybill.project_waybill.get_previous_outsource_fleet_by_reference", {
        vehicle: vehicle,
        driver: driver,
        current_waybill: ""
    }).then((msg) => {
        if (!msg) return;

        const vals = {};
        if (vehicle && msg.driver) {
            vals.driver = msg.driver;
            vals.driver_name = msg.driver_name || "";
        }
        if (driver && msg.vehicle) {
            vals.vehicle = msg.vehicle;
        }
        if (msg.transporter) {
            vals.transporter = msg.transporter;
        }
        set_fleet_values(vals);
    }).catch((e) => console.error(e));
}

function create_waybill_in_background(sales_order_id, selected_activity, context, report) {
    frappe.dom.freeze(__("Creating Project Waybill..."));

    const res_so = context.res_so || {};
    const selected_routes = context.selected_routes || [];
    const selected_materials = context.selected_materials || [];

    let final_movement = "Material-In";
    if (selected_activity === "direct") {
        final_movement = "Direct";
    } else if (selected_activity === "outbound") {
        final_movement = "Material-Out";
    }

    let total_km = 0, total_diesel = 0, total_trip = 0;
    let route_details_rows = [];

    selected_routes.forEach(r => {
        const km = flt(r.km);
        const diesel = flt(r.diesel_amount);
        const trip = flt(r.trip_amount);
        total_km += km;
        total_diesel += diesel;
        total_trip += trip;

        route_details_rows.push({
            doctype: "Route Details",
            route_master: r.project_route || r.route_master || "",
            route_name: r.route_name || "",
            activity: r.activity || (final_movement === "Direct" ? "Direct" : (final_movement === "Material-Out" ? "Outbound" : "Inbound")),
            loading: r.loading || "",
            off_loading: r.off_loading || "",
            route_type: r.route_type || "OneWay",
            required_time: flt(r.required_time),
            km: km,
            fuel_average: flt(r.fuel_average),
            diesel_liters: flt(r.diesel_liters),
            diesel_price: flt(r.diesel_price),
            diesel_amount: diesel,
            trip_amount: trip,
            shipment_number: r.shipment_number || ""
        });
    });

    let material_details_rows = [];
    selected_materials.forEach(m => {
        material_details_rows.push({
            doctype: "Waybill Material Details",
            material: m.material || "",
            customer_name: m.customer_name || "",
            qty: flt(m.qty),
            pallet_qty: flt(m.pallet_qty),
            unique_name: m.unique_name,
            material_in: cint(m.material_in),
            material_out: cint(m.material_out)
        });
    });

    const waybill_doc = {
        doctype: "Project Waybill",
        booking_number: sales_order_id,
        material_movement: final_movement,
        customer: res_so.customer || "",
        company: res_so.company || "",
        project: res_so.project || res_so.custom_booking_project || "",
        project_name: res_so.custom_project_name || "",
        customer_po: res_so.customer_po || "",
        cro_number: res_so.custom_cro_number || res_so.custom_order_number_or_cro_number || "",
        delivery_number: res_so.custom_delivery_number || "",
        remarks: res_so.custom_project_name || res_so.custom_remarks || "",
        trailer_type: res_so.custom_trailer_type || "FLAT BED",
        material: res_so.custom_material || "",
        weight: flt(res_so.custom_weight || 0),
        truck_qty: cint(res_so.custom_truck_qty || 1),
        pallet_qty: cint(res_so.custom_pallet_qty || 0),
        operation_type: res_so.custom_operation_type ? res_so.custom_operation_type.toUpperCase() : "FULL CONTAINER",
        shipment_number: res_so.custom_shipment_number || "",
        to_type: res_so.custom_to_type || "",
        shipping_line: res_so.custom_shipping_line || "",
        vessel: res_so.custom_vessel,
        voy: res_so.custom_voy || "",
        pol: res_so.custom_pol || "",
        plant: res_so.custom_plant || "",
        vessel_departure_date: res_so.custom_vessel_departure_date || "",

        vehicle: context.vehicle || "",
        driver: context.driver || "",
        driver_name: context.driver_name || "",
        transporter: context.transporter || "",
        outsource_transport: cint(context.outsource_transport || 0),

        total_trip_km: cint(total_km),
        total_diesel_cost: flt(total_diesel, 2),
        total_trip_amount: flt(total_trip, 2),
        legs: selected_routes.length,
        loading_location: selected_routes.length ? selected_routes[0].loading || "" : "",
        delivery_location: selected_routes.length ? selected_routes[selected_routes.length - 1].off_loading || "" : "",

        route_details: route_details_rows,
        material_details: material_details_rows
    };

    frappe.call({
        method: "frappe.client.insert",
        args: { doc: waybill_doc },
        callback: function(r) {
            frappe.dom.unfreeze();
            if (r.message && r.message.name) {
                const pwb_name = r.message.name;
                frappe.show_alert({
                    message: __("Project Waybill <a href='/app/project-waybill/{0}'><b>{0}</b></a> created successfully.", [pwb_name]),
                    indicator: "green"
                }, 7);

                _mbs_fleet_cache.clear();
                _mbs_so_cache.clear();

                if (report) {
                    report.refresh();
                }
            }
        },
        error: function(err) {
            frappe.dom.unfreeze();
            frappe.msgprint({
                title: __("Failed to Create Waybill"),
                indicator: "red",
                message: (err && err.message) || __("An error occurred while saving the Project Waybill.")
            });
        }
    });
}