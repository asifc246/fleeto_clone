from io import BytesIO

import frappe
from frappe import _
from frappe.utils import (
	cint,
	cstr,
	date_diff,
	flt,
	format_datetime,
	formatdate,
	get_datetime,
	getdate,
	now_datetime,
)

from fleeto.fleeto.doctype.container_stay_tariff.container_stay_tariff import (
	calculate_stay_charge,
	pick_stay_tariff_name,
)

STATUS_IN_YARD = "In Yard"
STATUS_IN_TRANSIT = "In Transit"

STATUS_ORDER = (STATUS_IN_YARD, STATUS_IN_TRANSIT)

STATUS_CHART_COLORS = {
	STATUS_IN_YARD: "#0f766e",
	STATUS_IN_TRANSIT: "#c2410c",
}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	columns = get_columns(filters)
	data = get_data(filters)
	chart = get_chart_data(data)
	summary = get_report_summary(data)
	data, message = _paginate_data(data, filters)
	return columns, data, message, chart, summary


def _row_limit_value(filters):
	if filters.get("row_limit") in (None, ""):
		return 100
	return max(cint(filters.get("row_limit")), 0)


def _paginate_data(data, filters):
	total = len(data)
	limit = _row_limit_value(filters)
	if limit <= 0 or limit >= total:
		shown = total
		has_more = 0
		page_data = data
		label = _("Showing all {0} rows").format(total)
	else:
		shown = limit
		has_more = 1
		page_data = data[:limit]
		label = _("Showing {0} of {1}").format(shown, total)

	message = (
		f'<span class="cm-page-meta" data-shown="{shown}" data-total="{total}" '
		f'data-has-more="{has_more}">{frappe.utils.escape_html(label)}</span>'
	)
	return page_data, message


def get_columns(filters=None):
	filters = filters or {}
	columns = [
		{
			"label": _("Container No"),
			"fieldname": "container_number",
			"fieldtype": "Data",
			"width": 120,
		},
		{
			"label": _("Type"),
			"fieldname": "container_type",
			"fieldtype": "Data",
			"width": 70,
		},
		{
			"label": _("Seal"),
			"fieldname": "container_seal",
			"fieldtype": "Data",
			"width": 110,
		},
		{
			"label": _("Customer"),
			"fieldname": "customer",
			"fieldtype": "Link",
			"options": "Customer",
			"width": 130,
		},
		{
			"label": _("Project"),
			"fieldname": "project",
			"fieldtype": "Link",
			"options": "Project",
			"width": 130,
		},
		{
			"label": _("Waybill"),
			"fieldname": "project_waybill",
			"fieldtype": "Link",
			"options": "Project Waybill",
			"width": 140,
		},
		{
			"label": _("Order Number"),
			"fieldname": "order_number",
			"fieldtype": "Data",
			"width": 130,
		},
		{
			"label": _("CRO Number"),
			"fieldname": "cro_number",
			"fieldtype": "Data",
			"width": 130,
		},
		{
			"label": _("Loading Location"),
			"fieldname": "loading_location",
			"fieldtype": "Data",
			"width": 140,
		},
		{
			"label": _("Offloading Location"),
			"fieldname": "offloading_location",
			"fieldtype": "Data",
			"width": 140,
		},
		{
			"label": _("Operation Type"),
			"fieldname": "operation_type",
			"fieldtype": "Data",
			"width": 130,
		},
		{
			"label": _("Route Details"),
			"fieldname": "routes",
			"fieldtype": "Data",
			"width": 220,
		},
		{
			"label": _("Truck"),
			"fieldname": "vehicle",
			"fieldtype": "Link",
			"options": "Vehicle",
			"width": 120,
		},
		{
			"label": _("Driver"),
			"fieldname": "driver",
			"fieldtype": "Link",
			"options": "Driver",
			"width": 120,
		},
		{
			"label": _("Driver Name"),
			"fieldname": "driver_name",
			"fieldtype": "Data",
			"width": 140,
		},
		{
			"label": _("Transporter"),
			"fieldname": "transporter",
			"fieldtype": "Link",
			"options": "Supplier",
			"width": 140,
		},
		{
			"label": _("Remarks"),
			"fieldname": "movement_remarks",
			"fieldtype": "Data",
			"width": 180,
		},
		{
			"label": _("Waybill Remarks"),
			"fieldname": "waybill_remarks",
			"fieldtype": "Data",
			"width": 180,
		},
		{
			"label": _("Current Status"),
			"fieldname": "current_status",
			"fieldtype": "Data",
			"width": 120,
		},
		{
			"label": _("Current Yard"),
			"fieldname": "current_yard",
			"fieldtype": "Link",
			"options": "Warehouse",
			"width": 140,
		},
		{
			"label": _("Movement"),
			"fieldname": "movement_path",
			"fieldtype": "Data",
			"width": 220,
		},
		{
			"label": _("OUT Yard"),
			"fieldname": "out_yard",
			"fieldtype": "Link",
			"options": "Warehouse",
			"width": 130,
		},
		{
			"label": _("OUT Time"),
			"fieldname": "out_time",
			"fieldtype": "Datetime",
			"width": 150,
		},
		{
			"label": _("OUT Remarks"),
			"fieldname": "out_remarks",
			"fieldtype": "Data",
			"width": 180,
		},
		{
			"label": _("IN Yard"),
			"fieldname": "in_yard",
			"fieldtype": "Link",
			"options": "Warehouse",
			"width": 130,
		},
		{
			"label": _("IN Time"),
			"fieldname": "in_time",
			"fieldtype": "Datetime",
			"width": 150,
		},
		{
			"label": _("IN Remarks"),
			"fieldname": "in_remarks",
			"fieldtype": "Data",
			"width": 180,
		},
		{
			"label": _("Days"),
			"fieldname": "dwell_days",
			"fieldtype": "Int",
			"width": 70,
		},
		{
			"label": _("Storage Price"),
			"fieldname": "storage_price",
			"fieldtype": "Currency",
			"width": 120,
		},
		{
			"label": _("OUT EIR"),
			"fieldname": "out_eir",
			"fieldtype": "Link",
			"options": "EIR",
			"width": 120,
		},
		{
			"label": _("IN EIR"),
			"fieldname": "in_eir",
			"fieldtype": "Link",
			"options": "EIR",
			"width": 120,
		},
	]
	if cint(filters.get("show_canceled")):
		columns.append(
			{
				"label": _("Cancel Reason"),
				"fieldname": "cancel_reason",
				"fieldtype": "Data",
				"width": 200,
			}
		)
	return columns


