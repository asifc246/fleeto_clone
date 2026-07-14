import frappe
from erpnext.accounts.utils import get_currency_precision
from frappe import _
from frappe.utils import flt


def _normalize_expense_type(value: str) -> str:
	return (value or "").strip()


def round_company_currency_amount(amount, company: str) -> float:
	precision = frappe.get_precision("Journal Entry Account", "credit_in_account_currency")
	if precision is None:
		precision = get_currency_precision()
	return flt(amount, precision or 2)


def get_trip_expense_payable_amount(trip_expense) -> float:
	if isinstance(trip_expense, dict | frappe._dict):
		journal_entry = (trip_expense.get("journal_entry") or "").strip()
		if journal_entry and frappe.db.exists("Journal Entry", journal_entry):
			je_amount = flt(
				frappe.db.get_value("Journal Entry", journal_entry, "total_credit")
				or frappe.db.get_value("Journal Entry", journal_entry, "total_debit")
			)
			if je_amount:
				return je_amount
		return flt(trip_expense.get("amount"))

	if isinstance(trip_expense, str):
		trip_expense = frappe.get_doc("Fleet Trip Expense", trip_expense)

	journal_entry = (trip_expense.journal_entry or "").strip()
	if journal_entry and frappe.db.exists("Journal Entry", journal_entry):
		je_amount = flt(
			frappe.db.get_value("Journal Entry", journal_entry, "total_credit")
			or frappe.db.get_value("Journal Entry", journal_entry, "total_debit")
		)
		if je_amount:
			return je_amount

	return flt(trip_expense.amount)


def _get_trip_expense_payment_status(paid_amount: float, outstanding_amount: float) -> str:
	if paid_amount <= 0:
		return "Unpaid"
	if outstanding_amount > 0:
		return "Partially Paid"
	return "Paid"


def enrich_trip_expense_row_for_display(row) -> dict:
	row = frappe._dict(row)
	if (row.status or "").strip() != "Posted":
		return row

	payable_amount = get_trip_expense_payable_amount(row)
	paid_amount = flt(row.paid_amount)
	outstanding_amount = max(payable_amount - paid_amount, 0)
	row.amount = payable_amount
	row.paid_amount = paid_amount
	row.outstanding_amount = outstanding_amount
	row.payment_status = _get_trip_expense_payment_status(paid_amount, outstanding_amount)
	return row


def sync_trip_expense_amount_from_journal(trip_expense):
	payable_amount = get_trip_expense_payable_amount(trip_expense)
	if isinstance(trip_expense, str):
		trip_expense = frappe.get_doc("Fleet Trip Expense", trip_expense)

	if flt(trip_expense.amount) == payable_amount:
		return payable_amount

	trip_expense.db_set("amount", payable_amount, update_modified=False)
	return payable_amount


def _get_waybill_expense_account_mappings():
	if not frappe.db.exists("DocType", "Waybill Expense Account Settings"):
		return []
	if not frappe.db.exists("Waybill Expense Account Settings", "Waybill Expense Account Settings"):
		return []
	settings = frappe.get_single("Waybill Expense Account Settings")
	return settings.get("mappings") or []


def _get_expense_accrual_mappings():
	if not frappe.db.exists("DocType", "Fleeto Settings"):
		return []
	if not frappe.db.exists("Fleeto Settings", "Fleeto Settings"):
		return []
	settings = frappe.get_single("Fleeto Settings")
	return settings.get("expense_accrual_mappings") or []


def _validate_account_for_company(account: str, company: str, title: str) -> str:
	account = (account or "").strip()
	company = (company or "").strip()
	if not account:
		return ""

	account_company = frappe.db.get_value("Account", account, "company")
	if account_company != company:
		frappe.throw(
			_("Account {0} does not belong to company {1}.").format(account, company),
			title=title,
		)
	return account


