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
            .bc-btn-outline { border: 1px solid #1f6fd1; color: #1f6fd1; font-weight: 600; }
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
            /* Frappe Link controls add their own spacing (form-group margin, empty label row, help box);
               strip it so they sit exactly like the plain date / select / search inputs */
            .bc-filter-field .frappe-control,
            .bc-filter-field .form-group { margin: 0 !important; padding: 0 !important; }
            .bc-filter-field .clearfix,
            .bc-filter-field .help-box,
            .bc-filter-field .control-label,
            .bc-filter-field .control-value { display: none !important; }
            .bc-filter-field .control-input-wrapper,
            .bc-filter-field .control-input,
            .bc-filter-field .awesomplete { display: block !important; margin: 0 !important; padding: 0 !important; width: 100%; }
            .bc-filter-field input.form-control { height: 30px !important; margin: 0 !important; }
            .bc-filter-field .link-btn { top: 0 !important; height: 30px; display: flex; align-items: center; }
            .bc-filter-bottom { display: flex; justify-content: space-between; align-items: center; margin-top: 10px; gap: 8px; flex-wrap: wrap; }
            .bc-tabs { display: flex; gap: 4px; overflow-x: auto; max-width: 100%; padding-bottom: 2px; }

            .bc-table { background: #fff; border: 1px solid #d9dee3; border-radius: 10px; overflow: hidden; }
            /* Last column (Actions) widened to 96px to fit Open / W / Legs */
            .bc-grid-header, .bc-grid-row { display: grid; grid-template-columns: 82px 108px 72px minmax(100px, 1.2fr) minmax(90px, 1fr) 96px minmax(80px, .8fr) minmax(90px, .9fr) minmax(80px, .9fr) 50px 56px 44px 64px minmax(80px, .7fr) 96px; gap: 6px; align-items: center; padding: 8px 12px; }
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

            /* Leg prediction dialog (rendered in a modal, outside .bc-wrapper) */
            .bc-cont { border: 1px solid #d9dee3; border-radius: 8px; margin-bottom: 12px; overflow: hidden; background: #fff; }
            .bc-cont-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 8px 12px; background: #dce8f7; flex-wrap: wrap; }
            .bc-cont-title { display: flex; align-items: center; gap: 8px; min-width: 0; flex-wrap: wrap; }
            .bc-cont-title b { font-size: 13px; color: #1f3a5f; }
            .bc-sr { display: inline-flex; align-items: center; justify-content: center; min-width: 26px; height: 26px; padding: 0 6px; border-radius: 6px; background: #1f3a5f; color: #fff; font-size: 12px; font-weight: 700; }
            .bc-sr-of { font-size: 11px; color: #5b6770; }
            .bc-cont-bar { width: 120px; height: 5px; background: #c3d3e8; border-radius: 3px; overflow: hidden; }
            .bc-cont-bar > div { height: 5px; background: #16a34a; }
            .bc-cont-scroll { overflow-x: auto; }
            .bc-cont table { margin: 0; width: 100%; font-size: 12px; }
            .bc-cont th { font-size: 10px; text-transform: uppercase; color: #3d4b59; white-space: nowrap; background: #eef1f4; }
            .bc-cont td { vertical-align: middle !important; }
            .bc-tag { display: inline-block; padding: 1px 8px; border-radius: 999px; font-size: 10px; font-weight: 600; }
            .bc-tag-done { background: #e4f5e9; color: #14653a; }
            .bc-tag-pend { background: #fde7ef; color: #8f1d49; }
            .bc-tag-draft { background: #fff3d6; color: #7a4b00; }
            .bc-tag-direct { background: #e0ecfb; color: #1f6fd1; }
            .bc-tag-in { background: #e0ecfb; color: #1f6fd1; }
            .bc-tag-out { background: #fff3d6; color: #8a5200; }
            .bc-cont-note { padding: 10px 12px; color: #8a95a0; font-size: 12px; }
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
                    <button class="bc-btn bc-btn-outline" id="btn-export-pred" title="Summary + leg prediction (same as the Legs dialog)">Export with Prediction</button>
                    <button class="bc-btn bc-btn-primary" id="btn-export-xlsx" title="Summary sheet only">Export Excel</button>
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
                    <div class="bc-num">Bal</div><div class="bc-num" title="Net containers added (+) or removed (-) by submitted Container Transfers">Transfer Qty</div><div>Progress</div><div style="text-align:center">Actions</div>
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

        $('#btn-export-xlsx').on('click', function() { exportToExcel(false); });
        $('#btn-export-pred').on('click', function() { exportToExcel(true); });

        $body.on('click', '.tab-btn', function() {
            currentFilter = $(this).data('tab');
            if (cachedData) renderView(cachedData);
        });

        // Leg prediction dialog
        // Transfer Qty: open the Container Transfers that changed this booking
        $body.on('click', '.bc-ct-qty', function(e) {
            e.preventDefault();
            const names = String($(this).data('ct') || '').split(',').filter(Boolean);
            if (!names.length) return;
            frappe.route_options = { name: ['in', names] };
            frappe.set_route('List', 'Fleeto Container Transfer');
        });
        $body.on('click', '.btn-legs', function() {
            showLegDetails($(this).data('booking'));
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
            kpiCard('Estimated', k.est || 0, '', `<span class="bc-kpi-sub">legs × containers + movements</span>`) +
            kpiCard('Completed', k.cmpl || 0, '#14653a') +
            kpiCard('Balance', k.bal || 0, '#8f1d49') +
            kpiCard('Overall Progress', `${k.pct || 0}%`, '', progressBar(k.pct)) +
            kpiCard(`Legs · ${k.trip_orders || 0} orders`, `${k.trip_cmpl || 0}/${k.trip_est || 0}`, '', progressBar(k.trip_pct, '#d98e04')) +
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
                    <div class="bc-sub">${isMat ? `${r.in_est} IN · ${r.out_est} OUT` : `${r.legs || 1} legs × ${r.units || 1} ${esc(r.units_label)}`}</div>
                </div>
                <div data-l="Cmpl" class="bc-mono bc-num" style="color:#14653a; font-weight:600;">
                    ${r.cmpl || 0}
                    ${isMat ? `<div class="bc-sub">${r.in_cmpl} IN · ${r.out_cmpl} OUT</div>` : ''}
                </div>
                <div data-l="Bal" class="bc-mono bc-num">
                    <span style="background:${esc(r.bal_bg || 'transparent')}; color:${esc(r.bal_fg || 'inherit')}; padding:1px 5px; border-radius:4px;">${r.bal || 0}</span>
                </div>
                <div data-l="Transfer Qty" class="bc-mono bc-num">
                    ${r.ct_qty ? `<a href="#" class="bc-ct-qty" data-ct="${esc((r.ct_names || []).join(','))}" title="${esc((r.ct_names || []).join(', '))}" style="color:${r.ct_qty > 0 ? '#14653a' : '#8f1d49'}; font-weight:600; text-decoration:none;">${r.ct_qty > 0 ? '+' : ''}${r.ct_qty}</a>` : ''}
                </div>
                <div class="full bc-prog" data-l="Progress">
                    <div class="bc-bar"><div style="background:${esc(r.bar_color || '#1f6fd1')}; width:${r.pct || 0}%"></div></div>
                    <span style="font-size:10px; color:#5b6770">${r.pct || 0}%</span>
                </div>
                <div class="full bc-actions">
                    <a href="/app/sales-order/${encodeURIComponent(r.name)}" target="_blank" class="bc-btn bc-btn-sm">Open</a>
                    <a href="/app/project-waybill?booking_number=${encodeURIComponent(r.name)}" target="_blank" class="bc-btn bc-btn-sm" title="Waybills">W</a>
                    <button class="bc-btn bc-btn-sm btn-legs" data-booking="${esc(r.name)}" title="Leg prediction">Legs</button>
                </div>
            </div>`;
        }).join(''));
    }

    // ------------------------------------------------------------------
    // Leg prediction dialog
    // ------------------------------------------------------------------
    function showLegDetails(booking) {
        frappe.call({
            method: 'fleeto.fleeto.page.booking_controller.booking_controller.get_leg_details',
            args: { booking: booking },
            freeze: true,
            callback: function(r) {
                if (!r.message) return;
                let d = r.message;
                let dlg = new frappe.ui.Dialog({
                    title: __('Leg Prediction') + ' · ' + esc(d.order),
                    size: 'extra-large',
                    fields: [{ fieldtype: 'HTML', fieldname: 'body' }]
                });
                dlg.fields_dict.body.$wrapper.html(d.mode === 'material' ? legsMaterialHtml(d) : legsTripsHtml(d));
                dlg.show();
            }
        });
    }

    // Container Transfer that brought the waybill to this booking: 'CT-.. (recreated from PWB-..)'
    function ctCell(w) {
        if (!w.transfer) return '<span class="text-muted">-</span>';
        const name = w.transfer.split(' ')[0];
        const rest = w.transfer.slice(name.length);
        return `<a href="/app/fleeto-container-transfer/${encodeURIComponent(name)}" target="_blank">${esc(name)}</a>`
            + `<span class="text-muted">${esc(rest)}</span>`;
    }

    function legHeader(d, extra) {
        return `<div style="margin-bottom:10px; color:#5b6770; font-size:12px;">
            <b>${esc(d.customer)}</b> · ${esc(d.operation || '-')} · ${esc(d.booking)} ${extra || ''}
        </div>`;
    }

    function legStat(label, val, color) {
        return `<div style="flex:1; min-width:110px; border:1px solid #d9dee3; border-radius:8px; padding:8px 10px; background:#fff;">
            <div style="font-size:11px; color:#5b6770;">${esc(label)}</div>
            <div style="font-size:20px; font-weight:700; ${color ? 'color:' + color : ''}">${val}</div>
        </div>`;
    }

    function legsTripsHtml(d) {
        const wbLink = w => `<a href="/app/project-waybill/${encodeURIComponent(w.name)}" target="_blank">${esc(w.name)}</a>`;
        const dash = '<span class="text-muted">-</span>';
        const total = d.total_containers || (d.containers || []).length;

        let blocks = (d.containers || []).map(c => {
            let pct = d.legs ? Math.round((c.cmpl / d.legs) * 100) : 0;
            let rows = c.legs.map(l => {
                let w = l.waybill;
                return `
                <tr>
                    <td>${l.leg}</td>
                    <td>${esc(l.activity || '-')}</td>
                    <td>${esc(l.loading || '-')}</td>
                    <td>${esc(l.off_loading || '-')}</td>
                    <td>${l.done ? '<span class="bc-tag bc-tag-done">Done</span>' : '<span class="bc-tag bc-tag-pend">Pending</span>'}</td>
                    <td>${w ? esc(w.vehicle || '-') : dash}</td>
                    <td>${w ? esc(w.driver || '-') : dash}</td>
                    <td>${w ? wbLink(w) : dash}</td>
                    <td>${w ? esc(w.status) : dash}</td>
                    <td>${w ? ctCell(w) : dash}</td>
                </tr>`;
            }).join('');

            return `
            <div class="bc-cont">
                <div class="bc-cont-head">
                    <div class="bc-cont-title">
                        <span class="bc-sr" title="Container serial number">${c.sr}</span>
                        <b>${esc(c.no)}${c.placeholder ? ' <span class="text-muted" style="font-weight:400">(no container no. yet)</span>' : ''}</b>
                        <span class="bc-sr-of">Container ${c.sr} of ${total}</span>
                        ${c.transfer_in ? `<span class="bc-tag bc-tag-direct" title="Container Transfer">${esc(c.transfer_in)}</span>` : ''}
                    </div>
                    <div style="display:flex; align-items:center; gap:8px;">
                        <span>${c.cmpl} / ${d.legs} legs</span>
                        <div class="bc-cont-bar"><div style="width:${pct}%"></div></div>
                    </div>
                </div>
                <div class="bc-cont-scroll">
                    <table class="table table-bordered table-sm">
                        <thead><tr>
                            <th>Leg</th><th>Activity</th><th>Loading</th><th>Off-Loading</th><th>Status</th>
                            <th>Vehicle</th><th>Driver</th><th>Waybill ID</th><th>Waybill Status</th><th>Container Transfer</th>
                        </tr></thead>
                        <tbody>${rows}</tbody>
                    </table>
                </div>
            </div>`;
        }).join('') || `<div class="bc-empty">No containers found for this booking.</div>`;

        let warn = (d.unmatched_waybills || []).length
            ? `<div class="alert alert-warning" style="font-size:12px;">
                   ${d.unmatched_waybills.length} waybill(s) could not be matched to a free container/leg slot:
                   ${d.unmatched_waybills.map(n => esc(n)).join(', ')}
               </div>` : '';

        let outs = d.transferred_out || [];
        let outBlock = outs.length ? `
            <div class="bc-cont">
                <div class="bc-cont-head" style="background:#fff3d6;">
                    <div class="bc-cont-title"><b>Containers transferred out of this booking (${outs.length})</b></div>
                </div>
                <div class="bc-cont-scroll">
                    <table class="table table-bordered table-sm">
                        <thead><tr><th>Container</th><th>To Booking</th><th>Container Transfer</th><th>Date</th><th>Reason</th></tr></thead>
                        <tbody>${outs.map(t => `
                            <tr>
                                <td>${esc(t.no)}</td>
                                <td>${t.to_booking ? `<a href="/app/sales-order/${encodeURIComponent(t.to_booking)}" target="_blank">${esc(t.to_booking)}</a>` : dash}</td>
                                <td><a href="/app/fleeto-container-transfer/${encodeURIComponent(t.transfer)}" target="_blank">${esc(t.transfer)}</a></td>
                                <td>${esc(t.date || '-')}</td>
                                <td>${esc(t.reason || '-')}</td>
                            </tr>`).join('')}</tbody>
                    </table>
                </div>
            </div>` : '';

        return legHeader(d, `· Legs from <b>${esc(d.source)}</b>`) + `
            <div style="display:flex; gap:8px; flex-wrap:wrap; margin-bottom:12px;">
                ${legStat('Legs per ' + (d.unit_label === 'Trucks' ? 'Truck' : 'Container'), d.legs)}
                ${legStat(d.unit_label, d.units)}
                ${legStat('Estimated (legs × ' + d.unit_label.toLowerCase() + ')', d.est)}
                ${legStat('Completed', d.cmpl, '#14653a')}
                ${legStat('Balance', d.bal, '#8f1d49')}
            </div>
            ${warn}
            ${blocks}
            ${outBlock}`;
    }

    function legsMaterialHtml(d) {
        const wbLink = w => `<a href="/app/project-waybill/${encodeURIComponent(w.name)}" target="_blank">${esc(w.name)}</a>`;
        const dash = '<span class="text-muted">-</span>';
        let t = d.totals;
        let total = (d.lines || []).length;

        let blocks = (d.lines || []).map(ln => {
            let planned = ln.in_est + ln.out_est;
            let done = ln.in_cmpl + ln.out_cmpl;
            let pct = planned ? Math.round((done / planned) * 100) : 0;

            let body;
            if (!ln.moves.length) {
                body = `<div class="bc-cont-note">No IN / OUT planned for this material line.</div>`;
            } else {
                let rows = ln.moves.map(mv => {
                    let w = mv.waybill;
                    const directTag = mv.direct ? ' <span class="bc-tag bc-tag-direct">Direct</span>' : '';
                    let status;
                    if (!w) {
                        status = '<span class="bc-tag bc-tag-pend">Pending</span>';
                    } else if (mv.draft) {
                        status = '<span class="bc-tag bc-tag-draft">Draft</span>' + directTag;
                    } else {
                        status = '<span class="bc-tag bc-tag-done">Done</span>' + directTag;
                    }
                    return `
                    <tr>
                        <td><span class="bc-tag ${mv.type === 'IN' ? 'bc-tag-in' : 'bc-tag-out'}">${mv.type}</span></td>
                        <td>${status}</td>
                        <td>${esc(mv.loading || '-')}</td>
                        <td>${esc(mv.off_loading || '-')}</td>
                        <td>${w ? esc(w.vehicle || '-') : dash}</td>
                        <td>${w ? esc(w.driver || '-') : dash}</td>
                        <td>${w ? wbLink(w) : dash}</td>
                        <td>${w ? esc(w.status) : dash}</td>
                        <td>${w ? ctCell(w) : dash}</td>
                    </tr>`;
                }).join('');
                body = `
                <div class="bc-cont-scroll">
                    <table class="table table-bordered table-sm">
                        <thead><tr>
                            <th>Move</th><th>Status</th><th>Loading</th><th>Off-Loading</th>
                            <th>Vehicle</th><th>Driver</th><th>Waybill ID</th><th>Waybill Status</th><th>Container Transfer</th>
                        </tr></thead>
                        <tbody>${rows}</tbody>
                    </table>
                </div>`;
            }

            return `
            <div class="bc-cont">
                <div class="bc-cont-head">
                    <div class="bc-cont-title">
                        <span class="bc-sr" title="Material line serial number">${ln.sr}</span>
                        <b>${esc(ln.line)}</b>
                        <span class="bc-sr-of">Material ${ln.sr} of ${total} · ${ln.qty} T · ${ln.pallets} pallets</span>
                    </div>
                    <div style="display:flex; align-items:center; gap:8px;">
                        <span>IN ${ln.in_cmpl}/${ln.in_est} · OUT ${ln.out_cmpl}/${ln.out_est}</span>
                        <div class="bc-cont-bar"><div style="width:${pct}%"></div></div>
                    </div>
                </div>
                ${body}
            </div>`;
        }).join('') || `<div class="bc-empty">No material lines found for this booking.</div>`;

        let warn = (d.unmatched_waybills || []).length
            ? `<div class="alert alert-warning" style="font-size:12px;">
                   ${d.unmatched_waybills.length} waybill(s) could not be matched to a free IN/OUT slot:
                   ${d.unmatched_waybills.map(n => esc(n)).join(', ')}
               </div>` : '';

        return legHeader(d, '· Material mode (IN / OUT) · Draft waybills are shown but not counted as completed') + `
            <div style="display:flex; gap:8px; flex-wrap:wrap; margin-bottom:12px;">
                ${legStat('Estimated (IN + OUT)', d.est)}
                ${legStat('IN (cmpl / est)', `${t.in_cmpl} / ${t.in_est}`, '#1f6fd1')}
                ${legStat('OUT (cmpl / est)', `${t.out_cmpl} / ${t.out_est}`, '#d98e04')}
                ${legStat('Completed', d.cmpl, '#14653a')}
                ${legStat('Balance', d.bal, '#8f1d49')}
            </div>
            ${warn}
            ${blocks}`;
    }

    function exportToExcel(withPrediction) {
        if (!cachedData || !cachedData.rows || !cachedData.rows.length) {
            frappe.msgprint(__('No data available to export.'));
            return;
        }
        // server builds the styled workbook using the same filters + status tab
        let args = {
            from_date: $('#f-start').val(),
            to_date: $('#f-end').val(),
            customer: custControl ? custControl.get_value() : '',
            project: projControl ? projControl.get_value() : '',
            operation_type: $('#f-op-type').val(),
            search_term: $('#f-search').val(),
            kind: currentFilter,
            include_prediction: withPrediction ? 1 : 0
        };
        let url = frappe.urllib.get_full_url(
            '/api/method/fleeto.fleeto.page.booking_controller.booking_controller.export_booking_excel?' + $.param(args)
        );
        window.open(url);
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