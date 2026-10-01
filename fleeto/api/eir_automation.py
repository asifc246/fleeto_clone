import frappe
from frappe import _
from frappe.utils import now_datetime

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

	created = []
	prev_mute = frappe.flags.get("mute_messages")
	frappe.flags.mute_messages = True
	try:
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

			eir = frappe.get_doc(
				{
					"doctype": "EIR",
					"gate_pass_type": gate_pass_type,
					"container_number": container_number,
					"container_type": container_type,
					"project_waybill": way_bill.name,
					"yard": warehouse,
					"destination": _resolve_destination(way_bill, gate_pass_type),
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
			eir.insert()
			eir.submit()
			created.append(eir.name)
	finally:
		frappe.flags.mute_messages = prev_mute
		frappe.clear_messages()

	return created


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
			return (routes[0].get("loading") or "").strip() or None
		return (way_bill.get("loading_location") or "").strip() or None

	if status == "Delivered":
		if routes:
			return (routes[-1].get("off_loading") or "").strip() or None
		return (way_bill.get("delivery_location") or "").strip() or None

	return None


def _resolve_destination(way_bill, gate_pass_type: str) -> str:
	if gate_pass_type == "OUT":
		routes = list(way_bill.get("route_details") or [])
		if routes:
			return (routes[-1].get("off_loading") or way_bill.get("delivery_location") or "").strip()
		return (way_bill.get("delivery_location") or "").strip()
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