def _format_cancel_reason(reason, detail):
	reason = cstr(reason).strip()
	detail = cstr(detail).strip()
	if reason and detail:
		return f"{reason} - {detail}"
	return reason or detail or None


def get_data(filters):
	show_canceled = cint(filters.get("show_canceled"))
	has_cancel_reason = frappe.db.has_column("EIR", "cancel_reason")
	has_cancel_detail = frappe.db.has_column("EIR", "cancel_reason_detail")

	if show_canceled:
		conditions = ["e.docstatus in (1, 2)"]
	else:
		conditions = ["e.docstatus = 1"]
	values = {}

	leg_match = []
	if filters.get("from_date"):
		leg_match.append("IFNULL({alias}.gate_in_time, {alias}.gate_out_time) >= %(from_date)s")
		values["from_date"] = get_datetime(filters.from_date)
	if filters.get("to_date"):
		leg_match.append(
			"IFNULL({alias}.gate_in_time, {alias}.gate_out_time) < DATE_ADD(%(to_date)s, INTERVAL 1 DAY)"
		)
		values["to_date"] = getdate(filters.to_date)
	if filters.get("yard"):
		leg_match.append("{alias}.yard = %(yard)s")
		values["yard"] = filters.yard
	if leg_match:
		on_e = " AND ".join(part.format(alias="e") for part in leg_match)
		on_sib = " AND ".join(part.format(alias="sib") for part in leg_match)
		conditions.append(
			f"""(
				({on_e})
				OR (
					e.docstatus = 1
					AND ifnull(e.project_waybill, '') != ''
					AND exists (
						select 1
						from `tabEIR` sib
						where sib.docstatus = 1
							and sib.container_number = e.container_number
							and sib.project_waybill = e.project_waybill
							and {on_sib}
					)
				)
			)"""
		)

	if filters.get("terminal"):
		conditions.append("ifnull(w.yard, '') = %(terminal)s")
		values["terminal"] = filters.terminal

	if filters.get("project_waybill"):
		conditions.append("e.project_waybill = %(project_waybill)s")
		values["project_waybill"] = filters.project_waybill

	if filters.get("order_number"):
		conditions.append("w.customer_po LIKE %(order_number)s")
		values["order_number"] = f"%{filters.order_number.strip()}%"

	if filters.get("cro_number"):
		conditions.append("w.cro_number LIKE %(cro_number)s")
		values["cro_number"] = f"%{filters.cro_number.strip()}%"

	if filters.get("loading_location"):
		conditions.append(
			"""(
				exists (
					select 1
					from `tabRoute Details` rd_load
					where rd_load.parenttype = 'Project Waybill'
						and rd_load.parent = e.project_waybill
						and rd_load.loading like %(loading_location)s
				)
				or (
					not exists (
						select 1
						from `tabRoute Details` rd_load0
						where rd_load0.parenttype = 'Project Waybill'
							and rd_load0.parent = e.project_waybill
					)
					and w.loading_location like %(loading_location)s
				)
			)"""
		)
		values["loading_location"] = f"%{filters.loading_location.strip()}%"

	if filters.get("offloading_location"):
		conditions.append(
			"""(
				exists (
					select 1
					from `tabRoute Details` rd_off
					where rd_off.parenttype = 'Project Waybill'
						and rd_off.parent = e.project_waybill
						and rd_off.off_loading like %(offloading_location)s
				)
				or (
					not exists (
						select 1
						from `tabRoute Details` rd_off0
						where rd_off0.parenttype = 'Project Waybill'
							and rd_off0.parent = e.project_waybill
					)
					and w.delivery_location like %(offloading_location)s
				)
			)"""
		)
		values["offloading_location"] = f"%{filters.offloading_location.strip()}%"

	if filters.get("container_number"):
		conditions.append("e.container_number LIKE %(container_number)s")
		values["container_number"] = f"%{filters.container_number.strip()}%"

	if filters.get("container_type"):
		conditions.append("e.container_type = %(container_type)s")
		values["container_type"] = filters.container_type

	if filters.get("customer"):
		conditions.append("IFNULL(e.customer, w.customer) = %(customer)s")
		values["customer"] = filters.customer

	if filters.get("project"):
		conditions.append("w.project = %(project)s")
		values["project"] = filters.project

	if filters.get("route"):
		conditions.append(
			"""exists (
				select 1
				from `tabRoute Details` rd
				where rd.parenttype = 'Project Waybill'
					and rd.parent = e.project_waybill
					and rd.route_master = %(route)s
			)"""
		)
		values["route"] = filters.route

	if filters.get("vehicle"):
		conditions.append("IFNULL(e.vehicle, w.vehicle) = %(vehicle)s")
		values["vehicle"] = filters.vehicle

	if filters.get("driver"):
		conditions.append("IFNULL(e.driver, w.driver) = %(driver)s")
		values["driver"] = filters.driver

	if filters.get("transporter"):
		conditions.append("IFNULL(e.transporter, w.transporter) = %(transporter)s")
		values["transporter"] = filters.transporter

	where_sql = " AND ".join(conditions)
	cancel_reason_sql = "e.cancel_reason" if has_cancel_reason else "null as cancel_reason"
	cancel_detail_sql = "e.cancel_reason_detail" if has_cancel_detail else "null as cancel_reason_detail"

	eirs = frappe.db.sql(
		f"""
		select
			e.name,
			e.docstatus,
			e.gate_pass_type,
			e.container_number,
			e.container_type,
			e.yard,
			e.gate_in_time,
			e.gate_out_time,
			e.days_in_yard,
			e.project_waybill,
			e.destination,
			IFNULL(e.customer, w.customer) as customer,
			w.project,
			w.customer_po as order_number,
			w.cro_number,
			w.loading_location,
			w.delivery_location as offloading_location,
			w.operation_type,
			IFNULL(e.vehicle, w.vehicle) as vehicle,
			IFNULL(e.driver, w.driver) as driver,
			IFNULL(e.driver_name, w.driver_name) as driver_name,
			IFNULL(e.transporter, w.transporter) as transporter,
			w.movement_remarks,
			w.remarks as waybill_remarks,
			e.remarks as eir_remarks,
			w.status as waybill_status,
			{cancel_reason_sql},
			{cancel_detail_sql}
		from `tabEIR` e
		left join `tabProject Waybill` w on w.name = e.project_waybill
		where {where_sql}
		order by IFNULL(e.gate_in_time, e.gate_out_time) desc, e.creation desc
		""",
		values,
		as_dict=True,
	)

	pairs = {}
	for eir in eirs:
		container = cstr(eir.container_number).strip()
		waybill = cstr(eir.project_waybill).strip()
		yard = cstr(eir.yard).strip()
		is_canceled = cint(eir.docstatus) == 2
		if is_canceled:
			key = ("eir", eir.name)
		else:
			key = (container.upper(), waybill.upper() or yard.upper())
		row = pairs.setdefault(
			key,
			{
				"container_number": container,
				"container_type": eir.container_type,
				"project_waybill": waybill or None,
				"order_number": eir.order_number,
				"cro_number": eir.cro_number,
				"loading_location": eir.loading_location,
				"offloading_location": eir.offloading_location,
				"operation_type": eir.operation_type,
				"routes": None,
				"container_seal": None,
				"customer": eir.customer,
				"project": eir.project,
				"vehicle": eir.vehicle,
				"driver": eir.driver,
				"driver_name": eir.driver_name,
				"transporter": eir.transporter,
				"movement_remarks": cstr(eir.movement_remarks).strip() or None,
				"waybill_remarks": eir.waybill_remarks,
				"out_remarks": None,
				"in_remarks": None,
				"out_eir": None,
				"out_yard": None,
				"out_time": None,
				"in_eir": None,
				"in_yard": None,
				"in_time": None,
				"days_in_yard": 0,
				"is_canceled": 1 if is_canceled else 0,
				"cancel_reason": None,
			},
		)
		if eir.operation_type and not row.get("operation_type"):
			row["operation_type"] = eir.operation_type
		if eir.order_number and not row.get("order_number"):
			row["order_number"] = eir.order_number
		if eir.cro_number and not row.get("cro_number"):
			row["cro_number"] = eir.cro_number
		if eir.loading_location and not row.get("loading_location"):
			row["loading_location"] = eir.loading_location
		if eir.offloading_location and not row.get("offloading_location"):
			row["offloading_location"] = eir.offloading_location
		if eir.vehicle and not row.get("vehicle"):
			row["vehicle"] = eir.vehicle
		if eir.driver and not row.get("driver"):
			row["driver"] = eir.driver
		if eir.driver_name and not row.get("driver_name"):
			row["driver_name"] = eir.driver_name
		if eir.transporter and not row.get("transporter"):
			row["transporter"] = eir.transporter
		if eir.movement_remarks and not row.get("movement_remarks"):
			row["movement_remarks"] = cstr(eir.movement_remarks).strip() or None
		if eir.waybill_remarks and not row.get("waybill_remarks"):
			row["waybill_remarks"] = eir.waybill_remarks

		cancel_display = _format_cancel_reason(eir.get("cancel_reason"), eir.get("cancel_reason_detail"))
		if cancel_display and not row.get("cancel_reason"):
			row["cancel_reason"] = cancel_display

		if eir.gate_pass_type == "OUT":
			out_ts = eir.gate_out_time or eir.gate_in_time
			if not row["out_time"] or (out_ts and out_ts >= row["out_time"]):
				row["out_eir"] = eir.name
				row["out_yard"] = eir.yard
				row["out_time"] = out_ts
				if eir.days_in_yard:
					row["days_in_yard"] = eir.days_in_yard
				if eir.container_type:
					row["container_type"] = eir.container_type
				if eir.vehicle:
					row["vehicle"] = eir.vehicle
				if eir.driver:
					row["driver"] = eir.driver
				if eir.driver_name:
					row["driver_name"] = eir.driver_name
				if eir.transporter:
					row["transporter"] = eir.transporter
				row["out_remarks"] = cstr(eir.eir_remarks).strip() or None
				if cancel_display:
					row["cancel_reason"] = cancel_display
		elif eir.gate_pass_type == "IN":
			in_ts = eir.gate_in_time
			if in_ts and (not row["in_time"] or in_ts >= row["in_time"]):
				row["in_eir"] = eir.name
				row["in_yard"] = eir.yard
				row["in_time"] = in_ts
				if eir.container_type:
					row["container_type"] = eir.container_type
				if eir.vehicle and not row.get("vehicle"):
					row["vehicle"] = eir.vehicle
				if eir.driver and not row.get("driver"):
					row["driver"] = eir.driver
				if eir.driver_name and not row.get("driver_name"):
					row["driver_name"] = eir.driver_name
				if eir.transporter and not row.get("transporter"):
					row["transporter"] = eir.transporter
				row["in_remarks"] = cstr(eir.eir_remarks).strip() or None
				if cancel_display:
					row["cancel_reason"] = cancel_display

	_enrich_waybill_details(pairs.values())
	serial_warehouses = _get_serial_warehouses([row["container_number"] for row in pairs.values()])

	data = []
	for row in pairs.values():
		_apply_status(row, serial_warehouses)
		if cint(row.get("is_canceled")):
			row["current_status"] = _("Canceled")
			row["current_yard"] = None
			row["storage_price"] = None
		if filters.get("current_status") and row.get("current_status") != filters.current_status:
			continue
		if not _matches_dwell_filter(row, filters):
			continue
		data.append(row)

	if not cint(filters.get("show_all_legs")):
		active = [r for r in data if not cint(r.get("is_canceled"))]
		canceled = [r for r in data if cint(r.get("is_canceled"))]
		data = _latest_row_per_container(active) + canceled

	_mark_latest_legs(data)
	for row in data:
		if cint(row.get("is_canceled")):
			row["is_latest"] = 0
	_apply_storage_prices(data)

	data.sort(
		key=lambda r: (r.get("in_time") or r.get("out_time") or get_datetime("1900-01-01"),),
		reverse=True,
	)
	return data


