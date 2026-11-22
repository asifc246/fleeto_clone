import json

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate

from fleeto.api.project_waybill import (
	get_project_custom_assigned_truck_vehicles,
	is_monthly_chargeable_waybill,
)


def _project_transport_system(project: str) -> str:
	if not frappe.get_meta("Project").has_field("custom_transportation_system"):
		return ""
	return (frappe.db.get_value("Project", project, "custom_transportation_system") or "").strip()


def _parse_vehicle_list(vehicles) -> list[str]:
	if vehicles is None or vehicles == "":
		return []
	if isinstance(vehicles, str):
		vehicles = vehicles.strip()
		if not vehicles:
			return []
		try:
			vehicles = json.loads(vehicles)
		except Exception:
			vehicles = [v.strip() for v in vehicles.split(",") if v.strip()]
	out: list[str] = []
	seen: set[str] = set()
	for value in vehicles or []:
		value = (value or "").strip()
		if value and value not in seen:
			seen.add(value)
			out.append(value)
	return out


CONTAINER_TYPES = frozenset({"20DC", "40DC", "20HC", "40HC"})


def _norm_container_type(value: str) -> str:
	return "".join(ch for ch in (value or "").strip().upper() if ch.isalnum())


def _missing_container_rate_reason(container_type: str, priced_types: list[str] | None = None) -> str:
	container_type = _norm_container_type(container_type) or (container_type or "").strip() or "-"
	priced = [t for t in (priced_types or []) if t]
	if priced:
		return _("Container type {0} has no contract rate (priced: {1})").format(
			container_type, ", ".join(priced)
		)
	return _("Container type {0} has no contract rate").format(container_type)


def _normalize_container_default_rates(raw) -> dict:
	out = {ctype: 0.0 for ctype in sorted(CONTAINER_TYPES)}
	if raw is None or raw == "":
		return out
	if isinstance(raw, (int, float, str)) and not isinstance(raw, bool):
		shared = flt(raw)
		for ctype in out:
			out[ctype] = shared
		return out
	if not isinstance(raw, dict):
		return out
	for ctype in out:
		out[ctype] = flt(raw.get(ctype))
	return out


def _loads_chargeable_payload(raw) -> dict:
	empty = {
		"sets": [],
		"container_rates": [],
		"container_sets": [],
		"container_item": "",
		"container_default_rates": _normalize_container_default_rates(None),
	}
	if raw is None or raw == "":
		return empty
	if isinstance(raw, str):
		raw = raw.strip()
		if not raw:
			return empty
		try:
			raw = json.loads(raw)
		except Exception:
			return empty
	if isinstance(raw, list):
		return {
			"sets": raw,
			"container_rates": [],
			"container_sets": [],
			"container_item": "",
			"container_default_rates": _normalize_container_default_rates(None),
		}
	if not isinstance(raw, dict):
		return empty
	sets = raw.get("sets") or []
	rates = raw.get("container_rates") or []
	container_sets = raw.get("container_sets") or []
	defaults = raw.get("container_default_rates")
	if defaults is None and raw.get("container_default_rate") is not None:
		defaults = raw.get("container_default_rate")
	return {
		"sets": sets if isinstance(sets, list) else [],
		"container_rates": rates if isinstance(rates, list) else [],
		"container_sets": container_sets if isinstance(container_sets, list) else [],
		"container_item": (raw.get("container_item") or "").strip(),
		"container_default_rates": _normalize_container_default_rates(defaults),
	}


def _loads_monthly_sets_payload(raw) -> list:
	return _loads_chargeable_payload(raw)["sets"]


def _parse_monthly_sets(raw, *, complete_only: bool = False) -> list[dict]:
	sets = []
	for entry in _loads_monthly_sets_payload(raw):
		if not isinstance(entry, dict):
			continue
		item = (entry.get("item") or "").strip()
		vehicles = _parse_vehicle_list(entry.get("vehicles"))
		total_amount = flt(entry.get("total_amount"))
		vehicle_qty = cint(entry.get("vehicle_qty"))
		if vehicle_qty <= 0:
			vehicle_qty = len(vehicles)
		name = (entry.get("name") or "").strip()
		if complete_only and (not item or not vehicles or total_amount <= 0):
			continue
		sets.append(
			{
				"name": name,
				"item": item,
				"total_amount": total_amount,
				"vehicle_qty": vehicle_qty,
				"vehicles": vehicles,
			}
		)
	return sets


def _parse_container_rate_rows(raw, *, complete_only: bool = False) -> list[dict]:
	payload = _loads_chargeable_payload(raw)
	rows: list[dict] = []
	seen: set[tuple[str, str]] = set()

	def add_row(route: str, container_type: str, rate: float):
		route = (route or "").strip()
		container_type = (container_type or "").strip()
		rate = flt(rate)
		if not route:
			return
		if complete_only and (not container_type or rate <= 0):
			return
		key = (route, container_type)
		if container_type and key in seen:
			return
		if container_type:
			seen.add(key)
		rows.append(
			{
				"route": route,
				"container_type": container_type,
				"rate": rate,
			}
		)

	for entry in payload.get("container_rates") or []:
		if not isinstance(entry, dict):
			continue
		add_row(
			entry.get("route") or entry.get("transport_route"),
			entry.get("container_type"),
			entry.get("rate") or entry.get("price"),
		)

	if not rows:
		for entry in payload.get("container_sets") or []:
			if not isinstance(entry, dict):
				continue
			container_type = (entry.get("container_type") or "").strip()
			rate = flt(entry.get("rate") or entry.get("price"))
			for route in _parse_vehicle_list(entry.get("routes")):
				add_row(route, container_type, rate)

	return rows


