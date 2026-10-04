import json

import frappe
from frappe import _
from frappe.utils import flt, today

from fleeto.api.trip_expense import (
	_apply_driver_dimension,
	_get_driver_dimension_field,
	_get_way_bill_expense_remark,
	enrich_trip_expense_row_for_display,
	get_driver_accounting_details,
	get_driver_payable_account,
	get_expense_claim_posted_total,
	get_trip_expense_payable_amount,
	post_trip_expense,
	round_company_currency_amount,
)
from fleeto.api.truck_driver_assign import find_active_assignment_for_way_bill

DIESEL_EXPENSE_TYPE = "Diesel"
FLEET_TRIP_EXPENSE_DOCTYPE = "Fleet Trip Expense"
BYPASS_TRIP_AMOUNT_LIMIT_ROLES = frozenset({"Administrator", "Accounts Manager", "Fleeto Manager"})


def _normalize_expense_type(value: str) -> str:
	return (value or "").strip()


def _get_journal_entry_party_row(journal_entry: str, payable_account: str, party: str):
	journal_entry = (journal_entry or "").strip()
	if not journal_entry:
		return None

	filters = {"parent": journal_entry, "party": party}
	if payable_account:
		filters["account"] = payable_account

	return frappe.db.get_value(
		"Journal Entry Account",
		filters,
		["project", "cost_center"],
		as_dict=True,
	)


def _get_way_bill_project(way_bill=None, way_bill_name: str | None = None) -> str | None:
	if way_bill is not None:
		way_bill_name = way_bill_name or getattr(way_bill, "name", None)
		project = (getattr(way_bill, "project", None) or "").strip()
		if project:
			return project

	if way_bill_name:
		project = (frappe.db.get_value("Project Waybill", way_bill_name, "project") or "").strip()
		if project:
			return project

	return None


def _resolve_payment_dimensions(way_bill, trip_expenses: list, driver_details: dict, payable_account: str):
	project = _get_way_bill_project(way_bill=way_bill)

	if not project and trip_expenses:
		for trip_expense in trip_expenses:
			project = _get_way_bill_project(
				way_bill_name=(getattr(trip_expense, "way_bill", None) or "").strip()
			)
			if project:
				break
			if (getattr(trip_expense, "project", None) or "").strip():
				project = trip_expense.project.strip()
				break

	assignment_name = (getattr(way_bill, "truck_driver_assign", None) or "").strip()

	if not assignment_name:
		assignment_name = find_active_assignment_for_way_bill(way_bill) or ""

	if not project and assignment_name:
		project = (frappe.db.get_value("Fleet Truck Driver Assign", assignment_name, "project") or "").strip()

	cost_center = _get_project_cost_center(project) if project else None
	branch = _get_employee_branch(driver_details.get("party"))

	if trip_expenses and not project:
		trip_expense = trip_expenses[0]
		je_row = _get_journal_entry_party_row(
			getattr(trip_expense, "journal_entry", None),
			payable_account,
			driver_details.get("party"),
		)
		if je_row:
			if (je_row.project or "").strip():
				project = je_row.project.strip()
			if not cost_center and (je_row.cost_center or "").strip():
				cost_center = je_row.cost_center.strip()

	if not cost_center:
		cost_center = frappe.get_cached_value("Company", way_bill.company, "cost_center")

	return {
		"project": project or None,
		"cost_center": cost_center or None,
		"branch": branch,
		"driver": driver_details.get("driver"),
	}


def _apply_payment_dimensions(payment_entry, dimensions: dict):
	if dimensions.get("project"):
		payment_entry.project = dimensions["project"]
	if dimensions.get("cost_center"):
		payment_entry.cost_center = dimensions["cost_center"]
	if dimensions.get("branch") and payment_entry.meta.has_field("branch"):
		payment_entry.branch = dimensions["branch"]
	_apply_driver_dimension(
		payment_entry,
		dimensions.get("driver"),
		_get_driver_dimension_field(),
	)


def _refresh_paid_from_details(payment_entry, paid_from: str, cost_center: str | None = None):
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_account_details

	payment_entry.paid_from = paid_from
	acc = get_account_details(paid_from, payment_entry.posting_date, cost_center or payment_entry.cost_center)
	payment_entry.paid_from_account_currency = acc.account_currency
	payment_entry.paid_from_account_balance = acc.account_balance
	payment_entry.paid_from_account_type = acc.account_type


def _apply_fleeto_payment_settings(payment_entry, dimensions: dict):
	paid_from = (dimensions.get("paid_from") or "").strip()
	if paid_from:
		_refresh_paid_from_details(payment_entry, paid_from, dimensions.get("cost_center"))
	_apply_payment_dimensions(payment_entry, dimensions)


def _validate_payment_account_for_company(account: str, company: str) -> str:
	account = (account or "").strip()
	company = (company or "").strip()
	if not account:
		return ""

	account_company = frappe.db.get_value("Account", account, "company")
	if account_company != company:
		frappe.throw(
			_("Account {0} does not belong to company {1}.").format(account, company),
			title=_("Invalid Payment Account"),
		)
	return account


def get_default_bank_account(company: str, project: str | None = None) -> str:
	frappe.throw(
		_(
			"Driver payment accounts are no longer configured in Fleeto Settings. "
			"Trip expenses are posted as accruals only."
		),
		title=_("Driver Payment Disabled"),
	)


def _get_project_cost_center(project: str | None) -> str | None:
	project = (project or "").strip()
	if not project:
		return None
	return frappe.db.get_value("Project", project, "cost_center")


def _get_employee_branch(employee: str | None) -> str | None:
	employee = (employee or "").strip()
	if not employee:
		return None
	return frappe.db.get_value("Employee", employee, "branch")


def get_diesel_trip_expense_name(way_bill_name: str) -> str | None:
	return frappe.db.get_value(
		FLEET_TRIP_EXPENSE_DOCTYPE,
		{
			"way_bill": way_bill_name,
			"expense_type": DIESEL_EXPENSE_TYPE,
			"docstatus": ["<", 2],
			"status": ["!=", "Cancelled"],
		},
		"name",
		order_by="creation desc",
	)


def get_diesel_trip_expense(way_bill_name: str):
	expense_name = get_diesel_trip_expense_name(way_bill_name)
	if not expense_name:
		return None
	return frappe.get_doc(FLEET_TRIP_EXPENSE_DOCTYPE, expense_name)


