from urllib.parse import urlencode

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, date_diff, flt, get_link_to_form, getdate


def stay_tariff_match_key(row, customer, project, container_type, yard, on_date):
	valid_from = getdate(row.valid_from) if row.valid_from else None
	if not valid_from or valid_from > getdate(on_date):
		return None
	row_customer = (row.customer or "").strip()
	row_project = (row.project or "").strip()
	row_type = (row.container_type or "").strip()
	row_yard = (row.yard or "").strip()
	customer = (customer or "").strip()
	project = (project or "").strip()
	container_type = (container_type or "").strip()
	yard = (yard or "").strip()
	if row_customer and row_customer != customer:
		return None
	if row_project and row_project != project:
		return None
	if row_type and row_type != container_type:
		return None
	if row_yard and row_yard != yard:
		return None
	score = (
		(16 if row_project else 0)
		+ (8 if row_customer else 0)
		+ (4 if row_yard else 0)
		+ (2 if row_type else 0)
	)
	return (score, valid_from)


def pick_stay_tariff_name(rows, customer, project, container_type, yard, on_date):
	best_name = None
	best_key = None
	for row in rows:
		key = stay_tariff_match_key(row, customer, project, container_type, yard, on_date)
		if key is None:
			continue
		if best_key is None or key > best_key:
			best_key = key
			best_name = row.name
	return best_name


def find_stay_tariff(customer, container_type, yard, on_date, project=None):
	if not frappe.db.exists("DocType", "Container Stay Tariff"):
		return None
	rows = frappe.get_all(
		"Container Stay Tariff",
		filters={"docstatus": 1},
		fields=["name", "customer", "project", "container_type", "yard", "valid_from"],
	)
	best_name = pick_stay_tariff_name(rows, customer, project, container_type, yard, on_date)
	if not best_name:
		return None
	return frappe.get_doc("Container Stay Tariff", best_name)


def get_out_stay_tariff_date(container_number=None, yard=None, gate_in_time=None, exclude_eir=None):
	if gate_in_time:
		return getdate(gate_in_time)

	container = (container_number or "").strip()
	yard = (yard or "").strip()
	if container and yard and frappe.db.exists("DocType", "EIR"):
		filters = {
			"container_number": container,
			"yard": yard,
			"gate_pass_type": "IN",
			"docstatus": 1,
		}
		if exclude_eir:
			filters["name"] = ["!=", exclude_eir]
		in_time = frappe.db.get_value(
			"EIR",
			filters,
			"gate_in_time",
			order_by="gate_in_time desc, creation desc",
		)
		if in_time:
			return getdate(in_time)

	return getdate()


def throw_missing_stay_tariff(
	customer=None,
	project=None,
	container_type=None,
	yard=None,
	on_date=None,
	container_number=None,
):
	customer = (customer or "").strip()
	project = (project or "").strip()
	container_type = (container_type or "").strip()
	yard = (yard or "").strip()
	container_number = (container_number or "").strip()
	customer_label = get_link_to_form("Customer", customer) if customer else _("(no Customer)")
	project_label = get_link_to_form("Project", project) if project else _("(no Project)")
	params = {}
	if customer:
		params["customer"] = customer
	if project:
		params["project"] = project
	if container_type:
		params["container_type"] = container_type
	if yard:
		params["yard"] = yard
	if on_date:
		params["valid_from"] = str(getdate(on_date))
	href = "/app/container-stay-tariff/new"
	if params:
		href = f"{href}?{urlencode(params)}"
	create_label = _("Create Container Stay Tariff")
	create_link = f'<a href="{href}">{create_label}</a>'
	if container_number:
		message = _("No Container Stay Tariff for container {0} (Customer {1} / Project {2}). {3}").format(
			container_number, customer_label, project_label, create_link
		)
	else:
		message = _("Please create a Container Stay Tariff for Customer {0} / Project {1}. {2}").format(
			customer_label, project_label, create_link
		)
	frappe.throw(message, title=_("Stay Tariff Required"))


def calculate_stay_charge(days, slabs):
	days = cint(days)
	lines = []
	total = 0
	for slab in sorted(slabs or [], key=lambda row: cint(row.from_day)):
		start = cint(slab.from_day)
		end_limit = cint(slab.to_day)
		if start < 1 or start > days:
			continue
		end = days if end_limit <= 0 else min(end_limit, days)
		if end < start:
			continue
		covered = end - start + 1
		rate = flt(slab.rate)
		amount = flt(covered * rate)
		lines.append(
			{
				"from_day": start,
				"to_day": end,
				"days": covered,
				"rate": rate,
				"amount": amount,
			}
		)
		total = flt(total + amount)
	return lines, total


