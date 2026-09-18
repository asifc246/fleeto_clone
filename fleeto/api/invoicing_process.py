import frappe
from frappe import _
from frappe.utils import flt, getdate, today

from fleeto.api.trip_expense import _get_cost_center_for_way_bill, _get_vehicle_dimension_field

TRANSPORTATION_FEES_ITEM = "TRANSPORTATION FEES"
SUPPLIER_PRICING_FIELD = "custom_pricing"


def get_customer_invoice_accounts(company):
	company = (company or "").strip()
	if not company:
		frappe.throw(_("Company is required."))

	if not frappe.db.exists("Fleeto Settings", "Fleeto Settings"):
		frappe.throw(_("Configure customer invoicing accounts in Fleeto Settings."))

	settings = frappe.get_single("Fleeto Settings")
	for row in settings.get("customer_invoice_account_mappings") or []:
		if (row.company or "").strip() != company:
			continue
		debit_account = (row.debit_account or "").strip()
		credit_account = (row.credit_account or "").strip()
		if debit_account and credit_account:
			return {
				"debit_account": debit_account,
				"credit_account": credit_account,
			}

	frappe.throw(
		_("Customer invoice accounts are not configured for company {0} in Fleeto Settings.").format(
			company
		)
	)


def get_supplier_route_prices(transporter):
	transporter = (transporter or "").strip()
	if not transporter:
		return {}

	supplier_meta = frappe.get_meta("Supplier")
	if not supplier_meta.has_field(SUPPLIER_PRICING_FIELD):
		return {}

	supplier = frappe.get_doc("Supplier", transporter)
	prices = {}
	for row in supplier.get(SUPPLIER_PRICING_FIELD) or []:
		route = (getattr(row, "route", None) or "").strip()
		if route:
			prices[route] = flt(getattr(row, "price", None))

	return prices


def get_transporter_route_price(transporter, transport_route):
	transport_route = (transport_route or "").strip()
	if not transport_route:
		return 0
	return flt(get_supplier_route_prices(transporter).get(transport_route))


def _normalize_waybill_names(waybill_names):
	names = []
	seen = set()
	for name in waybill_names or []:
		name = (name or "").strip()
		if not name or name in seen:
			continue
		if name.lower() in {"total", "totals"}:
			continue
		seen.add(name)
		names.append(name)
	return names


def _load_waybill_docs(waybill_names):
	waybill_names = _normalize_waybill_names(waybill_names)
	if not waybill_names:
		return []

	docs = []
	for name in waybill_names:
		if frappe.db.exists("Project Waybill", name):
			docs.append(frappe.get_doc("Project Waybill", name))
	return docs


def _get_waybill_route_rows(waybill_name):
	return frappe.get_all(
		"Route Details",
		filters={"parent": waybill_name, "parenttype": "Project Waybill"},
		fields=["route_master", "route_name", "revenue", "lolo"],
		order_by="idx asc",
	)


def _build_waybill_invoice_detail(waybill):
	routes = _get_waybill_route_rows(waybill.name)
	revenue = sum(flt(row.get("revenue")) for row in routes)
	transporter = (waybill.transporter or "").strip()
	transport_total = 0
	route_prices = []
	missing_prices = []

	if transporter:
		supplier_prices = get_supplier_route_prices(transporter)
		for route in routes:
			transport_route = (route.get("route_master") or "").strip()
			price = flt(supplier_prices.get(transport_route)) if transport_route else 0
			route_label = route.get("route_name") or transport_route or ""
			if transport_route and not price:
				missing_prices.append(route_label or transport_route)
			transport_total += price
			route_prices.append(
				{
					"transport_route": transport_route,
					"route_name": route_label,
					"price": price,
				}
			)

	return {
		"waybill": waybill.name,
		"customer": waybill.customer,
		"project": waybill.project or "",
		"vehicle": waybill.vehicle or "",
		"transporter": transporter,
		"company": waybill.company,
		"posting_date": waybill.posting_date,
		"invoicing_status": waybill.invoicing_status or "Uninvoiced",
		"revenue": revenue,
		"transport_total": transport_total,
		"route_prices": route_prices,
		"missing_prices": missing_prices,
		"can_create_po": bool(transporter and transport_total > 0 and not missing_prices),
	}