def get_diesel_trip_expenses(way_bill_name: str, *, submitted_only: bool = False) -> list:
	"""Return all non-cancelled diesel trip expenses for a waybill (oldest first)."""
	way_bill_name = (way_bill_name or "").strip()
	if not way_bill_name:
		return []

	filters = {
		"way_bill": way_bill_name,
		"expense_type": DIESEL_EXPENSE_TYPE,
		"status": ["!=", "Cancelled"],
	}
	if submitted_only:
		filters["docstatus"] = 1
	else:
		filters["docstatus"] = ["<", 2]

	names = frappe.get_all(
		FLEET_TRIP_EXPENSE_DOCTYPE,
		filters=filters,
		pluck="name",
		order_by="creation asc",
	)
	return [frappe.get_doc(FLEET_TRIP_EXPENSE_DOCTYPE, name) for name in names]


def _trip_expense_has_submitted_journal(trip_expense) -> bool:
	journal_entry = (getattr(trip_expense, "journal_entry", None) or "").strip()
	if not journal_entry:
		return False
	return int(frappe.db.get_value("Journal Entry", journal_entry, "docstatus") or 0) == 1


def _fake_pay_single_diesel_expense(trip_expense) -> dict:
	trip_expense.check_permission("write")

	if int(trip_expense.docstatus or 0) != 1:
		frappe.throw(_("Diesel Trip Expense must be posted before it can be marked paid."))

	if not _trip_expense_has_submitted_journal(trip_expense):
		frappe.throw(_("Diesel expense accrual Journal Entry must be submitted before marking paid."))

	payable_amount = get_trip_expense_payable_amount(trip_expense)
	outstanding = max(payable_amount - flt(trip_expense.paid_amount), 0)
	if outstanding <= 0:
		return {
			"trip_expense": trip_expense.name,
			"paid_amount": payable_amount,
			"payment_status": "Paid",
			"already_paid": True,
		}

	sync_trip_expense_payment_amounts(
		trip_expense.name,
		paid_amount=payable_amount,
		sync_payment_entry=False,
	)
	return {
		"trip_expense": trip_expense.name,
		"paid_amount": payable_amount,
		"payment_status": "Paid",
		"already_paid": False,
	}


def sync_trip_expense_payment_amounts(
	trip_expense_name: str,
	payment_entry: str | None = None,
	paid_amount: float | None = None,
	*,
	sync_payment_entry: bool = False,
):
	trip_expense = frappe.get_doc(FLEET_TRIP_EXPENSE_DOCTYPE, trip_expense_name)
	amount = flt(trip_expense.amount)
	paid_amount = flt(paid_amount) if paid_amount is not None else flt(trip_expense.paid_amount)
	outstanding_amount = max(amount - paid_amount, 0)

	if paid_amount <= 0:
		payment_status = "Unpaid"
	elif outstanding_amount > 0:
		payment_status = "Partially Paid"
	else:
		payment_status = "Paid"

	updates = {
		"paid_amount": paid_amount,
		"outstanding_amount": outstanding_amount,
		"payment_status": payment_status,
	}
	if sync_payment_entry:
		updates["payment_entry"] = payment_entry or None
	elif payment_entry:
		updates["payment_entry"] = payment_entry
	elif paid_amount <= 0:
		updates["payment_entry"] = None

	trip_expense.db_set(updates, update_modified=False)


def _get_latest_submitted_payment_entry_for_trip_expense(
	trip_expense_name: str, exclude: str | None = None
) -> str | None:
	trip_expense_name = (trip_expense_name or "").strip()
	if not trip_expense_name:
		return None

	exclude = (exclude or "").strip()
	for row in frappe.get_all(
		"Fleeto Payment Trip Expense",
		filters={"trip_expense": trip_expense_name, "parenttype": "Payment Entry"},
		fields=["parent"],
		order_by="creation desc",
	):
		payment_entry_name = (row.parent or "").strip()
		if not payment_entry_name or payment_entry_name == exclude:
			continue
		if int(frappe.db.get_value("Payment Entry", payment_entry_name, "docstatus") or 0) == 1:
			return payment_entry_name
	return None


@frappe.whitelist()
def get_payment_entry_for_trip_expense(trip_expense_name: str) -> str | None:
	trip_expense_name = (trip_expense_name or "").strip()
	if not trip_expense_name:
		return None

	payment_entry = frappe.db.get_value(FLEET_TRIP_EXPENSE_DOCTYPE, trip_expense_name, "payment_entry")
	if payment_entry and int(frappe.db.get_value("Payment Entry", payment_entry, "docstatus") or 0) == 1:
		return payment_entry

	return _get_latest_submitted_payment_entry_for_trip_expense(trip_expense_name)


@frappe.whitelist()
def cancel_driver_payment_for_trip_expense(trip_expense_name: str):
	trip_expense_name = (trip_expense_name or "").strip()
	if not trip_expense_name:
		frappe.throw(_("Trip Expense name is required."))
	if not frappe.db.exists(FLEET_TRIP_EXPENSE_DOCTYPE, trip_expense_name):
		frappe.throw(_("Trip Expense {0} not found.").format(trip_expense_name))

	trip_expense = frappe.get_doc(FLEET_TRIP_EXPENSE_DOCTYPE, trip_expense_name)
	if not trip_expense.has_permission("write"):
		frappe.throw(_("You do not have permission to update this Trip Expense."))

	if not frappe.has_permission("Payment Entry", "cancel"):
		frappe.throw(_("You are not permitted to cancel Payment Entries."), frappe.PermissionError)

	payment_entry_name = get_payment_entry_for_trip_expense(trip_expense_name)
	if not payment_entry_name:
		frappe.throw(_("No linked Payment Entry found for Trip Expense {0}.").format(trip_expense_name))

	pe_docstatus = int(frappe.db.get_value("Payment Entry", payment_entry_name, "docstatus") or 0)
	if pe_docstatus == 1:
		payment_entry = frappe.get_doc("Payment Entry", payment_entry_name)
		payment_entry.flags.ignore_permissions = True
		payment_entry.cancel()
	elif pe_docstatus == 2:
		sync_trip_expense_payment_amounts(trip_expense_name, paid_amount=0)
	else:
		frappe.throw(_("Payment Entry {0} is not submitted.").format(payment_entry_name))

	return {
		"payment_entry": payment_entry_name,
		"trip_expense": trip_expense_name,
		"message": _("Payment Entry {0} cancelled for Trip Expense {1}.").format(
			payment_entry_name, trip_expense_name
		),
	}


