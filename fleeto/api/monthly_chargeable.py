import json

import frappe
from frappe import _
from frappe.utils import cint, flt, get_last_day, getdate, nowdate

from fleeto.api.project_waybill import (
	get_project_custom_assigned_truck_vehicles,
	is_container_movement_chargeable_waybill,
	is_monthly_chargeable_waybill,
)

MONTHLY_SAME_MONTH_REOPEN_USERS_FIELD = "custom_monthly_same_month_reopen_users"
CM_INCOMPLETE_CLOSE_USERS_FIELD = "custom_cm_incomplete_close_users"


def get_monthly_same_month_reopen_allowed_users(project: str | None) -> list[str]:
	project = (project or "").strip()
	if not project or not frappe.get_meta("Project").has_field(MONTHLY_SAME_MONTH_REOPEN_USERS_FIELD):
		return []
	if not frappe.db.exists("DocType", "Project Expense Allowed User"):
		return []
	return frappe.get_all(
		"Project Expense Allowed User",
		filters={
			"parent": project,
			"parenttype": "Project",
			"parentfield": MONTHLY_SAME_MONTH_REOPEN_USERS_FIELD,
		},
		pluck="user",
	)


def user_can_open_monthly_same_month_reopen(project: str | None) -> bool:
	if frappe.session.user == "Administrator":
		return True
	if "System Manager" in frappe.get_roles() or "Fleeto Manager" in frappe.get_roles():
		return True
	allowed = [u for u in get_monthly_same_month_reopen_allowed_users(project) if u]
	if not allowed:
		return False
	return frappe.session.user in allowed


def can_create_monthly_despite_same_month(project: str | None, same_month_row: dict | None) -> bool:
	if not same_month_row:
		return True
	status = (same_month_row.get("status") or "").strip()
	if status != "Closed":
		return False
	return user_can_open_monthly_same_month_reopen(project)


def get_cm_incomplete_close_allowed_users(project: str | None) -> list[str]:
	project = (project or "").strip()
	if not project or not frappe.get_meta("Project").has_field(CM_INCOMPLETE_CLOSE_USERS_FIELD):
		return []
	if not frappe.db.exists("DocType", "Project Expense Allowed User"):
		return []
	return frappe.get_all(
		"Project Expense Allowed User",
		filters={
			"parent": project,
			"parenttype": "Project",
			"parentfield": CM_INCOMPLETE_CLOSE_USERS_FIELD,
		},
		pluck="user",
	)


def user_can_close_cm_with_incomplete_routes(project: str | None) -> bool:
	if frappe.session.user == "Administrator":
		return True
	if "System Manager" in frappe.get_roles() or "Fleeto Manager" in frappe.get_roles():
		return True
	allowed = [u for u in get_cm_incomplete_close_allowed_users(project) if u]
	if not allowed:
		return False
	return frappe.session.user in allowed


