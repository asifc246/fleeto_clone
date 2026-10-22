// frappe.pages['booking-controller'].on_page_load = function(wrapper) {
//     var page = frappe.ui.make_app_page({
//         parent: wrapper,
//         title: __('Booking Controller'),
//         single_column: true
//     });

//     let currentFilter = 'all';
//     let isLive = true;
//     let refreshTimer = null;
//     let secondsAgo = 0;

//     // Load IBM Plex fonts
//     $('head').append(`
//         <link rel="preconnect" href="https://fonts.googleapis.com">
//         <link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@500&display=swap" rel="stylesheet">
//         <style>
//             .bc-wrapper { font-family: 'IBM Plex Sans', sans-serif; background: #f3f4f6; padding: 20px 24px; color: #1f272e; }
//             .bc-mono { font-family: 'IBM Plex Mono', monospace; }
//             .dot-live { animation: livepulse 1.6s ease-out infinite; width: 10px; height: 10px; border-radius: 50%; background: #16a34a; display: inline-block; }
//             @keyframes livepulse { 0% { box-shadow: 0 0 0 0 rgba(22,163,74,.55); } 100% { box-shadow: 0 0 0 10px rgba(22,163,74,0); } }
//             .bc-btn { min-height: 38px; padding: 0 14px; border-radius: 8px; border: 1px solid #c3cad1; background: #ffffff; cursor: pointer; font-size: 13px; font-weight: 500; }
//             .bc-btn-primary { background: #1f6fd1; color: #fff; border: 0; font-weight: 600; }
//             .bc-kpi-card { background: #fff; border: 1px solid #d9dee3; border-radius: 12px; padding: 16px 18px; display: flex; flex-direction: column; gap: 6px; }
//             .bc-grid-header { display: grid; grid-template-columns: 100px 110px 92px 140px 140px 100px 80px 110px 70px 52px 52px 52px minmax(130px, 1fr) 96px; gap: 8px; align-items: center; padding: 12px 16px; background: #eef1f4; font-size: 12px; font-weight: 600; color: #3d4b59; text-transform: uppercase; }
//             .bc-grid-row { display: grid; grid-template-columns: 100px 110px 92px 140px 140px 100px 80px 110px 70px 52px 52px 52px minmax(130px, 1fr) 96px; gap: 8px; align-items: center; padding: 10px 16px; border-bottom: 1px solid #edf0f3; font-size: 13px; }
//         </style>
//     `);

//     let $body =$(`<div class="bc-wrapper"></div>`).appendTo(page.main);

//     function fetchData() {
//         frappe.call({
//             method: 'fleeto.fleeto.page.booking_controller.booking_controller.get_booking_report_data',
//             args: {
//                 from_date: $('#f-start').val(),
//                 to_date: $('#f-end').val(),
//                 customer: $('#f-cust').val(),
//                 search_term: $('#f-search').val()
//             },
//             callback: function(r) {
//                 if (r.message) renderDashboard(r.message);
//             }
//         });
//     }

//     function renderDashboard(data) {
//         let k = data.kpis;
//         let rows = data.rows.filter(r => currentFilter === 'all' || r.kind === currentFilter);

//         let cAll = data.rows.length;
//         let cNot = data.rows.filter(r => r.kind === 'not').length;
//         let cProg = data.rows.filter(r => r.kind === 'prog').length;
//         let cDone = data.rows.filter(r => r.kind === 'done').length;

//         $body.html(`
//             <!-- Header bar -->
//             <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:18px;">
//                 <div>
//                     <div style="font-size:11px; text-transform:uppercase; color:#5b6770; font-weight:600;">Transport Operations Report</div>
//                     <h2 style="margin:0; font-weight:700;">Booking Controller</h2>
//                 </div>
//                 <div style="display:flex; gap:10px; align-items:center;">
//                     <div style="background:#fff; border:1px solid #d9dee3; border-radius:999px; padding:6px 14px; font-size:13px; display:flex; align-items:center; gap:8px;">
//                         <span class="dot-live"></span>
//                         <strong style="color:#14653a">${isLive ? 'LIVE' : 'PAUSED'}</strong>
//                         <span style="color:#5b6770">${isLive ? 'Auto-sync active' : 'Paused'}</span>
//                     </div>
//                     <button class="bc-btn" id="btn-toggle-live">${isLive ? 'Pause Live' : 'Resume Live'}</button>
//                     <button class="bc-btn bc-btn-primary" id="btn-export">Export Excel</button>
//                 </div>
//             </div>

//             <!-- KPIs -->
//             <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap:14px; margin-bottom:18px;">
//                 <div class="bc-kpi-card">
//                     <span style="font-size:13px; color:#5b6770">Total Orders</span>
//                     <span class="bc-mono" style="font-size:30px; font-weight:700;">${k.total}</span>
//                 </div>
//                 <div class="bc-kpi-card">
//                     <span style="font-size:13px; color:#5b6770">Estimated Cargo</span>
//                     <span class="bc-mono" style="font-size:30px; font-weight:700;">${k.est}</span>
//                 </div>
//                 <div class="bc-kpi-card">
//                     <span style="font-size:13px; color:#5b6770">Completed</span>
//                     <span class="bc-mono" style="font-size:30px; font-weight:700; color:#14653a">${k.cmpl}</span>
//                 </div>
//                 <div class="bc-kpi-card">
//                     <span style="font-size:13px; color:#5b6770">Balance</span>
//                     <span class="bc-mono" style="font-size:30px; font-weight:700; color:#8f1d49">${k.bal}</span>
//                 </div>
//                 <div class="bc-kpi-card">
//                     <span style="font-size:13px; color:#5b6770">Overall Progress</span>
//                     <span class="bc-mono" style="font-size:30px; font-weight:700;">${k.pct}%</span>
//                     <div style="height:6px; background:#e6eaee; border-radius:4px; overflow:hidden">
//                         <div style="height:6px; background:#1f6fd1; width:${k.pct}%"></div>
//                     </div>
//                 </div>
//             </div>

