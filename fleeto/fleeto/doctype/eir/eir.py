import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import date_diff, get_datetime, getdate, now_datetime


class EIR(Document):
	def validate(self):
		self._normalize_times_and_days()

	def before_submit(self):
		self._normalize_times_and_days()
		self.validate_and_prepare_container()

	def on_submit(self):
		self.create_stock_entry()

	def on_cancel(self):
		self.cancel_stock_entry()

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
			frappe.throw(
				_("Stock Entry already exists for this gate pass: <b>{0}</b>").format(self.stock_entry_ref)
			)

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

	gate_in_time = frappe.db.get_value(
		"EIR",
		filters,
		"gate_in_time",
		order_by="gate_in_time desc, creation desc",
	)
	if not gate_in_time:
		return None

	out_dt = get_datetime(gate_out_time) if gate_out_time else now_datetime()
	return {
		"gate_in_time": gate_in_time,
		"days_in_yard": max(0, date_diff(getdate(out_dt), getdate(gate_in_time))),
	}