def _apply_storage_prices(rows):
	if not rows:
		return
	if not frappe.db.exists("DocType", "Container Stay Tariff"):
		for row in rows:
			row["storage_price"] = 0
		return

	tariffs = frappe.get_all(
		"Container Stay Tariff",
		filters={"docstatus": 1},
		fields=["name", "customer", "project", "container_type", "yard", "valid_from"],
	)
	slabs_by_tariff = {}

	def slabs_for(tariff_name):
		if tariff_name not in slabs_by_tariff:
			slabs_by_tariff[tariff_name] = frappe.get_all(
				"Container Stay Slab",
				filters={"parent": tariff_name, "parenttype": "Container Stay Tariff"},
				fields=["from_day", "to_day", "rate"],
				order_by="from_day asc",
			)
		return slabs_by_tariff[tariff_name]

	for row in rows:
		if cint(row.get("is_canceled")) or row.get("current_status") == STATUS_IN_TRANSIT:
			row["storage_price"] = None
			continue

		days = cint(row.get("dwell_days"))
		if days < 1:
			row["storage_price"] = 0
			continue

		yard = (
			cstr(row.get("current_yard") or "").strip()
			or cstr(row.get("in_yard") or "").strip()
			or cstr(row.get("out_yard") or "").strip()
		)
		on_date = getdate(row.get("in_time")) if row.get("in_time") else getdate()
		tariff_name = pick_stay_tariff_name(
			tariffs,
			row.get("customer"),
			row.get("project"),
			row.get("container_type"),
			yard,
			on_date,
		)
		if not tariff_name:
			row["storage_price"] = 0
			continue

		_, total = calculate_stay_charge(days, slabs_for(tariff_name))
		row["storage_price"] = flt(total)