//             <!-- Filters -->
//             <div style="background:#fff; border:1px solid #d9dee3; border-radius:12px; padding:14px 18px; display:flex; align-items:flex-end; gap:12px; margin-bottom:18px; flex-wrap:wrap;">
//                 <div><label style="font-size:12px; color:#5b6770">Start Date</label><input type="date" id="f-start" class="form-control" style="height:36px"></div>
//                 <div><label style="font-size:12px; color:#5b6770">End Date</label><input type="date" id="f-end" class="form-control" style="height:36px"></div>
//                 <div><label style="font-size:12px; color:#5b6770">Customer</label><input type="text" id="f-cust" placeholder="Search customer" class="form-control" style="height:36px"></div>
//                 <div><label style="font-size:12px; color:#5b6770">Order / CRO</label><input type="text" id="f-search" placeholder="Order, CRO or Proj" class="form-control" style="height:36px"></div>
//                 <button class="bc-btn bc-btn-primary" id="btn-filter" style="height:36px">Filter</button>
//                 <div style="flex:1"></div>
//                 <!-- Status Tabs -->
//                 <div style="display:flex; gap:6px;">
//                     <button class="bc-btn tab-btn ${currentFilter==='all'?'bc-btn-primary':''}" data-tab="all">All (${cAll})</button>
//                     <button class="bc-btn tab-btn ${currentFilter==='not'?'bc-btn-primary':''}" data-tab="not">Not Started (${cNot})</button>
//                     <button class="bc-btn tab-btn ${currentFilter==='prog'?'bc-btn-primary':''}" data-tab="prog">In Progress (${cProg})</button>
//                     <button class="bc-btn tab-btn ${currentFilter==='done'?'bc-btn-primary':''}" data-tab="done">Completed (${cDone})</button>
//                 </div>
//             </div>

//             <!-- Table View -->
//             <div style="background:#fff; border:1px solid #d9dee3; border-radius:12px; overflow:hidden;">
//                 <div class="bc-grid-header">
//                     <div>Status</div><div>Order / CRO</div><div>Date</div><div>PROJECT</div>
//                     <div>Customer</div><div>Activity</div><div>LOADING</div><div>OFF-LOADING</div>
//                     <div>Cargo</div><div style="text-align:right">Est</div><div style="text-align:right">Cmpl</div>
//                     <div style="text-align:right">Bal</div><div>Progress</div><div style="text-align:center">Actions</div>
//                 </div>
//                 ${rows.map(r => `
//                     <div class="bc-grid-row" style="background:${r.row_bg}">
//                         <div><span style="display:inline-block; padding:3px 8px; border-radius:999px; font-size:11px; font-weight:600; background:${r.pill_bg}; color:${r.pill_fg}">${r.status_label}</span></div>
//                         <div class="bc-mono" style="font-weight:600;">${r.order}</div>
//                         <div style="color:#5b6770;">${r.rcv}</div>
//                         <div>${r.file}</div>
//                         <div style="font-weight:500;">${r.cust}</div>
//                         <div style="font-size:12px; color:#5b6770;">${r.act}</div>
//                         <div>${r.pol}</div>
//                         <div>${r.pod}</div>
//                         <div style="font-size:12px;">${r.cargo}</div>
//                         <div class="bc-mono" style="text-align:right;">${r.est}</div>
//                         <div class="bc-mono" style="text-align:right; color:#14653a; font-weight:600;">${r.cmpl}</div>
//                         <div class="bc-mono" style="text-align:right;"><span style="background:${r.bal_bg}; color:${r.bal_fg}; padding:2px 6px; border-radius:4px;">${r.bal}</span></div>
//                         <div style="display:flex; align-items:center; gap:6px;">
//                             <div style="flex:1; height:6px; border-radius:3px; background:#e6eaee; overflow:hidden;">
//                                 <div style="height:6px; background:${r.bar_color}; width:${r.pct}%"></div>
//                             </div>
//                             <span style="font-size:11px; color:#5b6770">${r.pct}%</span>
//                         </div>
//                         <div style="text-align:center; display:flex; gap:4px; justify-content:center;">
//                             <a href="/app/sales-order/${r.name}" target="_blank" class="bc-btn" style="min-height:28px; padding:2px 8px; font-size:11px;">Open</a>
//                             <a href="/app/project-waybill?booking_number=${r.name}" target="_blank" class="bc-btn" style="min-height:28px; padding:2px 8px; font-size:11px;">W</a>
//                         </div>
//                     </div>
//                 `).join('')}
//             </div>
//         `);

//         // Event Listeners
//         $('.tab-btn').on('click', function() {
//             currentFilter = $(this).data('tab');
//             renderDashboard(data);
//         });

//         $('#btn-filter').on('click', fetchData);

//         $('#btn-toggle-live').on('click', function() {
//             isLive = !isLive;
//             renderDashboard(data);
//         });
//     }

//     // Auto Refresh Polling (every 30 seconds)
//     refreshTimer = setInterval(function() {
//         if (isLive) fetchData();
//     }, 30000);

//     fetchData();
// };

// frappe.pages['booking-controller'].on_page_load = function(wrapper) {
//     var page = frappe.ui.make_app_page({
//         parent: wrapper,
//         title: __('Booking Controller'),
//         single_column: true
//     });

//     let currentFilter = 'all';
//     let isLive = true;
//     let refreshTimer = null;
//     let cachedData = null;
//     let debounceTimer = null;
//     let isInitialized = false;

//     let custControl = null;
//     let projControl = null;

//     // Load fonts and page styles once
//     if (!$('#bc-page-styles').length) {
//         $('head').append(`
//             <link rel="preconnect" href="https://fonts.googleapis.com">
//             <link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@500&display=swap" rel="stylesheet">
//             <style id="bc-page-styles">
//                 .bc-wrapper { font-family: 'IBM Plex Sans', sans-serif; background: #f3f4f6; padding: 20px 24px; color: #1f272e; min-height: 100vh; }
//                 .bc-mono { font-family: 'IBM Plex Mono', monospace; }
//                 .dot-live { animation: livepulse 1.6s ease-out infinite; width: 10px; height: 10px; border-radius: 50%; background: #16a34a; display: inline-block; }
//                 @keyframes livepulse { 0% { box-shadow: 0 0 0 0 rgba(22,163,74,.55); } 100% { box-shadow: 0 0 0 10px rgba(22,163,74,0); } }
//                 .bc-btn { min-height: 36px; padding: 0 14px; border-radius: 8px; border: 1px solid #c3cad1; background: #ffffff; cursor: pointer; font-size: 13px; font-weight: 500; transition: background .15s; }
//                 .bc-btn:hover { background: #f8fafc; }
//                 .bc-btn-primary { background: #1f6fd1; color: #fff; border: 0; font-weight: 600; }
//                 .bc-btn-primary:hover { background: #195bb0; }
//                 .bc-kpi-card { background: #fff; border: 1px solid #d9dee3; border-radius: 12px; padding: 16px 18px; display: flex; flex-direction: column; gap: 6px; }
//                 .bc-grid-header { display: grid; grid-template-columns: 105px 120px 92px 145px 140px 110px 105px 115px 95px 52px 52px 52px minmax(110px, 1fr) 96px; gap: 8px; align-items: center; padding: 12px 16px; background: #eef1f4; font-size: 12px; font-weight: 600; color: #3d4b59; text-transform: uppercase; }
//                 .bc-grid-row { display: grid; grid-template-columns: 105px 120px 92px 145px 140px 110px 105px 115px 95px 52px 52px 52px minmax(110px, 1fr) 96px; gap: 8px; align-items: center; padding: 10px 16px; border-bottom: 1px solid #edf0f3; font-size: 13px; }
                
