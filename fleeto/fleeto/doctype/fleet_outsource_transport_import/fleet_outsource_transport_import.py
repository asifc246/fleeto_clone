# fleeto/fleeto/doctype/fleet_outsource_transport_import/fleet_outsource_transport_import.py
import re

import frappe
from frappe.model.document import Document
from frappe.utils import today
from frappe.utils.xlsxutils import read_xlsx_file_from_attached_file

# Excel column order / header names in the template
COLUMNS = ["transporter", "plate", "driver_name", "iqama", "phone"]
# header text shown in the downloaded template (same order as COLUMNS)
HEADERS = ["Transporter", "Plate Number", "Driver Name", "Iqama Number", "Phone Number"]


# ---- adjust these if your custom field names differ ---------------------------
SUPPLIER_CR_FIELD = "custom_supplier_cr_no"       # "Supplier CR No" (optional)
VEHICLE_TRANSPORTER_FIELD = "custom_transporter"    # Vehicle -> Supplier link
DRIVER_IQAMA_FIELD = "custom_iqama_number"
DRIVER_PHONE_FIELD = "custom_primary_phone_number"
DRIVER_SALARY_CODE_FIELD = "custom_salary_code"
VEHICLE_OWNER_FIELD = "custom_owner"              # Vehicle -> Vehicles Owner link
OWNER_DOCTYPE = "Vehicles Owner"                  # outsourced waybills only list vehicles whose owner has third_party = 1
DRIVER_TYPE_FIELD = "custom_driver_type"
DRIVER_TYPE_VALUE = "Hired Employee"
IMPORT_FLAG_FIELD = "created_via_import"           # optional Check field
# -------------------------------------------------------------------------------

_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


# ---------------------------------------------------------------- normalizers --
def clean(value):
    """Trim, collapse spaces, convert Arabic-Indic digits."""
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).translate(_ARABIC_DIGITS)).strip()


def normalize_plate(plate):
    """KL 07-ab 1234 -> KL07AB1234 (used for matching only)."""
    return re.sub(r"[\s\-]", "", clean(plate)).upper()


def display_plate(plate):
    """Stored form: upper case, single spaces."""
    return clean(plate).upper()


def normalize_iqama(value):
    """Iqama / national ID: digits only. Excel often gives 2345678901.0."""
    value = clean(value)
    if value.endswith(".0"):
        value = value[:-2]
    return re.sub(r"\D", "", value)


def normalize_phone(value):
    value = clean(value)
    if value.endswith(".0"):
        value = value[:-2]
    return re.sub(r"[^\d+]", "", value)


def _flag_import(doc):
    if frappe.get_meta(doc.doctype).has_field(IMPORT_FLAG_FIELD):
        doc.set(IMPORT_FLAG_FIELD, 1)


# ------------------------------------------------------------------- finders ---
def find_supplier(name, cr_no=None):
    name = clean(name)
    if cr_no and frappe.get_meta("Supplier").has_field(SUPPLIER_CR_FIELD):
        found = frappe.db.get_value("Supplier", {SUPPLIER_CR_FIELD: clean(cr_no)}, "name")
        if found:
            return found
    if not name:
        return None
    return frappe.db.get_value("Supplier", {"supplier_name": name}, "name") or (
        frappe.db.get_value("Supplier", name, "name")
    )


def find_vehicle(plate):
    key = normalize_plate(plate)
    if not key:
        return None
    rows = frappe.db.sql(
        """SELECT name FROM `tabVehicle`
           WHERE UPPER(REPLACE(REPLACE(license_plate, ' ', ''), '-', '')) = %s
           LIMIT 1""",
        key,
    )
    return rows[0][0] if rows else None


def find_driver(iqama=None, phone=None):
    iqama, phone = normalize_iqama(iqama), normalize_phone(phone)
    if iqama:
        found = frappe.db.get_value("Driver", {DRIVER_IQAMA_FIELD: iqama}, "name")
        if found:
            return found
    if phone and not iqama:  # phone is only a fallback when no iqama was given
        return frappe.db.get_value("Driver", {DRIVER_PHONE_FIELD: phone}, "name")
    return None