def get_expense_accrual_accounts(company: str, expense_type: str) -> dict:
	company = (company or "").strip()
	expense_type = _normalize_expense_type(expense_type)
	if not company:
		frappe.throw(_("Company is required."))
	if not expense_type:
		frappe.throw(_("Expense Type is required."))

	for row in _get_expense_accrual_mappings():
		if (row.company or "").strip() != company:
			continue
		if _normalize_expense_type(row.expense_type).lower() != expense_type.lower():
			continue

		expense_account = _validate_account_for_company(
			row.expense_account, company, _("Invalid Expense Account")
		)
		accrual_account = _validate_account_for_company(
			row.accrual_account, company, _("Invalid Accrual Account")
		)
		if expense_account and accrual_account:
			return {
				"expense_account": expense_account,
				"accrual_account": accrual_account,
				"source": "fleeto_settings",
			}

	frappe.throw(
		_(
			"No expense accrual accounts found for Expense Type {0} in company {1}. "
			"Please configure Fleeto Settings > Expense Accrual Mappings."
		).format(expense_type, company),
		title=_("Expense Accrual Accounts Missing"),
	)


def get_mapped_expense_account(company: str, expense_type: str) -> str:
	return get_expense_accrual_accounts(company, expense_type)["expense_account"]


def _get_expense_account_mappings():
	return _get_waybill_expense_account_mappings()


def fetch_trip_expenses_for_way_bill(way_bill_name: str) -> list[dict]:
	if not way_bill_name:
		return []

	return frappe.get_all(
		"Fleet Trip Expense",
		filters={"way_bill": way_bill_name},
		fields=[
			"name",
			"posting_date",
			"expense_type",
			"amount",
			"remarks",
			"status",
			"journal_entry",
			"payment_status",
			"paid_amount",
			"outstanding_amount",
			"payment_entry",
		],
		order_by="creation desc",
	)


def get_driver_payable_account(company: str) -> str:
	frappe.throw(
		_(
			"Driver payment accounts are no longer configured in Fleeto Settings. "
			"Trip expenses are posted as accruals only."
		),
		title=_("Driver Payment Disabled"),
	)


def _get_driver_dimension_field() -> str | None:
	return frappe.db.get_value(
		"Accounting Dimension",
		{"document_type": "Driver", "disabled": 0},
		"fieldname",
	)


def _get_vehicle_dimension_field() -> str | None:
	return frappe.db.get_value(
		"Accounting Dimension",
		{"document_type": "Vehicle", "disabled": 0},
		"fieldname",
	)


def _apply_driver_dimension(row, driver: str, driver_field: str | None):
	if driver_field and driver:
		row.set(driver_field, driver)


def _apply_vehicle_dimension(row, vehicle: str, vehicle_field: str | None):
	if vehicle_field and vehicle:
		row.set(vehicle_field, vehicle)


def get_driver_accounting_details(driver: str) -> dict:
	if not driver:
		frappe.throw(_("Driver is required for expense journal entries."))

	driver_name = frappe.db.get_value("Driver", driver, "full_name") or driver
	employee = (frappe.db.get_value("Driver", driver, "employee") or "").strip()
	if not employee:
		frappe.throw(
			_("Driver {0} must be linked to an Employee before posting trip expenses.").format(driver_name),
			title=_("Employee Link Required"),
		)
	if not frappe.db.exists("Employee", employee):
		frappe.throw(
			_("Employee {0} linked to driver {1} was not found.").format(employee, driver_name),
			title=_("Employee Not Found"),
		)

	return {
		"driver": driver,
		"driver_name": driver_name,
		"party_type": "Employee",
		"party": employee,
	}


def _apply_party(row, party_type: str, party: str):
	row.party_type = party_type
	row.party = party


def _get_way_bill_or_throw(way_bill_name: str):
	if not way_bill_name:
		frappe.throw(_("Project Waybill name is required."))
	if not frappe.db.exists("Project Waybill", way_bill_name):
		frappe.throw(_("Project Waybill {0} not found.").format(way_bill_name))
	return frappe.get_doc("Project Waybill", way_bill_name)


def _lock_trip_expense_row(trip_expense_name: str):
	frappe.db.sql(
		"""
		SELECT name
		FROM `tabFleet Trip Expense`
		WHERE name = %s
		FOR UPDATE
		""",
		(trip_expense_name,),
	)


def _get_way_bill_project(way_bill) -> str | None:
	project = (way_bill.get("project") or "").strip()
	if project:
		return project
	way_bill_name = (way_bill.get("name") or "").strip()
	if way_bill_name:
		return (frappe.db.get_value("Project Waybill", way_bill_name, "project") or "").strip() or None
	return None


def _get_cost_center_for_way_bill(way_bill) -> str | None:
	project = _get_way_bill_project(way_bill)
	if project:
		cost_center = frappe.db.get_value("Project", project, "cost_center")
		if cost_center:
			return cost_center
	return frappe.get_cached_value("Company", way_bill.company, "cost_center")