def _container_contract_item(raw) -> str:
	payload = _loads_chargeable_payload(raw)
	item = (payload.get("container_item") or "").strip()
	if item:
		return item
	for entry in payload.get("container_rates") or []:
		if isinstance(entry, dict):
			legacy_item = (entry.get("item") or "").strip()
			if legacy_item:
				return legacy_item
	return ""


def flatten_container_rate_rows(rates: list[dict], item: str) -> list[dict]:
	item = (item or "").strip()
	rows = []
	for entry in rates or []:
		route = (entry.get("route") or "").strip()
		container_type = (entry.get("container_type") or "").strip()
		rate = flt(entry.get("rate"))
		if not route or not container_type or rate <= 0 or not item:
			continue
		rows.append(
			{
				"transport_route": route,
				"container_type": container_type,
				"item": item,
				"rate": rate,
			}
		)
	return rows


def sync_container_chargeable_items_from_rates(project_doc) -> list[dict]:
	raw = project_doc.get("custom_monthly_chargeable_sets")
	item = _container_contract_item(raw)
	rates = _parse_container_rate_rows(raw, complete_only=True)
	rows = flatten_container_rate_rows(rates, item)
	project_doc.set("custom_monthly_chargeable_items", [])
	for row in rows:
		project_doc.append("custom_monthly_chargeable_items", row)
	return rows


def _norm_route_key(value: str) -> str:
	return " ".join(((value or "").strip()).upper().split())


def _booking_route_names(so_doc) -> list[str]:
	out = []
	seen = set()
	for row in so_doc.get("custom_route_details") or []:
		name = (row.get("project_route") or row.get("route_master") or "").strip()
		key = _norm_route_key(name)
		if not name or key in seen:
			continue
		seen.add(key)
		out.append(name)
	return out


def _match_container_rate(
	project_doc,
	route: str,
	container_type: str,
	*,
	allowed_routes: list[str] | None = None,
) -> dict | None:
	route = (route or "").strip()
	container_type = _norm_container_type(container_type)
	if not container_type:
		return None
	raw = project_doc.get("custom_monthly_chargeable_sets")
	item = _container_contract_item(raw)
	rates = _parse_container_rate_rows(raw, complete_only=True)

	allowed_keys = None
	if allowed_routes is not None:
		allowed_keys = {_norm_route_key(r) for r in allowed_routes if (r or "").strip()}
	preferred_key = _norm_route_key(route)

	def collect(restrict_keys):
		found = []
		for entry in rates:
			entry_route = (entry.get("route") or "").strip()
			entry_type = _norm_container_type(entry.get("container_type"))
			if entry_type != container_type:
				continue
			entry_key = _norm_route_key(entry_route)
			if preferred_key and entry_key == preferred_key:
				found.insert(0, entry)
				continue
			if restrict_keys is not None and entry_key not in restrict_keys:
				continue
			found.append(entry)
		return found

	candidates = collect(allowed_keys)
	if not candidates and allowed_keys is not None:
		candidates = collect(None)

	if not candidates:
		for row in project_doc.get("custom_monthly_chargeable_items") or []:
			row_route = (row.get("transport_route") or "").strip()
			row_type = _norm_container_type(row.get("container_type"))
			if row_type != container_type:
				continue
			row_key = _norm_route_key(row_route)
			if preferred_key and row_key != preferred_key:
				if allowed_keys is not None and row_key not in allowed_keys:
					continue
			elif allowed_keys is not None and row_key not in allowed_keys:
				continue
			row_item = (row.get("item") or "").strip() or item
			if not row_item:
				continue
			return {
				"route": row_route or route,
				"container_type": container_type,
				"item": row_item,
				"rate": flt(row.get("rate")),
				"rate_type": row_type,
			}
		return None

	chosen = candidates[0]
	chosen_item = item
	if not chosen_item:
		for row in project_doc.get("custom_monthly_chargeable_items") or []:
			if (row.get("item") or "").strip():
				chosen_item = (row.get("item") or "").strip()
				break
	if not chosen_item:
		return None

	chosen_type = _norm_container_type(chosen.get("container_type")) or container_type
	return {
		"route": (chosen.get("route") or route).strip(),
		"container_type": container_type,
		"item": chosen_item,
		"rate": flt(chosen.get("rate")),
		"rate_type": chosen_type,
	}


def _project_route_names(project_doc) -> set[str]:
	return {
		(row.get("transport_route") or "").strip()
		for row in (project_doc.get("custom_fleeto_project_routes") or [])
		if (row.get("transport_route") or "").strip()
	}


def _booking_route_row(so_doc, route: str) -> dict | None:
	route = (route or "").strip()
	for row in so_doc.get("custom_route_details") or []:
		name = (row.get("project_route") or row.get("route_master") or "").strip()
		if name == route:
			return row
	return None


