import re

import frappe
from frappe import _

LICENSE_PLATE_PATTERN = re.compile(r"^[0-9]+ [A-Z]{2,}$")


def validate_vehicle_license_plate(doc, method=None):
	license_plate = (doc.license_plate or "").strip()
	if not license_plate:
		return
	if LICENSE_PLATE_PATTERN.fullmatch(license_plate):
		return
	frappe.throw(
		_("License Plate must be like {0} (numbers, a space, then 2 or more capital letters).").format(
			"1324 ADB"
		),
		title=_("Invalid License Plate"),
	)