//                 /* Frappe Link control overrides to fit compact filter bar */
//                 .bc-filter-field .frappe-control { margin-bottom: 0 !important; }
//                 .bc-filter-field .form-control { height: 36px !important; border-radius: 8px; border: 1px solid #c3cad1; font-size: 13px; }
//                 .bc-filter-field .link-btn { top: 2px !important; }
//             </style>
//         `);
//     }

//     let $body = $(`<div class="bc-wrapper"></div>`).appendTo(page.main);

//     // Helpers to obtain current month dates
//     function getCurrentMonthDates() {
//         if (frappe.datetime && frappe.datetime.month_start && frappe.datetime.month_end) {
//             return {
//                 start: frappe.datetime.month_start(),
//                 end: frappe.datetime.month_end()
//             };
//         }
//         let now = new Date();
//         let y = now.getFullYear();
//         let m = now.getMonth();
//         let s = new Date(y, m, 1);
//         let e = new Date(y, m + 1, 0);
//         let pad = n => String(n).padStart(2, '0');
//         return {
//             start: `${s.getFullYear()}-${pad(s.getMonth() + 1)}-${pad(s.getDate())}`,
//             end: `${e.getFullYear()}-${pad(e.getMonth() + 1)}-${pad(e.getDate())}`
//         };
//     }

//     function initLayout() {
//         let dates = getCurrentMonthDates();

//         $body.html(`
//             <!-- Top bar -->
//             <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:18px;">
//                 <div>
//                     <div style="font-size:11px; text-transform:uppercase; color:#5b6770; font-weight:600;">Transport Operations Report</div>
//                     <h2 style="margin:0; font-weight:700;">Booking Controller</h2>
//                 </div>
//                 <div style="display:flex; gap:10px; align-items:center;">
//                     <div id="live-indicator-box" style="background:#fff; border:1px solid #d9dee3; border-radius:999px; padding:6px 14px; font-size:13px; display:flex; align-items:center; gap:8px;">
//                         <span class="dot-live"></span>
//                         <strong id="live-status-text" style="color:#14653a">LIVE</strong>
//                         <span id="live-sub-text" style="color:#5b6770">Auto-sync active</span>
//                     </div>
//                     <button class="bc-btn" id="btn-toggle-live">Pause Live</button>
//                     <button class="bc-btn bc-btn-primary" id="btn-export">Export CSV</button>
//                 </div>
//             </div>

//             <!-- KPIs container -->
//             <div id="bc-kpis-container" style="display:grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap:14px; margin-bottom:18px;">
//             </div>

//             <!-- Filters Bar (Auto-applying on change) -->
//             <div style="background:#fff; border:1px solid #d9dee3; border-radius:12px; padding:14px 18px; margin-bottom:18px;">
//                 <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap:12px; align-items:flex-end;">
//                     <div>
//                         <label style="font-size:12px; color:#5b6770">Start Date</label>
//                         <input type="date" id="f-start" value="${dates.start}" class="form-control" style="height:36px; border-radius:8px;">
//                     </div>
//                     <div>
//                         <label style="font-size:12px; color:#5b6770">End Date</label>
//                         <input type="date" id="f-end" value="${dates.end}" class="form-control" style="height:36px; border-radius:8px;">
//                     </div>
//                     <div class="bc-filter-field">
//                         <label style="font-size:12px; color:#5b6770">Customer</label>
//                         <div id="f-cust-wrapper"></div>
//                     </div>
//                     <div class="bc-filter-field">
//                         <label style="font-size:12px; color:#5b6770">Project</label>
//                         <div id="f-project-wrapper"></div>
//                     </div>
//                     <div>
//                         <label style="font-size:12px; color:#5b6770">Operation Type</label>
//                         <select id="f-op-type" class="form-control" style="height:36px; border-radius:8px; border:1px solid #c3cad1;">
//                             <option value="">All Operation Types</option>
//                             <option value="Full Container">Full Container</option>
//                             <option value="Empty Container">Empty Container</option>
//                             <option value="Full Receive">Full Receive</option>
//                             <option value="Full Delivery">Full Delivery</option>
//                             <option value="Port Shuttling">Port Shuttling</option>
//                             <option value="Bulk">Bulk</option>
//                             <option value="LCL">LCL</option>
//                         </select>
//                     </div>
//                     <div>
//                         <label style="font-size:12px; color:#5b6770">Order / CRO / Project</label>
//                         <input type="text" id="f-search" placeholder="Type to search..." class="form-control" style="height:36px; border-radius:8px;">
//                     </div>
//                 </div>
//                 <div style="display:flex; justify-content:space-between; align-items:center; margin-top:14px; flex-wrap:wrap; gap:10px;">
//                     <div>
//                         <button class="bc-btn" id="btn-reset" style="height:34px; font-size:12px;">Reset to Current Month</button>
//                     </div>
//                     <!-- Status Tabs -->
//                     <div id="bc-tab-group" style="display:flex; gap:6px;">
//                     </div>
//                 </div>
//             </div>

//             <!-- Table View -->
//             <div style="background:#fff; border:1px solid #d9dee3; border-radius:12px; overflow:hidden;">
//                 <div class="bc-grid-header">
//                     <div>Status</div><div>Order / CRO</div><div>Date</div><div>PROJECT</div>
//                     <div>Customer</div><div>Operation</div><div>LOADING</div><div>OFF-LOADING</div>
//                     <div>Cargo</div><div style="text-align:right">Est</div><div style="text-align:right">Cmpl</div>
//                     <div style="text-align:right">Bal</div><div>Progress</div><div style="text-align:center">Actions</div>
//                 </div>
//                 <div id="bc-rows-container">
//                     <div style="padding:24px; text-align:center; color:#5b6770;">Loading bookings...</div>
//                 </div>
//             </div>
//         `);

//         // Initialize Customer DocType Link Control with auto-apply
//         custControl = frappe.ui.form.make_control({
//             parent: $('#f-cust-wrapper'),
//             df: {
//                 fieldtype: 'Link',
//                 options: 'Customer',
//                 fieldname: 'customer',
//                 placeholder: __('All Customers'),
//                 change: function() {
//                     if (isInitialized) fetchData();
//                 }
//             },
//             render_input: true
//         });

//         // Initialize Project DocType Link Control with auto-apply
//         projControl = frappe.ui.form.make_control({
//             parent: $('#f-project-wrapper'),
//             df: {
//                 fieldtype: 'Link',
//                 options: 'Project',
//                 fieldname: 'project',
//                 placeholder: __('All Projects'),
//                 change: function() {
//                     if (isInitialized) fetchData();
//                 }
//             },
//             render_input: true
//         });