def ensure_diesel_trip_expense(way_bill):
	way_bill_name = way_bill.name if hasattr(way_bill, "name") else way_bill
	way_bill_doc = frappe.get_doc("Project Waybill", way_bill_name) if isinstance(way_bill, str) else way_bill
	diesel_amount = flt(way_bill_doc.total_diesel_cost)

	if diesel_amount <= 0:
		return None

	existing = get_diesel_trip_expense(way_bill_doc.name)
	if existing:
		if int(existing.docstatus or 0) == 0:
			existing.amount = diesel_amount
			existing.remarks = existing.remarks or _get_way_bill_expense_remark(way_bill_doc)
			existing.save(ignore_permissions=True)
		elif flt(existing.amount) != diesel_amount:
			frappe.throw(
				_(
					"Posted Diesel Trip Expense {0} amount does not match Project Waybill total diesel cost."
				).format(existing.name),
				title=_("Diesel Amount Mismatch"),
			)
		sync_trip_expense_payment_amounts(existing.name)
		return existing

	trip_expense = frappe.new_doc(FLEET_TRIP_EXPENSE_DOCTYPE)
	trip_expense.way_bill = way_bill_doc.name
	trip_expense.company = way_bill_doc.company
	trip_expense.currency = frappe.db.get_value("Company", way_bill_doc.company, "default_currency")
	trip_expense.posting_date = today()
	trip_expense.expense_type = DIESEL_EXPENSE_TYPE
	trip_expense.amount = diesel_amount
	trip_expense.remarks = _get_way_bill_expense_remark(way_bill_doc)
	trip_expense.status = "Draft"
	trip_expense.insert(ignore_permissions=True)
	sync_trip_expense_payment_amounts(trip_expense.name)
	return trip_expense


def _diesel_outstanding(way_bill, trip_expense=None) -> float:
	diesel_amount = flt(way_bill.total_diesel_cost if hasattr(way_bill, "total_diesel_cost") else way_bill)
	if trip_expense:
		return max(flt(trip_expense.amount) - flt(trip_expense.paid_amount), 0)
	return diesel_amount


def prepare_trip_expense_for_payment(trip_expense_name: str):
	return post_trip_expense(trip_expense_name)


def _prepare_diesel_trip_expense_for_payment(way_bill):
	trip_expense = ensure_diesel_trip_expense(way_bill)
	if not trip_expense:
		return None

	trip_expense = prepare_trip_expense_for_payment(trip_expense.name)
	outstanding = _diesel_outstanding(way_bill, trip_expense)
	if outstanding <= 0:
		return None
	return trip_expense


def can_bypass_trip_amount_limit() -> bool:
	user = frappe.session.user
	if user == "Administrator":
		return True
	return bool(BYPASS_TRIP_AMOUNT_LIMIT_ROLES & set(frappe.get_roles(user)))


def get_non_diesel_posted_total(way_bill_name: str, exclude_name: str | None = None) -> float:
	if exclude_name:
		total = frappe.db.sql(
			"""
			SELECT COALESCE(SUM(amount), 0)
			FROM `tabFleet Trip Expense`
			WHERE way_bill = %s
				AND expense_type != %s
				AND docstatus = 1
				AND name != %s
			""",
			(way_bill_name, DIESEL_EXPENSE_TYPE, exclude_name),
		)[0][0]
	else:
		total = frappe.db.sql(
			"""
			SELECT COALESCE(SUM(amount), 0)
			FROM `tabFleet Trip Expense`
			WHERE way_bill = %s
				AND expense_type != %s
				AND docstatus = 1
			""",
			(way_bill_name, DIESEL_EXPENSE_TYPE),
		)[0][0]
	return flt(total) + get_expense_claim_posted_total(way_bill_name, exclude_name)


def _get_way_bill_diesel_amount(way_bill) -> float:
	if isinstance(way_bill, str):
		way_bill = frappe.get_doc("Project Waybill", way_bill)
	diesel_precision = way_bill.meta.get_field("total_diesel_cost").precision or 2
	return flt(way_bill.total_diesel_cost, diesel_precision)


def get_diesel_posted_total(way_bill_name: str, exclude_name: str | None = None) -> float:
	filters = {
		"way_bill": way_bill_name,
		"expense_type": DIESEL_EXPENSE_TYPE,
		"docstatus": 1,
	}
	if exclude_name:
		filters["name"] = ["!=", exclude_name]
	return flt(
		sum(flt(row) for row in frappe.get_all(FLEET_TRIP_EXPENSE_DOCTYPE, filters=filters, pluck="amount"))
	)


def _is_diesel_expense(expense_type: str | None) -> bool:
	return _normalize_expense_type(expense_type).lower() == DIESEL_EXPENSE_TYPE.lower()


def is_way_bill_over_trip_amount_limit(way_bill_name: str) -> bool:
	way_bill_name = (way_bill_name or "").strip()
	if not way_bill_name:
		return False

	cap = flt(frappe.db.get_value("Project Waybill", way_bill_name, "total_trip_amount"))
	if cap <= 0:
		return False

	return get_non_diesel_posted_total(way_bill_name) > cap


def is_way_bill_over_diesel_amount_limit(way_bill_name: str) -> bool:
	way_bill_name = (way_bill_name or "").strip()
	if not way_bill_name:
		return False

	way_bill = frappe.get_doc("Project Waybill", way_bill_name)
	cap = _get_way_bill_diesel_amount(way_bill)
	if cap <= 0:
		return False

	return get_diesel_posted_total(way_bill_name) > cap


