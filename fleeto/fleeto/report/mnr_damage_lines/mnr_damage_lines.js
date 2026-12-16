const PAGE_SIZES = [100, 200, 300, 2500];

const DAMAGE_TYPES = [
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

const LOCATIONS = [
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

frappe.query_reports["MNR Damage Lines"] = {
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
			fieldname: "damage_type",
			label: __("Damage Type"),
			fieldtype: "Select",
			options: `\n${DAMAGE_TYPES.join("\n")}`,
		},
		{
			fieldname: "location",
			label: __("Location"),
			fieldtype: "Select",
			options: `\n${LOCATIONS.join("\n")}`,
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
			`<span class="text-muted" style="font-size:12px;">${__(
				"One row per damage line on the IN EIR. Hours and cost come from the linked repair order."
			)}</span>`
		);
		setup_damage_paging(report);
		bind_damage_export(report);
	},

	after_datatable_render() {
		update_damage_paging(frappe.query_report);
	},

	formatter(value, row, column, data, default_formatter) {
		if (!data || column.fieldname !== "photo" || value !== "Yes") {
			return default_formatter(value, row, column, data);
		}
		return `<span style="color:#0f766e;font-weight:600;">${__("Yes")}</span>`;
	},
};

function setup_damage_paging(report) {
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
	mark_damage_paging(report, 100);
	report.$mnr_paging.on("click", ".btn-paging", (e) => {
		const value = cint($(e.currentTarget).data("value")) || 100;
		report._mnr_page_count = value;
		mark_damage_paging(report, value);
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
			mark_damage_paging(report, 100);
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

function mark_damage_paging(report, value) {
	if (!report?.$mnr_paging?.length) {
		return;
	}
	report.$mnr_paging.find(".btn-paging").removeClass("btn-info");
	report.$mnr_paging.find(`.btn-paging[data-value="${value}"]`).addClass("btn-info");
}

function update_damage_paging(report) {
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
		mark_damage_paging(report, limit);
		report._mnr_page_count = limit;
	} else {
		mark_damage_paging(report, report._mnr_page_count || 100);
	}
}

function bind_damage_export(report) {
	if (report._mnr_export_ready) {
		return;
	}
	report._mnr_export_ready = true;
	report.export_report = function () {
		const filters = this.get_filter_values(true) || {};
		filters.show_all = 1;
		open_url_post(frappe.request.url, {
			cmd: "fleeto.fleeto.report.mnr_damage_lines.mnr_damage_lines.export_damage_lines",
			filters,
		});
	};
}