DIESEL_EXPENSE_TYPE = "Diesel"
TRIP_MONEY_EXPENSE_TYPE = "Trip Money"


def _get_way_bill_trip_expense_name(way_bill_name: str, expense_type: str) -> str | None:
	return frappe.db.get_value(
		"Fleet Trip Expense",
		{
			"way_bill": way_bill_name,
			"expense_type": expense_type,
			"docstatus": ["<", 2],
			"status": ["!=", "Cancelled"],
		},
		"name",
		order_by="creation desc",
	)


@frappe.whitelist()
def get_trip_money_expense_status(way_bill_name: str):
	way_bill_name = (way_bill_name or "").strip()
	if not way_bill_name:
		return {}

	way_bill = _get_way_bill_or_throw(way_bill_name)
	expense_name = _get_way_bill_trip_expense_name(way_bill_name, TRIP_MONEY_EXPENSE_TYPE)
	posted = bool(
		expense_name and int(frappe.db.get_value("Fleet Trip Expense", expense_name, "docstatus") or 0) == 1
	)
	return {
		"way_bill": way_bill_name,
		"trip_expense": expense_name,
		"trip_expense_posted": posted,
		"suggested_amount": flt(way_bill.total_trip_amount),
	}


def _is_diesel_expense(expense_type: str) -> bool:
	return _normalize_expense_type(expense_type).lower() == DIESEL_EXPENSE_TYPE.lower()


def _get_way_bill_expense_remark(way_bill) -> str:
	driver = (getattr(way_bill, "driver", None) or way_bill.get("driver") or "").strip()
	vehicle = (getattr(way_bill, "vehicle", None) or way_bill.get("vehicle") or "").strip()
	driver_name = (frappe.db.get_value("Driver", driver, "full_name") or driver) if driver else ""

	parts = []
	if driver_name:
		parts.append(driver_name)
	if vehicle:
		parts.append(vehicle)
	return " / ".join(parts)


def _append_journal_row(
	je,
	*,
	account: str,
	amount: float,
	is_debit: bool,
	user_remark: str,
	project: str | None = None,
	cost_center: str | None = None,
	driver: str | None = None,
	driver_field: str | None = None,
	vehicle: str | None = None,
	vehicle_field: str | None = None,
	party_type: str | None = None,
	party: str | None = None,
	apply_dimensions: bool = True,
):
	row = je.append("accounts", {})
	row.account = account
	if is_debit:
		row.debit_in_account_currency = amount
	else:
		row.credit_in_account_currency = amount
	row.user_remark = user_remark
	if party_type and party:
		_apply_party(row, party_type, party)
	# Accounting dimensions only on مدين (debit)
	if apply_dimensions:
		_apply_driver_dimension(row, driver, driver_field)
		_apply_vehicle_dimension(row, vehicle, vehicle_field)
		if project:
			row.project = project
		if cost_center:
			row.cost_center = cost_center
	return row


def _create_journal_entry(trip_expense, way_bill):
	amount = round_company_currency_amount(trip_expense.amount, trip_expense.company)
	if flt(trip_expense.amount) != amount:
		trip_expense.db_set("amount", amount, update_modified=False)

	accrual_accounts = get_expense_accrual_accounts(trip_expense.company, trip_expense.expense_type)
	expense_account = accrual_accounts["expense_account"]
	accrual_account = accrual_accounts["accrual_account"]
	project = _get_way_bill_project(way_bill)
	cost_center = _get_cost_center_for_way_bill(way_bill)
	expense_type = trip_expense.expense_type
	vehicle = (way_bill.vehicle or "").strip()
	if not vehicle:
		frappe.throw(
			_("Vehicle is required before posting trip expense journal entries."),
			title=_("Vehicle Required"),
		)

	vehicle_field = _get_vehicle_dimension_field()
	fleet_remark = _get_way_bill_expense_remark(way_bill)
	row_remark = (trip_expense.remarks or "").strip() or fleet_remark or expense_type

	je = frappe.new_doc("Journal Entry")
	je.voucher_type = "Journal Entry"
	je.company = trip_expense.company
	je.posting_date = trip_expense.posting_date or frappe.utils.today()
	if project:
		je.project = project

	je.user_remark = _("Expense accrual {0} / Project Waybill {1} / {2}").format(
		expense_type,
		way_bill.name,
		fleet_remark or row_remark,
	)
	_append_journal_row(
		je,
		account=expense_account,
		amount=amount,
		is_debit=True,
		user_remark=row_remark,
		project=project,
		cost_center=cost_center,
		vehicle=vehicle,
		vehicle_field=vehicle_field,
		apply_dimensions=True,
	)

	accrual_kwargs = {
		"amount": amount,
		"apply_dimensions": False,
	}
	if _is_diesel_expense(expense_type):
		accrual_user_remark = _("Expense accrual for {0}").format(expense_type)
	else:
		driver = (way_bill.driver or "").strip()
		driver_details = get_driver_accounting_details(driver)
		accrual_kwargs["party_type"] = driver_details["party_type"]
		accrual_kwargs["party"] = driver_details["party"]
		accrual_user_remark = _("Driver payable for {0}").format(expense_type)

	_append_journal_row(
		je,
		account=accrual_account,
		is_debit=False,
		user_remark=accrual_user_remark,
		**accrual_kwargs,
	)

	je.set_missing_values()
	je.insert(ignore_permissions=True)
	return je


