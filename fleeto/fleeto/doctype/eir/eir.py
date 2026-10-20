from urllib.parse import urlencode

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, cstr, date_diff, flt, get_datetime, get_link_to_form, getdate, now_datetime

from fleeto.fleeto.doctype.container_stay_tariff.container_stay_tariff import (
	calculate_stay_charge,
	find_stay_tariff,
)


class EIR(Document):
	def insert(self, *args, **kwargs):
		self.container_number = (self.container_number or "").strip()
		self._ensure_serial_for_new_container()
		self._drop_invalid_destination_link()
		self._prepare_out_tariff_link()
		return super().insert(*args, **kwargs)

	def save(self, *args, **kwargs):
		self._prepare_out_tariff_link()
		return super().save(*args, **kwargs)

	def _drop_invalid_destination_link(self):
		destination = (self.destination or "").strip()
		if not destination:
			return
		df = self.meta.get_field("destination")
		if not df or df.fieldtype != "Link" or not df.options:
			return
		if not frappe.db.exists(df.options, destination):
			self.destination = None

	def before_validate(self):
		self.container_number = (self.container_number or "").strip()
		self._ensure_serial_for_new_container()
		self._drop_invalid_destination_link()

	def validate(self):
		self._normalize_times_and_days()
		self._drop_invalid_destination_link()
		self._validate_destination_not_from_yard()
		self._validate_condition_and_damage()
		self._lock_out_customer()
		self._fill_project()
		self._apply_stay_charge()
		self._apply_waybill_lolo()
		self._validate_release_order()

	def _validate_destination_not_from_yard(self):
		destination = (self.destination or "").strip()
		yard = (self.yard or "").strip()
		if destination and yard and destination == yard:
			frappe.throw(_("Destination cannot be the same as From yard."))

	def _validate_condition_and_damage(self):
		if not self.meta.has_field("condition"):
			return
		condition = (self.get("condition") or "").strip() or "Sound"
		self.condition = condition
		if not (self.get("inspected_by") or "").strip():
			self.inspected_by = frappe.session.user

		if condition != "Damaged":
			return

		rows = self.get("damage_details") or []
		if not rows:
			frappe.throw(_("Add at least one damage line when Condition is Damaged."))
		for row in rows:
			if not (row.location or "").strip():
				frappe.throw(_("Damage Location is required in row {0}.").format(row.idx))
			if not (row.damage_type or "").strip():
				frappe.throw(_("Damage Type is required in row {0}.").format(row.idx))

	def before_submit(self):
		self._normalize_times_and_days()
		self._drop_invalid_destination_link()
		self.validate_and_prepare_container()

	def _ensure_serial_for_new_container(self):
		container = (self.container_number or "").strip()
		if not container:
			return
		if frappe.db.exists("Serial No", container):
			return
		if self.container_type:
			self.create_new_serial_number()

	def on_submit(self):
		self.create_stock_entry()
		self._sync_inbound_container_status("Received")
		self._sync_release_order_counts()

	def on_cancel(self):
		self.cancel_stock_entry()
		self._sync_inbound_container_status("Expected")
		self._sync_release_order_counts()

	def _sync_inbound_container_status(self, status: str):
		if (self.gate_pass_type or "").strip() != "IN":
			return
		if not self.meta.has_field("inbound_entry") or not frappe.db.has_column("EIR", "inbound_entry"):
			return
		inbound = (self.get("inbound_entry") or "").strip()
		container = (self.container_number or "").strip()
		if not inbound or not container:
			return
		if not frappe.db.exists("DocType", "Inbound Container"):
			return
		row_name = frappe.db.get_value(
			"Inbound Container",
			{
				"parent": inbound,
				"parenttype": "Inbound Entry",
				"container_number": container,
			},
			"name",
		)
		if not row_name:
			return
		frappe.db.set_value("Inbound Container", row_name, "status", status, update_modified=False)
		from fleeto.fleeto.doctype.inbound_entry.inbound_entry import refresh_inbound_entry_counts

		refresh_inbound_entry_counts(inbound)

	def _lock_out_customer(self):
		if (self.gate_pass_type or "").strip() != "OUT":
			return
		container = (self.container_number or "").strip()
		yard = (self.yard or "").strip()
		if not container or not yard:
			return
		row = self._last_in_row()
		if not row:
			return
		customer = _customer_from_in_row(row)
		if customer:
			self.customer = customer

	def _fill_project(self):
		if not self.meta.has_field("project"):
			return
		if (self.get("project") or "").strip():
			return
		project = self._project_from_links()
		if project:
			self.project = project

	def _last_in_row(self):
		container = (self.container_number or "").strip()
		yard = (self.yard or "").strip()
		if not container or not yard:
			return None
		filters = {
			"container_number": container,
			"yard": yard,
			"gate_pass_type": "IN",
			"docstatus": 1,
		}
		if not self.is_new():
			filters["name"] = ["!=", self.name]
		fields = ["name", "gate_in_time", "customer"]
		if frappe.db.has_column("EIR", "inbound_entry"):
			fields.append("inbound_entry")
		if frappe.db.has_column("EIR", "project"):
			fields.append("project")
		return frappe.db.get_value(
			"EIR",
			filters,
			fields,
			order_by="gate_in_time desc, creation desc",
			as_dict=True,
		)

	def _prepare_out_tariff_link(self):
		if not self.meta.has_field("stay_tariff_link"):
			return
		if (self.gate_pass_type or "").strip() != "OUT":
			return
		chosen = (self.get("stay_tariff_link") or "").strip()
		live = bool(chosen and frappe.db.exists("Container Stay Tariff", {"name": chosen, "docstatus": 1}))
		if cint(self.docstatus) == 1:
			self.flags.chosen_stay_tariff = chosen if live else (self.stay_tariff or "")
			self.stay_tariff_link = None
			return
		if chosen and not live:
			self.stay_tariff_link = None

	def _apply_stay_charge(self):
		if not self.meta.has_field("stay_tariff"):
			return
		if (self.gate_pass_type or "").strip() != "OUT":
			self._clear_stay_charge()
			return
		if cint(self.docstatus) == 1:
			chosen = (self.flags.get("chosen_stay_tariff") or "").strip()
			if chosen and frappe.db.exists("Container Stay Tariff", {"name": chosen, "docstatus": 1}):
				self._write_stay_from_tariff(frappe.get_doc("Container Stay Tariff", chosen))
			elif self.stay_tariff or self.get("stay_charges"):
				return
			else:
				on_date = getdate(self.gate_in_time) if self.gate_in_time else getdate()
				tariff = find_stay_tariff(
					self.customer,
					self.container_type,
					self.yard,
					on_date,
					project=self._stay_tariff_project(),
				)
				if tariff:
					self._write_stay_from_tariff(tariff)
				else:
					self._throw_missing_stay_tariff()
			return
		chosen = (
			(self.get("stay_tariff_link") or "").strip() if self.meta.has_field("stay_tariff_link") else ""
		)
		if chosen:
			tariff = frappe.get_doc("Container Stay Tariff", chosen)
			if cint(tariff.docstatus) != 1:
				frappe.throw(_("Select a submitted Stay Tariff."))
		else:
			on_date = getdate(self.gate_in_time) if self.gate_in_time else getdate()
			tariff = find_stay_tariff(
				self.customer,
				self.container_type,
				self.yard,
				on_date,
				project=self._stay_tariff_project(),
			)
		if not tariff:
			self._throw_missing_stay_tariff()
		self._write_stay_from_tariff(tariff)
		if self.meta.has_field("stay_tariff_link"):
			self.stay_tariff_link = tariff.name

	def _throw_missing_stay_tariff(self):
		customer = (self.customer or "").strip()
		project = self._stay_tariff_project()
		customer_label = get_link_to_form("Customer", customer) if customer else _("(no Customer)")
		project_label = get_link_to_form("Project", project) if project else _("(no Project)")
		params = {}
		if customer:
			params["customer"] = customer
		if project:
			params["project"] = project
		container_type = (self.container_type or "").strip()
		if container_type:
			params["container_type"] = container_type
		yard = (self.yard or "").strip()
		if yard:
			params["yard"] = yard
		if self.gate_in_time:
			params["valid_from"] = str(getdate(self.gate_in_time))
		href = "/app/container-stay-tariff/new"
		if params:
			href = f"{href}?{urlencode(params)}"
		create_label = _("Create Container Stay Tariff")
		create_link = f'<a href="{href}">{create_label}</a>'
		frappe.throw(
			_("Please create a Container Stay Tariff for Customer {0} / Project {1}. {2}").format(
				customer_label, project_label, create_link
			),
			title=_("Stay Tariff Required"),
		)

	def _stay_tariff_project(self):
		if self.meta.has_field("project"):
			project = (self.get("project") or "").strip()
			if project:
				return project
		return self._project_from_links()

	def _project_from_links(self):
		waybill = (self.get("project_waybill") or "").strip()
		if waybill and frappe.db.exists("Project Waybill", waybill):
			return (frappe.db.get_value("Project Waybill", waybill, "project") or "").strip()
		inbound = (self.get("inbound_entry") or "").strip()
		if inbound and frappe.db.exists("DocType", "Inbound Entry"):
			return (frappe.db.get_value("Inbound Entry", inbound, "project") or "").strip()
		row = self._last_in_row() if (self.gate_pass_type or "").strip() == "OUT" else None
		if row:
			if (getattr(row, "project", None) or "").strip():
				return (row.project or "").strip()
			inbound = (getattr(row, "inbound_entry", None) or "").strip()
			if inbound and frappe.db.exists("DocType", "Inbound Entry"):
				return (frappe.db.get_value("Inbound Entry", inbound, "project") or "").strip()
		return ""

	def _write_stay_from_tariff(self, tariff):
		lines, total = calculate_stay_charge(self.days_in_yard, tariff.slabs)
		self.stay_tariff = tariff.name
		self.stay_currency = tariff.currency
		self.stay_charge_total = total
		self._apply_lolo_charge(tariff)
		self.set("stay_charges", [])
		for line in lines:
			self.append("stay_charges", line)

	def _clear_stay_charge(self):
		self.stay_tariff = None
		if self.meta.has_field("stay_tariff_link"):
			self.stay_tariff_link = None
		self.stay_currency = None
		self.stay_charge_total = 0
		if (self.get("project_waybill") or "").strip() and (self.gate_pass_type or "").strip() == "OUT":
			if not (self.meta.has_field("lolo_manual") and cint(self.get("lolo_manual"))):
				self._set_lolo_charge(self._waybill_lolo_total())
		else:
			self._set_lolo_charge(0)
			if self.meta.has_field("lolo_manual"):
				self.lolo_manual = 0
		self.set("stay_charges", [])

	def _apply_lolo_charge(self, tariff):
		if self.meta.has_field("lolo_manual") and cint(self.get("lolo_manual")):
			amount = flt(self.get("lolo_charge"))
			if amount < 0:
				frappe.throw(_("LoLo cannot be negative."))
			self._set_lolo_charge(amount)
			return
		if (self.get("project_waybill") or "").strip():
			self._set_lolo_charge(self._waybill_lolo_total())
			return
		self._set_lolo_charge(tariff.get("lolo") if tariff else 0)

	def _apply_waybill_lolo(self):
		if (self.gate_pass_type or "").strip() != "OUT":
			return
		if not self.meta.has_field("lolo_charge"):
			return
		if not (self.get("project_waybill") or "").strip():
			return
		if self.meta.has_field("lolo_manual") and cint(self.get("lolo_manual")):
			amount = flt(self.get("lolo_charge"))
			if amount < 0:
				frappe.throw(_("LoLo cannot be negative."))
			self._set_lolo_charge(amount)
			return
		self._set_lolo_charge(self._waybill_lolo_total())

	def _waybill_lolo_total(self, waybill: str | None = None) -> float:
		waybill = (waybill or self.get("project_waybill") or "").strip()
		if not waybill:
			return 0.0
		if not frappe.db.exists("DocType", "Route Details"):
			return 0.0
		rows = frappe.get_all(
			"Route Details",
			filters={"parent": waybill, "parenttype": "Project Waybill"},
			fields=["lolo"],
		)
		return flt(sum(flt(row.lolo) for row in rows))

	def _set_lolo_charge(self, amount):
		if self.meta.has_field("lolo_charge"):
			self.lolo_charge = flt(amount)

	def _validate_release_order(self):
		if not self.meta.has_field("release_order") or not frappe.db.has_column("EIR", "release_order"):
			return
		release_order = (self.get("release_order") or "").strip()
		gate = (self.gate_pass_type or "").strip()
		if gate != "OUT":
			self.release_order = None
			return
		if not release_order:
			return
		from fleeto.fleeto.doctype.release_order.release_order import assert_release_order_balance

		assert_release_order_balance(
			release_order,
			(self.container_type or "").strip(),
			exclude_eir=self.name,
		)

	def _sync_release_order_counts(self):
		if not self.meta.has_field("release_order") or not frappe.db.has_column("EIR", "release_order"):
			return
		if (self.gate_pass_type or "").strip() != "OUT":
			return
		release_order = (self.get("release_order") or "").strip()
		if not release_order:
			return
		from fleeto.fleeto.doctype.release_order.release_order import refresh_release_order_counts

		refresh_release_order_counts(release_order)

	def _normalize_times_and_days(self):
		now = now_datetime()
		if self.gate_pass_type == "IN":
			if not self.gate_in_time:
				self.gate_in_time = now
			self.gate_out_time = None
			self.days_in_yard = max(0, date_diff(getdate(), getdate(self.gate_in_time)))
		elif self.gate_pass_type == "OUT":
			if not self.gate_out_time:
				self.gate_out_time = now
			in_time = self._get_last_gate_in_time()
			if in_time:
				self.gate_in_time = get_datetime(in_time)
				self.days_in_yard = max(0, date_diff(getdate(self.gate_out_time), getdate(self.gate_in_time)))
			else:
				self.gate_in_time = None
				self.days_in_yard = 0
				frappe.msgprint(
					_(
						"No prior IN EIR found for container {0} in yard {1}. "
						"Days in Yard cannot be calculated."
					).format(self.container_number, self.yard),
					indicator="orange",
					alert=True,
				)

	def _get_last_gate_in_time(self):
		container = (self.container_number or "").strip()
		yard = (self.yard or "").strip()
		if not container or not yard:
			return None

		filters = {
			"container_number": container,
			"yard": yard,
			"gate_pass_type": "IN",
			"docstatus": 1,
		}
		if not self.is_new():
			filters["name"] = ["!=", self.name]

		return frappe.db.get_value(
			"EIR",
			filters,
			"gate_in_time",
			order_by="gate_in_time desc, creation desc",
		)

	def validate_and_prepare_container(self):
		if not self.container_type:
			frappe.throw(_("Please select the Container Type first."))

		if not self.container_number:
			frappe.throw(_("Please enter the Container Number."))

		if not self.yard:
			frappe.throw(_("Please select the Yard."))

		serial_doc = frappe.db.get_value(
			"Serial No",
			self.container_number,
			["name", "warehouse", "status", "item_code"],
			as_dict=True,
		)

		if serial_doc and serial_doc.item_code != self.container_type:
			frappe.throw(
				_(
					"Container number <b>{0}</b> is already registered as <b>{1}</b>. "
					"Please correct the Container Type."
				).format(self.container_number, serial_doc.item_code)
			)

		self.flags.eir_bootstrap_stock = False

		if self.gate_pass_type == "IN":
			if serial_doc:
				if serial_doc.warehouse:
					hint = self._related_movement_hint(yard=serial_doc.warehouse)
					frappe.throw(
						_(
							"Container <b>{0}</b> is already in yard <b>{1}</b>. "
							"Register an OUT EIR first.{2}"
						).format(self.container_number, serial_doc.warehouse, hint)
					)
			else:
				self.create_new_serial_number()

		elif self.gate_pass_type == "OUT":
			has_prior_eir = self._has_prior_submitted_eir()
			if not serial_doc:
				if has_prior_eir:
					hint = self._related_movement_hint()
					frappe.throw(
						_(
							"OUT EIR cannot be created for container <b>{0}</b> "
							"because it is not currently in any yard.{1}"
						).format(self.container_number, hint)
					)
				self.create_new_serial_number()
				self.flags.eir_bootstrap_stock = True
			elif not serial_doc.warehouse:
				if has_prior_eir:
					hint = self._related_movement_hint()
					frappe.throw(
						_(
							"OUT EIR cannot be created for container <b>{0}</b> "
							"because it is not currently in any yard.{1}"
						).format(self.container_number, hint)
					)
				self.flags.eir_bootstrap_stock = True
			elif serial_doc.warehouse != self.yard:
				hint = self._related_movement_hint(yard=serial_doc.warehouse)
				frappe.throw(
					_("Container is in yard <b>{0}</b>, not <b>{1}</b>.{2}").format(
						serial_doc.warehouse, self.yard, hint
					)
				)

	def _related_movement_hint(self, yard=None) -> str:
		from frappe.utils import get_link_to_form

		container = (self.container_number or "").strip()
		if not container:
			return ""

		parts = []
		exclude = None if self.is_new() else self.name

		open_waybills = self._open_waybills_for_container(container, exclude_waybill=self.project_waybill)
		if open_waybills:
			links = ", ".join(
				"{} ({})".format(
					get_link_to_form("Project Waybill", row.name),
					_(row.status) if row.status else _("Unknown"),
				)
				for row in open_waybills
			)
			parts.append(_("Another waybill may not have completed properly: {0}.").format(links))

		last_eir = self._latest_eir_for_container(container, yard=yard, exclude=exclude)
		if not last_eir and yard:
			last_eir = self._latest_eir_for_container(container, exclude=exclude)
		if last_eir:
			eir_bits = [
				get_link_to_form("EIR", last_eir.name),
				last_eir.gate_pass_type or "",
			]
			if last_eir.yard:
				eir_bits.append(last_eir.yard)
			line = _("Last EIR: {0}.").format(" · ".join(b for b in eir_bits if b))
			if last_eir.project_waybill:
				wb_status = frappe.db.get_value("Project Waybill", last_eir.project_waybill, "status") or ""
				wb_link = get_link_to_form("Project Waybill", last_eir.project_waybill)
				if wb_status:
					line += " " + _("Waybill: {0} ({1}).").format(wb_link, _(wb_status))
				else:
					line += " " + _("Waybill: {0}.").format(wb_link)
			parts.append(line)

		if not parts:
			return ""
		return "<br><br>" + "<br>".join(parts)

	def _open_waybills_for_container(self, container: str, exclude_waybill=None):
		values = {"container": container}
		exclude_sql = ""
		if exclude_waybill:
			exclude_sql = "AND pw.name != %(exclude_waybill)s"
			values["exclude_waybill"] = exclude_waybill

		return frappe.db.sql(
			f"""
			select pw.name, pw.status
			from `tabWaybill Container` wc
			inner join `tabProject Waybill` pw
				on pw.name = wc.parent
			where wc.parenttype = 'Project Waybill'
				and wc.container_number = %(container)s
				and pw.docstatus < 2
				and ifnull(pw.status, '') not in ('Delivered', 'Canceled')
				{exclude_sql}
			order by pw.modified desc
			limit 5
			""",
			values,
			as_dict=True,
		)

	def _latest_eir_for_container(self, container: str, yard=None, exclude=None):
		conditions = [
			"container_number = %(container)s",
			"docstatus = 1",
		]
		values = {"container": container}
		if yard:
			conditions.append("yard = %(yard)s")
			values["yard"] = yard
		if exclude:
			conditions.append("name != %(exclude)s")
			values["exclude"] = exclude

		rows = frappe.db.sql(
			f"""
			select name, project_waybill, gate_pass_type, yard
			from `tabEIR`
			where {" and ".join(conditions)}
			order by ifnull(gate_in_time, gate_out_time) desc, creation desc
			limit 1
			""",
			values,
			as_dict=True,
		)
		return rows[0] if rows else None

	def _has_prior_submitted_eir(self):
		container = (self.container_number or "").strip()
		if not container:
			return False

		filters = {
			"container_number": container,
			"docstatus": 1,
		}
		if not self.is_new():
			filters["name"] = ["!=", self.name]

		return bool(frappe.db.exists("EIR", filters))

	def create_new_serial_number(self):
		container_item_code = self.container_type

		if not frappe.db.exists("Item", container_item_code):
			frappe.throw(
				_("Item <b>{0}</b> does not exist. Create Items 20DC, 40DC, 20HC, 40HC first.").format(
					container_item_code
				)
			)

		new_serial = frappe.new_doc("Serial No")
		new_serial.item_code = container_item_code
		new_serial.serial_no = self.container_number
		new_serial.company = self.get("company") or frappe.defaults.get_user_default("Company")
		new_serial.flags.ignore_permissions = True
		new_serial.insert()

		if not (self.flags.get("mute_eir_messages") or frappe.flags.get("mute_messages")):
			frappe.msgprint(
				_("Container <b>{0}</b> registered as <b>{1}</b>.").format(
					self.container_number, container_item_code
				)
			)

	def create_stock_entry(self):
		if self.stock_entry_ref:
			se_status = frappe.db.get_value("Stock Entry", self.stock_entry_ref, "docstatus")
			if se_status == 1:
				return
			if se_status == 0:
				frappe.throw(
					_("Stock Entry already exists for this gate pass: <b>{0}</b>").format(
						self.stock_entry_ref
					)
				)
			self.db_set("stock_entry_ref", None, update_modified=False)
			self.stock_entry_ref = None

		if self.gate_pass_type not in ("IN", "OUT"):
			frappe.throw(_("EIR Type must be either IN or OUT."))

		if not self.container_number or not self.yard:
			frappe.throw(_("Please specify both the Container Number and the Yard."))

		bootstrap = bool(self.flags.get("eir_bootstrap_stock"))
		receipt = None
		quiet = bool(self.flags.get("mute_eir_messages") or frappe.flags.get("mute_messages"))

		try:
			if self.gate_pass_type == "OUT" and bootstrap:
				receipt = self._submit_stock_entry(
					"Material Receipt",
					remarks=self._bootstrap_receipt_remarks(),
				)
				if not quiet:
					frappe.msgprint(
						_(
							"Opening stock created for container <b>{0}</b> in <b>{1}</b> "
							"(first EIR — no prior yard stock)."
						).format(self.container_number, self.yard),
						indicator="blue",
						alert=True,
					)

			stock_type = "Material Receipt" if self.gate_pass_type == "IN" else "Material Issue"
			stock_entry = self._submit_stock_entry(stock_type)
		except Exception:
			if receipt and receipt.docstatus == 1:
				receipt.flags.ignore_permissions = True
				receipt.cancel()
			raise

		self.db_set("stock_entry_ref", stock_entry.name, update_modified=False)
		if not quiet:
			frappe.msgprint(
				_("Stock Entry <b>{0}</b> created for <b>{1}</b>.").format(
					stock_entry.name, self.container_type
				),
				alert=True,
			)

	def _bootstrap_receipt_remarks(self):
		return _("Bootstrap stock for EIR {0}").format(self.name)

	def _eir_stock_remarks(self):
		return _("Automatically created from EIR {0} - Waybill {1}").format(
			self.name, self.project_waybill or "-"
		)

	def _submit_stock_entry(self, stock_type, remarks=None):
		serial_company = frappe.db.get_value("Serial No", self.container_number, "company")
		company = serial_company or self.get("company") or frappe.defaults.get_user_default("Company")

		is_in = stock_type == "Material Receipt"
		bundle_type = "Inward" if is_in else "Outward"
		bundle_qty = 1 if is_in else -1

		try:
			bundle = frappe.get_doc(
				{
					"doctype": "Serial and Batch Bundle",
					"item_code": self.container_type,
					"warehouse": self.yard,
					"type_of_transaction": bundle_type,
					"voucher_type": "Stock Entry",
					"has_serial_no": 1,
					"has_batch_no": 0,
					"company": company,
					"entries": [
						{
							"serial_no": self.container_number,
							"qty": bundle_qty,
							"warehouse": self.yard,
						}
					],
				}
			)
			bundle.flags.ignore_permissions = True
			bundle.insert()
		except frappe.ValidationError:
			raise
		except Exception as e:
			frappe.log_error(frappe.get_traceback(), "EIR Serial Bundle Failed")
			frappe.throw(_("Error creating Serial and Batch Bundle: {0}").format(_exception_message(e)))

		stock_entry = frappe.new_doc("Stock Entry")
		stock_entry.company = company
		stock_entry.stock_entry_type = stock_type
		stock_entry.remarks = remarks or self._eir_stock_remarks()

		item_row = stock_entry.append("items", {})
		item_row.item_code = self.container_type
		item_row.qty = 1
		item_row.allow_zero_valuation_rate = 1
		item_row.use_serial_batch_fields = 1
		item_row.serial_no = self.container_number
		item_row.serial_and_batch_bundle = bundle.name

		if is_in:
			item_row.t_warehouse = self.yard
		else:
			item_row.s_warehouse = self.yard

		stock_entry.flags.ignore_permissions = True

		try:
			stock_entry.insert()
			stock_entry.submit()
		except frappe.ValidationError:
			raise
		except Exception as e:
			frappe.log_error(frappe.get_traceback(), "EIR Stock Entry Failed")
			frappe.throw(_("Error creating Stock Entry: {0}").format(_exception_message(e)))

		return stock_entry

	def cancel_stock_entry(self):
		if self.stock_entry_ref and frappe.db.exists("Stock Entry", self.stock_entry_ref):
			stock_entry = frappe.get_doc("Stock Entry", self.stock_entry_ref)
			if stock_entry.docstatus == 1:
				stock_entry.flags.ignore_permissions = True
				stock_entry.cancel()
				frappe.msgprint(
					_("Associated Stock Entry <b>{0}</b> cancelled.").format(stock_entry.name),
					alert=True,
				)

		bootstrap_name = frappe.db.get_value(
			"Stock Entry",
			{
				"remarks": self._bootstrap_receipt_remarks(),
				"stock_entry_type": "Material Receipt",
				"docstatus": 1,
			},
			"name",
		)
		if bootstrap_name:
			bootstrap = frappe.get_doc("Stock Entry", bootstrap_name)
			bootstrap.flags.ignore_permissions = True
			bootstrap.cancel()
			frappe.msgprint(
				_("Bootstrap Stock Entry <b>{0}</b> cancelled.").format(bootstrap.name),
				alert=True,
			)