def _booking_container_row(so_doc, container_number: str) -> dict | None:
	wanted = (container_number or "").strip().upper()
	for row in so_doc.get("custom_containers") or []:
		number = (row.get("container_number") or row.get("container_no") or "").strip()
		if number.upper() == wanted:
			return row
	return None


def _has_open_container_chargeable(
	project: str,
	booking_number: str,
	container_number: str,
	route: str | None = None,
) -> str | None:
	params = {
		"project": project,
		"booking": booking_number,
		"container": (container_number or "").strip().upper(),
	}
	route_clause = ""
	route = (route or "").strip()
	if route:
		route_clause = """
			AND EXISTS (
				SELECT 1 FROM `tabRoute Details` rd
				WHERE rd.parent = pwb.name
					AND rd.parenttype = 'Project Waybill'
					AND IFNULL(rd.route_master, '') = %(route)s
			)
		"""
		params["route"] = route
	rows = frappe.db.sql(
		f"""
		SELECT pwb.name
		FROM `tabProject Waybill` pwb
		INNER JOIN `tabWaybill Container` wc
			ON wc.parent = pwb.name AND wc.parenttype = 'Project Waybill'
		WHERE pwb.project = %(project)s
			AND pwb.booking_number = %(booking)s
			AND pwb.docstatus < 2
			AND pwb.waybill_type = 'Chargeable'
			AND IFNULL(pwb.status, '') NOT IN ('Canceled', 'Cancel', 'Delivered', 'Completed', 'Closed')
			AND UPPER(IFNULL(wc.container_number, '')) = %(container)s
			{route_clause}
		ORDER BY pwb.creation DESC
		LIMIT 1
		""",
		params,
	)
	return rows[0][0] if rows else None


def _booking_route_snapshot(so_doc, project_doc, route: str) -> dict:
	route = (route or "").strip()
	route_snap = _fleet_route_snapshot(project_doc, route)
	booking_route = _booking_route_row(so_doc, route)
	if not booking_route:
		route_snap["route_master"] = route
		return route_snap
	return {
		"route_master": route,
		"route_name": booking_route.get("route_name") or route_snap.get("route_name") or "",
		"loading": booking_route.get("loading") or route_snap.get("loading") or "",
		"off_loading": booking_route.get("off_loading") or route_snap.get("off_loading") or "",
		"route_type": booking_route.get("route_type") or route_snap.get("route_type") or "",
		"required_time": flt(booking_route.get("required_time") or route_snap.get("required_time")),
		"km": flt(booking_route.get("km") or route_snap.get("km")),
		"fuel_average": flt(booking_route.get("fuel_average") or route_snap.get("fuel_average")),
		"diesel_liters": flt(booking_route.get("diesel_liters") or route_snap.get("diesel_liters")),
		"diesel_price": flt(booking_route.get("diesel_price") or route_snap.get("diesel_price")),
		"diesel_amount": flt(booking_route.get("diesel_amount") or route_snap.get("diesel_amount")),
		"trip_amount": flt(booking_route.get("trip_amount") or route_snap.get("trip_amount")),
		"shipment_number": booking_route.get("shipment_number") or "",
		"activity": booking_route.get("activity") or "",
		"revenue": flt(route_snap.get("revenue")),
		"lolo": flt(route_snap.get("lolo")),
	}


def _fleet_route_snapshot(project_doc, route: str) -> dict:
	route = (route or "").strip()
	for row in project_doc.get("custom_fleeto_project_routes") or []:
		if (row.get("transport_route") or "").strip() == route:
			return {
				"route_master": route,
				"route_name": row.get("route_name") or "",
				"loading": row.get("loading") or "",
				"off_loading": row.get("off_loading") or "",
				"route_type": row.get("route_type") or "",
				"required_time": flt(row.get("required_time")),
				"km": flt(row.get("km")),
				"fuel_average": flt(row.get("fuel_average")),
				"diesel_liters": flt(row.get("diesel_liters")),
				"diesel_price": flt(row.get("diesel_price")),
				"diesel_amount": flt(row.get("diesel_amount")),
				"trip_amount": flt(row.get("trip_amount")),
				"revenue": flt(row.get("revenue")),
				"lolo": flt(row.get("lolo")),
			}
	return {"route_master": route}


def _assert_monthly_set_ready(entry: dict) -> None:
	item = (entry.get("item") or "").strip()
	vehicles = entry.get("vehicles") or []
	total_amount = flt(entry.get("total_amount"))
	vehicle_qty = cint(entry.get("vehicle_qty")) or len(vehicles)
	label = (entry.get("name") or item or _("Set")).strip()
	if not item or not vehicles or total_amount <= 0:
		return
	if vehicle_qty and len(vehicles) > vehicle_qty:
		frappe.throw(
			_("Set {0}: selected {1} vehicles but limit is {2}.").format(
				label,
				len(vehicles),
				vehicle_qty,
			)
		)
	if vehicle_qty and len(vehicles) != vehicle_qty:
		frappe.throw(
			_("Set {0}: select exactly {1} vehicle(s) (currently {2}).").format(
				label,
				vehicle_qty,
				len(vehicles),
			)
		)