def _row_activity(row):
	return row.get("in_time") or row.get("out_time") or get_datetime("1900-01-01")


def _latest_row_per_container(rows):
	latest = {}
	for row in rows:
		container = cstr(row.get("container_number")).strip().upper()
		if not container:
			continue
		existing = latest.get(container)
		if not existing or _row_activity(row) >= _row_activity(existing):
			latest[container] = row
	return list(latest.values())


def _mark_latest_legs(rows):
	latest_keys = {}
	for row in rows:
		container = cstr(row.get("container_number")).strip().upper()
		if not container:
			row["is_latest"] = 0
			continue
		existing = latest_keys.get(container)
		if not existing or _row_activity(row) >= _row_activity(existing):
			latest_keys[container] = row

	latest_ids = {id(r) for r in latest_keys.values()}
	for row in rows:
		row["is_latest"] = 1 if id(row) in latest_ids else 0


def _matches_dwell_filter(row, filters):
	days = cint(row.get("dwell_days"))
	bucket = cstr(filters.get("dwell_bucket") or "").strip()

	if bucket == "fresh":
		return 0 <= days <= 2
	if bucket == "watch":
		return 3 <= days <= 6
	if bucket == "critical":
		return days >= 7
	if bucket == "any":
		return days >= 1
	if bucket == "custom":
		min_days = filters.get("min_days")
		max_days = filters.get("max_days")
		if min_days not in (None, "") and days < cint(min_days):
			return False
		if max_days not in (None, "") and days > cint(max_days):
			return False
		return True

	return True


