# fleeto/fleeto/doctype/fleet_outsource_transport_import/fleet_outsource_transport_import.py
import re

import frappe
from frappe.model.document import Document
from frappe.utils import cint, nowtime, today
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
DEFAULT_VEHICLE_OWNER = "PVT"                     # owner given to NEW vehicles (must be third_party = 1)
OWNER_DOCTYPE = "Vehicles Owner"                  # outsourced waybills only list vehicles whose owner has third_party = 1
DRIVER_TYPE_FIELD = "custom_driver_type"
DRIVER_TYPE_VALUE = "Hired Employee"
DRIVER_TRANSPORTER_FIELD = "transporter"          # Driver -> Supplier link (external driver)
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


def find_driver(iqama=None, phone=None, name=None, transporter=None):
    """Match by iqama, then by phone (only when no iqama), then by name + transporter
    (only when the file has neither iqama nor phone)."""
    iqama, phone = normalize_iqama(iqama), normalize_phone(phone)
    if iqama:
        found = frappe.db.get_value("Driver", {DRIVER_IQAMA_FIELD: iqama}, "name")
        if found:
            return found
    if phone and not iqama:
        return frappe.db.get_value("Driver", {DRIVER_PHONE_FIELD: phone}, "name")
    if not iqama and not phone and clean(name):
        filters = {"full_name": clean(name)}
        if transporter:
            filters[DRIVER_TRANSPORTER_FIELD] = transporter
        return frappe.db.get_value("Driver", filters, "name")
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
    })
    if frappe.get_meta("Vehicle").has_field(VEHICLE_OWNER_FIELD):
        doc.set(VEHICLE_OWNER_FIELD, DEFAULT_VEHICLE_OWNER)
    _flag_import(doc)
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

    # without iqama and phone the driver is identified by name + transporter,
    # so rows with no identifiers never collapse into one driver
    ckey = ("driver", iqama_n or phone_n or f"{full_name.lower()}|{transporter}")
    if cache is not None and ckey in cache:
        return cache[ckey], False

    existing = find_driver(iqama_n, phone_n, full_name, transporter)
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


# ------------------------------------------------------------ master record updates ---
def plan_master_changes(rec, supplier, vehicle, driver, preview=False):
    """Changes the file asks for on EXISTING Supplier / Vehicle / Driver records.

    Rules: only values that are filled in the file are applied (a blank never wipes a master),
    the iqama is only filled in when the master has none (it is the matching key),
    and the vehicle owner follows the transporter only for third-party vehicles.
    Nothing is written here, so it is safe for the preview."""
    changes = []

    def add(doctype, name, field, label, old, new):
        if frappe.get_meta(doctype).has_field(field):
            changes.append({"doctype": doctype, "name": name, "field": field,
                            "label": label, "old": clean(old), "new": clean(new)})

    file_supplier_name = clean(rec.get("transporter"))
    new_supplier = supplier or (f"(new) {file_supplier_name}" if preview and file_supplier_name else None)

    if supplier and not cint(frappe.db.get_value("Supplier", supplier, "is_transporter")):
        add("Supplier", supplier, "is_transporter", "Is Transporter", "0", "1")

    if vehicle and new_supplier:
        old = frappe.db.get_value("Vehicle", vehicle, VEHICLE_TRANSPORTER_FIELD)
        if clean(old) != clean(new_supplier):
            add("Vehicle", vehicle, VEHICLE_TRANSPORTER_FIELD, "Transporter", old, new_supplier)
            if is_third_party_vehicle(vehicle):
                owner_label = (frappe.db.get_value("Supplier", supplier, "supplier_name") if supplier else None) \
                    or file_supplier_name
                old_owner = frappe.db.get_value("Vehicle", vehicle, VEHICLE_OWNER_FIELD)
                if owner_label and clean(old_owner) != clean(owner_label):
                    add("Vehicle", vehicle, VEHICLE_OWNER_FIELD, "Owner", old_owner, owner_label)

    if driver:
        data = frappe.db.get_value(
            "Driver", driver,
            ["full_name", DRIVER_PHONE_FIELD, DRIVER_TRANSPORTER_FIELD, DRIVER_IQAMA_FIELD],
            as_dict=True,
        ) or {}

        new_name = clean(rec.get("driver_name"))
        if new_name and clean(data.get("full_name")) != new_name:
            add("Driver", driver, "full_name", "Name", data.get("full_name"), new_name)

        new_phone = normalize_phone(rec.get("phone"))
        if new_phone and normalize_phone(data.get(DRIVER_PHONE_FIELD)) != new_phone:
            add("Driver", driver, DRIVER_PHONE_FIELD, "Phone", data.get(DRIVER_PHONE_FIELD), new_phone)

        if new_supplier and clean(data.get(DRIVER_TRANSPORTER_FIELD)) != clean(new_supplier):
            add("Driver", driver, DRIVER_TRANSPORTER_FIELD, "Transporter",
                data.get(DRIVER_TRANSPORTER_FIELD), new_supplier)

        new_iqama = normalize_iqama(rec.get("iqama"))
        if new_iqama and not clean(data.get(DRIVER_IQAMA_FIELD)):
            add("Driver", driver, DRIVER_IQAMA_FIELD, "Iqama (was empty)", "", new_iqama)

    return changes


