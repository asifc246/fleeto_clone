import frappe
from frappe import _
from frappe.utils import flt


def _normalize_expense_type(value: str) -> str:
	return (value or "").strip()


def _get_expense_account_mappings():
	if not frappe.db.exists("DocType", "Waybill Expense Account Settings"):
		return []
	if not frappe.db.exists("Waybill Expense Account Settings", "Waybill Expense Account Settings"):
		return []
	settings = frappe.get_single("Waybill Expense Account Settings")
	return settings.get("mappings") or []


def fetch_trip_expenses_for_way_bill(way_bill_name: str) -> list[dict]:
	if not way_bill_name:
		return []

	return frappe.get_all(
		"Trip Expense",
		filters={"way_bill": way_bill_name},
		fields=[
			"name",
			"posting_date",
			"expense_type",
			"amount",
			"remarks",
			"status",
			"journal_entry",
		],
		order_by="creation desc",
	)


def get_mapped_expense_account(company: str, expense_type: str) -> str:
	normalized_type = _normalize_expense_type(expense_type)
	if not normalized_type:
		frappe.throw(_("Expense Type is required."))

	for row in _get_expense_account_mappings():
		if (row.company or "").strip() != (company or "").strip():
			continue
		if _normalize_expense_type(row.expense_type).lower() != normalized_type.lower():
			continue
		if row.expense_account:
			return row.expense_account

	frappe.throw(
		_(
			"No expense account mapping found for Expense Type {0} in company {1}. "
			"Please configure it in Waybill Expense Account Settings."
		).format(expense_type, company),
		title=_("Expense Account Mapping Missing"),
	)


def _validate_payable_account_for_company(account: str, company: str) -> str:
	account = (account or "").strip()
	company = (company or "").strip()
	if not account:
		return ""

	account_company = frappe.db.get_value("Account", account, "company")
	if account_company != company:
		frappe.throw(
			_("Account {0} does not belong to company {1}.").format(account, company),
			title=_("Invalid Driver Payable Account"),
		)
	return account


def get_driver_payable_account(company: str) -> str:
	company = (company or "").strip()
	if not company:
		frappe.throw(_("Company is required."))

	if not frappe.db.exists("Fleeto Settings", "Fleeto Settings"):
		frappe.throw(
			_("Default Driver Payable Account is not configured in Fleeto Settings for company {0}.").format(
				company
			),
			title=_("Driver Payable Account Missing"),
		)

	settings = frappe.get_single("Fleeto Settings")

	for row in settings.get("driver_payable_mappings") or []:
		if (row.company or "").strip() != company:
			continue
		if row.driver_payable_account:
			return _validate_payable_account_for_company(row.driver_payable_account, company)

	# Legacy fallback for sites configured before per-company mappings.
	settings_company = (getattr(settings, "company", None) or "").strip()
	legacy_account = (getattr(settings, "default_driver_payable_account", None) or "").strip()
	if legacy_account and (not settings_company or settings_company == company):
		return _validate_payable_account_for_company(legacy_account, company)

	frappe.throw(
		_("Default Driver Payable Account is not configured in Fleeto Settings for company {0}.").format(
			company
		),
		title=_("Driver Payable Account Missing"),
	)


def _get_driver_dimension_field() -> str | None:
	return frappe.db.get_value(
		"Accounting Dimension",
		{"document_type": "Driver", "disabled": 0},
		"fieldname",
	)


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


def _apply_driver_dimension(row, driver: str, driver_field: str | None):
	if driver_field and driver:
		row.set(driver_field, driver)


def _apply_party(row, party_type: str, party: str):
	row.party_type = party_type
	row.party = party


def _get_way_bill_or_throw(way_bill_name: str):
	if not way_bill_name:
		frappe.throw(_("Way Bill name is required."))
	if not frappe.db.exists("Way Bill", way_bill_name):
		frappe.throw(_("Way Bill {0} not found.").format(way_bill_name))
	return frappe.get_doc("Way Bill", way_bill_name)