def _enrich_waybill_details(rows):
	waybills = sorted(
		{cstr(r.get("project_waybill")).strip() for r in rows if cstr(r.get("project_waybill")).strip()}
	)
	if not waybills:
		return

	route_map = {}
	location_map = {}
	route_rows = frappe.db.sql(
		"""
		select
			rd.parent,
			rd.loading,
			rd.off_loading,
			IFNULL(tr.route_name, rd.route_master) as route_label
		from `tabRoute Details` rd
		left join `tabTransport Route` tr on tr.name = rd.route_master
		where rd.parenttype = 'Project Waybill'
			and rd.parent in %(waybills)s
		order by rd.parent, rd.idx
		""",
		{"waybills": waybills},
		as_dict=True,
	)
	for rr in route_rows:
		parent = cstr(rr.parent).strip()
		if not parent:
			continue
		loc = location_map.setdefault(parent, {"loadings": [], "offloadings": []})
		loading = cstr(rr.loading).strip()
		off_loading = cstr(rr.off_loading).strip()
		if loading:
			loc["loadings"].append(loading)
		if off_loading:
			loc["offloadings"].append(off_loading)
		route = cstr(rr.route_label).strip()
		if route:
			route_map.setdefault(parent, []).append(route)

	seal_map = {}
	seal_rows = frappe.db.sql(
		"""
		select parent, container_number, container_seal
		from `tabWaybill Container`
		where parenttype = 'Project Waybill'
			and parent in %(waybills)s
			and ifnull(container_seal, '') != ''
		""",
		{"waybills": waybills},
		as_dict=True,
	)
	for sr in seal_rows:
		parent = cstr(sr.parent).strip()
		container = cstr(sr.container_number).strip().upper()
		seal = cstr(sr.container_seal).strip()
		if parent and container and seal:
			seal_map[(parent, container)] = seal

	for row in rows:
		waybill = cstr(row.get("project_waybill")).strip()
		if not waybill:
			continue
		routes = route_map.get(waybill) or []
		row["routes"] = " → ".join(routes) if routes else None
		loc = location_map.get(waybill) or {}
		loadings = loc.get("loadings") or []
		offloadings = loc.get("offloadings") or []
		if loadings:
			row["loading_location"] = loadings[0]
		if offloadings:
			row["offloading_location"] = offloadings[-1]
		container = cstr(row.get("container_number")).strip().upper()
		row["container_seal"] = seal_map.get((waybill, container))


def _get_serial_warehouses(container_numbers):
	names = sorted({cstr(n).strip() for n in container_numbers if cstr(n).strip()})
	if not names:
		return {}
	rows = frappe.get_all(
		"Serial No",
		filters={"name": ["in", names]},
		fields=["name", "warehouse"],
	)
	return {cstr(r.name).strip().upper(): r.warehouse for r in rows}


