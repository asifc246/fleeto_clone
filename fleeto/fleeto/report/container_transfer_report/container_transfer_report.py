"""Container Transfer Report (Script Report on Fleeto Container Transfer).

Container view : one row per container moved (child table Fleeto Container Transfer Item).
Transfer view  : one row per transfer, with container counts per direction and the container numbers.
"""

from collections import Counter, OrderedDict

import frappe
from frappe import _
from frappe.utils import cint, getdate

S2R = "Sender to Receiver"
R2S = "Receiver to Sender"
STATUS_TO_DOCSTATUS = {"Draft": 0, "Submitted": 1, "Cancelled": 2}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not (filters.from_date and filters.to_date):
		frappe.throw(_("From Date and To Date are required."))
	if getdate(filters.from_date) > getdate(filters.to_date):
		frappe.throw(_("From Date cannot be after To Date."))

	rows = get_rows(filters)
	by_transfer = filters.get("group_by") == "Transfer"
	data = group_by_transfer(rows) if by_transfer else rows
	return get_columns(by_transfer), data, None, get_chart(rows), get_summary(rows)


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------
def get_rows(f):
	cond = ["ct.posting_date between %(from_date)s and %(to_date)s"]
	if f.get("status") in STATUS_TO_DOCSTATUS:
		cond.append("ct.docstatus = %(docstatus)s")
	if f.get("transfer_type"):
		cond.append("ct.transfer_type = %(transfer_type)s")
	if f.get("from_booking"):
		cond.append("ct.from_booking = %(from_booking)s")
	if f.get("to_booking"):
		cond.append("ct.to_booking = %(to_booking)s")
	if f.get("booking"):
		cond.append("(ct.from_booking = %(booking)s or ct.to_booking = %(booking)s)")
	if f.get("customer"):
		cond.append("(ct.from_customer = %(customer)s or ct.to_customer = %(customer)s)")
	if f.get("project"):
		cond.append("(ct.from_project = %(project)s or ct.to_project = %(project)s)")
	if f.get("shipping_line"):
		cond.append("(ct.from_shipping_line = %(shipping_line)s or ct.to_shipping_line = %(shipping_line)s)")
	if f.get("container_number"):
		cond.append("it.container_number like %(container_like)s")
	if f.get("direction"):
		cond.append("it.direction = %(direction)s")
	if cint(f.get("route_changed")):
		cond.append("ct.route_changed = 1")

	params = {
		**f,
		"docstatus": STATUS_TO_DOCSTATUS.get(f.get("status")),
		"container_like": f"%{(f.get('container_number') or '').strip()}%",
	}

	return frappe.db.sql(
		f"""
		select
			ct.name as transfer,
			ct.posting_date,
			ct.transfer_type,
			case ct.docstatus when 0 then 'Draft' when 1 then 'Submitted' else 'Cancelled' end as status,
			ct.reason,
			ct.route_changed,
			ct.owner as created_by,
			ct.from_booking, ct.from_customer, ct.from_project, ct.from_shipping_line,
			ct.to_booking, ct.to_customer, ct.to_project, ct.to_shipping_line,
			it.direction,
			it.container_number,
			it.container_type,
			it.full_empty,
			it.last_activity,
			it.activity_date,
			it.waybill_count,
			it.waybills,
			(select count(*) from `tabFleeto Container Transfer Route` r where r.parent = ct.name) as routes_reselected
		from `tabFleeto Container Transfer` ct
		inner join `tabFleeto Container Transfer Item` it
			on it.parent = ct.name and it.parenttype = 'Fleeto Container Transfer'
		where {" and ".join(cond)}
		order by ct.posting_date desc, ct.name desc, it.idx asc
		""",
		params,
		as_dict=True,
	)