def post_trip_expense(trip_expense_name: str):
	if not trip_expense_name:
		frappe.throw(_("Trip Expense name is required."))
	if not frappe.db.exists("Fleet Trip Expense", trip_expense_name):
		frappe.throw(_("Trip Expense {0} not found.").format(trip_expense_name))

	trip_expense = frappe.get_doc("Fleet Trip Expense", trip_expense_name)
	if int(trip_expense.docstatus or 0) == 1:
		return trip_expense

	way_bill = _get_way_bill_or_throw(trip_expense.way_bill)
	if int(way_bill.docstatus or 0) != 1:
		frappe.throw(
			_("Project Waybill {0} must be submitted before posting Trip Expense.").format(way_bill.name),
			title=_("Project Waybill Not Submitted"),
		)

	if not trip_expense.journal_entry:
		result = create_accounting_entry_for_trip_expense(trip_expense.name)
		trip_expense.reload()
		journal_entry = frappe.get_doc("Journal Entry", result["name"])
		if int(journal_entry.docstatus or 0) == 0:
			journal_entry.flags.ignore_permissions = True
			journal_entry.submit()
		sync_trip_expense_amount_from_journal(trip_expense)

	if int(trip_expense.docstatus or 0) == 0:
		trip_expense.flags.ignore_permissions = True
		trip_expense.submit()
		trip_expense.reload()

	if (
		not trip_expense.journal_entry
		or int(frappe.db.get_value("Journal Entry", trip_expense.journal_entry, "docstatus") or 0) != 1
	):
		frappe.throw(
			_("Journal Entry must be submitted before Trip Expense {0} can be posted.").format(
				trip_expense.name
			),
			title=_("Journal Entry Required"),
		)

	return trip_expense


@frappe.whitelist()
def post_trip_expense_api(trip_expense_name: str):
	trip_expense = post_trip_expense(trip_expense_name)
	return {
		"name": trip_expense.name,
		"journal_entry": trip_expense.journal_entry,
		"message": _("Trip Expense {0} posted with Journal Entry {1}.").format(
			trip_expense.name, trip_expense.journal_entry
		),
	}


@frappe.whitelist()
def get_trip_expense_type_options(company: str | None = None):
	company = (company or "").strip()
	options = []
	for row in _get_expense_accrual_mappings():
		if company and (row.company or "").strip() != company:
			continue
		expense_type = _normalize_expense_type(row.expense_type)
		if expense_type:
			options.append(expense_type)
	for row in _get_waybill_expense_account_mappings():
		if company and (row.company or "").strip() != company:
			continue
		expense_type = _normalize_expense_type(row.expense_type)
		if expense_type:
			options.append(expense_type)
	return list(dict.fromkeys(options))


