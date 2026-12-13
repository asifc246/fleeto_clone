import frappe
from erpnext.accounts.utils import get_currency_precision
from frappe import _
from frappe.utils import cint, flt, getdate, nowdate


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


def payment_status_for_expense_type(
	expense_type: str | None, paid_amount: float, outstanding_amount: float
) -> str:
	if _is_diesel_expense(expense_type or ""):
		if flt(paid_amount) > 0 and flt(outstanding_amount) <= 0:
			return "Paid"
		return "Unpaid"
	return _get_trip_expense_payment_status(flt(paid_amount), flt(outstanding_amount))


def _desk_form_path(doctype: str, name: str) -> str:
	slug = frappe.scrub(doctype or "").replace("_", "-")
	return f"/app/{slug}/{name}"


def enrich_trip_expense_row_for_display(row) -> dict:
	row = frappe._dict(row)
	signed_amount = flt(row.amount)
	row.is_deduction = signed_amount < 0
	row.is_diesel = _is_diesel_expense(row.expense_type or "")
	if (row.status or "").strip() != "Posted":
		return row

	payable_amount = abs(get_trip_expense_payable_amount(row))
	if row.is_deduction:
		payable_amount = -payable_amount
	paid_amount = flt(row.paid_amount)

	if row.is_diesel:
		on_petroapp = (row.payment_status or "").strip() == "Paid"
		row.payment_status = "Posted" if on_petroapp else "Not posted"
		row.paid_amount = abs(signed_amount) if on_petroapp and not row.is_deduction else 0
		row.outstanding_amount = 0
		return row

	if row.is_deduction:
		outstanding_amount = payable_amount
		if (row.payment_status or "").strip() != "Paid":
			row.payment_status = "Deduction"
	else:
		outstanding_amount = max(payable_amount - paid_amount, 0)
		row.payment_status = _get_trip_expense_payment_status(paid_amount, outstanding_amount)
	row.amount = payable_amount
	row.paid_amount = paid_amount
	row.outstanding_amount = outstanding_amount
	return row


def sync_trip_expense_amount_from_journal(trip_expense):
	payable_amount = get_trip_expense_payable_amount(trip_expense)
	if isinstance(trip_expense, str):
		trip_expense = frappe.get_doc("Fleet Trip Expense", trip_expense)

	if _is_diesel_expense(trip_expense.expense_type):
		return flt(trip_expense.amount)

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

	if not _is_diesel_expense(expense_type):
		expense_account = _validate_account_for_company(
			_get_expense_claim_default_account(expense_type, company),
			company,
			_("Invalid Expense Account"),
		)
		accrual_account = _validate_account_for_company(
			get_expense_claim_payable_account(company, expense_type),
			company,
			_("Invalid Payable Account"),
		)
		return {
			"expense_account": expense_account,
			"accrual_account": accrual_account,
			"source": "expense_claim_type",
		}

	for row in _get_expense_accrual_mappings():
		if (row.company or "").strip() != company:
			continue
		row_type = _normalize_expense_type(row.expense_type) or DIESEL_EXPENSE_TYPE
		if not _is_diesel_expense(row_type):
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
			"No Diesel accrual accounts found for company {0}. "
			"Configure Fleeto Settings > Diesel Accrual Mappings."
		).format(company),
		title=_("Diesel Accrual Accounts Missing"),
	)


def get_mapped_expense_account(company: str, expense_type: str) -> str:
	return get_expense_accrual_accounts(company, expense_type)["expense_account"]


def _get_expense_account_mappings():
	return _get_waybill_expense_account_mappings()


def fetch_trip_expenses_for_way_bill(way_bill_name: str) -> list[dict]:
	if not way_bill_name:
		return []

	rows = frappe.get_all(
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
			"owner",
			"creation",
			"made_by",
			"made_on",
			"cancelled_by",
			"cancelled_on",
		],
		order_by="creation desc",
	)
	for row in rows:
		row["doctype"] = "Fleet Trip Expense"
		made_by = (row.made_by or row.owner or "").strip()
		row.made_by = made_by
		row.made_by_name = _user_label(made_by)
		row.made_on = row.made_on or row.creation
		cancelled_by = (row.cancelled_by or "").strip()
		row.cancelled_by_name = _user_label(cancelled_by)
	return rows


def _user_label(user: str) -> str:
	user = (user or "").strip()
	if not user:
		return ""
	full_name = frappe.db.get_value("User", user, "full_name")
	return (full_name or "").strip() or user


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


def _get_busnies_line_dimension_field() -> str | None:
	return frappe.db.get_value(
		"Accounting Dimension",
		{"document_type": "Busnies line", "disabled": 0},
		"fieldname",
	)


def _get_project_busnies_line(project: str | None) -> str | None:
	project = (project or "").strip()
	if not project:
		return None
	if not frappe.get_meta("Project").has_field("custom_busnies_line"):
		return None
	return (frappe.db.get_value("Project", project, "custom_busnies_line") or "").strip() or None


def _apply_driver_dimension(row, driver: str, driver_field: str | None):
	if driver_field and driver:
		row.set(driver_field, driver)


def _apply_vehicle_dimension(row, vehicle: str, vehicle_field: str | None):
	if vehicle_field and vehicle:
		row.set(vehicle_field, vehicle)


def _apply_busnies_line_dimension(row, busnies_line: str | None, busnies_line_field: str | None):
	if busnies_line_field and busnies_line:
		row.set(busnies_line_field, busnies_line)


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


def assert_waybill_allows_trip_expenses(way_bill):
	if cint(getattr(way_bill, "outsource_transport", 0)):
		frappe.throw(
			_(
				"Trip expenses and diesel cannot be created for Project Waybill {0} "
				"because Outsource Transport is enabled."
			).format(way_bill.name),
			title=_("Outsource Transport"),
		)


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
		cost_center = _get_project_default_cost_center(project, throw_if_missing=False)
		if cost_center:
			return cost_center
	return frappe.get_cached_value("Company", way_bill.company, "cost_center")