def _apply_status(row, serial_warehouses):
	has_out = bool(row.get("out_eir"))
	has_in = bool(row.get("in_eir"))
	container = cstr(row.get("container_number")).strip()
	serial_wh = serial_warehouses.get(container.upper())
	out_time = row.get("out_time")
	in_time = row.get("in_time")

	if serial_wh:
		row["current_status"] = STATUS_IN_YARD
		row["current_yard"] = serial_wh
	else:
		row["current_status"] = STATUS_IN_TRANSIT
		row["current_yard"] = None

	if has_in and (not has_out or not out_time or not in_time or in_time >= out_time):
		if has_out:
			row["movement_path"] = f"{row.get('out_yard') or '—'} → {row.get('in_yard') or 'Yard'}"
		else:
			row["movement_path"] = f"→ {row.get('in_yard') or 'Yard'}"
	elif has_out:
		row["movement_path"] = f"{row.get('out_yard') or 'Yard'} → Transit"
	else:
		row["movement_path"] = "—"

	if row["current_status"] == STATUS_IN_TRANSIT:
		row["dwell_days"] = 0
	elif out_time and in_time and out_time >= in_time:
		row["dwell_days"] = row.get("days_in_yard") or date_diff(getdate(out_time), getdate(in_time))
	elif in_time and not out_time:
		row["dwell_days"] = date_diff(getdate(), getdate(in_time))
	elif out_time and not in_time:
		row["dwell_days"] = row.get("days_in_yard") or 0
	else:
		row["dwell_days"] = 0


def _unique_container_status_counts(data, status_field="current_status"):
	counts = {status: 0 for status in STATUS_ORDER}
	seen = set()
	for row in data:
		container = cstr(row.get("container_number")).strip().upper()
		if not container or container in seen:
			continue
		seen.add(container)
		status = row.get(status_field)
		if status in counts:
			counts[status] += 1
	return counts


def get_chart_data(data):
	counts = _unique_container_status_counts(data, "current_status")

	labels = [s for s in STATUS_ORDER if counts[s]]
	values = [counts[s] for s in labels]
	colors = [STATUS_CHART_COLORS[s] for s in labels]

	if not labels:
		return None

	return {
		"data": {
			"labels": labels,
			"datasets": [{"name": _("Containers"), "values": values}],
		},
		"type": "donut",
		"colors": colors,
		"height": 280,
	}


def get_report_summary(data):
	counts = _unique_container_status_counts(data, "current_status")

	unique_containers = len(
		{
			cstr(r.get("container_number")).strip().upper()
			for r in data
			if cstr(r.get("container_number")).strip()
		}
	)
	return [
		{
			"value": unique_containers,
			"indicator": "Blue",
			"label": _("Containers"),
			"datatype": "Int",
		},
		{
			"value": len(data),
			"indicator": "Grey",
			"label": _("Movement Rows"),
			"datatype": "Int",
		},
		{
			"value": counts[STATUS_IN_YARD],
			"indicator": "Green",
			"label": _("Currently In Yard"),
			"datatype": "Int",
		},
		{
			"value": counts[STATUS_IN_TRANSIT],
			"indicator": "Orange",
			"label": _("Currently In Transit"),
			"datatype": "Int",
		},
	]


@frappe.whitelist()
@frappe.read_only()
def location_filter_query(txt=None, kind="loading", **kwargs):
	kind = cstr(kind).strip().lower()
	if kind == "offloading":
		detail_field = "off_loading"
		master_field = "off_loading"
		waybill_field = "delivery_location"
	else:
		detail_field = "loading"
		master_field = "loading"
		waybill_field = "loading_location"

	term = f"%{cstr(txt).strip()}%"
	rows = frappe.db.sql(
		f"""
		select value from (
			select distinct nullif(trim(`{detail_field}`), '') as value
			from `tabRoute Details`
			where parenttype = 'Project Waybill'
			union
			select distinct nullif(trim(`{master_field}`), '') as value
			from `tabTransport Route`
			union
			select distinct nullif(trim(`{waybill_field}`), '') as value
			from `tabProject Waybill`
		) locations
		where value is not null
			and value like %(term)s
		order by value
		limit 50
		""",
		{"term": term},
	)
	return [r[0] for r in rows]


@frappe.whitelist()
@frappe.read_only()
def project_route_query(doctype=None, txt=None, searchfield=None, start=0, page_len=20, filters=None):
	filters = frappe._dict(filters or {})
	project = cstr(filters.get("project")).strip()
	term = f"%{cstr(txt).strip()}%"
	start = cint(start)
	page_len = cint(page_len) or 20

	if not project:
		return frappe.db.sql(
			"""
			select name, route_name
			from `tabTransport Route`
			where name like %(term)s or ifnull(route_name, '') like %(term)s
			order by route_name
			limit %(start)s, %(page_len)s
			""",
			{"term": term, "start": start, "page_len": page_len},
		)

	return frappe.db.sql(
		"""
		select tr.name, tr.route_name
		from `tabFleet Route` fr
		inner join `tabTransport Route` tr on tr.name = fr.transport_route
		where fr.parent = %(project)s
			and fr.parenttype = 'Project'
			and ifnull(fr.transport_route, '') != ''
			and (tr.name like %(term)s or ifnull(tr.route_name, '') like %(term)s)
		order by tr.route_name
		limit %(start)s, %(page_len)s
		""",
		{"project": project, "term": term, "start": start, "page_len": page_len},
	)