@frappe.whitelist()
def create_trip_expense_from_way_bill(way_bill_name: str, amount=None, expense_type=None, remarks=None):
	way_bill = _get_way_bill_or_throw(way_bill_name)
	if not way_bill.has_permission("read"):
		frappe.throw(_("You do not have permission to access this Project Waybill."))

	amount_value = frappe.utils.flt(amount)
	if amount_value <= 0:
		frappe.throw(_("Amount must be greater than zero."))

	expense_type = _normalize_expense_type(expense_type)
	if not expense_type:
		frappe.throw(_("Expense Type is required."))

	trip_expense = frappe.new_doc("Fleet Trip Expense")
	trip_expense.way_bill = way_bill.name
	trip_expense.company = way_bill.company
	trip_expense.currency = frappe.db.get_value("Company", way_bill.company, "default_currency")
	trip_expense.posting_date = frappe.utils.today()
	trip_expense.expense_type = expense_type
	trip_expense.amount = amount_value
	trip_expense.remarks = (remarks or "").strip() or _get_way_bill_expense_remark(way_bill)
	trip_expense.status = "Draft"
	trip_expense.insert(ignore_permissions=True)
	posted = post_trip_expense(trip_expense.name)

	return {
		"name": posted.name,
		"journal_entry": posted.journal_entry,
		"message": _("Trip Expense {0} posted with Journal Entry {1}.").format(
			posted.name, posted.journal_entry
		),
	}


@frappe.whitelist()
def create_accounting_entry_for_trip_expense(trip_expense_name: str):
	if not trip_expense_name:
		frappe.throw(_("Trip Expense name is required."))
	if not frappe.db.exists("Fleet Trip Expense", trip_expense_name):
		frappe.throw(_("Trip Expense {0} not found.").format(trip_expense_name))

	_lock_trip_expense_row(trip_expense_name)
	trip_expense = frappe.get_doc("Fleet Trip Expense", trip_expense_name)
	if not trip_expense.has_permission("write"):
		frappe.throw(_("You do not have permission to post this Trip Expense."))
	if trip_expense.journal_entry:
		frappe.throw(_("Trip Expense {0} is already linked to a Journal Entry.").format(trip_expense.name))
	if frappe.utils.flt(trip_expense.amount) <= 0:
		frappe.throw(_("Trip Expense amount must be greater than zero."))

	way_bill = _get_way_bill_or_throw(trip_expense.way_bill)
	journal_entry = _create_journal_entry(trip_expense, way_bill)
	trip_expense.db_set("journal_entry", journal_entry.name)

	return {
		"name": journal_entry.name,
		"trip_expense": trip_expense.name,
		"message": _("Journal Entry {0} created for Trip Expense {1}.").format(
			journal_entry.name, trip_expense.name
		),
	}


@frappe.whitelist()
def get_trip_expenses_html(way_bill_name: str):
	way_bill_name = (way_bill_name or "").strip()
	if not way_bill_name:
		return ""

	expenses = [
		enrich_trip_expense_row_for_display(row) for row in fetch_trip_expenses_for_way_bill(way_bill_name)
	]
	posted_expenses = [row for row in expenses if (row.status or "").strip() == "Posted"]
	total_amount = sum(flt(row.amount) for row in posted_expenses)
	total_paid = sum(flt(row.paid_amount) for row in posted_expenses)
	total_unpaid = sum(
		flt(row.outstanding_amount) for row in posted_expenses if flt(row.outstanding_amount) > 0
	)
	unpaid_expenses = [row.name for row in posted_expenses if flt(row.outstanding_amount) > 0]

	if len(unpaid_expenses) == 1:
		unpaid_link = f"/app/fleet-trip-expense/{unpaid_expenses[0]}"
		unpaid_route = {
			"type": "form",
			"doctype": "Fleet Trip Expense",
			"name": unpaid_expenses[0],
		}
	elif unpaid_expenses:
		unpaid_link = f"/app/fleet-trip-expense?way_bill={way_bill_name}"
		unpaid_route = {
			"type": "list",
			"doctype": "Fleet Trip Expense",
			"filters": {"way_bill": way_bill_name},
		}
	else:
		unpaid_link = None
		unpaid_route = None

	company = frappe.db.get_value("Project Waybill", way_bill_name, "company")
	currency = frappe.db.get_value("Company", company, "default_currency") if company else None

	return frappe.render_template(
		"fleeto/fleeto/doctype/project_waybill/trip_expenses.html",
		{
			"expenses": expenses,
			"total_amount": total_amount,
			"total_paid": total_paid,
			"total_unpaid": total_unpaid,
			"unpaid_link": unpaid_link,
			"unpaid_route": unpaid_route,
			"unpaid_expenses": unpaid_expenses,
			"currency": currency,
		},
	)