def _get_project_default_cost_center(project: str, throw_if_missing: bool = True) -> str | None:
	project = (project or "").strip()
	if not project:
		return None
	cost_center = (frappe.db.get_value("Project", project, "cost_center") or "").strip() or None
	if cost_center or not throw_if_missing:
		return cost_center
	frappe.throw(
		_("Set Default Cost Center on Project {0}.").format(project),
		title=_("Cost Center Missing"),
	)


def apply_project_cost_center_on_expense_claim(doc, method=None):
	project = (doc.project or "").strip()
	if not project:
		return

	cost_center = _get_project_default_cost_center(project)
	doc.cost_center = cost_center
	busnies_line = _get_project_busnies_line(project)
	busnies_line_field = _get_busnies_line_dimension_field()
	if busnies_line and busnies_line_field and doc.meta.has_field(busnies_line_field):
		doc.set(busnies_line_field, busnies_line)
	detail_meta = frappe.get_meta("Expense Claim Detail")
	for row in doc.get("expenses") or []:
		row.cost_center = cost_center
		if not (row.project or "").strip():
			row.project = project
		if busnies_line and busnies_line_field and detail_meta.has_field(busnies_line_field):
			row.set(busnies_line_field, busnies_line)


def _expense_claim_waybill_field() -> str | None:
	if not frappe.db.exists("DocType", "Expense Claim"):
		return None
	if not frappe.get_meta("Expense Claim").has_field("custom_project_waybill"):
		return None
	return "custom_project_waybill"


def _get_expense_claim_default_account(expense_type: str, company: str) -> str:
	if not frappe.db.exists("DocType", "Expense Claim Type"):
		frappe.throw(_("HRMS Expense Claim is required for non-diesel trip expenses."))

	expense_type = _normalize_expense_type(expense_type)
	if not frappe.db.exists("Expense Claim Type", expense_type):
		frappe.throw(
			_("Create Expense Claim Type {0} and set a default account for company {1}.").format(
				expense_type, company
			),
			title=_("Expense Claim Type Missing"),
		)

	account = frappe.db.get_value(
		"Expense Claim Account",
		{"parent": expense_type, "company": company},
		"default_account",
	)
	if account:
		return account

	frappe.throw(
		_("Set a default account for Expense Claim Type {0} in company {1}.").format(expense_type, company),
		title=_("Expense Claim Account Missing"),
	)


def get_expense_claim_payable_account(company: str, expense_type: str) -> str:
	company = (company or "").strip()
	expense_type = _normalize_expense_type(expense_type)
	if not company or not expense_type:
		frappe.throw(_("Company and Expense Type are required for payable account mapping."))

	settings = frappe.get_cached_doc("Fleeto Settings")
	for row in settings.get("expense_claim_payable_mappings") or []:
		row_company = (row.company or "").strip()
		row_type = _normalize_expense_type(row.expense_type)
		if row_company == company and row_type.lower() == expense_type.lower():
			mapped = (row.payable_account or "").strip()
			if mapped:
				return mapped

	frappe.throw(
		_("Set a payable account for Expense Type {0} and company {1} in Fleeto Settings.").format(
			expense_type, company
		),
		title=_("Payable Account Missing"),
	)


def _ensure_expense_claim_type(expense_type: str, company: str) -> str:
	_get_expense_claim_default_account(expense_type, company)
	return expense_type


def _trip_money_adjustment_claim_names(way_bill_name: str) -> set[str]:
	way_bill_name = (way_bill_name or "").strip()
	if not way_bill_name or not frappe.db.exists("DocType", "Waybill Trip Money Adjustment"):
		return set()
	names = frappe.get_all(
		"Waybill Trip Money Adjustment",
		filters={"parent": way_bill_name, "parenttype": "Project Waybill"},
		pluck="expense_claim",
	)
	return {(name or "").strip() for name in names if (name or "").strip()}


def _get_way_bill_expense_claim_name(way_bill_name: str, expense_type: str) -> str | None:
	field = _expense_claim_waybill_field()
	if not field:
		return None
	parents = frappe.get_all(
		"Expense Claim",
		filters={field: way_bill_name, "docstatus": ["<", 2]},
		pluck="name",
	)
	if not parents:
		return None
	skip = _trip_money_adjustment_claim_names(way_bill_name)
	parents = [name for name in parents if name not in skip]
	if not parents:
		return None
	return frappe.db.get_value(
		"Expense Claim Detail",
		{
			"parent": ["in", parents],
			"parenttype": "Expense Claim",
			"expense_type": expense_type,
		},
		"parent",
		order_by="creation desc",
	)


