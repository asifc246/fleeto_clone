import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


CITY_PATH_SEP = " - "


def norm_trip_category(value: str) -> str:
	value = (value or "").strip()
	if value in {"One Way", "OneWay", "one way"}:
		return "One Way"
	if value in {"Round Trip", "RoundTrip", "round trip"}:
		return "Round Trip"
	return value


def norm_operation_type(value: str) -> str:
	value = (value or "").strip()
	if not value:
		return ""
	if value.lower() in {"empty", "full"}:
		return value[:1].upper() + value[1:].lower()
	return value


def norm_city_path(value: str) -> str:
	return (value or "").strip()


def compose_city_path(city_1: str, city_2: str, city_3: str = "", trip_category: str = "") -> str:
	trip = norm_trip_category(trip_category)
	c1 = (city_1 or "").strip()
	c2 = (city_2 or "").strip()
	c3 = (city_3 or "").strip()
	if trip == "Round Trip":
		return CITY_PATH_SEP.join([c for c in (c1, c2, c3) if c])
	return CITY_PATH_SEP.join([c for c in (c1, c2) if c])


def make_rate_key(trip_category: str, city_path: str, operation_type: str) -> str:
	return "|".join(
		[
			norm_trip_category(trip_category),
			norm_city_path(city_path).upper(),
			norm_operation_type(operation_type),
		]
	)


class TransporterPricing(Document):
	def validate(self):
		self._normalize_rows()
		self._assert_unique_supplier()
		self._assert_rate_rows()

	def _assert_unique_supplier(self):
		supplier = (self.supplier or "").strip()
		if not supplier:
			frappe.throw(_("Supplier is required."))
		existing = frappe.db.exists(
			"Transporter Pricing",
			{"supplier": supplier, "name": ["!=", self.name]},
		)
		if existing:
			frappe.throw(
				_("Transporter Pricing already exists for {0}: {1}").format(
					supplier, existing
				),
				title=_("Duplicate Supplier"),
			)

	def _normalize_rows(self):
		for row in self.get("rates") or []:
			row.trip_category = norm_trip_category(row.trip_category) or "One Way"
			row.operation_type = norm_operation_type(row.operation_type) or "Empty"
			row.city_1 = (row.city_1 or "").strip()
			row.city_2 = (row.city_2 or "").strip()
			row.city_3 = (row.city_3 or "").strip()
			if row.trip_category != "Round Trip":
				row.city_3 = ""
			row.city_path = compose_city_path(
				row.city_1, row.city_2, row.city_3, row.trip_category
			)
			row.km = flt(row.km)
			row.price = flt(row.price)
			row.rate_key = make_rate_key(row.trip_category, row.city_path, row.operation_type)

	def _assert_rate_rows(self):
		seen_keys: set[str] = set()

		for row in self.get("rates") or []:
			if not row.city_1 or not row.city_2:
				frappe.throw(_("Select City 1 and City 2 on every rate row."))
			if row.trip_category == "Round Trip" and not row.city_3:
				frappe.throw(_("Select City 3 for Round Trip rates."))
			if not row.city_path:
				frappe.throw(_("City path is required on every rate row."))
			if flt(row.price) <= 0:
				frappe.throw(
					_("Price must be greater than zero for {0}.").format(row.city_path),
					title=_("Invalid Price"),
				)
			key = (row.rate_key or "").strip()
			if not key:
				frappe.throw(_("Rate key is missing."))
			if key in seen_keys:
				frappe.throw(
					_("Duplicate city path rate: {0} / {1} / {2}").format(
						row.trip_category, row.city_path, row.operation_type
					),
					title=_("Duplicate Rate"),
				)
			seen_keys.add(key)


@frappe.whitelist()
def get_transporter_path_price(
	supplier: str | None = None,
	city_path: str | None = None,
	trip_category: str | None = None,
	operation_type: str | None = None,
):
	supplier = (supplier or "").strip()
	city_path = norm_city_path(city_path)
	trip = norm_trip_category(trip_category) if trip_category else ""
	op = norm_operation_type(operation_type) if operation_type else ""
	if not supplier or not city_path:
		return {"price": 0, "rate": None, "found": False}

	docname = frappe.db.get_value(
		"Transporter Pricing",
		{"supplier": supplier, "disabled": 0},
		"name",
	)
	if not docname:
		return {"price": 0, "rate": None, "found": False}

	params = {
		"parent": docname,
		"city_path": city_path,
		"city_path_upper": city_path.upper(),
		"trip": trip,
		"op": op,
	}
	filters = [
		"rate.parent = %(parent)s",
		"rate.parenttype = 'Transporter Pricing'",
		"(rate.city_path = %(city_path)s OR UPPER(IFNULL(rate.city_path, '')) = %(city_path_upper)s)",
	]
	if trip:
		filters.append("rate.trip_category = %(trip)s")
	if op:
		filters.append("rate.operation_type = %(op)s")

	rows = frappe.db.sql(
		f"""
		SELECT
			rate.trip_category,
			rate.operation_type,
			rate.city_path,
			rate.city_1,
			rate.city_2,
			rate.city_3,
			rate.km,
			rate.price,
			rate.rate_key
		FROM `tabTransporter Path Rate` rate
		WHERE {" AND ".join(filters)}
		ORDER BY rate.idx ASC
		LIMIT 1
		""",
		params,
		as_dict=True,
	)
	if not rows:
		return {"price": 0, "rate": None, "found": False, "pricing": docname}
	row = rows[0]
	return {
		"found": True,
		"pricing": docname,
		"price": flt(row.price),
		"rate": row,
	}
