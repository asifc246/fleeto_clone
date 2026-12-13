import frappe
from frappe import _
from frappe.utils import now_datetime

from fleeto.fleeto.doctype.container_stay_tariff.container_stay_tariff import (
	find_stay_tariff,
	get_out_stay_tariff_date,
	throw_missing_stay_tariff,
)
from fleeto.fleeto.doctype.transport_location.transport_location import (
	get_own_yard_warehouse,
	is_own_yard_warehouse,
)

STATUS_EIR_MAP = {
	"Leave": "OUT",
	"Delivered": "IN",
}


def auto_create_eirs_for_waybill(way_bill, status: str, remarks: str | None = None) -> list[str]:
	gate_pass_type = STATUS_EIR_MAP.get((status or "").strip())
	if not gate_pass_type:
		return []

	containers = [
		row for row in (way_bill.get("containers") or []) if (row.get("container_number") or "").strip()
	]
	if not containers:
		return []

	route_warehouse = get_own_yard_warehouse(_resolve_location_for_status(way_bill, status))
	eir_remarks = (remarks or "").strip() or None

	pending = []
	for row in containers:
		container_number = (row.get("container_number") or "").strip()
		container_type = (row.get("container_type") or "").strip()
		if not container_type:
			frappe.throw(
				_("Container Type is required for container {0} before creating EIR.").format(
					container_number
				)
			)

		if _eir_already_exists(way_bill.name, container_number, gate_pass_type):
			continue

		warehouse = _resolve_warehouse_for_container(gate_pass_type, container_number, route_warehouse)
		if not warehouse:
			continue

		if gate_pass_type == "OUT":
			_assert_stay_tariff_available(way_bill, container_number, container_type, warehouse)

		pending.append(
			{
				"container_number": container_number,
				"container_type": container_type,
				"warehouse": warehouse,
			}
		)

	if not pending:
		return []

	created = []
	prev_mute = frappe.flags.get("mute_messages")
	failed = None
	try:
		frappe.flags.mute_messages = True
		for item in pending:
			container_number = item["container_number"]
			container_type = item["container_type"]
			warehouse = item["warehouse"]

			_ensure_container_serial(container_number, container_type, way_bill.get("company"))

			destination = _resolve_eir_destination(way_bill, gate_pass_type)
			if destination and warehouse and destination == warehouse:
				destination = ""

			eir = frappe.get_doc(
				{
					"doctype": "EIR",
					"gate_pass_type": gate_pass_type,
					"container_number": container_number,
					"container_type": container_type,
					"project_waybill": way_bill.name,
					"yard": warehouse,
					"destination": destination,
					"remarks": eir_remarks,
				}
			)
			if gate_pass_type == "IN":
				eir.gate_in_time = now_datetime()
			else:
				eir.gate_out_time = now_datetime()
			if way_bill.get("customer"):
				eir.customer = way_bill.customer
			if way_bill.get("transporter"):
				eir.transporter = way_bill.transporter
			if way_bill.get("vehicle"):
				eir.vehicle = way_bill.vehicle
			if way_bill.get("driver"):
				eir.driver = way_bill.driver
			eir.flags.ignore_permissions = True
			eir.flags.mute_eir_messages = True
			try:
				eir.insert()
				eir.submit()
			except frappe.ValidationError as exc:
				failed = exc
				break
			created.append(eir.name)
	finally:
		frappe.flags.mute_messages = prev_mute
		if failed is None:
			frappe.clear_messages()

	if failed is not None:
		msg = failed.args[0] if failed.args else str(failed)
		frappe.throw(msg, title=_("Cannot create EIR"))

	return created


def _assert_stay_tariff_available(way_bill, container_number, container_type, yard):
	if not frappe.db.exists("DocType", "Container Stay Tariff"):
		return
	if not frappe.db.has_column("EIR", "stay_tariff"):
		return
	customer = (way_bill.get("customer") or "").strip()
	project = (way_bill.get("project") or "").strip()
	on_date = get_out_stay_tariff_date(container_number=container_number, yard=yard)
	tariff = find_stay_tariff(customer, container_type, yard, on_date, project=project)
	if tariff:
		return
	throw_missing_stay_tariff(
		customer=customer,
		project=project,
		container_type=container_type,
		yard=yard,
		on_date=on_date,
		container_number=container_number,
	)


def _resolve_warehouse_for_container(
	gate_pass_type: str, container_number: str, route_warehouse: str | None
) -> str | None:
	if gate_pass_type == "OUT":
		serial_warehouse = (frappe.db.get_value("Serial No", container_number, "warehouse") or "").strip()
		if serial_warehouse and is_own_yard_warehouse(serial_warehouse):
			return serial_warehouse
		return route_warehouse

	return route_warehouse


def _resolve_location_for_status(way_bill, status: str) -> str | None:
	routes = list(way_bill.get("route_details") or [])
	if status == "Leave":
		if routes:
			return _route_location(routes[0], "loading") or (
				(way_bill.get("loading_location") or "").strip() or None
			)
		return (way_bill.get("loading_location") or "").strip() or None

	if status == "Delivered":
		if routes:
			return _route_location(routes[-1], "off_loading") or (
				(way_bill.get("delivery_location") or "").strip() or None
			)
		return (way_bill.get("delivery_location") or "").strip() or None

	return None


def _route_location(route_row, fieldname: str) -> str | None:
	value = (route_row.get(fieldname) or "").strip()
	if value:
		return value

	route_master = (route_row.get("route_master") or "").strip()
	if not route_master:
		return None

	return (frappe.db.get_value("Transport Route", route_master, fieldname) or "").strip() or None


def _resolve_destination(way_bill, gate_pass_type: str) -> str:
	if gate_pass_type == "OUT":
		routes = list(way_bill.get("route_details") or [])
		if routes:
			return (
				_route_location(routes[-1], "off_loading")
				or (way_bill.get("delivery_location") or "").strip()
			)
		return (way_bill.get("delivery_location") or "").strip()
	return ""


def _resolve_eir_destination(way_bill, gate_pass_type: str) -> str:
	raw = _resolve_destination(way_bill, gate_pass_type)
	if not raw:
		return ""

	df = frappe.get_meta("EIR").get_field("destination")
	link_doctype = df.options if df and df.fieldtype == "Link" and df.options else "Warehouse"

	if frappe.db.exists(link_doctype, raw):
		return raw

	mapped = get_own_yard_warehouse(raw)
	if mapped and frappe.db.exists(link_doctype, mapped):
		return mapped

	return ""


def _eir_already_exists(waybill_name: str, container_number: str, gate_pass_type: str) -> bool:
	return bool(
		frappe.db.exists(
			"EIR",
			{
				"project_waybill": waybill_name,
				"container_number": container_number,
				"gate_pass_type": gate_pass_type,
				"docstatus": ["<", 2],
			},
		)
	)


def _ensure_container_serial(container_number: str, container_type: str, company: str | None = None):
	container_number = (container_number or "").strip()
	container_type = (container_type or "").strip()
	if not container_number or not container_type:
		return
	if frappe.db.exists("Serial No", container_number):
		return
	if not frappe.db.exists("Item", container_type):
		frappe.throw(
			_("Item <b>{0}</b> does not exist. Create Items 20DC, 40DC, 20HC, 40HC first.").format(
				container_type
			)
		)
	serial = frappe.new_doc("Serial No")
	serial.item_code = container_type
	serial.serial_no = container_number
	serial.company = company or frappe.defaults.get_user_default("Company")
	serial.flags.ignore_permissions = True
	serial.insert()