# ------------------------------------------------------ third-party vehicle owner ---
def is_third_party_vehicle(vehicle):
    """True if the vehicle's owner is a third-party Vehicles Owner."""
    owner = frappe.db.get_value("Vehicle", vehicle, VEHICLE_OWNER_FIELD)
    return bool(owner and frappe.db.get_value(OWNER_DOCTYPE, owner, "third_party"))


def get_third_party_owner(supplier):
    """Vehicles Owner (third_party = 1) for a transporter. Created if missing."""
    label = frappe.db.get_value("Supplier", supplier, "supplier_name") or supplier

    if frappe.db.get_value(OWNER_DOCTYPE, {"name": label, "third_party": 1}):
        return label

    meta = frappe.get_meta(OWNER_DOCTYPE)
    autoname = meta.autoname or ""
    name_field = autoname[6:] if autoname.startswith("field:") else meta.title_field

    values = {"doctype": OWNER_DOCTYPE, "third_party": 1}
    if name_field:
        values[name_field] = label
    doc = frappe.get_doc(values)
    doc.name = label
    try:
        doc.insert(ignore_permissions=True)
    except Exception as e:
        frappe.throw(
            f"Could not create {OWNER_DOCTYPE} '{label}' (third party): {e}. "
            f"Create it manually with Third Party ticked and import again."
        )
    return doc.name


# ----------------------------------------------------------- get_or_create_* ---
def get_or_create_supplier(name, cr_no=None, is_transporter=1, cache=None):
    name = clean(name)
    if not name:
        frappe.throw("Transporter name is required.")

    ckey = ("supplier", name.lower())
    if cache is not None and ckey in cache:
        return cache[ckey], False

    existing = find_supplier(name, cr_no)
    if existing:
        if cache is not None:
            cache[ckey] = existing
        return existing, False

    doc = frappe.get_doc({
        "doctype": "Supplier",
        "supplier_name": name,
        "supplier_type": "Company",
        "is_transporter": is_transporter,
    })
    group = frappe.db.get_single_value("Buying Settings", "supplier_group")
    if group:
        doc.supplier_group = group
    if cr_no and frappe.get_meta("Supplier").has_field(SUPPLIER_CR_FIELD):
        doc.set(SUPPLIER_CR_FIELD, clean(cr_no))
    _flag_import(doc)
    doc.insert(ignore_permissions=True)

    if cache is not None:
        cache[ckey] = doc.name
    return doc.name, True


def get_or_create_vehicle(plate, transporter, make=None, model=None, odometer=0, cache=None):
    key = normalize_plate(plate)
    if not key:
        frappe.throw("Vehicle plate number is required.")
    if not transporter:
        frappe.throw(f"Transporter is required to create vehicle {plate}.")

    ckey = ("vehicle", key)
    if cache is not None and ckey in cache:
        return cache[ckey], False

    existing = find_vehicle(plate)
    if existing:
        if cache is not None:
            cache[ckey] = existing
        return existing, False

    doc = frappe.get_doc({
        "doctype": "Vehicle",
        "license_plate": display_plate(plate),
        "make": clean(make) or "Unknown",     # mandatory on your form
        "model": clean(model) or "Unknown",   # mandatory on your form
        "last_odometer": odometer or 0,       # mandatory on your form
        VEHICLE_TRANSPORTER_FIELD: transporter,
        "custom_owner":"PVT"
    })
    # if frappe.get_meta("Vehicle").has_field(VEHICLE_OWNER_FIELD):
    #     doc.set(VEHICLE_OWNER_FIELD, get_third_party_owner(transporter))
    # _flag_import(doc)
    doc.insert(ignore_permissions=True)

    if cache is not None:
        cache[ckey] = doc.name
    return doc.name, True