def assert_monthly_chargeable_dates(start, end) -> None:
	if not start or not end:
		return
	start_date = getdate(start)
	end_date = getdate(end)
	if end_date < start_date:
		frappe.throw(_("Closing Date cannot be before Start date."))
	month_last = get_last_day(nowdate())
	if end_date > getdate(month_last):
		frappe.throw(
			_("Monthly Chargeable Closing Date cannot be after {0} (end of current month).").format(
				frappe.format(month_last, {"fieldtype": "Date"})
			),
			title=_("Invalid Closing Date"),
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
TRIP_CATEGORIES = frozenset({"One Way", "Round Trip", "Additional Service"})
DEFAULT_TRIP_CATEGORY = "One Way"


def _norm_container_type(value: str) -> str:
	return "".join(ch for ch in (value or "").strip().upper() if ch.isalnum())


def _exact_container_number(value: str) -> str:
	return (value or "").strip()


def _norm_trip_category(value: str) -> str:
	value = (value or "").strip()
	if value in {"Round Trip A", "Round Trip B", "RoundTrip", "Round Trip"}:
		return "Round Trip"
	if value in {"OneWay", "One Way"}:
		return "One Way"
	if value == "Additional Service":
		return "Additional Service"
	if value in TRIP_CATEGORIES:
		return value
	return DEFAULT_TRIP_CATEGORY


def _norm_operation_type(value: str) -> str:
	raw = (value or "").strip().upper()
	if not raw:
		return ""
	if "EMPTY" in raw:
		return "Empty"
	if "FULL" in raw:
		return "Full"
	if raw in {"EMPTY", "FULL"}:
		return raw.title()
	return ""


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
		"monthly_item": "",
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
			"monthly_item": "",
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
	monthly_item = (raw.get("monthly_item") or "").strip()
	if not monthly_item and isinstance(sets, list):
		for entry in sets:
			if isinstance(entry, dict):
				legacy = (entry.get("item") or "").strip()
				if legacy:
					monthly_item = legacy
					break
	return {
		"sets": sets if isinstance(sets, list) else [],
		"container_rates": rates if isinstance(rates, list) else [],
		"container_sets": container_sets if isinstance(container_sets, list) else [],
		"container_item": (raw.get("container_item") or "").strip(),
		"monthly_item": monthly_item,
		"container_default_rates": _normalize_container_default_rates(defaults),
	}


def _loads_monthly_sets_payload(raw) -> list:
	return _loads_chargeable_payload(raw)["sets"]


def _monthly_contract_item(payload: dict) -> str:
	return (payload.get("monthly_item") or "").strip()


def _parse_monthly_sets(raw, *, complete_only: bool = False) -> list[dict]:
	payload = _loads_chargeable_payload(raw)
	monthly_item = _monthly_contract_item(payload)
	sets = []
	for entry in payload.get("sets") or []:
		if not isinstance(entry, dict):
			continue
		item = monthly_item or (entry.get("item") or "").strip()
		vehicles = _parse_vehicle_list(entry.get("vehicles"))
		vehicle_qty = cint(entry.get("vehicle_qty"))
		if vehicle_qty <= 0:
			vehicle_qty = len(vehicles)
		rate = flt(entry.get("rate"))
		total_amount = flt(entry.get("total_amount"))
		if rate > 0 and vehicle_qty > 0:
			total_amount = rate * vehicle_qty
		elif total_amount > 0 and vehicle_qty > 0 and rate <= 0:
			rate = total_amount / vehicle_qty
		name = (entry.get("name") or "").strip()
		if complete_only and (not item or not vehicles or (rate <= 0 and total_amount <= 0)):
			continue
		sets.append(
			{
				"name": name,
				"item": item,
				"rate": rate,
				"total_amount": total_amount,
				"vehicle_qty": vehicle_qty,
				"vehicles": vehicles,
			}
		)
	return sets


CITY_PATH_SEP = " - "


def _parse_cities_from_route(route: str) -> tuple[str, str, str]:
	parts = [
		part.strip()
		for part in (route or "").replace("\u2013", "-").split(" - ")
		if (part or "").strip()
	]
	city_1 = parts[0] if len(parts) > 0 else ""
	city_2 = parts[1] if len(parts) > 1 else ""
	city_3 = parts[2] if len(parts) > 2 else ""
	return city_1, city_2, city_3


def _compose_city_path(
	city_1: str,
	city_2: str,
	city_3: str = "",
	*,
	trip_category: str = "",
) -> str:
	trip_category = _norm_trip_category(trip_category)
	c1 = (city_1 or "").strip()
	c2 = (city_2 or "").strip()
	c3 = (city_3 or "").strip()
	if trip_category == "Additional Service":
		return ""
	if trip_category == "Round Trip":
		return CITY_PATH_SEP.join([c for c in (c1, c2, c3) if c])
	return CITY_PATH_SEP.join([c for c in (c1, c2) if c])


def _normalize_container_rate_entry(entry: dict) -> dict:
	trip_category = _norm_trip_category(entry.get("trip_category"))
	city_1 = (entry.get("city_1") or "").strip()
	city_2 = (entry.get("city_2") or "").strip()
	city_3 = (entry.get("city_3") or "").strip()
	route = (entry.get("route") or entry.get("transport_route") or "").strip()
	if trip_category == "Additional Service":
		city_1 = city_2 = city_3 = ""
	else:
		if not city_1 and not city_2 and route:
			city_1, city_2, city_3 = _parse_cities_from_route(route)
		if trip_category != "Round Trip":
			city_3 = ""
		composed = _compose_city_path(
			city_1, city_2, city_3, trip_category=trip_category
		)
		if composed:
			route = composed
	return {
		"trip_category": trip_category,
		"route": route,
		"city_1": city_1,
		"city_2": city_2,
		"city_3": city_3,
		"container_type": (entry.get("container_type") or "").strip(),
		"operation_type": _norm_operation_type(entry.get("operation_type")),
		"km": flt(entry.get("km")),
		"rate": flt(entry.get("rate") or entry.get("price")),
	}


def _assert_transport_city(name: str, label: str):
	name = (name or "").strip()
	if not name:
		return
	if not frappe.db.exists("Transport City", name):
		frappe.throw(_("{0} {1} was not found.").format(label, name))


def _parse_container_rate_rows(raw, *, complete_only: bool = False) -> list[dict]:
	payload = _loads_chargeable_payload(raw)
	rows: list[dict] = []
	seen: set[tuple[str, str, str, str]] = set()

	def add_row(
		route: str,
		container_type: str,
		rate: float,
		*,
		trip_category: str = "",
		operation_type: str = "",
		km: float | int | str | None = None,
		city_1: str = "",
		city_2: str = "",
		city_3: str = "",
	):
		normalized = _normalize_container_rate_entry(
			{
				"route": route,
				"container_type": container_type,
				"rate": rate,
				"trip_category": trip_category,
				"operation_type": operation_type,
				"km": km,
				"city_1": city_1,
				"city_2": city_2,
				"city_3": city_3,
			}
		)
		route = normalized["route"]
		container_type = normalized["container_type"]
		trip_category = normalized["trip_category"]
		operation_type = normalized["operation_type"]
		rate = normalized["rate"]
		if not route:
			return
		if complete_only and (not container_type or rate <= 0):
			return
		key = (trip_category, route, container_type, operation_type)
		if container_type and key in seen:
			return
		if container_type:
			seen.add(key)
		rows.append(normalized)

	for entry in payload.get("container_rates") or []:
		if not isinstance(entry, dict):
			continue
		add_row(
			entry.get("route") or entry.get("transport_route"),
			entry.get("container_type"),
			entry.get("rate") or entry.get("price"),
			trip_category=entry.get("trip_category"),
			operation_type=entry.get("operation_type"),
			km=entry.get("km"),
			city_1=entry.get("city_1"),
			city_2=entry.get("city_2"),
			city_3=entry.get("city_3"),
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


def _city_path_item_name(path: str, operation_type: str = "") -> str:
	path = (path or "").strip()
	op = _norm_operation_type(operation_type)
	if path and op:
		return f"{path} ({op})"
	return path


def _ensure_city_path_item(
	path: str,
	rate: float | int | str | None = 0,
	*,
	operation_type: str = "",
) -> str:
	from fleeto.api.sales_invoice import get_or_create_service_item

	name = _city_path_item_name(path, operation_type)
	if not name:
		frappe.throw(_("City path is required to create the chargeable item."))
	return get_or_create_service_item(name, rate=flt(rate))


def flatten_container_rate_rows(rates: list[dict], item: str | None = None) -> list[dict]:
	rows = []
	for entry in rates or []:
		normalized = _normalize_container_rate_entry(entry if isinstance(entry, dict) else {})
		route = (normalized.get("route") or "").strip()
		container_type = (normalized.get("container_type") or "").strip()
		rate = flt(normalized.get("rate"))
		operation_type = normalized["operation_type"]
		if not route or not container_type or rate <= 0:
			continue
		path_item = (item or "").strip() or _ensure_city_path_item(
			route, rate, operation_type=operation_type
		)
		rows.append(
			{
				"trip_category": normalized["trip_category"],
				"transport_route": route,
				"container_type": container_type,
				"operation_type": operation_type,
				"km": flt(normalized.get("km")),
				"item": path_item,
				"rate": rate,
			}
		)
	return rows


def sync_container_chargeable_items_from_rates(project_doc) -> list[dict]:
	raw = project_doc.get("custom_monthly_chargeable_sets")
	rates = _parse_container_rate_rows(raw, complete_only=True)
	rows = flatten_container_rate_rows(rates)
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
	operation_type: str | None = None,
	trip_category: str | None = None,
) -> dict | None:
	route = (route or "").strip()
	container_type = _norm_container_type(container_type)
	if not container_type:
		return None
	wanted_op = _norm_operation_type(operation_type)
	wanted_cat = _norm_trip_category(trip_category) if trip_category else ""
	raw = project_doc.get("custom_monthly_chargeable_sets")
	rates = _parse_container_rate_rows(raw, complete_only=True)

	allowed_keys = None
	if allowed_routes is not None:
		allowed_keys = {_norm_route_key(r) for r in allowed_routes if (r or "").strip()}
	preferred_key = _norm_route_key(route)

	def score(entry: dict) -> tuple:
		entry_route = (entry.get("route") or "").strip()
		entry_key = _norm_route_key(entry_route)
		entry_op = _norm_operation_type(entry.get("operation_type"))
		entry_cat = _norm_trip_category(entry.get("trip_category"))
		route_score = 0 if preferred_key and entry_key == preferred_key else 1
		op_score = 0 if wanted_op and entry_op == wanted_op else (1 if not entry_op else 2)
		cat_score = 0 if wanted_cat and entry_cat == wanted_cat else (
			1 if entry_cat == DEFAULT_TRIP_CATEGORY else 2
		)
		return (route_score, op_score, cat_score)

	def collect(restrict_keys):
		found = []
		for entry in rates:
			entry_route = (entry.get("route") or "").strip()
			entry_type = _norm_container_type(entry.get("container_type"))
			if entry_type != container_type:
				continue
			entry_op = _norm_operation_type(entry.get("operation_type"))
			if wanted_op and entry_op and entry_op != wanted_op:
				continue
			entry_cat = _norm_trip_category(entry.get("trip_category"))
			if wanted_cat and entry_cat and entry_cat != wanted_cat:
				continue
			if entry_cat == "Additional Service" and wanted_cat != "Additional Service":
				continue
			entry_key = _norm_route_key(entry_route)
			if preferred_key and entry_key == preferred_key:
				found.append(entry)
				continue
			if restrict_keys is not None and entry_key not in restrict_keys:
				continue
			found.append(entry)
		found.sort(key=score)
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
			row_op = _norm_operation_type(row.get("operation_type"))
			if wanted_op and row_op and row_op != wanted_op:
				continue
			row_key = _norm_route_key(row_route)
			if preferred_key and row_key != preferred_key:
				if allowed_keys is not None and row_key not in allowed_keys:
					continue
			elif allowed_keys is not None and row_key not in allowed_keys:
				continue
			path_name = (row_route or route).strip()
			if not path_name:
				continue
			row_item = (row.get("item") or "").strip() or _ensure_city_path_item(
				path_name, flt(row.get("rate")), operation_type=row_op
			)
			return {
				"trip_category": _norm_trip_category(row.get("trip_category")),
				"route": path_name,
				"container_type": container_type,
				"operation_type": row_op,
				"km": flt(row.get("km")),
				"item": row_item,
				"rate": flt(row.get("rate")),
				"rate_type": row_type,
			}
		return None

	chosen = candidates[0]
	path_name = (chosen.get("route") or route).strip()
	chosen_op = _norm_operation_type(chosen.get("operation_type"))
	chosen_item = _ensure_city_path_item(
		path_name, flt(chosen.get("rate")), operation_type=chosen_op
	)
	chosen_type = _norm_container_type(chosen.get("container_type")) or container_type
	return {
		"trip_category": _norm_trip_category(chosen.get("trip_category")),
		"route": path_name,
		"container_type": container_type,
		"operation_type": chosen_op,
		"km": flt(chosen.get("km")),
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
	wanted = _exact_container_number(container_number)
	for row in so_doc.get("custom_containers") or []:
		number = _exact_container_number(
			row.get("container_number") or row.get("container_no") or ""
		)
		if number == wanted:
			return row
	return None


def _has_container_chargeable(
	project: str,
	booking_number: str,
	container_number: str,
	*,
	open_only: bool = True,
	route: str | None = None,
) -> str | None:
	params = {
		"project": project,
		"booking": booking_number,
		"container": _exact_container_number(container_number),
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
	status_clause = "AND IFNULL(pwb.status, '') NOT IN ('Canceled', 'Cancel')"
	if open_only:
		status_clause = (
			"AND IFNULL(pwb.status, '') NOT IN "
			"('Canceled', 'Cancel', 'Delivered', 'Completed', 'Closed')"
		)
	container_clause = _container_chargeable_item_join_sql()
	rows = frappe.db.sql(
		f"""
		SELECT pwb.name
		FROM `tabProject Waybill` pwb
		WHERE pwb.project = %(project)s
			AND pwb.booking_number = %(booking)s
			AND pwb.docstatus < 2
			AND pwb.waybill_type = 'Chargeable'
			{status_clause}
			AND {container_clause}
			{route_clause}
		ORDER BY pwb.creation DESC
		LIMIT 1
		""",
		params,
	)
	return rows[0][0] if rows else None


def _has_open_container_chargeable(
	project: str,
	booking_number: str,
	container_number: str,
	route: str | None = None,
) -> str | None:
	return _has_container_chargeable(
		project,
		booking_number,
		container_number,
		open_only=True,
		route=route,
	)


def _find_open_container_chargeable_on_project(
	project: str,
	container_number: str,
	*,
	exclude: str | None = None,
) -> dict | None:
	project = (project or "").strip()
	container = _exact_container_number(container_number)
	if not project or not container:
		return None
	container_clause = _container_chargeable_item_join_sql()
	rows = frappe.db.sql(
		f"""
		SELECT pwb.name, pwb.booking_number, pwb.status, pwb.docstatus
		FROM `tabProject Waybill` pwb
		INNER JOIN `tabProject` p ON p.name = pwb.project
		WHERE pwb.project = %(project)s
			AND pwb.docstatus < 2
			AND pwb.waybill_type = 'Chargeable'
			AND IFNULL(p.custom_transportation_system, '') = 'Container Movement'
			AND IFNULL(pwb.status, '') NOT IN
				('Canceled', 'Cancel', 'Delivered', 'Completed', 'Closed')
			AND {container_clause}
			AND (%(exclude)s = '' OR pwb.name != %(exclude)s)
		ORDER BY pwb.creation DESC
		LIMIT 1
		""",
		{
			"project": project,
			"container": container,
			"exclude": (exclude or "").strip(),
		},
		as_dict=True,
	)
	return rows[0] if rows else None


def containers_missing_open_chargeable(project: str, containers) -> list[str]:
	project = (project or "").strip()
	missing: list[str] = []
	seen: set[str] = set()
	for value in _parse_vehicle_list(containers):
		number = (value or "").strip()
		key = number.upper()
		if not number or key in seen:
			continue
		seen.add(key)
		if not _find_open_container_chargeable_on_project(project, number):
			missing.append(number)
	return missing


def assert_cm_trip_containers_have_open_chargeable(doc) -> None:
	if (doc.get("waybill_type") or "").strip() == "Chargeable":
		return
	if not doc.is_new():
		return
	project = (doc.get("project") or "").strip()
	if not project or _project_transport_system(project) != "Container Movement":
		return
	numbers: list[str] = []
	for row in doc.get("containers") or []:
		number = (row.get("container_number") or row.get("container_no") or "").strip()
		if number:
			numbers.append(number)
	if not numbers:
		return
	missing = containers_missing_open_chargeable(project, numbers)
	if not missing:
		return
	frappe.throw(
		_(
			"Create an open Chargeable Project Waybill first for: {0}. "
			"Use Create → Chargeable Waybill on the booking."
		).format(", ".join(missing)),
		title=_("Chargeable Required"),
	)


@frappe.whitelist()
def check_containers_have_open_chargeable(project: str | None = None, containers=None):
	project = (project or "").strip()
	if not project:
		frappe.throw(_("Project is required."))
	if not frappe.db.exists("Project", project):
		frappe.throw(_("Project {0} was not found.").format(project))
	transport = _project_transport_system(project)
	if transport != "Container Movement":
		return {"required": False, "missing": [], "transportation_system": transport}
	missing = containers_missing_open_chargeable(project, containers)
	return {
		"required": True,
		"missing": missing,
		"transportation_system": transport,
	}


CHARGEABLE_ROUTE_TABLE = "chargeable_route_details"
CM_PRICING_TABLE = "container_chargeable_items"
CM_PRICING_DOCTYPE = "Waybill Container Chargeable Item"


def _has_cm_pricing_table(doc=None) -> bool:
	if doc is not None and hasattr(doc, "meta"):
		return bool(doc.meta.has_field(CM_PRICING_TABLE))
	return bool(frappe.get_meta("Project Waybill").has_field(CM_PRICING_TABLE))


def _cm_pricing_rows(doc) -> list:
	if _has_cm_pricing_table(doc):
		return list(doc.get(CM_PRICING_TABLE) or [])
	return list(doc.get("monthly_items") or [])


def _source_waybill_names_from_snaps(route_snaps: list[dict] | None) -> list[str]:
	out: list[str] = []
	seen: set[str] = set()
	for snap in route_snaps or []:
		name = (snap.get("source_waybill") or snap.get("waybill") or "").strip()
		if not name or name in seen:
			continue
		seen.add(name)
		out.append(name)
	return out


def _source_waybill_names_from_doc(doc) -> list[str]:
	out: list[str] = []
	seen: set[str] = set()
	for row in doc.get(CHARGEABLE_ROUTE_TABLE) or []:
		name = (row.get("source_waybill") or "").strip()
		if not name or name in seen:
			continue
		seen.add(name)
		out.append(name)
	return out


def _source_waybill_names_from_docs(docs) -> list[str]:
	out: list[str] = []
	seen: set[str] = set()
	for doc in docs or []:
		for name in _source_waybill_names_from_doc(doc):
			if name in seen:
				continue
			seen.add(name)
			out.append(name)
	return out


def _undelivered_source_waybills(source_names: list[str]) -> list[dict]:
	names = [(n or "").strip() for n in (source_names or []) if (n or "").strip()]
	if not names:
		return []
	rows = frappe.db.sql(
		"""
		SELECT name, IFNULL(status, '') AS status, docstatus
		FROM `tabProject Waybill`
		WHERE name IN %(names)s
		""",
		{"names": names},
		as_dict=True,
	)
	by_name = {(row.get("name") or "").strip(): row for row in rows}
	out: list[dict] = []
	for name in names:
		row = by_name.get(name)
		if not row:
			out.append({"waybill": name, "status": _("missing")})
			continue
		status = (row.get("status") or "").strip()
		if cint(row.get("docstatus")) == 2:
			status = "Canceled"
		if status == "Delivered":
			continue
		out.append({"waybill": name, "status": status or _("Unknown")})
	return out


def _related_trip_waybill_names_for_cm_chargeable(doc) -> list[str]:
	out: list[str] = []
	seen: set[str] = set()
	for name in _source_waybill_names_from_doc(doc):
		if name in seen:
			continue
		seen.add(name)
		out.append(name)

	project = (doc.get("project") or "").strip()
	containers = _waybill_monthly_container_numbers(doc)
	if not project or not containers:
		return out

	for container in containers:
		for snap in _trip_waybill_route_snapshots_for_container(
			project,
			container,
			exclude_chargeable=doc.name,
		):
			name = (snap.get("source_waybill") or snap.get("waybill") or "").strip()
			if not name or name in seen:
				continue
			seen.add(name)
			out.append(name)
	return out


def _missing_cm_routes_for_chargeable(doc) -> list[dict]:
	if not _has_chargeable_route_table(doc):
		return []
	containers = _waybill_monthly_container_numbers(doc)
	if not containers:
		return []
	missing_booking = _missing_booking_routes_for_chargeable(doc)
	incomplete = [
		row for row in _chargeable_routes_preview(doc) if not cint(row.get("completed"))
	]
	return missing_booking + incomplete


def get_cm_chargeable_close_blockers(doc) -> dict:
	undelivered = _undelivered_source_waybills(_related_trip_waybill_names_for_cm_chargeable(doc))
	incomplete_routes = _missing_cm_routes_for_chargeable(doc)
	can_force_close = user_can_close_cm_with_incomplete_routes(doc.get("project"))
	all_routes_completed = not incomplete_routes
	can_close = (not undelivered) and (all_routes_completed or can_force_close)
	return {
		"undelivered_source_waybills": undelivered,
		"incomplete_routes": incomplete_routes,
		"missing_routes": incomplete_routes,
		"can_force_close": can_force_close,
		"all_routes_completed": all_routes_completed,
		"can_close": can_close,
		"allowed_incomplete_close_users": get_cm_incomplete_close_allowed_users(
			doc.get("project")
		),
		"session_user": frappe.session.user,
	}


def assert_cm_chargeable_can_close(doc) -> None:
	if not is_container_movement_chargeable_waybill(doc):
		return
	blockers = get_cm_chargeable_close_blockers(doc)
	undelivered = blockers.get("undelivered_source_waybills") or []
	if undelivered:
		labels = [
			"{0} ({1})".format(row.get("waybill") or "-", row.get("status") or "-")
			for row in undelivered
		]
		frappe.throw(
			_("Deliver these Project Waybill(s) first before closing: {0}").format(
				", ".join(labels)
			),
			title=_("Waybills Not Delivered"),
		)
	incomplete = blockers.get("incomplete_routes") or []
	if incomplete and not blockers.get("can_force_close"):
		labels = []
		for row in incomplete[:12]:
			route = (row.get("route_name") or row.get("route") or "-").strip() or "-"
			activity = (row.get("activity") or "-").strip() or "-"
			container = (row.get("container_number") or "").strip()
			if container:
				labels.append("{0} ({1}) [{2}]".format(route, activity, container))
			else:
				labels.append("{0} ({1})".format(route, activity))
		more = len(incomplete) - len(labels)
		msg = ", ".join(labels)
		if more > 0:
			msg = _("{0}, and {1} more").format(msg, more)
		frappe.throw(
			_(
				"Complete all nonChargeable Routes before closing, or ask a user listed under Allowed Incomplete-Route Close Users on the project. Incomplete: {0}"
			).format(msg),
			title=_("Routes Not Completed"),
		)


@frappe.whitelist()
def check_cm_chargeable_before_close(waybill: str | None = None):
	waybill = (waybill or "").strip()
	if not waybill:
		frappe.throw(_("Project Waybill is required."))
	if not frappe.db.exists("Project Waybill", waybill):
		frappe.throw(_("Project Waybill {0} was not found.").format(waybill))
	doc = frappe.get_doc("Project Waybill", waybill)
	_assert_cm_chargeable_waybill(doc)
	blockers = get_cm_chargeable_close_blockers(doc)
	return {
		"waybill": doc.name,
		"ok": blockers["can_close"],
		"undelivered_source_waybills": blockers["undelivered_source_waybills"],
		"incomplete_routes": blockers["incomplete_routes"],
		"missing_routes": blockers["missing_routes"],
		"can_force_close": blockers["can_force_close"],
		"all_routes_completed": blockers["all_routes_completed"],
	}


def _outsource_transporters_for_waybills(waybill_names: list[str]) -> list[str]:
	names = [n for n in (waybill_names or []) if (n or "").strip()]
	if not names:
		return []
	rows = frappe.db.sql(
		"""
		SELECT DISTINCT transporter
		FROM `tabProject Waybill`
		WHERE name IN %(names)s
			AND IFNULL(outsource_transport, 0) = 1
			AND IFNULL(transporter, '') != ''
			AND docstatus < 2
		ORDER BY transporter ASC
		""",
		{"names": names},
		as_dict=True,
	)
	return [(row.get("transporter") or "").strip() for row in rows if (row.get("transporter") or "").strip()]


def _resolve_outsource_cost_for_city_path(
	*,
	city_path: str,
	trip_category: str = "",
	operation_type: str = "",
	source_waybills: list[str] | None = None,
) -> dict:
	from fleeto.fleeto.doctype.transporter_pricing.transporter_pricing import (
		get_transporter_path_price,
	)

	city_path = (city_path or "").strip()
	transporters = _outsource_transporters_for_waybills(source_waybills or [])
	total = 0.0
	used: list[str] = []
	for transporter in transporters:
		result = get_transporter_path_price(
			supplier=transporter,
			city_path=city_path,
			trip_category=trip_category,
			operation_type=operation_type,
		)
		price = flt((result or {}).get("price"))
		if price <= 0:
			continue
		total += price
		used.append(transporter)
	return {
		"outsource_cost": flt(total),
		"transporter": used[0] if len(used) == 1 else "",
		"transporters": used,
	}


def _cm_pricing_payload(
	*,
	item: str,
	rate: float,
	container_number: str,
	container_type: str = "",
	city_path: str = "",
	trip_category: str = "",
	operation_type: str = "",
	source_waybills: list[str] | None = None,
) -> dict:
	outsource = _resolve_outsource_cost_for_city_path(
		city_path=city_path,
		trip_category=trip_category,
		operation_type=operation_type,
		source_waybills=source_waybills,
	)
	return {
		"item": (item or "").strip(),
		"rate": flt(rate),
		"container_number": (container_number or "").strip(),
		"container_type": _norm_container_type(container_type) or "",
		"city_path": (city_path or "").strip(),
		"trip_category": _norm_trip_category(trip_category) if trip_category else "",
		"operation_type": _norm_operation_type(operation_type) if operation_type else "",
		"outsource_cost": flt(outsource.get("outsource_cost")),
		"transporter": (outsource.get("transporter") or "").strip(),
	}


def _refresh_cm_pricing_outsource_costs(doc) -> int:
	if not _has_cm_pricing_table(doc):
		return 0
	sources = _source_waybill_names_from_doc(doc)
	changed = 0
	for row in doc.get(CM_PRICING_TABLE) or []:
		city_path = (row.get("city_path") or "").strip()
		if not city_path:
			continue
		outsource = _resolve_outsource_cost_for_city_path(
			city_path=city_path,
			trip_category=row.get("trip_category") or "",
			operation_type=row.get("operation_type") or "",
			source_waybills=sources,
		)
		new_cost = flt(outsource.get("outsource_cost"))
		new_transporter = (outsource.get("transporter") or "").strip()
		if flt(row.get("outsource_cost")) != new_cost or (row.get("transporter") or "") != new_transporter:
			row.outsource_cost = new_cost
			row.transporter = new_transporter
			changed += 1
	return changed


def _container_chargeable_item_join_sql() -> str:
	parts = [
		"""
		EXISTS (
			SELECT 1 FROM `tabWaybill Monthly Item` wmi
			WHERE wmi.parent = pwb.name
				AND wmi.parenttype = 'Project Waybill'
				AND IFNULL(wmi.container_number, '') = %(container)s
		)
		"""
	]
	if frappe.db.exists("DocType", CM_PRICING_DOCTYPE):
		parts.append(
			"""
			EXISTS (
				SELECT 1 FROM `tabWaybill Container Chargeable Item` cci
				WHERE cci.parent = pwb.name
					AND cci.parenttype = 'Project Waybill'
					AND IFNULL(cci.container_number, '') = %(container)s
			)
			"""
		)
	return "(" + " OR ".join(parts) + ")"


def _route_detail_key(row) -> str:
	route = (row.get("route") or row.get("route_master") or "").strip().upper()
	return "|".join(
		[
			route,
			(row.get("activity") or "").strip().upper(),
			(row.get("loading") or "").strip().upper(),
			(row.get("off_loading") or "").strip().upper(),
		]
	)


def _route_detail_container_key(row) -> str:
	container = _exact_container_number(
		row.get("container_number") or row.get("container_no") or ""
	)
	return f"{container}|{_route_detail_key(row)}"


def _chargeable_route_meta_has(fieldname: str) -> bool:
	return bool(frappe.get_meta("Chargeable Route Detail").has_field(fieldname))


def _refresh_waybill_route_totals(doc) -> None:
	routes = doc.get("route_details") or []
	if routes:
		first = routes[0]
		last = routes[-1]
		if doc.meta.has_field("loading_location"):
			doc.loading_location = first.get("loading") or ""
		if doc.meta.has_field("delivery_location"):
			doc.delivery_location = last.get("off_loading") or ""
		if doc.meta.has_field("total_trip_km"):
			doc.total_trip_km = sum(flt(row.get("km")) for row in routes)
		if doc.meta.has_field("total_diesel_cost"):
			doc.total_diesel_cost = sum(flt(row.get("diesel_amount")) for row in routes)
		if doc.meta.has_field("total_trip_amount"):
			doc.total_trip_amount = sum(flt(row.get("trip_amount")) for row in routes)
		if doc.meta.has_field("legs"):
			doc.legs = len(routes)
	else:
		if doc.meta.has_field("total_trip_km"):
			doc.total_trip_km = 0
		if doc.meta.has_field("legs"):
			doc.legs = 0


def _has_chargeable_route_table(doc=None) -> bool:
	if doc is not None and hasattr(doc, "meta"):
		return bool(doc.meta.has_field(CHARGEABLE_ROUTE_TABLE))
	return bool(frappe.get_meta("Project Waybill").has_field(CHARGEABLE_ROUTE_TABLE))


def _trip_waybills_used_by_chargeables(*, exclude_chargeable: str | None = None) -> set[str]:
	if not frappe.db.exists("DocType", "Chargeable Route Detail"):
		return set()
	rows = frappe.db.sql(
		"""
		SELECT DISTINCT crd.source_waybill
		FROM `tabChargeable Route Detail` crd
		INNER JOIN `tabProject Waybill` pwb
			ON pwb.name = crd.parent AND crd.parenttype = 'Project Waybill'
		WHERE pwb.waybill_type = 'Chargeable'
			AND pwb.docstatus < 2
			AND IFNULL(pwb.status, '') NOT IN ('Canceled', 'Cancel')
			AND IFNULL(crd.source_waybill, '') != ''
			AND (%(exclude)s = '' OR pwb.name != %(exclude)s)
		""",
		{"exclude": (exclude_chargeable or "").strip()},
		as_dict=True,
	)
	return {
		(row.get("source_waybill") or "").strip()
		for row in rows
		if (row.get("source_waybill") or "").strip()
	}


def _chargeable_route_payload(snap: dict) -> dict:
	route = (snap.get("route") or snap.get("route_master") or "").strip()
	payload = {
		"route": route,
		"route_type": (snap.get("route_type") or "").strip(),
		"activity": (snap.get("activity") or "").strip(),
		"loading": (snap.get("loading") or "").strip(),
		"off_loading": (snap.get("off_loading") or "").strip(),
		"source_waybill": (snap.get("source_waybill") or "").strip(),
	}
	if _chargeable_route_meta_has("container_number"):
		payload["container_number"] = _exact_container_number(
			snap.get("container_number") or snap.get("container_no") or ""
		)
	if _chargeable_route_meta_has("completed"):
		payload["completed"] = 1 if cint(snap.get("completed")) else 0
	return payload


def _merge_route_snaps_into_waybill(doc, route_snaps: list[dict]) -> int:
	if not _has_chargeable_route_table(doc):
		frappe.throw(
			_("nonChargeable Routes table is missing. Run migrate, then try again."),
			title=_("Schema Missing"),
		)
	use_container_key = _chargeable_route_meta_has("container_number")
	existing = {
		(_route_detail_container_key(row) if use_container_key else _route_detail_key(row))
		for row in (doc.get(CHARGEABLE_ROUTE_TABLE) or [])
	}
	added = 0
	for snap in route_snaps or []:
		payload = _chargeable_route_payload(snap)
		key = (
			_route_detail_container_key(payload)
			if use_container_key
			else _route_detail_key(payload)
		)
		if not payload.get("route") or key in existing:
			continue
		doc.append(CHARGEABLE_ROUTE_TABLE, payload)
		existing.add(key)
		added += 1
	return added


def _all_booking_route_snaps_for_container(
	so_doc,
	project_doc,
	container_number: str,
) -> list[dict]:
	container = _exact_container_number(container_number)
	snaps: list[dict] = []
	seen: set[str] = set()
	for row in so_doc.get("custom_route_details") or []:
		snap = _snapshot_from_booking_route_row(project_doc, row)
		route = (snap.get("route_master") or snap.get("route") or "").strip()
		if not route:
			continue
		snap["route"] = route
		snap["container_number"] = container
		snap["completed"] = 0
		snap["source_waybill"] = ""
		key = _route_detail_container_key(snap) if container else _route_detail_key(snap)
		if key in seen:
			continue
		seen.add(key)
		snaps.append(snap)
	return snaps


def _booking_docs_for_chargeable(doc):
	booking = (doc.get("booking_number") or "").strip()
	project = (doc.get("project") or "").strip()
	so_doc = frappe.get_doc("Sales Order", booking) if booking and frappe.db.exists("Sales Order", booking) else None
	project_doc = (
		frappe.get_doc("Project", project) if project and frappe.db.exists("Project", project) else None
	)
	return so_doc, project_doc


def _ensure_booking_routes_on_chargeable(doc) -> int:
	so_doc, project_doc = _booking_docs_for_chargeable(doc)
	if not so_doc or not project_doc:
		return 0
	containers = _waybill_monthly_container_numbers(doc)
	if not containers:
		return 0
	snaps: list[dict] = []
	for container in containers:
		snaps.extend(_all_booking_route_snaps_for_container(so_doc, project_doc, container))
	return _merge_route_snaps_into_waybill(doc, snaps)


def _delivered_trip_route_snaps_for_container(
	project: str,
	container_number: str,
	*,
	booking_number: str | None = None,
	exclude_chargeable: str | None = None,
) -> list[dict]:
	project = (project or "").strip()
	container = _exact_container_number(container_number)
	if not project or not container:
		return []

	params = {
		"project": project,
		"container": container,
		"booking": (booking_number or "").strip(),
	}
	booking_clause = ""
	if params["booking"]:
		booking_clause = "AND IFNULL(pwb.booking_number, '') = %(booking)s"

	used = _trip_waybills_used_by_chargeables(exclude_chargeable=exclude_chargeable)
	used_clause = ""
	if used:
		params["used_waybills"] = list(used)
		used_clause = "AND pwb.name NOT IN %(used_waybills)s"

	rows = frappe.db.sql(
		f"""
		SELECT
			rd.route_master,
			rd.loading,
			rd.off_loading,
			rd.route_type,
			rd.activity,
			pwb.name AS waybill,
			pwb.creation AS waybill_creation,
			rd.idx AS route_idx
		FROM `tabProject Waybill` pwb
		INNER JOIN `tabWaybill Container` wc
			ON wc.parent = pwb.name AND wc.parenttype = 'Project Waybill'
		INNER JOIN `tabRoute Details` rd
			ON rd.parent = pwb.name AND rd.parenttype = 'Project Waybill'
		WHERE pwb.project = %(project)s
			AND pwb.docstatus = 1
			AND IFNULL(pwb.waybill_type, '') != 'Chargeable'
			AND IFNULL(pwb.status, '') = 'Delivered'
			AND IFNULL(wc.container_number, '') = %(container)s
			AND IFNULL(rd.route_master, '') != ''
			{booking_clause}
			{used_clause}
		ORDER BY pwb.creation ASC, rd.idx ASC
		""",
		params,
		as_dict=True,
	)

	snaps: list[dict] = []
	seen: set[str] = set()
	for row in rows:
		snap = _snapshot_from_waybill_route_row(row)
		snap["container_number"] = container
		snap["completed"] = 1
		key = _route_detail_container_key(snap)
		if not snap.get("route") or key in seen:
			continue
		seen.add(key)
		snaps.append(snap)
	return snaps


def _sync_chargeable_route_completion_from_trips(doc) -> dict:
	project = (doc.get("project") or "").strip()
	containers = _waybill_monthly_container_numbers(doc)
	if not project or not containers:
		return {"completed": 0, "added": 0}

	delivered_by_key: dict[str, dict] = {}
	for container in containers:
		for snap in _delivered_trip_route_snaps_for_container(
			project,
			container,
			exclude_chargeable=doc.name,
		):
			key = _route_detail_container_key(snap)
			if key not in delivered_by_key:
				delivered_by_key[key] = snap

	use_container_key = _chargeable_route_meta_has("container_number")
	has_completed = _chargeable_route_meta_has("completed")
	completed = 0
	existing_keys: set[str] = set()

	def _match_delivered_snap(row) -> dict | None:
		row_route_key = _route_detail_key(row)
		row_container = _exact_container_number(row.get("container_number") or "")
		full_key = (
			_route_detail_container_key(row)
			if use_container_key
			else row_route_key
		)
		match = delivered_by_key.get(full_key)
		if match:
			return match
		for snap in delivered_by_key.values():
			if _route_detail_key(snap) != row_route_key:
				continue
			snap_container = _exact_container_number(snap.get("container_number") or "")
			if row_container and snap_container and row_container != snap_container:
				continue
			return snap
		return None

	for row in doc.get(CHARGEABLE_ROUTE_TABLE) or []:
		key = (
			_route_detail_container_key(row)
			if use_container_key
			else _route_detail_key(row)
		)
		existing_keys.add(key)
		match = _match_delivered_snap(row)
		if not match:
			continue
		changed = False
		source = (match.get("source_waybill") or "").strip()
		if source and (row.get("source_waybill") or "").strip() != source:
			row.source_waybill = source
			changed = True
		if has_completed and not cint(row.get("completed")):
			row.completed = 1
			changed = True
		if (
			use_container_key
			and not (row.get("container_number") or "").strip()
			and (match.get("container_number") or "").strip()
		):
			row.container_number = match.get("container_number")
			changed = True
		if changed:
			completed += 1

	extra_snaps = [
		snap
		for key, snap in delivered_by_key.items()
		if key not in existing_keys
	]
	added = _merge_route_snaps_into_waybill(doc, extra_snaps)
	return {"completed": completed, "added": added}


def _snapshot_from_waybill_route_row(row) -> dict:
	route = (row.get("route_master") or row.get("route") or "").strip()
	source = (row.get("waybill") or row.get("source_waybill") or "").strip()
	return {
		"route": route,
		"route_master": route,
		"route_type": (row.get("route_type") or "").strip(),
		"activity": (row.get("activity") or "").strip(),
		"loading": (row.get("loading") or "").strip(),
		"off_loading": (row.get("off_loading") or "").strip(),
		"source_waybill": source,
	}


def _trip_waybill_route_snapshots_for_container(
	project: str,
	container_number: str,
	*,
	booking_number: str | None = None,
	exclude_chargeable: str | None = None,
) -> list[dict]:
	project = (project or "").strip()
	container = _exact_container_number(container_number)
	if not project or not container:
		return []

	params = {
		"project": project,
		"container": container,
		"booking": (booking_number or "").strip(),
	}
	booking_clause = ""
	if params["booking"]:
		booking_clause = "AND IFNULL(pwb.booking_number, '') = %(booking)s"

	used = _trip_waybills_used_by_chargeables(exclude_chargeable=exclude_chargeable)
	used_clause = ""
	if used:
		params["used_waybills"] = list(used)
		used_clause = "AND pwb.name NOT IN %(used_waybills)s"

	rows = frappe.db.sql(
		f"""
		SELECT
			rd.route_master,
			rd.loading,
			rd.off_loading,
			rd.route_type,
			rd.activity,
			pwb.name AS waybill,
			pwb.creation AS waybill_creation,
			rd.idx AS route_idx
		FROM `tabProject Waybill` pwb
		INNER JOIN `tabWaybill Container` wc
			ON wc.parent = pwb.name AND wc.parenttype = 'Project Waybill'
		INNER JOIN `tabRoute Details` rd
			ON rd.parent = pwb.name AND rd.parenttype = 'Project Waybill'
		WHERE pwb.project = %(project)s
			AND pwb.docstatus = 1
			AND IFNULL(pwb.waybill_type, '') != 'Chargeable'
			AND IFNULL(wc.container_number, '') = %(container)s
			AND IFNULL(rd.route_master, '') != ''
			{booking_clause}
			{used_clause}
		ORDER BY pwb.creation ASC, rd.idx ASC
		""",
		params,
		as_dict=True,
	)

	snaps: list[dict] = []
	seen: set[str] = set()
	for row in rows:
		snap = _snapshot_from_waybill_route_row(row)
		key = _route_detail_key(snap)
		if key in seen:
			continue
		seen.add(key)
		snaps.append(snap)
	return snaps


def _apply_container_path_price(doc, container_number: str, matched_rate: dict | None) -> bool:
	if not matched_rate:
		return False
	container_number = (container_number or "").strip()
	wanted = container_number.upper()
	item = (matched_rate.get("item") or "").strip()
	rate = flt(matched_rate.get("rate"))
	container_type = _norm_container_type(matched_rate.get("container_type") or "") or ""
	city_path = (matched_rate.get("route") or matched_rate.get("city_path") or "").strip()
	trip_category = _norm_trip_category(matched_rate.get("trip_category") or "")
	operation_type = _norm_operation_type(matched_rate.get("operation_type") or "")
	sources = _source_waybill_names_from_doc(doc)
	payload = _cm_pricing_payload(
		item=item,
		rate=rate,
		container_number=container_number,
		container_type=container_type,
		city_path=city_path,
		trip_category=trip_category,
		operation_type=operation_type,
		source_waybills=sources,
	)
	table = CM_PRICING_TABLE if _has_cm_pricing_table(doc) else "monthly_items"
	updated = False
	for row in doc.get(table) or []:
		number = (row.get("container_number") or "").strip()
		if number.upper() != wanted:
			continue
		row.item = payload["item"]
		row.rate = payload["rate"]
		if payload["container_type"]:
			row.container_type = payload["container_type"]
		if table == CM_PRICING_TABLE:
			row.city_path = payload["city_path"]
			row.trip_category = payload["trip_category"]
			row.operation_type = payload["operation_type"]
			row.outsource_cost = payload["outsource_cost"]
			row.transporter = payload["transporter"]
		updated = True
	if not updated:
		doc.append(table, payload if table == CM_PRICING_TABLE else {
			"item": payload["item"],
			"rate": payload["rate"],
			"container_number": payload["container_number"],
			"container_type": payload["container_type"],
		})
		updated = True
	return updated


def _booking_has_chargeable_for_containers(
	project: str,
	booking_number: str,
	container_numbers: list[str],
) -> bool:
	for container_number in container_numbers or []:
		if _has_container_chargeable(
			project,
			booking_number,
			container_number,
			open_only=False,
		):
			return True
	return False


def _snapshot_from_booking_route_row(project_doc, booking_route) -> dict:
	route = (
		(booking_route.get("project_route") or booking_route.get("route_master") or "").strip()
		if booking_route
		else ""
	)
	route_snap = _fleet_route_snapshot(project_doc, route) if route else {"route_master": ""}
	if not booking_route:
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


def _booking_route_snapshot(so_doc, project_doc, route: str) -> dict:
	route = (route or "").strip()
	booking_route = _booking_route_row(so_doc, route)
	if not booking_route:
		route_snap = _fleet_route_snapshot(project_doc, route)
		route_snap["route_master"] = route
		return route_snap
	return _snapshot_from_booking_route_row(project_doc, booking_route)


def _parse_route_row_names(routes) -> list[str]:
	if routes is None or routes == "":
		return []
	if isinstance(routes, str):
		try:
			parsed = json.loads(routes)
			if isinstance(parsed, list):
				routes = parsed
			else:
				routes = [p.strip() for p in routes.split(",") if p.strip()]
		except Exception:
			routes = [p.strip() for p in routes.split(",") if p.strip()]
	out: list[str] = []
	seen: set[str] = set()
	for value in routes or []:
		name = (value or "").strip() if isinstance(value, str) else (str(value or "")).strip()
		if not name or name in seen:
			continue
		seen.add(name)
		out.append(name)
	return out


def _selected_booking_route_snapshots(so_doc, project_doc, route_row_names: list[str]) -> list[dict]:
	wanted = {(n or "").strip() for n in (route_row_names or []) if (n or "").strip()}
	if not wanted:
		return []
	snaps: list[dict] = []
	found: set[str] = set()
	for row in so_doc.get("custom_route_details") or []:
		row_name = (row.get("name") or "").strip()
		if not row_name or row_name not in wanted:
			continue
		route = (row.get("project_route") or row.get("route_master") or "").strip()
		if not route:
			continue
		snaps.append(_snapshot_from_booking_route_row(project_doc, row))
		found.add(row_name)
	missing = wanted - found
	if missing:
		frappe.throw(
			_("Route selection not found on this booking: {0}").format(", ".join(sorted(missing))),
			title=_("Invalid Routes"),
		)
	return snaps


def _booking_route_rows_for_ui(so_doc) -> list[dict]:
	rows = []
	for idx, row in enumerate(so_doc.get("custom_route_details") or []):
		route = (row.get("project_route") or row.get("route_master") or "").strip()
		if not route:
			continue
		rows.append(
			{
				"name": (row.get("name") or "").strip() or f"row-{idx}",
				"project_route": route,
				"route_name": (row.get("route_name") or "").strip(),
				"activity": (row.get("activity") or "").strip(),
				"loading": (row.get("loading") or "").strip(),
				"off_loading": (row.get("off_loading") or "").strip(),
				"diesel_amount": flt(row.get("diesel_amount")),
				"trip_amount": flt(row.get("trip_amount")),
				"km": flt(row.get("km")),
			}
		)
	return rows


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
	vehicle_qty = cint(entry.get("vehicle_qty")) or len(vehicles)
	rate = flt(entry.get("rate"))
	total_amount = flt(entry.get("total_amount"))
	if rate <= 0 and total_amount > 0 and vehicle_qty > 0:
		rate = total_amount / vehicle_qty
	label = (entry.get("name") or item or _("Set")).strip()
	if not item or not vehicles or rate <= 0:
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
		rate = flt(entry.get("rate"))
		if rate <= 0 and divisor > 0:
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


def _find_open_monthly_chargeable(
	vehicle: str,
	*,
	project: str | None = None,
	exclude: str | None = None,
) -> dict | None:
	vehicle = (vehicle or "").strip()
	if not vehicle:
		return None
	params = {
		"vehicle": vehicle,
		"exclude": (exclude or "").strip(),
		"project": (project or "").strip(),
	}
	project_clause = ""
	if params["project"]:
		project_clause = "AND pwb.project = %(project)s"
	rows = frappe.db.sql(
		f"""
		SELECT pwb.name, pwb.project, pwb.status, pwb.start, pwb.end
		FROM `tabProject Waybill` pwb
		INNER JOIN `tabProject` p ON p.name = pwb.project
		WHERE pwb.vehicle = %(vehicle)s
			AND pwb.docstatus < 2
			AND pwb.waybill_type = 'Chargeable'
			AND IFNULL(p.custom_transportation_system, '') = 'Monthly Basic'
			AND IFNULL(pwb.status, '') NOT IN ('Closed', 'Canceled', 'Cancel', 'Delivered', 'Completed')
			AND (%(exclude)s = '' OR pwb.name != %(exclude)s)
			{project_clause}
		ORDER BY pwb.creation DESC
		LIMIT 1
		""",
		params,
		as_dict=True,
	)
	return rows[0] if rows else None


def _has_open_monthly_chargeable(project: str, vehicle: str) -> str | None:
	row = _find_open_monthly_chargeable(vehicle, project=project)
	return row.name if row else None


def _find_monthly_chargeable_same_month(
	project: str,
	vehicle: str,
	start,
	*,
	exclude: str | None = None,
) -> dict | None:
	project = (project or "").strip()
	vehicle = (vehicle or "").strip()
	if not project or not vehicle or not start:
		return None
	start_date = getdate(start)
	rows = frappe.db.sql(
		"""
		SELECT pwb.name, pwb.project, pwb.status, pwb.start, pwb.end
		FROM `tabProject Waybill` pwb
		INNER JOIN `tabProject` p ON p.name = pwb.project
		WHERE pwb.project = %(project)s
			AND pwb.vehicle = %(vehicle)s
			AND pwb.docstatus < 2
			AND pwb.waybill_type = 'Chargeable'
			AND IFNULL(p.custom_transportation_system, '') = 'Monthly Basic'
			AND IFNULL(pwb.status, '') NOT IN ('Canceled', 'Cancel')
			AND DATE_FORMAT(IFNULL(pwb.start, pwb.posting_date), '%%Y-%%m') = DATE_FORMAT(%(start)s, '%%Y-%%m')
			AND (%(exclude)s = '' OR pwb.name != %(exclude)s)
		ORDER BY pwb.creation DESC
		LIMIT 1
		""",
		{
			"project": project,
			"vehicle": vehicle,
			"start": start_date,
			"exclude": (exclude or "").strip(),
		},
		as_dict=True,
	)
	return rows[0] if rows else None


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
		"booking_date": _earliest_project_booking_date(project),
	}


def _sales_order_booking_date(so_doc) -> str:
	if so_doc.meta.has_field("custom_booking_date") and so_doc.get("custom_booking_date"):
		return str(getdate(so_doc.get("custom_booking_date")))
	if so_doc.get("transaction_date"):
		return str(getdate(so_doc.get("transaction_date")))
	return str(getdate(nowdate()))


def _earliest_project_booking_date(project: str) -> str:
	project = (project or "").strip()
	if not project:
		return ""
	project_clause = "`tabSales Order`.project = %(project)s"
	if frappe.get_meta("Sales Order").has_field("custom_booking_project"):
		project_clause = (
			"(`tabSales Order`.project = %(project)s "
			"OR IFNULL(`tabSales Order`.custom_booking_project, '') = %(project)s)"
		)
	booking_expr = "`tabSales Order`.transaction_date"
	if frappe.get_meta("Sales Order").has_field("custom_booking_date"):
		booking_expr = (
			"DATE(IFNULL(`tabSales Order`.custom_booking_date, `tabSales Order`.transaction_date))"
		)
	rows = frappe.db.sql(
		f"""
		SELECT MIN({booking_expr}) AS booking_date
		FROM `tabSales Order`
		WHERE `tabSales Order`.docstatus < 2
			AND {project_clause}
		""",
		{"project": project},
	)
	if rows and rows[0][0]:
		return str(getdate(rows[0][0]))
	return ""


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
		frappe.throw(_("Start and Closing Date are required."))
	assert_monthly_chargeable_dates(start, end)
	start_date = getdate(start)
	end_date = getdate(end)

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

		open_row = _find_open_monthly_chargeable(vehicle)
		if open_row:
			other_project = (open_row.get("project") or "").strip()
			if other_project and other_project != project:
				skipped.append(
					{
						"vehicle": vehicle,
						"reason": "open_other_project",
						"waybill": open_row.get("name"),
						"project": other_project,
					}
				)
			else:
				skipped.append(
					{
						"vehicle": vehicle,
						"reason": "open",
						"waybill": open_row.get("name"),
						"project": other_project or project,
					}
				)
			continue

		same_month = _find_monthly_chargeable_same_month(project, vehicle, start_date)
		if same_month and not can_create_monthly_despite_same_month(project, same_month):
			same_status = (same_month.get("status") or "").strip()
			skipped.append(
				{
					"vehicle": vehicle,
					"reason": (
						"same_month_closed_not_allowed"
						if same_status == "Closed"
						else "same_month"
					),
					"waybill": same_month.get("name"),
					"project": project,
				}
			)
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
	monthly_item = _monthly_contract_item(payload)
	container_default_rates = _normalize_container_default_rates(payload.get("container_default_rates"))

	if transport == "Monthly Basic":
		assigned = set(get_project_custom_assigned_truck_vehicles(doc.name if not doc.is_new() else ""))
		if doc.is_new():
			assigned = {
				(row.vehicle or "").strip()
				for row in (doc.get("custom_assigned_trucks") or [])
				if (row.vehicle or "").strip()
			}

		if monthly_item and not frappe.db.exists("Item", monthly_item):
			frappe.throw(_("Monthly Chargeable item {0} was not found.").format(monthly_item))

		seen_vehicles: set[str] = set()
		for entry in sets:
			entry["item"] = monthly_item
			_assert_monthly_set_ready(entry)
			vehicles = entry.get("vehicles") or []
			for vehicle in vehicles:
				if assigned and vehicle not in assigned:
					frappe.throw(_("Vehicle {0} in monthly set is not on Assigned Trucks.").format(vehicle))
				if vehicle in seen_vehicles:
					frappe.throw(_("Vehicle {0} is in more than one monthly chargeable set.").format(vehicle))
				seen_vehicles.add(vehicle)

		doc.custom_monthly_chargeable_sets = json.dumps(
			{
				"sets": sets,
				"monthly_item": monthly_item,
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

	seen_keys: set[tuple[str, str, str, str]] = set()
	has_complete = False
	for entry in container_rates:
		normalized = _normalize_container_rate_entry(entry)
		route = (normalized.get("route") or "").strip()
		container_type = (normalized.get("container_type") or "").strip()
		trip_category = normalized["trip_category"]
		operation_type = normalized["operation_type"]
		rate = flt(normalized.get("rate"))
		city_1 = (normalized.get("city_1") or "").strip()
		city_2 = (normalized.get("city_2") or "").strip()
		city_3 = (normalized.get("city_3") or "").strip()
		complete = bool(route and container_type and rate > 0)
		if not complete:
			continue
		has_complete = True
		if container_type not in CONTAINER_TYPES:
			frappe.throw(_("Invalid container type {0}.").format(container_type))
		if trip_category != "Additional Service":
			has_city_fields = bool(
				(entry.get("city_1") or "").strip()
				or (entry.get("city_2") or "").strip()
				or (entry.get("city_3") or "").strip()
			)
			if trip_category == "Round Trip" and city_1 and city_2 and city_3:
				_assert_transport_city(city_1, _("City 1"))
				_assert_transport_city(city_2, _("City 2"))
				_assert_transport_city(city_3, _("City 3"))
			elif trip_category != "Round Trip" and city_1 and city_2:
				_assert_transport_city(city_1, _("City 1"))
				_assert_transport_city(city_2, _("City 2"))
			elif has_city_fields:
				if trip_category == "Round Trip":
					frappe.throw(
						_("Round Trip rates need City 1, City 2 and City 3 ({0}).").format(
							route
						)
					)
				frappe.throw(_("One Way rates need City 1 and City 2 ({0}).").format(route))
		key = (trip_category, route, container_type, operation_type)
		if key in seen_keys:
			frappe.throw(
				_(
					"Duplicate contract rate for {0} / {1} / {2} / {3}."
				).format(trip_category, route, container_type, operation_type or _("Any"))
			)
		seen_keys.add(key)
		entry.update(normalized)

	if has_complete:
		for entry in container_rates:
			route = (entry.get("route") or "").strip()
			rate = flt(entry.get("rate"))
			if route and rate > 0:
				_ensure_city_path_item(
					route,
					rate,
					operation_type=entry.get("operation_type"),
				)

	doc.custom_monthly_chargeable_sets = json.dumps(
		{
			"sets": sets,
			"monthly_item": monthly_item,
			"container_item": "",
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
def get_container_chargeable_create_context(
	sales_order: str | None = None,
	city_path: str | None = None,
	trip_category: str | None = None,
	operation_type: str | None = None,
):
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
	city_paths = _priced_city_path_options(project_doc)
	rated_routes = sorted(
		{
			(entry.get("route") or "").strip()
			for entry in city_paths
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

	selected_path = (city_path or "").strip()
	selected_trip = _norm_trip_category(trip_category) if trip_category else ""
	selected_op = _norm_operation_type(operation_type) if operation_type else ""
	selected_opt = None
	if selected_path:
		for opt in city_paths:
			if _norm_route_key(opt.get("route")) != _norm_route_key(selected_path):
				continue
			if selected_trip and opt.get("trip_category") != selected_trip:
				continue
			if selected_op and opt.get("operation_type") != selected_op:
				continue
			selected_opt = opt
			break
		if selected_opt:
			selected_path = (selected_opt.get("route") or selected_path).strip()
			selected_trip = selected_opt.get("trip_category") or selected_trip
			selected_op = selected_opt.get("operation_type") or selected_op

	rated_types = sorted(
		{
			_norm_container_type(entry.get("container_type"))
			for entry in container_rates
			if _norm_container_type(entry.get("container_type"))
			and _norm_trip_category(entry.get("trip_category")) != "Additional Service"
			and (
				not selected_path
				or _norm_route_key(entry.get("route")) == _norm_route_key(selected_path)
			)
			and (not selected_trip or _norm_trip_category(entry.get("trip_category")) == selected_trip)
			and (
				not selected_op
				or _norm_operation_type(entry.get("operation_type")) == selected_op
			)
		}
	)
	containers = []
	skipped_open = 0
	for idx, row in enumerate(so.get("custom_containers") or []):
		number = (row.get("container_number") or row.get("container_no") or "").strip()
		if not number:
			continue
		open_row = _find_open_container_chargeable_on_project(project, number)
		if open_row:
			skipped_open += 1
			continue
		container_type = _norm_container_type(row.get("container_type") or "20DC") or "20DC"
		matched = None
		if selected_path:
			matched = _match_container_rate(
				project_doc,
				selected_path,
				container_type,
				allowed_routes=[selected_path],
				operation_type=selected_op,
				trip_category=selected_trip,
			)
		containers.append(
			{
				"name": (row.get("name") or "").strip() or f"container-{idx}",
				"container_number": number,
				"container_type": container_type,
				"container_weight": cint(row.get("container_weight") or 1000),
				"container_seal": row.get("container_seal") or "",
				"has_rate": bool(matched),
				"matched_rate": flt(matched.get("rate")) if matched else 0,
				"matched_route": (matched.get("route") or "").strip() if matched else "",
				"open_chargeable": "",
				"open_chargeable_booking": "",
			}
		)

	booking_route_rows = _booking_route_rows_for_ui(so)

	return {
		"sales_order": sales_order,
		"project": project,
		"transportation_system": transport,
		"routes": rated_routes,
		"city_paths": city_paths,
		"selected_city_path": selected_opt,
		"auto_route": rated_routes[0] if rated_routes else "",
		"rated_routes": rated_routes,
		"rated_types": rated_types,
		"booking_routes": booking_routes,
		"booking_route_rows": booking_route_rows,
		"containers": containers,
		"skipped_open_chargeable": skipped_open,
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
			and _norm_trip_category(entry.get("trip_category")) != "Additional Service"
		}
	)
	return rated


def _priced_city_path_options(project_doc) -> list[dict]:
	raw = project_doc.get("custom_monthly_chargeable_sets")
	groups: dict[tuple[str, str, str], dict] = {}
	for entry in _parse_container_rate_rows(raw, complete_only=True):
		trip_category = _norm_trip_category(entry.get("trip_category"))
		if trip_category == "Additional Service":
			continue
		route = (entry.get("route") or "").strip()
		operation_type = _norm_operation_type(entry.get("operation_type"))
		if not route:
			continue
		key = (trip_category, route, operation_type)
		if key not in groups:
			groups[key] = {
				"trip_category": trip_category,
				"route": route,
				"operation_type": operation_type,
				"city_1": (entry.get("city_1") or "").strip(),
				"city_2": (entry.get("city_2") or "").strip(),
				"city_3": (entry.get("city_3") or "").strip(),
				"km": flt(entry.get("km")),
				"label": "",
			}
		groups[key]["km"] = max(flt(groups[key].get("km")), flt(entry.get("km")))
	out = []
	for entry in groups.values():
		op = entry["operation_type"] or _("Any")
		entry["label"] = f"{entry['route']} | {entry['trip_category']} | {op}"
		out.append(entry)
	out.sort(
		key=lambda row: (
			row.get("trip_category") or "",
			row.get("route") or "",
			row.get("operation_type") or "",
		)
	)
	return out


@frappe.whitelist()
def create_container_chargeable_waybills(
	sales_order: str | None = None,
	city_path: str | None = None,
	containers=None,
	submit: int | str | None = 0,
	trip_category: str | None = None,
	operation_type: str | None = None,
	update_path_price: int | str | None = 0,
	**_kwargs,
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
	if not _has_chargeable_route_table():
		frappe.throw(
			_("nonChargeable Routes table is missing. Run migrate, then try again."),
			title=_("Schema Missing"),
		)

	project_doc = frappe.get_doc("Project", project)
	city_path = (city_path or "").strip()
	if not city_path:
		frappe.throw(_("Select the city path from the contract."))

	selected_trip = _norm_trip_category(trip_category) if trip_category else ""
	selected_op = _norm_operation_type(operation_type) if operation_type else ""
	priced_options = _priced_city_path_options(project_doc)
	if not priced_options:
		frappe.throw(_("Add city rates on the Project contract first."))
	match_opt = None
	for opt in priced_options:
		if _norm_route_key(opt.get("route")) != _norm_route_key(city_path):
			continue
		if selected_trip and opt.get("trip_category") != selected_trip:
			continue
		if selected_op and opt.get("operation_type") != selected_op:
			continue
		match_opt = opt
		break
	if not match_opt:
		frappe.throw(_("Selected city path is not on this project's contract rates."))
	city_path = (match_opt.get("route") or city_path).strip()
	selected_trip = match_opt.get("trip_category") or selected_trip or DEFAULT_TRIP_CATEGORY
	selected_op = match_opt.get("operation_type") or selected_op

	customer = (so.customer or project_doc.customer or "").strip()
	company = (so.company or project_doc.company or "").strip()
	if not customer:
		frappe.throw(_("Set Customer on the booking or project first."))
	if not company:
		frappe.throw(_("Set Company on the booking or project first."))

	selected = _parse_vehicle_list(containers)
	if not selected:
		frappe.throw(_("Select at least one container."))

	created: list[str] = []
	updated: list[dict] = []
	skipped: list[dict] = []
	do_submit = int(submit or 0)
	do_update_price = int(update_path_price or 0)

	for container_number in selected:
		booking_container = _booking_container_row(so, container_number)
		if not booking_container:
			skipped.append({"container": container_number, "reason": "not_on_booking", "waybill": None})
			continue

		container_type = _norm_container_type(booking_container.get("container_type") or "20DC") or "20DC"
		booking_op = selected_op
		if not booking_op and so.meta.has_field("custom_operation_type"):
			booking_op = so.get("custom_operation_type") or ""
		matched = _match_container_rate(
			project_doc,
			city_path,
			container_type,
			allowed_routes=[city_path],
			operation_type=booking_op,
			trip_category=selected_trip,
		)
		matched_rates = [matched] if matched else []

		if not matched_rates:
			priced = sorted(
				{
					_norm_container_type(entry.get("container_type"))
					for entry in _parse_container_rate_rows(
						project_doc.get("custom_monthly_chargeable_sets"),
						complete_only=True,
					)
					if _norm_container_type(entry.get("container_type"))
					and _norm_route_key(entry.get("route")) == _norm_route_key(city_path)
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

		container_no = _exact_container_number(
			booking_container.get("container_number")
			or booking_container.get("container_no")
			or container_number
		)

		open_row = _find_open_container_chargeable_on_project(project, container_no)
		open_name = (open_row.get("name") or "").strip() if open_row else ""
		if open_name:
			skipped.append(
				{
					"container": container_no,
					"reason": "already_open",
					"waybill": open_name,
				}
			)
			continue

		booking_route_snaps = _all_booking_route_snaps_for_container(
			so, project_doc, container_no
		)

		doc = frappe.new_doc("Project Waybill")
		doc.project = project
		doc.customer = customer
		doc.company = company
		doc.waybill_type = "Chargeable"
		doc.status = "Open"
		doc.booking_number = sales_order
		booking_date = _sales_order_booking_date(so)
		doc.posting_date = booking_date
		if doc.meta.has_field("start"):
			doc.start = booking_date
		if so.meta.has_field("custom_order_number_or_cro_number") and doc.meta.has_field("customer_po"):
			doc.customer_po = so.get("custom_order_number_or_cro_number") or ""
		if so.meta.has_field("custom_operation_type") and doc.meta.has_field("operation_type"):
			op = (so.get("custom_operation_type") or "").strip()
			doc.operation_type = op.upper() if op else None

		_merge_route_snaps_into_waybill(doc, booking_route_snaps)

		if not _has_cm_pricing_table(doc):
			frappe.throw(
				_("Container Pricing table is missing. Run migrate, then try again."),
				title=_("Schema Missing"),
			)
		doc.append(
			CM_PRICING_TABLE,
			_cm_pricing_payload(
				item=(matched_rates[0].get("item") or "") if matched_rates else "",
				rate=flt(matched_rates[0].get("rate")) if matched_rates else 0,
				container_number=container_no,
				container_type=container_type,
				city_path=city_path,
				trip_category=selected_trip,
				operation_type=selected_op
				or _norm_operation_type(
					(matched_rates[0].get("operation_type") if matched_rates else "") or ""
				),
				source_waybills=[],
			),
		)
		_sync_chargeable_route_completion_from_trips(doc)
		source_names = _source_waybill_names_from_doc(doc)
		if _has_cm_pricing_table(doc) and doc.get(CM_PRICING_TABLE):
			first_price = doc.get(CM_PRICING_TABLE)[0]
			outsource = _resolve_outsource_cost_for_city_path(
				city_path=city_path,
				trip_category=selected_trip,
				operation_type=selected_op
				or _norm_operation_type(first_price.get("operation_type") or ""),
				source_waybills=source_names,
			)
			first_price.outsource_cost = flt(outsource.get("outsource_cost"))
			first_price.transporter = (outsource.get("transporter") or "").strip()
		for rate_row in matched_rates[1:]:
			doc.append(
				CM_PRICING_TABLE,
				_cm_pricing_payload(
					item=rate_row.get("item") or "",
					rate=flt(rate_row.get("rate")),
					container_number=container_no,
					container_type=container_type,
					city_path=city_path,
					trip_category=selected_trip,
					operation_type=selected_op
					or _norm_operation_type(rate_row.get("operation_type") or ""),
					source_waybills=source_names,
				),
			)

		doc.flags.ignore_mandatory = True
		doc.insert(ignore_mandatory=True)
		if do_submit:
			doc.flags.ignore_mandatory = True
			doc.submit()
		created.append(doc.name)

	return {
		"created": created,
		"updated": updated,
		"skipped": skipped,
		"route": city_path,
		"trip_category": selected_trip,
		"operation_type": selected_op,
		"submitted": bool(do_submit),
		"update_path_price": bool(do_update_price),
	}


def _assert_cm_chargeable_waybill(doc) -> None:
	if not is_container_movement_chargeable_waybill(doc):
		frappe.throw(
			_("Check / Update Routes is only for Container Movement chargeable waybills."),
			title=_("Unsupported Waybill"),
		)


def _waybill_monthly_container_numbers(doc) -> list[str]:
	out: list[str] = []
	seen: set[str] = set()
	for row in _cm_pricing_rows(doc):
		number = (row.get("container_number") or "").strip()
		key = number.upper()
		if not number or key in seen:
			continue
		seen.add(key)
		out.append(number)
	return out


def _booking_route_preview(so_doc) -> list[dict]:
	preview = []
	for row in so_doc.get("custom_route_details") or []:
		route = (row.get("project_route") or row.get("route_master") or "").strip()
		if not route:
			continue
		preview.append(
			{
				"route": route,
				"route_name": (row.get("route_name") or "").strip(),
				"activity": (row.get("activity") or "").strip(),
				"loading": (row.get("loading") or "").strip(),
				"off_loading": (row.get("off_loading") or "").strip(),
			}
		)
	return preview


def _booking_operation_type(so_doc) -> str:
	if so_doc.meta.has_field("custom_operation_type"):
		return _norm_operation_type(so_doc.get("custom_operation_type") or "")
	return ""


def _find_sibling_bookings_for_containers(
	project: str,
	containers: list[str],
	exclude_booking: str,
) -> list[dict]:
	project = (project or "").strip()
	exclude_booking = (exclude_booking or "").strip()
	wanted = {(c or "").strip().upper() for c in containers if (c or "").strip()}
	if not project or not wanted:
		return []

	project_clause = "`tabSales Order`.project = %(project)s"
	if frappe.get_meta("Sales Order").has_field("custom_booking_project"):
		project_clause = (
			"(`tabSales Order`.project = %(project)s "
			"OR IFNULL(`tabSales Order`.custom_booking_project, '') = %(project)s)"
		)

	op_select = "'' AS operation_type"
	if frappe.get_meta("Sales Order").has_field("custom_operation_type"):
		op_select = "IFNULL(`tabSales Order`.custom_operation_type, '') AS operation_type"

	rows = frappe.db.sql(
		f"""
		SELECT
			`tabSales Order`.name AS booking,
			{op_select},
			IFNULL(`tabBooking Container`.container_number, '') AS container_number
		FROM `tabSales Order`
		INNER JOIN `tabBooking Container`
			ON `tabBooking Container`.parent = `tabSales Order`.name
			AND `tabBooking Container`.parenttype = 'Sales Order'
		WHERE `tabSales Order`.docstatus < 2
			AND {project_clause}
			AND `tabSales Order`.name != %(exclude)s
		""",
		{"project": project, "exclude": exclude_booking or ""},
		as_dict=True,
	)

	by_booking: dict[str, dict] = {}
	for row in rows:
		number = (row.get("container_number") or "").strip()
		if not number or number.upper() not in wanted:
			continue
		booking = (row.get("booking") or "").strip()
		if not booking:
			continue
		entry = by_booking.setdefault(
			booking,
			{
				"booking": booking,
				"operation_type": _norm_operation_type(row.get("operation_type") or ""),
				"containers": [],
				"routes": [],
			},
		)
		if number not in entry["containers"]:
			entry["containers"].append(number)

	siblings = []
	for booking, entry in by_booking.items():
		if _booking_has_chargeable_for_containers(project, booking, entry.get("containers") or []):
			continue
		so = frappe.get_doc("Sales Order", booking)
		entry["operation_type"] = _booking_operation_type(so) or entry["operation_type"]
		entry["routes"] = _booking_route_preview(so)
		siblings.append(entry)
	siblings.sort(key=lambda row: row.get("booking") or "")
	return siblings


def _apply_booking_routes_to_waybill(doc, so_doc, project_doc) -> list[dict]:
	booking_routes = _booking_route_names(so_doc)
	route_snaps = (
		[_booking_route_snapshot(so_doc, project_doc, name) for name in booking_routes]
		if booking_routes
		else []
	)
	doc.set("route_details", [])
	for snap in route_snaps:
		doc.append("route_details", dict(snap))

	if route_snaps:
		first_snap = route_snaps[0]
		last_snap = route_snaps[-1]
		if doc.meta.has_field("loading_location"):
			doc.loading_location = first_snap.get("loading") or ""
		if doc.meta.has_field("delivery_location"):
			doc.delivery_location = last_snap.get("off_loading") or ""
		if doc.meta.has_field("total_trip_km"):
			doc.total_trip_km = sum(flt(row.get("km")) for row in route_snaps)
		if doc.meta.has_field("total_diesel_cost"):
			doc.total_diesel_cost = sum(flt(row.get("diesel_amount")) for row in route_snaps)
		if doc.meta.has_field("total_trip_amount"):
			doc.total_trip_amount = sum(flt(row.get("trip_amount")) for row in route_snaps)
		if doc.meta.has_field("legs"):
			doc.legs = len(route_snaps)
	else:
		if doc.meta.has_field("total_trip_km"):
			doc.total_trip_km = 0
		if doc.meta.has_field("legs"):
			doc.legs = 0
	return route_snaps


def _trip_route_preview_for_containers(
	project: str,
	containers: list[str],
	*,
	exclude_chargeable: str | None = None,
) -> list[dict]:
	preview = []
	seen = set()
	for container in containers or []:
		for snap in _trip_waybill_route_snapshots_for_container(
			project,
			container,
			exclude_chargeable=exclude_chargeable,
		):
			key = _route_detail_key(snap)
			if key in seen:
				continue
			seen.add(key)
			preview.append(
				{
					"route": snap.get("route") or "",
					"route_name": snap.get("route") or "",
					"route_type": snap.get("route_type") or "",
					"activity": snap.get("activity") or "",
					"loading": snap.get("loading") or "",
					"off_loading": snap.get("off_loading") or "",
					"container": container,
					"source_waybill": snap.get("source_waybill") or "",
				}
			)
	return preview


def _chargeable_routes_preview(doc) -> list[dict]:
	rows = []
	has_completed = _chargeable_route_meta_has("completed")
	has_container = _chargeable_route_meta_has("container_number")
	for row in doc.get(CHARGEABLE_ROUTE_TABLE) or []:
		route = (row.get("route") or "").strip()
		if not route:
			continue
		payload = {
			"route": route,
			"route_name": route,
			"route_type": (row.get("route_type") or "").strip(),
			"activity": (row.get("activity") or "").strip(),
			"loading": (row.get("loading") or "").strip(),
			"off_loading": (row.get("off_loading") or "").strip(),
			"source_waybill": (row.get("source_waybill") or "").strip(),
		}
		if has_container:
			payload["container_number"] = _exact_container_number(
				row.get("container_number") or ""
			)
		if has_completed:
			payload["completed"] = 1 if cint(row.get("completed")) else 0
		else:
			payload["completed"] = 1 if payload["source_waybill"] else 0
		rows.append(payload)
	return rows


def _missing_booking_routes_for_chargeable(doc) -> list[dict]:
	so_doc, project_doc = _booking_docs_for_chargeable(doc)
	if not so_doc or not project_doc:
		return []
	containers = _waybill_monthly_container_numbers(doc)
	use_container_key = _chargeable_route_meta_has("container_number")
	existing = {
		(
			_route_detail_container_key(row)
			if use_container_key
			else _route_detail_key(row)
		)
		for row in (doc.get(CHARGEABLE_ROUTE_TABLE) or [])
	}
	missing = []
	for container in containers:
		for snap in _all_booking_route_snaps_for_container(so_doc, project_doc, container):
			key = (
				_route_detail_container_key(snap)
				if use_container_key
				else _route_detail_key(snap)
			)
			if key in existing:
				continue
			missing.append(
				{
					"route": snap.get("route") or snap.get("route_master") or "",
					"route_name": snap.get("route_name")
					or snap.get("route")
					or snap.get("route_master")
					or "",
					"route_type": snap.get("route_type") or "",
					"activity": snap.get("activity") or "",
					"loading": snap.get("loading") or "",
					"off_loading": snap.get("off_loading") or "",
					"container_number": container,
					"completed": 0,
					"source_waybill": "",
				}
			)
			existing.add(key)
	return missing


@frappe.whitelist()
def get_cm_chargeable_route_check(waybill: str | None = None):
	waybill = (waybill or "").strip()
	if not waybill:
		frappe.throw(_("Project Waybill is required."))
	if not frappe.db.exists("Project Waybill", waybill):
		frappe.throw(_("Project Waybill {0} was not found.").format(waybill))

	doc = frappe.get_doc("Project Waybill", waybill)
	_assert_cm_chargeable_waybill(doc)
	if not _has_chargeable_route_table(doc):
		frappe.throw(
			_("nonChargeable Routes table is missing. Run migrate, then try again."),
			title=_("Schema Missing"),
		)

	containers = _waybill_monthly_container_numbers(doc)
	if not containers:
		frappe.throw(
			_("Add container number(s) on Pricing for Container Movements first."),
			title=_("Missing Container"),
		)

	project = (doc.get("project") or "").strip()
	booking = (doc.get("booking_number") or "").strip()
	current_routes = _chargeable_routes_preview(doc)
	missing_booking = _missing_booking_routes_for_chargeable(doc)
	completed_routes = [row for row in current_routes if cint(row.get("completed"))]
	incomplete = [row for row in current_routes if not cint(row.get("completed"))]

	use_container_key = _chargeable_route_meta_has("container_number")
	delivered_by_key: dict[str, dict] = {}
	for container in containers:
		for snap in _delivered_trip_route_snaps_for_container(
			project,
			container,
			exclude_chargeable=doc.name,
		):
			key = (
				_route_detail_container_key(snap)
				if use_container_key
				else _route_detail_key(snap)
			)
			delivered_by_key.setdefault(key, snap)

	def _match_delivered(row) -> dict | None:
		row_route_key = _route_detail_key(row)
		row_container = _exact_container_number(row.get("container_number") or "")
		full_key = (
			_route_detail_container_key(row) if use_container_key else row_route_key
		)
		match = delivered_by_key.get(full_key)
		if match:
			return match
		for snap in delivered_by_key.values():
			if _route_detail_key(snap) != row_route_key:
				continue
			snap_container = _exact_container_number(snap.get("container_number") or "")
			if row_container and snap_container and row_container != snap_container:
				continue
			return snap
		return None

	completable = []
	still_pending = []
	for row in incomplete:
		match = _match_delivered(row)
		if not match:
			still_pending.append(row)
			continue
		completable.append(
			{
				**row,
				"source_waybill": match.get("source_waybill") or "",
				"completed": 1,
			}
		)

	extra_delivered = []
	existing_keys = {
		(
			_route_detail_container_key(row)
			if use_container_key
			else _route_detail_key(row)
		)
		for row in current_routes
	}
	for key, snap in delivered_by_key.items():
		if key in existing_keys:
			continue
		extra_delivered.append(
			{
				"route": snap.get("route") or "",
				"route_name": snap.get("route") or "",
				"route_type": snap.get("route_type") or "",
				"activity": snap.get("activity") or "",
				"loading": snap.get("loading") or "",
				"off_loading": snap.get("off_loading") or "",
				"container_number": snap.get("container_number") or "",
				"source_waybill": snap.get("source_waybill") or "",
				"completed": 1,
			}
		)

	can_update = bool(missing_booking or completable or extra_delivered)
	return {
		"waybill": doc.name,
		"project": project,
		"booking": booking,
		"containers": containers,
		"current_routes": current_routes,
		"completed_routes": completed_routes,
		"incomplete_routes": incomplete,
		"pending_routes": still_pending,
		"completable_routes": completable,
		"missing_booking_routes": missing_booking,
		"extra_delivered_routes": extra_delivered,
		"missing_routes": missing_booking + completable + extra_delivered,
		"can_update": can_update,
		"all_completed": bool(current_routes)
		and not incomplete
		and not missing_booking,
		"siblings": [],
	}


@frappe.whitelist()
def update_cm_chargeable_routes_from_booking(waybill: str | None = None):
	waybill = (waybill or "").strip()
	if not waybill:
		frappe.throw(_("Project Waybill is required."))
	if not frappe.db.exists("Project Waybill", waybill):
		frappe.throw(_("Project Waybill {0} was not found.").format(waybill))

	doc = frappe.get_doc("Project Waybill", waybill)
	_assert_cm_chargeable_waybill(doc)
	if (doc.get("status") or "").strip() == "Closed":
		frappe.throw(
			_("Closed chargeable Project Waybills cannot be edited."),
			title=_("Closed"),
		)
	if not _has_chargeable_route_table(doc):
		frappe.throw(
			_("nonChargeable Routes table is missing. Run migrate, then try again."),
			title=_("Schema Missing"),
		)

	containers = _waybill_monthly_container_numbers(doc)
	if not containers:
		frappe.throw(
			_("Add container number(s) on Pricing for Container Movements first."),
			title=_("Missing Container"),
		)

	seeded = _ensure_booking_routes_on_chargeable(doc)
	sync_result = _sync_chargeable_route_completion_from_trips(doc)
	completed = cint(sync_result.get("completed"))
	added_extra = cint(sync_result.get("added"))
	cost_changed = _refresh_cm_pricing_outsource_costs(doc)
	changed = seeded + completed + added_extra + (1 if cost_changed else 0)
	if not changed:
		frappe.throw(
			_(
				"No completed-route updates available for container(s) {0}. "
				"Deliver matching trip Project Waybill(s) first."
			).format(", ".join(containers)),
			title=_("No Update Needed"),
		)

	doc.flags.ignore_mandatory = True
	doc.save()

	routes = _chargeable_routes_preview(doc)
	still_pending = [row for row in routes if not cint(row.get("completed"))]
	return {
		"waybill": doc.name,
		"booking": (doc.get("booking_number") or "").strip(),
		"route_count": seeded + added_extra,
		"routes_completed": completed,
		"booking_routes_added": seeded,
		"outsource_cost_updated": bool(cost_changed),
		"pending_count": len(still_pending),
		"routes": routes,
		"siblings": [],
	}


def _normalize_waybill_name_list(waybills) -> list[str]:
	if isinstance(waybills, str):
		try:
			waybills = json.loads(waybills)
		except Exception:
			waybills = [w.strip() for w in waybills.split(",") if w.strip()]
	names = []
	seen = set()
	for name in waybills or []:
		name = (name or "").strip()
		if not name or name in seen:
			continue
		seen.add(name)
		names.append(name)
	return names


def _chargeable_kind(doc) -> str:
	if is_monthly_chargeable_waybill(doc):
		return "Monthly Basic"
	if is_container_movement_chargeable_waybill(doc):
		return "Container Movement"
	return ""


def _chargeable_skip_reason(doc) -> str | None:
	if not frappe.db.exists("Project Waybill", doc.name if hasattr(doc, "name") else doc):
		return _("not found")
	if cint(doc.docstatus) != 1:
		return _("not submitted")
	if (doc.get("waybill_type") or "").strip() != "Chargeable":
		return _("not chargeable")
	status = (doc.get("status") or "").strip()
	if status in {"Canceled", "Cancel"}:
		return _("canceled")
	if status != "Closed":
		return _("not closed")
	if (doc.get("invoicing_status") or "").strip() == "Invoiced":
		return _("already invoiced")
	existing_si = (doc.get("sales_invoice") or "").strip()
	if existing_si and frappe.db.exists("Sales Invoice", existing_si):
		si_status = frappe.db.get_value("Sales Invoice", existing_si, "docstatus")
		if cint(si_status) < 2:
			return _("already linked to {0}").format(existing_si)
	if not (doc.get("customer") or "").strip():
		return _("missing customer")
	if not (doc.get("company") or "").strip():
		return _("missing company")
	kind = _chargeable_kind(doc)
	if not kind:
		return _("unsupported chargeable type")
	if kind == "Monthly Basic" and not (doc.get("vehicle") or "").strip():
		return _("missing vehicle")
	has_price = False
	pricing_rows = (
		_cm_pricing_rows(doc) if kind == "Container Movement" else (doc.get("monthly_items") or [])
	)
	for row in pricing_rows:
		if (row.get("item") or "").strip() and flt(row.get("rate")) > 0:
			has_price = True
			break
	if not has_price:
		return _("no priced items")
	return None


def _assert_chargeable_invoiceable(doc) -> None:
	reason = _chargeable_skip_reason(doc)
	if not reason:
		return
	frappe.throw(
		_("Project Waybill {0}: {1}.").format(doc.name, reason),
		title=_("Cannot Invoice"),
	)


def _chargeable_invoice_item_rows(doc, *, require_rows: bool = True) -> list[dict]:
	rows = []
	booking = (doc.get("booking_number") or "").strip()
	wb_label = f"{doc.name} ({booking})" if booking else doc.name
	sales_order = booking if booking and frappe.db.exists("Sales Order", booking) else ""
	vehicle = (doc.get("vehicle") or "").strip()
	pricing_rows = (
		_cm_pricing_rows(doc)
		if _chargeable_kind(doc) == "Container Movement"
		else (doc.get("monthly_items") or [])
	)
	for row in pricing_rows:
		item = (row.get("item") or "").strip()
		rate = flt(row.get("rate"))
		if not item or rate <= 0:
			continue
		if not frappe.db.exists("Item", item):
			frappe.throw(_("Item {0} was not found.").format(item))
		uom = frappe.db.get_value("Item", item, "stock_uom") or "Nos"
		container = (row.get("container_number") or "").strip()
		container_type = (row.get("container_type") or "").strip()
		parts = [container, container_type]
		extra = " / ".join([p for p in parts if p])
		description = item
		if extra:
			description = f"{item} ({extra})"
		rows.append(
			{
				"item_code": item,
				"qty": 1,
				"rate": rate,
				"uom": uom,
				"description": description,
				"custom_waybills": wb_label,
				"sales_order": sales_order,
				"vehicle": vehicle,
				"waybill": doc.name,
			}
		)
	if require_rows and not rows:
		frappe.throw(
			_("Add priced items on Pricing / Monthly Items before creating an invoice."),
			title=_("No Invoice Items"),
		)
	return rows


def _merge_chargeable_invoice_item_rows(docs: list) -> list[dict]:
	merged: dict[tuple, dict] = {}
	order: list[tuple] = []
	for doc in docs:
		for row in _chargeable_invoice_item_rows(doc, require_rows=True):
			key = (
				row["item_code"],
				flt(row["rate"]),
				(row.get("vehicle") or "").strip(),
				(row.get("sales_order") or "").strip(),
			)
			if key not in merged:
				merged[key] = {
					"item_code": row["item_code"],
					"qty": flt(row["qty"]),
					"rate": flt(row["rate"]),
					"uom": row["uom"],
					"description": row["description"],
					"custom_waybills": row["custom_waybills"],
					"sales_order": row.get("sales_order") or "",
					"vehicle": row.get("vehicle") or "",
					"waybills": [row["waybill"]],
				}
				order.append(key)
				continue
			entry = merged[key]
			entry["qty"] = flt(entry["qty"]) + flt(row["qty"])
			labels = [p.strip() for p in (entry.get("custom_waybills") or "").split(",") if p.strip()]
			if row["custom_waybills"] not in labels:
				labels.append(row["custom_waybills"])
			entry["custom_waybills"] = ", ".join(labels)
			if row["waybill"] not in entry["waybills"]:
				entry["waybills"].append(row["waybill"])
	return [merged[key] for key in order]


def _classify_chargeable_invoice_waybills(names: list[str]) -> dict:
	eligible = []
	skipped = []
	kinds = set()
	customers = set()
	companies = set()
	projects = set()

	for name in names:
		if not frappe.db.exists("Project Waybill", name):
			skipped.append({"waybill": name, "reason": _("not found")})
			continue
		doc = frappe.get_doc("Project Waybill", name)
		reason = _chargeable_skip_reason(doc)
		if reason:
			skipped.append(
				{
					"waybill": doc.name,
					"reason": reason,
					"sales_invoice": (doc.get("sales_invoice") or "").strip(),
				}
			)
			continue
		kind = _chargeable_kind(doc)
		kinds.add(kind)
		customers.add((doc.get("customer") or "").strip())
		companies.add((doc.get("company") or "").strip())
		projects.add((doc.get("project") or "").strip())
		eligible.append(doc)

	return {
		"eligible": eligible,
		"skipped": skipped,
		"kinds": kinds,
		"customers": customers,
		"companies": companies,
		"projects": projects,
	}


@frappe.whitelist()
def preview_chargeable_waybill_sales_invoice(waybills=None, waybill: str | None = None):
	names = _normalize_waybill_name_list(waybills)
	if waybill:
		name = (waybill or "").strip()
		if name and name not in names:
			names.append(name)
	if not names:
		frappe.throw(_("Select at least one Project Waybill."))

	classified = _classify_chargeable_invoice_waybills(names)
	eligible = classified["eligible"]
	skipped = classified["skipped"]
	kinds = classified["kinds"]

	if len(kinds) > 1:
		frappe.throw(
			_("Select only one chargeable type (Monthly Basic or Container Movement)."),
			title=_("Mixed Types"),
		)
	if len(classified["customers"] - {""}) > 1:
		frappe.throw(
			_("Selected chargeable waybills belong to multiple customers."),
			title=_("Customer Mismatch"),
		)
	if len(classified["companies"] - {""}) > 1:
		frappe.throw(
			_("Selected chargeable waybills belong to multiple companies."),
			title=_("Company Mismatch"),
		)

	item_preview = []
	if eligible:
		for row in _merge_chargeable_invoice_item_rows(eligible):
			item_preview.append(
				{
					"item_code": row["item_code"],
					"qty": row["qty"],
					"rate": row["rate"],
					"custom_waybills": row["custom_waybills"],
					"vehicle": row.get("vehicle") or "",
					"sales_order": row.get("sales_order") or "",
				}
			)

	undelivered = _undelivered_source_waybills(_source_waybill_names_from_docs(eligible))
	incomplete_routes = []
	for doc in eligible:
		if is_container_movement_chargeable_waybill(doc):
			for row in _missing_cm_routes_for_chargeable(doc):
				incomplete_routes.append(
					{
						**row,
						"waybill": doc.name,
					}
				)

	return {
		"chargeable_type": next(iter(kinds)) if kinds else "",
		"eligible": [{"waybill": d.name, "vehicle": (d.get("vehicle") or "").strip()} for d in eligible],
		"skipped": skipped,
		"items": item_preview,
		"customer": next(iter(classified["customers"] - {""}), ""),
		"company": next(iter(classified["companies"] - {""}), ""),
		"project": next(iter(classified["projects"] - {""}), ""),
		"undelivered_source_waybills": undelivered,
		"incomplete_routes": incomplete_routes,
		"can_create": bool(eligible),
	}


@frappe.whitelist()
def check_chargeable_source_waybills_delivered(waybill: str | None = None, waybills=None):
	names = _normalize_waybill_name_list(waybills)
	if waybill:
		name = (waybill or "").strip()
		if name and name not in names:
			names.insert(0, name)
	if not names:
		frappe.throw(_("Project Waybill is required."))

	docs = []
	for name in names:
		if not frappe.db.exists("Project Waybill", name):
			continue
		docs.append(frappe.get_doc("Project Waybill", name))

	undelivered = _undelivered_source_waybills(_source_waybill_names_from_docs(docs))
	incomplete_routes = []
	for doc in docs:
		if is_container_movement_chargeable_waybill(doc):
			for row in _missing_cm_routes_for_chargeable(doc):
				incomplete_routes.append(
					{
						**row,
						"waybill": doc.name,
					}
				)
	return {
		"ok": not undelivered,
		"undelivered_source_waybills": undelivered,
		"incomplete_routes": incomplete_routes,
	}


@frappe.whitelist()
def create_chargeable_waybill_sales_invoice(
	waybill: str | None = None,
	waybills=None,
):
	names = _normalize_waybill_name_list(waybills)
	if waybill:
		name = (waybill or "").strip()
		if name and name not in names:
			names.insert(0, name)
	if not names:
		frappe.throw(_("Project Waybill is required."))

	classified = _classify_chargeable_invoice_waybills(names)
	eligible = classified["eligible"]
	skipped = classified["skipped"]
	kinds = classified["kinds"]

	if len(kinds) > 1:
		frappe.throw(
			_("Select only one chargeable type (Monthly Basic or Container Movement)."),
			title=_("Mixed Types"),
		)
	if len(classified["customers"] - {""}) > 1:
		frappe.throw(
			_("Selected chargeable waybills belong to multiple customers."),
			title=_("Customer Mismatch"),
		)
	if len(classified["companies"] - {""}) > 1:
		frappe.throw(
			_("Selected chargeable waybills belong to multiple companies."),
			title=_("Company Mismatch"),
		)
	if not eligible:
		frappe.throw(
			_("No eligible chargeable waybills to invoice. Already invoiced or invalid rows were skipped."),
			title=_("Nothing To Invoice"),
		)

	item_rows = _merge_chargeable_invoice_item_rows(eligible)
	from fleeto.api.trip_expense import _get_vehicle_dimension_field

	vehicle_field = _get_vehicle_dimension_field()
	vehicles = {(d.get("vehicle") or "").strip() for d in eligible if (d.get("vehicle") or "").strip()}
	if any(_chargeable_kind(d) == "Monthly Basic" for d in eligible):
		if not vehicle_field:
			frappe.throw(
				_("Accounting Dimension for Vehicle is not configured."),
				title=_("Missing Accounting Dimension"),
			)
		if vehicle_field and not frappe.get_meta("Sales Invoice Item").has_field(vehicle_field):
			frappe.throw(
				_("Sales Invoice Item is missing accounting dimension field {0}.").format(
					vehicle_field
				),
				title=_("Missing Accounting Dimension"),
			)

	first = eligible[0]
	si = frappe.new_doc("Sales Invoice")
	si.customer = (first.get("customer") or "").strip()
	si.company = (first.get("company") or "").strip()
	project = next(iter(classified["projects"] - {""}), "")
	if project:
		si.project = project
	si.posting_date = nowdate()
	header_vehicle = next(iter(vehicles)) if len(vehicles) == 1 else ""
	if header_vehicle and vehicle_field and si.meta.has_field(vehicle_field):
		si.set(vehicle_field, header_vehicle)

	for row in item_rows:
		item_row = {
			"item_code": row["item_code"],
			"qty": row["qty"],
			"rate": row["rate"],
			"price_list_rate": row["rate"],
			"uom": row["uom"],
			"description": row["description"],
			"custom_waybills": row["custom_waybills"],
		}
		if row.get("sales_order"):
			item_row["sales_order"] = row["sales_order"]
		row_vehicle = (row.get("vehicle") or "").strip()
		if row_vehicle and vehicle_field:
			item_row[vehicle_field] = row_vehicle
		si.append("items", item_row)

	si.set_missing_values()
	si.calculate_taxes_and_totals()
	if vehicle_field:
		if header_vehicle and si.meta.has_field(vehicle_field):
			si.set(vehicle_field, header_vehicle)
		item_meta = frappe.get_meta("Sales Invoice Item")
		for idx, row in enumerate(si.get("items") or []):
			row_vehicle = (item_rows[idx].get("vehicle") or "").strip() if idx < len(item_rows) else ""
			if row_vehicle and item_meta.has_field(vehicle_field):
				row.set(vehicle_field, row_vehicle)
	si.insert()

	linked = []
	for doc in eligible:
		if doc.meta.has_field("sales_invoice"):
			frappe.db.set_value(
				"Project Waybill",
				doc.name,
				"sales_invoice",
				si.name,
				update_modified=True,
			)
		linked.append(doc.name)

	return {
		"sales_invoice": si.name,
		"waybills": linked,
		"waybill": linked[0] if linked else "",
		"skipped": skipped,
		"item_count": len(item_rows),
		"chargeable_type": next(iter(kinds)) if kinds else "",
	}