//         // Dynamically load options for custom_operation_type if configured on Sales Order
//         frappe.model.with_doctype('Sales Order', function() {
//             let meta = frappe.get_meta('Sales Order');
//             let df = meta.fields ? meta.fields.find(f => f.fieldname === 'custom_operation_type') : null;
//             if (df && df.options) {
//                 let opts = df.options.split('\n').map(o => o.trim()).filter(Boolean);
//                 if (opts.length) {
//                     let $select = $('#f-op-type');
//                     $select.empty().append('<option value="">All Operation Types</option>');
//                     opts.forEach(opt => {
//                         $select.append(`<option value="${opt}">${opt}</option>`);
//                     });
//                 }
//             }
//         });

//         // Auto-apply triggers for inputs
//         $('#f-start, #f-end, #f-op-type').on('change', function() {
//             fetchData();
//         });

//         $('#f-search').on('input', function() {
//             clearTimeout(debounceTimer);
//             debounceTimer = setTimeout(fetchData, 350);
//         });

//         $('#f-search').on('keypress', function(e) {
//             if (e.which === 13) {
//                 clearTimeout(debounceTimer);
//                 fetchData();
//             }
//         });

//         // Reset button restores current month dates and clears filters
//         $('#btn-reset').on('click', function() {
//             let defDates = getCurrentMonthDates();
//             $('#f-start').val(defDates.start);
//             $('#f-end').val(defDates.end);
//             $('#f-op-type').val('');
//             $('#f-search').val('');
//             if (custControl) custControl.set_value('');
//             if (projControl) projControl.set_value('');
//             fetchData();
//         });

//         $('#btn-toggle-live').on('click', function() {
//             isLive = !isLive;
//             updateLiveStatusUI();
//         });

//         $('#btn-export').on('click', exportToExcel);

//         $body.on('click', '.tab-btn', function() {
//             currentFilter = $(this).data('tab');
//             if (cachedData) renderView(cachedData);
//         });

//         isInitialized = true;
//     }

//     function updateLiveStatusUI() {
//         $('#btn-toggle-live').text(isLive ? 'Pause Live' : 'Resume Live');
//         $('#live-status-text').text(isLive ? 'LIVE' : 'PAUSED').css('color', isLive ? '#14653a' : '#8f1d49');
//         $('#live-sub-text').text(isLive ? 'Auto-sync active' : 'Paused');
//         $('.dot-live').css('background', isLive ? '#16a34a' : '#8f1d49');
//     }

//     function fetchData() {
//         let customerVal = custControl ? custControl.get_value() : '';
//         let projectVal = projControl ? projControl.get_value() : '';

//         frappe.call({
//             method: 'fleeto.fleeto.page.booking_controller.booking_controller.get_booking_report_data',
//             args: {
//                 from_date: $('#f-start').val(),
//                 to_date: $('#f-end').val(),
//                 customer: customerVal,
//                 project: projectVal,
//                 operation_type: $('#f-op-type').val(),
//                 search_term: $('#f-search').val()
//             },
//             callback: function(r) {
//                 if (r.message) {
//                     cachedData = r.message;
//                     renderView(r.message);
//                 }
//             }
//         });
//     }

//     function renderView(data) {
//         let k = data.kpis || {};
//         let allRows = data.rows || [];
//         let rows = allRows.filter(r => currentFilter === 'all' || r.kind === currentFilter);

//         let cAll = allRows.length;
//         let cNot = allRows.filter(r => r.kind === 'not').length;
//         let cProg = allRows.filter(r => r.kind === 'prog').length;
//         let cDone = allRows.filter(r => r.kind === 'done').length;

//         // 1. Update KPIs
//         $('#bc-kpis-container').html(`
//             <div class="bc-kpi-card">
//                 <span style="font-size:13px; color:#5b6770">Total Orders</span>
//                 <span class="bc-mono" style="font-size:30px; font-weight:700;">${k.total || 0}</span>
//             </div>
//             <div class="bc-kpi-card">
//                 <span style="font-size:13px; color:#5b6770">Estimated Cargo</span>
//                 <span class="bc-mono" style="font-size:30px; font-weight:700;">${k.est || 0}</span>
//             </div>
//             <div class="bc-kpi-card">
//                 <span style="font-size:13px; color:#5b6770">Completed</span>
//                 <span class="bc-mono" style="font-size:30px; font-weight:700; color:#14653a">${k.cmpl || 0}</span>
//             </div>
//             <div class="bc-kpi-card">
//                 <span style="font-size:13px; color:#5b6770">Balance</span>
//                 <span class="bc-mono" style="font-size:30px; font-weight:700; color:#8f1d49">${k.bal || 0}</span>
//             </div>
//             <div class="bc-kpi-card">
//                 <span style="font-size:13px; color:#5b6770">Overall Progress</span>
//                 <span class="bc-mono" style="font-size:30px; font-weight:700;">${k.pct || 0}%</span>
//                 <div style="height:6px; background:#e6eaee; border-radius:4px; overflow:hidden">
//                     <div style="height:6px; background:#1f6fd1; width:${k.pct || 0}%"></div>
//                 </div>
//             </div>
//         `);

//         // 2. Update Status Tabs
//         $('#bc-tab-group').html(`
//             <button class="bc-btn tab-btn ${currentFilter === 'all' ? 'bc-btn-primary' : ''}" data-tab="all">All (${cAll})</button>
//             <button class="bc-btn tab-btn ${currentFilter === 'not' ? 'bc-btn-primary' : ''}" data-tab="not">Not Started (${cNot})</button>
//             <button class="bc-btn tab-btn ${currentFilter === 'prog' ? 'bc-btn-primary' : ''}" data-tab="prog">In Progress (${cProg})</button>
//             <button class="bc-btn tab-btn ${currentFilter === 'done' ? 'bc-btn-primary' : ''}" data-tab="done">Completed (${cDone})</button>
//         `);

//         // 3. Update Table Rows
//         if (!rows.length) {
//             $('#bc-rows-container').html(`<div style="padding:30px; text-align:center; color:#888;">No booking records match the filter criteria.</div>`);
//             return;
//         }