def _create_expense_claim_from_way_bill(way_bill, amount, expense_type: str, remarks: str, *, submit=True):
	if not frappe.db.exists("DocType", "Expense Claim"):
		frappe.throw(_("HRMS Expense Claim is required for non-diesel trip expenses."))

	waybill_field = _expense_claim_waybill_field()
	if not waybill_field:
		frappe.throw(
			_("Custom field Project Waybill is missing on Expense Claim. Import fleeto fixtures first."),
			title=_("Expense Claim Field Missing"),
		)

	driver = (way_bill.driver or "").strip()
	driver_details = get_driver_accounting_details(driver)
	employee = driver_details["party"]
	company = way_bill.company
	claim_type = _ensure_expense_claim_type(expense_type, company)
	payable_account = get_expense_claim_payable_account(company, expense_type)

	amount_value = round_company_currency_amount(flt(amount), company)
	if amount_value == 0:
		frappe.throw(_("Amount must not be zero."))
	project = _get_way_bill_project(way_bill)
	if project:
		cost_center = _get_project_default_cost_center(project)
	else:
		cost_center = frappe.get_cached_value("Company", company, "cost_center")
	if not cost_center:
		frappe.throw(
			_("Set a Cost Center on Company {0} or its Project before creating an Expense Claim.").format(
				company
			),
			title=_("Cost Center Missing"),
		)
	description = (remarks or "").strip() or _get_way_bill_expense_remark(way_bill) or expense_type
	if amount_value < 0 and not description:
		description = _("Trip money deduction")
	vehicle = (way_bill.vehicle or "").strip()
	vehicle_field = _get_vehicle_dimension_field()
	busnies_line = _get_project_busnies_line(project)
	busnies_line_field = _get_busnies_line_dimension_field()

	claim = frappe.new_doc("Expense Claim")
	claim.employee = employee
	claim.company = company
	claim.posting_date = frappe.utils.today()
	claim.payable_account = payable_account
	claim.approval_status = "Approved"
	claim.remark = description
	if project:
		claim.project = project
	if cost_center:
		claim.cost_center = cost_center
	claim.set(waybill_field, way_bill.name)
	if vehicle_field and vehicle and claim.meta.has_field(vehicle_field):
		claim.set(vehicle_field, vehicle)
	if busnies_line and busnies_line_field and claim.meta.has_field(busnies_line_field):
		claim.set(busnies_line_field, busnies_line)

	row = claim.append("expenses", {})
	row.expense_date = frappe.utils.today()
	row.expense_type = claim_type
	row.description = description
	row.amount = amount_value
	row.sanctioned_amount = amount_value
	row.default_account = _get_expense_claim_default_account(expense_type, company)
	if project:
		row.project = project
	if cost_center:
		row.cost_center = cost_center
	detail_meta = frappe.get_meta("Expense Claim Detail")
	if vehicle_field and vehicle and detail_meta.has_field(vehicle_field):
		row.set(vehicle_field, vehicle)
	if busnies_line and busnies_line_field and detail_meta.has_field(busnies_line_field):
		row.set(busnies_line_field, busnies_line)

	claim.flags.ignore_permissions = True
	claim.insert()
	if submit:
		claim.submit()
	return claim


def create_trip_money_adjustment_claim(way_bill, amount, remarks: str, *, submit=False):
	return _create_expense_claim_from_way_bill(
		way_bill,
		amount,
		TRIP_MONEY_EXPENSE_TYPE,
		remarks,
		submit=submit,
	)


def create_trip_money_trip_expense_draft(way_bill, amount, remarks=None, added_by=None):
	amount_value = flt(amount)
	if amount_value == 0:
		frappe.throw(_("Trip Expense amount must be greater than zero."))
	assert_waybill_allows_trip_expenses(way_bill)
	if not (getattr(way_bill, "driver", None) or "").strip():
		frappe.throw(
			_("Driver is required before creating trip money expenses."),
			title=_("Driver Required"),
		)
	if not (getattr(way_bill, "vehicle", None) or "").strip():
		frappe.throw(
			_("Vehicle is required before creating trip money expenses."),
			title=_("Vehicle Required"),
		)

	get_expense_accrual_accounts(way_bill.company, TRIP_MONEY_EXPENSE_TYPE)

	trip_expense = frappe.new_doc("Fleet Trip Expense")
	trip_expense.way_bill = way_bill.name
	trip_expense.company = way_bill.company
	trip_expense.currency = frappe.db.get_value("Company", way_bill.company, "default_currency")
	trip_expense.posting_date = frappe.utils.today()
	trip_expense.expense_type = TRIP_MONEY_EXPENSE_TYPE
	trip_expense.amount = amount_value
	trip_expense.remarks = (remarks or "").strip() or _get_way_bill_expense_remark(way_bill)
	trip_expense.status = "Draft"
	added_by = (added_by or "").strip()
	if added_by:
		trip_expense.made_by = added_by
	trip_expense.insert(ignore_permissions=True)
	if added_by and added_by != (trip_expense.owner or ""):
		frappe.db.set_value("Fleet Trip Expense", trip_expense.name, "owner", added_by, update_modified=False)
		trip_expense.owner = added_by
	return trip_expense


def ensure_trip_money_journal_and_submit(trip_expense_name: str):
	return post_trip_expense(trip_expense_name)


def _expense_claim_display_row(claim) -> dict:
	from hrms.hr.doctype.expense_claim.expense_claim import get_outstanding_amount_for_claim

	amount = flt(claim.grand_total or claim.total_sanctioned_amount or claim.total_claimed_amount)
	paid_amount = flt(claim.total_amount_reimbursed)
	outstanding_amount = flt(get_outstanding_amount_for_claim(claim))
	status = (claim.status or "").strip()
	if int(claim.docstatus or 0) == 1:
		display_status = "Posted"
	elif int(claim.docstatus or 0) == 2:
		display_status = "Cancelled"
	else:
		display_status = "Draft"

	if amount < 0:
		payment_status = "Deduction"
		paid_amount = 0
		outstanding_amount = 0
	elif status == "Paid" or outstanding_amount <= 0:
		payment_status = "Paid"
	elif paid_amount > 0:
		payment_status = "Partially Paid"
	else:
		payment_status = "Unpaid"

	expense_types = []
	for row in claim.get("expenses") or []:
		if row.expense_type:
			expense_types.append(row.expense_type)

	return frappe._dict(
		{
			"name": claim.name,
			"doctype": "Expense Claim",
			"posting_date": claim.posting_date,
			"expense_type": ", ".join(expense_types) or _("Expense Claim"),
			"amount": amount,
			"remarks": claim.remark,
			"status": display_status,
			"journal_entry": None,
			"payment_status": payment_status,
			"paid_amount": paid_amount,
			"outstanding_amount": outstanding_amount,
			"payment_entry": None,
		}
	)


def fetch_expense_claims_for_way_bill(way_bill_name: str) -> list[dict]:
	field = _expense_claim_waybill_field()
	if not field or not way_bill_name:
		return []

	names = frappe.get_all(
		"Expense Claim",
		filters={field: way_bill_name},
		pluck="name",
		order_by="creation desc",
	)
	return [_expense_claim_display_row(frappe.get_doc("Expense Claim", name)) for name in names]