def _assert_can_pay_over_trip_amount_limit(trip_expenses: list):
	for trip_expense in trip_expenses:
		expense_type = _normalize_expense_type(getattr(trip_expense, "expense_type", None))
		way_bill_name = (getattr(trip_expense, "way_bill", None) or "").strip()
		if not way_bill_name:
			continue

		if _is_diesel_expense(expense_type):
			if not is_way_bill_over_diesel_amount_limit(way_bill_name):
				continue
			if can_bypass_trip_amount_limit():
				continue
			frappe.throw(
				_(
					"Only Administrator, Accounts Manager, and Fleeto Manager can pay diesel Trip Expenses when the Project Waybill diesel cost limit is exceeded."
				),
				frappe.PermissionError,
				title=_("Diesel Amount Limit Exceeded"),
			)
			continue

		if not is_way_bill_over_trip_amount_limit(way_bill_name):
			continue

		if can_bypass_trip_amount_limit():
			continue

		frappe.throw(
			_(
				"Only Administrator, Accounts Manager, and Fleeto Manager can pay non-diesel Trip Expenses when the Project Waybill trip amount limit is exceeded."
			),
			frappe.PermissionError,
			title=_("Trip Amount Limit Exceeded"),
		)


def validate_non_diesel_cap(way_bill_name: str, amount, expense_type: str, exclude_name: str | None = None):
	validate_trip_expense_cap(way_bill_name, amount, expense_type, exclude_name=exclude_name)


def validate_trip_expense_cap(way_bill_name: str, amount, expense_type: str, exclude_name: str | None = None):
	expense_type = _normalize_expense_type(expense_type)
	if not expense_type:
		return

	status = get_trip_expense_cap_status(way_bill_name, amount, expense_type, exclude_name=exclude_name)
	if status.get("allowed"):
		return

	frappe.throw(
		status.get("message") or _("Trip Expense amount exceeds the Project Waybill limit."),
		title=status.get("title") or _("Trip Amount Limit Exceeded"),
	)


@frappe.whitelist()
def check_non_diesel_cap(
	way_bill_name: str,
	amount=None,
	expense_type: str | None = None,
	trip_expense_name: str | None = None,
):
	return check_trip_expense_cap(
		way_bill_name,
		amount,
		expense_type,
		trip_expense_name=trip_expense_name,
	)


@frappe.whitelist()
def check_trip_expense_cap(
	way_bill_name: str,
	amount=None,
	expense_type: str | None = None,
	trip_expense_name: str | None = None,
):
	return get_trip_expense_cap_status(
		way_bill_name,
		amount,
		expense_type,
		exclude_name=(trip_expense_name or "").strip() or None,
	)


def get_non_diesel_cap_status(
	way_bill_name: str,
	amount,
	expense_type: str | None = None,
	exclude_name: str | None = None,
) -> dict:
	return get_trip_expense_cap_status(way_bill_name, amount, expense_type, exclude_name=exclude_name)


def get_trip_expense_cap_status(
	way_bill_name: str,
	amount,
	expense_type: str | None = None,
	exclude_name: str | None = None,
) -> dict:
	way_bill_name = (way_bill_name or "").strip()
	expense_type = _normalize_expense_type(expense_type)
	amount = flt(amount)
	can_bypass = can_bypass_trip_amount_limit()
	is_diesel = _is_diesel_expense(expense_type)

	if not way_bill_name or not expense_type:
		return {
			"allowed": True,
			"requires_confirmation": False,
			"blocked": False,
		}

	if not frappe.db.exists("Project Waybill", way_bill_name):
		frappe.throw(_("Project Waybill {0} not found.").format(way_bill_name))

	way_bill = frappe.get_doc("Project Waybill", way_bill_name)
	if is_diesel:
		cap = _get_way_bill_diesel_amount(way_bill)
		existing_total = get_diesel_posted_total(way_bill_name, exclude_name)
		limit_label = _("Total diesel cost")
		posted_label = _("Already posted (diesel)")
		title = _("Diesel Amount Limit Exceeded")
		zero_cap_message = _(
			"Diesel expenses cannot be added because Project Waybill total diesel cost is zero."
		)
		confirm_intro = _("This diesel expense exceeds the Project Waybill total diesel cost limit.")
		blocked_message = _(
			"Total diesel trip expenses cannot exceed Project Waybill total diesel cost ({0}). "
			"Posted total is {1}; this expense of {2} would bring the total to {3}."
		)
	else:
		cap = flt(way_bill.total_trip_amount)
		existing_total = get_non_diesel_posted_total(way_bill_name, exclude_name)
		limit_label = _("Trip amount limit")
		posted_label = _("Already posted (non-diesel)")
		title = _("Trip Amount Limit Exceeded")
		zero_cap_message = _(
			"Non-diesel expenses cannot be added because Project Waybill total trip amount is zero."
		)
		confirm_intro = _("This non-diesel expense exceeds the Project Waybill trip amount limit.")
		blocked_message = _(
			"Total non-diesel trip expenses cannot exceed Project Waybill total trip amount ({0}). "
			"Posted total is {1}; this expense of {2} would bring the total to {3}."
		)

	projected_total = existing_total + amount
	remaining = max(cap - existing_total, 0)
	currency = frappe.db.get_value("Company", way_bill.company, "default_currency")

	base = {
		"cap": cap,
		"existing_total": existing_total,
		"projected_total": projected_total,
		"remaining": remaining,
		"amount": amount,
		"currency": currency,
		"can_bypass": can_bypass,
		"is_diesel": is_diesel,
		"title": title,
	}

	if cap <= 0 and amount > 0:
		return {
			**base,
			"allowed": can_bypass,
			"requires_confirmation": can_bypass,
			"blocked": not can_bypass,
			"message": zero_cap_message,
		}

	if projected_total <= cap:
		return {
			**base,
			"allowed": True,
			"requires_confirmation": False,
			"blocked": False,
		}

	if can_bypass:
		message = _(
			"{0}<br><br>"
			"<b>{1}:</b> {2}<br>"
			"<b>{3}:</b> {4}<br>"
			"<b>{5}:</b> {6}<br>"
			"<b>{7}:</b> {8}<br><br>"
			"Only Administrator, Accounts Manager, and Fleeto Manager can exceed this limit. Continue?"
		).format(
			confirm_intro,
			limit_label,
			frappe.format(cap, {"fieldtype": "Currency", "options": currency}),
			posted_label,
			frappe.format(existing_total, {"fieldtype": "Currency", "options": currency}),
			_("This expense"),
			frappe.format(amount, {"fieldtype": "Currency", "options": currency}),
			_("New total"),
			frappe.format(projected_total, {"fieldtype": "Currency", "options": currency}),
		)
		return {
			**base,
			"allowed": True,
			"requires_confirmation": True,
			"blocked": False,
			"message": message,
		}

	return {
		**base,
		"allowed": False,
		"requires_confirmation": False,
		"blocked": True,
		"message": blocked_message.format(
			frappe.format(cap, {"fieldtype": "Currency", "options": currency}),
			frappe.format(existing_total, {"fieldtype": "Currency", "options": currency}),
			frappe.format(amount, {"fieldtype": "Currency", "options": currency}),
			frappe.format(projected_total, {"fieldtype": "Currency", "options": currency}),
		),
	}


