import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import date_diff, flt, getdate, today


class ContainerRepair(Document):
	def validate(self):
		self._validate_items()
		self._recalc_costs()
		self._recalc_days_held()

	def before_submit(self):
		if (self.mr_status or "").strip() in ("", "Open", "In Progress"):
			self.mr_status = "Completed"
		if not self.repair_date:
			self.repair_date = today()
		if not (self.repaired_by or "").strip():
			self.repaired_by = frappe.session.user
		self._recalc_days_held()

	def on_submit(self):
		self._sync_eir_after_repair()

	def on_cancel(self):
		if (self.mr_status or "").strip() == "Completed":
			self.db_set("mr_status", "Open", update_modified=False)

	def _validate_items(self):
		rows = self.get("items") or []
		if not rows:
			frappe.throw(_("Add at least one repair item."))
		for row in rows:
			if not (row.location or "").strip():
				frappe.throw(_("Location is required in row {0}.").format(row.idx))
			if not (row.damage_type or "").strip():
				frappe.throw(_("Damage Type is required in row {0}.").format(row.idx))

	def _recalc_costs(self):
		hours = 0.0
		labour = 0.0
		material = 0.0
		for row in self.get("items") or []:
			if not flt(row.labour_cost) and flt(row.hours) and flt(self.ordinary_hours_rate):
				row.labour_cost = flt(row.hours) * flt(self.ordinary_hours_rate)
			hours += flt(row.hours)
			labour += flt(row.labour_cost)
			material += flt(row.material_cost)

		self.ordinary_hours = hours
		self.labour_cost = labour
		self.material_cost = material
		self.total_cost = flt(labour) + flt(material) + flt(self.part_cost)

	def _recalc_days_held(self):
		if not self.held_from:
			eir = (self.eir or "").strip()
			if eir and frappe.db.exists("EIR", eir):
				gate_in = frappe.db.get_value("EIR", eir, "gate_in_time")
				if gate_in:
					self.held_from = getdate(gate_in)
			if not self.held_from:
				self.held_from = getdate(today())
		end = getdate(self.repair_date) if self.repair_date else getdate(today())
		start = getdate(self.held_from)
		self.days_held = max(0, date_diff(end, start))

	def _sync_eir_after_repair(self):
		eir_name = (self.eir or "").strip()
		if not eir_name or not frappe.db.exists("EIR", eir_name):
			return
		if not frappe.db.has_column("EIR", "container_repair"):
			return
		frappe.db.set_value(
			"EIR",
			eir_name,
			{
				"container_repair": self.name,
				"condition": "Sound",
			},
			update_modified=True,
		)


@frappe.whitelist()
def create_from_eir(eir: str | None = None):
	eir = (eir or "").strip()
	if not eir:
		frappe.throw(_("EIR is required."))
	if not frappe.db.exists("EIR", eir):
		frappe.throw(_("EIR {0} not found.").format(eir))

	existing = frappe.db.get_value(
		"Container Repair",
		{"eir": eir, "docstatus": ["<", 2]},
		"name",
	)
	if existing:
		return {"name": existing, "created": 0}

	doc = frappe.get_doc("EIR", eir)
	if (doc.get("condition") or "").strip() != "Damaged":
		frappe.throw(_("EIR condition must be Damaged to create a repair."))

	rows = doc.get("damage_details") or []
	if not rows:
		frappe.throw(_("EIR has no damage details."))

	line = None
	inbound = (doc.get("inbound_entry") or "").strip()
	if inbound and frappe.db.exists("Inbound Entry", inbound):
		line = frappe.db.get_value("Inbound Entry", inbound, "line")

	repair = frappe.new_doc("Container Repair")
	repair.container_number = doc.container_number
	repair.container_type = doc.container_type
	repair.yard = doc.yard
	repair.line = line or doc.get("customer")
	repair.eir = doc.name
	repair.mr_status = "Open"
	repair.currency = "SAR"
	repair.ordinary_hours_rate = 40
	repair.held_from = getdate(doc.gate_in_time) if doc.gate_in_time else getdate(today())
	repair.repair_date = getdate(today())
	repair.repaired_by = frappe.session.user
	repair.days_held = max(0, date_diff(repair.repair_date, repair.held_from))

	for row in rows:
		repair.append(
			"items",
			{
				"location": row.location,
				"damage_type": row.damage_type,
				"photo": row.photo,
				"notes": row.notes,
			},
		)

	repair.insert(ignore_permissions=False)

	if frappe.db.has_column("EIR", "container_repair"):
		frappe.db.set_value("EIR", eir, "container_repair", repair.name, update_modified=False)

	return {"name": repair.name, "created": 1}