def get_expense_claim_posted_total(way_bill_name: str, exclude_name: str | None = None) -> float:
	field = _expense_claim_waybill_field()
	if not field or not way_bill_name:
		return 0.0

	filters = {field: way_bill_name, "docstatus": 1}
	if exclude_name:
		filters["name"] = ["!=", exclude_name]
	return flt(
		sum(flt(value) for value in frappe.get_all("Expense Claim", filters=filters, pluck="grand_total"))
	)


def validate_expense_claim_trip_cap(doc, method=None):
	field = _expense_claim_waybill_field()
	if not field:
		return

	way_bill_name = (doc.get(field) or "").strip()
	if not way_bill_name or int(doc.docstatus or 0) == 2:
		return

	if cint(frappe.db.get_value("Project Waybill", way_bill_name, "outsource_transport")):
		frappe.throw(
			_(
				"Expense Claim cannot be linked to Project Waybill {0} "
				"because Outsource Transport is enabled."
			).format(way_bill_name),
			title=_("Outsource Transport"),
		)

	amount = sum(flt(row.sanctioned_amount or row.amount) for row in doc.get("expenses") or [])
	from fleeto.api.driver_payment import validate_trip_expense_cap

	validate_trip_expense_cap(way_bill_name, amount, TRIP_MONEY_EXPENSE_TYPE, exclude_name=doc.name)


def make_negative_expense_claim_gl_entries(doc, method=None):
	if flt(doc.total_sanctioned_amount) >= 0:
		return
	if not (doc.payable_account or "").strip():
		return

	from erpnext.accounts.general_ledger import make_gl_entries

	cancel = method == "on_cancel" or cint(doc.docstatus) == 2
	if not cancel and frappe.db.exists(
		"GL Entry",
		{"voucher_type": "Expense Claim", "voucher_no": doc.name, "is_cancelled": 0},
	):
		return

	gl_entries = doc.get_gl_entries()
	if not gl_entries:
		return
	make_gl_entries(gl_entries, cancel=cancel)


def backfill_negative_expense_claim_gl(claim_names=None):
	names = claim_names
	if isinstance(names, str):
		names = [n.strip() for n in names.split(",") if n.strip()]
	if not names:
		return []

	posted = []
	for name in names:
		if not frappe.db.exists("Expense Claim", name):
			continue
		doc = frappe.get_doc("Expense Claim", name)
		if cint(doc.docstatus) != 1 or flt(doc.total_sanctioned_amount) >= 0:
			continue
		if frappe.db.exists(
			"GL Entry",
			{"voucher_type": "Expense Claim", "voucher_no": doc.name, "is_cancelled": 0},
		):
			continue
		make_negative_expense_claim_gl_entries(doc, method="on_submit")
		posted.append(doc.name)
	return posted


DIESEL_EXPENSE_TYPE = "Diesel"
DIESEL_JOURNAL_DIVISOR = 1.15
DIESEL_JOURNAL_FACTOR = 1 / DIESEL_JOURNAL_DIVISOR
DIESEL_JOURNAL_CUT_PERCENT = round((1 - DIESEL_JOURNAL_FACTOR) * 100, 2)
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


TRIP_MONEY_ON_FIELD = "custom_trip_money_on"
TRIP_MONEY_ON_DEFAULT = "Arrive"
TRIP_MONEY_ON_OPTIONS = frozenset({"Arrive", "Leave", "Submit", "Delivered"})
EXPENSE_EXTRA_DEDUCTION_USERS_FIELD = "custom_expense_extra_deduction_users"
FUTURE_WAYBILL_USERS_FIELD = "custom_future_waybill_users"


def get_project_trip_money_on(project: str | None) -> str:
	project = (project or "").strip()
	if not project or not frappe.get_meta("Project").has_field(TRIP_MONEY_ON_FIELD):
		return TRIP_MONEY_ON_DEFAULT
	value = (frappe.db.get_value("Project", project, TRIP_MONEY_ON_FIELD) or "").strip()
	return value if value in TRIP_MONEY_ON_OPTIONS else TRIP_MONEY_ON_DEFAULT


def get_project_extra_deduction_allowed_users(project: str | None) -> list[str]:
	project = (project or "").strip()
	if not project or not frappe.get_meta("Project").has_field(EXPENSE_EXTRA_DEDUCTION_USERS_FIELD):
		return []
	if not frappe.db.exists("DocType", "Project Expense Allowed User"):
		return []
	return frappe.get_all(
		"Project Expense Allowed User",
		filters={
			"parent": project,
			"parenttype": "Project",
			"parentfield": EXPENSE_EXTRA_DEDUCTION_USERS_FIELD,
		},
		pluck="user",
	)


def user_can_add_extra_deduction(project: str | None) -> bool:
	if frappe.session.user == "Administrator":
		return True
	if "System Manager" in frappe.get_roles() or "Fleeto Manager" in frappe.get_roles():
		return True
	allowed = [u for u in get_project_extra_deduction_allowed_users(project) if u]
	if not allowed:
		return False
	return frappe.session.user in allowed


def assert_user_can_add_extra_deduction(project: str | None):
	if user_can_add_extra_deduction(project):
		return
	frappe.throw(
		_("You are not allowed to add, change, or remove Extra or Deduction on this project."),
		title=_("Not Allowed"),
	)


def get_project_future_waybill_allowed_users(project: str | None) -> list[str]:
	project = (project or "").strip()
	if not project or not frappe.get_meta("Project").has_field(FUTURE_WAYBILL_USERS_FIELD):
		return []
	if not frappe.db.exists("DocType", "Project Expense Allowed User"):
		return []
	return frappe.get_all(
		"Project Expense Allowed User",
		filters={
			"parent": project,
			"parenttype": "Project",
			"parentfield": FUTURE_WAYBILL_USERS_FIELD,
		},
		pluck="user",
	)