def _trip_expense_outstanding(trip_expense) -> float:
	payable_amount = get_trip_expense_payable_amount(trip_expense)
	return max(payable_amount - flt(trip_expense.paid_amount), 0)


def _validate_trip_expense_payable(trip_expense):
	if int(trip_expense.docstatus or 0) != 1:
		frappe.throw(_("Trip Expense {0} must be submitted before payment.").format(trip_expense.name))
	if not trip_expense.journal_entry:
		frappe.throw(
			_("Trip Expense {0} must have a Journal Entry before payment.").format(trip_expense.name),
			title=_("Journal Entry Required"),
		)
	if int(frappe.db.get_value("Journal Entry", trip_expense.journal_entry, "docstatus") or 0) != 1:
		frappe.throw(
			_("Journal Entry {0} must be submitted before payment.").format(trip_expense.journal_entry),
			title=_("Journal Entry Required"),
		)
	if _trip_expense_outstanding(trip_expense) <= 0:
		frappe.throw(_("Trip Expense {0} has no outstanding amount to pay.").format(trip_expense.name))


def _parse_trip_expense_payments(trip_expense_payments) -> list[dict]:
	if isinstance(trip_expense_payments, str):
		trip_expense_payments = json.loads(trip_expense_payments)
	if not isinstance(trip_expense_payments, list):
		frappe.throw(_("Trip Expense payment lines are required."))

	rows = []
	for row in trip_expense_payments:
		if not isinstance(row, dict):
			continue
		trip_expense_name = (row.get("trip_expense") or "").strip()
		if not trip_expense_name:
			continue
		parsed = {"trip_expense": trip_expense_name}
		if row.get("pay_amount") is not None and str(row.get("pay_amount")).strip() != "":
			parsed["pay_amount"] = flt(row.get("pay_amount"))
		rows.append(parsed)
	return rows


def _validate_trip_expense_payment_batch(trip_expenses: list, way_bills: list):
	if not trip_expenses:
		frappe.throw(_("Select at least one Trip Expense to pay."))

	driver = (way_bills[0].driver or "").strip()
	company = (way_bills[0].company or "").strip()

	for way_bill in way_bills:
		if int(way_bill.docstatus or 0) != 1:
			frappe.throw(_("Project Waybill {0} must be submitted.").format(way_bill.name))
		if (way_bill.driver or "").strip() != driver:
			frappe.throw(_("All Trip Expenses must belong to Project Waybills with the same driver."))
		if (way_bill.company or "").strip() != company:
			frappe.throw(_("All Trip Expenses must belong to the same company."))

	if not driver:
		frappe.throw(_("Driver is required on the linked Project Waybill(s)."))


def _parse_way_bill_names(way_bill_names) -> list[str]:
	if isinstance(way_bill_names, str):
		try:
			way_bill_names = json.loads(way_bill_names)
		except json.JSONDecodeError:
			way_bill_names = [row.strip() for row in way_bill_names.split(",") if row.strip()]
	if isinstance(way_bill_names, tuple):
		way_bill_names = list(way_bill_names)
	if not isinstance(way_bill_names, list):
		frappe.throw(_("Project Waybill list is required."))

	names = []
	for name in way_bill_names:
		value = (name or "").strip()
		if value:
			names.append(value)
	return names


def _validate_way_bill_batch(way_bill_names: list[str]) -> list:
	if not way_bill_names:
		frappe.throw(_("Select at least one Project Waybill."))

	way_bills = []
	for name in way_bill_names:
		if not frappe.db.exists("Project Waybill", name):
			frappe.throw(_("Project Waybill {0} not found.").format(name))
		way_bills.append(frappe.get_doc("Project Waybill", name))

	driver = (way_bills[0].driver or "").strip()
	company = (way_bills[0].company or "").strip()
	project = (way_bills[0].project or "").strip()

	for way_bill in way_bills:
		if int(way_bill.docstatus or 0) != 1:
			frappe.throw(_("Project Waybill {0} must be submitted.").format(way_bill.name))
		if (way_bill.driver or "").strip() != driver:
			frappe.throw(_("All selected Project Waybills must have the same driver."))
		if (way_bill.company or "").strip() != company:
			frappe.throw(_("All selected Project Waybills must belong to the same company."))
		if project and (way_bill.project or "").strip() != project:
			frappe.throw(_("All selected Project Waybills must belong to the same project."))

	if not driver:
		frappe.throw(_("Driver is required on the selected Project Waybill(s)."))

	return way_bills


@frappe.whitelist()
def get_driver_payment_context(way_bill_names):
	way_bill_names = _parse_way_bill_names(way_bill_names)
	way_bills = _validate_way_bill_batch(way_bill_names)
	driver_details = get_driver_accounting_details(way_bills[0].driver)
	payable_account = get_driver_payable_account(way_bills[0].company)
	diesel_trip_expense = get_diesel_trip_expense(way_bills[0].name)
	dimensions = _resolve_payment_dimensions(
		way_bills[0],
		[diesel_trip_expense] if diesel_trip_expense else [],
		driver_details,
		payable_account,
	)

	return {
		"driver": driver_details["driver"],
		"driver_name": driver_details["driver_name"],
		"employee": driver_details["party"],
		"branch": dimensions["branch"],
		"project": dimensions["project"],
		"cost_center": dimensions["cost_center"],
		"company": way_bills[0].company,
		"way_bills": [row.name for row in way_bills],
	}


