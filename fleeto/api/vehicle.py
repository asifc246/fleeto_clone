import re

import frappe
from frappe import _

LICENSE_PLATE_PATTERN = re.compile(r"^[0-9]{2,} [A-Z]{3}$")


def validate_vehicle_license_plate(doc, method=None):
	license_plate = (doc.license_plate or "").strip()
	if not license_plate:
		return
	if LICENSE_PLATE_PATTERN.fullmatch(license_plate):
		return
	frappe.throw(
		_("License Plate must be like {0} (2 or more digits, a space, then 3 capital letters).").format(
			"12 ADB"
		),
		title=_("Invalid License Plate"),
	)