def get_or_create_driver(full_name, iqama, phone=None, transporter=None,
                         salary_code=None, cache=None):
    full_name = clean(full_name)
    iqama_n, phone_n = normalize_iqama(iqama), normalize_phone(phone)

    if not full_name:
        frappe.throw("Driver name is required.")
    if not iqama_n and not phone_n:
        frappe.throw(f"Iqama number (or phone) is required for driver {full_name}.")
    if iqama_n and len(iqama_n) != 10:
        frappe.throw(f"Iqama number for {full_name} must be 10 digits, got '{iqama_n}'.")

    ckey = ("driver", iqama_n or phone_n)
    if cache is not None and ckey in cache:
        return cache[ckey], False

    existing = find_driver(iqama_n, phone_n)
    if existing:
        if cache is not None:
            cache[ckey] = existing
        return existing, False

    doc = frappe.get_doc({
        "doctype": "Driver",
        "full_name": full_name,
        "status": "Active",
        DRIVER_IQAMA_FIELD: iqama_n,
        DRIVER_PHONE_FIELD: phone_n,
        "custom_driver_type":"Hired Employee"
    })
    if transporter:
        doc.transporter = transporter
    # outsourced waybills only list drivers of this type (see set_fleet_queries in the waybill JS)
    if frappe.get_meta("Driver").has_field(DRIVER_TYPE_FIELD):
        doc.set(DRIVER_TYPE_FIELD, DRIVER_TYPE_VALUE)
    if salary_code and frappe.get_meta("Driver").has_field(DRIVER_SALARY_CODE_FIELD):
        doc.set(DRIVER_SALARY_CODE_FIELD, clean(salary_code))
    _flag_import(doc)
    doc.insert(ignore_permissions=True)

    if cache is not None:
        cache[ckey] = doc.name
    return doc.name, True




def vehicle_warning(vehicle, was_created):
    """Existing vehicles keep their owner; tell the user if they will be hidden in outsourced waybills."""
    if was_created or is_third_party_vehicle(vehicle):
        return ""
    return ("Vehicle exists but its Owner is not a third-party owner, "
            "so it will not be listed in outsourced waybills")


class FleetOutsourceTransportImport(Document):
    def before_validate(self):
        self.import_date = self.import_date or today()
        # stamp the import date on every child row
        for row in self.items:
            row.imported_date = self.import_date

    def validate(self):
        self.remove_duplicate_rows()
        self.total_rows = len(self.items)
        self.error_count = sum(1 for r in self.items if r.import_status == "Error")

    def remove_duplicate_rows(self):
        """Same driver + vehicle twice in one import is kept once."""
        seen, keep = set(), []
        for row in self.items:
            # only rows that already point to a driver and vehicle can be duplicates
            if row.driver and row.vehicle:
                key = (row.driver, row.vehicle)
                if key in seen:
                    continue
                seen.add(key)
            keep.append(row)
        if len(keep) != len(self.items):
            self.items = []
            for row in keep:
                self.append("items", row.as_dict())

    @frappe.whitelist()
    def run_import(self):
        """Read the Excel file, create missing masters, fill the child table."""
        if not self.source_file:
            frappe.throw("Attach the import file first.")

        rows = read_xlsx_file_from_attached_file(file_url=self.source_file)
        if not rows:
            frappe.throw("The file is empty.")
        found = [clean(c).lower() for c in rows[0][: len(HEADERS)]]
        if found != [h.lower() for h in HEADERS]:
            frappe.throw(
                "Column headers do not match the template. Expected: "
                + ", ".join(HEADERS)
                + ". Use the Download Template button."
            )
        data_rows = rows[1:]  # first row = headers

        self.items = []
        created = 0
        cache = {}  # one lookup per plate / iqama / supplier for the whole file

        for line in data_rows:
            rec = dict(zip(COLUMNS, [(str(c).strip() if c is not None else "") for c in line]))
            if not any(rec.values()):
                continue

            frappe.db.savepoint("row")
            try:
                if self.dry_run:
                    # preview only: nothing is created, just report what would happen
                    self.append("items", self.preview_row(rec))
                    continue

                supplier, s_new = get_or_create_supplier(rec["transporter"], cache=cache)
                vehicle, v_new = get_or_create_vehicle(rec["plate"], transporter=supplier, cache=cache)
                driver, d_new = get_or_create_driver(
                    rec["driver_name"], rec["iqama"],
                    phone=rec["phone"], transporter=supplier, cache=cache,
                )
                is_new = s_new or v_new or d_new
                created += 1 if is_new else 0

                self.append("items", {
                    "imported_date": self.import_date,
                    "driver": driver,
                    "driver_name": rec["driver_name"],
                    "driver_iqama_number": normalize_iqama(rec["iqama"]),
                    "driver_phone_number": normalize_phone(rec["phone"]),
                    "vehicle": vehicle,
                    "transporter": supplier,
                    "import_status": "Created" if is_new else "Linked",
                    "message": vehicle_warning(vehicle, v_new),
                })
            except Exception as e:
                frappe.db.rollback(save_point="row")
                frappe.log_error(
                    title="Fleet Outsource Transport Import row failed",
                    message=f"{self.name}\nRow: {rec}\n\n{frappe.get_traceback()}",
                )
                # keep the failed row visible in the table with the reason
                self.append("items", {
                    "imported_date": self.import_date,
                    "driver_name": rec.get("driver_name"),
                    "driver_iqama_number": normalize_iqama(rec.get("iqama")),
                    "driver_phone_number": normalize_phone(rec.get("phone")),
                    "import_status": "Error",
                    "message": str(e)[:500],
                })

        self.created_count = created
        self.status = "Previewed" if self.dry_run else "Imported"
        self.save()
        return self.status

    def preview_row(self, rec):
        """Describe a row for the dry run without creating anything."""
        iqama, phone = normalize_iqama(rec["iqama"]), normalize_phone(rec["phone"])
        row = {
            "imported_date": self.import_date,
            "driver_name": rec["driver_name"],
            "driver_iqama_number": iqama,
            "driver_phone_number": phone,
        }

        # same validations the real import will apply
        errors = []
        if not clean(rec["transporter"]):
            errors.append("Transporter is missing")
        if not normalize_plate(rec["plate"]):
            errors.append("Plate number is missing")
        if not clean(rec["driver_name"]):
            errors.append("Driver name is missing")
        if not iqama and not phone:
            errors.append("Iqama or phone is required")
        if iqama and len(iqama) != 10:
            errors.append(f"Iqama must be 10 digits (got {len(iqama)})")
        if errors:
            row.update({"import_status": "Error", "message": "; ".join(errors)})
            return row

        supplier = find_supplier(rec["transporter"])
        vehicle = find_vehicle(rec["plate"])
        driver = find_driver(iqama, phone)
        row.update({"driver": driver, "vehicle": vehicle, "transporter": supplier})

        will_create = []
        if not supplier:
            will_create.append(f"Supplier '{clean(rec['transporter'])}'")
        if not vehicle:
            will_create.append(f"Vehicle '{display_plate(rec['plate'])}'")
        if not driver:
            will_create.append(f"Driver '{clean(rec['driver_name'])}'")

        row["import_status"] = "Created" if will_create else "Linked"
        row["message"] = ("Will create: " + ", ".join(will_create)) if will_create else "All found"
        if vehicle:
            warning = vehicle_warning(vehicle, False)
            if warning:
                row["message"] += ". " + warning
        return row