@frappe.whitelist()
def get_diesel_payment_status(way_bill_name: str):
	way_bill_name = (way_bill_name or "").strip()
	if not way_bill_name:
		return {}

	way_bill = frappe.get_doc("Project Waybill", way_bill_name)
	diesel_amount = flt(way_bill.total_diesel_cost)
	trip_expenses = get_diesel_trip_expenses(way_bill_name)
	trip_expense = trip_expenses[-1] if trip_expenses else None

	posted_expenses = [row for row in trip_expenses if int(row.docstatus or 0) == 1]
	payable_posted = [row for row in posted_expenses if _trip_expense_has_submitted_journal(row)]
	total_paid = sum(flt(row.paid_amount) for row in payable_posted)
	total_outstanding = sum(
		max(get_trip_expense_payable_amount(row) - flt(row.paid_amount), 0) for row in payable_posted
	)
	unpaid_count = sum(
		1 for row in payable_posted if max(get_trip_expense_payable_amount(row) - flt(row.paid_amount), 0) > 0
	)

	if payable_posted and total_outstanding <= 0:
		payment_status = "Paid"
	elif total_paid > 0 and total_outstanding > 0:
		payment_status = "Partially Paid"
	else:
		payment_status = "Unpaid"

	status = {
		"way_bill": way_bill_name,
		"diesel_required": diesel_amount > 0,
		"diesel_amount": diesel_amount,
		"trip_expense": trip_expense.name if trip_expense else None,
		"trip_expenses": [row.name for row in trip_expenses],
		"trip_expense_count": len(trip_expenses),
		"unpaid_diesel_count": unpaid_count,
		"trip_expense_posted": bool(posted_expenses),
		"journal_entry": trip_expense.journal_entry if trip_expense else None,
		"payment_status": payment_status,
		"paid_amount": total_paid,
		"outstanding_amount": total_outstanding,
		"can_pay_diesel": diesel_amount > 0 and total_outstanding > 0,
		"can_leave": True,
		"message": "",
	}

	if diesel_amount <= 0:
		status["can_pay_diesel"] = False
		status["message"] = _("No diesel payment required.")
		return status

	if not trip_expenses:
		status["can_leave"] = False
		status["can_pay_diesel"] = False
		status["message"] = _("Diesel expense accrual is not posted yet.")
		return status

	if not posted_expenses:
		status["can_leave"] = False
		status["can_pay_diesel"] = False
		status["message"] = _("Diesel Trip Expense must be posted.")
		return status

	if not payable_posted:
		status["can_leave"] = False
		status["can_pay_diesel"] = False
		status["message"] = _("Diesel expense accrual Journal Entry must be submitted.")
		return status

	status["message"] = _("Diesel expense accrual is posted.")
	return status


@frappe.whitelist()
def fake_pay_diesel(way_bill_name: str | None = None, trip_expense_name: str | None = None):
	"""Mark diesel trip expense(s) as paid without creating a Payment Entry (temporary)."""
	way_bill_name = (way_bill_name or "").strip()
	trip_expense_name = (trip_expense_name or "").strip()

	if trip_expense_name:
		trip_expense = frappe.get_doc(FLEET_TRIP_EXPENSE_DOCTYPE, trip_expense_name)
		if not _is_diesel_expense(trip_expense.expense_type):
			frappe.throw(_("Only diesel trip expenses can be marked paid with this action."))
		result = _fake_pay_single_diesel_expense(trip_expense)
		if result.get("already_paid"):
			frappe.throw(_("Diesel expense is already fully paid."), title=_("Already Paid"))
		return {
			"trip_expense": result["trip_expense"],
			"trip_expenses": [result["trip_expense"]],
			"paid_count": 1,
			"paid_amount": result["paid_amount"],
			"payment_status": "Paid",
			"message": _("Diesel expense marked as paid (no accounting entry)."),
		}

	if not way_bill_name:
		frappe.throw(_("Project Waybill or Trip Expense is required."))

	trip_expenses = get_diesel_trip_expenses(way_bill_name, submitted_only=True)
	if not trip_expenses:
		frappe.throw(_("No diesel trip expense found for this Project Waybill."))

	paid_rows = []
	skipped_already_paid = 0
	total_paid_amount = 0.0

	for trip_expense in trip_expenses:
		if not _trip_expense_has_submitted_journal(trip_expense):
			frappe.throw(
				_("Diesel Trip Expense {0} has no submitted Journal Entry.").format(trip_expense.name)
			)
		result = _fake_pay_single_diesel_expense(trip_expense)
		if result.get("already_paid"):
			skipped_already_paid += 1
			continue
		paid_rows.append(result["trip_expense"])
		total_paid_amount += flt(result["paid_amount"])

	if not paid_rows:
		frappe.throw(_("Diesel expense is already fully paid."), title=_("Already Paid"))

	return {
		"trip_expense": paid_rows[-1],
		"trip_expenses": paid_rows,
		"paid_count": len(paid_rows),
		"skipped_already_paid": skipped_already_paid,
		"paid_amount": total_paid_amount,
		"payment_status": "Paid",
		"message": _("Marked {0} diesel expense(s) as paid (no accounting entry).").format(len(paid_rows)),
	}


def _build_payment_entry(
	trip_expenses: list,
	way_bills: list,
	posting_date: str | None = None,
	pay_amounts: dict | None = None,
):
	first_way_bill = way_bills[0]
	driver_details = get_driver_accounting_details(first_way_bill.driver)
	payable_account = get_driver_payable_account(first_way_bill.company)
	dimensions = _resolve_payment_dimensions(first_way_bill, trip_expenses, driver_details, payable_account)
	bank_account = get_default_bank_account(first_way_bill.company, dimensions.get("project"))
	dimensions["paid_from"] = bank_account

	pay_amounts = pay_amounts or {}
	allocations: list[tuple] = []
	for trip_expense in trip_expenses:
		payable_amount = get_trip_expense_payable_amount(trip_expense)
		outstanding = _trip_expense_outstanding(trip_expense)
		if outstanding <= 0:
			continue

		if trip_expense.name in pay_amounts:
			allocated = flt(pay_amounts[trip_expense.name])
			if allocated <= 0:
				continue
			if allocated > outstanding:
				frappe.throw(
					_("Payment amount for Trip Expense {0} cannot exceed outstanding amount {1}.").format(
						trip_expense.name, outstanding
					),
					title=_("Invalid Payment Amount"),
				)
		else:
			allocated = outstanding

		allocations.append((trip_expense, payable_amount, outstanding, allocated))

	if not allocations:
		frappe.throw(_("No payment amount to allocate."))

	total_paid = sum(allocated for _, _, _, allocated in allocations)

	pe = frappe.new_doc("Payment Entry")
	pe.payment_type = "Pay"
	pe.company = first_way_bill.company
	pe.posting_date = posting_date or today()
	pe.party_type = driver_details["party_type"]
	pe.party = driver_details["party"]
	pe.paid_from = bank_account
	pe.paid_to = payable_account
	pe.paid_amount = total_paid
	pe.received_amount = total_paid

	for trip_expense, payable_amount, outstanding, allocated in allocations:
		reference = pe.append("references", {})
		reference.reference_doctype = "Journal Entry"
		reference.reference_name = trip_expense.journal_entry
		reference.total_amount = payable_amount
		reference.outstanding_amount = outstanding
		reference.allocated_amount = allocated
		reference.account = payable_account

		if frappe.get_meta("Payment Entry").has_field("custom_fleeto_trip_expenses"):
			pe.append(
				"custom_fleeto_trip_expenses",
				{
					"trip_expense": trip_expense.name,
					"way_bill": trip_expense.way_bill,
					"allocated_amount": allocated,
				},
			)

	pe.setup_party_account_field()
	pe.set_missing_values()
	pe.set_exchange_rate()
	pe.set_amounts()
	_apply_fleeto_payment_settings(pe, dimensions)
	pe.flags.fleeto_driver_payment = True
	pe.flags.fleeto_payment_dimensions = dimensions
	pe.flags.ignore_permissions = True
	return pe