def group_by_transfer(rows):
	out = OrderedDict()
	for r in rows:
		t = out.get(r.transfer)
		if not t:
			t = out[r.transfer] = frappe._dict(
				{k: v for k, v in r.items() if k not in ("direction", "container_number", "container_type", "full_empty", "last_activity", "activity_date", "waybills")},
				containers=0, containers_s2r=0, containers_r2s=0, container_numbers=[], waybill_count=0,
			)
		t.containers += 1
		if r.direction == S2R:
			t.containers_s2r += 1
		elif r.direction == R2S:
			t.containers_r2s += 1
		t.container_numbers.append(r.container_number or "")
		t.waybill_count += cint(r.waybill_count)
	for t in out.values():
		t.container_numbers = ", ".join(c for c in t.container_numbers if c)
	return list(out.values())


# ---------------------------------------------------------------------------
# Columns
# ---------------------------------------------------------------------------
def get_columns(by_transfer):
	def col(label, fieldname, fieldtype="Data", width=110, options=None):
		c = {"label": _(label), "fieldname": fieldname, "fieldtype": fieldtype, "width": width}
		if options:
			c["options"] = options
		return c

	head = [
		col("Transfer", "transfer", "Link", 150, "Fleeto Container Transfer"),
		col("Posting Date", "posting_date", "Date", 95),
		col("Type", "transfer_type", "Data", 70),
		col("Status", "status", "Data", 90),
	]
	if by_transfer:
		middle = [
			col("Containers", "containers", "Int", 90),
			col("Sender to Receiver", "containers_s2r", "Int", 120),
			col("Receiver to Sender", "containers_r2s", "Int", 120),
			col("Container Numbers", "container_numbers", "Small Text", 260),
		]
	else:
		middle = [
			col("Direction", "direction", "Data", 140),
			col("Container", "container_number", "Data", 130),
			col("Container Type", "container_type", "Data", 90),
			col("F/E", "full_empty", "Data", 60),
			col("Last Activity", "last_activity", "Data", 140),
			col("Activity Date", "activity_date", "Date", 95),
		]
	tail = [
		col("From Booking", "from_booking", "Link", 140, "Sales Order"),
		col("Sender Customer", "from_customer", "Link", 150, "Customer"),
		col("Sender Project", "from_project", "Link", 140, "Project"),
		col("To Booking", "to_booking", "Link", 140, "Sales Order"),
		col("Receiver Customer", "to_customer", "Link", 150, "Customer"),
		col("Receiver Project", "to_project", "Link", 140, "Project"),
		col("Sender Shipping Line", "from_shipping_line", "Data", 130),
		col("Receiver Shipping Line", "to_shipping_line", "Data", 130),
		col("Waybills", "waybill_count", "Int", 80),
	]
	if not by_transfer:
		tail.append(col("Waybill Names", "waybills", "Small Text", 200))
	tail += [
		col("Route Changed", "route_changed", "Check", 90),
		col("Routes Re-selected", "routes_reselected", "Int", 120),
		col("Reason", "reason", "Small Text", 220),
		col("Created By", "created_by", "Link", 150, "User"),
	]
	return head + middle + tail


# ---------------------------------------------------------------------------
# Summary and chart (always built from the container rows, so counts are the same in both views)
# ---------------------------------------------------------------------------
def get_summary(rows):
	transfers = {r.transfer: r for r in rows}
	live = [t for t in transfers.values() if t.status != "Cancelled"]
	return [
		{"label": _("Transfers"), "value": len(transfers), "indicator": "Blue", "datatype": "Int"},
		{"label": _("Containers"), "value": len(rows), "indicator": "Blue", "datatype": "Int"},
		{
			"label": _("With Route Change"),
			"value": sum(1 for t in live if cint(t.route_changed)),
			"indicator": "Orange",
			"datatype": "Int",
		},
		{
			"label": _("Cancelled"),
			"value": sum(1 for t in transfers.values() if t.status == "Cancelled"),
			"indicator": "Red",
			"datatype": "Int",
		},
	]


def get_chart(rows):
	if not rows:
		return None
	by_month = Counter(getdate(r.posting_date).strftime("%Y-%m") for r in rows)
	labels = sorted(by_month)
	return {
		"data": {"labels": labels, "datasets": [{"name": _("Containers"), "values": [by_month[m] for m in labels]}]},
		"type": "bar",
	}