def flatten_monthly_sets_to_rows(sets: list[dict]) -> list[dict]:
	rows = []
	for entry in sets or []:
		vehicles = entry.get("vehicles") or []
		if not vehicles:
			continue
		divisor = cint(entry.get("vehicle_qty")) or len(vehicles)
		rate = flt(entry.get("total_amount")) / divisor
		item = (entry.get("item") or "").strip()
		for vehicle in vehicles:
			vehicle = (vehicle or "").strip()
			if not vehicle or not item:
				continue
			rows.append({"vehicle": vehicle, "item": item, "rate": rate})
	return rows


def _template_rows(project_doc) -> list[dict]:
	sets = []
	if hasattr(project_doc, "get"):
		sets = _parse_monthly_sets(project_doc.get("custom_monthly_chargeable_sets"), complete_only=True)
	if sets:
		return flatten_monthly_sets_to_rows(sets)

	rows = []
	for row in project_doc.get("custom_monthly_chargeable_items") or []:
		vehicle = (row.get("vehicle") or "").strip()
		item = (row.get("item") or "").strip()
		if not vehicle or not item:
			continue
		rows.append(
			{
				"vehicle": vehicle,
				"item": item,
				"rate": flt(row.get("rate")),
			}
		)
	return rows


def sync_monthly_chargeable_items_from_sets(project_doc) -> list[dict]:
	sets = _parse_monthly_sets(project_doc.get("custom_monthly_chargeable_sets"), complete_only=True)
	rows = flatten_monthly_sets_to_rows(sets)
	project_doc.set("custom_monthly_chargeable_items", [])
	for row in rows:
		project_doc.append("custom_monthly_chargeable_items", row)
	return rows


def _template_items_for_vehicle(project_doc, vehicle: str) -> list[dict]:
	vehicle = (vehicle or "").strip()
	return [
		{"item": row["item"], "rate": row["rate"]}
		for row in _template_rows(project_doc)
		if row["vehicle"] == vehicle
	]


def _vehicles_with_template_rates(project_doc) -> list[str]:
	seen: set[str] = set()
	out: list[str] = []
	for row in _template_rows(project_doc):
		if row["vehicle"] not in seen:
			seen.add(row["vehicle"])
			out.append(row["vehicle"])
	return out


def _driver_for_project_vehicle(project: str, vehicle: str) -> str:
	assignment = frappe.db.get_value(
		"Assigned Truck",
		{
			"parent": project,
			"parenttype": "Project",
			"parentfield": "custom_assigned_trucks",
			"vehicle": vehicle,
		},
		"truck_driver_assign",
	)
	assignment = (assignment or "").strip()
	if not assignment:
		return ""

	driver = (frappe.db.get_value("Fleet Truck Driver Assign", assignment, "driver") or "").strip()
	if driver:
		return driver

	drivers = frappe.get_all(
		"Fleet Truck Driver Assignment Item",
		filters={"parent": assignment, "parenttype": "Fleet Truck Driver Assign"},
		pluck="driver",
		order_by="idx asc",
		limit_page_length=1,
	)
	return (drivers[0] or "").strip() if drivers else ""


def _has_open_monthly_chargeable(project: str, vehicle: str) -> str | None:
	rows = frappe.db.sql(
		"""
		SELECT pwb.name
		FROM `tabProject Waybill` pwb
		INNER JOIN `tabProject` p ON p.name = pwb.project
		WHERE pwb.project = %(project)s
			AND pwb.vehicle = %(vehicle)s
			AND pwb.docstatus < 2
			AND pwb.waybill_type = 'Chargeable'
			AND IFNULL(p.custom_transportation_system, '') = 'Monthly Basic'
			AND IFNULL(pwb.status, '') NOT IN ('Closed', 'Canceled', 'Cancel', 'Delivered', 'Completed')
		ORDER BY pwb.creation DESC
		LIMIT 1
		""",
		{"project": project, "vehicle": vehicle},
	)
	return rows[0][0] if rows else None


@frappe.whitelist()
def get_monthly_chargeable_create_context(project: str | None = None):
	project = (project or "").strip()
	if not project:
		frappe.throw(_("Project is required."))
	if not frappe.db.exists("Project", project):
		frappe.throw(_("Project {0} was not found.").format(project))

	transport = _project_transport_system(project)
	project_doc = frappe.get_doc("Project", project)
	assigned = get_project_custom_assigned_truck_vehicles(project)
	priced = _vehicles_with_template_rates(project_doc)
	vehicles = [v for v in priced if v in set(assigned)]
	return {
		"project": project,
		"transportation_system": transport,
		"vehicles": vehicles,
		"assigned_vehicles": assigned,
		"template_row_count": len(_template_rows(project_doc)),
		"customer": project_doc.customer,
		"company": project_doc.company,
	}


def _vehicles_priced_for_item(project_doc, item: str) -> set[str]:
	item = (item or "").strip()
	priced: set[str] = set()
	for row in _template_rows(project_doc):
		if not item or row["item"] == item:
			priced.add(row["vehicle"])
	return priced


def _resolve_set_price_vehicles(
	project: str,
	project_doc,
	*,
	scope: str,
	vehicles,
	item: str,
) -> list[str]:
	assigned = get_project_custom_assigned_truck_vehicles(project)
	scope = (scope or "all").strip().lower()
	if scope in ("all", "all_assigned"):
		return list(assigned)
	if scope in ("unpriced", "missing"):
		priced = _vehicles_priced_for_item(project_doc, item)
		return [v for v in assigned if v not in priced]
	selected = _parse_vehicle_list(vehicles)
	if not selected:
		frappe.throw(_("Select at least one vehicle."))
	assigned_set = set(assigned)
	invalid = [v for v in selected if v not in assigned_set]
	if invalid:
		frappe.throw(
			_("Vehicle(s) not on Assigned Trucks: {0}").format(", ".join(invalid)),
			title=_("Vehicle Not Assigned"),
		)
	return selected


