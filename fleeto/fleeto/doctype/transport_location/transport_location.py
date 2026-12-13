import frappe
from frappe import _
from frappe.model.document import Document

OWN_YARD = "Own Yard"
THIRD_PARTY = "Third Party"
CUSTOMER = "Customer"


class TransportLocation(Document):
	def validate(self):
		self.location_name = (self.location_name or "").strip()
		if not self.location_name:
			frappe.throw(_("Location Name is required."))

		self._clear_irrelevant_party_fields()

		if self.location_type == OWN_YARD:
			if not self.warehouse:
				self.warehouse = ensure_warehouse_for_location(self.location_name)
			if frappe.db.get_value("Warehouse", self.warehouse, "is_group"):
				frappe.throw(_("Warehouse {0} cannot be a group warehouse.").format(self.warehouse))
		elif self.location_type == THIRD_PARTY:
			if not self.supplier:
				frappe.throw(_("Supplier is required for Third Party locations."))
		elif self.location_type == CUSTOMER:
			if not self.customer:
				frappe.throw(_("Customer is required for Customer locations."))

	def _clear_irrelevant_party_fields(self):
		if self.location_type != OWN_YARD:
			self.warehouse = None
		if self.location_type != THIRD_PARTY:
			self.supplier = None
		if self.location_type != CUSTOMER:
			self.customer = None


@frappe.whitelist()
def sync_locations_from_transport_routes():
	frappe.only_for(("System Manager", "Fleeto Manager"))

	names = set()
	for field in ("loading", "off_loading"):
		for row in frappe.get_all("Transport Route", fields=[field], filters={field: ["is", "set"]}):
			value = (row.get(field) or "").strip()
			if value:
				names.add(value)

	created = []
	warehouses_created = []
	for name in sorted(names):
		if frappe.db.exists("Transport Location", name):
			continue
		doc = frappe.get_doc(
			{
				"doctype": "Transport Location",
				"location_name": name,
				"location_type": OWN_YARD,
			}
		)
		doc.insert(ignore_permissions=True)
		created.append(name)
		if doc.warehouse:
			warehouses_created.append(doc.warehouse)

	return {
		"created": created,
		"created_count": len(created),
		"scanned_count": len(names),
		"warehouses_created": warehouses_created,
		"warehouses_created_count": len(warehouses_created),
	}


def ensure_warehouse_for_location(location_name: str) -> str:
	location_name = (location_name or "").strip()
	if not location_name:
		frappe.throw(_("Location Name is required to create a Warehouse."))

	company = frappe.defaults.get_user_default("Company") or frappe.db.get_single_value(
		"Global Defaults", "default_company"
	)
	if not company:
		frappe.throw(_("Set a default Company before creating Own Yard warehouses."))

	existing = frappe.db.get_value(
		"Warehouse",
		{"warehouse_name": location_name, "company": company, "is_group": 0},
		"name",
	)
	if existing:
		return existing

	abbr = frappe.get_cached_value("Company", company, "abbr")
	named = f"{location_name} - {abbr}" if abbr else location_name
	if frappe.db.exists("Warehouse", named):
		if frappe.db.get_value("Warehouse", named, "is_group"):
			frappe.throw(
				_("Warehouse {0} exists as a group warehouse. Pick another name.").format(named)
			)
		return named

	warehouse = frappe.get_doc(
		{
			"doctype": "Warehouse",
			"warehouse_name": location_name,
			"company": company,
			"is_group": 0,
		}
	)
	warehouse.flags.ignore_permissions = True
	warehouse.insert()
	return warehouse.name


def get_own_yard_warehouse(location_name: str | None) -> str | None:
	location_name = (location_name or "").strip()
	if not location_name:
		return None

	row = frappe.db.get_value(
		"Transport Location",
		{"location_name": location_name},
		["location_type", "warehouse", "disabled"],
		as_dict=True,
	)
	if not row:
		matches = frappe.db.sql(
			"""
			select location_type, warehouse, disabled
			from `tabTransport Location`
			where lower(trim(location_name)) = %s
			limit 1
			""",
			(location_name.lower(),),
			as_dict=True,
		)
		row = matches[0] if matches else None

	if not row or int(row.disabled or 0):
		return None
	if row.location_type != OWN_YARD:
		return None
	return (row.warehouse or "").strip() or None


def is_own_yard_warehouse(warehouse: str | None) -> bool:
	warehouse = (warehouse or "").strip()
	if not warehouse:
		return False

	return bool(
		frappe.db.exists(
			"Transport Location",
			{
				"warehouse": warehouse,
				"location_type": OWN_YARD,
				"disabled": 0,
			},
		)
	)