def _exception_message(exc):
	msg = frappe.as_unicode(exc)
	if msg:
		return msg
	if getattr(exc, "args", None) and exc.args:
		return frappe.as_unicode(exc.args[0])
	logs = getattr(frappe.local, "message_log", None) or []
	if logs:
		last = logs[-1]
		if isinstance(last, dict):
			return frappe.as_unicode(last.get("message") or last)
		return frappe.as_unicode(last)
	return _("Unknown error — check Error Log")


@frappe.whitelist()
def get_recent_containers(yard: str | None = None, limit: int = 10):
	yard = (yard or "").strip()
	limit = max(1, min(cint(limit) or 10, 20))
	filters = {
		"docstatus": 1,
		"container_number": ["is", "set"],
	}
	if yard:
		filters["yard"] = yard

	history = frappe.get_all(
		"EIR",
		filters=filters,
		fields=["container_number", "gate_pass_type", "container_type", "yard", "creation"],
		order_by="creation desc",
		limit_page_length=limit * 5,
	)

	seen = set()
	picked = []
	for row in history:
		container = (row.container_number or "").strip()
		if not container or container in seen:
			continue
		seen.add(container)
		picked.append(row)
		if len(picked) >= limit:
			break

	warehouses = {}
	if picked:
		for sn in frappe.get_all(
			"Serial No",
			filters={"name": ["in", [row.container_number for row in picked]]},
			fields=["name", "warehouse"],
		):
			warehouses[sn.name] = sn.warehouse

	results = []
	for row in picked:
		in_yard = bool(warehouses.get(row.container_number))
		results.append(
			{
				"container_number": row.container_number,
				"gate_pass_type": row.gate_pass_type,
				"container_type": row.container_type,
				"yard": row.yard,
				"suggested_type": "OUT" if in_yard else "IN",
				"label": "{} · {}".format(
					row.container_number,
					_("In yard") if in_yard else _("Not in yard"),
				),
			}
		)
	return results


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def container_number_query(doctype, txt, searchfield, start, page_len, filters):
	txt = (txt or "").strip()
	rows = frappe.db.sql(
		"""
		select
			sn.name,
			sn.item_code,
			ifnull(sn.warehouse, '') as warehouse,
			ifnull(sn.status, '') as status,
			(
				select pw.name
				from `tabWaybill Container` wc
				inner join `tabProject Waybill` pw on pw.name = wc.parent
				where wc.parenttype = 'Project Waybill'
					and wc.container_number = sn.name
					and pw.docstatus < 2
				order by
					case
						when ifnull(pw.status, '') not in ('Delivered', 'Canceled') then 0
						else 1
					end,
					pw.modified desc
				limit 1
			) as waybill
		from `tabSerial No` sn
		where sn.name like %(txt)s
			or sn.serial_no like %(txt)s
			or ifnull(sn.warehouse, '') like %(txt)s
			or sn.item_code like %(txt)s
		order by
			case when ifnull(sn.warehouse, '') != '' then 0 else 1 end,
			sn.modified desc
		limit %(start)s, %(page_len)s
		""",
		{
			"txt": f"%{txt}%",
			"start": cint(start),
			"page_len": cint(page_len) or 20,
		},
		as_dict=True,
	)

	results = []
	for row in rows:
		in_yard = bool(row.warehouse)
		parts = []
		if row.item_code:
			parts.append(row.item_code)
		if in_yard:
			parts.append(row.warehouse)
			parts.append(_("In yard"))
		else:
			parts.append(_("Not in yard"))
		if row.waybill:
			parts.append(row.waybill)
		results.append([row.name, " · ".join(parts)])
	return results