@frappe.whitelist()
def apply_monthly_set_price(
	project: str | None = None,
	vehicles=None,
	item: str | None = None,
	total_amount: float | str | None = None,
	replace_existing: int | str | None = 1,
	scope: str | None = "all",
):
	project = (project or "").strip()
	item = (item or "").strip()
	if not project:
		frappe.throw(_("Project is required."))
	if not frappe.db.exists("Project", project):
		frappe.throw(_("Project {0} was not found.").format(project))
	if not item:
		frappe.throw(_("Item is required."))
	if not frappe.db.exists("Item", item):
		frappe.throw(_("Item {0} was not found.").format(item))

	project_doc = frappe.get_doc("Project", project)
	selected = _resolve_set_price_vehicles(
		project,
		project_doc,
		scope=scope or "all",
		vehicles=vehicles,
		item=item,
	)
	if not selected:
		frappe.throw(_("No vehicles matched this set."))

	total = flt(total_amount)
	if total <= 0:
		frappe.throw(_("Total amount must be greater than zero."))

	per_vehicle = flt(total) / len(selected)
	do_replace = int(replace_existing or 0)
	selected_set = set(selected)

	if do_replace:
		keep = [
			row
			for row in (project_doc.get("custom_monthly_chargeable_items") or [])
			if (row.get("vehicle") or "").strip() not in selected_set
			or (row.get("item") or "").strip() != item
		]
		project_doc.set("custom_monthly_chargeable_items", [])
		for row in keep:
			project_doc.append(
				"custom_monthly_chargeable_items",
				{
					"vehicle": row.get("vehicle"),
					"item": row.get("item"),
					"rate": row.get("rate"),
				},
			)

	for vehicle in selected:
		project_doc.append(
			"custom_monthly_chargeable_items",
			{
				"vehicle": vehicle,
				"item": item,
				"rate": per_vehicle,
			},
		)

	project_doc.save()
	return {
		"vehicles": selected,
		"item": item,
		"total_amount": total,
		"rate_per_vehicle": per_vehicle,
		"row_count": len(selected),
		"scope": (scope or "all").strip().lower(),
	}


@frappe.whitelist()
def create_monthly_chargeable_waybills(
	project: str | None = None,
	start: str | None = None,
	end: str | None = None,
	vehicles=None,
	submit: int | str | None = 0,
):
	project = (project or "").strip()
	if not project:
		frappe.throw(_("Project is required."))
	if not frappe.db.exists("Project", project):
		frappe.throw(_("Project {0} was not found.").format(project))

	transport = _project_transport_system(project)
	if transport != "Monthly Basic":
		frappe.throw(
			_("Create Monthly Chargeable Waybills is only for Monthly Basic projects right now."),
			title=_("Unsupported Transportation System"),
		)

	if not start or not end:
		frappe.throw(_("Start and End dates are required."))
	start_date = getdate(start)
	end_date = getdate(end)
	if end_date < start_date:
		frappe.throw(_("End date cannot be before Start date."))

	project_doc = frappe.get_doc("Project", project)
	customer = (project_doc.customer or "").strip()
	company = (project_doc.company or "").strip()
	if not customer:
		frappe.throw(_("Set Customer on Project {0} first.").format(project))
	if not company:
		frappe.throw(_("Set Company on Project {0} first.").format(project))

	if not _template_rows(project_doc):
		frappe.throw(
			_("Add Monthly Chargeable sets on the Contract tab first."),
			title=_("Template Empty"),
		)

	assigned = get_project_custom_assigned_truck_vehicles(project)
	if not assigned:
		frappe.throw(
			_("No vehicles on Assigned Trucks for project {0}.").format(project),
			title=_("No Assigned Trucks"),
		)

	priced = set(_vehicles_with_template_rates(project_doc))
	selected = _parse_vehicle_list(vehicles) or [v for v in assigned if v in priced]
	invalid = [v for v in selected if v not in assigned]
	if invalid:
		frappe.throw(
			_("Vehicle(s) not on Assigned Trucks: {0}").format(", ".join(invalid)),
			title=_("Vehicle Not Assigned"),
		)

	created: list[str] = []
	skipped: list[dict] = []
	do_submit = int(submit or 0)

	for vehicle in selected:
		items = _template_items_for_vehicle(project_doc, vehicle)
		if not items:
			skipped.append({"vehicle": vehicle, "reason": "no_rate", "waybill": None})
			continue

		open_name = _has_open_monthly_chargeable(project, vehicle)
		if open_name:
			skipped.append({"vehicle": vehicle, "reason": "open", "waybill": open_name})
			continue

		driver = _driver_for_project_vehicle(project, vehicle)
		if not driver:
			skipped.append({"vehicle": vehicle, "reason": "no_driver", "waybill": None})
			continue

		doc = frappe.new_doc("Project Waybill")
		doc.project = project
		doc.customer = customer
		doc.company = company
		doc.waybill_type = "Chargeable"
		doc.vehicle = vehicle
		doc.driver = driver
		doc.start = start_date
		doc.end = end_date
		doc.posting_date = start_date
		for row in items:
			doc.append("monthly_items", row)

		if not is_monthly_chargeable_waybill(doc):
			frappe.throw(_("Created waybill is not recognized as Monthly Chargeable."))

		doc.insert()
		if do_submit:
			doc.submit()
		created.append(doc.name)

	return {
		"created": created,
		"skipped": skipped,
		"start": str(start_date),
		"end": str(end_date),
		"submitted": bool(do_submit),
	}