def apply_master_changes(changes, supplier):
    """Write the planned changes. One save per record, so validations and version history run."""
    grouped = {}
    for ch in changes:
        grouped.setdefault((ch["doctype"], ch["name"]), []).append(ch)

    for (doctype, name), items in grouped.items():
        doc = frappe.get_doc(doctype, name)
        for ch in items:
            if ch["field"] == "is_transporter":
                value = 1
            elif ch["field"] == VEHICLE_OWNER_FIELD:
                value = get_third_party_owner(supplier)  # find or create the third-party owner
            else:
                value = ch["new"]
            doc.set(ch["field"], value)
        doc.save(ignore_permissions=True)


def describe_master_changes(changes):
    if not changes:
        return ""
    parts = [f"{c['doctype']} {c['name']}: {c['label']} {c['old'] or '-'} -> {c['new'] or '-'}" for c in changes]
    return "Masters: " + "; ".join(parts)


UPDATE_MODE = "Update Existing Items"

# fields of an item that make up its fleet data (a change in any of them makes the row "updated")
FIELD_LABELS = {
    "driver": "Driver",
    "driver_name": "Driver Name",
    "driver_iqama_number": "Iqama",
    "driver_phone_number": "Phone",
    "transporter": "Transporter",
}
# a blank in the file never counts as a change for these (the child table re-fetches them from the Driver)
OPTIONAL_FIELDS = ("driver_iqama_number", "driver_phone_number")
TRACKED_FIELDS = ("driver", "driver_name", "driver_iqama_number", "driver_phone_number", "vehicle", "transporter")


def _diff(row, values):
    """[(label, old, new)] for every field of `row` whose value differs from `values`."""
    changes = []
    for field, label in FIELD_LABELS.items():
        old, new = clean(row.get(field)), clean(values.get(field))
        if field in OPTIONAL_FIELDS and not new:
            continue
        if old != new:
            changes.append((label, old, new))
    return changes


def _describe(changes):
    return "; ".join(f"{label}: {old or '-'} -> {new or '-'}" for label, old, new in changes)[:500]