//         $('#bc-rows-container').html(rows.map(r => `
//             <div class="bc-grid-row" style="background:${r.row_bg || '#fff'}">
//                 <div><span style="display:inline-block; padding:3px 8px; border-radius:999px; font-size:11px; font-weight:600; background:${r.pill_bg}; color:${r.pill_fg}">${r.status_label || ''}</span></div>
//                 <div>
//                     <div class="bc-mono" style="font-weight:600;">${r.order || ''}</div>
//                     <div style="font-size:10px; color:#888;">${r.name}</div>
//                 </div>
//                 <div style="color:#5b6770; font-size:12px;">${r.rcv || ''}</div>
//                 <div>
//                     <div style="font-weight:600; font-size:12px;">
//                         ${r.project_code ? `<a href="/app/project/${encodeURIComponent(r.project_code)}" target="_blank" style="color:#1f6fd1; text-decoration:none;">${r.project_name}</a>` : r.project_name}
//                     </div>
//                     ${r.project_code && r.project_code !== r.project_name ? `<div style="font-size:10px; color:#888;">${r.project_code}</div>` : ''}
//                 </div>
//                 <div style="font-weight:500;">
//                     ${r.cust_id ? `<a href="/app/customer/${encodeURIComponent(r.cust_id)}" target="_blank" style="color:inherit; text-decoration:none;">${r.cust}</a>` : r.cust}
//                 </div>
//                 <div style="font-size:12px; color:#5b6770;">${r.act || ''}</div>
//                 <div style="font-size:12px;">${r.pol || ''}</div>
//                 <div>
//                     <div style="font-size:12px;">${r.pod || ''}</div>
//                     ${r.leg_count > 1 ? `<span style="font-size:10px; background:#e2e8f0; color:#475569; padding:1px 5px; border-radius:4px;">${r.leg_count} legs</span>` : ''}
//                 </div>
//                 <div style="font-size:12px;">${r.cargo || ''}</div>
//                 <div class="bc-mono" style="text-align:right;">${r.est || 0}</div>
//                 <div class="bc-mono" style="text-align:right; color:#14653a; font-weight:600;">${r.cmpl || 0}</div>
//                 <div class="bc-mono" style="text-align:right;"><span style="background:${r.bal_bg || 'transparent'}; color:${r.bal_fg || 'inherit'}; padding:2px 6px; border-radius:4px;">${r.bal || 0}</span></div>
//                 <div style="display:flex; align-items:center; gap:6px;">
//                     <div style="flex:1; height:6px; border-radius:3px; background:#e6eaee; overflow:hidden;">
//                         <div style="height:6px; background:${r.bar_color || '#1f6fd1'}; width:${r.pct || 0}%"></div>
//                     </div>
//                     <span style="font-size:11px; color:#5b6770">${r.pct || 0}%</span>
//                 </div>
//                 <div style="text-align:center; display:flex; gap:4px; justify-content:center;">
//                     <a href="/app/sales-order/${encodeURIComponent(r.name)}" target="_blank" class="bc-btn" style="min-height:28px; padding:2px 8px; font-size:11px; line-height:24px; text-decoration:none;">Open</a>
//                     <a href="/app/project-waybill?booking_number=${encodeURIComponent(r.name)}" target="_blank" class="bc-btn" style="min-height:28px; padding:2px 8px; font-size:11px; line-height:24px; text-decoration:none;">W</a>
//                 </div>
//             </div>
//         `).join(''));
//     }

//     function exportToExcel() {
//         if (!cachedData || !cachedData.rows || !cachedData.rows.length) {
//             frappe.msgprint(__('No data available to export.'));
//             return;
//         }

//         let rowsToExport = cachedData.rows.filter(r => currentFilter === 'all' || r.kind === currentFilter);
//         let fields = ["order", "name", "rcv", "project_name", "project_code", "cust", "cust_id", "act", "pol", "pod", "leg_count", "cargo", "est", "cmpl", "bal", "pct"];
//         let headers = ["Order/CRO", "Sales Order", "Date", "Project Name", "Project Code", "Customer", "Customer ID", "Operation Type", "Loading (POL)", "Off-Loading (POD)", "Legs", "Cargo", "Est", "Cmpl", "Bal", "Progress %"];

//         let csv = [headers.join(",")];
//         rowsToExport.forEach(r => {
//             let row = fields.map(f => `"${(r[f] !== undefined ? r[f] : '').toString().replace(/"/g, '""')}"`);
//             csv.push(row.join(","));
//         });

//         let blob = new Blob([csv.join("\n")], { type: "text/csv;charset=utf-8;" });
//         let link = document.createElement("a");
//         link.href = URL.createObjectURL(blob);
//         link.setAttribute("download", `Booking_Controller_${frappe.datetime.now_date()}.csv`);
//         document.body.appendChild(link);
//         link.click();
//         document.body.removeChild(link);
//     }

//     // Initialize layout and load initial data
//     initLayout();
//     fetchData();

//     // Auto-refresh polling with page visibility guard
//     refreshTimer = setInterval(function() {
//         if (isLive && $(wrapper).is(':visible')) {
//             fetchData();
//         }
//     }, 30000);

//     // Clean up timer when navigating away
//     $(wrapper).on('remove', function() {
//         if (refreshTimer) clearInterval(refreshTimer);
//     });
// };