def validate_project_monthly_chargeable(doc, method=None):
	if not doc.meta.has_field("custom_monthly_chargeable_sets"):
		return
	transport = ""
	if doc.meta.has_field("custom_transportation_system"):
		transport = (doc.get("custom_transportation_system") or "").strip()
	if transport not in {"Monthly Basic", "Container Movement"}:
		return

	payload = _loads_chargeable_payload(doc.get("custom_monthly_chargeable_sets"))
	sets = _parse_monthly_sets(payload, complete_only=False)
	container_rates = _parse_container_rate_rows(payload, complete_only=False)
	container_item = (payload.get("container_item") or "").strip() or _container_contract_item(payload)
	container_default_rates = _normalize_container_default_rates(payload.get("container_default_rates"))

	if transport == "Monthly Basic":
		assigned = set(get_project_custom_assigned_truck_vehicles(doc.name if not doc.is_new() else ""))
		if doc.is_new():
			assigned = {
				(row.vehicle or "").strip()
				for row in (doc.get("custom_assigned_trucks") or [])
				if (row.vehicle or "").strip()
			}

		seen_vehicles: set[str] = set()
		for entry in sets:
			_assert_monthly_set_ready(entry)
			item = (entry.get("item") or "").strip()
			vehicles = entry.get("vehicles") or []
			if item and not frappe.db.exists("Item", item):
				frappe.throw(_("Monthly Chargeable set item {0} was not found.").format(item))
			for vehicle in vehicles:
				if assigned and vehicle not in assigned:
					frappe.throw(_("Vehicle {0} in monthly set is not on Assigned Trucks.").format(vehicle))
				if vehicle in seen_vehicles:
					frappe.throw(_("Vehicle {0} is in more than one monthly chargeable set.").format(vehicle))
				seen_vehicles.add(vehicle)

		doc.custom_monthly_chargeable_sets = json.dumps(
			{
				"sets": sets,
				"container_item": container_item,
				"container_default_rates": container_default_rates,
				"container_sets": [],
				"container_rates": container_rates,
			},
			ensure_ascii=False,
		)
		if doc.meta.has_field("custom_monthly_chargeable_items"):
			sync_monthly_chargeable_items_from_sets(doc)
		return

	project_routes = _project_route_names(doc)
	seen_keys: set[tuple[str, str]] = set()
	has_complete = False
	for entry in container_rates:
		route = (entry.get("route") or "").strip()
		container_type = (entry.get("container_type") or "").strip()
		rate = flt(entry.get("rate"))
		complete = bool(route and container_type and rate > 0)
		if not complete:
			continue
		has_complete = True
		if container_type not in CONTAINER_TYPES:
			frappe.throw(_("Invalid container type {0}.").format(container_type))
		if project_routes and route not in project_routes:
			frappe.throw(_("Route {0} is not on this project's routes.").format(route))
		key = (route, container_type)
		if key in seen_keys:
			frappe.throw(
				_("Duplicate contract rate for route {0} and container type {1}.").format(
					route, container_type
				)
			)
		seen_keys.add(key)

	if has_complete:
		if not container_item:
			frappe.throw(_("Set the Contract Item for Container Movement rates."))
		if not frappe.db.exists("Item", container_item):
			frappe.throw(_("Contract item {0} was not found.").format(container_item))

	doc.custom_monthly_chargeable_sets = json.dumps(
		{
			"sets": sets,
			"container_item": container_item,
			"container_default_rates": container_default_rates,
			"container_sets": [],
			"container_rates": container_rates,
		},
		ensure_ascii=False,
	)
	if doc.meta.has_field("custom_monthly_chargeable_items"):
		sync_container_chargeable_items_from_rates(doc)


@frappe.whitelist()
def list_container_chargeable_bookings(project: str | None = None):
	project = (project or "").strip()
	if not project:
		frappe.throw(_("Project is required."))
	if not frappe.db.exists("Project", project):
		frappe.throw(_("Project {0} was not found.").format(project))
	if _project_transport_system(project) != "Container Movement":
		frappe.throw(
			_("Create Container Chargeable Waybills is only for Container Movement projects."),
			title=_("Unsupported Transportation System"),
		)

	project_clause = "`tabSales Order`.project = %(project)s"
	if frappe.get_meta("Sales Order").has_field("custom_booking_project"):
		project_clause = (
			"(`tabSales Order`.project = %(project)s "
			"OR IFNULL(`tabSales Order`.custom_booking_project, '') = %(project)s)"
		)

	rows = frappe.db.sql(
		f"""
		SELECT
			`tabSales Order`.name,
			`tabSales Order`.customer,
			`tabSales Order`.transaction_date,
			COUNT(`tabBooking Container`.name) AS container_count
		FROM `tabSales Order`
		INNER JOIN `tabBooking Container`
			ON `tabBooking Container`.parent = `tabSales Order`.name
			AND `tabBooking Container`.parenttype = 'Sales Order'
		WHERE `tabSales Order`.docstatus = 1
			AND {project_clause}
		GROUP BY `tabSales Order`.name
		HAVING container_count > 0
		ORDER BY `tabSales Order`.modified DESC
		LIMIT 100
		""",
		{"project": project},
		as_dict=True,
	)
	return [
		{
			"name": row.name,
			"customer": row.customer,
			"container_count": cint(row.container_count),
			"transaction_date": str(row.transaction_date or ""),
		}
		for row in rows
	]