@frappe.whitelist()
def get_container_defaults(container_number: str | None = None):
	container = (container_number or "").strip()
	if not container:
		return {}

	result = frappe._dict(
		{
			"container_number": container,
			"container_type": None,
			"yard": None,
			"gate_pass_type": "IN",
			"customer": None,
			"transporter": None,
			"vehicle": None,
			"driver": None,
			"driver_name": None,
			"project_waybill": None,
			"destination": None,
		}
	)

	serial_doc = frappe.db.get_value(
		"Serial No",
		container,
		["name", "item_code", "warehouse", "status"],
		as_dict=True,
	)
	if serial_doc:
		if serial_doc.item_code in ("20DC", "40DC", "20HC", "40HC"):
			result.container_type = serial_doc.item_code
		if serial_doc.warehouse:
			result.yard = serial_doc.warehouse
			result.gate_pass_type = "OUT"
		else:
			result.gate_pass_type = "IN"

	waybill = _latest_waybill_for_container(container)
	if waybill:
		result.project_waybill = waybill.name
		result.customer = waybill.customer
		result.transporter = waybill.transporter
		result.vehicle = waybill.vehicle
		result.driver = waybill.driver
		result.driver_name = waybill.driver_name
		result.destination = waybill.delivery_location or waybill.offloading_point or None
		if not result.container_type:
			ctype = frappe.db.get_value(
				"Waybill Container",
				{
					"parent": waybill.name,
					"parenttype": "Project Waybill",
					"container_number": container,
				},
				"container_type",
			)
			if ctype:
				result.container_type = ctype

	if not result.vehicle or not result.driver:
		last_eir = frappe.db.get_value(
			"EIR",
			{"container_number": container, "docstatus": 1},
			["vehicle", "driver", "driver_name", "transporter", "customer", "yard"],
			order_by="creation desc",
			as_dict=True,
		)
		if last_eir:
			result.vehicle = result.vehicle or last_eir.vehicle
			result.driver = result.driver or last_eir.driver
			result.driver_name = result.driver_name or last_eir.driver_name
			result.transporter = result.transporter or last_eir.transporter
			result.customer = result.customer or last_eir.customer
			if not result.yard and last_eir.yard and result.gate_pass_type == "OUT":
				result.yard = last_eir.yard

	if result.driver and not result.driver_name:
		result.driver_name = frappe.db.get_value("Driver", result.driver, "full_name")

	return result