class ContainerStayTariff(Document):
	def before_validate(self):
		if not self.currency:
			self.currency = frappe.defaults.get_global_default("currency")

	def validate(self):
		if not self.currency:
			self.currency = frappe.defaults.get_global_default("currency")
		self.container_type = (self.container_type or "").strip()
		if flt(self.get("lolo")) < 0:
			frappe.throw(_("LoLo cannot be negative."))
		self._validate_slabs()
		self._validate_unique_version()

	def before_cancel(self):
		if not frappe.db.has_column("EIR", "stay_tariff"):
			return
		used = frappe.db.exists("EIR", {"stay_tariff": self.name, "docstatus": 1})
		if used:
			frappe.throw(
				_("Cannot cancel {0}. A submitted OUT EIR already used this tariff.").format(self.name)
			)

	def _validate_slabs(self):
		rows = list(self.get("slabs") or [])
		if not rows:
			frappe.throw(_("Add at least one day range."))
		rows.sort(key=lambda row: (cint(row.from_day), cint(row.to_day) or 10**9))
		expected_start = 1
		for idx, row in enumerate(rows, start=1):
			start = cint(row.from_day)
			end = cint(row.to_day)
			rate = flt(row.rate)
			last = idx == len(rows)
			if start != expected_start:
				frappe.throw(_("Day ranges must start at day 1 and continue without a gap."))
			if rate < 0:
				frappe.throw(_("Rate cannot be negative."))
			if last:
				if end:
					frappe.throw(_("The last range must have an empty To Day."))
			elif not end or end < start:
				frappe.throw(_("To Day is required before the last range."))
			row.from_day = start
			row.to_day = end
			row.rate = rate
			row.idx = idx
			expected_start = (end + 1) if end else None
		self.slabs = rows

	def _validate_unique_version(self):
		customer = (self.customer or "").strip()
		project = (self.project or "").strip()
		container_type = (self.container_type or "").strip()
		yard = (self.yard or "").strip()
		others = frappe.get_all(
			"Container Stay Tariff",
			filters={
				"valid_from": self.valid_from,
				"docstatus": ["<", 2],
				"name": ["!=", self.name],
			},
			fields=["name", "customer", "project", "container_type", "yard"],
		)
		for other in others:
			same_customer = (other.customer or "").strip() == customer
			same_project = (other.project or "").strip() == project
			same_type = (other.container_type or "").strip() == container_type
			same_yard = (other.yard or "").strip() == yard
			if same_customer and same_project and same_type and same_yard:
				frappe.throw(
					_(
						"A tariff for this customer, project, type, yard, and date already exists: {0}."
					).format(other.name)
				)


@frappe.whitelist()
def get_eirs_using_tariff(
	name=None,
	customer=None,
	project=None,
	container_type=None,
	yard=None,
	valid_from=None,
):
	if not valid_from or not frappe.db.exists("DocType", "EIR"):
		return []
	if not frappe.has_permission("EIR", "read"):
		return []

	current_name = (name or "").strip()
	if current_name.startswith("new-"):
		current_name = ""
	sentinel = current_name or "__current__"
	tariffs = frappe.get_all(
		"Container Stay Tariff",
		filters={"docstatus": 1},
		fields=["name", "customer", "project", "container_type", "yard", "valid_from"],
	)
	tariffs = [row for row in tariffs if row.name != current_name]
	tariffs.append(
		frappe._dict(
			name=sentinel,
			customer=customer,
			project=project,
			container_type=container_type,
			yard=yard,
			valid_from=valid_from,
		)
	)

	has_inbound = frappe.db.has_column("EIR", "inbound_entry") and frappe.db.exists(
		"DocType", "Inbound Entry"
	)
	has_waybill = frappe.db.has_column("EIR", "project_waybill")
	has_project = frappe.db.has_column("EIR", "project")
	project_select = "null as project"
	joins = ""
	if has_waybill:
		joins += " left join `tabProject Waybill` w on w.name = e.project_waybill"
	if has_inbound:
		joins += " left join `tabInbound Entry` ie on ie.name = e.inbound_entry"
	parts = []
	if has_project:
		parts.append("nullif(e.project, '')")
	if has_waybill:
		parts.append("nullif(w.project, '')")
	if has_inbound:
		parts.append("nullif(ie.project, '')")
	if parts:
		expr = parts[0]
		for part in parts[1:]:
			expr = f"ifnull({expr}, {part})"
		project_select = f"{expr} as project"

	open_eirs = frappe.db.sql(
		f"""
		select
			e.name,
			e.container_number,
			e.customer,
			e.container_type,
			e.yard,
			e.gate_in_time,
			{project_select}
		from `tabEIR` e
		{joins}
		where e.gate_pass_type = 'IN'
			and e.docstatus = 1
			and not exists (
				select 1
				from `tabEIR` o
				where o.container_number = e.container_number
					and o.yard = e.yard
					and o.gate_pass_type = 'OUT'
					and o.docstatus = 1
					and ifnull(o.gate_out_time, o.creation) >= ifnull(e.gate_in_time, e.creation)
			)
		order by e.gate_in_time asc, e.name asc
		""",
		as_dict=True,
	)
	limit = 100
	matched = []
	total = 0
	today = getdate()
	for row in open_eirs:
		on_date = getdate(row.gate_in_time) if row.gate_in_time else today
		winner = pick_stay_tariff_name(
			tariffs,
			row.customer,
			row.project,
			row.container_type,
			row.yard,
			on_date,
		)
		if winner != sentinel:
			continue
		total += 1
		if len(matched) >= limit:
			continue
		matched.append(
			{
				"name": row.name,
				"container_number": row.container_number,
				"customer": row.customer,
				"project": row.project,
				"container_type": row.container_type,
				"yard": row.yard,
				"gate_in": str(getdate(row.gate_in_time)) if row.gate_in_time else "",
				"days_in_yard": max(0, date_diff(today, on_date)),
			}
		)
	return {"rows": matched, "total": total, "limit": limit}
