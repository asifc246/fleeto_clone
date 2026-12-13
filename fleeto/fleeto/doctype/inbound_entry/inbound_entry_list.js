frappe.listview_settings["Inbound Entry"] = {
	add_fields: ["eta", "received_count", "remaining_count", "docstatus"],
	hide_name_column: false,
	get_indicator(doc) {
		const remaining = cint(doc.remaining_count);
		const received = cint(doc.received_count);
		if (cint(doc.docstatus) === 2) {
			return [__("Cancelled"), "red", "docstatus,=,2"];
		}
		if (remaining <= 0 && received > 0) {
			return [__("Fully Received"), "green", "remaining_count,=,0"];
		}
		if (remaining > 0 && received > 0) {
			return [__("Partial"), "orange", "remaining_count,>,0"];
		}
		if (cint(doc.docstatus) === 1) {
			return [__("Expected"), "blue", "docstatus,=,1"];
		}
		return [__("Draft"), "gray", "docstatus,=,0"];
	},
	formatters: {
		received_count(value) {
			return inbound_stat_pill(value, "green");
		},
		remaining_count(value) {
			return inbound_stat_pill(value, "blue");
		},
		eta(value) {
			if (!value) {
				return "";
			}
			const days_left = inbound_days_left(value);
			const date_label = frappe.datetime.str_to_user(value);
			if (days_left === null) {
				return date_label;
			}
			let label = "";
			let color = "blue";
			if (days_left < 0) {
				label = __("Overdue {0}d", [Math.abs(days_left)]);
				color = "red";
			} else if (days_left === 0) {
				label = __("Due today");
				color = "orange";
			} else {
				label = __("{0}d left", [days_left]);
				color = days_left <= 2 ? "orange" : "blue";
			}
			return `${frappe.utils.escape_html(date_label)}
				<span class="indicator-pill ${color} ellipsis" style="margin-left: 6px;">
					<span class="ellipsis">${frappe.utils.escape_html(label)}</span>
				</span>`;
		},
	},
	onload(listview) {
		backfill_inbound_list_counts(listview);
	},
};

function inbound_stat_pill(value, color) {
	const n = cint(value);
	return `<span class="indicator-pill ${color} ellipsis">
		<span class="ellipsis">${n}</span>
	</span>`;
}

function inbound_days_left(eta) {
	if (!eta) {
		return null;
	}
	const eta_day = moment(eta).startOf("day");
	const today = moment().startOf("day");
	return eta_day.diff(today, "days");
}

function backfill_inbound_list_counts(listview) {
	const refresh = listview.refresh.bind(listview);
	let running = false;
	listview.refresh = function () {
		const result = refresh();
		Promise.resolve(result).finally(() => {
			if (running) {
				return;
			}
			const names = (listview.data || []).map((row) => row.name).filter(Boolean);
			if (!names.length) {
				return;
			}
			running = true;
			frappe
				.xcall(
					"fleeto.fleeto.doctype.inbound_entry.inbound_entry.backfill_inbound_list_counts",
					{ names }
				)
				.then((stats) => {
					if (!stats) {
						return;
					}
					let changed = false;
					(listview.data || []).forEach((row) => {
						const counts = stats[row.name];
						if (!counts) {
							return;
						}
						if (
							cint(row.received_count) !== cint(counts.received) ||
							cint(row.remaining_count) !== cint(counts.remaining)
						) {
							row.received_count = counts.received;
							row.remaining_count = counts.remaining;
							changed = true;
						}
					});
					if (changed && listview.render_list) {
						listview.render_list();
						if (listview.set_rows_as_checked) {
							listview.set_rows_as_checked();
						}
					}
				})
				.finally(() => {
					running = false;
				});
		});
		return result;
	};
}