def _validate_processing_request(customer, company, waybill_names):
	customer = (customer or "").strip()
	company = (company or "").strip()
	if not customer:
		frappe.throw(_("Customer is required."), title=_("Missing Customer"))
	if not company:
		frappe.throw(_("Company is required."), title=_("Missing Company"))
	waybill_names = _normalize_waybill_names(waybill_names)
	if not waybill_names:
		frappe.throw(_("Select at least one waybill."), title=_("No Waybills Selected"))

	waybills = _load_waybill_docs(waybill_names)
	loaded_names = {waybill.name for waybill in waybills}
	missing = [name for name in waybill_names if name not in loaded_names]
	if missing:
		frappe.throw(
			_("One or more selected waybills were not found: {0}.").format(", ".join(missing)),
			title=_("Invalid Waybill"),
		)

	for waybill in waybills:
		if (waybill.customer or "").strip() != customer:
			frappe.throw(
				_("Waybill {0} does not belong to customer {1}.").format(waybill.name, customer),
				title=_("Customer Mismatch"),
			)
		if (waybill.company or "").strip() != company:
			frappe.throw(
				_("Waybill {0} does not belong to company {1}.").format(waybill.name, company),
				title=_("Company Mismatch"),
			)
		if (waybill.invoicing_status or "Uninvoiced") == "Invoiced":
			frappe.throw(
				_("Waybill {0} is already invoiced.").format(waybill.name),
				title=_("Already Invoiced"),
			)

	return waybills


@frappe.whitelist()
def get_invoicing_preview(customer, company, waybills=None):
	waybill_names = frappe.parse_json(waybills) if isinstance(waybills, str) else (waybills or [])
	waybill_list = _validate_processing_request(customer, company, waybill_names)
	accounts = get_customer_invoice_accounts(company)

	details = [_build_waybill_invoice_detail(waybill) for waybill in waybill_list]
	total_revenue = sum(flt(row.get("revenue")) for row in details)
	total_transport = sum(flt(row.get("transport_total")) for row in details)
	po_count = sum(1 for row in details if row.get("transporter"))
	blockers = []

	if total_revenue <= 0:
		blockers.append(_("Total revenue is zero."))

	for row in details:
		if row.get("transporter") and row.get("missing_prices"):
			blockers.append(
				_("Waybill {0}: missing transporter price for route(s) {1}.").format(
					row.get("waybill"),
					", ".join(row.get("missing_prices") or []),
				)
			)

	return {
		"customer": customer,
		"company": company,
		"debit_account": accounts["debit_account"],
		"credit_account": accounts["credit_account"],
		"waybill_count": len(details),
		"total_revenue": total_revenue,
		"total_transport": total_transport,
		"purchase_order_count": po_count,
		"journal_entry_amount": total_revenue,
		"waybills": details,
		"blockers": blockers,
		"can_process": not blockers,
	}


def _append_journal_line(
	je,
	account,
	amount,
	is_debit,
	party_type=None,
	party=None,
	project=None,
	cost_center=None,
	vehicle=None,
	vehicle_field=None,
	user_remark=None,
):
	row = je.append("accounts", {})
	row.account = account
	amount = flt(amount)
	if is_debit:
		row.debit_in_account_currency = amount
	else:
		row.credit_in_account_currency = amount
	if party_type and party:
		row.party_type = party_type
		row.party = party
	if project:
		row.project = project
	if cost_center:
		row.cost_center = cost_center
	if vehicle and vehicle_field:
		row.set(vehicle_field, vehicle)
	if user_remark:
		row.user_remark = user_remark
	return row


def _get_waybill_names_for_remark(waybill_details):
	return [
		(detail.get("waybill") or "").strip()
		for detail in waybill_details or []
		if (detail.get("waybill") or "").strip()
	]


def _format_waybill_remark(waybill_details):
	return ", ".join(_get_waybill_names_for_remark(waybill_details))


def _create_batch_journal_entry(customer, company, waybill_details, posting_date):
	accounts = get_customer_invoice_accounts(company)
	total_revenue = sum(flt(row.get("revenue")) for row in waybill_details if flt(row.get("revenue")) > 0)
	if total_revenue <= 0:
		frappe.throw(_("Total revenue is zero."), title=_("Nothing To Invoice"))

	vehicle_field = _get_vehicle_dimension_field()
	waybill_remark = _format_waybill_remark(waybill_details)
	je = frappe.new_doc("Journal Entry")
	je.voucher_type = "Journal Entry"
	je.company = company
	je.posting_date = getdate(posting_date or today())
	if waybill_remark:
		je.user_remark = _("Customer invoicing for {0} | Waybills: {1}").format(customer, waybill_remark)
	else:
		je.user_remark = _("Customer invoicing for {0}").format(customer)

	_append_journal_line(
		je,
		account=accounts["debit_account"],
		amount=total_revenue,
		is_debit=True,
		party_type="Customer",
		party=customer,
		user_remark=waybill_remark or _("Customer revenue batch"),
	)

	for detail in waybill_details:
		amount = flt(detail.get("revenue"))
		if amount <= 0:
			continue

		waybill = frappe.get_doc("Project Waybill", detail.get("waybill"))
		cost_center = _get_cost_center_for_way_bill(waybill)
		_append_journal_line(
			je,
			account=accounts["credit_account"],
			amount=amount,
			is_debit=False,
			project=waybill.project,
			cost_center=cost_center,
			vehicle=(waybill.vehicle or "").strip() or None,
			vehicle_field=vehicle_field,
			user_remark=_("Project Waybill {0}").format(waybill.name),
		)

	je.set_missing_values()
	je.insert(ignore_permissions=True)
	je.submit()
	return je.name