def _latest_waybill_for_container(container: str):
	select_fields = [
		"pw.name",
		"pw.customer",
		"pw.transporter",
		"pw.vehicle",
		"pw.driver",
		"pw.driver_name",
		"pw.status",
		"pw.docstatus",
	]
	for optional in ("delivery_location", "offloading_point"):
		if frappe.db.has_column("Project Waybill", optional):
			select_fields.append(f"pw.{optional}")

	rows = frappe.db.sql(
		f"""
		select {", ".join(select_fields)}
		from `tabWaybill Container` wc
		inner join `tabProject Waybill` pw on pw.name = wc.parent
		where wc.parenttype = 'Project Waybill'
			and wc.container_number = %(container)s
			and pw.docstatus < 2
		order by
			case
				when ifnull(pw.status, '') not in ('Delivered', 'Canceled') then 0
				else 1
			end,
			pw.modified desc
		limit 1
		""",
		{"container": container},
		as_dict=True,
	)
	if not rows:
		return None
	row = rows[0]
	row.delivery_location = row.get("delivery_location")
	row.offloading_point = row.get("offloading_point")
	return row


def _following_in_remark(out_name: str) -> str:
	return _("Following OUT {0}").format(out_name)


def find_following_in(out_eir: str | None = None):
	out_eir = (out_eir or "").strip()
	if not out_eir:
		return None
	return frappe.db.exists(
		"EIR",
		{
			"gate_pass_type": "IN",
			"docstatus": ["<", 2],
			"remarks": ["like", f"%Following OUT {out_eir}%"],
		},
	)