def user_can_submit_future_waybill(project: str | None) -> bool:
	allowed = [u for u in get_project_future_waybill_allowed_users(project) if u]
	if allowed:
		return frappe.session.user in allowed
	if frappe.session.user == "Administrator":
		return True
	return "System Manager" in frappe.get_roles()


def assert_user_can_submit_future_waybill(project: str | None):
	if user_can_submit_future_waybill(project):
		return
	frappe.throw(
		_(
			"You are not allowed to submit a Project Waybill with a future posting date. Only users listed under Allowed Future Waybill Users on the Project may do that."
		),
		title=_("Not Allowed"),
	)


def waybill_posting_date_is_future(posting_date) -> bool:
	if not posting_date:
		return False
	return getdate(posting_date) > getdate(nowdate())


DIESEL_AFTER_DELIVERED_USERS_FIELD = "diesel_extra_after_delivered_users"
DIESEL_AFTER_DELIVERED_USER_DOCTYPE = "Fleeto Diesel After Delivered User"


def get_diesel_extra_after_delivered_allowed_users() -> list[str]:
	if not frappe.db.exists("DocType", "Fleeto Settings"):
		return []
	if not frappe.get_meta("Fleeto Settings").has_field(DIESEL_AFTER_DELIVERED_USERS_FIELD):
		return []
	if not frappe.db.exists("DocType", DIESEL_AFTER_DELIVERED_USER_DOCTYPE):
		return []
	return frappe.get_all(
		DIESEL_AFTER_DELIVERED_USER_DOCTYPE,
		filters={
			"parent": "Fleeto Settings",
			"parenttype": "Fleeto Settings",
			"parentfield": DIESEL_AFTER_DELIVERED_USERS_FIELD,
		},
		pluck="user",
	)


def user_can_add_diesel_extra_after_delivered() -> bool:
	allowed = [u for u in get_diesel_extra_after_delivered_allowed_users() if u]
	if allowed:
		return frappe.session.user in allowed
	if frappe.session.user == "Administrator":
		return True
	return "System Manager" in frappe.get_roles()


def assert_user_can_add_diesel_extra_after_delivered():
	if user_can_add_diesel_extra_after_delivered():
		return
	frappe.throw(
		_(
			"You are not allowed to add, change, or remove diesel Extra or Deduction after Delivered. Only users listed under Diesel Extra / Deduction After Delivered Users in Fleeto Settings may do that."
		),
		title=_("Not Allowed"),
	)


def user_can_add_diesel_extra_deduction(project: str | None, waybill_status: str | None) -> bool:
	if (waybill_status or "").strip() == "Delivered":
		return user_can_add_diesel_extra_after_delivered()
	return user_can_add_extra_deduction(project)


def assert_user_can_add_diesel_extra_deduction(project: str | None, waybill_status: str | None):
	if (waybill_status or "").strip() == "Delivered":
		assert_user_can_add_diesel_extra_after_delivered()
		return
	assert_user_can_add_extra_deduction(project)


@frappe.whitelist()
def get_project_expense_perm_settings(project: str | None = None, way_bill_name: str | None = None):
	project_name = (project or "").strip()
	way_bill_name = (way_bill_name or "").strip()
	waybill_status = ""
	if not project_name and way_bill_name:
		project_name = (frappe.db.get_value("Project Waybill", way_bill_name, "project") or "").strip()
	if way_bill_name and frappe.db.exists("Project Waybill", way_bill_name):
		waybill_status = (
			frappe.db.get_value("Project Waybill", way_bill_name, "status") or ""
		).strip()
	allowed_users = get_project_extra_deduction_allowed_users(project_name)
	posts_to_petroapp = 0
	if project_name and frappe.get_meta("Project").has_field("custom_post_to_petroapp"):
		posts_to_petroapp = cint(frappe.db.get_value("Project", project_name, "custom_post_to_petroapp") or 0)
	can_add_extra = user_can_add_extra_deduction(project_name)
	can_add_diesel = user_can_add_diesel_extra_deduction(project_name, waybill_status)
	return {
		"project": project_name,
		"trip_money_on": get_project_trip_money_on(project_name),
		"allowed_users": allowed_users,
		"can_add_extra_deduction": can_add_extra,
		"can_add_diesel_extra_deduction": can_add_diesel,
		"can_add_diesel_after_delivered": user_can_add_diesel_extra_after_delivered(),
		"diesel_after_delivered_users": get_diesel_extra_after_delivered_allowed_users(),
		"can_submit_future_waybill": user_can_submit_future_waybill(project_name),
		"waybill_status": waybill_status,
		"posts_to_petroapp": posts_to_petroapp,
		"session_user": frappe.session.user,
	}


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
	claim_name = _get_way_bill_expense_claim_name(way_bill_name, TRIP_MONEY_EXPENSE_TYPE)
	if not posted and claim_name:
		posted = int(frappe.db.get_value("Expense Claim", claim_name, "docstatus") or 0) == 1
		expense_name = claim_name
	project = _get_way_bill_project(way_bill)
	return {
		"way_bill": way_bill_name,
		"trip_expense": expense_name,
		"trip_expense_posted": posted,
		"suggested_amount": flt(way_bill.total_trip_amount),
		"trip_money_on": get_project_trip_money_on(project),
		"can_add_extra_deduction": user_can_add_extra_deduction(project),
	}


def _is_diesel_expense(expense_type: str) -> bool:
	return _normalize_expense_type(expense_type).lower() == DIESEL_EXPENSE_TYPE.lower()


def _waybill_posts_to_petroapp(way_bill) -> bool:
	from fleeto.fleeto.doctype.project_waybill.project_waybill import project_posts_to_petroapp

	return bool(project_posts_to_petroapp(_get_way_bill_project(way_bill)))


def _should_defer_diesel_journal(way_bill) -> bool:
	return True