def _apply_payment_to_trip_expenses(payment_entry_name: str):
	if not payment_entry_name or not frappe.db.exists("Payment Entry", payment_entry_name):
		return

	payment_entry = frappe.get_doc("Payment Entry", payment_entry_name)
	if not payment_entry.get("custom_fleeto_trip_expenses"):
		for reference in payment_entry.get("references") or []:
			if reference.reference_doctype != "Journal Entry" or not reference.reference_name:
				continue
			trip_expense_name = frappe.db.get_value(
				FLEET_TRIP_EXPENSE_DOCTYPE,
				{"journal_entry": reference.reference_name, "docstatus": 1},
				"name",
			)
			if not trip_expense_name:
				continue
			trip_expense = frappe.get_doc(FLEET_TRIP_EXPENSE_DOCTYPE, trip_expense_name)
			new_paid = flt(trip_expense.paid_amount) + flt(reference.allocated_amount)
			sync_trip_expense_payment_amounts(trip_expense.name, payment_entry.name, paid_amount=new_paid)
		return

	for row in payment_entry.custom_fleeto_trip_expenses:
		if not row.trip_expense:
			continue
		trip_expense = frappe.get_doc(FLEET_TRIP_EXPENSE_DOCTYPE, row.trip_expense)
		new_paid = flt(trip_expense.paid_amount) + flt(row.allocated_amount)
		sync_trip_expense_payment_amounts(trip_expense.name, payment_entry.name, paid_amount=new_paid)


def _reverse_payment_from_trip_expenses(payment_entry_name: str):
	if not payment_entry_name or not frappe.db.exists("Payment Entry", payment_entry_name):
		return

	payment_entry = frappe.get_doc("Payment Entry", payment_entry_name)
	rows = payment_entry.get("custom_fleeto_trip_expenses") or []
	if not rows:
		for reference in payment_entry.get("references") or []:
			if reference.reference_doctype != "Journal Entry" or not reference.reference_name:
				continue
			trip_expense_name = frappe.db.get_value(
				FLEET_TRIP_EXPENSE_DOCTYPE,
				{"journal_entry": reference.reference_name, "docstatus": ["!=", 2]},
				"name",
			)
			if trip_expense_name:
				rows.append(
					frappe._dict(
						{"trip_expense": trip_expense_name, "allocated_amount": reference.allocated_amount}
					)
				)

	for row in rows:
		if not row.trip_expense:
			continue
		trip_expense = frappe.get_doc(FLEET_TRIP_EXPENSE_DOCTYPE, row.trip_expense)
		new_paid = max(flt(trip_expense.paid_amount) - flt(row.allocated_amount), 0)
		remaining_payment_entry = _get_latest_submitted_payment_entry_for_trip_expense(
			row.trip_expense,
			exclude=payment_entry_name,
		)
		sync_trip_expense_payment_amounts(
			trip_expense.name,
			remaining_payment_entry,
			paid_amount=new_paid,
			sync_payment_entry=True,
		)


def on_payment_entry_submit(doc, method=None):
	_apply_payment_to_trip_expenses(doc.name)


def on_payment_entry_cancel(doc, method=None):
	_reverse_payment_from_trip_expenses(doc.name)


@frappe.whitelist()
def get_payable_trip_expenses_for_way_bill(way_bill_name: str):
	way_bill_name = (way_bill_name or "").strip()
	if not way_bill_name:
		return {"expenses": [], "currency": None}

	company = frappe.db.get_value("Project Waybill", way_bill_name, "company")
	currency = frappe.db.get_value("Company", company, "default_currency") if company else None
	rows = _fetch_payable_trip_expenses_for_way_bill(way_bill_name)

	return {"expenses": rows, "currency": currency}


@frappe.whitelist()
def get_payable_trip_expenses_for_way_bills(way_bill_names):
	way_bill_names = _parse_way_bill_names(way_bill_names)
	way_bills = _validate_way_bill_batch(way_bill_names)

	company = (way_bills[0].company or "").strip()
	currency = frappe.db.get_value("Company", company, "default_currency") if company else None

	rows = []
	for way_bill in way_bills:
		for row in _fetch_payable_trip_expenses_for_way_bill(way_bill.name):
			row.way_bill = way_bill.name
			rows.append(row)

	return {
		"expenses": rows,
		"currency": currency,
		"way_bills": [way_bill.name for way_bill in way_bills],
		"driver": (way_bills[0].driver or "").strip(),
	}


def _fetch_payable_trip_expenses_for_way_bill(way_bill_name: str) -> list:
	way_bill_name = (way_bill_name or "").strip()
	if not way_bill_name:
		return []

	expenses = frappe.get_all(
		FLEET_TRIP_EXPENSE_DOCTYPE,
		filters={
			"way_bill": way_bill_name,
			"docstatus": 1,
		},
		fields=[
			"name",
			"way_bill",
			"expense_type",
			"amount",
			"paid_amount",
			"outstanding_amount",
			"payment_status",
			"status",
			"journal_entry",
		],
		order_by="creation asc",
	)

	rows = []
	for row in expenses:
		if not row.journal_entry:
			continue
		if int(frappe.db.get_value("Journal Entry", row.journal_entry, "docstatus") or 0) != 1:
			continue
		enriched = enrich_trip_expense_row_for_display(row)
		if flt(enriched.outstanding_amount) <= 0:
			continue
		rows.append(enriched)

	return rows