@frappe.whitelist()
def get_following_in(out_eir: str | None = None):
	return find_following_in(out_eir)


@frappe.whitelist()
def create_following_in(out_eir: str | None = None, to_yard: str | None = None):
	out_eir = (out_eir or "").strip()
	to_yard = (to_yard or "").strip()
	if not out_eir:
		frappe.throw(_("OUT EIR is required."))

	out_doc = frappe.get_doc("EIR", out_eir)
	if out_doc.gate_pass_type != "OUT":
		frappe.throw(_("Only an OUT EIR can create a following IN."))
	if out_doc.docstatus != 1:
		frappe.throw(_("Submit the OUT EIR first."))
	if not out_doc.container_number:
		frappe.throw(_("OUT EIR has no container number."))
	if not to_yard:
		destination = (out_doc.destination or "").strip()
		if destination and frappe.db.exists("Warehouse", destination):
			to_yard = destination
	if not to_yard:
		frappe.throw(_("Please select the To yard for the following IN."))
	if not frappe.db.exists("Warehouse", to_yard):
		frappe.throw(_("To yard {0} is not a valid Warehouse.").format(to_yard))
	if to_yard == out_doc.yard:
		frappe.throw(_("To yard must be different from the OUT From yard."))

	existing = find_following_in(out_doc.name)
	if existing:
		return existing

	in_doc = frappe.new_doc("EIR")
	in_doc.gate_pass_type = "IN"
	in_doc.container_number = out_doc.container_number
	in_doc.container_type = out_doc.container_type
	in_doc.customer = out_doc.customer
	in_doc.transporter = out_doc.transporter
	in_doc.vehicle = out_doc.vehicle
	in_doc.driver = out_doc.driver
	in_doc.yard = to_yard
	in_doc.gate_in_time = now_datetime()
	in_doc.gate_out_time = None
	in_doc.days_in_yard = 0
	in_doc.remarks = _following_in_remark(out_doc.name)
	in_doc.flags.ignore_permissions = True
	in_doc.insert()
	return in_doc.name