@frappe.whitelist()
def export_with_columns():
	import inspect

	from frappe.desk.query_report import build_xlsx_data, format_fields, run
	from frappe.desk.reportview import clean_params, parse_json
	from frappe.desk.utils import get_csv_bytes, pop_csv_params, provide_binary_file
	from frappe.utils.xlsxutils import handle_html

	form_params = frappe._dict(frappe.local.form_dict)
	csv_params = pop_csv_params(form_params)
	clean_params(form_params)
	parse_json(form_params)

	report_name = form_params.report_name or "Container Movement"
	frappe.permissions.can_export(
		frappe.get_cached_value("Report", report_name, "ref_doctype"),
		raise_exception=True,
	)

	selected = form_params.selected_columns
	if isinstance(selected, str):
		selected = frappe.parse_json(selected)
	selected = [cstr(c) for c in (selected or []) if c]
	if not selected:
		frappe.throw(_("Please select at least one column."))

	visible_idx = form_params.visible_idx
	if isinstance(visible_idx, str):
		visible_idx = frappe.parse_json(visible_idx)

	filters = form_params.filters
	if isinstance(filters, str):
		filters = frappe.parse_json(filters)
	filters = frappe._dict(filters or {})
	filters.row_limit = 0

	data = frappe._dict(run(report_name, filters, custom_columns=[], are_default_filters=False))
	data.filters = form_params.applied_filters

	if not data.columns:
		frappe.respond_as_web_page(
			_("No data to export"),
			_("You can try changing the filters of your report."),
		)
		return

	by_field = {col.get("fieldname"): col for col in data.columns}
	data.columns = [by_field[field] for field in selected if field in by_field]
	if not data.columns:
		frappe.throw(_("None of the selected columns are available in this report."))

	format_fields(data)
	result_len = len(data.get("result") or [])
	export_idx = list(range(result_len)) if result_len else (visible_idx or [])
	xlsx_kwargs = {
		"include_indentation": False,
		"include_filters": False,
		"include_hidden_columns": True,
	}
	supported = set(inspect.signature(build_xlsx_data).parameters)
	xlsx_kwargs = {key: value for key, value in xlsx_kwargs.items() if key in supported}
	xlsx_data, column_widths = build_xlsx_data(data, export_idx, **xlsx_kwargs)

	period_label = _export_period_label(filters)
	file_title = _(report_name)
	file_format_type = form_params.file_format_type or "Excel"

	if file_format_type == "CSV":
		title_row = [f"{period_label} - {file_title}" if period_label else file_title]
		csv_rows = [title_row, []] + [
			[handle_html(frappe.as_unicode(v)) if isinstance(v, str) else v for v in row] for row in xlsx_data
		]
		if cint(form_params.include_filters) and data.filters:
			filter_rows = [[cstr(k), cstr(v)] for k, v in data.filters.items() if v]
			csv_rows = (
				[title_row, []]
				+ filter_rows
				+ [[]]
				+ [
					[handle_html(frappe.as_unicode(v)) if isinstance(v, str) else v for v in row]
					for row in xlsx_data
				]
			)
		content = get_csv_bytes(csv_rows, csv_params)
		provide_binary_file(file_title, "csv", content)
	else:
		content = _make_manager_xlsx(
			xlsx_data,
			column_widths=column_widths,
			report_title=file_title,
			period_label=period_label,
			applied_filters=data.filters if cint(form_params.include_filters) else None,
		).getvalue()
		provide_binary_file(file_title, "xlsx", content)


def _export_period_label(filters):
	filters = frappe._dict(filters or {})
	from_date = filters.get("from_date")
	to_date = filters.get("to_date")
	if from_date and to_date:
		return f"{formatdate(getdate(from_date))} - {formatdate(getdate(to_date))}"
	if from_date:
		return _("From {0}").format(formatdate(getdate(from_date)))
	if to_date:
		return _("Until {0}").format(formatdate(getdate(to_date)))
	return ""


def _excel_date_format():
	date_format = frappe.get_system_settings("date_format") or "yyyy-mm-dd"
	time_format = frappe.get_system_settings("time_format") or "HH:mm:ss"
	return date_format.replace("mm", "MM"), time_format