frappe.pages['booking-controller'].on_page_load = function(wrapper) {
    var page = frappe.ui.make_app_page({
        parent: wrapper,
        title: __('Booking Controller'),
        single_column: true
    });

    let currentFilter = 'all';
    let isLive = true;
    let refreshTimer = null;
    let cachedData = null;
    let debounceTimer = null;
    let isInitialized = false;

    let custControl = null;
    let projControl = null;

    const esc = s => frappe.utils.escape_html(String(s === undefined || s === null ? '' : s));

    function basisTag(r) {
        const isMat = r.basis === 'Materials';
        const tip = isMat
            ? `Counted per booking material (${r.mat_count} rows)` +
              ((r.wb_only_in || r.wb_only_out) ? `; plus waybills without material rows (In ${r.wb_only_in}, Out ${r.wb_only_out})` : '')
            : 'No booking materials: counted by waybill movement type';
        return `<span title="${esc(tip)}" style="font-size:9px; font-weight:600; padding:1px 5px; border-radius:4px; background:${isMat ? '#e0e7ff' : '#fef3c7'}; color:${isMat ? '#3730a3' : '#92400e'};">${isMat ? 'MAT' : 'WB'}${(r.wb_only_in || r.wb_only_out) ? '+' : ''}</span>`;
    }

    const GRID_COLS = '105px 120px 92px 145px 140px 110px 105px 115px 95px 62px 62px 62px 52px minmax(120px, 1fr) 96px';

    // Load fonts and page styles once
    if (!$('#bc-page-styles').length) {
        $('head').append(`
            <link rel="preconnect" href="https://fonts.googleapis.com">
            <link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@500&display=swap" rel="stylesheet">
            <style id="bc-page-styles">
                .bc-wrapper { font-family: 'IBM Plex Sans', sans-serif; background: #f3f4f6; padding: 20px 24px; color: #1f272e; min-height: 100vh; }
                .bc-mono { font-family: 'IBM Plex Mono', monospace; }
                .dot-live { animation: livepulse 1.6s ease-out infinite; width: 10px; height: 10px; border-radius: 50%; background: #16a34a; display: inline-block; }
                @keyframes livepulse { 0% { box-shadow: 0 0 0 0 rgba(22,163,74,.55); } 100% { box-shadow: 0 0 0 10px rgba(22,163,74,0); } }
                .bc-btn { min-height: 36px; padding: 0 14px; border-radius: 8px; border: 1px solid #c3cad1; background: #ffffff; cursor: pointer; font-size: 13px; font-weight: 500; transition: background .15s; }
                .bc-btn:hover { background: #f8fafc; }
                .bc-btn-primary { background: #1f6fd1; color: #fff; border: 0; font-weight: 600; }
                .bc-btn-primary:hover { background: #195bb0; }
                .bc-kpi-card { background: #fff; border: 1px solid #d9dee3; border-radius: 12px; padding: 16px 18px; display: flex; flex-direction: column; gap: 6px; }
                .bc-grid-header { display: grid; grid-template-columns: ${GRID_COLS}; gap: 8px; align-items: center; padding: 12px 16px; background: #eef1f4; font-size: 12px; font-weight: 600; color: #3d4b59; text-transform: uppercase; }
                .bc-grid-row { display: grid; grid-template-columns: ${GRID_COLS}; gap: 8px; align-items: center; padding: 10px 16px; border-bottom: 1px solid #edf0f3; font-size: 13px; }

                /* Frappe Link control overrides to fit compact filter bar */
                .bc-filter-field .frappe-control { margin-bottom: 0 !important; }
                .bc-filter-field .form-control { height: 36px !important; border-radius: 8px; border: 1px solid #c3cad1; font-size: 13px; }
                .bc-filter-field .link-btn { top: 2px !important; }
            </style>
        `);
    }

    let $body = $(`<div class="bc-wrapper"></div>`).appendTo(page.main);

    function getCurrentMonthDates() {
        if (frappe.datetime && frappe.datetime.month_start && frappe.datetime.month_end) {
            return {
                start: frappe.datetime.month_start(),
                end: frappe.datetime.month_end()
            };
        }
        let now = new Date();
        let y = now.getFullYear();
        let m = now.getMonth();
        let s = new Date(y, m, 1);
        let e = new Date(y, m + 1, 0);
        let pad = n => String(n).padStart(2, '0');
        return {
            start: `${s.getFullYear()}-${pad(s.getMonth() + 1)}-${pad(s.getDate())}`,
            end: `${e.getFullYear()}-${pad(e.getMonth() + 1)}-${pad(e.getDate())}`
        };
    }

    function initLayout() {
        let dates = getCurrentMonthDates();

        $body.html(`
            <!-- Top bar -->
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:18px;">
                <div>
                    <div style="font-size:11px; text-transform:uppercase; color:#5b6770; font-weight:600;">Transport Operations Report</div>
                    <h2 style="margin:0; font-weight:700;">Booking Controller</h2>
                </div>
                <div style="display:flex; gap:10px; align-items:center;">
                    <div id="live-indicator-box" style="background:#fff; border:1px solid #d9dee3; border-radius:999px; padding:6px 14px; font-size:13px; display:flex; align-items:center; gap:8px;">
                        <span class="dot-live"></span>
                        <strong id="live-status-text" style="color:#14653a">LIVE</strong>
                        <span id="live-sub-text" style="color:#5b6770">Auto-sync active</span>
                    </div>
                    <button class="bc-btn" id="btn-toggle-live">Pause Live</button>
                    <button class="bc-btn bc-btn-primary" id="btn-export">Export CSV</button>
                </div>
            </div>

            <!-- KPIs container -->
            <div id="bc-kpis-container" style="display:grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap:14px; margin-bottom:18px;">
            </div>

            <!-- Filters Bar -->
            <div style="background:#fff; border:1px solid #d9dee3; border-radius:12px; padding:14px 18px; margin-bottom:18px;">
                <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap:12px; align-items:flex-end;">
                    <div>
                        <label style="font-size:12px; color:#5b6770">Start Date</label>
                        <input type="date" id="f-start" value="${dates.start}" class="form-control" style="height:36px; border-radius:8px;">
                    </div>
                    <div>
                        <label style="font-size:12px; color:#5b6770">End Date</label>
                        <input type="date" id="f-end" value="${dates.end}" class="form-control" style="height:36px; border-radius:8px;">
                    </div>
                    <div class="bc-filter-field">
                        <label style="font-size:12px; color:#5b6770">Customer</label>
                        <div id="f-cust-wrapper"></div>
                    </div>
                    <div class="bc-filter-field">
                        <label style="font-size:12px; color:#5b6770">Project</label>
                        <div id="f-project-wrapper"></div>
                    </div>
                    <div>
                        <label style="font-size:12px; color:#5b6770">Operation Type</label>
                        <select id="f-op-type" class="form-control" style="height:36px; border-radius:8px; border:1px solid #c3cad1;">
                            <option value="">All Operation Types</option>
                            <option value="Full Container">Full Container</option>
                            <option value="Empty Container">Empty Container</option>
                            <option value="Full Receive">Full Receive</option>
                            <option value="Full Delivery">Full Delivery</option>
                            <option value="Port Shuttling">Port Shuttling</option>
                            <option value="Bulk">Bulk</option>
                            <option value="LCL">LCL</option>
                        </select>
                    </div>
                    <div>
                        <label style="font-size:12px; color:#5b6770">Order / CRO / Project</label>
                        <input type="text" id="f-search" placeholder="Type to search..." class="form-control" style="height:36px; border-radius:8px;">
                    </div>
                </div>
                <div style="display:flex; justify-content:space-between; align-items:center; margin-top:14px; flex-wrap:wrap; gap:10px;">
                    <div>
                        <button class="bc-btn" id="btn-reset" style="height:34px; font-size:12px;">Reset to Current Month</button>
                    </div>
                    <div id="bc-tab-group" style="display:flex; gap:6px;">
                    </div>
                </div>
            </div>

            <!-- Table View -->
            <div style="background:#fff; border:1px solid #d9dee3; border-radius:12px; overflow:hidden;">
                <div class="bc-grid-header">
                    <div>Status</div><div>Order / CRO</div><div>Date</div><div>PROJECT</div>
                    <div>Customer</div><div>Operation</div><div>LOADING</div><div>OFF-LOADING</div>
                    <div>Cargo</div>
                    <div style="text-align:right" title="Estimated loads. MAT = booking materials, WB = no materials (waybill based). + = includes waybills without material rows">Est</div>
                    <div style="text-align:right" title="Material In completed">In</div>
                    <div style="text-align:right" title="Material Out completed">Out</div>
                    <div style="text-align:right" title="Pending In + Out">Bal</div>
                    <div>Progress</div><div style="text-align:center">Actions</div>
                </div>
                <div id="bc-rows-container">
                    <div style="padding:24px; text-align:center; color:#5b6770;">Loading bookings...</div>
                </div>
            </div>
        `);

        custControl = frappe.ui.form.make_control({
            parent: $('#f-cust-wrapper'),
            df: {
                fieldtype: 'Link',
                options: 'Customer',
                fieldname: 'customer',
                placeholder: __('All Customers'),
                change: function() {
                    if (isInitialized) fetchData();
                }
            },
            render_input: true
        });

        projControl = frappe.ui.form.make_control({
            parent: $('#f-project-wrapper'),
            df: {
                fieldtype: 'Link',
                options: 'Project',
                fieldname: 'project',
                placeholder: __('All Projects'),
                change: function() {
                    if (isInitialized) fetchData();
                }
            },
            render_input: true
        });

        // Dynamically load options for custom_operation_type
        frappe.model.with_doctype('Sales Order', function() {
            let meta = frappe.get_meta('Sales Order');
            let df = meta.fields ? meta.fields.find(f => f.fieldname === 'custom_operation_type') : null;
            if (df && df.options) {
                let opts = df.options.split('\n').map(o => o.trim()).filter(Boolean);
                if (opts.length) {
                    let $select = $('#f-op-type');
                    $select.empty().append('<option value="">All Operation Types</option>');
                    opts.forEach(opt => {
                        $select.append(`<option value="${esc(opt)}">${esc(opt)}</option>`);
                    });
                }
            }
        });

        $('#f-start, #f-end, #f-op-type').on('change', function() {
            fetchData();
        });

        $('#f-search').on('input', function() {
            clearTimeout(debounceTimer);
            debounceTimer = setTimeout(fetchData, 350);
        });

        $('#f-search').on('keypress', function(e) {
            if (e.which === 13) {
                clearTimeout(debounceTimer);
                fetchData();
            }
        });

        $('#btn-reset').on('click', function() {
            let defDates = getCurrentMonthDates();
            $('#f-start').val(defDates.start);
            $('#f-end').val(defDates.end);
            $('#f-op-type').val('');
            $('#f-search').val('');
            if (custControl) custControl.set_value('');
            if (projControl) projControl.set_value('');
            fetchData();
        });

        $('#btn-toggle-live').on('click', function() {
            isLive = !isLive;
            updateLiveStatusUI();
        });

        $('#btn-export').on('click', exportToExcel);

        $body.on('click', '.tab-btn', function() {
            currentFilter = $(this).data('tab');
            if (cachedData) renderView(cachedData);
        });

        isInitialized = true;
    }

    function updateLiveStatusUI() {
        $('#btn-toggle-live').text(isLive ? 'Pause Live' : 'Resume Live');
        $('#live-status-text').text(isLive ? 'LIVE' : 'PAUSED').css('color', isLive ? '#14653a' : '#8f1d49');
        $('#live-sub-text').text(isLive ? 'Auto-sync active' : 'Paused');
        $('.dot-live').css('background', isLive ? '#16a34a' : '#8f1d49');
    }

    function fetchData() {
        let customerVal = custControl ? custControl.get_value() : '';
        let projectVal = projControl ? projControl.get_value() : '';

        frappe.call({
            method: 'fleeto.fleeto.page.booking_controller.booking_controller.get_booking_report_data',
            args: {
                from_date: $('#f-start').val(),
                to_date: $('#f-end').val(),
                customer: customerVal,
                project: projectVal,
                operation_type: $('#f-op-type').val(),
                search_term: $('#f-search').val()
            },
            callback: function(r) {
                if (r.message) {
                    cachedData = r.message;
                    renderView(r.message);
                }
            }
        });
    }

    function renderView(data) {
        let k = data.kpis || {};
        let allRows = data.rows || [];
        let rows = allRows.filter(r => currentFilter === 'all' || r.kind === currentFilter);

        let cAll = allRows.length;
        let cNot = allRows.filter(r => r.kind === 'not').length;
        let cProg = allRows.filter(r => r.kind === 'prog').length;
        let cDone = allRows.filter(r => r.kind === 'done').length;

        // 1. KPIs
        $('#bc-kpis-container').html(`
            <div class="bc-kpi-card">
                <span style="font-size:13px; color:#5b6770">Total Orders</span>
                <span class="bc-mono" style="font-size:30px; font-weight:700;">${k.total || 0}</span>
            </div>
            <div class="bc-kpi-card">
                <span style="font-size:13px; color:#5b6770">Estimated Loads</span>
                <span class="bc-mono" style="font-size:30px; font-weight:700;">${k.est || 0}</span>
            </div>
            <div class="bc-kpi-card">
                <span style="font-size:13px; color:#5b6770">Material In Done</span>
                <span class="bc-mono" style="font-size:30px; font-weight:700; color:#166534">${k.in_cmpl || 0}<span style="font-size:14px; color:#5b6770"> / ${k.est || 0}</span></span>
                <div style="height:5px; background:#e6eaee; border-radius:4px; overflow:hidden">
                    <div style="height:5px; background:#16a34a; width:${k.in_pct || 0}%"></div>
                </div>
            </div>
            <div class="bc-kpi-card">
                <span style="font-size:13px; color:#5b6770">Material Out Done</span>
                <span class="bc-mono" style="font-size:30px; font-weight:700; color:#1e40af">${k.out_cmpl || 0}<span style="font-size:14px; color:#5b6770"> / ${k.est || 0}</span></span>
                <div style="height:5px; background:#e6eaee; border-radius:4px; overflow:hidden">
                    <div style="height:5px; background:#1e40af; width:${k.out_pct || 0}%"></div>
                </div>
            </div>
            <div class="bc-kpi-card">
                <span style="font-size:13px; color:#5b6770">Balance (In + Out)</span>
                <span class="bc-mono" style="font-size:30px; font-weight:700; color:#8f1d49">${k.bal || 0}</span>
            </div>
            <div class="bc-kpi-card">
                <span style="font-size:13px; color:#5b6770">Overall Progress</span>
                <span class="bc-mono" style="font-size:30px; font-weight:700;">${k.pct || 0}%</span>
                <div style="height:6px; background:#e6eaee; border-radius:4px; overflow:hidden">
                    <div style="height:6px; background:#1f6fd1; width:${k.pct || 0}%"></div>
                </div>
            </div>
        `);

        // 2. Tabs
        $('#bc-tab-group').html(`
            <button class="bc-btn tab-btn ${currentFilter === 'all' ? 'bc-btn-primary' : ''}" data-tab="all">All (${cAll})</button>
            <button class="bc-btn tab-btn ${currentFilter === 'not' ? 'bc-btn-primary' : ''}" data-tab="not">Not Started (${cNot})</button>
            <button class="bc-btn tab-btn ${currentFilter === 'prog' ? 'bc-btn-primary' : ''}" data-tab="prog">In Progress (${cProg})</button>
            <button class="bc-btn tab-btn ${currentFilter === 'done' ? 'bc-btn-primary' : ''}" data-tab="done">Completed (${cDone})</button>
        `);

        // 3. Rows
        if (!rows.length) {
            $('#bc-rows-container').html(`<div style="padding:30px; text-align:center; color:#888;">No booking records match the filter criteria.</div>`);
            return;
        }

        $('#bc-rows-container').html(rows.map(r => `
            <div class="bc-grid-row" style="background:${esc(r.row_bg || '#fff')}">
                <div><span style="display:inline-block; padding:3px 8px; border-radius:999px; font-size:11px; font-weight:600; background:${esc(r.pill_bg)}; color:${esc(r.pill_fg)}">${esc(r.status_label)}</span></div>
                <div>
                    <div class="bc-mono" style="font-weight:600;">${esc(r.order)}</div>
                    <div style="font-size:10px; color:#888;">${esc(r.name)}</div>
                </div>
                <div style="color:#5b6770; font-size:12px;">${esc(r.rcv)}</div>
                <div>
                    <div style="font-weight:600; font-size:12px;">
                        ${r.project_code ? `<a href="/app/project/${encodeURIComponent(r.project_code)}" target="_blank" style="color:#1f6fd1; text-decoration:none;">${esc(r.project_name)}</a>` : esc(r.project_name)}
                    </div>
                    ${r.project_code && r.project_code !== r.project_name ? `<div style="font-size:10px; color:#888;">${esc(r.project_code)}</div>` : ''}
                </div>
                <div style="font-weight:500;">
                    ${r.cust_id ? `<a href="/app/customer/${encodeURIComponent(r.cust_id)}" target="_blank" style="color:inherit; text-decoration:none;">${esc(r.cust)}</a>` : esc(r.cust)}
                </div>
                <div style="font-size:12px; color:#5b6770;">${esc(r.act)}</div>
                <div style="font-size:12px;">${esc(r.pol)}</div>
                <div>
                    <div style="font-size:12px;">${esc(r.pod)}</div>
                    ${r.leg_count > 1 ? `<span style="font-size:10px; background:#e2e8f0; color:#475569; padding:1px 5px; border-radius:4px;">${r.leg_count} legs</span>` : ''}
                </div>
                <div style="font-size:12px;">${esc(r.cargo)}</div>
                <div style="text-align:right;">
                    <div class="bc-mono">${r.est || 0}</div>
                    ${basisTag(r)}
                </div>
                <div class="bc-mono" style="text-align:right; color:#166534; font-weight:600;" title="In: ${r.in_cmpl || 0} done, ${r.in_bal || 0} pending">${r.in_cmpl || 0}<span style="font-size:10px; color:#8a97a3; font-weight:500;">/${r.est || 0}</span></div>
                <div class="bc-mono" style="text-align:right; color:#1e40af; font-weight:600;" title="Out: ${r.out_cmpl || 0} done, ${r.out_bal || 0} pending">${r.out_cmpl || 0}<span style="font-size:10px; color:#8a97a3; font-weight:500;">/${r.est || 0}</span></div>
                <div class="bc-mono" style="text-align:right;"><span style="background:${esc(r.bal_bg || 'transparent')}; color:${esc(r.bal_fg || 'inherit')}; padding:2px 6px; border-radius:4px;">${r.bal || 0}</span></div>
                <div style="display:flex; align-items:center; gap:6px;">
                    <div style="flex:1; display:flex; flex-direction:column; gap:2px;" title="In ${r.in_pct || 0}% • Out ${r.out_pct || 0}%">
                        <div style="height:4px; border-radius:2px; background:#e6eaee; overflow:hidden;">
                            <div style="height:4px; background:#16a34a; width:${r.in_pct || 0}%"></div>
                        </div>
                        <div style="height:4px; border-radius:2px; background:#e6eaee; overflow:hidden;">
                            <div style="height:4px; background:#1e40af; width:${r.out_pct || 0}%"></div>
                        </div>
                    </div>
                    <span style="font-size:11px; color:#5b6770">${r.pct || 0}%</span>
                </div>
                <div style="text-align:center; display:flex; gap:4px; justify-content:center;">
                    <a href="/app/sales-order/${encodeURIComponent(r.name)}" target="_blank" class="bc-btn" style="min-height:28px; padding:2px 8px; font-size:11px; line-height:24px; text-decoration:none;">Open</a>
                    <a href="/app/project-waybill?booking_number=${encodeURIComponent(r.name)}" target="_blank" class="bc-btn" style="min-height:28px; padding:2px 8px; font-size:11px; line-height:24px; text-decoration:none;">W</a>
                </div>
            </div>
        `).join(''));
    }

    function exportToExcel() {
        if (!cachedData || !cachedData.rows || !cachedData.rows.length) {
            frappe.msgprint(__('No data available to export.'));
            return;
        }

        let rowsToExport = cachedData.rows.filter(r => currentFilter === 'all' || r.kind === currentFilter);
        let fields = ["order", "name", "rcv", "project_name", "project_code", "cust", "cust_id", "act", "pol", "pod", "leg_count", "cargo", "est", "in_cmpl", "in_bal", "out_cmpl", "out_bal", "cmpl", "bal", "pct", "status_label", "basis"];
        let headers = ["Order/CRO", "Sales Order", "Date", "Project Name", "Project Code", "Customer", "Customer ID", "Operation Type", "Loading (POL)", "Off-Loading (POD)", "Legs", "Cargo", "Est", "In Cmpl", "In Bal", "Out Cmpl", "Out Bal", "Total Cmpl", "Total Bal", "Progress %", "Status", "Counted By"];

        let csv = [headers.join(",")];
        rowsToExport.forEach(r => {
            let row = fields.map(f => `"${(r[f] !== undefined ? r[f] : '').toString().replace(/"/g, '""')}"`);
            csv.push(row.join(","));
        });

        let blob = new Blob(["\ufeff" + csv.join("\n")], { type: "text/csv;charset=utf-8;" });
        let link = document.createElement("a");
        link.href = URL.createObjectURL(blob);
        link.setAttribute("download", `Booking_Controller_${frappe.datetime.now_date()}.csv`);
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    }

    // Initialize layout and load initial data
    initLayout();
    fetchData();

    // Auto-refresh polling with page visibility guard
    refreshTimer = setInterval(function() {
        // stop polling if the page DOM was removed
        if (!document.body.contains(wrapper)) {
            clearInterval(refreshTimer);
            return;
        }
        if (isLive && $(wrapper).is(':visible')) {
            fetchData();
        }
    }, 30000);

    $(wrapper).on('remove', function() {
        if (refreshTimer) clearInterval(refreshTimer);
    });
};