def _following_out_remark(in_name: str) -> str:
	return _("Following IN {0}").format(in_name)


def find_following_out(in_eir: str | None = None):
	in_eir = (in_eir or "").strip()
	if not in_eir:
		return None
	return frappe.db.exists(
		"EIR",
		{
			"gate_pass_type": "OUT",
			"docstatus": ["<", 2],
			"remarks": ["like", f"%Following IN {in_eir}%"],
		},
	)


@frappe.whitelist()
def get_following_out(in_eir: str | None = None):
	return find_following_out(in_eir)


@frappe.whitelist()
def create_following_out(in_eir: str | None = None, destination: str | None = None):
	in_eir = (in_eir or "").strip()
	destination = (destination or "").strip()
	if not in_eir:
		frappe.throw(_("IN EIR is required."))

	in_doc = frappe.get_doc("EIR", in_eir)
	if in_doc.gate_pass_type != "IN":
		frappe.throw(_("Only an IN EIR can create a following OUT."))
	if in_doc.docstatus != 1:
		frappe.throw(_("Submit the IN EIR first."))
	if not in_doc.container_number:
		frappe.throw(_("IN EIR has no container number."))
	if not in_doc.yard:
		frappe.throw(_("IN EIR has no yard."))
	if not destination:
		frappe.throw(_("Please select the To yard for the following OUT."))
	if not frappe.db.exists("Warehouse", destination):
		frappe.throw(_("To yard {0} is not a valid Warehouse.").format(destination))
	if destination == in_doc.yard:
		frappe.throw(_("To yard must be different from the IN yard."))

	existing = find_following_out(in_doc.name)
	if existing:
		return existing

	out_doc = frappe.new_doc("EIR")
	out_doc.gate_pass_type = "OUT"
	out_doc.container_number = in_doc.container_number
	out_doc.container_type = in_doc.container_type
	out_doc.customer = in_doc.customer
	out_doc.transporter = in_doc.transporter
	out_doc.vehicle = in_doc.vehicle
	out_doc.driver = in_doc.driver
	out_doc.yard = in_doc.yard
	out_doc.destination = destination
	out_doc.gate_out_time = now_datetime()
	out_doc.gate_in_time = in_doc.gate_in_time
	if out_doc.gate_in_time and out_doc.gate_out_time:
		out_doc.days_in_yard = max(
			0, date_diff(getdate(out_doc.gate_out_time), getdate(out_doc.gate_in_time))
		)
	else:
		out_doc.days_in_yard = 0
	out_doc.remarks = _following_out_remark(in_doc.name)
	out_doc.insert()
	return out_doc.name


