const STAGE_COLORS = {
	Expected: "#475569",
	"Awaiting Repair": "#be123c",
	"Under Repair": "#c2410c",
	"Ready for OUT": "#0f766e",
	"Gated Out": "#64748b",
};

const PAGE_SIZES = [100, 200, 300, 2500];

frappe.query_reports["MNR Report"] = {
	filters: [
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.add_months(frappe.datetime.get_today(), -1),
			reqd: 1,
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
			reqd: 1,
		},
		{
			fieldname: "as_of",
			label: __("As of"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
			reqd: 1,
		},
		{
			fieldname: "project",
			label: __("Project"),
			fieldtype: "Link",
			options: "Project",
		},
		{
			fieldname: "line",
			label: __("Shipping Line"),
			fieldtype: "Link",
			options: "Project Shipping Line",
		},
		{
			fieldname: "container_number",
			label: __("Container Number"),
			fieldtype: "Link",
			options: "Serial No",
		},
		{
			fieldname: "yard",
			label: __("Yard"),
			fieldtype: "Link",
			options: "Warehouse",
		},
		{
			fieldname: "stage",
			label: __("Stage"),
			fieldtype: "Select",
			options: "\nExpected\nAwaiting Repair\nUnder Repair\nReady for OUT\nGated Out",
		},
		{
			fieldname: "max_dwell",
			label: __("Max Dwell Days"),
			fieldtype: "Int",
			default: 5,
		},
		{
			fieldname: "free_days",
			label: __("Free Storage Days"),
			fieldtype: "Int",
			default: 0,
		},
		{
			fieldname: "ready_alert_days",
			label: __("Ready Alert Days"),
			fieldtype: "Int",
			default: 3,
		},
		{
			fieldname: "storage_rate_20",
			label: __("Storage / Day 20ft"),
			fieldtype: "Currency",
			default: 10,
		},
		{
			fieldname: "storage_rate_40",
			label: __("Storage / Day 40ft"),
			fieldtype: "Currency",
			default: 20,
		},
		{
			fieldname: "lolo_rate_20",
			label: __("LOLO 20ft"),
			fieldtype: "Currency",
			default: 75,
		},
		{
			fieldname: "lolo_rate_40",
			label: __("LOLO 40ft"),
			fieldtype: "Currency",
			default: 125,
		},
		{
			fieldname: "row_limit",
			label: __("Row Limit"),
			fieldtype: "Int",
			default: 100,
			hidden: 1,
		},
		{
			fieldname: "show_all",
			label: __("Show All"),
			fieldtype: "Check",
			default: 0,
			hidden: 1,
		},
	],

	onload(report) {
		report.page.add_inner_message(
			`<span class="text-muted" style="font-size:12px;">
				${Object.keys(STAGE_COLORS)
					.map(
						(stage) =>
							`<span style="color:${STAGE_COLORS[stage]};font-weight:600;">●</span> ${__(stage)}`
					)
					.join("&nbsp;&nbsp;")}
				&nbsp;|&nbsp;
				${__("Gated-out charges come from the OUT stay tariff. Containers still in the yard use the estimate rates.")}
			</span>`
		);
		setup_mnr_paging(report);
		bind_mnr_export(report);
		bind_mnr_cards(report);
	},

	after_datatable_render() {
		update_mnr_paging(frappe.query_report);
	},

	formatter(value, row, column, data, default_formatter) {
		if (!data) {
			return default_formatter(value, row, column, data);
		}
		if (column.fieldname === "current_stage" && value && STAGE_COLORS[value]) {
			return `<span style="color:${STAGE_COLORS[value]};font-weight:600;">${frappe.utils.escape_html(
				String(value)
			)}</span>`;
		}
		if (
			(column.fieldname === "data_quality_flag" && value) ||
			(column.fieldname === "late_arrival" && value === "Yes") ||
			(column.fieldname === "over_dwell" && value === "Yes")
		) {
			return `<span style="color:#be123c;font-weight:600;">${frappe.utils.escape_html(
				String(value)
			)}</span>`;
		}
		return default_formatter(value, row, column, data);
	},
};

function setup_mnr_paging(report) {
	if (report._mnr_paging_ready) {
		return;
	}
	report._mnr_paging_ready = true;
	report._mnr_page_count = 100;
	report.$mnr_paging = $(`
		<div class="list-paging-area level mnr-paging-area" style="display:none;margin-top:8px;">
			<div class="level-left">
				<div class="btn-group">
					${PAGE_SIZES.map(
						(value) => `
						<button type="button" class="btn btn-default btn-sm btn-paging" data-value="${value}">
							${value}
						</button>
					`
					).join("")}
				</div>
			</div>
			<div class="level-right">
				<button type="button" class="btn btn-default btn-sm btn-more">${__("Show More")}</button>
				<button type="button" class="btn btn-default btn-sm btn-show-all" style="margin-left:8px;">
					${__("Show All")}
				</button>
			</div>
		</div>
	`);
	if (report.$report?.length) {
		report.$mnr_paging.insertAfter(report.$report);
	} else {
		report.$mnr_paging.appendTo(report.page.main);
	}
	mark_mnr_paging(report, 100);
	report.$mnr_paging.on("click", ".btn-paging", (e) => {
		const value = cint($(e.currentTarget).data("value")) || 100;
		report._mnr_page_count = value;
		mark_mnr_paging(report, value);
		report.set_filter_value({ show_all: 0, row_limit: value });
	});
	report.$mnr_paging.on("click", ".btn-more", () => {
		const step = report._mnr_page_count || 100;
		const current = cint(report.get_filter_value("row_limit")) || step;
		report.set_filter_value({ show_all: 0, row_limit: current + step });
	});
	report.$mnr_paging.on("click", ".btn-show-all", () => {
		report.set_filter_value({ row_limit: 0, show_all: 1 });
	});
	(report.filters || []).forEach((filter) => {
		if (!filter?.df || filter.df.fieldname === "row_limit" || filter.df.fieldname === "show_all") {
			return;
		}
		const previous = filter.df.on_change;
		filter.df.on_change = () => {
			report._mnr_page_count = 100;
			mark_mnr_paging(report, 100);
			const limit = report.get_filter("row_limit");
			const show_all = report.get_filter("show_all");
			if (show_all && cint(show_all.get_value())) {
				show_all.set_value(0);
			}
			if (limit && cint(limit.get_value()) !== 100) {
				limit.set_value(100);
			}
			if (previous) {
				previous(report);
			}
		};
	});
	if (!report._mnr_refresh_wrapped) {
		report._mnr_refresh_wrapped = true;
		const original = report.refresh.bind(report);
		report.refresh = function (...args) {
			report._mnr_exporting = false;
			if (report.$mnr_paging) {
				report.$mnr_paging.hide();
			}
			return original(...args);
		};
	}
}