class FleetOutsourceTransportImport(Document):
    def before_validate(self):
        self.import_date = self.import_date or today()
        self.import_time = self.import_time or nowtime()
        # rows that have no stamp yet take the import's date and time
        for row in self.items:
            row.imported_date = row.imported_date or self.import_date
            row.imported_time = row.imported_time or self.import_time

    def validate(self):
        self._restamp_changed_rows()
        self._validate_imported_rows()
        self.remove_duplicate_rows()
        self.total_rows = len(self.items)
        self.error_count = sum(1 for r in self.items if r.import_status == "Error")
        self.updated_count = sum(1 for r in self.items if r.import_status == "Updated")

    # ------------------------------------------------------------------ manual edits
    def _restamp_changed_rows(self):
        """A row edited (or added) by hand on an Imported document becomes the latest data."""
        if self.is_new() or self.status != "Imported":
            return
        before = self.get_doc_before_save()
        if not before:
            return

        old_rows = {r.name: r for r in before.get("items") or []}
        for row in self.items:
            if row.import_status == "Error":
                continue
            prev = old_rows.get(row.name)
            changed = prev is None or any(
                clean(row.get(f)) != clean(prev.get(f)) for f in TRACKED_FIELDS
            )
            if not changed:
                continue

            if prev is not None and row.driver != prev.driver and not self.flags.get("skip_snapshot_refresh"):
                self._refresh_driver_snapshot(row)

            row.imported_date = today()
            row.imported_time = nowtime()
            if prev is not None:
                row.import_status = "Updated"
                row.message = row.message or "Edited manually"

    def _refresh_driver_snapshot(self, row):
        """Driver changed by hand: take name / iqama / phone from the new driver."""
        if not row.driver:
            return
        data = frappe.db.get_value(
            "Driver", row.driver, ["full_name", DRIVER_IQAMA_FIELD, DRIVER_PHONE_FIELD], as_dict=True
        ) or {}
        row.driver_name = data.get("full_name") or row.driver_name
        row.driver_iqama_number = data.get(DRIVER_IQAMA_FIELD) or ""
        row.driver_phone_number = data.get(DRIVER_PHONE_FIELD) or ""

    def _validate_imported_rows(self):
        if self.status != "Imported":
            return
        for row in self.items:
            if row.import_status == "Error":
                continue
            missing = [
                label for field, label in (("driver", "Driver"), ("vehicle", "Vehicle"), ("transporter", "Transporter"))
                if not row.get(field)
            ]
            if missing:
                frappe.throw(f"Row #{row.idx}: {', '.join(missing)} required.")

    def remove_duplicate_rows(self):
        """Same driver + vehicle twice is kept once (the first row wins)."""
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
            self.items = keep
            for i, row in enumerate(self.items, 1):
                row.idx = i

    # ------------------------------------------------------------------ reading the file
    def _read_file(self):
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
        return rows[1:]  # first row = headers

    @staticmethod
    def _to_rec(line):
        line = list(line) + [None] * (len(COLUMNS) - len(line))  # short rows
        return dict(zip(COLUMNS, [(str(c).strip() if c is not None else "") for c in line]))

    def _records(self, data_rows):
        """Non-empty rows of the file as dicts, with the Excel row number in `_row`."""
        for number, line in enumerate(data_rows, start=2):
            rec = self._to_rec(line)
            if any(rec.values()):
                rec["_row"] = number
                yield rec

    # ------------------------------------------------------------------ entry point
    @frappe.whitelist()
    def run_import(self, dry_run=0):
        """dry_run=1: read the file and return a report. Nothing is created or saved.
        dry_run=0: create the missing masters and fill / update the child table."""
        if not self.source_file:
            frappe.throw("Attach the import file first.")

        self.dry_run = cint(dry_run)

        # A real import is stamped with the moment it actually runs, so "latest" is accurate
        if not self.dry_run:
            self.import_date = today()
            self.import_time = nowtime()

        data_rows = self._read_file()
        if self.import_mode == UPDATE_MODE:
            return self._run_update(data_rows)
        return self._run_replace(data_rows)

    # ------------------------------------------------------------------ replace mode
    def _run_replace(self, data_rows):
        """Rebuild the whole items table from the file."""
        if self.dry_run:
            return self._preview_replace(data_rows)

        # waybill links belong to the vehicle: carry them over to the rebuilt rows
        waybills = {r.vehicle: r.project_waybill for r in self.items if r.vehicle and r.project_waybill}

        self.set("items", [])
        created = 0
        cache = {}  # one lookup per plate / iqama / supplier for the whole file
        counts = {"Created": 0, "Linked": 0, "Error": 0}

        for rec in self._records(data_rows):
            frappe.db.savepoint("row")
            snapshot = dict(cache)
            try:
                supplier, s_new = get_or_create_supplier(rec["transporter"], cache=cache)
                vehicle, v_new = get_or_create_vehicle(rec["plate"], transporter=supplier, cache=cache)
                driver, d_new = get_or_create_driver(
                    rec["driver_name"], rec["iqama"],
                    phone=rec["phone"], transporter=supplier, cache=cache,
                )
                is_new = s_new or v_new or d_new
                created += 1 if is_new else 0
                status = "Created" if is_new else "Linked"
                counts[status] += 1

                self.append("items", {
                    "imported_date": self.import_date,
                    "imported_time": self.import_time,
                    "driver": driver,
                    "driver_name": rec["driver_name"],
                    "driver_iqama_number": normalize_iqama(rec["iqama"]),
                    "driver_phone_number": normalize_phone(rec["phone"]),
                    "vehicle": vehicle,
                    "transporter": supplier,
                    "project_waybill": waybills.get(vehicle),
                    "import_status": status,
                    "message": vehicle_warning(vehicle, v_new),
                })
            except Exception as e:
                frappe.db.rollback(save_point="row")
                cache.clear()
                cache.update(snapshot)  # records created by the failed row no longer exist
                self._log_row_error(rec)
                counts["Error"] += 1
                self.append("items", self._error_row(rec, e))

        # a vehicle that already has a waybill must stay in the table
        kept = {r.vehicle for r in self.items if r.vehicle}
        lost = [v for v in waybills if v not in kept]
        if lost:
            frappe.throw(
                "These vehicles are linked to a Project Waybill but are not in the file, "
                "so Replace All Items would remove them: " + ", ".join(lost)
                + ". Add them to the file or use Update Existing Items."
            )

        self.created_count = created
        self.status = "Imported"
        self.save()
        return {"mode": "replace", "status": self.status, "counts": counts}

    def _preview_replace(self, data_rows):
        report = []
        counts = {"Created": 0, "Linked": 0, "Error": 0}
        for rec in self._records(data_rows):
            info = self.preview_row(rec)
            status = info["import_status"]
            counts[status] += 1
            detail = info.get("message") or ""
            if status == "Error":
                detail = f"File row {rec['_row']}: {detail}"
            report.append({"action": status, "plate": display_plate(rec["plate"]), "detail": detail})
        return {"mode": "replace", "preview": report, "counts": counts}

    # ------------------------------------------------------------------ update mode
    def _run_update(self, data_rows):
        """Keep the existing items. Rows are matched by vehicle:
        - same vehicle, different data  -> row updated and re-stamped with the current date/time
        - same vehicle, same data       -> left untouched (keeps its old date/time)
        - vehicle not in the table yet  -> added
        A dry run changes nothing and returns a report for the preview dialog."""
        if not self.dry_run:
            # error rows of an earlier run are stale; they come back below if they still fail
            self.set("items", [r for r in self.items if r.import_status != "Error"])
            self.flags.skip_snapshot_refresh = True  # keep the values from the file

        existing = {r.vehicle: r for r in self.items if r.vehicle}
        cache, seen = {}, set()
        report = []
        counts = {"New": 0, "Updated": 0, "No change": 0, "Error": 0}
        created = 0

        for rec in self._records(data_rows):
            plate = display_plate(rec.get("plate"))
            if not self.dry_run:
                frappe.db.savepoint("row")
                snapshot = dict(cache)
            try:
                key = normalize_plate(rec["plate"])
                if key and key in seen:
                    raise ValueError("Plate appears more than once in the file")
                if key:
                    seen.add(key)

                if self.dry_run:
                    entry = self._preview_update_row(rec, existing)
                else:
                    entry = self._apply_update_row(rec, existing, cache)
                    created += 1 if entry.pop("masters_created", False) else 0
            except Exception as e:
                if not self.dry_run:
                    frappe.db.rollback(save_point="row")
                    cache.clear()
                    cache.update(snapshot)
                    self._log_row_error(rec)
                    self.append("items", self._error_row(rec, e))
                entry = {"action": "Error", "plate": plate, "detail": str(e)[:300]}

            if entry["action"] == "Error":
                entry["detail"] = f"File row {rec['_row']}: {entry['detail']}"
            counts[entry["action"]] += 1
            report.append(entry)

        if self.dry_run:
            # nothing is saved: the user sees the report and decides
            return {"mode": "update", "preview": report, "counts": counts}

        self.created_count = created
        self.status = "Imported"
        self.save()
        return {"mode": "update", "status": self.status, "counts": counts}

    def _apply_update_row(self, rec, existing, cache):
        supplier, s_new = get_or_create_supplier(rec["transporter"], cache=cache)
        vehicle, v_new = get_or_create_vehicle(rec["plate"], transporter=supplier, cache=cache)
        driver, d_new = get_or_create_driver(
            rec["driver_name"], rec["iqama"], phone=rec["phone"], transporter=supplier, cache=cache
        )
        masters_created = s_new or v_new or d_new
        plate = display_plate(rec["plate"])
        values = {
            "driver": driver,
            "driver_name": clean(rec["driver_name"]),
            "driver_iqama_number": normalize_iqama(rec["iqama"]),
            "driver_phone_number": normalize_phone(rec["phone"]),
            "transporter": supplier,
        }

        # opt-in: bring the existing Supplier / Vehicle / Driver records in line with the file
        master_changes = []
        if cint(self.update_masters):
            master_changes = plan_master_changes(rec, supplier, vehicle, driver)
            apply_master_changes(master_changes, supplier)
        master_text = describe_master_changes(master_changes)

        row = existing.get(vehicle)
        if row is None:
            row = self.append("items", {
                **values,
                "vehicle": vehicle,
                "imported_date": self.import_date,
                "imported_time": self.import_time,
                "import_status": "Created" if masters_created else "Linked",
                "message": " | ".join(x for x in (vehicle_warning(vehicle, v_new), master_text) if x)[:500],
            })
            existing[vehicle] = row
            detail = " | ".join(x for x in ("Added", master_text) if x)
            return {"action": "New", "plate": plate, "detail": detail, "masters_created": masters_created}

        changes = _diff(row, values)
        if not changes and not master_changes:
            return {"action": "No change", "plate": plate, "detail": "", "masters_created": masters_created}

        if not changes:
            # only the master records changed: the item keeps its date and time
            return {"action": "Updated", "plate": plate, "detail": master_text,
                    "masters_created": masters_created}

        for field, value in values.items():
            # a blank phone / iqama in the file keeps what the row already has
            if field in OPTIONAL_FIELDS and not clean(value):
                continue
            row.set(field, value)
        row.imported_date = self.import_date
        row.imported_time = self.import_time
        row.import_status = "Updated"
        row.message = "; ".join(x for x in (_describe(changes), master_text) if x)[:500]
        return {"action": "Updated", "plate": plate, "detail": row.message,
                "masters_created": masters_created}

    def _preview_update_row(self, rec, existing):
        info = self.preview_row(rec)
        plate = display_plate(rec["plate"])
        if info.get("import_status") == "Error":
            return {"action": "Error", "plate": plate, "detail": info.get("message")}

        master_text = ""
        if cint(self.update_masters):
            master_text = describe_master_changes(
                plan_master_changes(rec, info.get("transporter"), info.get("vehicle"), info.get("driver"),
                                    preview=True)
            )

        row = existing.get(info.get("vehicle")) if info.get("vehicle") else None
        if row is None:
            detail = " | ".join(x for x in (info.get("message"), master_text) if x)
            return {"action": "New", "plate": plate, "detail": detail}

        values = {
            "driver": info.get("driver") or f"(new) {clean(rec['driver_name'])}",
            "driver_name": clean(rec["driver_name"]),
            "driver_iqama_number": normalize_iqama(rec["iqama"]),
            "driver_phone_number": normalize_phone(rec["phone"]),
            "transporter": info.get("transporter") or f"(new) {clean(rec['transporter'])}",
        }
        changes = _diff(row, values)
        if not changes and not master_text:
            return {"action": "No change", "plate": plate, "detail": ""}
        detail = "; ".join(x for x in (_describe(changes), master_text) if x)
        return {"action": "Updated", "plate": plate, "detail": detail}

    # ------------------------------------------------------------------ helpers
    def _log_row_error(self, rec):
        frappe.log_error(
            title="Fleet Outsource Transport Import row failed",
            message=f"{self.name}\nRow: {rec}\n\n{frappe.get_traceback()}",
        )

    def _error_row(self, rec, error):
        return {
            "imported_date": self.import_date,
            "imported_time": self.import_time,
            "driver_name": rec.get("driver_name"),
            "driver_iqama_number": normalize_iqama(rec.get("iqama")),
            "driver_phone_number": normalize_phone(rec.get("phone")),
            "import_status": "Error",
            "message": f"File row {rec.get('_row', '?')}: {str(error)}"[:500],
        }

    def preview_row(self, rec):
        """Describe a row for the preview without creating anything.
        Uses the same rules as the real import."""
        iqama, phone = normalize_iqama(rec["iqama"]), normalize_phone(rec["phone"])
        row = {
            "imported_date": self.import_date,
            "imported_time": self.import_time,
            "driver_name": rec["driver_name"],
            "driver_iqama_number": iqama,
            "driver_phone_number": phone,
        }

        errors = []
        if not clean(rec["transporter"]):
            errors.append("Transporter is missing")
        if not normalize_plate(rec["plate"]):
            errors.append("Plate number is missing")
        if not clean(rec["driver_name"]):
            errors.append("Driver name is missing")
        if errors:
            row.update({"import_status": "Error", "message": "; ".join(errors)})
            return row

        supplier = find_supplier(rec["transporter"])
        vehicle = find_vehicle(rec["plate"])
        # name + transporter matching needs a known transporter
        if iqama or phone or supplier:
            driver = find_driver(iqama, phone, rec["driver_name"], supplier)
        else:
            driver = None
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

        notes = []
        if iqama and len(iqama) != 10:
            notes.append(f"Iqama has {len(iqama)} digits (expected 10)")
        if not iqama and not phone:
            notes.append("No iqama or phone: driver is matched by name + transporter")
        if vehicle:
            warning = vehicle_warning(vehicle, False)
            if warning:
                notes.append(warning)
        if notes:
            row["message"] += ". " + ". ".join(notes)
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
        ["Plate Number", "Vehicle licence plate. Spaces and dashes are ignored when matching. Example: ABC 1234"],
        ["Driver Name", "Full name of the driver."],
        ["Iqama Number", "10 digits. Used to find an existing driver. If empty, the phone number is used."],
        ["Phone Number", "Driver primary phone. Used only when the iqama is empty."],
        [""],
        ["If both iqama and phone are empty, the driver is matched by name + transporter."],
        ["Missing Supplier, Vehicle and Driver records are created automatically."],
        ["Vehicle Make and Model are set to Unknown and Odometer to 0 for new vehicles."],
        ["In Update mode a plate may appear only once in the file."],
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