@frappe.whitelist()
def get_container_chargeable_create_context(sales_order: str | None = None):
	sales_order = (sales_order or "").strip()
	if not sales_order:
		frappe.throw(_("Sales Order is required."))
	if not frappe.db.exists("Sales Order", sales_order):
		frappe.throw(_("Sales Order {0} was not found.").format(sales_order))

	so = frappe.get_doc("Sales Order", sales_order)
	project = ""
	if so.meta.has_field("custom_booking_project"):
		project = (so.get("custom_booking_project") or "").strip()
	if not project:
		project = (so.get("project") or "").strip()
	if not project:
		frappe.throw(_("Set Booking Project on this Sales Order first."))

	transport = _project_transport_system(project)
	if transport != "Container Movement":
		frappe.throw(
			_("Create Container Chargeable Waybills is only for Container Movement projects."),
			title=_("Unsupported Transportation System"),
		)

	project_doc = frappe.get_doc("Project", project)
	raw = project_doc.get("custom_monthly_chargeable_sets")
	container_rates = _parse_container_rate_rows(raw, complete_only=True)
	rated_routes = sorted(
		{
			(entry.get("route") or "").strip()
			for entry in container_rates
			if (entry.get("route") or "").strip()
		}
	)
	booking_routes = []
	seen = set()
	for row in so.get("custom_route_details") or []:
		route = (row.get("project_route") or row.get("route_master") or "").strip()
		if not route or route in seen:
			continue
		seen.add(route)
		booking_routes.append(route)

	route_options = list(booking_routes) if booking_routes else list(rated_routes)

	rated_types = sorted(
		{
			_norm_container_type(entry.get("container_type"))
			for entry in container_rates
			if _norm_container_type(entry.get("container_type"))
		}
	)
	containers = []
	for row in so.get("custom_containers") or []:
		number = (row.get("container_number") or row.get("container_no") or "").strip()
		if not number:
			continue
		container_type = _norm_container_type(row.get("container_type") or "20DC") or "20DC"
		matched_rates = []
		total_rate = 0.0
		for route_name in booking_routes or route_options:
			matched = _match_container_rate(
				project_doc,
				route_name,
				container_type,
				allowed_routes=[route_name],
			)
			if not matched:
				continue
			matched_rates.append(matched)
			total_rate += flt(matched.get("rate"))
		if not matched_rates and booking_routes:
			matched = _match_container_rate(
				project_doc,
				booking_routes[0],
				container_type,
				allowed_routes=booking_routes,
			)
			if matched:
				matched_rates.append(matched)
				total_rate = flt(matched.get("rate"))
		containers.append(
			{
				"container_number": number,
				"container_type": container_type,
				"container_weight": cint(row.get("container_weight") or 1000),
				"container_seal": row.get("container_seal") or "",
				"has_rate": bool(matched_rates),
				"matched_rate": total_rate,
				"matched_route": ", ".join(
					(entry.get("route") or "").strip() for entry in matched_rates if entry.get("route")
				),
			}
		)

	return {
		"sales_order": sales_order,
		"project": project,
		"transportation_system": transport,
		"routes": route_options,
		"auto_route": route_options[0] if route_options else "",
		"rated_routes": rated_routes,
		"rated_types": rated_types,
		"booking_routes": booking_routes,
		"containers": containers,
		"container_item": _container_contract_item(raw),
		"rates": container_rates,
		"customer": so.customer or project_doc.customer,
		"company": so.company or project_doc.company,
	}


def _resolve_booking_chargeable_routes(so_doc, project_doc) -> list[str]:
	booking_routes = _booking_route_names(so_doc)
	if booking_routes:
		return booking_routes

	raw = project_doc.get("custom_monthly_chargeable_sets")
	rated = sorted(
		{
			(entry.get("route") or "").strip()
			for entry in _parse_container_rate_rows(raw, complete_only=True)
			if (entry.get("route") or "").strip()
		}
	)
	return rated