function mark_mnr_paging(report, value) {
	if (!report?.$mnr_paging?.length) {
		return;
	}
	report.$mnr_paging.find(".btn-paging").removeClass("btn-info");
	report.$mnr_paging.find(`.btn-paging[data-value="${value}"]`).addClass("btn-info");
}

function update_mnr_paging(report) {
	if (!report?.$mnr_paging?.length) {
		return;
	}
	const meta = report.$status?.find(".mnr-page-meta");
	const total = cint(meta?.attr("data-total"));
	const has_more = cint(meta?.attr("data-has-more"));
	if (!total) {
		report.$mnr_paging.hide();
		return;
	}
	report.$mnr_paging.show();
	report.$mnr_paging.find(".btn-more, .btn-show-all").toggle(!!has_more);
	if (cint(report.get_filter_value("show_all"))) {
		report.$mnr_paging.find(".btn-paging").removeClass("btn-info");
		return;
	}
	const limit = cint(report.get_filter_value("row_limit")) || 100;
	if (PAGE_SIZES.includes(limit)) {
		mark_mnr_paging(report, limit);
		report._mnr_page_count = limit;
	} else {
		mark_mnr_paging(report, report._mnr_page_count || 100);
	}
}

function bind_mnr_cards(report) {
	if (report._mnr_cards_ready) {
		return;
	}
	report._mnr_cards_ready = true;
	report.render_summary = function (data) {
		render_mnr_cards(this, data || []);
	};
}

function render_mnr_cards(report, cards) {
	const sections = [];
	cards.forEach((card) => {
		const title = card.section || "";
		let section = sections.find((item) => item.title === title);
		if (!section) {
			section = { title, cards: [] };
			sections.push(section);
		}
		section.cards.push(card);
	});
	const html = sections
		.map((section) => {
			const row = section.cards
				.map((card) => {
					const header = card.header || "1F4E79";
					const ink = card.ink || "1F3864";
					return `<div class="mnr-kpi-card">
						<div class="mnr-kpi-label" style="background:#${header};">${frappe.utils.escape_html(
						card.label || ""
					)}</div>
						<div class="mnr-kpi-value" style="color:#${ink};">${format_mnr_card(card)}</div>
					</div>`;
				})
				.join("");
			return `<div class="mnr-kpi-section">
				<div class="mnr-kpi-title">${frappe.utils.escape_html(section.title)}</div>
				<div class="mnr-kpi-row">${row}</div>
			</div>`;
		})
		.join("");
	report.$summary
		.addClass("mnr-kpi")
		.html(
			`<style>
				.mnr-kpi { display: block; margin: 0 0 12px; }
				.mnr-kpi-title {
					margin: 14px 0 8px; color: #1F4E79; font-family: Arial, sans-serif;
					font-size: 13px; font-weight: 700;
				}
				.mnr-kpi-section:first-child .mnr-kpi-title { margin-top: 4px; }
				.mnr-kpi-row {
					display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10px;
				}
				.mnr-kpi-card {
					display: flex; flex-direction: column; border: 1px solid #d0d7de;
					background: #F5F7FA; min-width: 0;
				}
				.mnr-kpi-label {
					box-sizing: border-box; height: 58px; display: flex; align-items: center;
					justify-content: center; padding: 6px 8px; color: #fff; text-align: center;
					font-family: Arial, sans-serif; font-size: 11px; font-weight: 700; line-height: 1.25;
				}
				.mnr-kpi-value {
					box-sizing: border-box; height: 72px; display: flex; align-items: center;
					justify-content: center; padding: 8px; background: #F5F7FA;
					font-family: Arial, sans-serif; font-size: 28px; font-weight: 700; line-height: 1;
				}
				@media (max-width: 1100px) {
					.mnr-kpi-row { grid-template-columns: repeat(2, minmax(0, 1fr)); }
					.mnr-kpi-value { font-size: 22px; }
				}
			</style>${html}`
		)
		.show();
}

function format_mnr_card(card) {
	const value = card.value;
	if (card.datatype === "Currency") {
		return frappe.format(value, { fieldtype: "Currency" });
	}
	if (card.datatype === "Float") {
		return frappe.format(value, { fieldtype: "Float", precision: 1 });
	}
	return frappe.format(value, { fieldtype: "Int" });
}

function bind_mnr_export(report) {
	if (report._mnr_export_ready) {
		return;
	}
	report._mnr_export_ready = true;
	report.export_report = function () {
		const filters = this.get_filter_values(true) || {};
		filters.show_all = 1;
		open_url_post(frappe.request.url, {
			cmd: "fleeto.fleeto.report.mnr_report.mnr_report.export_mnr_workbook",
			filters,
		});
	};
}