@frappe.whitelist()
def get_inbound_summary(
	inbound_entry: str | None = None,
	container_number: str | None = None,
):
	inbound_entry = (inbound_entry or "").strip()
	container_number = (container_number or "").strip()
	if not inbound_entry:
		return None
	if not frappe.db.exists("Inbound Entry", inbound_entry):
		return None

	doc = frappe.get_doc("Inbound Entry", inbound_entry)
	from fleeto.fleeto.doctype.inbound_entry.inbound_entry import count_inbound_containers

	counts = count_inbound_containers(doc.get("containers") or [])
	container_status = None
	container_size = None
	for row in doc.get("containers") or []:
		if (row.container_number or "").strip().upper() != container_number.upper():
			continue
		container_status = (row.status or "Expected").strip()
		container_size = (row.size or "").strip() or None
		break

	eta = doc.eta
	days_left = None
	if eta:
		days_left = date_diff(getdate(eta), getdate())

	return {
		"name": doc.name,
		"project": doc.project,
		"line": doc.line,
		"agent": doc.agent,
		"vessel_name": doc.vessel_name,
		"voyage": doc.voyage,
		"eta": eta,
		"days_left": days_left,
		"received": counts["received"],
		"remaining": counts["remaining"],
		"docstatus": cint(doc.docstatus),
		"container_status": container_status,
		"container_size": container_size,
	}


@frappe.whitelist()
def find_inbound_for_container(container_number: str | None = None):
	container_number = (container_number or "").strip()
	if not container_number:
		return None
	if not frappe.db.exists("DocType", "Inbound Container"):
		return None

	row = frappe.db.sql(
		"""
		select ic.parent, ic.size, ic.status
		from `tabInbound Container` ic
		inner join `tabInbound Entry` ie on ie.name = ic.parent
		where ic.parenttype = 'Inbound Entry'
			and ic.container_number = %s
			and ie.docstatus = 1
		order by
			case when ifnull(ic.status, 'Expected') = 'Expected' then 0 else 1 end,
			ie.modified desc
		limit 1
		""",
		(container_number,),
		as_dict=True,
	)
	if not row:
		return None
	return {
		"inbound_entry": row[0].parent,
		"size": (row[0].size or "").strip() or None,
		"status": (row[0].status or "Expected").strip(),
	}


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def inbound_entry_query(doctype, txt, searchfield, start, page_len, filters):
	filters = filters or {}
	container = (filters.get("container_number") or "").strip()
	txt = (txt or "").strip()
	start = cint(start)
	page_len = cint(page_len) or 20

	conditions = ["ie.docstatus = 1"]
	values = {}

	if txt:
		conditions.append(
			"""(
				ie.name like %(txt)s
				or ifnull(ie.project, '') like %(txt)s
				or ifnull(ie.line, '') like %(txt)s
				or ifnull(ie.vessel_name, '') like %(txt)s
				or ifnull(ie.voyage, '') like %(txt)s
			)"""
		)
		values["txt"] = f"%{txt}%"

	join_sql = ""
	if container:
		join_sql = """
			inner join `tabInbound Container` ic
				on ic.parent = ie.name
				and ic.parenttype = 'Inbound Entry'
				and ic.container_number = %(container)s
		"""
		values["container"] = container

	where_sql = " and ".join(conditions)
	return frappe.db.sql(
		f"""
		select ie.name, ie.project, ie.line, ie.vessel_name, ie.eta
		from `tabInbound Entry` ie
		{join_sql}
		where {where_sql}
		order by ie.modified desc
		limit %(start)s, %(page_len)s
		""",
		{**values, "start": start, "page_len": page_len},
	)