@frappe.whitelist()
def download_template():
    """Send an Excel template: a Data sheet (headers only) and an Instructions sheet."""
    from io import BytesIO

    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws.append(HEADERS)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
    for col, width in zip("ABCDE", (28, 18, 28, 18, 18)):
        ws.column_dimensions[col].width = width
    # plate, iqama and phone as text so Excel does not drop leading zeros
    for col in "BDE":
        for r in range(2, 1001):
            ws[f"{col}{r}"].number_format = "@"
    ws.freeze_panes = "A2"

    info = wb.create_sheet("Instructions")
    for line in [
        ["Fill the Data sheet starting from row 2. Do not rename or reorder the headers."],
        [""],
        ["Transporter", "Supplier name. Created as a transporter if it does not exist."],
        ["Vehicle Number", "Vehicle licence plate. Spaces and dashes are ignored when matching. Example: ABC 1234"],
        ["Driver Name", "Full name of the driver."],
        ["Iqama Number", "10 digits. Used to find an existing driver. Required unless a phone number is given."],
        ["Phone Number", "Driver primary phone. Used only when the iqama is empty."],
        [""],
        ["Missing Supplier, Vehicle and Driver records are created automatically."],
        ["Vehicle Make and Model are set to Unknown and Odometer to 0 for new vehicles."],
    ]:
        info.append(line)
    info.column_dimensions["A"].width = 24
    info.column_dimensions["B"].width = 100
    for r in range(3, 8):
        info[f"A{r}"].font = Font(bold=True)

    buf = BytesIO()
    wb.save(buf)
    frappe.response["filename"] = "Fleet_Outsource_Transport_Import_Template.xlsx"
    frappe.response["filecontent"] = buf.getvalue()
    frappe.response["type"] = "binary"