def _get_transportation_item():
	if not frappe.db.exists("Item", TRANSPORTATION_FEES_ITEM):
		frappe.throw(
			_("Item {0} was not found. Please create it before processing transporter purchase orders.").format(
				TRANSPORTATION_FEES_ITEM
			),
			title=_("Missing Item"),
		)
	return TRANSPORTATION_FEES_ITEM


def _create_waybill_purchase_order(waybill, posting_date):
	transporter = (waybill.transporter or "").strip()
	if not transporter:
		return None

	detail = _build_waybill_invoice_detail(waybill)
	if detail.get("missing_prices"):
		frappe.throw(
			_("Waybill {0} is missing transporter prices for: {1}").format(
				waybill.name,
				", ".join(detail.get("missing_prices") or []),
			),
			title=_("Missing Transporter Price"),
		)

	item_code = _get_transportation_item()
	po = frappe.new_doc("Purchase Order")
	po.company = waybill.company
	po.supplier = transporter
	po.transaction_date = getdate(posting_date or today())
	po.schedule_date = getdate(posting_date or today())

	for route in detail.get("route_prices") or []:
		price = flt(route.get("price"))
		if price <= 0:
			continue
		row = po.append("items", {})
		row.item_code = item_code
		row.qty = 1
		row.rate = price
		row.schedule_date = po.schedule_date
		route_name = route.get("route_name") or route.get("transport_route") or ""
		row.description = _("Waybill {0} / {1}").format(waybill.name, route_name)

	if not po.items:
		return None

	po.set_missing_values()
	po.insert(ignore_permissions=True)
	po.submit()
	_link_purchase_order_to_waybill(waybill.name, po.name, po.status)
	return po.name


def _link_purchase_order_to_waybill(waybill_name, purchase_order, status=None):
	waybill_name = (waybill_name or "").strip()
	purchase_order = (purchase_order or "").strip()
	if not waybill_name or not purchase_order:
		return

	if not frappe.get_meta("Project Waybill").has_field("purchase_order"):
		return

	values = {"purchase_order": purchase_order}
	if frappe.get_meta("Project Waybill").has_field("purchase_order_status"):
		values["purchase_order_status"] = (
			status or frappe.db.get_value("Purchase Order", purchase_order, "status") or ""
		)

	frappe.db.set_value("Project Waybill", waybill_name, values, update_modified=True)


def sync_waybill_purchase_order_status(doc, method=None):
	if not frappe.get_meta("Project Waybill").has_field("purchase_order"):
		return
	if not frappe.get_meta("Project Waybill").has_field("purchase_order_status"):
		return

	waybills = frappe.get_all(
		"Project Waybill",
		filters={"purchase_order": doc.name},
		pluck="name",
	)
	status = "Cancelled" if method == "on_cancel" else (doc.status or "")
	for waybill_name in waybills:
		frappe.db.set_value(
			"Project Waybill",
			waybill_name,
			{"purchase_order_status": status},
			update_modified=True,
		)


def _mark_waybills_invoiced(waybill_names):
	for waybill_name in waybill_names:
		frappe.db.set_value(
			"Project Waybill",
			waybill_name,
			{"invoicing_status": "Invoiced"},
			update_modified=True,
		)


@frappe.whitelist()
def process_invoicing(customer, company, waybills=None, posting_date=None):
	waybill_names = frappe.parse_json(waybills) if isinstance(waybills, str) else (waybills or [])
	waybill_docs = _validate_processing_request(customer, company, waybill_names)
	preview = get_invoicing_preview(customer, company, waybill_names)
	if not preview.get("can_process"):
		frappe.throw(
			"\n".join(preview.get("blockers") or [_("Invoicing cannot be processed.")]),
			title=_("Invoicing Blocked"),
		)

	details = preview.get("waybills") or []
	journal_entry = _create_batch_journal_entry(customer, company, details, posting_date)

	purchase_orders = []
	for waybill in waybill_docs:
		if not (waybill.transporter or "").strip():
			continue
		po_name = _create_waybill_purchase_order(waybill, posting_date)
		if po_name:
			purchase_orders.append({"waybill": waybill.name, "purchase_order": po_name})

	_mark_waybills_invoiced([doc.name for doc in waybill_docs])

	return {
		"journal_entry": journal_entry,
		"purchase_orders": purchase_orders,
		"waybill_count": len(waybill_docs),
		"total_revenue": preview.get("total_revenue"),
		"total_transport": preview.get("total_transport"),
	}