@frappe.whitelist()
def get_last_gate_in(
	container_number: str | None = None,
	yard: str | None = None,
	exclude: str | None = None,
	gate_out_time: str | None = None,
):
	container_number = (container_number or "").strip()
	yard = (yard or "").strip()
	if not container_number or not yard:
		return None

	filters = {
		"container_number": container_number,
		"yard": yard,
		"gate_pass_type": "IN",
		"docstatus": 1,
	}
	exclude = (exclude or "").strip()
	if exclude and not exclude.startswith("new-"):
		filters["name"] = ["!=", exclude]

	fields = ["name", "gate_in_time", "customer"]
	if frappe.db.has_column("EIR", "inbound_entry"):
		fields.append("inbound_entry")
	if frappe.db.has_column("EIR", "project"):
		fields.append("project")
	row = frappe.db.get_value(
		"EIR",
		filters,
		fields,
		order_by="gate_in_time desc, creation desc",
		as_dict=True,
	)
	if not row or not row.gate_in_time:
		return None

	out_dt = get_datetime(gate_out_time) if gate_out_time else now_datetime()
	return {
		"gate_in_time": row.gate_in_time,
		"days_in_yard": max(0, date_diff(getdate(out_dt), getdate(row.gate_in_time))),
		"customer": _customer_from_in_row(row),
		"project": _project_from_in_row(row),
	}


def _customer_from_in_row(row):
	if not row:
		return ""
	customer = (row.get("customer") if hasattr(row, "get") else row.customer) or ""
	customer = cstr(customer).strip()
	if customer:
		return customer
	inbound = ""
	if hasattr(row, "get"):
		inbound = (row.get("inbound_entry") or "").strip()
	else:
		inbound = (getattr(row, "inbound_entry", None) or "").strip()
	if not inbound or not frappe.db.exists("DocType", "Inbound Entry"):
		return ""
	line = (frappe.db.get_value("Inbound Entry", inbound, "line") or "").strip()
	if line:
		return line
	return (frappe.db.get_value("Inbound Entry", inbound, "agent") or "").strip()


def _project_from_in_row(row):
	if not row:
		return ""
	if hasattr(row, "get"):
		project = (row.get("project") or "").strip()
		inbound = (row.get("inbound_entry") or "").strip()
	else:
		project = (getattr(row, "project", None) or "").strip()
		inbound = (getattr(row, "inbound_entry", None) or "").strip()
	if project:
		return project
	if not inbound or not frappe.db.exists("DocType", "Inbound Entry"):
		return ""
	return (frappe.db.get_value("Inbound Entry", inbound, "project") or "").strip()


@frappe.whitelist()
def suggest_stay_tariff(
	customer: str | None = None,
	container_type: str | None = None,
	yard: str | None = None,
	on_date: str | None = None,
	project: str | None = None,
	days_in_yard: int | None = None,
	project_waybill: str | None = None,
	inbound_entry: str | None = None,
):
	project = (project or "").strip()
	if not project:
		waybill = (project_waybill or "").strip()
		if waybill and frappe.db.exists("Project Waybill", waybill):
			project = (frappe.db.get_value("Project Waybill", waybill, "project") or "").strip()
		elif (inbound_entry or "").strip() and frappe.db.exists("DocType", "Inbound Entry"):
			project = (frappe.db.get_value("Inbound Entry", inbound_entry.strip(), "project") or "").strip()

	on_date = getdate(on_date) if on_date else getdate()
	tariff = find_stay_tariff(
		customer,
		container_type,
		yard,
		on_date,
		project=project,
	)
	if not tariff:
		return None
	lines, total = calculate_stay_charge(cint(days_in_yard), tariff.slabs)
	return {
		"name": tariff.name,
		"currency": tariff.currency,
		"lolo": flt(tariff.lolo),
		"stay_charge_total": total,
		"lines": lines,
	}


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def stay_tariff_query(doctype, txt, searchfield, start, page_len, filters):
	filters = filters or {}
	customer = (filters.get("customer") or "").strip()
	project = (filters.get("project") or "").strip()
	container_type = (filters.get("container_type") or "").strip()
	yard = (filters.get("yard") or "").strip()
	txt = (txt or "").strip()
	start = cint(start)
	page_len = cint(page_len) or 20

	conditions = ["t.docstatus = 1"]
	values = {}
	if txt:
		conditions.append(
			"""(
				t.name like %(txt)s
				or ifnull(t.customer, '') like %(txt)s
				or ifnull(t.project, '') like %(txt)s
			)"""
		)
		values["txt"] = f"%{txt}%"
	if customer:
		conditions.append("(ifnull(t.customer, '') = '' or t.customer = %(customer)s)")
		values["customer"] = customer
	if project:
		conditions.append("(ifnull(t.project, '') = '' or t.project = %(project)s)")
		values["project"] = project
	if container_type:
		conditions.append("(ifnull(t.container_type, '') = '' or t.container_type = %(container_type)s)")
		values["container_type"] = container_type
	if yard:
		conditions.append("(ifnull(t.yard, '') = '' or t.yard = %(yard)s)")
		values["yard"] = yard

	where_sql = " and ".join(conditions)
	return frappe.db.sql(
		f"""
		select t.name, t.customer, t.project, t.container_type, t.yard
		from `tabContainer Stay Tariff` t
		where {where_sql}
		order by
			case when ifnull(t.customer, '') = %(customer_rank)s then 0 else 1 end,
			case when ifnull(t.project, '') = %(project_rank)s then 0 else 1 end,
			t.valid_from desc,
			t.modified desc
		limit %(start)s, %(page_len)s
		""",
		{
			**values,
			"customer_rank": customer,
			"project_rank": project,
			"start": start,
			"page_len": page_len,
		},
	)