def _lock_trip_expense_row(trip_expense_name: str):
	frappe.db.sql(
		"""
		SELECT name
		FROM `tabTrip Expense`
		WHERE name = %s
		FOR UPDATE
		""",
		(trip_expense_name,),
	)


def _create_journal_entry(trip_expense, way_bill):
	amount = frappe.utils.flt(trip_expense.amount)
	expense_account = get_mapped_expense_account(trip_expense.company, trip_expense.expense_type)
	payable_account = get_driver_payable_account(trip_expense.company)
	driver_details = get_driver_accounting_details(way_bill.driver)
	driver_field = _get_driver_dimension_field()

	je = frappe.new_doc("Journal Entry")
	je.voucher_type = "Journal Entry"
	je.company = trip_expense.company
	je.posting_date = trip_expense.posting_date or frappe.utils.today()
	je.user_remark = _("Trip Expense {0} / Way Bill {1} / Driver: {2}").format(
		trip_expense.name, way_bill.name, driver_details["driver_name"]
	)

	if way_bill.get("project"):
		je.project = way_bill.project

	debit_row = je.append("accounts", {})
	debit_row.account = expense_account
	debit_row.debit_in_account_currency = amount
	debit_row.user_remark = trip_expense.remarks or trip_expense.expense_type
	_apply_driver_dimension(debit_row, driver_details["driver"], driver_field)
	if way_bill.get("project"):
		debit_row.project = way_bill.project

	credit_row = je.append("accounts", {})
	credit_row.account = payable_account
	credit_row.credit_in_account_currency = amount
	credit_row.user_remark = _("Payable to driver {0}").format(driver_details["driver_name"])
	_apply_party(credit_row, driver_details["party_type"], driver_details["party"])
	_apply_driver_dimension(credit_row, driver_details["driver"], driver_field)
	if way_bill.get("project"):
		credit_row.project = way_bill.project

	je.set_missing_values()
	je.insert(ignore_permissions=True)
	return je


@frappe.whitelist()
def get_trip_expense_type_options(company: str | None = None):
	company = (company or "").strip()
	options = []
	for row in _get_expense_account_mappings():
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
		frappe.throw(_("You do not have permission to access this Way Bill."))

	amount_value = frappe.utils.flt(amount)
	if amount_value <= 0:
		frappe.throw(_("Amount must be greater than zero."))

	expense_type = _normalize_expense_type(expense_type)
	if not expense_type:
		frappe.throw(_("Expense Type is required."))

	trip_expense = frappe.new_doc("Trip Expense")
	trip_expense.way_bill = way_bill.name
	trip_expense.company = way_bill.company
	trip_expense.currency = frappe.db.get_value("Company", way_bill.company, "default_currency")
	trip_expense.posting_date = frappe.utils.today()
	trip_expense.expense_type = expense_type
	trip_expense.amount = amount_value
	trip_expense.remarks = remarks
	trip_expense.status = "Draft"
	trip_expense.insert(ignore_permissions=True)

	return {
		"name": trip_expense.name,
		"message": _("Trip Expense {0} created successfully.").format(trip_expense.name),
	}


@frappe.whitelist()
def create_accounting_entry_for_trip_expense(trip_expense_name: str):
	if not trip_expense_name:
		frappe.throw(_("Trip Expense name is required."))
	if not frappe.db.exists("Trip Expense", trip_expense_name):
		frappe.throw(_("Trip Expense {0} not found.").format(trip_expense_name))

	_lock_trip_expense_row(trip_expense_name)
	trip_expense = frappe.get_doc("Trip Expense", trip_expense_name)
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

	expenses = fetch_trip_expenses_for_way_bill(way_bill_name)
	total_amount = sum(flt(row.amount) for row in expenses if (row.status or "").strip() == "Posted")
	company = frappe.db.get_value("Way Bill", way_bill_name, "company")
	currency = frappe.db.get_value("Company", company, "default_currency") if company else None

	return frappe.render_template(
		"fleeto/fleeto/doctype/way_bill/trip_expenses.html",
		{
			"expenses": expenses,
			"total_amount": total_amount,
			"currency": currency,
		},
	)