@frappe.whitelist()
def create_container_chargeable_waybills(
	sales_order: str | None = None,
	route: str | None = None,
	containers=None,
	submit: int | str | None = 0,
):
	sales_order = (sales_order or "").strip()
	if not sales_order:
		frappe.throw(_("Sales Order is required."))
	if not frappe.db.exists("Sales Order", sales_order):
		frappe.throw(_("Sales Order {0} was not found.").format(sales_order))

	so = frappe.get_doc("Sales Order", sales_order)
	if cint(so.docstatus) != 1:
		frappe.throw(_("Submit the Project Booking before creating chargeable waybills."))

	project = ""
	if so.meta.has_field("custom_booking_project"):
		project = (so.get("custom_booking_project") or "").strip()
	if not project:
		project = (so.get("project") or "").strip()
	if not project:
		frappe.throw(_("Set Booking Project on this Sales Order first."))

	transport = _project_transport_system(project)
	if transport != "Container Movement":
		frappe.throw(
			_("Create Container Chargeable Waybills is only for Container Movement projects."),
			title=_("Unsupported Transportation System"),
		)

	project_doc = frappe.get_doc("Project", project)
	booking_routes = _resolve_booking_chargeable_routes(so, project_doc)
	if not booking_routes:
		frappe.throw(
			_("No route found on this booking. Add route details, or add contract rates on the Project.")
		)

	for route_name in booking_routes:
		if not frappe.db.exists("Transport Route", route_name):
			frappe.throw(_("Transport Route {0} was not found.").format(route_name))

	customer = (so.customer or project_doc.customer or "").strip()
	company = (so.company or project_doc.company or "").strip()
	if not customer:
		frappe.throw(_("Set Customer on the booking or project first."))
	if not company:
		frappe.throw(_("Set Company on the booking or project first."))

	project_routes = _project_route_names(project_doc)
	if project_routes:
		missing = [r for r in booking_routes if r not in project_routes]
		if missing:
			frappe.throw(_("Route {0} is not on project {1} routes.").format(missing[0], project))

	selected = _parse_vehicle_list(containers)
	if not selected:
		frappe.throw(_("Select at least one container."))

	contract_item = _container_contract_item(project_doc.get("custom_monthly_chargeable_sets"))
	route_snaps = [_booking_route_snapshot(so, project_doc, name) for name in booking_routes]

	created: list[str] = []
	skipped: list[dict] = []
	do_submit = int(submit or 0)

	for container_number in selected:
		booking_container = _booking_container_row(so, container_number)
		if not booking_container:
			skipped.append({"container": container_number, "reason": "not_on_booking", "waybill": None})
			continue

		container_type = _norm_container_type(booking_container.get("container_type") or "20DC") or "20DC"
		matched_rates = []
		for route_name in booking_routes:
			matched = _match_container_rate(
				project_doc,
				route_name,
				container_type,
				allowed_routes=[route_name],
			)
			if matched:
				matched_rates.append(matched)

		if not matched_rates:
			if not contract_item:
				skipped.append(
					{
						"container": container_number,
						"reason": _("Contract Item is not set on the Project"),
						"waybill": None,
					}
				)
			else:
				priced = sorted(
					{
						_norm_container_type(entry.get("container_type"))
						for entry in _parse_container_rate_rows(
							project_doc.get("custom_monthly_chargeable_sets"),
							complete_only=True,
						)
						if _norm_container_type(entry.get("container_type"))
					}
				)
				skipped.append(
					{
						"container": container_number,
						"reason": _missing_container_rate_reason(container_type, priced),
						"waybill": None,
					}
				)
			continue

		open_name = _has_open_container_chargeable(project, sales_order, container_number)
		if open_name:
			skipped.append({"container": container_number, "reason": "open", "waybill": open_name})
			continue

		doc = frappe.new_doc("Project Waybill")
		doc.project = project
		doc.customer = customer
		doc.company = company
		doc.waybill_type = "Chargeable"
		doc.status = "Open"
		doc.booking_number = sales_order
		doc.posting_date = so.transaction_date or frappe.utils.nowdate()
		if so.meta.has_field("custom_order_number_or_cro_number") and doc.meta.has_field("customer_po"):
			doc.customer_po = so.get("custom_order_number_or_cro_number") or ""
		if so.meta.has_field("custom_operation_type") and doc.meta.has_field("operation_type"):
			op = (so.get("custom_operation_type") or "").strip()
			doc.operation_type = op.upper() if op else None

		doc.append(
			"containers",
			{
				"container_number": (
					booking_container.get("container_number")
					or booking_container.get("container_no")
					or container_number
				).strip(),
				"container_type": container_type,
				"container_weight": cint(booking_container.get("container_weight") or 1000),
				"container_seal": booking_container.get("container_seal") or "",
			},
		)
		doc.container_qty = 1

		for route_snap in route_snaps:
			doc.append("route_details", dict(route_snap))

		first_snap = route_snaps[0]
		last_snap = route_snaps[-1]
		doc.loading_location = first_snap.get("loading") or ""
		doc.delivery_location = last_snap.get("off_loading") or ""
		doc.total_trip_km = sum(flt(row.get("km")) for row in route_snaps)
		doc.total_diesel_cost = sum(flt(row.get("diesel_amount")) for row in route_snaps)
		doc.total_trip_amount = sum(flt(row.get("trip_amount")) for row in route_snaps)
		doc.legs = len(route_snaps)

		for rate_row in matched_rates:
			doc.append(
				"monthly_items",
				{"item": rate_row["item"], "rate": flt(rate_row["rate"])},
			)

		doc.flags.ignore_mandatory = True
		doc.insert(ignore_mandatory=True)
		if do_submit:
			doc.flags.ignore_mandatory = True
			doc.submit()
		created.append(doc.name)

	return {
		"created": created,
		"skipped": skipped,
		"routes": booking_routes,
		"route": booking_routes[0] if booking_routes else (route or "").strip(),
		"submitted": bool(do_submit),
	}