@frappe.whitelist()
def create_trip_expense_payment_entry(trip_expense_payments, posting_date: str | None = None):
	payments = _parse_trip_expense_payments(trip_expense_payments)
	if not payments:
		frappe.throw(_("Select at least one Trip Expense to pay."))

	trip_expense_docs = []
	pay_amounts = {}
	way_bill_names = []
	seen_way_bills = set()

	for row in payments:
		trip_expense_name = row["trip_expense"]
		if not frappe.db.exists(FLEET_TRIP_EXPENSE_DOCTYPE, trip_expense_name):
			frappe.throw(_("Trip Expense {0} not found.").format(trip_expense_name))

		trip_expense = frappe.get_doc(FLEET_TRIP_EXPENSE_DOCTYPE, trip_expense_name)
		if not trip_expense.has_permission("read"):
			frappe.throw(
				_("You do not have permission to access Trip Expense {0}.").format(trip_expense_name)
			)

		_validate_trip_expense_payable(trip_expense)
		trip_expense_docs.append(trip_expense)

		if "pay_amount" not in row:
			frappe.throw(_("Payment amount is required for Trip Expense {0}.").format(trip_expense_name))

		pay_amount = flt(row["pay_amount"])
		if pay_amount <= 0:
			frappe.throw(
				_("Payment amount for Trip Expense {0} must be greater than zero.").format(trip_expense_name)
			)

		pay_amounts[trip_expense_name] = pay_amount

		way_bill_name = (trip_expense.way_bill or "").strip()
		if way_bill_name and way_bill_name not in seen_way_bills:
			seen_way_bills.add(way_bill_name)
			way_bill_names.append(way_bill_name)

	way_bills = [frappe.get_doc("Project Waybill", name) for name in way_bill_names]
	_validate_trip_expense_payment_batch(trip_expense_docs, way_bills)
	_assert_can_pay_over_trip_amount_limit(trip_expense_docs)

	payment_entry = _build_payment_entry(trip_expense_docs, way_bills, posting_date, pay_amounts)
	payment_entry.insert(ignore_permissions=True)
	payment_entry.submit()

	return {
		"payment_entry": payment_entry.name,
		"trip_expenses": [row.name for row in trip_expense_docs],
		"message": _("Payment Entry {0} submitted for driver payment.").format(payment_entry.name),
	}


@frappe.whitelist()
def create_driver_payment_entry(way_bill_names, posting_date: str | None = None):
	way_bill_names = _parse_way_bill_names(way_bill_names)
	way_bills = _validate_way_bill_batch(way_bill_names)

	trip_expenses = []
	for way_bill in way_bills:
		if flt(way_bill.total_diesel_cost) <= 0:
			frappe.throw(_("Project Waybill {0} has no diesel cost to pay.").format(way_bill.name))

		trip_expense = _prepare_diesel_trip_expense_for_payment(way_bill)
		if trip_expense:
			trip_expenses.append(trip_expense)

	if not trip_expenses:
		frappe.throw(
			_("Selected Project Waybill(s) have no outstanding diesel amount to pay."),
			title=_("Diesel Already Paid"),
		)

	_assert_can_pay_over_trip_amount_limit(trip_expenses)

	payment_entry = _build_payment_entry(trip_expenses, way_bills, posting_date)
	payment_entry.insert(ignore_permissions=True)
	payment_entry.submit()

	return {
		"payment_entry": payment_entry.name,
		"trip_expenses": [row.name for row in trip_expenses],
		"message": _("Payment Entry {0} submitted for driver payment.").format(payment_entry.name),
	}

def driver_mobile_number_fetch(doc, method=None):
    # Guard against recursion
    if frappe.flags.in_driver_sync or not doc.employee:
        return

    # Fetch both cell_number and custom_salary_code in a single DB query
    emp_data = frappe.db.get_value(
        "Employee",
        doc.employee,
        ["cell_number", "custom_salary_code"],
        as_dict=True
    ) or {}

    emp_cell = emp_data.get("cell_number")
    emp_salary_code = emp_data.get("custom_salary_code")

    # --- 1. Phone Number Logic ---
    if emp_cell and not doc.custom_primary_phone_number:
        doc.custom_primary_phone_number = emp_cell

    # --- 2. Salary Code Logic ---
    if emp_salary_code and not doc.custom_salary_code:
        doc.custom_salary_code = emp_salary_code

    # --- 3. Sync changes back to Employee if different ---
    emp_updates = {}

    if doc.custom_primary_phone_number and doc.custom_primary_phone_number != emp_cell:
        emp_updates["cell_number"] = doc.custom_primary_phone_number

    if doc.custom_salary_code and doc.custom_salary_code != emp_salary_code:
        emp_updates["custom_salary_code"] = doc.custom_salary_code

    if emp_updates:
        frappe.flags.in_driver_sync = True
        try:
            frappe.db.set_value(
                "Employee",
                doc.employee,
                emp_updates,
                update_modified=True
            )
        finally:
            frappe.flags.in_driver_sync = False


def employee_mobile_number_fetch(doc, method=None):
    # Guard against recursion
    if frappe.flags.in_driver_sync:
        return

    # Check if a Driver record is linked to this Employee
    driver = frappe.db.get_value(
        "Driver",
        {"employee": doc.name},
        ["name", "custom_primary_phone_number", "custom_salary_code"],
        as_dict=True
    )

    if not driver:
        return

    driver_updates = {}

    # Sync cell number if different
    if doc.cell_number and doc.cell_number != driver.get("custom_primary_phone_number"):
        driver_updates["custom_primary_phone_number"] = doc.cell_number

    # Sync salary code if different
    if doc.custom_salary_code and doc.custom_salary_code != driver.get("custom_salary_code"):
        driver_updates["custom_salary_code"] = doc.custom_salary_code

    if driver_updates:
        frappe.flags.in_driver_sync = True
        try:
            frappe.db.set_value(
                "Driver",
                driver["name"],
                driver_updates,
                update_modified=True
            )
        finally:
            frappe.flags.in_driver_sync = False