def create_diesel_trip_expense_draft(
	way_bill,
	amount,
	remarks=None,
	added_by=None,
	*,
	ignore_diesel_cap=False,
):
	amount_value = flt(amount)
	if amount_value == 0:
		frappe.throw(_("Trip Expense amount must be greater than zero."))
	assert_waybill_allows_trip_expenses(way_bill)
	if not (getattr(way_bill, "vehicle", None) or "").strip():
		frappe.throw(
			_("Vehicle is required before posting trip expense journal entries."),
			title=_("Vehicle Required"),
		)

	trip_expense = frappe.new_doc("Fleet Trip Expense")
	trip_expense.way_bill = way_bill.name
	trip_expense.company = way_bill.company
	trip_expense.currency = frappe.db.get_value("Company", way_bill.company, "default_currency")
	trip_expense.posting_date = frappe.utils.today()
	trip_expense.expense_type = DIESEL_EXPENSE_TYPE
	trip_expense.amount = amount_value
	trip_expense.remarks = (remarks or "").strip() or _get_way_bill_expense_remark(way_bill)
	trip_expense.status = "Draft"
	added_by = (added_by or "").strip()
	if added_by:
		trip_expense.made_by = added_by
	if ignore_diesel_cap:
		trip_expense.flags.ignore_diesel_cap = True
		frappe.flags.ignore_diesel_cap = True
	try:
		trip_expense.insert(ignore_permissions=True)
	finally:
		if ignore_diesel_cap:
			frappe.flags.ignore_diesel_cap = False
	if added_by and added_by != (trip_expense.owner or ""):
		frappe.db.set_value("Fleet Trip Expense", trip_expense.name, "owner", added_by, update_modified=False)
		trip_expense.owner = added_by
	return trip_expense


def ensure_diesel_journal_and_submit(trip_expense_name: str, *, ignore_diesel_cap=False):
	trip_expense_name = (trip_expense_name or "").strip()
	if not trip_expense_name:
		frappe.throw(_("Trip Expense name is required."))
	if ignore_diesel_cap:
		frappe.flags.ignore_diesel_cap = True
	try:
		return post_trip_expense(trip_expense_name)
	finally:
		if ignore_diesel_cap:
			frappe.flags.ignore_diesel_cap = False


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
	busnies_line: str | None = None,
	busnies_line_field: str | None = None,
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
		_apply_busnies_line_dimension(row, busnies_line, busnies_line_field)
		if project:
			row.project = project
		if cost_center:
			row.cost_center = cost_center
	return row


def _diesel_journal_amount(amount, company) -> float:
	discounted = round_company_currency_amount(flt(amount) * DIESEL_JOURNAL_FACTOR, company)
	if discounted <= 0:
		frappe.throw(_("Diesel journal amount must be greater than zero."))
	return discounted


