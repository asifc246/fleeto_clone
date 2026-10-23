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
    let reqId = 0;

    let custControl = null;
    let projControl = null;

    const esc = v => frappe.utils.escape_html(String(v === undefined || v === null ? '' : v));

    // Fonts + styles (re-injected if an older version is cached)
    $('#bc-page-styles').remove();
    if (!$('#bc-fonts').length) {
        $('head').append(`<link id="bc-fonts" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@500;600&display=swap" rel="stylesheet">`);
    }
    $('head').append(`
        <style id="bc-page-styles">
            .bc-wrapper { font-family: 'IBM Plex Sans', sans-serif; background: #f3f4f6; padding: 12px 14px; color: #1f272e; font-size: 12px; }
            .bc-mono { font-family: 'IBM Plex Mono', monospace; }
            .bc-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
            .bc-eyebrow { font-size: 10px; text-transform: uppercase; color: #5b6770; font-weight: 600; letter-spacing: .03em; }
            .bc-title { margin: 0; font-size: 18px; font-weight: 700; }
            .bc-head-actions { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
            .bc-live { background: #fff; border: 1px solid #d9dee3; border-radius: 999px; padding: 4px 10px; font-size: 12px; display: flex; align-items: center; gap: 6px; }
            .dot-live { animation: livepulse 1.6s ease-out infinite; width: 8px; height: 8px; border-radius: 50%; background: #16a34a; display: inline-block; }
            @keyframes livepulse { 0% { box-shadow: 0 0 0 0 rgba(22,163,74,.55); } 100% { box-shadow: 0 0 0 8px rgba(22,163,74,0); } }
            .bc-btn { min-height: 28px; padding: 0 10px; border-radius: 6px; border: 1px solid #c3cad1; background: #fff; cursor: pointer; font-size: 12px; font-weight: 500; white-space: nowrap; transition: background .15s; display: inline-flex; align-items: center; justify-content: center; }
            .bc-btn:hover { background: #f8fafc; }
            .bc-btn-primary { background: #1f6fd1; color: #fff; border: 0; font-weight: 600; }
            .bc-btn-primary:hover { background: #195bb0; }
            .bc-btn-sm { min-height: 24px; padding: 0 8px; font-size: 11px; text-decoration: none !important; color: inherit; }

            .bc-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 10px; margin-bottom: 12px; }
            .bc-kpi-card { background: #fff; border: 1px solid #d9dee3; border-radius: 10px; padding: 9px 12px; display: flex; flex-direction: column; gap: 3px; min-width: 0; }
            .bc-kpi-label { font-size: 11px; color: #5b6770; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
            .bc-kpi-val { font-size: 20px; font-weight: 700; line-height: 1.15; }
            .bc-kpi-sub { font-size: 10px; color: #5b6770; }
            .bc-bar { height: 4px; background: #e6eaee; border-radius: 3px; overflow: hidden; }
            .bc-bar > div { height: 4px; }

            .bc-filters { background: #fff; border: 1px solid #d9dee3; border-radius: 10px; padding: 10px 12px; margin-bottom: 12px; }
            .bc-filter-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 8px; align-items: flex-end; }
            .bc-filter-grid label { font-size: 11px; color: #5b6770; margin: 0 0 2px; display: block; }
            .bc-filter-grid .form-control { height: 30px !important; font-size: 12px; border-radius: 6px; border: 1px solid #c3cad1; padding: 3px 8px; }
            .bc-filter-field .frappe-control { margin-bottom: 0 !important; }
            .bc-filter-field .link-btn { top: 0 !important; }
            .bc-filter-bottom { display: flex; justify-content: space-between; align-items: center; margin-top: 10px; gap: 8px; flex-wrap: wrap; }
            .bc-tabs { display: flex; gap: 4px; overflow-x: auto; max-width: 100%; padding-bottom: 2px; }

            .bc-table { background: #fff; border: 1px solid #d9dee3; border-radius: 10px; overflow: hidden; }
            .bc-grid-header, .bc-grid-row { display: grid; grid-template-columns: 82px 108px 72px minmax(100px, 1.2fr) minmax(90px, 1fr) 96px minmax(80px, .8fr) minmax(90px, .9fr) minmax(80px, .9fr) 50px 56px 44px minmax(80px, .7fr) 64px; gap: 6px; align-items: center; padding: 8px 12px; }
            .bc-grid-header { background: #eef1f4; font-size: 10px; font-weight: 600; color: #3d4b59; text-transform: uppercase; }
            .bc-grid-row { border-bottom: 1px solid #edf0f3; font-size: 12px; }
            .bc-grid-row > div { min-width: 0; overflow-wrap: anywhere; }
            .bc-num { text-align: right; }
            .bc-sub { font-size: 9px; color: #888; font-weight: 400; }
            .bc-pill { display: inline-block; padding: 2px 7px; border-radius: 999px; font-size: 10px; font-weight: 600; }
            .bc-legs { font-size: 9px; background: #e2e8f0; color: #475569; padding: 1px 4px; border-radius: 3px; }
            .bc-prog { display: flex; align-items: center; gap: 5px; }
            .bc-prog .bc-bar { flex: 1; }
            .bc-actions { display: flex; gap: 4px; justify-content: center; }
            .bc-empty { padding: 24px; text-align: center; color: #888; }


            /* Hard font scale (beats theme rules that enlarge div/span text) */
            .bc-wrapper, .bc-wrapper div, .bc-wrapper span, .bc-wrapper a, .bc-wrapper strong { font-size: 11px !important; line-height: 1.3 !important; }
            .bc-wrapper .bc-eyebrow { font-size: 9.5px !important; }
            .bc-wrapper .bc-title { font-size: 16px !important; line-height: 1.2 !important; }
            .bc-wrapper .bc-live, .bc-wrapper .bc-live * { font-size: 11px !important; }
            .bc-wrapper .bc-btn, .bc-wrapper .bc-filter-grid label, .bc-wrapper .bc-filter-grid .form-control { font-size: 11px !important; }
            .bc-wrapper .bc-btn-sm { font-size: 10.5px !important; min-width: 26px; }
            .bc-wrapper .bc-kpi-label { font-size: 10px !important; }
            .bc-wrapper .bc-kpi-val { font-size: 17px !important; line-height: 1.15 !important; }
            .bc-wrapper .bc-kpi-sub { font-size: 9.5px !important; }
            .bc-wrapper .bc-grid-header, .bc-wrapper .bc-grid-header div { font-size: 9.5px !important; }
            .bc-wrapper .bc-grid-row, .bc-wrapper .bc-grid-row div, .bc-wrapper .bc-grid-row a, .bc-wrapper .bc-grid-row span { font-size: 11px !important; }
            .bc-wrapper .bc-grid-row .bc-sub { font-size: 9px !important; }
            .bc-wrapper .bc-grid-row .bc-pill { font-size: 9px !important; white-space: nowrap; }
            .bc-wrapper .bc-grid-row .bc-legs { font-size: 8.5px !important; }
            .bc-wrapper .bc-grid-row .bc-prog span { font-size: 9.5px !important; }
            .bc-wrapper .bc-empty { font-size: 12px !important; }

            /* Tablet and below: rows become cards */
            @media (max-width: 1279px) {
                .bc-grid-header { display: none; }
                #bc-rows-container { padding: 4px 0; }
                .bc-grid-row { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px 10px; margin: 8px; padding: 10px; border: 1px solid #e3e7eb; border-radius: 8px; }
                .bc-grid-row > div[data-l]::before { content: attr(data-l); display: block; font-size: 9px; text-transform: uppercase; color: #8a95a0; margin-bottom: 1px; letter-spacing: .02em; }
                .bc-grid-row > .full { grid-column: 1 / -1; }
                .bc-num { text-align: left; }
                .bc-actions { justify-content: flex-start; }
            }
            /* Phone */
            @media (max-width: 640px) {
                .bc-wrapper { padding: 8px; }
                .bc-title { font-size: 16px; }
                .bc-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
                .bc-filter-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
                .bc-grid-row { grid-template-columns: repeat(2, minmax(0, 1fr)); }
                .bc-live-sub { display: none; }
                .bc-head-actions { width: 100%; }
                .bc-head-actions .bc-btn { flex: 1; }
                .bc-tabs { width: 100%; }
            }
        </style>
    `);

    let $body = $(`<div class="bc-wrapper"></div>`).appendTo(page.main);

    function getCurrentMonthDates() {
        if (frappe.datetime && frappe.datetime.month_start && frappe.datetime.month_end) {
            return { start: frappe.datetime.month_start(), end: frappe.datetime.month_end() };
        }
        let now = new Date();
        let y = now.getFullYear(), m = now.getMonth();
        let s = new Date(y, m, 1), e = new Date(y, m + 1, 0);
        let pad = n => String(n).padStart(2, '0');
        return {
            start: `${s.getFullYear()}-${pad(s.getMonth() + 1)}-${pad(s.getDate())}`,
            end: `${e.getFullYear()}-${pad(e.getMonth() + 1)}-${pad(e.getDate())}`
        };
    }

    function initLayout() {
        let dates = getCurrentMonthDates();

        $body.html(`
            <div class="bc-head">
                <div>
                    <div class="bc-eyebrow">Transport Operations Report</div>
                    <h2 class="bc-title">Booking Controller</h2>
                </div>
                <div class="bc-head-actions">
                    <div class="bc-live">
                        <span class="dot-live"></span>
                        <strong id="live-status-text" style="color:#14653a">LIVE</strong>
                        <span id="live-sub-text" class="bc-live-sub" style="color:#5b6770">Auto-sync</span>
                    </div>
                    <button class="bc-btn" id="btn-toggle-live">Pause Live</button>
                    <button class="bc-btn bc-btn-primary" id="btn-export">Export CSV</button>
                </div>
            </div>

            <div id="bc-kpis-container" class="bc-kpis"></div>

            <div class="bc-filters">
                <div class="bc-filter-grid">
                    <div><label>Start Date</label><input type="date" id="f-start" value="${dates.start}" class="form-control"></div>
                    <div><label>End Date</label><input type="date" id="f-end" value="${dates.end}" class="form-control"></div>
                    <div class="bc-filter-field"><label>Customer</label><div id="f-cust-wrapper"></div></div>
                    <div class="bc-filter-field"><label>Project</label><div id="f-project-wrapper"></div></div>
                    <div>
                        <label>Operation Type</label>
                        <select id="f-op-type" class="form-control">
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
                    <div><label>Order / CRO / Project</label><input type="text" id="f-search" placeholder="Type to search..." class="form-control"></div>
                </div>
                <div class="bc-filter-bottom">
                    <button class="bc-btn" id="btn-reset">Reset to Current Month</button>
                    <div id="bc-tab-group" class="bc-tabs"></div>
                </div>
            </div>

            <div class="bc-table">
                <div class="bc-grid-header">
                    <div>Status</div><div>Order / CRO</div><div>Date</div><div>Project</div>
                    <div>Customer</div><div>Operation</div><div>Loading</div><div>Off-Loading</div>
                    <div>Cargo</div><div class="bc-num">Est</div><div class="bc-num">Cmpl</div>
                    <div class="bc-num">Bal</div><div>Progress</div><div style="text-align:center">Actions</div>
                </div>
                <div id="bc-rows-container"><div class="bc-empty">Loading bookings...</div></div>
            </div>
        `);

        custControl = frappe.ui.form.make_control({
            parent: $('#f-cust-wrapper'),
            df: {
                fieldtype: 'Link', options: 'Customer', fieldname: 'customer',
                placeholder: __('All Customers'),
                change: function() { if (isInitialized) fetchData(); }
            },
            render_input: true
        });

        projControl = frappe.ui.form.make_control({
            parent: $('#f-project-wrapper'),
            df: {
                fieldtype: 'Link', options: 'Project', fieldname: 'project',
                placeholder: __('All Projects'),
                change: function() { if (isInitialized) fetchData(); }
            },
            render_input: true
        });

        frappe.model.with_doctype('Sales Order', function() {
            let meta = frappe.get_meta('Sales Order');
            let df = meta.fields ? meta.fields.find(f => f.fieldname === 'custom_operation_type') : null;
            if (df && df.options) {
                let opts = df.options.split('\n').map(o => o.trim()).filter(Boolean);
                if (opts.length) {
                    let $select = $('#f-op-type');
                    $select.empty().append('<option value="">All Operation Types</option>');
                    opts.forEach(opt => $select.append(`<option value="${esc(opt)}">${esc(opt)}</option>`));
                }
            }
        });

        $('#f-start, #f-end, #f-op-type').on('change', fetchData);

        $('#f-search').on('input', function() {
            clearTimeout(debounceTimer);
            debounceTimer = setTimeout(fetchData, 350);
        });
        $('#f-search').on('keypress', function(e) {
            if (e.which === 13) { clearTimeout(debounceTimer); fetchData(); }
        });

        $('#btn-reset').on('click', function() {
            let d = getCurrentMonthDates();
            $('#f-start').val(d.start);
            $('#f-end').val(d.end);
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

        $('#btn-export').on('click', exportToCSV);

        $body.on('click', '.tab-btn', function() {
            currentFilter = $(this).data('tab');
            if (cachedData) renderView(cachedData);
        });

        isInitialized = true;
    }

    function updateLiveStatusUI() {
        $('#btn-toggle-live').text(isLive ? 'Pause Live' : 'Resume Live');
        $('#live-status-text').text(isLive ? 'LIVE' : 'PAUSED').css('color', isLive ? '#14653a' : '#8f1d49');
        $('#live-sub-text').text(isLive ? 'Auto-sync' : 'Paused');
        $('.dot-live').css('background', isLive ? '#16a34a' : '#8f1d49');
    }

    function fetchData() {
        let id = ++reqId;
        frappe.call({
            method: 'fleeto.fleeto.page.booking_controller.booking_controller.get_booking_report_data',
            args: {
                from_date: $('#f-start').val(),
                to_date: $('#f-end').val(),
                customer: custControl ? custControl.get_value() : '',
                project: projControl ? projControl.get_value() : '',
                operation_type: $('#f-op-type').val(),
                search_term: $('#f-search').val()
            },
            callback: function(r) {
                if (id !== reqId) return;
                if (r.message) {
                    cachedData = r.message;
                    renderView(r.message);
                }
            }
        });
    }

    function progressBar(p, color) {
        return `<div class="bc-bar"><div style="background:${color || '#1f6fd1'}; width:${p || 0}%"></div></div>`;
    }

    function kpiCard(label, value, color, extra) {
        return `<div class="bc-kpi-card">
            <span class="bc-kpi-label" title="${esc(label)}">${esc(label)}</span>
            <span class="bc-mono bc-kpi-val" ${color ? `style="color:${color}"` : ''}>${value}</span>
            ${extra || ''}
        </div>`;
    }

    function renderView(data) {
        let k = data.kpis || {};
        let allRows = data.rows || [];
        let rows = allRows.filter(r => currentFilter === 'all' || r.kind === currentFilter);

        let cnt = kind => allRows.filter(r => r.kind === kind).length;

        $('#bc-kpis-container').html(
            kpiCard('Total Orders', k.total || 0, '', `<span class="bc-kpi-sub">${k.done_count || 0} completed</span>`) +
            kpiCard('Estimated', k.est || 0, '', `<span class="bc-kpi-sub">trips + movements</span>`) +
            kpiCard('Completed', k.cmpl || 0, '#14653a') +
            kpiCard('Balance', k.bal || 0, '#8f1d49') +
            kpiCard('Overall Progress', `${k.pct || 0}%`, '', progressBar(k.pct)) +
            kpiCard(`Trips · ${k.trip_orders || 0} orders`, `${k.trip_cmpl || 0}/${k.trip_est || 0}`, '', progressBar(k.trip_pct, '#d98e04')) +
            kpiCard(`Material · ${k.mat_orders || 0} orders`, `${k.mat_cmpl || 0}/${k.mat_est || 0}`, '',
                `<span class="bc-kpi-sub">IN ${k.mat_in_cmpl || 0}/${k.mat_in_est || 0} · OUT ${k.mat_out_cmpl || 0}/${k.mat_out_est || 0}</span>` +
                progressBar(k.mat_pct, '#16a34a'))
        );

        const tab = (key, label, n) =>
            `<button class="bc-btn tab-btn ${currentFilter === key ? 'bc-btn-primary' : ''}" data-tab="${key}">${label} (${n})</button>`;
        $('#bc-tab-group').html(
            tab('all', 'All', allRows.length) + tab('not', 'Not Started', cnt('not')) +
            tab('prog', 'In Progress', cnt('prog')) + tab('done', 'Completed', cnt('done'))
        );

        if (!rows.length) {
            $('#bc-rows-container').html(`<div class="bc-empty">No booking records match the filter criteria.</div>`);
            return;
        }

        $('#bc-rows-container').html(rows.map(r => {
            const isMat = r.mode === 'material';
            return `
            <div class="bc-grid-row" style="background:${esc(r.row_bg || '#fff')}">
                <div class="full"><span class="bc-pill" style="background:${esc(r.pill_bg)}; color:${esc(r.pill_fg)}">${esc(r.status_label)}</span></div>
                <div data-l="Order / CRO">
                    <div class="bc-mono" style="font-weight:600;">${esc(r.order)}</div>
                    <div class="bc-sub">${esc(r.name)}</div>
                </div>
                <div data-l="Date" style="color:#5b6770;">${esc(r.rcv)}</div>
                <div data-l="Project">
                    <div style="font-weight:600;">
                        ${r.project_code ? `<a href="/app/project/${encodeURIComponent(r.project_code)}" target="_blank" style="color:#1f6fd1; text-decoration:none;">${esc(r.project_name)}</a>` : esc(r.project_name)}
                    </div>
                    ${r.project_code && r.project_code !== r.project_name ? `<div class="bc-sub">${esc(r.project_code)}</div>` : ''}
                </div>
                <div data-l="Customer" style="font-weight:500;">
                    ${r.cust_id ? `<a href="/app/customer/${encodeURIComponent(r.cust_id)}" target="_blank" style="color:inherit; text-decoration:none;">${esc(r.cust)}</a>` : esc(r.cust)}
                </div>
                <div data-l="Operation" style="color:#5b6770;">${esc(r.act)}</div>
                <div data-l="Loading">${esc(r.pol)}</div>
                <div data-l="Off-Loading">
                    ${esc(r.pod)}
                    ${r.leg_count > 1 ? `<span class="bc-legs">${r.leg_count} legs</span>` : ''}
                </div>
                <div data-l="Cargo">
                    ${esc(r.cargo)}
                    ${isMat && r.mat_qty ? `<div class="bc-sub">${r.mat_qty} T${r.pal_est ? ' · ' + r.pal_est + ' plt' : ''}</div>` : ''}
                </div>
                <div data-l="Est" class="bc-mono bc-num">
                    ${r.est || 0}
                    <div class="bc-sub">${isMat ? `${r.in_est} IN · ${r.out_est} OUT` : esc(r.unit)}</div>
                </div>
                <div data-l="Cmpl" class="bc-mono bc-num" style="color:#14653a; font-weight:600;">
                    ${r.cmpl || 0}
                    ${isMat ? `<div class="bc-sub">${r.in_cmpl} IN · ${r.out_cmpl} OUT</div>` : ''}
                </div>
                <div data-l="Bal" class="bc-mono bc-num">
                    <span style="background:${esc(r.bal_bg || 'transparent')}; color:${esc(r.bal_fg || 'inherit')}; padding:1px 5px; border-radius:4px;">${r.bal || 0}</span>
                </div>
                <div class="full bc-prog" data-l="Progress">
                    <div class="bc-bar"><div style="background:${esc(r.bar_color || '#1f6fd1')}; width:${r.pct || 0}%"></div></div>
                    <span style="font-size:10px; color:#5b6770">${r.pct || 0}%</span>
                </div>
                <div class="full bc-actions">
                    <a href="/app/sales-order/${encodeURIComponent(r.name)}" target="_blank" class="bc-btn bc-btn-sm">Open</a>
                    <a href="/app/project-waybill?booking_number=${encodeURIComponent(r.name)}" target="_blank" class="bc-btn bc-btn-sm" title="Waybills">W</a>
                </div>
            </div>`;
        }).join(''));
    }

    function exportToCSV() {
        if (!cachedData || !cachedData.rows || !cachedData.rows.length) {
            frappe.msgprint(__('No data available to export.'));
            return;
        }

        let rowsToExport = cachedData.rows.filter(r => currentFilter === 'all' || r.kind === currentFilter);
        let fields = ["order", "name", "rcv", "project_name", "project_code", "cust", "cust_id", "act", "pol", "pod",
            "leg_count", "cargo", "status_label", "mode", "unit", "est", "cmpl", "bal", "pct",
            "in_est", "in_cmpl", "out_est", "out_cmpl", "mat_qty", "pal_est", "trip_est", "trip_cmpl", "waybills"];
        let headers = ["Order/CRO", "Sales Order", "Date", "Project Name", "Project Code", "Customer", "Customer ID",
            "Operation Type", "Loading (POL)", "Off-Loading (POD)", "Legs", "Cargo", "Status", "Mode", "Unit",
            "Est", "Cmpl", "Bal", "Progress %", "IN Est", "IN Cmpl", "OUT Est", "OUT Cmpl", "Material Qty (T)",
            "Pallets Est", "Trips Est", "Trips Cmpl", "Waybills"];

        let csv = [headers.join(",")];
        rowsToExport.forEach(r => {
            csv.push(fields.map(f => `"${(r[f] !== undefined && r[f] !== null ? r[f] : '').toString().replace(/"/g, '""')}"`).join(","));
        });

        let blob = new Blob(["\uFEFF" + csv.join("\n")], { type: "text/csv;charset=utf-8;" });
        let link = document.createElement("a");
        link.href = URL.createObjectURL(blob);
        link.setAttribute("download", `Booking_Controller_${frappe.datetime.now_date()}.csv`);
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    }

    initLayout();
    fetchData();

    refreshTimer = setInterval(function() {
        if (!document.body.contains(wrapper)) { clearInterval(refreshTimer); return; }
        if (isLive && $(wrapper).is(':visible')) fetchData();
    }, 30000);

    $(wrapper).on('remove', function() {
        if (refreshTimer) clearInterval(refreshTimer);
    });
};