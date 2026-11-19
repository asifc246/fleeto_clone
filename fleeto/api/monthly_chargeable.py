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


def _loads_monthly_sets_payload(raw) -> list:
	if raw is None or raw == "":
		return []
	if isinstance(raw, str):
		raw = raw.strip()
		if not raw:
			return []
		try:
			raw = json.loads(raw)
		except Exception:
			return []
	if isinstance(raw, dict):
		raw = raw.get("sets") or []
	return raw if isinstance(raw, list) else []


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

	sets = _parse_monthly_sets(doc.get("custom_monthly_chargeable_sets"), complete_only=False)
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

	doc.custom_monthly_chargeable_sets = json.dumps({"sets": sets}, ensure_ascii=False)
	if doc.meta.has_field("custom_monthly_chargeable_items"):
		sync_monthly_chargeable_items_from_sets(doc)