def _create_journal_entry(trip_expense, way_bill):
	signed_amount = round_company_currency_amount(trip_expense.amount, trip_expense.company)
	if flt(trip_expense.amount) != signed_amount:
		trip_expense.db_set("amount", signed_amount, update_modified=False)
		trip_expense.amount = signed_amount

	is_deduction = signed_amount < 0
	basis = abs(signed_amount)
	amount = basis
	if _is_diesel_expense(trip_expense.expense_type):
		amount = _diesel_journal_amount(basis, trip_expense.company)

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
	busnies_line = _get_project_busnies_line(project)
	busnies_line_field = _get_busnies_line_dimension_field()
	fleet_remark = _get_way_bill_expense_remark(way_bill)
	row_remark = (trip_expense.remarks or "").strip() or fleet_remark or expense_type

	je = frappe.new_doc("Journal Entry")
	je.voucher_type = "Journal Entry"
	je.company = trip_expense.company
	je.posting_date = trip_expense.posting_date or frappe.utils.today()
	if project:
		je.project = project
	if frappe.get_meta("Journal Entry").has_field("custom_project_waybill"):
		je.custom_project_waybill = way_bill.name

	je.user_remark = _("Expense accrual {0} / Project Waybill {1} / {2}").format(
		expense_type,
		way_bill.name,
		fleet_remark or row_remark,
	)
	if _is_diesel_expense(expense_type):
		je.user_remark = _("{0} / Journal amount is diesel cost {1} / 1.15").format(
			je.user_remark,
			abs(signed_amount),
		)
	_append_journal_row(
		je,
		account=expense_account,
		amount=amount,
		is_debit=not is_deduction,
		user_remark=row_remark,
		project=project,
		cost_center=cost_center,
		vehicle=vehicle,
		vehicle_field=vehicle_field,
		busnies_line=busnies_line,
		busnies_line_field=busnies_line_field,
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
		is_debit=is_deduction,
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
	assert_waybill_allows_trip_expenses(way_bill)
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
	return list(dict.fromkeys(_get_expense_claim_type_options(company)))


def _has_diesel_accrual_mapping(company: str | None = None) -> bool:
	for row in _get_expense_accrual_mappings():
		if company and (row.company or "").strip() != company:
			continue
		row_type = _normalize_expense_type(row.expense_type) or DIESEL_EXPENSE_TYPE
		if _is_diesel_expense(row_type):
			return True
	return False


def _get_expense_claim_type_options(company: str | None = None) -> list[str]:
	if not frappe.db.exists("DocType", "Expense Claim Type"):
		return []

	payable_types = set()
	if company:
		settings = frappe.get_cached_doc("Fleeto Settings")
		for row in settings.get("expense_claim_payable_mappings") or []:
			if (row.company or "").strip() != company:
				continue
			row_type = _normalize_expense_type(row.expense_type)
			if row_type and not _is_diesel_expense(row_type) and (row.payable_account or "").strip():
				payable_types.add(row_type)

	types = frappe.get_all("Expense Claim Type", pluck="name", order_by="name")
	options = []
	for name in types:
		if _is_diesel_expense(name):
			continue
		if company:
			if name not in payable_types:
				continue
			account = frappe.db.get_value(
				"Expense Claim Account",
				{"parent": name, "company": company},
				"default_account",
			)
			if not account:
				continue
		options.append(name)
	return options


@frappe.whitelist()
def create_diesel_draft_from_way_bill(way_bill_name: str, amount=None, remarks=None):
	way_bill = _get_way_bill_or_throw(way_bill_name)
	if not way_bill.has_permission("write"):
		frappe.throw(_("You do not have permission to update this Project Waybill."))
	amount_value = frappe.utils.flt(amount)
	if amount_value <= 0:
		frappe.throw(_("Amount must be greater than zero."))
	remarks_value = (remarks or "").strip() or _get_way_bill_expense_remark(way_bill)
	draft = create_diesel_trip_expense_draft(way_bill, amount_value, remarks=remarks_value)
	return {
		"name": draft.name,
		"doctype": "Fleet Trip Expense",
		"journal_entry": None,
		"message": _("Diesel trip expense {0} created as draft. Post the journal when ready.").format(
			draft.name
		),
	}


@frappe.whitelist()
def create_trip_expense_from_way_bill(way_bill_name: str, amount=None, expense_type=None, remarks=None):
	way_bill = _get_way_bill_or_throw(way_bill_name)
	if not way_bill.has_permission("read"):
		frappe.throw(_("You do not have permission to access this Project Waybill."))
	assert_waybill_allows_trip_expenses(way_bill)

	amount_value = frappe.utils.flt(amount)
	if amount_value <= 0:
		frappe.throw(_("Amount must be greater than zero."))

	expense_type = _normalize_expense_type(expense_type)
	if not expense_type:
		frappe.throw(_("Expense Type is required."))

	if _is_diesel_expense(expense_type):
		frappe.throw(
			_("Diesel is created from Leave or Diesel Adjustments, not Create Trip Expense."),
			title=_("Use Diesel Adjustments"),
		)

	claim = _create_expense_claim_from_way_bill(way_bill, amount_value, expense_type, remarks)
	return {
		"name": claim.name,
		"doctype": "Expense Claim",
		"journal_entry": None,
		"message": _("Expense Claim {0} submitted for {1}.").format(claim.name, expense_type),
	}


def post_diesel_delta_expense(way_bill, delta, post_to_petroapp=False, added_by=None, create_journal=None):
	delta = flt(delta)
	if abs(delta) < 0.005:
		return None

	if delta > 0:
		remarks = _("Extra diesel")
	else:
		remarks = _("Diesel deduction")
	if cint(post_to_petroapp):
		remarks = _("{0}. Post to PetroApp requested.").format(remarks)

	added_by = (added_by or frappe.session.user or "").strip()
	if create_journal is None:
		create_journal = False

	draft = create_diesel_trip_expense_draft(
		way_bill,
		delta,
		remarks=remarks,
		added_by=added_by,
		ignore_diesel_cap=True,
	)
	if not create_journal:
		return draft
	return ensure_diesel_journal_and_submit(draft.name, ignore_diesel_cap=True)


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
	amount = frappe.utils.flt(trip_expense.amount)
	if amount == 0:
		frappe.throw(_("Trip Expense amount must be greater than zero."))
	expense_type = _normalize_expense_type(trip_expense.expense_type)
	if amount < 0 and not (_is_diesel_expense(expense_type) or expense_type == TRIP_MONEY_EXPENSE_TYPE):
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


def _expense_section_totals(rows):
	total_amount = sum(flt(row.amount) for row in rows)
	total_paid = sum(flt(row.paid_amount) for row in rows if flt(row.amount) > 0)
	total_unpaid = sum(flt(row.outstanding_amount) for row in rows if flt(row.outstanding_amount) > 0)
	return total_amount, total_paid, total_unpaid


def _row_is_diesel_display(row) -> bool:
	return bool(row.get("is_diesel") or _is_diesel_expense(row.get("expense_type") or ""))


def _trip_money_unpaid_route(way_bill_name: str, unpaid_rows: list):
	if len(unpaid_rows) == 1:
		unpaid_doctype = unpaid_rows[0].get("doctype") or "Expense Claim"
		return {
			"type": "form",
			"doctype": unpaid_doctype,
			"name": unpaid_rows[0].name,
		}
	if unpaid_rows:
		return {
			"type": "list",
			"doctype": "Expense Claim",
			"filters": {"custom_project_waybill": way_bill_name},
		}
	return None


@frappe.whitelist()
def get_trip_expenses_html(way_bill_name: str):
	way_bill_name = (way_bill_name or "").strip()
	if not way_bill_name:
		return ""

	expenses = [
		enrich_trip_expense_row_for_display(row) for row in fetch_trip_expenses_for_way_bill(way_bill_name)
	]
	expenses.extend(fetch_expense_claims_for_way_bill(way_bill_name))
	expenses.sort(key=lambda row: (row.get("posting_date") or "", row.get("name") or ""), reverse=True)
	active_expenses = [row for row in expenses if (row.status or "").strip() != "Cancelled"]
	cancelled_expenses = [row for row in expenses if (row.status or "").strip() == "Cancelled"]

	diesel_expenses = [row for row in active_expenses if _row_is_diesel_display(row)]
	trip_money_expenses = [row for row in active_expenses if not _row_is_diesel_display(row)]
	cancelled_diesel = [row for row in cancelled_expenses if _row_is_diesel_display(row)]
	cancelled_trip_money = [row for row in cancelled_expenses if not _row_is_diesel_display(row)]

	diesel_total_amount, diesel_total_paid, _diesel_total_unpaid = _expense_section_totals(diesel_expenses)
	tm_total_amount, tm_total_paid, tm_total_unpaid = _expense_section_totals(trip_money_expenses)
	tm_unpaid_rows = [row for row in trip_money_expenses if flt(row.outstanding_amount) > 0]
	diesel_all_posted = bool(diesel_expenses) and all(
		(row.get("payment_status") or "").strip() == "Posted" for row in diesel_expenses
	)

	company = frappe.db.get_value("Project Waybill", way_bill_name, "company")
	currency = frappe.db.get_value("Company", company, "default_currency") if company else None

	return frappe.render_template(
		"fleeto/fleeto/doctype/project_waybill/trip_expenses.html",
		{
			"diesel_expenses": diesel_expenses,
			"trip_money_expenses": trip_money_expenses,
			"cancelled_diesel": cancelled_diesel,
			"cancelled_trip_money": cancelled_trip_money,
			"diesel_total_amount": diesel_total_amount,
			"diesel_total_paid": diesel_total_paid,
			"diesel_all_posted": diesel_all_posted,
			"tm_total_amount": tm_total_amount,
			"tm_total_paid": tm_total_paid,
			"tm_total_unpaid": tm_total_unpaid,
			"tm_unpaid_route": _trip_money_unpaid_route(way_bill_name, tm_unpaid_rows),
			"currency": currency,
		},
	)


def unlink_diesel_adjustment_refs(trip_expense_name: str | None = None, journal_entry: str | None = None):
	trip_expense_name = (trip_expense_name or "").strip()
	journal_entry = (journal_entry or "").strip()
	if not trip_expense_name and not journal_entry:
		return
	if not frappe.db.exists("DocType", "Waybill Diesel Adjustment"):
		return

	clauses = []
	values = {}
	if trip_expense_name:
		clauses.append("`trip_expense` = %(trip_expense)s")
		values["trip_expense"] = trip_expense_name
	if journal_entry:
		clauses.append("`journal_entry` = %(journal_entry)s")
		values["journal_entry"] = journal_entry

	frappe.db.sql(
		f"""
		UPDATE `tabWaybill Diesel Adjustment`
		SET `journal_entry` = NULL, `trip_expense` = NULL, `status` = 'Draft'
		WHERE {" OR ".join(clauses)}
		""",
		values,
	)


def cancel_fleet_trip_expense_with_journal(
	trip_expense_name: str, reason: str = "Revised route totals after submit"
):
	"""
	Appends cancellation reason to original remarks, unlinks the Journal Entry,
	and cancels both records safely.
	"""
	if not frappe.db.exists("Fleet Trip Expense", trip_expense_name):
		return

	doc = frappe.get_doc("Fleet Trip Expense", trip_expense_name)
	je_name = (doc.journal_entry or "").strip()

	unlink_diesel_adjustment_refs(trip_expense_name=trip_expense_name, journal_entry=je_name)

	# 1. Append cancellation trail to original remarks
	orig_remarks = (doc.remarks or "").strip()
	cancel_note = f"[Cancelled: {reason}]"
	updated_remarks = f"{orig_remarks}\n{cancel_note}" if orig_remarks else cancel_note
	doc.db_set("remarks", updated_remarks, update_modified=False)

	# 2. Also append note to Journal Entry user_remark if it exists
	if je_name and frappe.db.exists("Journal Entry", je_name):
		je_remark = (frappe.db.get_value("Journal Entry", je_name, "user_remark") or "").strip()
		updated_je_remark = f"{je_remark}\n{cancel_note}" if je_remark else cancel_note
		frappe.db.set_value("Journal Entry", je_name, "user_remark", updated_je_remark, update_modified=False)

		# Unlink to prevent foreign key reference blockage
		doc.db_set("journal_entry", None, update_modified=False)

		je_docstatus = cint(frappe.db.get_value("Journal Entry", je_name, "docstatus"))
		if je_docstatus == 1:
			je_doc = frappe.get_doc("Journal Entry", je_name)
			je_doc.flags.ignore_permissions = True
			je_doc.cancel()
		elif je_docstatus == 0:
			frappe.delete_doc("Journal Entry", je_name, ignore_permissions=True)

	# 3. Cancel or delete Fleet Trip Expense
	doc.reload()
	if cint(doc.docstatus) == 1:
		doc.flags.ignore_permissions = True
		doc.cancel()
	elif cint(doc.docstatus) == 0:
		doc.flags.ignore_permissions = True
		doc.delete()


def unlink_trip_money_adjustment_refs(expense_claim: str | None = None):
	expense_claim = (expense_claim or "").strip()
	if not expense_claim:
		return
	if not frappe.db.exists("DocType", "Waybill Trip Money Adjustment"):
		return

	frappe.db.sql(
		"""
		UPDATE `tabWaybill Trip Money Adjustment`
		SET `expense_claim` = NULL, `status` = 'Draft'
		WHERE `expense_claim` = %(expense_claim)s
		""",
		{"expense_claim": expense_claim},
	)


def cancel_expense_claim_safely(claim_name: str, reason: str = "Revised route totals after submit"):
	if not frappe.db.exists("Expense Claim", claim_name):
		return

	unlink_trip_money_adjustment_refs(expense_claim=claim_name)

	claim_doc = frappe.get_doc("Expense Claim", claim_name)

	orig_remark = (claim_doc.remark or "").strip()
	cancel_note = f"[Cancelled: {reason}]"
	updated_remark = f"{orig_remark}\n{cancel_note}" if orig_remark else cancel_note
	claim_doc.db_set("remark", updated_remark, update_modified=False)

	for row in claim_doc.get("expenses") or []:
		row_desc = (row.description or "").strip()
		updated_row_desc = f"{row_desc}\n{cancel_note}" if row_desc else cancel_note
		frappe.db.set_value(
			"Expense Claim Detail", row.name, "description", updated_row_desc, update_modified=False
		)

	claim_doc.reload()
	if cint(claim_doc.docstatus) == 1:
		claim_doc.flags.ignore_permissions = True
		claim_doc.cancel()
	elif cint(claim_doc.docstatus) == 0:
		claim_doc.flags.ignore_permissions = True
		claim_doc.delete()