def _make_manager_xlsx(
	xlsx_data,
	column_widths=None,
	report_title=None,
	period_label=None,
	applied_filters=None,
):
	import datetime

	from frappe.utils.xlsxutils import ILLEGAL_CHARACTERS_RE, handle_html
	from openpyxl import Workbook
	from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
	from openpyxl.utils import get_column_letter
	from openpyxl.workbook.child import INVALID_TITLE_REGEX

	column_widths = column_widths or []
	wb = Workbook()
	ws = wb.active
	sheet_title = INVALID_TITLE_REGEX.sub(" ", report_title or "Container Movement")[:31]
	ws.title = sheet_title or "Report"

	header_fill = PatternFill("solid", fgColor="0F766E")
	header_font = Font(name="Calibri", bold=True, color="FFFFFF", size=11)
	title_font = Font(name="Calibri", bold=True, color="0F172A", size=16)
	period_font = Font(name="Calibri", bold=True, color="0F766E", size=12)
	meta_font = Font(name="Calibri", color="64748B", size=10)
	body_font = Font(name="Calibri", size=10)
	zebra_fill = PatternFill("solid", fgColor="F8FAFC")
	thin = Side(style="thin", color="CBD5E1")
	border = Border(left=thin, right=thin, top=thin, bottom=thin)
	center = Alignment(horizontal="center", vertical="center", wrap_text=True)
	left = Alignment(horizontal="left", vertical="center", wrap_text=True)

	col_count = max((len(row) for row in xlsx_data), default=1)
	date_format, time_format = _excel_date_format()

	row_num = 1
	title_text = report_title or _("Container Movement")
	if period_label:
		title_text = f"{period_label} - {title_text}"

	ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=col_count)
	title_cell = ws.cell(row=row_num, column=1, value=title_text)
	title_cell.font = title_font
	title_cell.alignment = Alignment(horizontal="left", vertical="center")
	ws.row_dimensions[row_num].height = 28
	row_num += 1

	if period_label:
		ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=col_count)
		period_cell = ws.cell(row=row_num, column=1, value=_("Period: {0}").format(period_label))
		period_cell.font = period_font
		period_cell.alignment = left
		ws.row_dimensions[row_num].height = 20
		row_num += 1

	ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=col_count)
	generated = _("Generated on {0}").format(format_datetime(now_datetime()))
	meta_cell = ws.cell(row=row_num, column=1, value=generated)
	meta_cell.font = meta_font
	row_num += 1

	if applied_filters:
		for filter_name, filter_value in applied_filters.items():
			if not filter_value:
				continue
			value = (
				", ".join([cstr(x) for x in filter_value])
				if isinstance(filter_value, list)
				else cstr(filter_value)
			)
			ws.cell(row=row_num, column=1, value=cstr(filter_name)).font = Font(
				name="Calibri", bold=True, size=10, color="334155"
			)
			ws.cell(row=row_num, column=2, value=value).font = meta_font
			row_num += 1

	row_num += 1
	header_row_idx = row_num

	if not xlsx_data:
		xlsx_file = BytesIO()
		wb.save(xlsx_file)
		return xlsx_file

	headers = xlsx_data[0]
	data_rows = xlsx_data[1:]

	for col_idx, header in enumerate(headers, start=1):
		cell = ws.cell(row=header_row_idx, column=col_idx, value=cstr(header))
		cell.fill = header_fill
		cell.font = header_font
		cell.alignment = center
		cell.border = border
	ws.row_dimensions[header_row_idx].height = 22
	ws.freeze_panes = f"A{header_row_idx + 1}"
	ws.auto_filter.ref = (
		f"A{header_row_idx}:{get_column_letter(col_count)}{header_row_idx + max(len(data_rows), 1)}"
	)

	for i, row in enumerate(data_rows):
		excel_row = header_row_idx + 1 + i
		use_zebra = i % 2 == 1
		for col_idx in range(1, col_count + 1):
			raw = row[col_idx - 1] if col_idx - 1 < len(row) else None
			value = raw
			if isinstance(value, str):
				value = handle_html(value)
				if next(ILLEGAL_CHARACTERS_RE.finditer(value), None):
					value = ILLEGAL_CHARACTERS_RE.sub("", value)

			cell = ws.cell(row=excel_row, column=col_idx, value=value)
			cell.font = body_font
			cell.alignment = left
			cell.border = border
			if use_zebra:
				cell.fill = zebra_fill

			if isinstance(value, datetime.datetime):
				cell.number_format = f"{date_format} {time_format}"
			elif isinstance(value, datetime.date):
				cell.number_format = date_format

	for i in range(col_count):
		width = column_widths[i] if i < len(column_widths) and column_widths[i] else 14
		ws.column_dimensions[get_column_letter(i + 1)].width = max(float(width), 12)

	ws.print_title_rows = f"{header_row_idx}:{header_row_idx}"
	ws.page_setup.orientation = "landscape"
	ws.page_setup.fitToPage = True
	ws.page_setup.fitToWidth = 1
	ws.page_setup.fitToHeight = 0

	xlsx_file = BytesIO()
	wb.save(xlsx_file)
	return xlsx_file
