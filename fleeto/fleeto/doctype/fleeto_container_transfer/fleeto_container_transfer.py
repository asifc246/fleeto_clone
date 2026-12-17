# # # """Fleeto Container Transfer controller.

# # # Move (one-way) and Swap (two-way) of containers between two Project Bookings (Sales Order).

# # # Design
# # #   * `_analyse()` is the single source of truth: it reads, validates and builds the plan, writes nothing.
# # #     validate, on_submit, the Impact panel and the Container Transfer page all use it.
# # #   * Settings are read server-side on every validate, so the API cannot bypass them.
# # #   * On submit everything goes through frappe.db.set_value (booking and waybills may be submitted, fields are
# # #     read-only). That also avoids Project Waybill.on_update_after_submit, so trip money / diesel expenses
# # #     are NOT cancelled or re-created (they hang off the waybill, not the booking).
# # #   * Incoming containers fill a blank slot of the same type on the receiving booking. If none is available,
# # #     a new Booking Container row is added to that booking and custom_container_qty is increased by the
# # #     number of rows added.
# # #   * Container rows get F/E (full_empty) from the source booking's custom_operation_type when blank, and
# # #     last_activity / activity_date from the latest waybill route activity of the container on its booking.
# # #   * When 'Allow Transfer Between Different Routes' is on, waybill routes that are not on the receiver
# # #     booking can be mapped (route_mapping table) to a route row of the receiver Sales Order. A mapped
# # #     waybill route row takes the selected route, activity, loading and off-loading and is re-priced.
# # #     Unmapped rows keep their current route.
# # #   * on_submit stores a snapshot; cancel reverses from it (restores slots, deletes created rows,
# # #     reduces custom_container_qty again, restores old route values). The snapshot also feeds the
# # #     'Transfer details' panel shown after submit.
# # #   * No accounts approval step: route changes are informational only.
# # #   * Page API (whitelisted functions at the bottom) serves the 'container-transfer' page:
# # #     get_page_impact, get_page_route_data, save_transfer.
# # # """

# # # import json
# # # from collections import Counter, defaultdict
# # # from urllib.parse import quote

# # # import frappe
# # # from frappe import _
# # # from frappe.model.document import Document
# # # from frappe.utils import cint, escape_html, flt

# # # from fleeto.api.project_booking import SO_TO_WAYBILL_FIELD_MAP
# # # from fleeto.api.project_route import get_project_route_billing_amounts
# # # from fleeto.api.truck_driver_assign import get_way_bill_scope_from_project

# # # DOCTYPE = "Fleeto Container Transfer"
# # # BOOKING_DT = "Sales Order"
# # # BOOKING_CONTAINER_DT = "Booking Container"
# # # BOOKING_CONTAINER_FIELD = "custom_containers"
# # # BOOKING_QTY_FIELD = "custom_container_qty"
# # # BOOKING_OPERATION_FIELD = "custom_operation_type"
# # # BOOKING_ROUTE_DT = "Booking Route Details"
# # # BOOKING_ROUTE_FIELD = "custom_route_details"
# # # WAYBILL_DT = "Project Waybill"
# # # WAYBILL_CONTAINER_DT = "Waybill Container"
# # # WAYBILL_ROUTE_DT = "Route Details"

# # # # Route Details fields that change when a waybill route is mapped to a receiver booking route
# # # ROUTE_FIELDS = ("route_master", "route_name", "activity", "loading", "off_loading")

# # # S2R = "Sender to Receiver"
# # # R2S = "Receiver to Sender"


# # # # ---------------------------------------------------------------------------
# # # # Helpers
# # # # ---------------------------------------------------------------------------
# # # def _settings():
# # # 	s = frappe.get_cached_doc("Fleeto Settings")
# # # 	return frappe._dict(
# # # 		move=cint(s.get("enable_container_move")),
# # # 		swap=cint(s.get("enable_container_swap")),
# # # 		diff_routes=cint(s.get("allow_transfer_different_routes")),
# # # 	)


# # # def _norm(v):
# # # 	return str(v or "").strip().upper()


# # # def _ctype(v):
# # # 	return (v or "20DC").strip()


# # # def _link(doctype, name):
# # # 	"""Clickable link to a document form (opens in a new tab). Safe for HTML output."""
# # # 	if not name:
# # # 		return ""
# # # 	slug = doctype.lower().replace(" ", "-")
# # # 	return f"<a href='/app/{slug}/{quote(str(name))}' target='_blank'>{escape_html(name)}</a>"


# # # def _money(v):
# # # 	return f"{flt(v):,.2f}"


# # # def _to_full_empty(value):
# # # 	"""Map a Sales Order operation type to the F/E select options ('Full' / 'Empty')."""
# # # 	v = str(value or "").strip().lower()
# # # 	if not v:
# # # 		return ""
# # # 	if "empty" in v:
# # # 		return "Empty"
# # # 	if "full" in v:
# # # 		return "Full"
# # # 	return ""


# # # def _booking_operation_type(booking):
# # # 	if not booking or not frappe.get_meta(BOOKING_DT).has_field(BOOKING_OPERATION_FIELD):
# # # 		return ""
# # # 	return frappe.db.get_value(BOOKING_DT, booking, BOOKING_OPERATION_FIELD) or ""


# # # def _booking_full_empty(booking):
# # # 	"""F/E value for containers leaving this booking, from Sales Order.custom_operation_type."""
# # # 	return _to_full_empty(_booking_operation_type(booking))


# # # def _booking_project(booking):
# # # 	return frappe.db.get_value(BOOKING_DT, booking, "custom_booking_project") or frappe.db.get_value(
# # # 		BOOKING_DT, booking, "project"
# # # 	)


# # # def _container_no_field():
# # # 	return "container_number" if frappe.get_meta(BOOKING_CONTAINER_DT).has_field("container_number") else "container_no"


# # # def _booking_slots(booking):
# # # 	f = _container_no_field()
# # # 	return frappe.get_all(
# # # 		BOOKING_CONTAINER_DT,
# # # 		filters={"parent": booking, "parenttype": BOOKING_DT, "parentfield": BOOKING_CONTAINER_FIELD},
# # # 		fields=["name", f"{f} as container_number", "container_type", "container_seal", "container_weight"],
# # # 		order_by="idx asc",
# # # 	)


# # # def _next_slot_idx(booking):
# # # 	row = frappe.db.sql(
# # # 		f"""
# # # 		select max(idx) from `tab{BOOKING_CONTAINER_DT}`
# # # 		where parent = %s and parenttype = %s and parentfield = %s
# # # 		""",
# # # 		(booking, BOOKING_DT, BOOKING_CONTAINER_FIELD),
# # # 	)
# # # 	return cint(row[0][0] if row and row[0] else 0) + 1


# # # def _bump_container_qty(booking, delta):
# # # 	"""Add delta (can be negative) to Sales Order.custom_container_qty. Never goes below 0."""
# # # 	if not delta or not frappe.get_meta(BOOKING_DT).has_field(BOOKING_QTY_FIELD):
# # # 		return
# # # 	current = cint(frappe.db.get_value(BOOKING_DT, booking, BOOKING_QTY_FIELD))
# # # 	frappe.db.set_value(BOOKING_DT, booking, BOOKING_QTY_FIELD, max(current + delta, 0), update_modified=False)


# # # def _last_activities(booking):
# # # 	"""{container (normalised): row(activity, activity_date)} - the latest waybill route activity of each
# # # 	container on this booking. 'Latest' = newest active waybill, then its last route row."""
# # # 	rows = frappe.db.sql(
# # # 		f"""
# # # 		select wc.container_number, rd.activity, date(w.creation) as activity_date
# # # 		from `tab{WAYBILL_DT}` w
# # # 		inner join `tab{WAYBILL_CONTAINER_DT}` wc on wc.parent = w.name and wc.parenttype = %(dt)s
# # # 		inner join `tab{WAYBILL_ROUTE_DT}` rd on rd.parent = w.name and rd.parenttype = %(dt)s
# # # 		where w.booking_number = %(booking)s and w.docstatus < 2
# # # 		order by w.creation asc, rd.idx asc
# # # 		""",
# # # 		{"dt": WAYBILL_DT, "booking": booking},
# # # 		as_dict=True,
# # # 	)
# # # 	out = {}
# # # 	for r in rows:
# # # 		out[_norm(r.container_number)] = r  # ascending order, so the last row wins
# # # 	return out


# # # # ----- booking routes (Sales Order custom_route_details) ---------------------
# # # def _link_route_name(project_route):
# # # 	"""route_name of the document that Booking Route Details.project_route links to, if it has one."""
# # # 	if not project_route:
# # # 		return None
# # # 	df = frappe.get_meta(BOOKING_ROUTE_DT).get_field("project_route")
# # # 	dt = df.options if df else None
# # # 	if dt and frappe.db.exists("DocType", dt) and frappe.get_meta(dt).has_field("route_name"):
# # # 		return frappe.db.get_value(dt, project_route, "route_name")
# # # 	return None


# # # def _booking_route_fields():
# # # 	fields = ["name", "idx", "parent", "project_route", "activity", "loading", "off_loading"]
# # # 	if frappe.get_meta(BOOKING_ROUTE_DT).has_field("route_name"):
# # # 		fields.append("route_name")
# # # 	return fields


# # # def _booking_routes(booking):
# # # 	rows = frappe.get_all(
# # # 		BOOKING_ROUTE_DT,
# # # 		filters={"parent": booking, "parenttype": BOOKING_DT, "parentfield": BOOKING_ROUTE_FIELD},
# # # 		fields=_booking_route_fields(),
# # # 		order_by="idx asc",
# # # 	)
# # # 	for r in rows:
# # # 		if not r.get("route_name"):
# # # 			r["route_name"] = _link_route_name(r.project_route) or r.project_route
# # # 	return rows


# # # def _booking_route_row(row_name):
# # # 	"""One Booking Route Details row by name, or None."""
# # # 	fields = [f for f in _booking_route_fields() if f != "name"]
# # # 	row = frappe.db.get_value(BOOKING_ROUTE_DT, row_name, fields, as_dict=True)
# # # 	if not row:
# # # 		return None
# # # 	if not row.get("route_name"):
# # # 		row["route_name"] = _link_route_name(row.project_route) or row.project_route
# # # 	return row


# # # def _route_label(r):
# # # 	"""Display text for a booking route row."""
# # # 	return f"{r.get('route_name') or r.get('project_route') or '-'} / {r.get('activity') or '-'} / {r.get('loading') or '-'} to {r.get('off_loading') or '-'}"


# # # def _wb_route_label(r):
# # # 	"""Display text for a waybill route row."""
# # # 	return f"{r.route_name or r.route_master or '-'} / {r.activity or '-'} / {r.loading or '-'} to {r.off_loading or '-'}"


# # # def _route_dict_label(d):
# # # 	"""Display text for a dict that holds route_master / route_name / activity / loading / off_loading."""
# # # 	return f"{d.get('route_name') or d.get('route_master') or '-'} / {d.get('activity') or '-'} / {d.get('loading') or '-'} to {d.get('off_loading') or '-'}"


# # # def _booking_route_keys(booking):
# # # 	rows = frappe.get_all(
# # # 		BOOKING_ROUTE_DT,
# # # 		filters={"parent": booking, "parenttype": BOOKING_DT, "parentfield": BOOKING_ROUTE_FIELD},
# # # 		fields=["project_route", "activity", "loading", "off_loading"],
# # # 	)
# # # 	return {(_norm(r.project_route), _norm(r.activity), _norm(r.loading), _norm(r.off_loading)) for r in rows}


# # # def _waybill_route_key(r):
# # # 	return (_norm(r.route_master), _norm(r.activity), _norm(r.loading), _norm(r.off_loading))


# # # # ----- waybills --------------------------------------------------------------
# # # def _waybills_for_container(container, booking):
# # # 	return frappe.db.sql(
# # # 		f"""
# # # 		select distinct w.name
# # # 		from `tab{WAYBILL_DT}` w
# # # 		inner join `tab{WAYBILL_CONTAINER_DT}` c on c.parent = w.name and c.parenttype = %(dt)s
# # # 		where w.booking_number = %(booking)s and c.container_number = %(container)s and w.docstatus < 2
# # # 		""",
# # # 		{"dt": WAYBILL_DT, "booking": booking, "container": container},
# # # 		pluck="name",
# # # 	)


# # # def _waybill_containers(waybill):
# # # 	return [
# # # 		c
# # # 		for c in frappe.get_all(
# # # 			WAYBILL_CONTAINER_DT, filters={"parent": waybill, "parenttype": WAYBILL_DT}, pluck="container_number"
# # # 		)
# # # 		if c
# # # 	]


# # # def _waybill_routes(waybill):
# # # 	return frappe.get_all(
# # # 		WAYBILL_ROUTE_DT,
# # # 		filters={"parent": waybill, "parenttype": WAYBILL_DT},
# # # 		fields=["name", "route_master", "route_name", "activity", "loading", "off_loading", "revenue", "lolo"],
# # # 		order_by="idx asc",
# # # 	)


# # # def _processed_pairs(booking):
# # # 	"""(route key, container) pairs already on active waybills of a booking.
# # # 	Mirrors Project Waybill._validate_duplicate_route_activities."""
# # # 	rows = frappe.db.sql(
# # # 		f"""
# # # 		select distinct rd.route_master, rd.activity, rd.loading, rd.off_loading, wc.container_number
# # # 		from `tab{WAYBILL_DT}` w
# # # 		inner join `tab{WAYBILL_ROUTE_DT}` rd on rd.parent = w.name and rd.parenttype = %(dt)s
# # # 		inner join `tab{WAYBILL_CONTAINER_DT}` wc on wc.parent = w.name and wc.parenttype = %(dt)s
# # # 		where w.booking_number = %(booking)s and w.docstatus < 2
# # # 		""",
# # # 		{"dt": WAYBILL_DT, "booking": booking},
# # # 		as_dict=True,
# # # 	)
# # # 	return {(_waybill_route_key(r), _norm(r.container_number)) for r in rows}


# # # def _header_updates(so_name):
# # # 	"""Receiver booking values pushed to a moved waybill. Same mapping as sync_fields_to_waybills."""
# # # 	so = frappe.get_doc(BOOKING_DT, so_name)
# # # 	meta = frappe.get_meta(WAYBILL_DT)
# # # 	updates = {}
# # # 	for so_field, wb_field in SO_TO_WAYBILL_FIELD_MAP.items():
# # # 		if not meta.has_field(wb_field):
# # # 			continue
# # # 		value = so.get(so_field)
# # # 		if wb_field == "operation_type" and value:
# # # 			value = value.upper()
# # # 		updates[wb_field] = value

# # # 	project = so.get("custom_booking_project") or so.get("project")
# # # 	updates["project"] = project
# # # 	updates["customer"] = so.get("customer")
# # # 	if meta.has_field("project_name"):
# # # 		updates["project_name"] = frappe.db.get_value("Project", project, "project_name") if project else None
# # # 	return updates


# # # def _invoicing_status_after_move(old_status, has_damage, from_project, to_project):
# # # 	"""Keep Project Waybill._sync_invoicing_status_from_project behaviour without running validate."""
# # # 	if old_status == "Invoiced" or not to_project:
# # # 		return old_status
# # # 	if not frappe.get_meta("Project").has_field("custom_is_chargeable"):
# # # 		return old_status
# # # 	if not cint(frappe.db.get_value("Project", to_project, "custom_is_chargeable")):
# # # 		return "Non-chargeable"
# # # 	if old_status == "Non-chargeable" and not has_damage:
# # # 		return "Uninvoiced"
# # # 	return old_status


# # # def _recalculate_bookings(waybill_to_booking, bookings):
# # # 	"""Re-run booking status and is_waybill flags using Project Waybill's own methods.

# # # 	waybill_to_booking: {waybill name: booking it points to NOW}.
# # # 	For a booking that no moved waybill points to, a moved waybill is loaded as a host with
# # # 	booking_number overridden and flags.in_delete set, so it is treated as removed from that booking.
# # # 	NOTE: Project Waybill.update_sales_order_route_details calls frappe.db.commit().
# # # 	"""
# # # 	if not waybill_to_booking:
# # # 		return
# # # 	hosts = {}
# # # 	for wb_name, booking in waybill_to_booking.items():
# # # 		hosts.setdefault(booking, wb_name)
# # # 	any_name = next(iter(waybill_to_booking))

# # # 	for booking in bookings:
# # # 		host_name = hosts.get(booking)
# # # 		host = frappe.get_doc(WAYBILL_DT, host_name or any_name)
# # # 		if not host_name:
# # # 			host.booking_number = booking
# # # 			host.flags.in_delete = True
# # # 		host.update_booking_status_by_route_completion()
# # # 		host.update_sales_order_route_details()


# # # # ---------------------------------------------------------------------------
# # # # Controller
# # # # ---------------------------------------------------------------------------
# # # class FleetoContainerTransfer(Document):
# # # 	# ----- lifecycle -------------------------------------------------------
# # # 	def validate(self):
# # # 		self._autopair()
# # # 		res = self._analyse()
# # # 		self._apply_analysis_to_doc(res)
# # # 		for w in res.warnings:
# # # 			frappe.msgprint(w, indicator="orange", alert=True)
# # # 		if res.errors:
# # # 			frappe.throw(
# # # 				"<br>".join(f"&bull; {e}" for e in res.errors),
# # # 				title=_("Container Transfer cannot be saved"),
# # # 			)

# # # 	def on_submit(self):
# # # 		plan = self._analyse()
# # # 		if plan.errors:  # defensive: state may have changed since validate
# # # 			frappe.throw("<br>".join(plan.errors))

# # # 		snapshot = {
# # # 			"slots_prior": [],
# # # 			"slots_filled": [],
# # # 			"slots_created": [],
# # # 			"qty_added": {},
# # # 			"waybills": [],
# # # 			"routes": [],
# # # 		}
# # # 		self._move_slots(snapshot)
# # # 		self._repoint_waybills(plan, snapshot)
# # # 		# store the snapshot BEFORE recalculation (recalculation commits)
# # # 		self.db_set("transfer_snapshot", json.dumps(snapshot, default=str), update_modified=False)
# # # 		_recalculate_bookings(
# # # 			{w.name: w.to_booking for w in plan.waybills.values()}, (self.from_booking, self.to_booking)
# # # 		)
# # # 		for b in (self.from_booking, self.to_booking):
# # # 			frappe.get_doc(BOOKING_DT, b).add_comment("Info", _("Container transfer {0}").format(self.name))

# # # 	def before_cancel(self):
# # # 		snap = self._snapshot()
# # # 		for w in snap.get("waybills", []):
# # # 			cur = frappe.db.get_value(
# # # 				WAYBILL_DT, w["name"], ["booking_number", "sales_invoice", "invoicing_status", "docstatus"], as_dict=True
# # # 			)
# # # 			if not cur or cur.docstatus == 2:
# # # 				continue
# # # 			if cur.sales_invoice or cur.invoicing_status == "Invoiced":
# # # 				frappe.throw(_("Waybill {0} is now invoiced. Cancel the invoice first.").format(w["name"]))
# # # 			if cur.booking_number != w["to_booking"]:
# # # 				frappe.throw(
# # # 					_("Waybill {0} was moved again to {1}. Reverse that change first.").format(
# # # 						w["name"], cur.booking_number
# # # 					)
# # # 				)
# # # 		f = _container_no_field()
# # # 		for s in snap.get("slots_filled", []):
# # # 			if frappe.db.get_value(BOOKING_CONTAINER_DT, s["name"], f) != s["container_number"]:
# # # 				frappe.throw(
# # # 					_("Container slot for {0} changed after the transfer. Cannot reverse automatically.").format(
# # # 						s["container_number"]
# # # 					)
# # # 				)

# # # 	def on_cancel(self):
# # # 		snap = self._snapshot()
# # # 		f = _container_no_field()
# # # 		for w in snap.get("waybills", []):
# # # 			frappe.db.set_value(WAYBILL_DT, w["name"], w["old"], update_modified=False)
# # # 		for r in snap.get("routes", []):
# # # 			values = {"revenue": r["revenue"], "lolo": r["lolo"]}
# # # 			values.update(r.get("route") or {})  # old route, activity, loading, off-loading when a route was mapped
# # # 			frappe.db.set_value(WAYBILL_ROUTE_DT, r["name"], values, update_modified=False)
# # # 		# restore every pre-existing slot that was touched to its prior values
# # # 		for s in snap.get("slots_prior", []):
# # # 			frappe.db.set_value(
# # # 				BOOKING_CONTAINER_DT,
# # # 				s["name"],
# # # 				{f: s["container_number"], "container_seal": s["container_seal"], "container_weight": s["container_weight"]},
# # # 				update_modified=False,
# # # 			)
# # # 		# remove rows that this transfer added to the receiving booking
# # # 		created = snap.get("slots_created", [])
# # # 		if created:
# # # 			frappe.db.delete(BOOKING_CONTAINER_DT, {"name": ["in", created]})
# # # 		# take the added rows back out of custom_container_qty
# # # 		for booking, added in (snap.get("qty_added") or {}).items():
# # # 			_bump_container_qty(booking, -cint(added))
# # # 		_recalculate_bookings(
# # # 			{w["name"]: w["old"]["booking_number"] for w in snap.get("waybills", [])},
# # # 			(self.from_booking, self.to_booking),
# # # 		)

# # # 	# ----- analysis (read-only) -------------------------------------------
# # # 	def _src_dst(self, row):
# # # 		if row.direction == S2R:
# # # 			return self.from_booking, self.to_booking
# # # 		return self.to_booking, self.from_booking

# # # 	def _autopair(self):
# # # 		"""Swap only: pair rows by order when pair_no is blank."""
# # # 		if self.transfer_type != "Swap":
# # # 			return
# # # 		rows = self.containers or []
# # # 		if all(cint(r.pair_no) for r in rows):
# # # 			return
# # # 		for i, r in enumerate([r for r in rows if r.direction == S2R], 1):
# # # 			r.pair_no = i
# # # 		for i, r in enumerate([r for r in rows if r.direction == R2S], 1):
# # # 			r.pair_no = i

# # # 	def _analyse(self):
# # # 		cfg = _settings()
# # # 		res = frappe._dict(
# # # 			errors=[], warnings=[], waybills={}, route_mismatches=[], row_info={}, counts=frappe._dict(),
# # # 			route_changed=False, repriced=0, new_rows=Counter(), analysed=False,
# # # 		)
# # # 		err = res.errors.append

# # # 		# 1. settings
# # # 		if not (cfg.move or cfg.swap):
# # # 			err(_("Container Transfer is disabled in Fleeto Settings."))
# # # 			return res
# # # 		if self.transfer_type == "Move" and not cfg.move:
# # # 			err(_("Container Move is disabled in Fleeto Settings."))
# # # 		if self.transfer_type == "Swap" and not cfg.swap:
# # # 			err(_("Container Swap is disabled in Fleeto Settings."))

# # # 		# 2. bookings
# # # 		if not (self.from_booking and self.to_booking):
# # # 			return res
# # # 		if self.from_booking == self.to_booking:
# # # 			err(_("From Booking and To Booking must be different."))
# # # 			return res
# # # 		for b in (self.from_booking, self.to_booking):
# # # 			if frappe.db.get_value(BOOKING_DT, b, "docstatus") == 2:
# # # 				err(_("Booking {0} is cancelled.").format(b))
# # # 		if res.errors:
# # # 			return res

# # # 		from_project = _booking_project(self.from_booking)
# # # 		to_project = _booking_project(self.to_booking)
# # # 		project_of = {self.from_booking: from_project, self.to_booking: to_project}

# # # 		for b in (self.from_booking, self.to_booking):
# # # 			if project_of[b] and frappe.db.get_value("Project", project_of[b], "custom_cstatus") == "Hold":
# # # 				err(_("Project {0} of booking {1} is on Hold.").format(project_of[b], b))

# # # 		sl_from = frappe.db.get_value(BOOKING_DT, self.from_booking, "custom_shipping_line")
# # # 		sl_to = frappe.db.get_value(BOOKING_DT, self.to_booking, "custom_shipping_line")
# # # 		if sl_from != sl_to:
# # # 			res.warnings.append(_("Shipping line differs: {0} vs {1}.").format(sl_from or "-", sl_to or "-"))

# # # 		# 3. slots and counts
# # # 		slots = {b: _booking_slots(b) for b in (self.from_booking, self.to_booking)}
# # # 		for key, b in (("from", self.from_booking), ("to", self.to_booking)):
# # # 			res.counts[f"{key}_booked"] = len(slots[b])
# # # 			res.counts[f"{key}_present"] = sum(1 for s in slots[b] if s.container_number)
# # # 		res.counts.to_free_slots = res.counts.to_booked - res.counts.to_present

# # # 		# 4. rows
# # # 		rows = self.containers or []
# # # 		if not rows:
# # # 			err(_("Add at least one container."))
# # # 			return res
# # # 		s2r = [r for r in rows if r.direction == S2R]
# # # 		r2s = [r for r in rows if r.direction == R2S]

# # # 		if self.transfer_type == "Move" and r2s:
# # # 			err(_("A Move allows only Sender to Receiver rows."))
# # # 		if self.transfer_type == "Swap":
# # # 			if not s2r or len(s2r) != len(r2s):
# # # 				err(_("A Swap needs the same number of containers in each direction."))
# # # 			elif Counter(cint(r.pair_no) for r in s2r) != Counter(cint(r.pair_no) for r in r2s):
# # # 				err(_("Swap pair numbers must match one row on each side."))

# # # 		for c, n in Counter(_norm(r.container_number) for r in rows).items():
# # # 			if n > 1:
# # # 				err(_("Container {0} appears more than once.").format(c))

# # # 		by_container = {b: {_norm(s.container_number): s for s in slots[b] if s.container_number} for b in slots}
# # # 		incoming = defaultdict(Counter)
# # # 		outgoing = defaultdict(Counter)
# # # 		moved_from = defaultdict(set)

# # # 		for r in rows:
# # # 			src, dst = self._src_dst(r)
# # # 			slot = by_container[src].get(_norm(r.container_number))
# # # 			if not slot:
# # # 				err(_("Row {0}: container {1} is not on booking {2}.").format(r.idx, r.container_number, src))
# # # 				continue
# # # 			t = _ctype(slot.container_type)
# # # 			res.row_info[r.idx] = frappe._dict(container_type=t, waybills=[], invoiced=0)
# # # 			outgoing[src][t] += 1
# # # 			incoming[dst][t] += 1
# # # 			moved_from[src].add(_norm(r.container_number))

# # # 		# slot capacity per booking and type: incoming first uses blank slots and slots freed by outgoing.
# # # 		# Anything beyond that is added as a NEW row on the booking (no error).
# # # 		for b in (self.from_booking, self.to_booking):
# # # 			blanks = Counter(_ctype(s.container_type) for s in slots[b] if not s.container_number)
# # # 			for t, n in incoming[b].items():
# # # 				short = n - blanks[t] - outgoing[b][t]
# # # 				if short > 0:
# # # 					res.new_rows[b] += short
# # # 			if res.new_rows[b]:
# # # 				res.warnings.append(
# # # 					_("Booking {0}: {1} container(s) will be added as new row(s) because no free slot is available.").format(
# # # 						b, res.new_rows[b]
# # # 					)
# # # 				)
# # # 		res.counts.to_new_rows = res.new_rows[self.to_booking]
# # # 		res.counts.from_new_rows = res.new_rows[self.from_booking]

# # # 		# 5. waybills
# # # 		route_keys = {b: _booking_route_keys(b) for b in (self.from_booking, self.to_booking)}
# # # 		# routes the user selected from the receiver Sales Order: {waybill route row: booking route row}
# # # 		mapping = {
# # # 			m.waybill_route: m.to_route_row
# # # 			for m in (self.get("route_mapping") or [])
# # # 			if m.waybill_route and m.to_route_row
# # # 		}
# # # 		pairs = {}
# # # 		for r in rows:
# # # 			if r.idx not in res.row_info:
# # # 				continue
# # # 			src, dst = self._src_dst(r)
# # # 			info = res.row_info[r.idx]
# # # 			for wb_name in _waybills_for_container(r.container_number, src):
# # # 				info.waybills.append(wb_name)
# # # 				if wb_name in res.waybills:
# # # 					continue
# # # 				wb = frappe.db.get_value(
# # # 					WAYBILL_DT,
# # # 					wb_name,
# # # 					["docstatus", "status", "sales_invoice", "invoicing_status", "outsource_transport", "company", "project"],
# # # 					as_dict=True,
# # # 				)
# # # 				if wb.sales_invoice or wb.invoicing_status == "Invoiced":
# # # 					info.invoiced = 1
# # # 					err(_("Waybill {0} is invoiced. Transfer blocked.").format(wb_name))

# # # 				containers = _waybill_containers(wb_name)
# # # 				extra = [c for c in containers if _norm(c) not in moved_from[src]]
# # # 				if extra:
# # # 					# Start with block. Later option: auto-tick companions or split the waybill.
# # # 					err(_("Waybill {0} also holds {1}. Include all its containers in the transfer.").format(wb_name, ", ".join(extra)))

# # # 				routes = _waybill_routes(wb_name)
# # # 				entry = frappe._dict(
# # # 					name=wb_name, from_booking=src, to_booking=dst, containers=containers, routes=routes,
# # # 					status=wb.status, docstatus=wb.docstatus, pricing=[], new_routes={},
# # # 				)
# # # 				res.waybills[wb_name] = entry

# # # 				# route check against the receiving booking; a mismatch can be mapped to a receiver route
# # # 				effective_keys = []
# # # 				for rr in routes:
# # # 					key = _waybill_route_key(rr)
# # # 					if key not in route_keys[dst]:
# # # 						mm = frappe._dict(waybill=wb_name, row=rr.name, dst=dst, text=_wb_route_label(rr), mapped=False, to_text="")
# # # 						to_row = mapping.get(rr.name)
# # # 						if to_row:
# # # 							target = _booking_route_row(to_row)
# # # 							if not target or target.parent != dst:
# # # 								err(
# # # 									_("Waybill {0}: the selected route is not on booking {1}. Select the route again.").format(
# # # 										wb_name, dst
# # # 									)
# # # 								)
# # # 							else:
# # # 								entry.new_routes[rr.name] = {
# # # 									"route_master": target.project_route,
# # # 									"route_name": target.route_name,
# # # 									"activity": target.activity,
# # # 									"loading": target.loading,
# # # 									"off_loading": target.off_loading,
# # # 								}
# # # 								mm.mapped = True
# # # 								mm.to_text = _route_label(target)
# # # 								key = (
# # # 									_norm(target.project_route),
# # # 									_norm(target.activity),
# # # 									_norm(target.loading),
# # # 									_norm(target.off_loading),
# # # 								)
# # # 						res.route_mismatches.append(mm)
# # # 					effective_keys.append(key)

# # # 				# duplicate route + container on the receiving booking (Project Waybill duplicate rule),
# # # 				# checked against the route the waybill will have after the transfer
# # # 				pairs.setdefault(dst, _processed_pairs(dst))
# # # 				for rr, key in zip(routes, effective_keys):
# # # 					shown = entry.new_routes.get(rr.name) or rr
# # # 					for c in containers:
# # # 						if (key, _norm(c)) in pairs[dst]:
# # # 							err(
# # # 								_("Waybill {0}: route {1} ({2}) for container {3} is already processed on booking {4}.").format(
# # # 									wb_name, shown.get("route_name") or shown.get("route_master"), shown.get("activity") or "-", c, dst
# # # 								)
# # # 							)

# # # 				# draft waybills must still pass _sync_scope_from_assignment on next save
# # # 				if wb.docstatus == 0 and not cint(wb.outsource_transport) and project_of[dst] != wb.project:
# # # 					if project_of[dst] and not get_way_bill_scope_from_project(project_of[dst], wb.company):
# # # 						err(
# # # 							_("Draft waybill {0}: no active Fleet Truck Driver Assignment for project {1}.").format(
# # # 								wb_name, project_of[dst]
# # # 							)
# # # 						)

# # # 		res.analysed = True
# # # 		res.route_changed = bool(res.route_mismatches)
# # # 		if res.route_changed and not cfg.diff_routes:
# # # 			shown = "; ".join(f"{m.waybill}: {m.text}" for m in res.route_mismatches[:10])
# # # 			more = len(res.route_mismatches) - 10
# # # 			err(
# # # 				_("Routes not on the receiver booking: {0}{1}. Enable 'Allow Transfer Between Different Routes' in Fleeto Settings to proceed.").format(
# # # 					shown, f" (+{more} more)" if more > 0 else ""
# # # 				)
# # # 			)
# # # 		unmapped = [m for m in res.route_mismatches if not m.mapped]
# # # 		if res.route_changed and cfg.diff_routes and unmapped:
# # # 			res.warnings.append(
# # # 				_("{0} waybill route(s) are not on the receiver booking and have no route selected. They keep their current route. Use Select Routes to pick one.").format(
# # # 					len(unmapped)
# # # 				)
# # # 			)

# # # 		# 6. route change and re-pricing (revenue and lolo only), computed here so problems show before submit
# # # 		for wb in res.waybills.values():
# # # 			dst_project = project_of[wb.to_booking]
# # # 			reprice = bool(dst_project) and (res.route_changed or project_of[wb.from_booking] != dst_project)
# # # 			for rr in wb.routes:
# # # 				new_route = wb.new_routes.get(rr.name)
# # # 				route_master = new_route["route_master"] if new_route else rr.route_master
# # # 				item = {"name": rr.name, "route": new_route}
# # # 				if reprice and route_master:
# # # 					try:
# # # 						amt = get_project_route_billing_amounts(dst_project, route_master)
# # # 					except Exception as e:
# # # 						err(_("Waybill {0}: cannot price route {1} on project {2}: {3}").format(wb.name, route_master, dst_project, e))
# # # 						continue
# # # 					item["revenue"] = flt(amt.get("revenue"))
# # # 					item["lolo"] = flt(amt.get("lolo"))
# # # 					res.repriced += 1
# # # 				elif not new_route:
# # # 					continue
# # # 				wb.pricing.append(item)

# # # 		delivered = [w.name for w in res.waybills.values() if w.status == "Delivered"]
# # # 		if delivered:
# # # 			res.warnings.append(
# # # 				_("{0} delivered waybill(s) will count toward the receiver's completed routes: {1}").format(len(delivered), ", ".join(delivered[:5]))
# # # 			)
# # # 		return res

# # # 	def _apply_analysis_to_doc(self, res):
# # # 		for k in ("from_booked", "from_present", "to_booked", "to_present", "to_free_slots"):
# # # 			if k in res.counts:
# # # 				self.set(k, res.counts[k])
# # # 		self.route_changed = 1 if res.route_changed else 0

# # # 		both = bool(self.from_booking and self.to_booking)
# # # 		full_empty_of = {}  # source booking -> F/E value, looked up once per booking
# # # 		last_of = {}  # source booking -> last activity per container, looked up once per booking
# # # 		for r in self.containers or []:
# # # 			info = res.row_info.get(r.idx)
# # # 			if info:
# # # 				r.container_type = info.container_type
# # # 				r.waybill_count = len(info.waybills)
# # # 				r.waybills = ", ".join(info.waybills)
# # # 				r.has_invoiced_waybill = info.invoiced
# # # 			if both and r.container_number:
# # # 				src = self._src_dst(r)[0]
# # # 				# F/E from the booking the container is leaving; a value set by hand is kept
# # # 				if src not in full_empty_of:
# # # 					full_empty_of[src] = _booking_full_empty(src)
# # # 				if not r.full_empty:
# # # 					r.full_empty = full_empty_of[src]
# # # 				# last activity of the container on its source booking
# # # 				if src not in last_of:
# # # 					last_of[src] = _last_activities(src)
# # # 				la = last_of[src].get(_norm(r.container_number))
# # # 				if la:
# # # 					r.last_activity = la.activity
# # # 					r.activity_date = la.activity_date

# # # 		# route selection: drop rows that no longer match a mismatching waybill route, refresh the texts
# # # 		if res.analysed and (self.get("route_mapping") or []):
# # # 			by_row = {m.row: m for m in res.route_mismatches}
# # # 			keep = [m for m in self.route_mapping if m.waybill_route in by_row]
# # # 			if len(keep) != len(self.route_mapping):
# # # 				frappe.msgprint(
# # # 					_("Route selections for waybills no longer in this transfer were removed."),
# # # 					indicator="orange",
# # # 					alert=True,
# # # 				)
# # # 				self.set("route_mapping", keep)
# # # 			for m in self.route_mapping:
# # # 				mm = by_row[m.waybill_route]
# # # 				m.waybill = mm.waybill
# # # 				m.from_route = mm.text
# # # 				if mm.mapped:
# # # 					m.to_route = mm.to_text

# # # 	# ----- writes (on_submit) ---------------------------------------------
# # # 	def _move_slots(self, snapshot):
# # # 		f = _container_no_field()
# # # 		rows = self.containers
# # # 		priors = {}
# # # 		qty_added = Counter()

# # # 		def remember(slot):
# # # 			if slot.name not in priors:
# # # 				priors[slot.name] = {
# # # 					"name": slot.name,
# # # 					"container_number": slot.container_number,
# # # 					"container_seal": slot.container_seal,
# # # 					"container_weight": slot.container_weight,
# # # 				}

# # # 		carried = {}
# # # 		# 1. clear all outgoing slots first so swaps can reuse them
# # # 		for r in rows:
# # # 			src, _dst = self._src_dst(r)
# # # 			slot = next(s for s in _booking_slots(src) if _norm(s.container_number) == _norm(r.container_number))
# # # 			remember(slot)
# # # 			carried[r.idx] = slot
# # # 			frappe.db.set_value(
# # # 				BOOKING_CONTAINER_DT, slot.name, {f: None, "container_seal": None}, update_modified=False
# # # 			)
# # # 		# 2. fill a blank slot of the same type on the destination; if none, add a new row.
# # # 		#    Number, seal and weight travel with the container.
# # # 		used = set()
# # # 		for r in rows:
# # # 			_src, dst = self._src_dst(r)
# # # 			src_slot = carried[r.idx]
# # # 			ctype = _ctype(src_slot.container_type)
# # # 			blank = next(
# # # 				(
# # # 					s
# # # 					for s in _booking_slots(dst)
# # # 					if not s.container_number and s.name not in used and _ctype(s.container_type) == ctype
# # # 				),
# # # 				None,
# # # 			)
# # # 			if blank:
# # # 				used.add(blank.name)
# # # 				remember(blank)
# # # 				values = {f: src_slot.container_number, "container_seal": src_slot.container_seal}
# # # 				if flt(src_slot.container_weight):
# # # 					values["container_weight"] = src_slot.container_weight
# # # 				frappe.db.set_value(BOOKING_CONTAINER_DT, blank.name, values, update_modified=False)
# # # 				snapshot["slots_filled"].append({"name": blank.name, "container_number": src_slot.container_number})
# # # 			else:
# # # 				new_row = frappe.get_doc(
# # # 					{
# # # 						"doctype": BOOKING_CONTAINER_DT,
# # # 						"parent": dst,
# # # 						"parenttype": BOOKING_DT,
# # # 						"parentfield": BOOKING_CONTAINER_FIELD,
# # # 						"idx": _next_slot_idx(dst),
# # # 						f: src_slot.container_number,
# # # 						"container_type": src_slot.container_type,
# # # 						"container_seal": src_slot.container_seal,
# # # 						"container_weight": src_slot.container_weight,
# # # 					}
# # # 				)
# # # 				new_row.insert(ignore_permissions=True, ignore_mandatory=True)
# # # 				used.add(new_row.name)
# # # 				qty_added[dst] += 1
# # # 				snapshot["slots_created"].append(new_row.name)
# # # 				snapshot["slots_filled"].append({"name": new_row.name, "container_number": src_slot.container_number})

# # # 		# 3. keep Sales Order custom_container_qty in step with the rows that were added
# # # 		for booking, added in qty_added.items():
# # # 			_bump_container_qty(booking, added)
# # # 		snapshot["qty_added"] = dict(qty_added)
# # # 		snapshot["slots_prior"] = list(priors.values())

# # # 	def _repoint_waybills(self, plan, snapshot):
# # # 		header_cache = {}
# # # 		for wb in plan.waybills.values():
# # # 			if wb.to_booking not in header_cache:
# # # 				header_cache[wb.to_booking] = _header_updates(wb.to_booking)
# # # 			new = dict(header_cache[wb.to_booking])
# # # 			new["booking_number"] = wb.to_booking

# # # 			old_fields = ["booking_number", "invoicing_status", *[k for k in new if k != "booking_number"]]
# # # 			old = frappe.db.get_value(WAYBILL_DT, wb.name, list(dict.fromkeys(old_fields)), as_dict=True)

# # # 			has_damage = any(_norm(r.activity).startswith("DAMAGE") for r in wb.routes)
# # # 			status = _invoicing_status_after_move(
# # # 				old.invoicing_status, has_damage, _booking_project(wb.from_booking), new.get("project")
# # # 			)
# # # 			if status != old.invoicing_status:
# # # 				new["invoicing_status"] = status

# # # 			frappe.db.set_value(WAYBILL_DT, wb.name, new, update_modified=False)
# # # 			snapshot["waybills"].append({"name": wb.name, "to_booking": wb.to_booking, "old": dict(old)})

# # # 			# Route rows: selected route (route, activity, loading, off-loading) and re-priced revenue / lolo.
# # # 			# Trip money / diesel rates stay, so expenses are not re-created.
# # # 			by_name = {r.name: r for r in wb.routes}
# # # 			for p in wb.pricing:
# # # 				old_row = by_name[p["name"]]
# # # 				snap = {"name": p["name"], "revenue": old_row.revenue, "lolo": old_row.lolo}
# # # 				values = {}
# # # 				if "revenue" in p:
# # # 					values["revenue"] = p["revenue"]
# # # 					values["lolo"] = p["lolo"]
# # # 				if p.get("route"):
# # # 					snap["route"] = {k: old_row.get(k) for k in ROUTE_FIELDS}
# # # 					values.update(p["route"])
# # # 				snapshot["routes"].append(snap)
# # # 				if values:
# # # 					frappe.db.set_value(WAYBILL_ROUTE_DT, p["name"], values, update_modified=False)

# # # 			frappe.get_doc(WAYBILL_DT, wb.name).add_comment(
# # # 				"Info", _("Moved from {0} to {1} by {2}").format(wb.from_booking, wb.to_booking, self.name)
# # # 			)

# # # 	# ----- misc -------------------------------------------------------------
# # # 	def _snapshot(self):
# # # 		return json.loads(self.transfer_snapshot or "{}")

# # # 	@frappe.whitelist()
# # # 	def get_route_mapping_data(self):
# # # 		"""Data for the 'Select Routes' dialog: mismatching waybill routes and the receiver routes to pick from."""
# # # 		self._autopair()
# # # 		res = self._analyse()
# # # 		cfg = _settings()
# # # 		current = {m.waybill_route: m.to_route_row for m in (self.get("route_mapping") or []) if m.to_route_row}
# # # 		destinations = sorted({m.dst for m in res.route_mismatches})
# # # 		return {
# # # 			"enabled": cint(cfg.diff_routes),
# # # 			"items": [
# # # 				{"waybill": m.waybill, "row": m.row, "text": m.text, "dst": m.dst, "selected": current.get(m.row)}
# # # 				for m in res.route_mismatches
# # # 			],
# # # 			"routes": {
# # # 				b: [{"name": r.name, "label": _route_label(r)} for r in _booking_routes(b)] for b in destinations
# # # 			},
# # # 		}

# # # 	@frappe.whitelist()
# # # 	def get_impact(self):
# # # 		"""HTML for the 'Impact before submit' panel. Writes nothing."""
# # # 		self._autopair()
# # # 		res = self._analyse()
# # # 		h = []
# # # 		if res.errors:
# # # 			h.append("<div class='text-danger'><b>" + _("Blocked") + "</b><ul>")
# # # 			h += [f"<li>{escape_html(e)}</li>" for e in res.errors]
# # # 			h.append("</ul></div>")
# # # 		if res.warnings:
# # # 			h.append("<div class='text-warning'><b>" + _("Warnings") + "</b><ul>")
# # # 			h += [f"<li>{escape_html(w)}</li>" for w in res.warnings]
# # # 			h.append("</ul></div>")
# # # 		if res.route_changed:
# # # 			h.append("<p><span class='indicator-pill orange'>" + _("Route changed") + "</span></p>")
# # # 		if self.from_booking and self.to_booking:
# # # 			h.append(
# # # 				"<p>"
# # # 				+ _("Sender") + ": " + _link(BOOKING_DT, self.from_booking)
# # # 				+ " &rarr; "
# # # 				+ _("Receiver") + ": " + _link(BOOKING_DT, self.to_booking)
# # # 				+ "</p>"
# # # 			)
# # # 		h.append(
# # # 			"<p>"
# # # 			+ _("Waybills re-pointed: {0}. Route rows re-priced (revenue and lolo): {1}. Trip money and diesel stay on the waybills. Booking status and route flags are re-run.").format(
# # # 				len(res.waybills), res.repriced
# # # 			)
# # # 			+ "</p>"
# # # 		)
# # # 		if res.waybills:
# # # 			h.append(
# # # 				"<table class='table table-bordered table-sm'><tr><th>" + _("Waybill") + "</th><th>" + _("From")
# # # 				+ "</th><th>" + _("To") + "</th><th>" + _("Status") + "</th><th>" + _("Containers")
# # # 				+ "</th><th>" + _("Route") + "</th></tr>"
# # # 			)
# # # 			for w in res.waybills.values():
# # # 				changes = []
# # # 				for m in res.route_mismatches:
# # # 					if m.waybill != w.name:
# # # 						continue
# # # 					if m.mapped:
# # # 						changes.append(f"{escape_html(m.text)} &rarr; {escape_html(m.to_text)}")
# # # 					else:
# # # 						changes.append(f"{escape_html(m.text)} (" + _("unchanged") + ")")
# # # 				h.append(
# # # 					f"<tr><td>{_link(WAYBILL_DT, w.name)}</td>"
# # # 					f"<td>{_link(BOOKING_DT, w.from_booking)}</td>"
# # # 					f"<td>{_link(BOOKING_DT, w.to_booking)}</td>"
# # # 					f"<td>{escape_html(w.status or '')}</td><td>{escape_html(', '.join(w.containers))}</td>"
# # # 					f"<td>{'<br>'.join(changes)}</td></tr>"
# # # 				)
# # # 			h.append("</table>")
# # # 		if res.counts:
# # # 			h.append(
# # # 				"<p>"
# # # 				+ _("Receiver: {0} of {1} present, {2} free, {3} new row(s) will be added").format(
# # # 					res.counts.get("to_present", 0),
# # # 					res.counts.get("to_booked", 0),
# # # 					res.counts.get("to_free_slots", 0),
# # # 					res.counts.get("to_new_rows", 0),
# # # 				)
# # # 				+ "</p>"
# # # 			)
# # # 		return "".join(h)

# # # 	# ----- details after submit ---------------------------------------------
# # # 	def _booking_card(self, label, booking, snap):
# # # 		"""One booking card for the 'Transfer details' panel (current state of the booking)."""
# # # 		bk = frappe.db.get_value(BOOKING_DT, booking, ["customer", "custom_shipping_line"], as_dict=True) or frappe._dict()
# # # 		project = _booking_project(booking)
# # # 		slots = _booking_slots(booking)
# # # 		present = sum(1 for s in slots if s.container_number)
# # # 		moved_out = [r.container_number for r in (self.containers or []) if self._src_dst(r)[0] == booking]
# # # 		moved_in = [r.container_number for r in (self.containers or []) if self._src_dst(r)[1] == booking]

# # # 		lines = [
# # # 			(_("Customer"), escape_html(bk.customer or "-")),
# # # 			(_("Project"), _link("Project", project) if project else "-"),
# # # 			(_("Shipping Line"), escape_html(bk.custom_shipping_line or "-")),
# # # 		]
# # # 		op = _booking_operation_type(booking)
# # # 		if op:
# # # 			lines.append((_("Operation Type"), escape_html(op)))
# # # 		lines.append((_("Containers"), _("{0} of {1} booked").format(present, len(slots))))
# # # 		if frappe.get_meta(BOOKING_DT).has_field(BOOKING_QTY_FIELD):
# # # 			lines.append((_("Container Qty"), str(cint(frappe.db.get_value(BOOKING_DT, booking, BOOKING_QTY_FIELD)))))
# # # 		added = cint((snap.get("qty_added") or {}).get(booking))
# # # 		if added:
# # # 			lines.append((_("Rows added by this transfer"), str(added)))
# # # 		lines.append((_("Containers out"), escape_html(", ".join(moved_out)) or "-"))
# # # 		lines.append((_("Containers in"), escape_html(", ".join(moved_in)) or "-"))

# # # 		body = "".join(
# # # 			f"<div style='display:flex;gap:8px;padding:2px 0'><span class='text-muted' style='min-width:150px'>{k}</span><span>{v}</span></div>"
# # # 			for k, v in lines
# # # 		)
# # # 		return (
# # # 			"<div style='flex:1;min-width:280px;border:1px solid var(--border-color);border-radius:8px;padding:12px 14px'>"
# # # 			f"<div style='margin-bottom:6px'><b>{label}</b>: {_link(BOOKING_DT, booking)}</div>{body}</div>"
# # # 		)

# # # 	@frappe.whitelist()
# # # 	def get_submitted_details(self):
# # # 		"""HTML for the 'Transfer details' panel on a submitted or cancelled transfer. Writes nothing."""
# # # 		snap = self._snapshot()
# # # 		h = []
# # # 		if self.docstatus == 2:
# # # 			h.append(
# # # 				"<p class='text-muted'>" + _("This transfer is cancelled. The changes below were reversed.") + "</p>"
# # # 			)

# # # 		# 1. bookings
# # # 		h.append("<div style='display:flex;gap:12px;flex-wrap:wrap;margin-bottom:14px'>")
# # # 		h.append(self._booking_card(_("Sender"), self.from_booking, snap))
# # # 		h.append(self._booking_card(_("Receiver"), self.to_booking, snap))
# # # 		h.append("</div>")

# # # 		# 2. containers
# # # 		h.append("<p><b>" + _("Containers") + "</b></p>")
# # # 		h.append(
# # # 			"<div style='overflow-x:auto'><table class='table table-bordered table-sm'><tr><th>#</th><th>" + _("Direction")
# # # 			+ "</th><th>" + _("Container") + "</th><th>" + _("Type") + "</th><th>" + _("F/E")
# # # 			+ "</th><th>" + _("Waybills") + "</th></tr>"
# # # 		)
# # # 		for r in self.containers or []:
# # # 			wbs = ", ".join(_link(WAYBILL_DT, w.strip()) for w in (r.waybills or "").split(",") if w.strip())
# # # 			h.append(
# # # 				f"<tr><td>{r.idx}</td><td>{escape_html(r.direction or '')}</td><td>{escape_html(r.container_number or '')}</td>"
# # # 				f"<td>{escape_html(r.container_type or '')}</td><td>{escape_html(r.full_empty or '')}</td><td>{wbs or '-'}</td></tr>"
# # # 			)
# # # 		h.append("</table></div>")

# # # 		# 3. waybills (from the snapshot written on submit)
# # # 		route_rows = defaultdict(list)
# # # 		for r in snap.get("routes", []):
# # # 			cur = frappe.db.get_value(
# # # 				WAYBILL_ROUTE_DT,
# # # 				r["name"],
# # # 				["parent", "revenue", "lolo", "route_master", "route_name", "activity", "loading", "off_loading"],
# # # 				as_dict=True,
# # # 			)
# # # 			if cur:
# # # 				route_rows[cur.parent].append((r, cur))

# # # 		h.append("<p><b>" + _("Waybills") + "</b></p>")
# # # 		waybills = snap.get("waybills", [])
# # # 		if not waybills:
# # # 			h.append("<p class='text-muted'>" + _("No waybills were affected by this transfer.") + "</p>")
# # # 		else:
# # # 			h.append(
# # # 				"<div style='overflow-x:auto'><table class='table table-bordered table-sm'><tr><th>" + _("Waybill")
# # # 				+ "</th><th>" + _("Status") + "</th><th>" + _("From Booking") + "</th><th>" + _("To Booking")
# # # 				+ "</th><th>" + _("Containers") + "</th><th>" + _("Route") + "</th><th>" + _("Revenue")
# # # 				+ "</th><th>" + _("Lolo") + "</th></tr>"
# # # 			)
# # # 			for w in waybills:
# # # 				status = frappe.db.get_value(WAYBILL_DT, w["name"], "status") or ""
# # # 				old_booking = (w.get("old") or {}).get("booking_number")
# # # 				changes, old_rev, new_rev, old_lolo, new_lolo = [], 0, 0, 0, 0
# # # 				for snap_row, cur in route_rows.get(w["name"], []):
# # # 					old_rev += flt(snap_row.get("revenue"))
# # # 					new_rev += flt(cur.revenue)
# # # 					old_lolo += flt(snap_row.get("lolo"))
# # # 					new_lolo += flt(cur.lolo)
# # # 					if snap_row.get("route"):
# # # 						changes.append(
# # # 							f"{escape_html(_route_dict_label(snap_row['route']))} &rarr; {escape_html(_route_dict_label(cur))}"
# # # 						)
# # # 				has_rows = bool(route_rows.get(w["name"]))
# # # 				rev = f"{_money(old_rev)} &rarr; {_money(new_rev)}" if has_rows else "-"
# # # 				lolo = f"{_money(old_lolo)} &rarr; {_money(new_lolo)}" if has_rows else "-"
# # # 				h.append(
# # # 					f"<tr><td>{_link(WAYBILL_DT, w['name'])}</td><td>{escape_html(status)}</td>"
# # # 					f"<td>{_link(BOOKING_DT, old_booking)}</td><td>{_link(BOOKING_DT, w['to_booking'])}</td>"
# # # 					f"<td>{escape_html(', '.join(_waybill_containers(w['name'])))}</td>"
# # # 					f"<td>{'<br>'.join(changes) or '-'}</td><td>{rev}</td><td>{lolo}</td></tr>"
# # # 				)
# # # 			h.append("</table></div>")
# # # 		return "".join(h)


# # # # ---------------------------------------------------------------------------
# # # # Whitelisted helpers for the form script
# # # # ---------------------------------------------------------------------------
# # # @frappe.whitelist()
# # # def get_transfer_options():
# # # 	cfg = _settings()
# # # 	return {"move": cfg.move, "swap": cfg.swap, "diff_routes": cfg.diff_routes}


# # # @frappe.whitelist()
# # # def get_booking_summary(booking):
# # # 	frappe.has_permission(BOOKING_DT, "read", booking, throw=True)
# # # 	slots = _booking_slots(booking)
# # # 	last = _last_activities(booking)
# # # 	bk = frappe.db.get_value(BOOKING_DT, booking, ["customer", "custom_shipping_line"], as_dict=True) or {}

# # # 	containers = []
# # # 	for s in slots:
# # # 		if not s.container_number:
# # # 			continue
# # # 		la = last.get(_norm(s.container_number))
# # # 		containers.append(
# # # 			{
# # # 				"container_number": s.container_number,
# # # 				"container_type": s.container_type,
# # # 				"last_activity": la.activity if la else None,
# # # 				"activity_date": str(la.activity_date) if la and la.activity_date else None,
# # # 			}
# # # 		)
# # # 	return {
# # # 		"booked": len(slots),
# # # 		"present": len(containers),
# # # 		"free": sum(1 for s in slots if not s.container_number),
# # # 		"full_empty": _booking_full_empty(booking),
# # # 		"customer": bk.get("customer"),
# # # 		"project": _booking_project(booking),
# # # 		"shipping_line": bk.get("custom_shipping_line"),
# # # 		"containers": containers,
# # # 	}


# # # # ---------------------------------------------------------------------------
# # # # API for the 'container-transfer' page
# # # # ---------------------------------------------------------------------------
# # # def _transfer_values(data):
# # # 	"""Page payload -> field values of a Fleeto Container Transfer."""
# # # 	data = frappe.parse_json(data) or {}
# # # 	return {
# # # 		"doctype": DOCTYPE,
# # # 		"transfer_type": data.get("transfer_type") or "Move",
# # # 		"posting_date": data.get("posting_date"),
# # # 		"reason": data.get("reason"),
# # # 		"from_booking": data.get("from_booking"),
# # # 		"to_booking": data.get("to_booking"),
# # # 		"containers": [
# # # 			{"direction": c.get("direction"), "container_number": c.get("container_number")}
# # # 			for c in (data.get("containers") or [])
# # # 		],
# # # 		"route_mapping": [
# # # 			{"waybill_route": m.get("waybill_route"), "to_route_row": m.get("to_route_row")}
# # # 			for m in (data.get("route_mapping") or [])
# # # 		],
# # # 	}


# # # def _impact_data(res):
# # # 	"""Structured impact for the page panel (same analysis as the form's Impact panel)."""
# # # 	return {
# # # 		"errors": [str(e) for e in res.errors],
# # # 		"warnings": [str(w) for w in res.warnings],
# # # 		"route_changed": bool(res.route_changed),
# # # 		"mapped": sum(1 for m in res.route_mismatches if m.mapped),
# # # 		"unmapped": sum(1 for m in res.route_mismatches if not m.mapped),
# # # 		"repriced": res.repriced,
# # # 		"waybills": [
# # # 			{
# # # 				"name": w.name,
# # # 				"from_booking": w.from_booking,
# # # 				"to_booking": w.to_booking,
# # # 				"status": w.status,
# # # 				"containers": w.containers,
# # # 			}
# # # 			for w in res.waybills.values()
# # # 		],
# # # 		"counts": dict(res.counts),
# # # 		"new_rows": {b: n for b, n in res.new_rows.items() if n},
# # # 	}


# # # @frappe.whitelist()
# # # def get_page_impact(data):
# # # 	"""Impact of an unsaved transfer. Writes nothing."""
# # # 	frappe.has_permission(DOCTYPE, "create", throw=True)
# # # 	doc = frappe.get_doc(_transfer_values(data))
# # # 	doc._autopair()
# # # 	return _impact_data(doc._analyse())


# # # @frappe.whitelist()
# # # def get_page_route_data(data):
# # # 	"""Data for the Select Routes dialog of the page."""
# # # 	frappe.has_permission(DOCTYPE, "create", throw=True)
# # # 	doc = frappe.get_doc(_transfer_values(data))
# # # 	return doc.get_route_mapping_data()


# # # @frappe.whitelist()
# # # def save_transfer(data, name=None, submit=0):
# # # 	"""Create a draft (or update the draft `name`) and optionally submit it."""
# # # 	values = _transfer_values(data)
# # # 	if name:
# # # 		doc = frappe.get_doc(DOCTYPE, name)
# # # 		if doc.docstatus != 0:
# # # 			frappe.throw(_("{0} is already submitted or cancelled.").format(name))
# # # 		doc.check_permission("write")
# # # 		doc.update({k: v for k, v in values.items() if k != "doctype"})
# # # 		doc.save()
# # # 	else:
# # # 		doc = frappe.get_doc(values)
# # # 		doc.insert()
# # # 	if cint(submit):
# # # 		doc.submit()
# # # 	return {"name": doc.name, "docstatus": doc.docstatus}

# # """Fleeto Container Transfer controller.

# # Move (one-way) and Swap (two-way) of containers between two Project Bookings (Sales Order).

# # Design
# #   * `_analyse()` is the single source of truth: it reads, validates and builds the plan, writes nothing.
# #     validate, on_submit, the Impact panel and the Container Transfer page all use it.
# #   * Settings are read server-side on every validate, so the API cannot bypass them.
# #   * On submit everything goes through frappe.db.set_value (booking and waybills may be submitted, fields are
# #     read-only). That also avoids Project Waybill.on_update_after_submit, so trip money / diesel expenses
# #     are NOT cancelled or re-created (they hang off the waybill, not the booking).
# #   * Incoming containers fill a blank slot of the same type on the receiving booking. If none is available,
# #     a new Booking Container row is added to that booking.
# #   * Sales Order custom_container_qty changes by the net effect per booking:
# #         new rows added to the booking  -  max(containers out - containers in, 0)
# #     so a Move lowers the sender by the number moved out, a new row raises the receiver, and a Swap
# #     leaves both unchanged. The change that was really applied is stored in the snapshot for cancel.
# #   * Container rows get F/E (full_empty) from the source booking's custom_operation_type when blank, and
# #     last_activity / activity_date from the latest waybill route activity of the container on its booking.
# #   * When 'Allow Transfer Between Different Routes' is on, waybill routes that are not on the receiver
# #     booking can be mapped (route_mapping table) to a route row of the receiver Sales Order. A mapped
# #     waybill route row takes the selected route, activity, loading and off-loading and is re-priced.
# #     Unmapped rows keep their current route.
# #   * on_submit stores a snapshot; cancel reverses from it (restores slots, deletes created rows,
# #     reverses custom_container_qty, restores old route values). The snapshot also feeds the
# #     'Transfer details' panel shown after submit.
# #   * No accounts approval step: route changes are informational only.
# #   * Page API (whitelisted functions at the bottom) serves the 'container-transfer' page:
# #     get_page_impact, get_page_route_data, save_transfer.
# # """

# # import json
# # from collections import Counter, defaultdict
# # from urllib.parse import quote

# # import frappe
# # from frappe import _
# # from frappe.model.document import Document
# # from frappe.utils import cint, escape_html, flt

# # from fleeto.api.project_booking import SO_TO_WAYBILL_FIELD_MAP
# # from fleeto.api.project_route import get_project_route_billing_amounts
# # from fleeto.api.truck_driver_assign import get_way_bill_scope_from_project

# # DOCTYPE = "Fleeto Container Transfer"
# # BOOKING_DT = "Sales Order"
# # BOOKING_CONTAINER_DT = "Booking Container"
# # BOOKING_CONTAINER_FIELD = "custom_containers"
# # BOOKING_QTY_FIELD = "custom_container_qty"
# # BOOKING_OPERATION_FIELD = "custom_operation_type"
# # BOOKING_ROUTE_DT = "Booking Route Details"
# # BOOKING_ROUTE_FIELD = "custom_route_details"
# # WAYBILL_DT = "Project Waybill"
# # WAYBILL_CONTAINER_DT = "Waybill Container"
# # WAYBILL_ROUTE_DT = "Route Details"

# # # Route Details fields that change when a waybill route is mapped to a receiver booking route
# # ROUTE_FIELDS = ("route_master", "route_name", "activity", "loading", "off_loading")

# # S2R = "Sender to Receiver"
# # R2S = "Receiver to Sender"


# # # ---------------------------------------------------------------------------
# # # Helpers
# # # ---------------------------------------------------------------------------
# # def _settings():
# # 	s = frappe.get_cached_doc("Fleeto Settings")
# # 	return frappe._dict(
# # 		move=cint(s.get("enable_container_move")),
# # 		swap=cint(s.get("enable_container_swap")),
# # 		diff_routes=cint(s.get("allow_transfer_different_routes")),
# # 	)


# # def _norm(v):
# # 	return str(v or "").strip().upper()


# # def _ctype(v):
# # 	return (v or "20DC").strip()


# # def _link(doctype, name):
# # 	"""Clickable link to a document form (opens in a new tab). Safe for HTML output."""
# # 	if not name:
# # 		return ""
# # 	slug = doctype.lower().replace(" ", "-")
# # 	return f"<a href='/app/{slug}/{quote(str(name))}' target='_blank'>{escape_html(name)}</a>"


# # def _money(v):
# # 	return f"{flt(v):,.2f}"


# # def _to_full_empty(value):
# # 	"""Map a Sales Order operation type to the F/E select options ('Full' / 'Empty')."""
# # 	v = str(value or "").strip().lower()
# # 	if not v:
# # 		return ""
# # 	if "empty" in v:
# # 		return "Empty"
# # 	if "full" in v:
# # 		return "Full"
# # 	return ""


# # def _booking_operation_type(booking):
# # 	if not booking or not frappe.get_meta(BOOKING_DT).has_field(BOOKING_OPERATION_FIELD):
# # 		return ""
# # 	return frappe.db.get_value(BOOKING_DT, booking, BOOKING_OPERATION_FIELD) or ""


# # def _booking_full_empty(booking):
# # 	"""F/E value for containers leaving this booking, from Sales Order.custom_operation_type."""
# # 	return _to_full_empty(_booking_operation_type(booking))


# # def _booking_project(booking):
# # 	return frappe.db.get_value(BOOKING_DT, booking, "custom_booking_project") or frappe.db.get_value(
# # 		BOOKING_DT, booking, "project"
# # 	)


# # def _container_no_field():
# # 	return "container_number" if frappe.get_meta(BOOKING_CONTAINER_DT).has_field("container_number") else "container_no"


# # def _booking_slots(booking):
# # 	f = _container_no_field()
# # 	return frappe.get_all(
# # 		BOOKING_CONTAINER_DT,
# # 		filters={"parent": booking, "parenttype": BOOKING_DT, "parentfield": BOOKING_CONTAINER_FIELD},
# # 		fields=["name", f"{f} as container_number", "container_type", "container_seal", "container_weight"],
# # 		order_by="idx asc",
# # 	)


# # def _next_slot_idx(booking):
# # 	row = frappe.db.sql(
# # 		f"""
# # 		select max(idx) from `tab{BOOKING_CONTAINER_DT}`
# # 		where parent = %s and parenttype = %s and parentfield = %s
# # 		""",
# # 		(booking, BOOKING_DT, BOOKING_CONTAINER_FIELD),
# # 	)
# # 	return cint(row[0][0] if row and row[0] else 0) + 1


# # def _bump_container_qty(booking, delta):
# # 	"""Add delta (can be negative) to Sales Order.custom_container_qty. Never goes below 0.
# # 	Returns the change that was really applied (0 when the field is missing)."""
# # 	if not delta or not frappe.get_meta(BOOKING_DT).has_field(BOOKING_QTY_FIELD):
# # 		return 0
# # 	current = cint(frappe.db.get_value(BOOKING_DT, booking, BOOKING_QTY_FIELD))
# # 	new = max(current + delta, 0)
# # 	frappe.db.set_value(BOOKING_DT, booking, BOOKING_QTY_FIELD, new, update_modified=False)
# # 	return new - current


# # def _qty_deltas(outgoing, incoming, new_rows):
# # 	"""custom_container_qty change per booking.

# # 	outgoing / incoming / new_rows: {booking: count}.
# # 	change = new rows added  -  max(containers out - containers in, 0)
# # 	  Move: sender  -N          receiver  +new rows (0 when blank slots are used)
# # 	  Swap: both 0 (out equals in, no new rows)
# # 	"""
# # 	deltas = {}
# # 	for b in set(outgoing) | set(incoming) | set(new_rows):
# # 		d = cint(new_rows.get(b)) - max(cint(outgoing.get(b)) - cint(incoming.get(b)), 0)
# # 		if d:
# # 			deltas[b] = d
# # 	return deltas


# # def _last_activities(booking):
# # 	"""{container (normalised): row(activity, activity_date)} - the latest waybill route activity of each
# # 	container on this booking. 'Latest' = newest active waybill, then its last route row."""
# # 	rows = frappe.db.sql(
# # 		f"""
# # 		select wc.container_number, rd.activity, date(w.creation) as activity_date
# # 		from `tab{WAYBILL_DT}` w
# # 		inner join `tab{WAYBILL_CONTAINER_DT}` wc on wc.parent = w.name and wc.parenttype = %(dt)s
# # 		inner join `tab{WAYBILL_ROUTE_DT}` rd on rd.parent = w.name and rd.parenttype = %(dt)s
# # 		where w.booking_number = %(booking)s and w.docstatus < 2
# # 		order by w.creation asc, rd.idx asc
# # 		""",
# # 		{"dt": WAYBILL_DT, "booking": booking},
# # 		as_dict=True,
# # 	)
# # 	out = {}
# # 	for r in rows:
# # 		out[_norm(r.container_number)] = r  # ascending order, so the last row wins
# # 	return out


# # # ----- booking routes (Sales Order custom_route_details) ---------------------
# # def _link_route_name(project_route):
# # 	"""route_name of the document that Booking Route Details.project_route links to, if it has one."""
# # 	if not project_route:
# # 		return None
# # 	df = frappe.get_meta(BOOKING_ROUTE_DT).get_field("project_route")
# # 	dt = df.options if df else None
# # 	if dt and frappe.db.exists("DocType", dt) and frappe.get_meta(dt).has_field("route_name"):
# # 		return frappe.db.get_value(dt, project_route, "route_name")
# # 	return None


# # def _booking_route_fields():
# # 	fields = ["name", "idx", "parent", "project_route", "activity", "loading", "off_loading"]
# # 	if frappe.get_meta(BOOKING_ROUTE_DT).has_field("route_name"):
# # 		fields.append("route_name")
# # 	return fields


# # def _booking_routes(booking):
# # 	rows = frappe.get_all(
# # 		BOOKING_ROUTE_DT,
# # 		filters={"parent": booking, "parenttype": BOOKING_DT, "parentfield": BOOKING_ROUTE_FIELD},
# # 		fields=_booking_route_fields(),
# # 		order_by="idx asc",
# # 	)
# # 	for r in rows:
# # 		if not r.get("route_name"):
# # 			r["route_name"] = _link_route_name(r.project_route) or r.project_route
# # 	return rows


# # def _booking_route_row(row_name):
# # 	"""One Booking Route Details row by name, or None."""
# # 	fields = [f for f in _booking_route_fields() if f != "name"]
# # 	row = frappe.db.get_value(BOOKING_ROUTE_DT, row_name, fields, as_dict=True)
# # 	if not row:
# # 		return None
# # 	if not row.get("route_name"):
# # 		row["route_name"] = _link_route_name(row.project_route) or row.project_route
# # 	return row


# # def _route_label(r):
# # 	"""Display text for a booking route row."""
# # 	return f"{r.get('route_name') or r.get('project_route') or '-'} / {r.get('activity') or '-'} / {r.get('loading') or '-'} to {r.get('off_loading') or '-'}"


# # def _wb_route_label(r):
# # 	"""Display text for a waybill route row."""
# # 	return f"{r.route_name or r.route_master or '-'} / {r.activity or '-'} / {r.loading or '-'} to {r.off_loading or '-'}"


# # def _route_dict_label(d):
# # 	"""Display text for a dict that holds route_master / route_name / activity / loading / off_loading."""
# # 	return f"{d.get('route_name') or d.get('route_master') or '-'} / {d.get('activity') or '-'} / {d.get('loading') or '-'} to {d.get('off_loading') or '-'}"


# # def _booking_route_keys(booking):
# # 	rows = frappe.get_all(
# # 		BOOKING_ROUTE_DT,
# # 		filters={"parent": booking, "parenttype": BOOKING_DT, "parentfield": BOOKING_ROUTE_FIELD},
# # 		fields=["project_route", "activity", "loading", "off_loading"],
# # 	)
# # 	return {(_norm(r.project_route), _norm(r.activity), _norm(r.loading), _norm(r.off_loading)) for r in rows}


# # def _waybill_route_key(r):
# # 	return (_norm(r.route_master), _norm(r.activity), _norm(r.loading), _norm(r.off_loading))


# # # ----- waybills --------------------------------------------------------------
# # def _waybills_for_container(container, booking):
# # 	return frappe.db.sql(
# # 		f"""
# # 		select distinct w.name
# # 		from `tab{WAYBILL_DT}` w
# # 		inner join `tab{WAYBILL_CONTAINER_DT}` c on c.parent = w.name and c.parenttype = %(dt)s
# # 		where w.booking_number = %(booking)s and c.container_number = %(container)s and w.docstatus < 2
# # 		""",
# # 		{"dt": WAYBILL_DT, "booking": booking, "container": container},
# # 		pluck="name",
# # 	)


# # def _waybill_containers(waybill):
# # 	return [
# # 		c
# # 		for c in frappe.get_all(
# # 			WAYBILL_CONTAINER_DT, filters={"parent": waybill, "parenttype": WAYBILL_DT}, pluck="container_number"
# # 		)
# # 		if c
# # 	]


# # def _waybill_routes(waybill):
# # 	return frappe.get_all(
# # 		WAYBILL_ROUTE_DT,
# # 		filters={"parent": waybill, "parenttype": WAYBILL_DT},
# # 		fields=["name", "route_master", "route_name", "activity", "loading", "off_loading", "revenue", "lolo"],
# # 		order_by="idx asc",
# # 	)


# # def _processed_pairs(booking):
# # 	"""(route key, container) pairs already on active waybills of a booking.
# # 	Mirrors Project Waybill._validate_duplicate_route_activities."""
# # 	rows = frappe.db.sql(
# # 		f"""
# # 		select distinct rd.route_master, rd.activity, rd.loading, rd.off_loading, wc.container_number
# # 		from `tab{WAYBILL_DT}` w
# # 		inner join `tab{WAYBILL_ROUTE_DT}` rd on rd.parent = w.name and rd.parenttype = %(dt)s
# # 		inner join `tab{WAYBILL_CONTAINER_DT}` wc on wc.parent = w.name and wc.parenttype = %(dt)s
# # 		where w.booking_number = %(booking)s and w.docstatus < 2
# # 		""",
# # 		{"dt": WAYBILL_DT, "booking": booking},
# # 		as_dict=True,
# # 	)
# # 	return {(_waybill_route_key(r), _norm(r.container_number)) for r in rows}


# # def _header_updates(so_name):
# # 	"""Receiver booking values pushed to a moved waybill. Same mapping as sync_fields_to_waybills."""
# # 	so = frappe.get_doc(BOOKING_DT, so_name)
# # 	meta = frappe.get_meta(WAYBILL_DT)
# # 	updates = {}
# # 	for so_field, wb_field in SO_TO_WAYBILL_FIELD_MAP.items():
# # 		if not meta.has_field(wb_field):
# # 			continue
# # 		value = so.get(so_field)
# # 		if wb_field == "operation_type" and value:
# # 			value = value.upper()
# # 		updates[wb_field] = value

# # 	project = so.get("custom_booking_project") or so.get("project")
# # 	updates["project"] = project
# # 	updates["customer"] = so.get("customer")
# # 	if meta.has_field("project_name"):
# # 		updates["project_name"] = frappe.db.get_value("Project", project, "project_name") if project else None
# # 	return updates


# # def _invoicing_status_after_move(old_status, has_damage, from_project, to_project):
# # 	"""Keep Project Waybill._sync_invoicing_status_from_project behaviour without running validate."""
# # 	if old_status == "Invoiced" or not to_project:
# # 		return old_status
# # 	if not frappe.get_meta("Project").has_field("custom_is_chargeable"):
# # 		return old_status
# # 	if not cint(frappe.db.get_value("Project", to_project, "custom_is_chargeable")):
# # 		return "Non-chargeable"
# # 	if old_status == "Non-chargeable" and not has_damage:
# # 		return "Uninvoiced"
# # 	return old_status


# # def _recalculate_bookings(waybill_to_booking, bookings):
# # 	"""Re-run booking status and is_waybill flags using Project Waybill's own methods.

# # 	waybill_to_booking: {waybill name: booking it points to NOW}.
# # 	For a booking that no moved waybill points to, a moved waybill is loaded as a host with
# # 	booking_number overridden and flags.in_delete set, so it is treated as removed from that booking.
# # 	NOTE: Project Waybill.update_sales_order_route_details calls frappe.db.commit().
# # 	"""
# # 	if not waybill_to_booking:
# # 		return
# # 	hosts = {}
# # 	for wb_name, booking in waybill_to_booking.items():
# # 		hosts.setdefault(booking, wb_name)
# # 	any_name = next(iter(waybill_to_booking))

# # 	for booking in bookings:
# # 		host_name = hosts.get(booking)
# # 		host = frappe.get_doc(WAYBILL_DT, host_name or any_name)
# # 		if not host_name:
# # 			host.booking_number = booking
# # 			host.flags.in_delete = True
# # 		host.update_booking_status_by_route_completion()
# # 		host.update_sales_order_route_details()


# # # ---------------------------------------------------------------------------
# # # Controller
# # # ---------------------------------------------------------------------------
# # class FleetoContainerTransfer(Document):
# # 	# ----- lifecycle -------------------------------------------------------
# # 	def validate(self):
# # 		self._autopair()
# # 		res = self._analyse()
# # 		self._apply_analysis_to_doc(res)
# # 		for w in res.warnings:
# # 			frappe.msgprint(w, indicator="orange", alert=True)
# # 		if res.errors:
# # 			frappe.throw(
# # 				"<br>".join(f"&bull; {e}" for e in res.errors),
# # 				title=_("Container Transfer cannot be saved"),
# # 			)

# # 	def on_submit(self):
# # 		plan = self._analyse()
# # 		if plan.errors:  # defensive: state may have changed since validate
# # 			frappe.throw("<br>".join(plan.errors))

# # 		snapshot = {
# # 			"slots_prior": [],
# # 			"slots_filled": [],
# # 			"slots_created": [],
# # 			"qty_added": {},
# # 			"qty_delta": {},
# # 			"waybills": [],
# # 			"routes": [],
# # 		}
# # 		self._move_slots(snapshot)
# # 		self._repoint_waybills(plan, snapshot)
# # 		# store the snapshot BEFORE recalculation (recalculation commits)
# # 		self.db_set("transfer_snapshot", json.dumps(snapshot, default=str), update_modified=False)
# # 		_recalculate_bookings(
# # 			{w.name: w.to_booking for w in plan.waybills.values()}, (self.from_booking, self.to_booking)
# # 		)
# # 		for b in (self.from_booking, self.to_booking):
# # 			frappe.get_doc(BOOKING_DT, b).add_comment("Info", _("Container transfer {0}").format(self.name))

# # 	def before_cancel(self):
# # 		snap = self._snapshot()
# # 		for w in snap.get("waybills", []):
# # 			cur = frappe.db.get_value(
# # 				WAYBILL_DT, w["name"], ["booking_number", "sales_invoice", "invoicing_status", "docstatus"], as_dict=True
# # 			)
# # 			if not cur or cur.docstatus == 2:
# # 				continue
# # 			if cur.sales_invoice or cur.invoicing_status == "Invoiced":
# # 				frappe.throw(_("Waybill {0} is now invoiced. Cancel the invoice first.").format(w["name"]))
# # 			if cur.booking_number != w["to_booking"]:
# # 				frappe.throw(
# # 					_("Waybill {0} was moved again to {1}. Reverse that change first.").format(
# # 						w["name"], cur.booking_number
# # 					)
# # 				)
# # 		f = _container_no_field()
# # 		for s in snap.get("slots_filled", []):
# # 			if frappe.db.get_value(BOOKING_CONTAINER_DT, s["name"], f) != s["container_number"]:
# # 				frappe.throw(
# # 					_("Container slot for {0} changed after the transfer. Cannot reverse automatically.").format(
# # 						s["container_number"]
# # 					)
# # 				)

# # 	def on_cancel(self):
# # 		snap = self._snapshot()
# # 		f = _container_no_field()
# # 		for w in snap.get("waybills", []):
# # 			frappe.db.set_value(WAYBILL_DT, w["name"], w["old"], update_modified=False)
# # 		for r in snap.get("routes", []):
# # 			values = {"revenue": r["revenue"], "lolo": r["lolo"]}
# # 			values.update(r.get("route") or {})  # old route, activity, loading, off-loading when a route was mapped
# # 			frappe.db.set_value(WAYBILL_ROUTE_DT, r["name"], values, update_modified=False)
# # 		# restore every pre-existing slot that was touched to its prior values
# # 		for s in snap.get("slots_prior", []):
# # 			frappe.db.set_value(
# # 				BOOKING_CONTAINER_DT,
# # 				s["name"],
# # 				{f: s["container_number"], "container_seal": s["container_seal"], "container_weight": s["container_weight"]},
# # 				update_modified=False,
# # 			)
# # 		# remove rows that this transfer added to the receiving booking
# # 		created = snap.get("slots_created", [])
# # 		if created:
# # 			frappe.db.delete(BOOKING_CONTAINER_DT, {"name": ["in", created]})
# # 		# give custom_container_qty back what this transfer changed. Transfers submitted before
# # 		# qty_delta existed only stored the rows they added (qty_added).
# # 		deltas = snap.get("qty_delta")
# # 		if deltas is None:
# # 			deltas = snap.get("qty_added") or {}
# # 		for booking, d in deltas.items():
# # 			_bump_container_qty(booking, -cint(d))
# # 		_recalculate_bookings(
# # 			{w["name"]: w["old"]["booking_number"] for w in snap.get("waybills", [])},
# # 			(self.from_booking, self.to_booking),
# # 		)

# # 	# ----- analysis (read-only) -------------------------------------------
# # 	def _src_dst(self, row):
# # 		if row.direction == S2R:
# # 			return self.from_booking, self.to_booking
# # 		return self.to_booking, self.from_booking

# # 	def _autopair(self):
# # 		"""Swap only: pair rows by order when pair_no is blank."""
# # 		if self.transfer_type != "Swap":
# # 			return
# # 		rows = self.containers or []
# # 		if all(cint(r.pair_no) for r in rows):
# # 			return
# # 		for i, r in enumerate([r for r in rows if r.direction == S2R], 1):
# # 			r.pair_no = i
# # 		for i, r in enumerate([r for r in rows if r.direction == R2S], 1):
# # 			r.pair_no = i

# # 	def _analyse(self):
# # 		cfg = _settings()
# # 		res = frappe._dict(
# # 			errors=[], warnings=[], waybills={}, route_mismatches=[], row_info={}, counts=frappe._dict(),
# # 			route_changed=False, repriced=0, new_rows=Counter(), qty_delta={}, analysed=False,
# # 		)
# # 		err = res.errors.append

# # 		# 1. settings
# # 		if not (cfg.move or cfg.swap):
# # 			err(_("Container Transfer is disabled in Fleeto Settings."))
# # 			return res
# # 		if self.transfer_type == "Move" and not cfg.move:
# # 			err(_("Container Move is disabled in Fleeto Settings."))
# # 		if self.transfer_type == "Swap" and not cfg.swap:
# # 			err(_("Container Swap is disabled in Fleeto Settings."))

# # 		# 2. bookings
# # 		if not (self.from_booking and self.to_booking):
# # 			return res
# # 		if self.from_booking == self.to_booking:
# # 			err(_("From Booking and To Booking must be different."))
# # 			return res
# # 		for b in (self.from_booking, self.to_booking):
# # 			if frappe.db.get_value(BOOKING_DT, b, "docstatus") == 2:
# # 				err(_("Booking {0} is cancelled.").format(b))
# # 		if res.errors:
# # 			return res

# # 		from_project = _booking_project(self.from_booking)
# # 		to_project = _booking_project(self.to_booking)
# # 		project_of = {self.from_booking: from_project, self.to_booking: to_project}

# # 		for b in (self.from_booking, self.to_booking):
# # 			if project_of[b] and frappe.db.get_value("Project", project_of[b], "custom_cstatus") == "Hold":
# # 				err(_("Project {0} of booking {1} is on Hold.").format(project_of[b], b))

# # 		sl_from = frappe.db.get_value(BOOKING_DT, self.from_booking, "custom_shipping_line")
# # 		sl_to = frappe.db.get_value(BOOKING_DT, self.to_booking, "custom_shipping_line")
# # 		if sl_from != sl_to:
# # 			res.warnings.append(_("Shipping line differs: {0} vs {1}.").format(sl_from or "-", sl_to or "-"))

# # 		# 3. slots and counts
# # 		slots = {b: _booking_slots(b) for b in (self.from_booking, self.to_booking)}
# # 		for key, b in (("from", self.from_booking), ("to", self.to_booking)):
# # 			res.counts[f"{key}_booked"] = len(slots[b])
# # 			res.counts[f"{key}_present"] = sum(1 for s in slots[b] if s.container_number)
# # 		res.counts.to_free_slots = res.counts.to_booked - res.counts.to_present

# # 		# 4. rows
# # 		rows = self.containers or []
# # 		if not rows:
# # 			err(_("Add at least one container."))
# # 			return res
# # 		s2r = [r for r in rows if r.direction == S2R]
# # 		r2s = [r for r in rows if r.direction == R2S]

# # 		if self.transfer_type == "Move" and r2s:
# # 			err(_("A Move allows only Sender to Receiver rows."))
# # 		if self.transfer_type == "Swap":
# # 			if not s2r or len(s2r) != len(r2s):
# # 				err(_("A Swap needs the same number of containers in each direction."))
# # 			elif Counter(cint(r.pair_no) for r in s2r) != Counter(cint(r.pair_no) for r in r2s):
# # 				err(_("Swap pair numbers must match one row on each side."))

# # 		for c, n in Counter(_norm(r.container_number) for r in rows).items():
# # 			if n > 1:
# # 				err(_("Container {0} appears more than once.").format(c))

# # 		by_container = {b: {_norm(s.container_number): s for s in slots[b] if s.container_number} for b in slots}
# # 		incoming = defaultdict(Counter)
# # 		outgoing = defaultdict(Counter)
# # 		moved_from = defaultdict(set)

# # 		for r in rows:
# # 			src, dst = self._src_dst(r)
# # 			slot = by_container[src].get(_norm(r.container_number))
# # 			if not slot:
# # 				err(_("Row {0}: container {1} is not on booking {2}.").format(r.idx, r.container_number, src))
# # 				continue
# # 			t = _ctype(slot.container_type)
# # 			res.row_info[r.idx] = frappe._dict(container_type=t, waybills=[], invoiced=0)
# # 			outgoing[src][t] += 1
# # 			incoming[dst][t] += 1
# # 			moved_from[src].add(_norm(r.container_number))

# # 		# slot capacity per booking and type: incoming first uses blank slots and slots freed by outgoing.
# # 		# Anything beyond that is added as a NEW row on the booking (no error).
# # 		for b in (self.from_booking, self.to_booking):
# # 			blanks = Counter(_ctype(s.container_type) for s in slots[b] if not s.container_number)
# # 			for t, n in incoming[b].items():
# # 				short = n - blanks[t] - outgoing[b][t]
# # 				if short > 0:
# # 					res.new_rows[b] += short
# # 			if res.new_rows[b]:
# # 				res.warnings.append(
# # 					_("Booking {0}: {1} container(s) will be added as new row(s) because no free slot is available.").format(
# # 						b, res.new_rows[b]
# # 					)
# # 				)
# # 		res.counts.to_new_rows = res.new_rows[self.to_booking]
# # 		res.counts.from_new_rows = res.new_rows[self.from_booking]

# # 		# custom_container_qty change per booking (shown before submit, applied on submit)
# # 		if frappe.get_meta(BOOKING_DT).has_field(BOOKING_QTY_FIELD):
# # 			res.qty_delta = _qty_deltas(
# # 				{b: sum(outgoing[b].values()) for b in outgoing},
# # 				{b: sum(incoming[b].values()) for b in incoming},
# # 				res.new_rows,
# # 			)

# # 		# 5. waybills
# # 		route_keys = {b: _booking_route_keys(b) for b in (self.from_booking, self.to_booking)}
# # 		# routes the user selected from the receiver Sales Order: {waybill route row: booking route row}
# # 		mapping = {
# # 			m.waybill_route: m.to_route_row
# # 			for m in (self.get("route_mapping") or [])
# # 			if m.waybill_route and m.to_route_row
# # 		}
# # 		pairs = {}
# # 		for r in rows:
# # 			if r.idx not in res.row_info:
# # 				continue
# # 			src, dst = self._src_dst(r)
# # 			info = res.row_info[r.idx]
# # 			for wb_name in _waybills_for_container(r.container_number, src):
# # 				info.waybills.append(wb_name)
# # 				if wb_name in res.waybills:
# # 					continue
# # 				wb = frappe.db.get_value(
# # 					WAYBILL_DT,
# # 					wb_name,
# # 					["docstatus", "status", "sales_invoice", "invoicing_status", "outsource_transport", "company", "project"],
# # 					as_dict=True,
# # 				)
# # 				if wb.sales_invoice or wb.invoicing_status == "Invoiced":
# # 					info.invoiced = 1
# # 					err(_("Waybill {0} is invoiced. Transfer blocked.").format(wb_name))

# # 				containers = _waybill_containers(wb_name)
# # 				extra = [c for c in containers if _norm(c) not in moved_from[src]]
# # 				if extra:
# # 					# Start with block. Later option: auto-tick companions or split the waybill.
# # 					err(_("Waybill {0} also holds {1}. Include all its containers in the transfer.").format(wb_name, ", ".join(extra)))

# # 				routes = _waybill_routes(wb_name)
# # 				entry = frappe._dict(
# # 					name=wb_name, from_booking=src, to_booking=dst, containers=containers, routes=routes,
# # 					status=wb.status, docstatus=wb.docstatus, pricing=[], new_routes={},
# # 				)
# # 				res.waybills[wb_name] = entry

# # 				# route check against the receiving booking; a mismatch can be mapped to a receiver route
# # 				effective_keys = []
# # 				for rr in routes:
# # 					key = _waybill_route_key(rr)
# # 					if key not in route_keys[dst]:
# # 						mm = frappe._dict(waybill=wb_name, row=rr.name, dst=dst, text=_wb_route_label(rr), mapped=False, to_text="")
# # 						to_row = mapping.get(rr.name)
# # 						if to_row:
# # 							target = _booking_route_row(to_row)
# # 							if not target or target.parent != dst:
# # 								err(
# # 									_("Waybill {0}: the selected route is not on booking {1}. Select the route again.").format(
# # 										wb_name, dst
# # 									)
# # 								)
# # 							else:
# # 								entry.new_routes[rr.name] = {
# # 									"route_master": target.project_route,
# # 									"route_name": target.route_name,
# # 									"activity": target.activity,
# # 									"loading": target.loading,
# # 									"off_loading": target.off_loading,
# # 								}
# # 								mm.mapped = True
# # 								mm.to_text = _route_label(target)
# # 								key = (
# # 									_norm(target.project_route),
# # 									_norm(target.activity),
# # 									_norm(target.loading),
# # 									_norm(target.off_loading),
# # 								)
# # 						res.route_mismatches.append(mm)
# # 					effective_keys.append(key)

# # 				# duplicate route + container on the receiving booking (Project Waybill duplicate rule),
# # 				# checked against the route the waybill will have after the transfer
# # 				pairs.setdefault(dst, _processed_pairs(dst))
# # 				for rr, key in zip(routes, effective_keys):
# # 					shown = entry.new_routes.get(rr.name) or rr
# # 					for c in containers:
# # 						if (key, _norm(c)) in pairs[dst]:
# # 							err(
# # 								_("Waybill {0}: route {1} ({2}) for container {3} is already processed on booking {4}.").format(
# # 									wb_name, shown.get("route_name") or shown.get("route_master"), shown.get("activity") or "-", c, dst
# # 								)
# # 							)

# # 				# draft waybills must still pass _sync_scope_from_assignment on next save
# # 				if wb.docstatus == 0 and not cint(wb.outsource_transport) and project_of[dst] != wb.project:
# # 					if project_of[dst] and not get_way_bill_scope_from_project(project_of[dst], wb.company):
# # 						err(
# # 							_("Draft waybill {0}: no active Fleet Truck Driver Assignment for project {1}.").format(
# # 								wb_name, project_of[dst]
# # 							)
# # 						)

# # 		res.analysed = True
# # 		res.route_changed = bool(res.route_mismatches)
# # 		if res.route_changed and not cfg.diff_routes:
# # 			shown = "; ".join(f"{m.waybill}: {m.text}" for m in res.route_mismatches[:10])
# # 			more = len(res.route_mismatches) - 10
# # 			err(
# # 				_("Routes not on the receiver booking: {0}{1}. Enable 'Allow Transfer Between Different Routes' in Fleeto Settings to proceed.").format(
# # 					shown, f" (+{more} more)" if more > 0 else ""
# # 				)
# # 			)
# # 		unmapped = [m for m in res.route_mismatches if not m.mapped]
# # 		if res.route_changed and cfg.diff_routes and unmapped:
# # 			res.warnings.append(
# # 				_("{0} waybill route(s) are not on the receiver booking and have no route selected. They keep their current route. Use Select Routes to pick one.").format(
# # 					len(unmapped)
# # 				)
# # 			)

# # 		# 6. route change and re-pricing (revenue and lolo only), computed here so problems show before submit
# # 		for wb in res.waybills.values():
# # 			dst_project = project_of[wb.to_booking]
# # 			reprice = bool(dst_project) and (res.route_changed or project_of[wb.from_booking] != dst_project)
# # 			for rr in wb.routes:
# # 				new_route = wb.new_routes.get(rr.name)
# # 				route_master = new_route["route_master"] if new_route else rr.route_master
# # 				item = {"name": rr.name, "route": new_route}
# # 				if reprice and route_master:
# # 					try:
# # 						amt = get_project_route_billing_amounts(dst_project, route_master)
# # 					except Exception as e:
# # 						err(_("Waybill {0}: cannot price route {1} on project {2}: {3}").format(wb.name, route_master, dst_project, e))
# # 						continue
# # 					item["revenue"] = flt(amt.get("revenue"))
# # 					item["lolo"] = flt(amt.get("lolo"))
# # 					res.repriced += 1
# # 				elif not new_route:
# # 					continue
# # 				wb.pricing.append(item)

# # 		delivered = [w.name for w in res.waybills.values() if w.status == "Delivered"]
# # 		if delivered:
# # 			res.warnings.append(
# # 				_("{0} delivered waybill(s) will count toward the receiver's completed routes: {1}").format(len(delivered), ", ".join(delivered[:5]))
# # 			)
# # 		return res

# # 	def _apply_analysis_to_doc(self, res):
# # 		for k in ("from_booked", "from_present", "to_booked", "to_present", "to_free_slots"):
# # 			if k in res.counts:
# # 				self.set(k, res.counts[k])
# # 		self.route_changed = 1 if res.route_changed else 0

# # 		both = bool(self.from_booking and self.to_booking)
# # 		full_empty_of = {}  # source booking -> F/E value, looked up once per booking
# # 		last_of = {}  # source booking -> last activity per container, looked up once per booking
# # 		for r in self.containers or []:
# # 			info = res.row_info.get(r.idx)
# # 			if info:
# # 				r.container_type = info.container_type
# # 				r.waybill_count = len(info.waybills)
# # 				r.waybills = ", ".join(info.waybills)
# # 				r.has_invoiced_waybill = info.invoiced
# # 			if both and r.container_number:
# # 				src = self._src_dst(r)[0]
# # 				# F/E from the booking the container is leaving; a value set by hand is kept
# # 				if src not in full_empty_of:
# # 					full_empty_of[src] = _booking_full_empty(src)
# # 				if not r.full_empty:
# # 					r.full_empty = full_empty_of[src]
# # 				# last activity of the container on its source booking
# # 				if src not in last_of:
# # 					last_of[src] = _last_activities(src)
# # 				la = last_of[src].get(_norm(r.container_number))
# # 				if la:
# # 					r.last_activity = la.activity
# # 					r.activity_date = la.activity_date

# # 		# route selection: drop rows that no longer match a mismatching waybill route, refresh the texts
# # 		if res.analysed and (self.get("route_mapping") or []):
# # 			by_row = {m.row: m for m in res.route_mismatches}
# # 			keep = [m for m in self.route_mapping if m.waybill_route in by_row]
# # 			if len(keep) != len(self.route_mapping):
# # 				frappe.msgprint(
# # 					_("Route selections for waybills no longer in this transfer were removed."),
# # 					indicator="orange",
# # 					alert=True,
# # 				)
# # 				self.set("route_mapping", keep)
# # 			for m in self.route_mapping:
# # 				mm = by_row[m.waybill_route]
# # 				m.waybill = mm.waybill
# # 				m.from_route = mm.text
# # 				if mm.mapped:
# # 					m.to_route = mm.to_text

# # 	# ----- writes (on_submit) ---------------------------------------------
# # 	def _move_slots(self, snapshot):
# # 		f = _container_no_field()
# # 		rows = self.containers
# # 		priors = {}
# # 		qty_added = Counter()  # rows added to a booking
# # 		out_n = Counter()  # containers leaving a booking
# # 		in_n = Counter()  # containers arriving at a booking

# # 		def remember(slot):
# # 			if slot.name not in priors:
# # 				priors[slot.name] = {
# # 					"name": slot.name,
# # 					"container_number": slot.container_number,
# # 					"container_seal": slot.container_seal,
# # 					"container_weight": slot.container_weight,
# # 				}

# # 		carried = {}
# # 		# 1. clear all outgoing slots first so swaps can reuse them
# # 		for r in rows:
# # 			src, _dst = self._src_dst(r)
# # 			slot = next(s for s in _booking_slots(src) if _norm(s.container_number) == _norm(r.container_number))
# # 			remember(slot)
# # 			carried[r.idx] = slot
# # 			out_n[src] += 1
# # 			frappe.db.set_value(
# # 				BOOKING_CONTAINER_DT, slot.name, {f: None, "container_seal": None}, update_modified=False
# # 			)
# # 		# 2. fill a blank slot of the same type on the destination; if none, add a new row.
# # 		#    Number, seal and weight travel with the container.
# # 		used = set()
# # 		for r in rows:
# # 			_src, dst = self._src_dst(r)
# # 			src_slot = carried[r.idx]
# # 			in_n[dst] += 1
# # 			ctype = _ctype(src_slot.container_type)
# # 			blank = next(
# # 				(
# # 					s
# # 					for s in _booking_slots(dst)
# # 					if not s.container_number and s.name not in used and _ctype(s.container_type) == ctype
# # 				),
# # 				None,
# # 			)
# # 			if blank:
# # 				used.add(blank.name)
# # 				remember(blank)
# # 				values = {f: src_slot.container_number, "container_seal": src_slot.container_seal}
# # 				if flt(src_slot.container_weight):
# # 					values["container_weight"] = src_slot.container_weight
# # 				frappe.db.set_value(BOOKING_CONTAINER_DT, blank.name, values, update_modified=False)
# # 				snapshot["slots_filled"].append({"name": blank.name, "container_number": src_slot.container_number})
# # 			else:
# # 				new_row = frappe.get_doc(
# # 					{
# # 						"doctype": BOOKING_CONTAINER_DT,
# # 						"parent": dst,
# # 						"parenttype": BOOKING_DT,
# # 						"parentfield": BOOKING_CONTAINER_FIELD,
# # 						"idx": _next_slot_idx(dst),
# # 						f: src_slot.container_number,
# # 						"container_type": src_slot.container_type,
# # 						"container_seal": src_slot.container_seal,
# # 						"container_weight": src_slot.container_weight,
# # 					}
# # 				)
# # 				new_row.insert(ignore_permissions=True, ignore_mandatory=True)
# # 				used.add(new_row.name)
# # 				qty_added[dst] += 1
# # 				snapshot["slots_created"].append(new_row.name)
# # 				snapshot["slots_filled"].append({"name": new_row.name, "container_number": src_slot.container_number})

# # 		# 3. custom_container_qty: sender goes down by what left, receiver goes up by rows added.
# # 		#    The change that was really applied is stored so cancel can give it back exactly.
# # 		applied = {}
# # 		for booking, delta in _qty_deltas(out_n, in_n, qty_added).items():
# # 			change = _bump_container_qty(booking, delta)
# # 			if change:
# # 				applied[booking] = change
# # 		snapshot["qty_added"] = dict(qty_added)
# # 		snapshot["qty_delta"] = applied
# # 		snapshot["slots_prior"] = list(priors.values())

# # 	def _repoint_waybills(self, plan, snapshot):
# # 		header_cache = {}
# # 		for wb in plan.waybills.values():
# # 			if wb.to_booking not in header_cache:
# # 				header_cache[wb.to_booking] = _header_updates(wb.to_booking)
# # 			new = dict(header_cache[wb.to_booking])
# # 			new["booking_number"] = wb.to_booking

# # 			old_fields = ["booking_number", "invoicing_status", *[k for k in new if k != "booking_number"]]
# # 			old = frappe.db.get_value(WAYBILL_DT, wb.name, list(dict.fromkeys(old_fields)), as_dict=True)

# # 			has_damage = any(_norm(r.activity).startswith("DAMAGE") for r in wb.routes)
# # 			status = _invoicing_status_after_move(
# # 				old.invoicing_status, has_damage, _booking_project(wb.from_booking), new.get("project")
# # 			)
# # 			if status != old.invoicing_status:
# # 				new["invoicing_status"] = status

# # 			frappe.db.set_value(WAYBILL_DT, wb.name, new, update_modified=False)
# # 			snapshot["waybills"].append({"name": wb.name, "to_booking": wb.to_booking, "old": dict(old)})

# # 			# Route rows: selected route (route, activity, loading, off-loading) and re-priced revenue / lolo.
# # 			# Trip money / diesel rates stay, so expenses are not re-created.
# # 			by_name = {r.name: r for r in wb.routes}
# # 			for p in wb.pricing:
# # 				old_row = by_name[p["name"]]
# # 				snap = {"name": p["name"], "revenue": old_row.revenue, "lolo": old_row.lolo}
# # 				values = {}
# # 				if "revenue" in p:
# # 					values["revenue"] = p["revenue"]
# # 					values["lolo"] = p["lolo"]
# # 				if p.get("route"):
# # 					snap["route"] = {k: old_row.get(k) for k in ROUTE_FIELDS}
# # 					values.update(p["route"])
# # 				snapshot["routes"].append(snap)
# # 				if values:
# # 					frappe.db.set_value(WAYBILL_ROUTE_DT, p["name"], values, update_modified=False)

# # 			frappe.get_doc(WAYBILL_DT, wb.name).add_comment(
# # 				"Info", _("Moved from {0} to {1} by {2}").format(wb.from_booking, wb.to_booking, self.name)
# # 			)

# # 	# ----- misc -------------------------------------------------------------
# # 	def _snapshot(self):
# # 		return json.loads(self.transfer_snapshot or "{}")

# # 	@frappe.whitelist()
# # 	def get_route_mapping_data(self):
# # 		"""Data for the 'Select Routes' dialog: mismatching waybill routes and the receiver routes to pick from."""
# # 		self._autopair()
# # 		res = self._analyse()
# # 		cfg = _settings()
# # 		current = {m.waybill_route: m.to_route_row for m in (self.get("route_mapping") or []) if m.to_route_row}
# # 		destinations = sorted({m.dst for m in res.route_mismatches})
# # 		return {
# # 			"enabled": cint(cfg.diff_routes),
# # 			"items": [
# # 				{"waybill": m.waybill, "row": m.row, "text": m.text, "dst": m.dst, "selected": current.get(m.row)}
# # 				for m in res.route_mismatches
# # 			],
# # 			"routes": {
# # 				b: [{"name": r.name, "label": _route_label(r)} for r in _booking_routes(b)] for b in destinations
# # 			},
# # 		}

# # 	@frappe.whitelist()
# # 	def get_impact(self):
# # 		"""HTML for the 'Impact before submit' panel. Writes nothing."""
# # 		self._autopair()
# # 		res = self._analyse()
# # 		h = []
# # 		if res.errors:
# # 			h.append("<div class='text-danger'><b>" + _("Blocked") + "</b><ul>")
# # 			h += [f"<li>{escape_html(e)}</li>" for e in res.errors]
# # 			h.append("</ul></div>")
# # 		if res.warnings:
# # 			h.append("<div class='text-warning'><b>" + _("Warnings") + "</b><ul>")
# # 			h += [f"<li>{escape_html(w)}</li>" for w in res.warnings]
# # 			h.append("</ul></div>")
# # 		if res.route_changed:
# # 			h.append("<p><span class='indicator-pill orange'>" + _("Route changed") + "</span></p>")
# # 		if self.from_booking and self.to_booking:
# # 			h.append(
# # 				"<p>"
# # 				+ _("Sender") + ": " + _link(BOOKING_DT, self.from_booking)
# # 				+ " &rarr; "
# # 				+ _("Receiver") + ": " + _link(BOOKING_DT, self.to_booking)
# # 				+ "</p>"
# # 			)
# # 		h.append(
# # 			"<p>"
# # 			+ _("Waybills re-pointed: {0}. Route rows re-priced (revenue and lolo): {1}. Trip money and diesel stay on the waybills. Booking status and route flags are re-run.").format(
# # 				len(res.waybills), res.repriced
# # 			)
# # 			+ "</p>"
# # 		)
# # 		if res.waybills:
# # 			h.append(
# # 				"<table class='table table-bordered table-sm'><tr><th>" + _("Waybill") + "</th><th>" + _("From")
# # 				+ "</th><th>" + _("To") + "</th><th>" + _("Status") + "</th><th>" + _("Containers")
# # 				+ "</th><th>" + _("Route") + "</th></tr>"
# # 			)
# # 			for w in res.waybills.values():
# # 				changes = []
# # 				for m in res.route_mismatches:
# # 					if m.waybill != w.name:
# # 						continue
# # 					if m.mapped:
# # 						changes.append(f"{escape_html(m.text)} &rarr; {escape_html(m.to_text)}")
# # 					else:
# # 						changes.append(f"{escape_html(m.text)} (" + _("unchanged") + ")")
# # 				h.append(
# # 					f"<tr><td>{_link(WAYBILL_DT, w.name)}</td>"
# # 					f"<td>{_link(BOOKING_DT, w.from_booking)}</td>"
# # 					f"<td>{_link(BOOKING_DT, w.to_booking)}</td>"
# # 					f"<td>{escape_html(w.status or '')}</td><td>{escape_html(', '.join(w.containers))}</td>"
# # 					f"<td>{'<br>'.join(changes)}</td></tr>"
# # 				)
# # 			h.append("</table>")
# # 		if res.counts:
# # 			h.append(
# # 				"<p>"
# # 				+ _("Receiver: {0} of {1} present, {2} free, {3} new row(s) will be added").format(
# # 					res.counts.get("to_present", 0),
# # 					res.counts.get("to_booked", 0),
# # 					res.counts.get("to_free_slots", 0),
# # 					res.counts.get("to_new_rows", 0),
# # 				)
# # 				+ "</p>"
# # 			)
# # 		for b, d in (res.qty_delta or {}).items():
# # 			h.append("<p>" + _("Container qty of {0}: {1}").format(_link(BOOKING_DT, b), f"{d:+d}") + "</p>")
# # 		return "".join(h)

# # 	# ----- details after submit ---------------------------------------------
# # 	def _booking_card(self, label, booking, snap):
# # 		"""One booking card for the 'Transfer details' panel (current state of the booking)."""
# # 		bk = frappe.db.get_value(BOOKING_DT, booking, ["customer", "custom_shipping_line"], as_dict=True) or frappe._dict()
# # 		project = _booking_project(booking)
# # 		slots = _booking_slots(booking)
# # 		present = sum(1 for s in slots if s.container_number)
# # 		moved_out = [r.container_number for r in (self.containers or []) if self._src_dst(r)[0] == booking]
# # 		moved_in = [r.container_number for r in (self.containers or []) if self._src_dst(r)[1] == booking]

# # 		lines = [
# # 			(_("Customer"), escape_html(bk.customer or "-")),
# # 			(_("Project"), _link("Project", project) if project else "-"),
# # 			(_("Shipping Line"), escape_html(bk.custom_shipping_line or "-")),
# # 		]
# # 		op = _booking_operation_type(booking)
# # 		if op:
# # 			lines.append((_("Operation Type"), escape_html(op)))
# # 		lines.append((_("Containers"), _("{0} of {1} booked").format(present, len(slots))))
# # 		if frappe.get_meta(BOOKING_DT).has_field(BOOKING_QTY_FIELD):
# # 			lines.append((_("Container Qty"), str(cint(frappe.db.get_value(BOOKING_DT, booking, BOOKING_QTY_FIELD)))))
# # 		qty_change = cint((snap.get("qty_delta") or {}).get(booking))
# # 		if qty_change:
# # 			lines.append((_("Container qty change"), f"{qty_change:+d}"))
# # 		added = cint((snap.get("qty_added") or {}).get(booking))
# # 		if added:
# # 			lines.append((_("Rows added by this transfer"), str(added)))
# # 		lines.append((_("Containers out"), escape_html(", ".join(moved_out)) or "-"))
# # 		lines.append((_("Containers in"), escape_html(", ".join(moved_in)) or "-"))

# # 		body = "".join(
# # 			f"<div style='display:flex;gap:8px;padding:2px 0'><span class='text-muted' style='min-width:150px'>{k}</span><span>{v}</span></div>"
# # 			for k, v in lines
# # 		)
# # 		return (
# # 			"<div style='flex:1;min-width:280px;border:1px solid var(--border-color);border-radius:8px;padding:12px 14px'>"
# # 			f"<div style='margin-bottom:6px'><b>{label}</b>: {_link(BOOKING_DT, booking)}</div>{body}</div>"
# # 		)

# # 	@frappe.whitelist()
# # 	def get_submitted_details(self):
# # 		"""HTML for the 'Transfer details' panel on a submitted or cancelled transfer. Writes nothing."""
# # 		snap = self._snapshot()
# # 		h = []
# # 		if self.docstatus == 2:
# # 			h.append(
# # 				"<p class='text-muted'>" + _("This transfer is cancelled. The changes below were reversed.") + "</p>"
# # 			)

# # 		# 1. bookings
# # 		h.append("<div style='display:flex;gap:12px;flex-wrap:wrap;margin-bottom:14px'>")
# # 		h.append(self._booking_card(_("Sender"), self.from_booking, snap))
# # 		h.append(self._booking_card(_("Receiver"), self.to_booking, snap))
# # 		h.append("</div>")

# # 		# 2. containers
# # 		h.append("<p><b>" + _("Containers") + "</b></p>")
# # 		h.append(
# # 			"<div style='overflow-x:auto'><table class='table table-bordered table-sm'><tr><th>#</th><th>" + _("Direction")
# # 			+ "</th><th>" + _("Container") + "</th><th>" + _("Type") + "</th><th>" + _("F/E")
# # 			+ "</th><th>" + _("Waybills") + "</th></tr>"
# # 		)
# # 		for r in self.containers or []:
# # 			wbs = ", ".join(_link(WAYBILL_DT, w.strip()) for w in (r.waybills or "").split(",") if w.strip())
# # 			h.append(
# # 				f"<tr><td>{r.idx}</td><td>{escape_html(r.direction or '')}</td><td>{escape_html(r.container_number or '')}</td>"
# # 				f"<td>{escape_html(r.container_type or '')}</td><td>{escape_html(r.full_empty or '')}</td><td>{wbs or '-'}</td></tr>"
# # 			)
# # 		h.append("</table></div>")

# # 		# 3. waybills (from the snapshot written on submit)
# # 		route_rows = defaultdict(list)
# # 		for r in snap.get("routes", []):
# # 			cur = frappe.db.get_value(
# # 				WAYBILL_ROUTE_DT,
# # 				r["name"],
# # 				["parent", "revenue", "lolo", "route_master", "route_name", "activity", "loading", "off_loading"],
# # 				as_dict=True,
# # 			)
# # 			if cur:
# # 				route_rows[cur.parent].append((r, cur))

# # 		h.append("<p><b>" + _("Waybills") + "</b></p>")
# # 		waybills = snap.get("waybills", [])
# # 		if not waybills:
# # 			h.append("<p class='text-muted'>" + _("No waybills were affected by this transfer.") + "</p>")
# # 		else:
# # 			h.append(
# # 				"<div style='overflow-x:auto'><table class='table table-bordered table-sm'><tr><th>" + _("Waybill")
# # 				+ "</th><th>" + _("Status") + "</th><th>" + _("From Booking") + "</th><th>" + _("To Booking")
# # 				+ "</th><th>" + _("Containers") + "</th><th>" + _("Route") + "</th><th>" + _("Revenue")
# # 				+ "</th><th>" + _("Lolo") + "</th></tr>"
# # 			)
# # 			for w in waybills:
# # 				status = frappe.db.get_value(WAYBILL_DT, w["name"], "status") or ""
# # 				old_booking = (w.get("old") or {}).get("booking_number")
# # 				changes, old_rev, new_rev, old_lolo, new_lolo = [], 0, 0, 0, 0
# # 				for snap_row, cur in route_rows.get(w["name"], []):
# # 					old_rev += flt(snap_row.get("revenue"))
# # 					new_rev += flt(cur.revenue)
# # 					old_lolo += flt(snap_row.get("lolo"))
# # 					new_lolo += flt(cur.lolo)
# # 					if snap_row.get("route"):
# # 						changes.append(
# # 							f"{escape_html(_route_dict_label(snap_row['route']))} &rarr; {escape_html(_route_dict_label(cur))}"
# # 						)
# # 				has_rows = bool(route_rows.get(w["name"]))
# # 				rev = f"{_money(old_rev)} &rarr; {_money(new_rev)}" if has_rows else "-"
# # 				lolo = f"{_money(old_lolo)} &rarr; {_money(new_lolo)}" if has_rows else "-"
# # 				h.append(
# # 					f"<tr><td>{_link(WAYBILL_DT, w['name'])}</td><td>{escape_html(status)}</td>"
# # 					f"<td>{_link(BOOKING_DT, old_booking)}</td><td>{_link(BOOKING_DT, w['to_booking'])}</td>"
# # 					f"<td>{escape_html(', '.join(_waybill_containers(w['name'])))}</td>"
# # 					f"<td>{'<br>'.join(changes) or '-'}</td><td>{rev}</td><td>{lolo}</td></tr>"
# # 				)
# # 			h.append("</table></div>")
# # 		return "".join(h)


# # # ---------------------------------------------------------------------------
# # # Whitelisted helpers for the form script
# # # ---------------------------------------------------------------------------
# # @frappe.whitelist()
# # def get_transfer_options():
# # 	cfg = _settings()
# # 	return {"move": cfg.move, "swap": cfg.swap, "diff_routes": cfg.diff_routes}


# # @frappe.whitelist()
# # def get_booking_summary(booking):
# # 	frappe.has_permission(BOOKING_DT, "read", booking, throw=True)
# # 	slots = _booking_slots(booking)
# # 	last = _last_activities(booking)
# # 	bk = frappe.db.get_value(BOOKING_DT, booking, ["customer", "custom_shipping_line"], as_dict=True) or {}

# # 	containers = []
# # 	for s in slots:
# # 		if not s.container_number:
# # 			continue
# # 		la = last.get(_norm(s.container_number))
# # 		containers.append(
# # 			{
# # 				"container_number": s.container_number,
# # 				"container_type": s.container_type,
# # 				"last_activity": la.activity if la else None,
# # 				"activity_date": str(la.activity_date) if la and la.activity_date else None,
# # 			}
# # 		)
# # 	return {
# # 		"booked": len(slots),
# # 		"present": len(containers),
# # 		"free": sum(1 for s in slots if not s.container_number),
# # 		"full_empty": _booking_full_empty(booking),
# # 		"customer": bk.get("customer"),
# # 		"project": _booking_project(booking),
# # 		"shipping_line": bk.get("custom_shipping_line"),
# # 		"containers": containers,
# # 	}


# # # ---------------------------------------------------------------------------
# # # API for the 'container-transfer' page
# # # ---------------------------------------------------------------------------
# # def _transfer_values(data):
# # 	"""Page payload -> field values of a Fleeto Container Transfer."""
# # 	data = frappe.parse_json(data) or {}
# # 	return {
# # 		"doctype": DOCTYPE,
# # 		"transfer_type": data.get("transfer_type") or "Move",
# # 		"posting_date": data.get("posting_date"),
# # 		"reason": data.get("reason"),
# # 		"from_booking": data.get("from_booking"),
# # 		"to_booking": data.get("to_booking"),
# # 		"containers": [
# # 			{"direction": c.get("direction"), "container_number": c.get("container_number")}
# # 			for c in (data.get("containers") or [])
# # 		],
# # 		"route_mapping": [
# # 			{"waybill_route": m.get("waybill_route"), "to_route_row": m.get("to_route_row")}
# # 			for m in (data.get("route_mapping") or [])
# # 		],
# # 	}


# # def _impact_data(res):
# # 	"""Structured impact for the page panel (same analysis as the form's Impact panel)."""
# # 	return {
# # 		"errors": [str(e) for e in res.errors],
# # 		"warnings": [str(w) for w in res.warnings],
# # 		"route_changed": bool(res.route_changed),
# # 		"mapped": sum(1 for m in res.route_mismatches if m.mapped),
# # 		"unmapped": sum(1 for m in res.route_mismatches if not m.mapped),
# # 		"mismatches": [
# # 			{"row": m.row, "waybill": m.waybill, "text": m.text, "mapped": bool(m.mapped)}
# # 			for m in res.route_mismatches
# # 		],
# # 		"repriced": res.repriced,
# # 		"waybills": [
# # 			{
# # 				"name": w.name,
# # 				"from_booking": w.from_booking,
# # 				"to_booking": w.to_booking,
# # 				"status": w.status,
# # 				"containers": w.containers,
# # 			}
# # 			for w in res.waybills.values()
# # 		],
# # 		"counts": dict(res.counts),
# # 		"new_rows": {b: n for b, n in res.new_rows.items() if n},
# # 		"qty_delta": dict(res.qty_delta or {}),
# # 	}


# # @frappe.whitelist()
# # def get_page_impact(data):
# # 	"""Impact of an unsaved transfer. Writes nothing."""
# # 	frappe.has_permission(DOCTYPE, "create", throw=True)
# # 	doc = frappe.get_doc(_transfer_values(data))
# # 	doc._autopair()
# # 	return _impact_data(doc._analyse())


# # @frappe.whitelist()
# # def get_page_route_data(data):
# # 	"""Data for the Select Routes dialog of the page."""
# # 	frappe.has_permission(DOCTYPE, "create", throw=True)
# # 	doc = frappe.get_doc(_transfer_values(data))
# # 	return doc.get_route_mapping_data()


# # @frappe.whitelist()
# # def save_transfer(data, name=None, submit=0):
# # 	"""Create a draft (or update the draft `name`) and optionally submit it."""
# # 	values = _transfer_values(data)
# # 	if name:
# # 		doc = frappe.get_doc(DOCTYPE, name)
# # 		if doc.docstatus != 0:
# # 			frappe.throw(_("{0} is already submitted or cancelled.").format(name))
# # 		doc.check_permission("write")
# # 		doc.update({k: v for k, v in values.items() if k != "doctype"})
# # 		doc.save()
# # 	else:
# # 		doc = frappe.get_doc(values)
# # 		doc.insert()
# # 	if cint(submit):
# # 		doc.submit()
# # 	return {"name": doc.name, "docstatus": doc.docstatus}

# """Fleeto Container Transfer controller.

# Move (one-way) and Swap (two-way) of containers between two Project Bookings (Sales Order).

# Design
#   * `_analyse()` is the single source of truth: it reads, validates and builds the plan, writes nothing.
#     validate, on_submit, the Impact panel and the Container Transfer page all use it.
#   * Settings are read server-side on every validate, so the API cannot bypass them.
#   * On submit everything goes through frappe.db.set_value (booking and waybills may be submitted, fields are
#     read-only). That also avoids Project Waybill.on_update_after_submit, so trip money / diesel expenses
#     are NOT cancelled or re-created (they hang off the waybill, not the booking).
#   * Incoming containers fill a blank slot of the same type on the receiving booking. If none is available,
#     a new Booking Container row is added to that booking.
#   * Sales Order custom_container_qty changes by the net effect per booking:
#         new rows added to the booking  -  max(containers out - containers in, 0)
#     so a Move lowers the sender by the number moved out, a new row raises the receiver, and a Swap
#     leaves both unchanged. The change that was really applied is stored in the snapshot for cancel.
#   * Container rows get F/E (full_empty) from the source booking's custom_operation_type when blank, and
#     last_activity / activity_date from the latest waybill route activity of the container on its booking.
#   * When 'Allow Transfer Between Different Routes' is on, waybill routes that are not on the receiver
#     booking can be mapped (route_mapping table) to a route row of the receiver Sales Order. A mapped
#     waybill route row takes the selected route, activity, loading and off-loading and is re-priced.
#     Unmapped rows keep their current route.
#   * on_submit stores a snapshot; cancel reverses from it (restores slots, deletes created rows,
#     reverses custom_container_qty, restores old route values). The snapshot also feeds the
#     'Transfer details' panel shown after submit.
#   * No accounts approval step: route changes are informational only.
#   * Page API (whitelisted functions at the bottom) serves the 'container-transfer' page:
#     get_page_impact, get_page_route_data, save_transfer. get_booking_summary also returns the booking
#     header details and the booking routes shown on the page.
# """

# import json
# from collections import Counter, defaultdict
# from urllib.parse import quote

# import frappe
# from frappe import _
# from frappe.model.document import Document
# from frappe.utils import cint, escape_html, flt

# from fleeto.api.project_booking import SO_TO_WAYBILL_FIELD_MAP
# from fleeto.api.project_route import get_project_route_billing_amounts
# from fleeto.api.truck_driver_assign import get_way_bill_scope_from_project

# DOCTYPE = "Fleeto Container Transfer"
# BOOKING_DT = "Sales Order"
# BOOKING_CONTAINER_DT = "Booking Container"
# BOOKING_CONTAINER_FIELD = "custom_containers"
# BOOKING_QTY_FIELD = "custom_container_qty"
# BOOKING_OPERATION_FIELD = "custom_operation_type"
# BOOKING_ROUTE_DT = "Booking Route Details"
# BOOKING_ROUTE_FIELD = "custom_route_details"
# WAYBILL_DT = "Project Waybill"
# WAYBILL_CONTAINER_DT = "Waybill Container"
# WAYBILL_ROUTE_DT = "Route Details"

# # Booking header fields shown on the Container Transfer page (fields missing on the Sales Order are skipped)
# BOOKING_DETAIL_FIELDS = (
# 	"custom_booking_project",
# 	"custom_project_name",
# 	"customer",
# 	"custom_operation_type",
# 	"custom_order_number_or_cro_number",
# 	"custom_cro_number",
# 	"custom_to_type",
# 	"custom_shipping_line",
# 	"custom_vessel",
# 	"custom_voy",
# 	"custom_pol",
# 	"custom_plant",
# 	"custom_vessel_departure_date",
# )

# # Route Details fields that change when a waybill route is mapped to a receiver booking route
# ROUTE_FIELDS = ("route_master", "route_name", "activity", "loading", "off_loading")

# S2R = "Sender to Receiver"
# R2S = "Receiver to Sender"


# # ---------------------------------------------------------------------------
# # Helpers
# # ---------------------------------------------------------------------------
# def _settings():
# 	s = frappe.get_cached_doc("Fleeto Settings")
# 	return frappe._dict(
# 		move=cint(s.get("enable_container_move")),
# 		swap=cint(s.get("enable_container_swap")),
# 		diff_routes=cint(s.get("allow_transfer_different_routes")),
# 	)


# def _norm(v):
# 	return str(v or "").strip().upper()


# def _ctype(v):
# 	return (v or "20DC").strip()


# def _link(doctype, name):
# 	"""Clickable link to a document form (opens in a new tab). Safe for HTML output."""
# 	if not name:
# 		return ""
# 	slug = doctype.lower().replace(" ", "-")
# 	return f"<a href='/app/{slug}/{quote(str(name))}' target='_blank'>{escape_html(name)}</a>"


# def _money(v):
# 	return f"{flt(v):,.2f}"


# def _to_full_empty(value):
# 	"""Map a Sales Order operation type to the F/E select options ('Full' / 'Empty')."""
# 	v = str(value or "").strip().lower()
# 	if not v:
# 		return ""
# 	if "empty" in v:
# 		return "Empty"
# 	if "full" in v:
# 		return "Full"
# 	return ""


# def _booking_operation_type(booking):
# 	if not booking or not frappe.get_meta(BOOKING_DT).has_field(BOOKING_OPERATION_FIELD):
# 		return ""
# 	return frappe.db.get_value(BOOKING_DT, booking, BOOKING_OPERATION_FIELD) or ""


# def _booking_full_empty(booking):
# 	"""F/E value for containers leaving this booking, from Sales Order.custom_operation_type."""
# 	return _to_full_empty(_booking_operation_type(booking))


# def _booking_project(booking):
# 	return frappe.db.get_value(BOOKING_DT, booking, "custom_booking_project") or frappe.db.get_value(
# 		BOOKING_DT, booking, "project"
# 	)


# def _container_no_field():
# 	return "container_number" if frappe.get_meta(BOOKING_CONTAINER_DT).has_field("container_number") else "container_no"


# def _booking_slots(booking):
# 	f = _container_no_field()
# 	return frappe.get_all(
# 		BOOKING_CONTAINER_DT,
# 		filters={"parent": booking, "parenttype": BOOKING_DT, "parentfield": BOOKING_CONTAINER_FIELD},
# 		fields=["name", f"{f} as container_number", "container_type", "container_seal", "container_weight"],
# 		order_by="idx asc",
# 	)


# def _next_slot_idx(booking):
# 	row = frappe.db.sql(
# 		f"""
# 		select max(idx) from `tab{BOOKING_CONTAINER_DT}`
# 		where parent = %s and parenttype = %s and parentfield = %s
# 		""",
# 		(booking, BOOKING_DT, BOOKING_CONTAINER_FIELD),
# 	)
# 	return cint(row[0][0] if row and row[0] else 0) + 1


# def _bump_container_qty(booking, delta):
# 	"""Add delta (can be negative) to Sales Order.custom_container_qty. Never goes below 0.
# 	Returns the change that was really applied (0 when the field is missing)."""
# 	if not delta or not frappe.get_meta(BOOKING_DT).has_field(BOOKING_QTY_FIELD):
# 		return 0
# 	current = cint(frappe.db.get_value(BOOKING_DT, booking, BOOKING_QTY_FIELD))
# 	new = max(current + delta, 0)
# 	frappe.db.set_value(BOOKING_DT, booking, BOOKING_QTY_FIELD, new, update_modified=False)
# 	return new - current


# def _qty_deltas(outgoing, incoming, new_rows):
# 	"""custom_container_qty change per booking.

# 	outgoing / incoming / new_rows: {booking: count}.
# 	change = new rows added  -  max(containers out - containers in, 0)
# 	  Move: sender  -N          receiver  +new rows (0 when blank slots are used)
# 	  Swap: both 0 (out equals in, no new rows)
# 	"""
# 	deltas = {}
# 	for b in set(outgoing) | set(incoming) | set(new_rows):
# 		d = cint(new_rows.get(b)) - max(cint(outgoing.get(b)) - cint(incoming.get(b)), 0)
# 		if d:
# 			deltas[b] = d
# 	return deltas


# def _last_activities(booking):
# 	"""{container (normalised): row(activity, activity_date)} - the latest waybill route activity of each
# 	container on this booking. 'Latest' = newest active waybill, then its last route row."""
# 	rows = frappe.db.sql(
# 		f"""
# 		select wc.container_number, rd.activity, date(w.creation) as activity_date
# 		from `tab{WAYBILL_DT}` w
# 		inner join `tab{WAYBILL_CONTAINER_DT}` wc on wc.parent = w.name and wc.parenttype = %(dt)s
# 		inner join `tab{WAYBILL_ROUTE_DT}` rd on rd.parent = w.name and rd.parenttype = %(dt)s
# 		where w.booking_number = %(booking)s and w.docstatus < 2
# 		order by w.creation asc, rd.idx asc
# 		""",
# 		{"dt": WAYBILL_DT, "booking": booking},
# 		as_dict=True,
# 	)
# 	out = {}
# 	for r in rows:
# 		out[_norm(r.container_number)] = r  # ascending order, so the last row wins
# 	return out


# # ----- booking routes (Sales Order custom_route_details) ---------------------
# def _link_route_name(project_route):
# 	"""route_name of the document that Booking Route Details.project_route links to, if it has one."""
# 	if not project_route:
# 		return None
# 	df = frappe.get_meta(BOOKING_ROUTE_DT).get_field("project_route")
# 	dt = df.options if df else None
# 	if dt and frappe.db.exists("DocType", dt) and frappe.get_meta(dt).has_field("route_name"):
# 		return frappe.db.get_value(dt, project_route, "route_name")
# 	return None


# def _booking_route_fields():
# 	fields = ["name", "idx", "parent", "project_route", "activity", "loading", "off_loading"]
# 	if frappe.get_meta(BOOKING_ROUTE_DT).has_field("route_name"):
# 		fields.append("route_name")
# 	return fields


# def _booking_routes(booking):
# 	rows = frappe.get_all(
# 		BOOKING_ROUTE_DT,
# 		filters={"parent": booking, "parenttype": BOOKING_DT, "parentfield": BOOKING_ROUTE_FIELD},
# 		fields=_booking_route_fields(),
# 		order_by="idx asc",
# 	)
# 	for r in rows:
# 		if not r.get("route_name"):
# 			r["route_name"] = _link_route_name(r.project_route) or r.project_route
# 	return rows


# def _booking_details(booking):
# 	"""Label / value list of the booking header fields shown on the Container Transfer page."""
# 	meta = frappe.get_meta(BOOKING_DT)
# 	fields = [f for f in BOOKING_DETAIL_FIELDS if meta.has_field(f)]
# 	if not fields:
# 		return []
# 	vals = frappe.db.get_value(BOOKING_DT, booking, fields, as_dict=True) or {}
# 	out = []
# 	for f in fields:
# 		df = meta.get_field(f)
# 		out.append(
# 			{
# 				"fieldname": f,
# 				"label": _(df.label or f),
# 				"fieldtype": df.fieldtype,
# 				"value": vals.get(f),
# 			}
# 		)
# 	return out


# def _booking_route_row(row_name):
# 	"""One Booking Route Details row by name, or None."""
# 	fields = [f for f in _booking_route_fields() if f != "name"]
# 	row = frappe.db.get_value(BOOKING_ROUTE_DT, row_name, fields, as_dict=True)
# 	if not row:
# 		return None
# 	if not row.get("route_name"):
# 		row["route_name"] = _link_route_name(row.project_route) or row.project_route
# 	return row


# def _route_label(r):
# 	"""Display text for a booking route row."""
# 	return f"{r.get('route_name') or r.get('project_route') or '-'} / {r.get('activity') or '-'} / {r.get('loading') or '-'} to {r.get('off_loading') or '-'}"


# def _wb_route_label(r):
# 	"""Display text for a waybill route row."""
# 	return f"{r.route_name or r.route_master or '-'} / {r.activity or '-'} / {r.loading or '-'} to {r.off_loading or '-'}"


# def _route_dict_label(d):
# 	"""Display text for a dict that holds route_master / route_name / activity / loading / off_loading."""
# 	return f"{d.get('route_name') or d.get('route_master') or '-'} / {d.get('activity') or '-'} / {d.get('loading') or '-'} to {d.get('off_loading') or '-'}"


# def _booking_route_keys(booking):
# 	rows = frappe.get_all(
# 		BOOKING_ROUTE_DT,
# 		filters={"parent": booking, "parenttype": BOOKING_DT, "parentfield": BOOKING_ROUTE_FIELD},
# 		fields=["project_route", "activity", "loading", "off_loading"],
# 	)
# 	return {(_norm(r.project_route), _norm(r.activity), _norm(r.loading), _norm(r.off_loading)) for r in rows}


# def _waybill_route_key(r):
# 	return (_norm(r.route_master), _norm(r.activity), _norm(r.loading), _norm(r.off_loading))


# # ----- waybills --------------------------------------------------------------
# def _waybills_for_container(container, booking):
# 	return frappe.db.sql(
# 		f"""
# 		select distinct w.name
# 		from `tab{WAYBILL_DT}` w
# 		inner join `tab{WAYBILL_CONTAINER_DT}` c on c.parent = w.name and c.parenttype = %(dt)s
# 		where w.booking_number = %(booking)s and c.container_number = %(container)s and w.docstatus < 2
# 		""",
# 		{"dt": WAYBILL_DT, "booking": booking, "container": container},
# 		pluck="name",
# 	)


# def _waybill_containers(waybill):
# 	return [
# 		c
# 		for c in frappe.get_all(
# 			WAYBILL_CONTAINER_DT, filters={"parent": waybill, "parenttype": WAYBILL_DT}, pluck="container_number"
# 		)
# 		if c
# 	]


# def _waybill_routes(waybill):
# 	return frappe.get_all(
# 		WAYBILL_ROUTE_DT,
# 		filters={"parent": waybill, "parenttype": WAYBILL_DT},
# 		fields=["name", "route_master", "route_name", "activity", "loading", "off_loading", "revenue", "lolo"],
# 		order_by="idx asc",
# 	)


# def _processed_pairs(booking):
# 	"""(route key, container) pairs already on active waybills of a booking.
# 	Mirrors Project Waybill._validate_duplicate_route_activities."""
# 	rows = frappe.db.sql(
# 		f"""
# 		select distinct rd.route_master, rd.activity, rd.loading, rd.off_loading, wc.container_number
# 		from `tab{WAYBILL_DT}` w
# 		inner join `tab{WAYBILL_ROUTE_DT}` rd on rd.parent = w.name and rd.parenttype = %(dt)s
# 		inner join `tab{WAYBILL_CONTAINER_DT}` wc on wc.parent = w.name and wc.parenttype = %(dt)s
# 		where w.booking_number = %(booking)s and w.docstatus < 2
# 		""",
# 		{"dt": WAYBILL_DT, "booking": booking},
# 		as_dict=True,
# 	)
# 	return {(_waybill_route_key(r), _norm(r.container_number)) for r in rows}


# def _header_updates(so_name):
# 	"""Receiver booking values pushed to a moved waybill. Same mapping as sync_fields_to_waybills."""
# 	so = frappe.get_doc(BOOKING_DT, so_name)
# 	meta = frappe.get_meta(WAYBILL_DT)
# 	updates = {}
# 	for so_field, wb_field in SO_TO_WAYBILL_FIELD_MAP.items():
# 		if not meta.has_field(wb_field):
# 			continue
# 		value = so.get(so_field)
# 		if wb_field == "operation_type" and value:
# 			value = value.upper()
# 		updates[wb_field] = value

# 	project = so.get("custom_booking_project") or so.get("project")
# 	updates["project"] = project
# 	updates["customer"] = so.get("customer")
# 	if meta.has_field("project_name"):
# 		updates["project_name"] = frappe.db.get_value("Project", project, "project_name") if project else None
# 	return updates


# def _invoicing_status_after_move(old_status, has_damage, from_project, to_project):
# 	"""Keep Project Waybill._sync_invoicing_status_from_project behaviour without running validate."""
# 	if old_status == "Invoiced" or not to_project:
# 		return old_status
# 	if not frappe.get_meta("Project").has_field("custom_is_chargeable"):
# 		return old_status
# 	if not cint(frappe.db.get_value("Project", to_project, "custom_is_chargeable")):
# 		return "Non-chargeable"
# 	if old_status == "Non-chargeable" and not has_damage:
# 		return "Uninvoiced"
# 	return old_status


# def _recalculate_bookings(waybill_to_booking, bookings):
# 	"""Re-run booking status and is_waybill flags using Project Waybill's own methods.

# 	waybill_to_booking: {waybill name: booking it points to NOW}.
# 	For a booking that no moved waybill points to, a moved waybill is loaded as a host with
# 	booking_number overridden and flags.in_delete set, so it is treated as removed from that booking.
# 	NOTE: Project Waybill.update_sales_order_route_details calls frappe.db.commit().
# 	"""
# 	if not waybill_to_booking:
# 		return
# 	hosts = {}
# 	for wb_name, booking in waybill_to_booking.items():
# 		hosts.setdefault(booking, wb_name)
# 	any_name = next(iter(waybill_to_booking))

# 	for booking in bookings:
# 		host_name = hosts.get(booking)
# 		host = frappe.get_doc(WAYBILL_DT, host_name or any_name)
# 		if not host_name:
# 			host.booking_number = booking
# 			host.flags.in_delete = True
# 		host.update_booking_status_by_route_completion()
# 		host.update_sales_order_route_details()


# # ---------------------------------------------------------------------------
# # Controller
# # ---------------------------------------------------------------------------
# class FleetoContainerTransfer(Document):
# 	# ----- lifecycle -------------------------------------------------------
# 	def validate(self):
# 		self._autopair()
# 		res = self._analyse()
# 		self._apply_analysis_to_doc(res)
# 		for w in res.warnings:
# 			frappe.msgprint(w, indicator="orange", alert=True)
# 		if res.errors:
# 			frappe.throw(
# 				"<br>".join(f"&bull; {e}" for e in res.errors),
# 				title=_("Container Transfer cannot be saved"),
# 			)

# 	def on_submit(self):
# 		plan = self._analyse()
# 		if plan.errors:  # defensive: state may have changed since validate
# 			frappe.throw("<br>".join(plan.errors))

# 		snapshot = {
# 			"slots_prior": [],
# 			"slots_filled": [],
# 			"slots_created": [],
# 			"qty_added": {},
# 			"qty_delta": {},
# 			"waybills": [],
# 			"routes": [],
# 		}
# 		self._move_slots(snapshot)
# 		self._repoint_waybills(plan, snapshot)
# 		# store the snapshot BEFORE recalculation (recalculation commits)
# 		self.db_set("transfer_snapshot", json.dumps(snapshot, default=str), update_modified=False)
# 		_recalculate_bookings(
# 			{w.name: w.to_booking for w in plan.waybills.values()}, (self.from_booking, self.to_booking)
# 		)
# 		for b in (self.from_booking, self.to_booking):
# 			frappe.get_doc(BOOKING_DT, b).add_comment("Info", _("Container transfer {0}").format(self.name))

# 	def before_cancel(self):
# 		snap = self._snapshot()
# 		for w in snap.get("waybills", []):
# 			cur = frappe.db.get_value(
# 				WAYBILL_DT, w["name"], ["booking_number", "sales_invoice", "invoicing_status", "docstatus"], as_dict=True
# 			)
# 			if not cur or cur.docstatus == 2:
# 				continue
# 			if cur.sales_invoice or cur.invoicing_status == "Invoiced":
# 				frappe.throw(_("Waybill {0} is now invoiced. Cancel the invoice first.").format(w["name"]))
# 			if cur.booking_number != w["to_booking"]:
# 				frappe.throw(
# 					_("Waybill {0} was moved again to {1}. Reverse that change first.").format(
# 						w["name"], cur.booking_number
# 					)
# 				)
# 		f = _container_no_field()
# 		for s in snap.get("slots_filled", []):
# 			if frappe.db.get_value(BOOKING_CONTAINER_DT, s["name"], f) != s["container_number"]:
# 				frappe.throw(
# 					_("Container slot for {0} changed after the transfer. Cannot reverse automatically.").format(
# 						s["container_number"]
# 					)
# 				)

# 	def on_cancel(self):
# 		snap = self._snapshot()
# 		f = _container_no_field()
# 		for w in snap.get("waybills", []):
# 			frappe.db.set_value(WAYBILL_DT, w["name"], w["old"], update_modified=False)
# 		for r in snap.get("routes", []):
# 			values = {"revenue": r["revenue"], "lolo": r["lolo"]}
# 			values.update(r.get("route") or {})  # old route, activity, loading, off-loading when a route was mapped
# 			frappe.db.set_value(WAYBILL_ROUTE_DT, r["name"], values, update_modified=False)
# 		# restore every pre-existing slot that was touched to its prior values
# 		for s in snap.get("slots_prior", []):
# 			frappe.db.set_value(
# 				BOOKING_CONTAINER_DT,
# 				s["name"],
# 				{f: s["container_number"], "container_seal": s["container_seal"], "container_weight": s["container_weight"]},
# 				update_modified=False,
# 			)
# 		# remove rows that this transfer added to the receiving booking
# 		created = snap.get("slots_created", [])
# 		if created:
# 			frappe.db.delete(BOOKING_CONTAINER_DT, {"name": ["in", created]})
# 		# give custom_container_qty back what this transfer changed. Transfers submitted before
# 		# qty_delta existed only stored the rows they added (qty_added).
# 		deltas = snap.get("qty_delta")
# 		if deltas is None:
# 			deltas = snap.get("qty_added") or {}
# 		for booking, d in deltas.items():
# 			_bump_container_qty(booking, -cint(d))
# 		_recalculate_bookings(
# 			{w["name"]: w["old"]["booking_number"] for w in snap.get("waybills", [])},
# 			(self.from_booking, self.to_booking),
# 		)

# 	# ----- analysis (read-only) -------------------------------------------
# 	def _src_dst(self, row):
# 		if row.direction == S2R:
# 			return self.from_booking, self.to_booking
# 		return self.to_booking, self.from_booking

# 	def _autopair(self):
# 		"""Swap only: pair rows by order when pair_no is blank."""
# 		if self.transfer_type != "Swap":
# 			return
# 		rows = self.containers or []
# 		if all(cint(r.pair_no) for r in rows):
# 			return
# 		for i, r in enumerate([r for r in rows if r.direction == S2R], 1):
# 			r.pair_no = i
# 		for i, r in enumerate([r for r in rows if r.direction == R2S], 1):
# 			r.pair_no = i

# 	def _analyse(self):
# 		cfg = _settings()
# 		res = frappe._dict(
# 			errors=[], warnings=[], waybills={}, route_mismatches=[], row_info={}, counts=frappe._dict(),
# 			route_changed=False, repriced=0, new_rows=Counter(), qty_delta={}, analysed=False,
# 		)
# 		err = res.errors.append

# 		# 1. settings
# 		if not (cfg.move or cfg.swap):
# 			err(_("Container Transfer is disabled in Fleeto Settings."))
# 			return res
# 		if self.transfer_type == "Move" and not cfg.move:
# 			err(_("Container Move is disabled in Fleeto Settings."))
# 		if self.transfer_type == "Swap" and not cfg.swap:
# 			err(_("Container Swap is disabled in Fleeto Settings."))

# 		# 2. bookings
# 		if not (self.from_booking and self.to_booking):
# 			return res
# 		if self.from_booking == self.to_booking:
# 			err(_("From Booking and To Booking must be different."))
# 			return res
# 		for b in (self.from_booking, self.to_booking):
# 			if frappe.db.get_value(BOOKING_DT, b, "docstatus") == 2:
# 				err(_("Booking {0} is cancelled.").format(b))
# 		if res.errors:
# 			return res

# 		from_project = _booking_project(self.from_booking)
# 		to_project = _booking_project(self.to_booking)
# 		project_of = {self.from_booking: from_project, self.to_booking: to_project}

# 		for b in (self.from_booking, self.to_booking):
# 			if project_of[b] and frappe.db.get_value("Project", project_of[b], "custom_cstatus") == "Hold":
# 				err(_("Project {0} of booking {1} is on Hold.").format(project_of[b], b))

# 		sl_from = frappe.db.get_value(BOOKING_DT, self.from_booking, "custom_shipping_line")
# 		sl_to = frappe.db.get_value(BOOKING_DT, self.to_booking, "custom_shipping_line")
# 		if sl_from != sl_to:
# 			res.warnings.append(_("Shipping line differs: {0} vs {1}.").format(sl_from or "-", sl_to or "-"))

# 		# 3. slots and counts
# 		slots = {b: _booking_slots(b) for b in (self.from_booking, self.to_booking)}
# 		for key, b in (("from", self.from_booking), ("to", self.to_booking)):
# 			res.counts[f"{key}_booked"] = len(slots[b])
# 			res.counts[f"{key}_present"] = sum(1 for s in slots[b] if s.container_number)
# 		res.counts.to_free_slots = res.counts.to_booked - res.counts.to_present

# 		# 4. rows
# 		rows = self.containers or []
# 		if not rows:
# 			err(_("Add at least one container."))
# 			return res
# 		s2r = [r for r in rows if r.direction == S2R]
# 		r2s = [r for r in rows if r.direction == R2S]

# 		if self.transfer_type == "Move" and r2s:
# 			err(_("A Move allows only Sender to Receiver rows."))
# 		if self.transfer_type == "Swap":
# 			if not s2r or len(s2r) != len(r2s):
# 				err(_("A Swap needs the same number of containers in each direction."))
# 			elif Counter(cint(r.pair_no) for r in s2r) != Counter(cint(r.pair_no) for r in r2s):
# 				err(_("Swap pair numbers must match one row on each side."))

# 		for c, n in Counter(_norm(r.container_number) for r in rows).items():
# 			if n > 1:
# 				err(_("Container {0} appears more than once.").format(c))

# 		by_container = {b: {_norm(s.container_number): s for s in slots[b] if s.container_number} for b in slots}
# 		incoming = defaultdict(Counter)
# 		outgoing = defaultdict(Counter)
# 		moved_from = defaultdict(set)

# 		for r in rows:
# 			src, dst = self._src_dst(r)
# 			slot = by_container[src].get(_norm(r.container_number))
# 			if not slot:
# 				err(_("Row {0}: container {1} is not on booking {2}.").format(r.idx, r.container_number, src))
# 				continue
# 			t = _ctype(slot.container_type)
# 			res.row_info[r.idx] = frappe._dict(container_type=t, waybills=[], invoiced=0)
# 			outgoing[src][t] += 1
# 			incoming[dst][t] += 1
# 			moved_from[src].add(_norm(r.container_number))

# 		# slot capacity per booking and type: incoming first uses blank slots and slots freed by outgoing.
# 		# Anything beyond that is added as a NEW row on the booking (no error).
# 		for b in (self.from_booking, self.to_booking):
# 			blanks = Counter(_ctype(s.container_type) for s in slots[b] if not s.container_number)
# 			for t, n in incoming[b].items():
# 				short = n - blanks[t] - outgoing[b][t]
# 				if short > 0:
# 					res.new_rows[b] += short
# 			if res.new_rows[b]:
# 				res.warnings.append(
# 					_("Booking {0}: {1} container(s) will be added as new row(s) because no free slot is available.").format(
# 						b, res.new_rows[b]
# 					)
# 				)
# 		res.counts.to_new_rows = res.new_rows[self.to_booking]
# 		res.counts.from_new_rows = res.new_rows[self.from_booking]

# 		# custom_container_qty change per booking (shown before submit, applied on submit)
# 		if frappe.get_meta(BOOKING_DT).has_field(BOOKING_QTY_FIELD):
# 			res.qty_delta = _qty_deltas(
# 				{b: sum(outgoing[b].values()) for b in outgoing},
# 				{b: sum(incoming[b].values()) for b in incoming},
# 				res.new_rows,
# 			)

# 		# 5. waybills
# 		route_keys = {b: _booking_route_keys(b) for b in (self.from_booking, self.to_booking)}
# 		# routes the user selected from the receiver Sales Order: {waybill route row: booking route row}
# 		mapping = {
# 			m.waybill_route: m.to_route_row
# 			for m in (self.get("route_mapping") or [])
# 			if m.waybill_route and m.to_route_row
# 		}
# 		pairs = {}
# 		for r in rows:
# 			if r.idx not in res.row_info:
# 				continue
# 			src, dst = self._src_dst(r)
# 			info = res.row_info[r.idx]
# 			for wb_name in _waybills_for_container(r.container_number, src):
# 				info.waybills.append(wb_name)
# 				if wb_name in res.waybills:
# 					continue
# 				wb = frappe.db.get_value(
# 					WAYBILL_DT,
# 					wb_name,
# 					["docstatus", "status", "sales_invoice", "invoicing_status", "outsource_transport", "company", "project"],
# 					as_dict=True,
# 				)
# 				if wb.sales_invoice or wb.invoicing_status == "Invoiced":
# 					info.invoiced = 1
# 					err(_("Waybill {0} is invoiced. Transfer blocked.").format(wb_name))

# 				containers = _waybill_containers(wb_name)
# 				extra = [c for c in containers if _norm(c) not in moved_from[src]]
# 				if extra:
# 					# Start with block. Later option: auto-tick companions or split the waybill.
# 					err(_("Waybill {0} also holds {1}. Include all its containers in the transfer.").format(wb_name, ", ".join(extra)))

# 				routes = _waybill_routes(wb_name)
# 				entry = frappe._dict(
# 					name=wb_name, from_booking=src, to_booking=dst, containers=containers, routes=routes,
# 					status=wb.status, docstatus=wb.docstatus, pricing=[], new_routes={},
# 				)
# 				res.waybills[wb_name] = entry

# 				# route check against the receiving booking; a mismatch can be mapped to a receiver route
# 				effective_keys = []
# 				for rr in routes:
# 					key = _waybill_route_key(rr)
# 					if key not in route_keys[dst]:
# 						mm = frappe._dict(
# 							waybill=wb_name, row=rr.name, dst=dst, text=_wb_route_label(rr), mapped=False, to_text="",
# 							route_name=rr.route_name or rr.route_master, activity=rr.activity,
# 							loading=rr.loading, off_loading=rr.off_loading,
# 						)
# 						to_row = mapping.get(rr.name)
# 						if to_row:
# 							target = _booking_route_row(to_row)
# 							if not target or target.parent != dst:
# 								err(
# 									_("Waybill {0}: the selected route is not on booking {1}. Select the route again.").format(
# 										wb_name, dst
# 									)
# 								)
# 							else:
# 								entry.new_routes[rr.name] = {
# 									"route_master": target.project_route,
# 									"route_name": target.route_name,
# 									"activity": target.activity,
# 									"loading": target.loading,
# 									"off_loading": target.off_loading,
# 								}
# 								mm.mapped = True
# 								mm.to_text = _route_label(target)
# 								key = (
# 									_norm(target.project_route),
# 									_norm(target.activity),
# 									_norm(target.loading),
# 									_norm(target.off_loading),
# 								)
# 						res.route_mismatches.append(mm)
# 					effective_keys.append(key)

# 				# duplicate route + container on the receiving booking (Project Waybill duplicate rule),
# 				# checked against the route the waybill will have after the transfer
# 				pairs.setdefault(dst, _processed_pairs(dst))
# 				for rr, key in zip(routes, effective_keys):
# 					shown = entry.new_routes.get(rr.name) or rr
# 					for c in containers:
# 						if (key, _norm(c)) in pairs[dst]:
# 							err(
# 								_("Waybill {0}: route {1} ({2}) for container {3} is already processed on booking {4}.").format(
# 									wb_name, shown.get("route_name") or shown.get("route_master"), shown.get("activity") or "-", c, dst
# 								)
# 							)

# 				# draft waybills must still pass _sync_scope_from_assignment on next save
# 				if wb.docstatus == 0 and not cint(wb.outsource_transport) and project_of[dst] != wb.project:
# 					if project_of[dst] and not get_way_bill_scope_from_project(project_of[dst], wb.company):
# 						err(
# 							_("Draft waybill {0}: no active Fleet Truck Driver Assignment for project {1}.").format(
# 								wb_name, project_of[dst]
# 							)
# 						)

# 		res.analysed = True
# 		res.route_changed = bool(res.route_mismatches)
# 		if res.route_changed and not cfg.diff_routes:
# 			shown = "; ".join(f"{m.waybill}: {m.text}" for m in res.route_mismatches[:10])
# 			more = len(res.route_mismatches) - 10
# 			err(
# 				_("Routes not on the receiver booking: {0}{1}. Enable 'Allow Transfer Between Different Routes' in Fleeto Settings to proceed.").format(
# 					shown, f" (+{more} more)" if more > 0 else ""
# 				)
# 			)
# 		unmapped = [m for m in res.route_mismatches if not m.mapped]
# 		if res.route_changed and cfg.diff_routes and unmapped:
# 			res.warnings.append(
# 				_("{0} waybill route(s) are not on the receiver booking and have no route selected. They keep their current route. Use Select Routes to pick one.").format(
# 					len(unmapped)
# 				)
# 			)

# 		# 6. route change and re-pricing (revenue and lolo only), computed here so problems show before submit
# 		for wb in res.waybills.values():
# 			dst_project = project_of[wb.to_booking]
# 			reprice = bool(dst_project) and (res.route_changed or project_of[wb.from_booking] != dst_project)
# 			for rr in wb.routes:
# 				new_route = wb.new_routes.get(rr.name)
# 				route_master = new_route["route_master"] if new_route else rr.route_master
# 				item = {"name": rr.name, "route": new_route}
# 				if reprice and route_master:
# 					try:
# 						amt = get_project_route_billing_amounts(dst_project, route_master)
# 					except Exception as e:
# 						err(_("Waybill {0}: cannot price route {1} on project {2}: {3}").format(wb.name, route_master, dst_project, e))
# 						continue
# 					item["revenue"] = flt(amt.get("revenue"))
# 					item["lolo"] = flt(amt.get("lolo"))
# 					res.repriced += 1
# 				elif not new_route:
# 					continue
# 				wb.pricing.append(item)

# 		delivered = [w.name for w in res.waybills.values() if w.status == "Delivered"]
# 		if delivered:
# 			res.warnings.append(
# 				_("{0} delivered waybill(s) will count toward the receiver's completed routes: {1}").format(len(delivered), ", ".join(delivered[:5]))
# 			)
# 		return res

# 	def _apply_analysis_to_doc(self, res):
# 		for k in ("from_booked", "from_present", "to_booked", "to_present", "to_free_slots"):
# 			if k in res.counts:
# 				self.set(k, res.counts[k])
# 		self.route_changed = 1 if res.route_changed else 0

# 		both = bool(self.from_booking and self.to_booking)
# 		full_empty_of = {}  # source booking -> F/E value, looked up once per booking
# 		last_of = {}  # source booking -> last activity per container, looked up once per booking
# 		for r in self.containers or []:
# 			info = res.row_info.get(r.idx)
# 			if info:
# 				r.container_type = info.container_type
# 				r.waybill_count = len(info.waybills)
# 				r.waybills = ", ".join(info.waybills)
# 				r.has_invoiced_waybill = info.invoiced
# 			if both and r.container_number:
# 				src = self._src_dst(r)[0]
# 				# F/E from the booking the container is leaving; a value set by hand is kept
# 				if src not in full_empty_of:
# 					full_empty_of[src] = _booking_full_empty(src)
# 				if not r.full_empty:
# 					r.full_empty = full_empty_of[src]
# 				# last activity of the container on its source booking
# 				if src not in last_of:
# 					last_of[src] = _last_activities(src)
# 				la = last_of[src].get(_norm(r.container_number))
# 				if la:
# 					r.last_activity = la.activity
# 					r.activity_date = la.activity_date

# 		# route selection: drop rows that no longer match a mismatching waybill route, refresh the texts
# 		if res.analysed and (self.get("route_mapping") or []):
# 			by_row = {m.row: m for m in res.route_mismatches}
# 			keep = [m for m in self.route_mapping if m.waybill_route in by_row]
# 			if len(keep) != len(self.route_mapping):
# 				frappe.msgprint(
# 					_("Route selections for waybills no longer in this transfer were removed."),
# 					indicator="orange",
# 					alert=True,
# 				)
# 				self.set("route_mapping", keep)
# 			for m in self.route_mapping:
# 				mm = by_row[m.waybill_route]
# 				m.waybill = mm.waybill
# 				m.from_route = mm.text
# 				if mm.mapped:
# 					m.to_route = mm.to_text

# 	# ----- writes (on_submit) ---------------------------------------------
# 	def _move_slots(self, snapshot):
# 		f = _container_no_field()
# 		rows = self.containers
# 		priors = {}
# 		qty_added = Counter()  # rows added to a booking
# 		out_n = Counter()  # containers leaving a booking
# 		in_n = Counter()  # containers arriving at a booking

# 		def remember(slot):
# 			if slot.name not in priors:
# 				priors[slot.name] = {
# 					"name": slot.name,
# 					"container_number": slot.container_number,
# 					"container_seal": slot.container_seal,
# 					"container_weight": slot.container_weight,
# 				}

# 		carried = {}
# 		# 1. clear all outgoing slots first so swaps can reuse them
# 		for r in rows:
# 			src, _dst = self._src_dst(r)
# 			slot = next(s for s in _booking_slots(src) if _norm(s.container_number) == _norm(r.container_number))
# 			remember(slot)
# 			carried[r.idx] = slot
# 			out_n[src] += 1
# 			frappe.db.set_value(
# 				BOOKING_CONTAINER_DT, slot.name, {f: None, "container_seal": None}, update_modified=False
# 			)
# 		# 2. fill a blank slot of the same type on the destination; if none, add a new row.
# 		#    Number, seal and weight travel with the container.
# 		used = set()
# 		for r in rows:
# 			_src, dst = self._src_dst(r)
# 			src_slot = carried[r.idx]
# 			in_n[dst] += 1
# 			ctype = _ctype(src_slot.container_type)
# 			blank = next(
# 				(
# 					s
# 					for s in _booking_slots(dst)
# 					if not s.container_number and s.name not in used and _ctype(s.container_type) == ctype
# 				),
# 				None,
# 			)
# 			if blank:
# 				used.add(blank.name)
# 				remember(blank)
# 				values = {f: src_slot.container_number, "container_seal": src_slot.container_seal}
# 				if flt(src_slot.container_weight):
# 					values["container_weight"] = src_slot.container_weight
# 				frappe.db.set_value(BOOKING_CONTAINER_DT, blank.name, values, update_modified=False)
# 				snapshot["slots_filled"].append({"name": blank.name, "container_number": src_slot.container_number})
# 			else:
# 				new_row = frappe.get_doc(
# 					{
# 						"doctype": BOOKING_CONTAINER_DT,
# 						"parent": dst,
# 						"parenttype": BOOKING_DT,
# 						"parentfield": BOOKING_CONTAINER_FIELD,
# 						"idx": _next_slot_idx(dst),
# 						f: src_slot.container_number,
# 						"container_type": src_slot.container_type,
# 						"container_seal": src_slot.container_seal,
# 						"container_weight": src_slot.container_weight,
# 					}
# 				)
# 				new_row.insert(ignore_permissions=True, ignore_mandatory=True)
# 				used.add(new_row.name)
# 				qty_added[dst] += 1
# 				snapshot["slots_created"].append(new_row.name)
# 				snapshot["slots_filled"].append({"name": new_row.name, "container_number": src_slot.container_number})

# 		# 3. custom_container_qty: sender goes down by what left, receiver goes up by rows added.
# 		#    The change that was really applied is stored so cancel can give it back exactly.
# 		applied = {}
# 		for booking, delta in _qty_deltas(out_n, in_n, qty_added).items():
# 			change = _bump_container_qty(booking, delta)
# 			if change:
# 				applied[booking] = change
# 		snapshot["qty_added"] = dict(qty_added)
# 		snapshot["qty_delta"] = applied
# 		snapshot["slots_prior"] = list(priors.values())

# 	def _repoint_waybills(self, plan, snapshot):
# 		header_cache = {}
# 		for wb in plan.waybills.values():
# 			if wb.to_booking not in header_cache:
# 				header_cache[wb.to_booking] = _header_updates(wb.to_booking)
# 			new = dict(header_cache[wb.to_booking])
# 			new["booking_number"] = wb.to_booking

# 			old_fields = ["booking_number", "invoicing_status", *[k for k in new if k != "booking_number"]]
# 			old = frappe.db.get_value(WAYBILL_DT, wb.name, list(dict.fromkeys(old_fields)), as_dict=True)

# 			has_damage = any(_norm(r.activity).startswith("DAMAGE") for r in wb.routes)
# 			status = _invoicing_status_after_move(
# 				old.invoicing_status, has_damage, _booking_project(wb.from_booking), new.get("project")
# 			)
# 			if status != old.invoicing_status:
# 				new["invoicing_status"] = status

# 			frappe.db.set_value(WAYBILL_DT, wb.name, new, update_modified=False)
# 			snapshot["waybills"].append({"name": wb.name, "to_booking": wb.to_booking, "old": dict(old)})

# 			# Route rows: selected route (route, activity, loading, off-loading) and re-priced revenue / lolo.
# 			# Trip money / diesel rates stay, so expenses are not re-created.
# 			by_name = {r.name: r for r in wb.routes}
# 			for p in wb.pricing:
# 				old_row = by_name[p["name"]]
# 				snap = {"name": p["name"], "revenue": old_row.revenue, "lolo": old_row.lolo}
# 				values = {}
# 				if "revenue" in p:
# 					values["revenue"] = p["revenue"]
# 					values["lolo"] = p["lolo"]
# 				if p.get("route"):
# 					snap["route"] = {k: old_row.get(k) for k in ROUTE_FIELDS}
# 					values.update(p["route"])
# 				snapshot["routes"].append(snap)
# 				if values:
# 					frappe.db.set_value(WAYBILL_ROUTE_DT, p["name"], values, update_modified=False)

# 			frappe.get_doc(WAYBILL_DT, wb.name).add_comment(
# 				"Info", _("Moved from {0} to {1} by {2}").format(wb.from_booking, wb.to_booking, self.name)
# 			)

# 	# ----- misc -------------------------------------------------------------
# 	def _snapshot(self):
# 		return json.loads(self.transfer_snapshot or "{}")

# 	@frappe.whitelist()
# 	def get_route_mapping_data(self):
# 		"""Data for the route selection: mismatching waybill routes and the receiver routes to pick from."""
# 		self._autopair()
# 		res = self._analyse()
# 		cfg = _settings()
# 		current = {m.waybill_route: m.to_route_row for m in (self.get("route_mapping") or []) if m.to_route_row}
# 		destinations = sorted({m.dst for m in res.route_mismatches})
# 		return {
# 			"enabled": cint(cfg.diff_routes),
# 			"items": [
# 				{
# 					"waybill": m.waybill, "row": m.row, "text": m.text, "dst": m.dst,
# 					"selected": current.get(m.row), "route_name": m.route_name,
# 					"activity": m.activity, "loading": m.loading, "off_loading": m.off_loading,
# 				}
# 				for m in res.route_mismatches
# 			],
# 			"routes": {
# 				b: [
# 					{
# 						"name": r.name, "label": _route_label(r), "route_name": r.route_name,
# 						"activity": r.activity, "loading": r.loading, "off_loading": r.off_loading,
# 					}
# 					for r in _booking_routes(b)
# 				]
# 				for b in destinations
# 			},
# 		}

# 	@frappe.whitelist()
# 	def get_impact(self):
# 		"""HTML for the 'Impact before submit' panel. Writes nothing."""
# 		self._autopair()
# 		res = self._analyse()
# 		h = []
# 		if res.errors:
# 			h.append("<div class='text-danger'><b>" + _("Blocked") + "</b><ul>")
# 			h += [f"<li>{escape_html(e)}</li>" for e in res.errors]
# 			h.append("</ul></div>")
# 		if res.warnings:
# 			h.append("<div class='text-warning'><b>" + _("Warnings") + "</b><ul>")
# 			h += [f"<li>{escape_html(w)}</li>" for w in res.warnings]
# 			h.append("</ul></div>")
# 		if res.route_changed:
# 			h.append("<p><span class='indicator-pill orange'>" + _("Route changed") + "</span></p>")
# 		if self.from_booking and self.to_booking:
# 			h.append(
# 				"<p>"
# 				+ _("Sender") + ": " + _link(BOOKING_DT, self.from_booking)
# 				+ " &rarr; "
# 				+ _("Receiver") + ": " + _link(BOOKING_DT, self.to_booking)
# 				+ "</p>"
# 			)
# 		h.append(
# 			"<p>"
# 			+ _("Waybills re-pointed: {0}. Route rows re-priced (revenue and lolo): {1}. Trip money and diesel stay on the waybills. Booking status and route flags are re-run.").format(
# 				len(res.waybills), res.repriced
# 			)
# 			+ "</p>"
# 		)
# 		if res.waybills:
# 			h.append(
# 				"<table class='table table-bordered table-sm'><tr><th>" + _("Waybill") + "</th><th>" + _("From")
# 				+ "</th><th>" + _("To") + "</th><th>" + _("Status") + "</th><th>" + _("Containers")
# 				+ "</th><th>" + _("Route") + "</th></tr>"
# 			)
# 			for w in res.waybills.values():
# 				changes = []
# 				for m in res.route_mismatches:
# 					if m.waybill != w.name:
# 						continue
# 					if m.mapped:
# 						changes.append(f"{escape_html(m.text)} &rarr; {escape_html(m.to_text)}")
# 					else:
# 						changes.append(f"{escape_html(m.text)} (" + _("unchanged") + ")")
# 				h.append(
# 					f"<tr><td>{_link(WAYBILL_DT, w.name)}</td>"
# 					f"<td>{_link(BOOKING_DT, w.from_booking)}</td>"
# 					f"<td>{_link(BOOKING_DT, w.to_booking)}</td>"
# 					f"<td>{escape_html(w.status or '')}</td><td>{escape_html(', '.join(w.containers))}</td>"
# 					f"<td>{'<br>'.join(changes)}</td></tr>"
# 				)
# 			h.append("</table>")
# 		if res.counts:
# 			h.append(
# 				"<p>"
# 				+ _("Receiver: {0} of {1} present, {2} free, {3} new row(s) will be added").format(
# 					res.counts.get("to_present", 0),
# 					res.counts.get("to_booked", 0),
# 					res.counts.get("to_free_slots", 0),
# 					res.counts.get("to_new_rows", 0),
# 				)
# 				+ "</p>"
# 			)
# 		for b, d in (res.qty_delta or {}).items():
# 			h.append("<p>" + _("Container qty of {0}: {1}").format(_link(BOOKING_DT, b), f"{d:+d}") + "</p>")
# 		return "".join(h)

# 	# ----- details after submit ---------------------------------------------
# 	def _booking_card(self, label, booking, snap):
# 		"""One booking card for the 'Transfer details' panel (current state of the booking)."""
# 		bk = frappe.db.get_value(BOOKING_DT, booking, ["customer", "custom_shipping_line"], as_dict=True) or frappe._dict()
# 		project = _booking_project(booking)
# 		slots = _booking_slots(booking)
# 		present = sum(1 for s in slots if s.container_number)
# 		moved_out = [r.container_number for r in (self.containers or []) if self._src_dst(r)[0] == booking]
# 		moved_in = [r.container_number for r in (self.containers or []) if self._src_dst(r)[1] == booking]

# 		lines = [
# 			(_("Customer"), escape_html(bk.customer or "-")),
# 			(_("Project"), _link("Project", project) if project else "-"),
# 			(_("Shipping Line"), escape_html(bk.custom_shipping_line or "-")),
# 		]
# 		op = _booking_operation_type(booking)
# 		if op:
# 			lines.append((_("Operation Type"), escape_html(op)))
# 		lines.append((_("Containers"), _("{0} of {1} booked").format(present, len(slots))))
# 		if frappe.get_meta(BOOKING_DT).has_field(BOOKING_QTY_FIELD):
# 			lines.append((_("Container Qty"), str(cint(frappe.db.get_value(BOOKING_DT, booking, BOOKING_QTY_FIELD)))))
# 		qty_change = cint((snap.get("qty_delta") or {}).get(booking))
# 		if qty_change:
# 			lines.append((_("Container qty change"), f"{qty_change:+d}"))
# 		added = cint((snap.get("qty_added") or {}).get(booking))
# 		if added:
# 			lines.append((_("Rows added by this transfer"), str(added)))
# 		lines.append((_("Containers out"), escape_html(", ".join(moved_out)) or "-"))
# 		lines.append((_("Containers in"), escape_html(", ".join(moved_in)) or "-"))

# 		body = "".join(
# 			f"<div style='display:flex;gap:8px;padding:2px 0'><span class='text-muted' style='min-width:150px'>{k}</span><span>{v}</span></div>"
# 			for k, v in lines
# 		)
# 		return (
# 			"<div style='flex:1;min-width:280px;border:1px solid var(--border-color);border-radius:8px;padding:12px 14px'>"
# 			f"<div style='margin-bottom:6px'><b>{label}</b>: {_link(BOOKING_DT, booking)}</div>{body}</div>"
# 		)

# 	@frappe.whitelist()
# 	def get_submitted_details(self):
# 		"""HTML for the 'Transfer details' panel on a submitted or cancelled transfer. Writes nothing."""
# 		snap = self._snapshot()
# 		h = []
# 		if self.docstatus == 2:
# 			h.append(
# 				"<p class='text-muted'>" + _("This transfer is cancelled. The changes below were reversed.") + "</p>"
# 			)

# 		# 1. bookings
# 		h.append("<div style='display:flex;gap:12px;flex-wrap:wrap;margin-bottom:14px'>")
# 		h.append(self._booking_card(_("Sender"), self.from_booking, snap))
# 		h.append(self._booking_card(_("Receiver"), self.to_booking, snap))
# 		h.append("</div>")

# 		# 2. containers
# 		h.append("<p><b>" + _("Containers") + "</b></p>")
# 		h.append(
# 			"<div style='overflow-x:auto'><table class='table table-bordered table-sm'><tr><th>#</th><th>" + _("Direction")
# 			+ "</th><th>" + _("Container") + "</th><th>" + _("Type") + "</th><th>" + _("F/E")
# 			+ "</th><th>" + _("Waybills") + "</th></tr>"
# 		)
# 		for r in self.containers or []:
# 			wbs = ", ".join(_link(WAYBILL_DT, w.strip()) for w in (r.waybills or "").split(",") if w.strip())
# 			h.append(
# 				f"<tr><td>{r.idx}</td><td>{escape_html(r.direction or '')}</td><td>{escape_html(r.container_number or '')}</td>"
# 				f"<td>{escape_html(r.container_type or '')}</td><td>{escape_html(r.full_empty or '')}</td><td>{wbs or '-'}</td></tr>"
# 			)
# 		h.append("</table></div>")

# 		# 3. waybills (from the snapshot written on submit)
# 		route_rows = defaultdict(list)
# 		for r in snap.get("routes", []):
# 			cur = frappe.db.get_value(
# 				WAYBILL_ROUTE_DT,
# 				r["name"],
# 				["parent", "revenue", "lolo", "route_master", "route_name", "activity", "loading", "off_loading"],
# 				as_dict=True,
# 			)
# 			if cur:
# 				route_rows[cur.parent].append((r, cur))

# 		h.append("<p><b>" + _("Waybills") + "</b></p>")
# 		waybills = snap.get("waybills", [])
# 		if not waybills:
# 			h.append("<p class='text-muted'>" + _("No waybills were affected by this transfer.") + "</p>")
# 		else:
# 			h.append(
# 				"<div style='overflow-x:auto'><table class='table table-bordered table-sm'><tr><th>" + _("Waybill")
# 				+ "</th><th>" + _("Status") + "</th><th>" + _("From Booking") + "</th><th>" + _("To Booking")
# 				+ "</th><th>" + _("Containers") + "</th><th>" + _("Route") + "</th><th>" + _("Revenue")
# 				+ "</th><th>" + _("Lolo") + "</th></tr>"
# 			)
# 			for w in waybills:
# 				status = frappe.db.get_value(WAYBILL_DT, w["name"], "status") or ""
# 				old_booking = (w.get("old") or {}).get("booking_number")
# 				changes, old_rev, new_rev, old_lolo, new_lolo = [], 0, 0, 0, 0
# 				for snap_row, cur in route_rows.get(w["name"], []):
# 					old_rev += flt(snap_row.get("revenue"))
# 					new_rev += flt(cur.revenue)
# 					old_lolo += flt(snap_row.get("lolo"))
# 					new_lolo += flt(cur.lolo)
# 					if snap_row.get("route"):
# 						changes.append(
# 							f"{escape_html(_route_dict_label(snap_row['route']))} &rarr; {escape_html(_route_dict_label(cur))}"
# 						)
# 				has_rows = bool(route_rows.get(w["name"]))
# 				rev = f"{_money(old_rev)} &rarr; {_money(new_rev)}" if has_rows else "-"
# 				lolo = f"{_money(old_lolo)} &rarr; {_money(new_lolo)}" if has_rows else "-"
# 				h.append(
# 					f"<tr><td>{_link(WAYBILL_DT, w['name'])}</td><td>{escape_html(status)}</td>"
# 					f"<td>{_link(BOOKING_DT, old_booking)}</td><td>{_link(BOOKING_DT, w['to_booking'])}</td>"
# 					f"<td>{escape_html(', '.join(_waybill_containers(w['name'])))}</td>"
# 					f"<td>{'<br>'.join(changes) or '-'}</td><td>{rev}</td><td>{lolo}</td></tr>"
# 				)
# 			h.append("</table></div>")
# 		return "".join(h)


# # ---------------------------------------------------------------------------
# # Whitelisted helpers for the form script
# # ---------------------------------------------------------------------------
# @frappe.whitelist()
# def get_transfer_options():
# 	cfg = _settings()
# 	return {"move": cfg.move, "swap": cfg.swap, "diff_routes": cfg.diff_routes}


# @frappe.whitelist()
# def get_booking_summary(booking):
# 	frappe.has_permission(BOOKING_DT, "read", booking, throw=True)
# 	slots = _booking_slots(booking)
# 	last = _last_activities(booking)
# 	bk = frappe.db.get_value(BOOKING_DT, booking, ["customer", "custom_shipping_line"], as_dict=True) or {}

# 	containers = []
# 	for s in slots:
# 		if not s.container_number:
# 			continue
# 		la = last.get(_norm(s.container_number))
# 		containers.append(
# 			{
# 				"container_number": s.container_number,
# 				"container_type": s.container_type,
# 				"last_activity": la.activity if la else None,
# 				"activity_date": str(la.activity_date) if la and la.activity_date else None,
# 			}
# 		)
# 	return {
# 		"booked": len(slots),
# 		"present": len(containers),
# 		"free": sum(1 for s in slots if not s.container_number),
# 		"full_empty": _booking_full_empty(booking),
# 		"customer": bk.get("customer"),
# 		"project": _booking_project(booking),
# 		"shipping_line": bk.get("custom_shipping_line"),
# 		"containers": containers,
# 		"details": _booking_details(booking),
# 		"routes": [
# 			{
# 				"name": r.name,
# 				"route_name": r.route_name,
# 				"activity": r.activity,
# 				"loading": r.loading,
# 				"off_loading": r.off_loading,
# 			}
# 			for r in _booking_routes(booking)
# 		],
# 	}


# # ---------------------------------------------------------------------------
# # API for the 'container-transfer' page
# # ---------------------------------------------------------------------------
# def _transfer_values(data):
# 	"""Page payload -> field values of a Fleeto Container Transfer."""
# 	data = frappe.parse_json(data) or {}
# 	return {
# 		"doctype": DOCTYPE,
# 		"transfer_type": data.get("transfer_type") or "Move",
# 		"posting_date": data.get("posting_date"),
# 		"reason": data.get("reason"),
# 		"from_booking": data.get("from_booking"),
# 		"to_booking": data.get("to_booking"),
# 		"containers": [
# 			{"direction": c.get("direction"), "container_number": c.get("container_number")}
# 			for c in (data.get("containers") or [])
# 		],
# 		"route_mapping": [
# 			{"waybill_route": m.get("waybill_route"), "to_route_row": m.get("to_route_row")}
# 			for m in (data.get("route_mapping") or [])
# 		],
# 	}


# def _impact_data(res):
# 	"""Structured impact for the page panel (same analysis as the form's Impact panel)."""
# 	return {
# 		"errors": [str(e) for e in res.errors],
# 		"warnings": [str(w) for w in res.warnings],
# 		"route_changed": bool(res.route_changed),
# 		"mapped": sum(1 for m in res.route_mismatches if m.mapped),
# 		"unmapped": sum(1 for m in res.route_mismatches if not m.mapped),
# 		"mismatches": [
# 			{"row": m.row, "waybill": m.waybill, "text": m.text, "mapped": bool(m.mapped)}
# 			for m in res.route_mismatches
# 		],
# 		"repriced": res.repriced,
# 		"waybills": [
# 			{
# 				"name": w.name,
# 				"from_booking": w.from_booking,
# 				"to_booking": w.to_booking,
# 				"status": w.status,
# 				"containers": w.containers,
# 			}
# 			for w in res.waybills.values()
# 		],
# 		"counts": dict(res.counts),
# 		"new_rows": {b: n for b, n in res.new_rows.items() if n},
# 		"qty_delta": dict(res.qty_delta or {}),
# 	}


# @frappe.whitelist()
# def get_page_impact(data):
# 	"""Impact of an unsaved transfer. Writes nothing."""
# 	frappe.has_permission(DOCTYPE, "create", throw=True)
# 	doc = frappe.get_doc(_transfer_values(data))
# 	doc._autopair()
# 	return _impact_data(doc._analyse())


# @frappe.whitelist()
# def get_page_route_data(data):
# 	"""Data for the route selection card of the page."""
# 	frappe.has_permission(DOCTYPE, "create", throw=True)
# 	doc = frappe.get_doc(_transfer_values(data))
# 	return doc.get_route_mapping_data()


# @frappe.whitelist()
# def save_transfer(data, name=None, submit=0):
# 	"""Create a draft (or update the draft `name`) and optionally submit it."""
# 	values = _transfer_values(data)
# 	if name:
# 		doc = frappe.get_doc(DOCTYPE, name)
# 		if doc.docstatus != 0:
# 			frappe.throw(_("{0} is already submitted or cancelled.").format(name))
# 		doc.check_permission("write")
# 		doc.update({k: v for k, v in values.items() if k != "doctype"})
# 		doc.save()
# 	else:
# 		doc = frappe.get_doc(values)
# 		doc.insert()
# 	if cint(submit):
# 		doc.submit()
# 	return {"name": doc.name, "docstatus": doc.docstatus}

"""Fleeto Container Transfer controller.

Move (one-way) and Swap (two-way) of containers between two Project Bookings (Sales Order).

Design
  * `_analyse()` is the single source of truth: it reads, validates and builds the plan, writes nothing.
    validate, on_submit, the Impact panel and the Container Transfer page all use it.
  * Settings are read server-side on every validate, so the API cannot bypass them.
  * On submit everything goes through frappe.db.set_value (booking and waybills may be submitted, fields are
    read-only). That also avoids Project Waybill.on_update_after_submit, so trip money / diesel expenses
    are NOT cancelled or re-created (they hang off the waybill, not the booking).
  * Booking Container rows: the two containers of a Swap pair (same pair_no, one on each side) trade rows.
    Any other container (every Move row, a Swap row without a partner) has its row deleted on the sender
    and fills an empty row of the same type on the receiver (_receiver_uses_blank_slots) or gets a new row.
  * Sales Order custom_container_qty changes by rows added - rows deleted per booking. The change that was
    really applied, and every deleted row in full, are stored in the snapshot for cancel.
  * Container rows get F/E (full_empty) from the source booking's custom_operation_type when blank, and
    last_activity / activity_date from the latest waybill route activity of the container on its booking.
  * When 'Allow Transfer Between Different Routes' is on, waybill routes that are not on the receiver
    booking can be mapped (route_mapping table) to a route row of the receiver Sales Order. A mapped
    waybill route row takes the selected route, activity, loading and off-loading and is re-priced.
    Unmapped rows keep their current route.
  * on_submit stores a snapshot; cancel reverses from it (restores slots, deletes created rows,
    reverses custom_container_qty, restores old route values). The snapshot also feeds the
    'Transfer details' panel shown after submit.
  * Move and Swap extras (Fleeto Settings 'Allow Route Change (Move and Swap)' /
    'Allow Vehicle Change (Move and Swap)'):
      - any waybill route row can get a route of the destination booking, not only the missing ones;
      - diesel cost and trip money never change in a transfer: a changed route keeps km, fuel, diesel and
        trip amount, and the row is locked (Route Details.diesel_locked_by) so the waybill keeps them later
        too. A transfer never posts diesel to PetroApp;
      - Vehicle Changes table: new vehicle / driver per waybill ('Swap Vehicles in Pairs' fills it from
        the Swap pairs).
    New amounts and vehicle / driver changes are applied by saving the submitted waybill through
    Project Waybill, so its unpaid diesel / trip money expenses and truck assignment follow. Paid
    expenses block those changes before submit. Cancel puts everything back the same way.
  * No accounts approval step: route changes are informational only.
  * Page API (whitelisted functions at the bottom) serves the 'container-transfer' page:
    get_page_impact, get_page_route_data, save_transfer. get_booking_summary also returns the booking
    header details and the booking routes shown on the page.
"""

import json
from collections import Counter, defaultdict
from urllib.parse import quote

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, escape_html, flt, formatdate

from fleeto.api.project_booking import SO_TO_WAYBILL_FIELD_MAP
from fleeto.api.project_route import get_project_route_billing_amounts
from fleeto.api.project_waybill import is_terminal_way_bill_status
from fleeto.api.trip_expense import DIESEL_EXPENSE_TYPE, _expense_claim_waybill_field
from fleeto.api.truck_driver_assign import (
	_driver_has_open_trip,
	_get_active_assignment_for_vehicle,
	_vehicle_has_open_trip,
	get_way_bill_scope_from_project,
	sync_trip_allocation_for_way_bill,
)
from fleeto.api.waybill_cancel import TRANSFER_CANCEL_REASON

DOCTYPE = "Fleeto Container Transfer"
BOOKING_DT = "Sales Order"
BOOKING_CONTAINER_DT = "Booking Container"
BOOKING_CONTAINER_FIELD = "custom_containers"
BOOKING_QTY_FIELD = "custom_container_qty"
BOOKING_OPERATION_FIELD = "custom_operation_type"
BOOKING_ROUTE_DT = "Booking Route Details"
BOOKING_ROUTE_FIELD = "custom_route_details"
WAYBILL_DT = "Project Waybill"
WAYBILL_CONTAINER_DT = "Waybill Container"
WAYBILL_ROUTE_DT = "Route Details"
WAYBILL_LOG_DT = "Project Waybill Transfer Log"
# no_copy Project Waybill fields a recreated waybill takes from the cancelled one after submit
CARRIED_WAYBILL_FIELDS = (
	"status",
	"invoicing_status",
	"loading_arrival_time",
	"loading_departure_time",
	"actual_loading_duration",
	"delivery_arrival_time",
	"delivery_departure_time",
	"actual_delivery_duration",
	"total_billable_hours",
	"bayan_document_no",
	"pod_received",
	"pod_received_by",
	"pod_received_on",
	"pod_skipped_by",
	"pod_skipped_on",
	"petroapp_sync_status",
	"petroapp_synced_on",
	"petroapp_response_message",
)
# doctypes whose links to a recreated waybill stay on the cancelled one
RELINK_SKIP_DOCTYPES = (
	"Fleeto Container Transfer",
	"Fleeto Container Transfer Item",
	"Fleeto Container Transfer Vehicle",
	"Fleeto Container Transfer Route",
)
WAYBILL_LOG_FIELD = "container_transfer_log"

# Booking header fields shown on the Container Transfer page (fields missing on the Sales Order are skipped)
BOOKING_DETAIL_FIELDS = (
	"custom_booking_project",
	"custom_project_name",
	"customer",
	"custom_operation_type",
	"custom_order_number_or_cro_number",
	"custom_cro_number",
	"custom_to_type",
	"custom_shipping_line",
	"custom_vessel",
	"custom_voy",
	"custom_pol",
	"custom_plant",
	"custom_vessel_departure_date",
)

# Route Details fields that change when a waybill route is mapped to a receiver booking route
ROUTE_FIELDS = ("route_master", "route_name", "activity", "loading", "off_loading")
# Route Details diesel fields: always kept by a transfer
DIESEL_FIELDS = ("km", "fuel_average", "diesel_liters", "diesel_price", "diesel_amount")
TRIP_FIELD = "trip_amount"
LOCK_FIELD = "diesel_locked_by"  # Route Details: transfer that changed the route but kept the diesel
PETROAPP_POSTED = "Diesel posted to PetroApp"

S2R = "Sender to Receiver"
R2S = "Receiver to Sender"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _settings():
	s = frappe.get_cached_doc("Fleeto Settings")
	return frappe._dict(
		move=cint(s.get("enable_container_move")),
		swap=cint(s.get("enable_container_swap")),
		diff_routes=cint(s.get("allow_transfer_different_routes")),
		route_swap=cint(s.get("allow_route_change_in_swap")),
		vehicle_swap=cint(s.get("allow_vehicle_change_in_swap")),
		diff_projects=cint(s.get("allow_transfer_different_projects")),
		diff_op_types=cint(s.get("allow_transfer_different_operation_types")),
		recreate=cint(s.get("cancel_and_recreate_waybill_on_transfer")),
	)


def _has_lock_field():
	return frappe.get_meta(WAYBILL_ROUTE_DT).has_field(LOCK_FIELD)


def _booking_route_rates(row_name):
	"""Diesel and trip money values of one Booking Route Details row (what the waybill form copies
	into a waybill route row when that booking route is picked)."""
	meta = frappe.get_meta(BOOKING_ROUTE_DT)
	fields = [f for f in (*DIESEL_FIELDS, TRIP_FIELD) if meta.has_field(f)]
	row = frappe.db.get_value(BOOKING_ROUTE_DT, row_name, fields, as_dict=True) or {}
	return {f: flt(row.get(f)) for f in fields}


def _booking_waybill_operation_type(booking):
	"""operation_type a waybill gets from this booking (same mapping as _header_updates)."""
	for so_field, wb_field in SO_TO_WAYBILL_FIELD_MAP.items():
		if wb_field == "operation_type" and frappe.get_meta(BOOKING_DT).has_field(so_field):
			value = frappe.db.get_value(BOOKING_DT, booking, so_field)
			return value.upper() if value else None
	return None


def _paid_diesel_expenses(waybill):
	"""Route diesel Fleet Trip Expenses of a waybill that are paid or partly paid. Those cannot be
	cancelled, so the diesel cannot be re-created for a new amount or a new vehicle."""
	adjustment_expenses = set(
		frappe.get_all(
			"Waybill Diesel Adjustment",
			filters={"parent": waybill, "parenttype": WAYBILL_DT},
			pluck="trip_expense",
		)
	)
	rows = frappe.get_all(
		"Fleet Trip Expense",
		filters={
			"way_bill": waybill,
			"docstatus": ["<", 2],
			"status": ["!=", "Cancelled"],
			"expense_type": DIESEL_EXPENSE_TYPE,
		},
		fields=["name", "payment_status", "paid_amount"],
	)
	return [
		r.name
		for r in rows
		if r.name not in adjustment_expenses
		and ((r.payment_status or "") in ("Paid", "Partially Paid") or flt(r.paid_amount) > 0)
	]


def _paid_trip_claims(waybill):
	"""Trip money Expense Claims of a waybill that are paid or reimbursed."""
	field = _expense_claim_waybill_field()
	if not field:
		return []
	adjustment_claims = set(
		frappe.get_all(
			"Waybill Trip Money Adjustment",
			filters={"parent": waybill, "parenttype": WAYBILL_DT},
			pluck="expense_claim",
		)
	)
	rows = frappe.get_all(
		"Expense Claim",
		filters={field: waybill, "docstatus": ["<", 2]},
		fields=["name", "status", "total_amount_reimbursed"],
	)
	return [
		r.name
		for r in rows
		if r.name not in adjustment_claims and (r.status == "Paid" or flt(r.total_amount_reimbursed) > 0)
	]


def _vehicle_problem(vehicle, exclude_way_bills):
	"""Why a vehicle cannot take an open waybill, or ''. Same checks as assert_allocation_available,
	but returns the text instead of throwing and ignores every waybill in exclude_way_bills."""
	if frappe.db.has_column("Vehicle", "custom_unavailable_reason"):
		reason = (frappe.db.get_value("Vehicle", vehicle, "custom_unavailable_reason") or "").strip()
		if reason:
			return _("Vehicle {0} is not available ({1}).").format(vehicle, reason)
	fleet_status = frappe.db.get_value("Vehicle", vehicle, "custom_fleet_status") or "Available"
	if fleet_status != "Available" and not _get_active_assignment_for_vehicle(vehicle):
		return _("Vehicle {0} is not available.").format(vehicle)
	if _vehicle_has_open_trip(vehicle, exclude_way_bill=exclude_way_bills):
		return _("Vehicle {0} is on another open waybill.").format(vehicle)
	return ""


def _route_totals(waybill):
	"""Trip totals of a draft waybill from its route rows (Project Waybill._calculate_and_set_trip_totals)."""
	wb = frappe.db.get_value(
		WAYBILL_DT, waybill, ["transporter", "is_internal_supplier", "allow_branch_deliveries"], as_dict=True
	)
	if wb.transporter and not cint(wb.is_internal_supplier):
		return {}
	rows = frappe.get_all(
		WAYBILL_ROUTE_DT,
		filters={"parent": waybill, "parenttype": WAYBILL_DT, "parentfield": "route_details"},
		fields=["km", "diesel_amount", "trip_amount"],
	)
	if cint(wb.allow_branch_deliveries):
		rows += frappe.get_all(
			"Route Branch Detail",
			filters={"parent": waybill, "parenttype": WAYBILL_DT},
			fields=["km", "diesel_amount", "trip_amount"],
		)
	return {
		"total_trip_km": cint(sum(flt(r.km) for r in rows)),
		"total_diesel_cost": round(sum(flt(r.diesel_amount) for r in rows), 2),
		"total_trip_amount": round(sum(flt(r.trip_amount) for r in rows), 2),
	}


def _driver_name(driver):
	if not driver:
		return None
	return frappe.db.get_value("Driver", driver, "full_name")


def _norm(v):
	return str(v or "").strip().upper()


def _ctype(v):
	return (v or "20DC").strip()


def _link(doctype, name):
	"""Clickable link to a document form (opens in a new tab). Safe for HTML output."""
	if not name:
		return ""
	slug = doctype.lower().replace(" ", "-")
	return f"<a href='/app/{slug}/{quote(str(name))}' target='_blank'>{escape_html(name)}</a>"


def _money(v):
	return f"{flt(v):,.2f}"


def _to_full_empty(value):
	"""Map a Sales Order operation type to the F/E select options ('Full' / 'Empty')."""
	v = str(value or "").strip().lower()
	if not v:
		return ""
	if "empty" in v:
		return "Empty"
	if "full" in v:
		return "Full"
	return ""


def _booking_operation_type(booking):
	if not booking or not frappe.get_meta(BOOKING_DT).has_field(BOOKING_OPERATION_FIELD):
		return ""
	return frappe.db.get_value(BOOKING_DT, booking, BOOKING_OPERATION_FIELD) or ""


def _booking_full_empty(booking):
	"""F/E value for containers leaving this booking, from Sales Order.custom_operation_type."""
	return _to_full_empty(_booking_operation_type(booking))


def _booking_project(booking):
	return frappe.db.get_value(BOOKING_DT, booking, "custom_booking_project") or frappe.db.get_value(
		BOOKING_DT, booking, "project"
	)


def _container_no_field():
	return "container_number" if frappe.get_meta(BOOKING_CONTAINER_DT).has_field("container_number") else "container_no"


def _booking_slots(booking):
	f = _container_no_field()
	return frappe.get_all(
		BOOKING_CONTAINER_DT,
		filters={"parent": booking, "parenttype": BOOKING_DT, "parentfield": BOOKING_CONTAINER_FIELD},
		fields=["name", f"{f} as container_number", "container_type", "container_seal", "container_weight"],
		order_by="idx asc",
	)


def _next_slot_idx(booking):
	row = frappe.db.sql(
		f"""
		select max(idx) from `tab{BOOKING_CONTAINER_DT}`
		where parent = %s and parenttype = %s and parentfield = %s
		""",
		(booking, BOOKING_DT, BOOKING_CONTAINER_FIELD),
	)
	return cint(row[0][0] if row and row[0] else 0) + 1


def _bump_container_qty(booking, delta):
	"""Add delta (can be negative) to Sales Order.custom_container_qty. Never goes below 0.
	Returns the change that was really applied (0 when the field is missing)."""
	if not delta or not frappe.get_meta(BOOKING_DT).has_field(BOOKING_QTY_FIELD):
		return 0
	current = cint(frappe.db.get_value(BOOKING_DT, booking, BOOKING_QTY_FIELD))
	new = max(current + delta, 0)
	frappe.db.set_value(BOOKING_DT, booking, BOOKING_QTY_FIELD, new, update_modified=False)
	return new - current


def _receiver_uses_blank_slots():
	"""True: a container arriving without a swap partner first fills an empty Booking Container row (no
	container number) of the same type on the receiver, and the receiver's qty does not change.
	False: it always gets a new row and the receiver's qty goes up by 1; empty rows are left alone."""
	return False


def _swap_partners(rows):
	"""{row idx: partner row} for Swap rows whose pair_no has exactly one row on each side."""
	by_pair = defaultdict(dict)
	for r in rows:
		if cint(r.pair_no):
			by_pair[cint(r.pair_no)].setdefault(r.direction, []).append(r)
	partners = {}
	for pair in by_pair.values():
		s2r, r2s = pair.get(S2R) or [], pair.get(R2S) or []
		if len(s2r) == 1 and len(r2s) == 1:
			partners[s2r[0].idx] = r2s[0]
			partners[r2s[0].idx] = s2r[0]
	return partners


def _qty_deltas(removed, added):
	"""custom_container_qty change per booking: rows added - rows deleted.
	A container leaving without a swap partner deletes its row (-1); one arriving without a partner gets a
	new row (+1) unless it fills an empty row. Swap pairs trade rows, so they change nothing."""
	deltas = {}
	for b in set(removed) | set(added):
		d = cint(added.get(b)) - cint(removed.get(b))
		if d:
			deltas[b] = d
	return deltas


def _last_activities(booking):
	"""{container (normalised): row(activity, activity_date)} - the latest waybill route activity of each
	container on this booking. 'Latest' = newest active waybill, then its last route row."""
	rows = frappe.db.sql(
		f"""
		select wc.container_number, rd.activity, date(w.creation) as activity_date
		from `tab{WAYBILL_DT}` w
		inner join `tab{WAYBILL_CONTAINER_DT}` wc on wc.parent = w.name and wc.parenttype = %(dt)s
		inner join `tab{WAYBILL_ROUTE_DT}` rd on rd.parent = w.name and rd.parenttype = %(dt)s
		where w.booking_number = %(booking)s and w.docstatus < 2
		order by w.creation asc, rd.idx asc
		""",
		{"dt": WAYBILL_DT, "booking": booking},
		as_dict=True,
	)
	out = {}
	for r in rows:
		out[_norm(r.container_number)] = r  # ascending order, so the last row wins
	return out


# ----- booking routes (Sales Order custom_route_details) ---------------------
def _link_route_name(project_route):
	"""route_name of the document that Booking Route Details.project_route links to, if it has one."""
	if not project_route:
		return None
	df = frappe.get_meta(BOOKING_ROUTE_DT).get_field("project_route")
	dt = df.options if df else None
	if dt and frappe.db.exists("DocType", dt) and frappe.get_meta(dt).has_field("route_name"):
		return frappe.db.get_value(dt, project_route, "route_name")
	return None


def _booking_route_fields():
	fields = ["name", "idx", "parent", "project_route", "activity", "loading", "off_loading"]
	if frappe.get_meta(BOOKING_ROUTE_DT).has_field("route_name"):
		fields.append("route_name")
	return fields


def _booking_routes(booking):
	rows = frappe.get_all(
		BOOKING_ROUTE_DT,
		filters={"parent": booking, "parenttype": BOOKING_DT, "parentfield": BOOKING_ROUTE_FIELD},
		fields=_booking_route_fields(),
		order_by="idx asc",
	)
	for r in rows:
		if not r.get("route_name"):
			r["route_name"] = _link_route_name(r.project_route) or r.project_route
	return rows


def _booking_details(booking):
	"""Label / value list of the booking header fields shown on the Container Transfer page."""
	meta = frappe.get_meta(BOOKING_DT)
	fields = [f for f in BOOKING_DETAIL_FIELDS if meta.has_field(f)]
	if not fields:
		return []
	vals = frappe.db.get_value(BOOKING_DT, booking, fields, as_dict=True) or {}
	out = []
	for f in fields:
		df = meta.get_field(f)
		out.append(
			{
				"fieldname": f,
				"label": _(df.label or f),
				"fieldtype": df.fieldtype,
				"value": vals.get(f),
			}
		)
	return out


def _booking_route_row(row_name):
	"""One Booking Route Details row by name, or None."""
	fields = [f for f in _booking_route_fields() if f != "name"]
	row = frappe.db.get_value(BOOKING_ROUTE_DT, row_name, fields, as_dict=True)
	if not row:
		return None
	if not row.get("route_name"):
		row["route_name"] = _link_route_name(row.project_route) or row.project_route
	return row


def _route_label(r):
	"""Display text for a booking route row."""
	return f"{r.get('route_name') or r.get('project_route') or '-'} / {r.get('activity') or '-'} / {r.get('loading') or '-'} to {r.get('off_loading') or '-'}"


def _wb_route_label(r):
	"""Display text for a waybill route row."""
	return f"{r.route_name or r.route_master or '-'} / {r.activity or '-'} / {r.loading or '-'} to {r.off_loading or '-'}"


def _route_dict_label(d):
	"""Display text for a dict that holds route_master / route_name / activity / loading / off_loading."""
	return f"{d.get('route_name') or d.get('route_master') or '-'} / {d.get('activity') or '-'} / {d.get('loading') or '-'} to {d.get('off_loading') or '-'}"


def _booking_route_keys(booking):
	rows = frappe.get_all(
		BOOKING_ROUTE_DT,
		filters={"parent": booking, "parenttype": BOOKING_DT, "parentfield": BOOKING_ROUTE_FIELD},
		fields=["project_route", "activity", "loading", "off_loading"],
	)
	return {(_norm(r.project_route), _norm(r.activity), _norm(r.loading), _norm(r.off_loading)) for r in rows}


def _waybill_route_key(r):
	return (_norm(r.route_master), _norm(r.activity), _norm(r.loading), _norm(r.off_loading))


def _route_block_message(from_booking, to_booking):
	"""Text when the two bookings do not have the same routes, else ''.
	Used when 'Allow Transfer Between Different Routes' is off: both bookings must carry the same
	route rows (route, activity, loading, off-loading), compared in both directions."""

	def labelled(booking):
		return {
			(_norm(r.project_route), _norm(r.activity), _norm(r.loading), _norm(r.off_loading)): _route_label(r)
			for r in _booking_routes(booking)
		}

	a, b = labelled(from_booking), labelled(to_booking)
	only_a = [a[k] for k in a if k not in b]
	only_b = [b[k] for k in b if k not in a]
	if not (only_a or only_b):
		return ""

	def short(items):
		shown = "; ".join(items[:5])
		return shown + (f" (+{len(items) - 5} more)" if len(items) > 5 else "")

	parts = [
		_("Bookings {0} and {1} do not have the same routes. Enable 'Allow Transfer Between Different Routes' in Fleeto Settings to transfer between them.").format(
			from_booking, to_booking
		)
	]
	if only_a:
		parts.append(_("Only on {0}: {1}").format(from_booking, short(only_a)))
	if only_b:
		parts.append(_("Only on {0}: {1}").format(to_booking, short(only_b)))
	return " ".join(parts)


def _booking_block_messages(from_booking, to_booking, cfg):
	"""Texts when the two bookings are on different projects or operation types and Fleeto Settings
	does not allow it, else []."""
	msgs = []
	if not cfg.diff_projects:
		a, b = _booking_project(from_booking), _booking_project(to_booking)
		if (a or "") != (b or ""):
			msgs.append(
				_("Bookings {0} and {1} are on different projects ({2} / {3}). Enable 'Allow Transfer Between Different Projects' in Fleeto Settings.").format(
					from_booking, to_booking, a or "-", b or "-"
				)
			)
	if not cfg.diff_op_types:
		a, b = _booking_operation_type(from_booking), _booking_operation_type(to_booking)
		if _norm(a) != _norm(b):
			msgs.append(
				_("Bookings {0} and {1} have different operation types ({2} / {3}). Enable 'Allow Transfer Between Different Operation Types' in Fleeto Settings.").format(
					from_booking, to_booking, a or "-", b or "-"
				)
			)
	return msgs


# ----- waybills --------------------------------------------------------------
def _waybills_for_container(container, booking):
	return frappe.db.sql(
		f"""
		select distinct w.name
		from `tab{WAYBILL_DT}` w
		inner join `tab{WAYBILL_CONTAINER_DT}` c on c.parent = w.name and c.parenttype = %(dt)s
		where w.booking_number = %(booking)s and c.container_number = %(container)s and w.docstatus < 2
		""",
		{"dt": WAYBILL_DT, "booking": booking, "container": container},
		pluck="name",
	)


def _waybill_containers(waybill):
	return [
		c
		for c in frappe.get_all(
			WAYBILL_CONTAINER_DT, filters={"parent": waybill, "parenttype": WAYBILL_DT}, pluck="container_number"
		)
		if c
	]


def _waybill_routes(waybill):
	fields = ["name", "route_master", "route_name", "activity", "loading", "off_loading", "revenue", "lolo"]
	fields += [*DIESEL_FIELDS, TRIP_FIELD]
	if _has_lock_field():
		fields.append(LOCK_FIELD)
	return frappe.get_all(
		WAYBILL_ROUTE_DT,
		filters={"parent": waybill, "parenttype": WAYBILL_DT},
		fields=fields,
		order_by="idx asc",
	)


def _processed_pairs(booking):
	"""(route key, container) pairs already on active waybills of a booking.
	Mirrors Project Waybill._validate_duplicate_route_activities."""
	rows = frappe.db.sql(
		f"""
		select distinct rd.route_master, rd.activity, rd.loading, rd.off_loading, wc.container_number
		from `tab{WAYBILL_DT}` w
		inner join `tab{WAYBILL_ROUTE_DT}` rd on rd.parent = w.name and rd.parenttype = %(dt)s
		inner join `tab{WAYBILL_CONTAINER_DT}` wc on wc.parent = w.name and wc.parenttype = %(dt)s
		where w.booking_number = %(booking)s and w.docstatus < 2
		""",
		{"dt": WAYBILL_DT, "booking": booking},
		as_dict=True,
	)
	return {(_waybill_route_key(r), _norm(r.container_number)) for r in rows}


def _money_change(old, new):
	return f"{flt(old):g} -> {flt(new):g}"


def _log_waybill(transfer, waybill, action, **values):
	"""Add a row to the waybill's Container Transfer Log without saving the waybill."""
	if not frappe.get_meta(WAYBILL_DT).has_field(WAYBILL_LOG_FIELD):
		return
	idx = frappe.db.sql(
		f"select ifnull(max(idx), 0) from `tab{WAYBILL_LOG_DT}` where parent = %s and parenttype = %s and parentfield = %s",
		(waybill, WAYBILL_DT, WAYBILL_LOG_FIELD),
	)[0][0]
	frappe.get_doc(
		{
			"doctype": WAYBILL_LOG_DT,
			"parent": waybill,
			"parenttype": WAYBILL_DT,
			"parentfield": WAYBILL_LOG_FIELD,
			"idx": cint(idx) + 1,
			"docstatus": cint(frappe.db.get_value(WAYBILL_DT, waybill, "docstatus")),
			"container_transfer": transfer.name,
			"transfer_type": transfer.transfer_type,
			"posting_date": transfer.posting_date,
			"action": action,
			**values,
		}
	).db_insert()


def _relink_waybill(old, new):
	"""Point every Link to Project Waybill that holds `old` at `new` (expenses, claims, other records),
	without saving those records. Returns ["Doctype.field: n", ...] for the log."""
	fields = frappe.get_all(
		"DocField", filters={"fieldtype": "Link", "options": WAYBILL_DT}, fields=["parent", "fieldname"]
	) + frappe.get_all(
		"Custom Field", filters={"fieldtype": "Link", "options": WAYBILL_DT}, fields=["dt as parent", "fieldname"]
	)
	done = []
	for f in fields:
		if f.parent in RELINK_SKIP_DOCTYPES or f.fieldname == "amended_from":
			continue
		meta = frappe.get_meta(f.parent)
		if meta.issingle or meta.get("is_virtual") or not frappe.db.table_exists(f.parent):
			continue
		if not frappe.db.has_column(f.parent, f.fieldname):
			continue
		# cancelled records stay on the cancelled waybill
		filters = {f.fieldname: old, "docstatus": ["<", 2]}
		n = frappe.db.count(f.parent, filters)
		if not n:
			continue
		frappe.db.sql(
			f"update `tab{f.parent}` set `{f.fieldname}` = %s where `{f.fieldname}` = %s and docstatus < 2", (new, old)
		)
		done.append(f"{f.parent}.{f.fieldname}: {n}")
	return done


def _header_updates(so_name):
	"""Receiver booking values pushed to a moved waybill. Same mapping as sync_fields_to_waybills."""
	so = frappe.get_doc(BOOKING_DT, so_name)
	meta = frappe.get_meta(WAYBILL_DT)
	updates = {}
	for so_field, wb_field in SO_TO_WAYBILL_FIELD_MAP.items():
		if not meta.has_field(wb_field):
			continue
		value = so.get(so_field)
		if wb_field == "operation_type" and value:
			value = value.upper()
		updates[wb_field] = value

	project = so.get("custom_booking_project") or so.get("project")
	updates["project"] = project
	updates["customer"] = so.get("customer")
	if meta.has_field("project_name"):
		updates["project_name"] = frappe.db.get_value("Project", project, "project_name") if project else None
	return updates


def _invoicing_status_after_move(old_status, has_damage, from_project, to_project):
	"""Keep Project Waybill._sync_invoicing_status_from_project behaviour without running validate."""
	if old_status == "Invoiced" or not to_project:
		return old_status
	if not frappe.get_meta("Project").has_field("custom_is_chargeable"):
		return old_status
	if not cint(frappe.db.get_value("Project", to_project, "custom_is_chargeable")):
		return "Non-chargeable"
	if old_status == "Non-chargeable" and not has_damage:
		return "Uninvoiced"
	return old_status


def _recalculate_bookings(waybill_to_booking, bookings):
	"""Re-run booking status and is_waybill flags using Project Waybill's own methods.

	waybill_to_booking: {waybill name: booking it points to NOW}.
	For a booking that no moved waybill points to, a moved waybill is loaded as a host with
	booking_number overridden and flags.in_delete set, so it is treated as removed from that booking.
	NOTE: Project Waybill.update_sales_order_route_details commits, except while frappe.flags.in_container_transfer
	is set (transfer submit / cancel), so a failed transfer rolls back as a whole.
	"""
	if not waybill_to_booking:
		return
	hosts = {}
	for wb_name, booking in waybill_to_booking.items():
		hosts.setdefault(booking, wb_name)
	any_name = next(iter(waybill_to_booking))

	for booking in bookings:
		host_name = hosts.get(booking)
		host = frappe.get_doc(WAYBILL_DT, host_name or any_name)
		if not host_name:
			host.booking_number = booking
			host.flags.in_delete = True
		host.update_booking_status_by_route_completion()
		host.update_sales_order_route_details()


# ---------------------------------------------------------------------------
# Controller
# ---------------------------------------------------------------------------
class FleetoContainerTransfer(Document):
	# ----- lifecycle -------------------------------------------------------
	def validate(self):
		self._autopair()
		res = self._analyse()
		self._apply_analysis_to_doc(res)
		for w in res.warnings:
			frappe.msgprint(w, indicator="orange", alert=True)
		if res.errors:
			frappe.throw(
				"<br>".join(f"&bull; {e}" for e in res.errors),
				title=_("Container Transfer cannot be saved"),
			)

	def on_submit(self):
		# waybill saves below must not commit on their own (see Project Waybill.update_sales_order_route_details)
		frappe.flags.in_container_transfer = True
		try:
			self._submit_transfer()
		finally:
			frappe.flags.in_container_transfer = False

	def _submit_transfer(self):
		plan = self._analyse()
		if plan.errors:  # defensive: state may have changed since validate
			frappe.throw("<br>".join(plan.errors))

		snapshot = {
			"slots_prior": [],
			"slots_filled": [],
			"slots_created": [],
			"qty_added": {},
			"qty_delta": {},
			"waybills": [],
			"routes": [],
			"fleet": [],
		}
		self._move_slots(snapshot)
		self._repoint_waybills(plan, snapshot)
		self.db_set("transfer_snapshot", json.dumps(snapshot, default=str), update_modified=False)
		# vehicle / driver changes and new diesel / trip amounts go through the waybill's own save,
		# so its expenses and truck assignment follow
		self._apply_fleet_changes(plan, snapshot)
		# 'Cancel Current Waybill and Recreate on Receiver': cancel each submitted waybill and submit a copy
		recreated = self._recreate_waybills(plan, snapshot)
		# store the snapshot again before recalculation
		self.db_set("transfer_snapshot", json.dumps(snapshot, default=str), update_modified=False)
		_recalculate_bookings(
			{recreated.get(w.name, w.name): w.to_booking for w in plan.waybills.values()},
			(self.from_booking, self.to_booking),
		)
		for b in (self.from_booking, self.to_booking):
			frappe.get_doc(BOOKING_DT, b).add_comment("Info", _("Container transfer {0}").format(self.name))

	def before_cancel(self):
		snap = self._snapshot()
		if snap.get("recreated"):
			frappe.throw(
				_("This transfer cancelled and recreated waybills, so it cannot be reversed automatically. Make a reverse transfer instead.")
			)
		for w in snap.get("waybills", []):
			cur = frappe.db.get_value(
				WAYBILL_DT, w["name"], ["booking_number", "sales_invoice", "invoicing_status", "docstatus"], as_dict=True
			)
			if not cur or cur.docstatus == 2:
				continue
			if cur.sales_invoice or cur.invoicing_status == "Invoiced":
				frappe.throw(_("Waybill {0} is now invoiced. Cancel the invoice first.").format(w["name"]))
			if cur.booking_number != w["to_booking"]:
				frappe.throw(
					_("Waybill {0} was moved again to {1}. Reverse that change first.").format(
						w["name"], cur.booking_number
					)
				)
		for fl in snap.get("fleet", []):
			if not fl.get("saved"):
				continue
			paid = (_paid_diesel_expenses(fl["name"]) if fl.get("diesel") else []) + (
				_paid_trip_claims(fl["name"]) if fl.get("trip") else []
			)
			if paid:
				frappe.throw(
					_("Waybill {0}: {1} is paid since the transfer. Cannot reverse the vehicle or amounts automatically.").format(
						fl["name"], ", ".join(paid)
					)
				)
		f = _container_no_field()
		for s in snap.get("slots_filled", []):
			if frappe.db.get_value(BOOKING_CONTAINER_DT, s["name"], f) != s["container_number"]:
				frappe.throw(
					_("Container slot for {0} changed after the transfer. Cannot reverse automatically.").format(
						s["container_number"]
					)
				)

	def on_cancel(self):
		frappe.flags.in_container_transfer = True
		try:
			self._cancel_transfer()
		finally:
			frappe.flags.in_container_transfer = False

	def _cancel_transfer(self):
		snap = self._snapshot()
		f = _container_no_field()
		for w in snap.get("waybills", []):
			frappe.db.set_value(WAYBILL_DT, w["name"], w["old"], update_modified=False)
		for r in snap.get("routes", []):
			values = {"revenue": r["revenue"], "lolo": r["lolo"]}
			values.update(r.get("route") or {})  # old route, activity, loading, off-loading when a route was mapped
			values.update(r.get("rates") or {})  # old km / fuel / diesel / trip amount and diesel lock
			frappe.db.set_value(WAYBILL_ROUTE_DT, r["name"], values, update_modified=False)
		# restore every pre-existing slot that was touched to its prior values
		for s in snap.get("slots_prior", []):
			values = {f: s["container_number"], "container_seal": s["container_seal"], "container_weight": s["container_weight"]}
			if s.get("container_type"):  # stored since swaps re-use the partner's slot
				values["container_type"] = s["container_type"]
			frappe.db.set_value(BOOKING_CONTAINER_DT, s["name"], values, update_modified=False)
		# remove rows that this transfer added to the receiving booking
		created = snap.get("slots_created", [])
		if created:
			frappe.db.delete(BOOKING_CONTAINER_DT, {"name": ["in", created]})
		# put back rows that this transfer deleted from the sender (same name and idx when possible)
		for row in snap.get("slots_removed", []):
			row = dict(row)
			if frappe.db.exists(BOOKING_CONTAINER_DT, row.get("name")):
				row.pop("name", None)
			frappe.get_doc({**row, "doctype": BOOKING_CONTAINER_DT}).db_insert()
		# give custom_container_qty back what this transfer changed. Transfers submitted before
		# qty_delta existed only stored the rows they added (qty_added).
		deltas = snap.get("qty_delta")
		if deltas is None:
			deltas = snap.get("qty_added") or {}
		for booking, d in deltas.items():
			_bump_container_qty(booking, -cint(d))
		self._reverse_fleet_changes(snap)
		_recalculate_bookings(
			{w["name"]: w["old"]["booking_number"] for w in snap.get("waybills", [])},
			(self.from_booking, self.to_booking),
		)
		for w in snap.get("waybills", []):
			_log_waybill(
				self,
				w["name"],
				"Transfer Cancelled",
				containers=", ".join(_waybill_containers(w["name"])),
				from_booking=w["to_booking"],
				to_booking=w["old"]["booking_number"],
				diesel_trip_note=_("Waybill, routes, vehicle and amounts put back as before the transfer"),
			)

	# ----- analysis (read-only) -------------------------------------------
	def _src_dst(self, row):
		if row.direction == S2R:
			return self.from_booking, self.to_booking
		return self.to_booking, self.from_booking

	def _analyse_vehicles(self, res, cfg):
		"""Validate the Vehicle Changes table and fill res.vehicle_changes {waybill: change}."""
		err = res.errors.append
		rows = [v for v in (self.get("vehicle_changes") or []) if v.waybill and (v.new_vehicle or v.new_driver)]
		if not rows:
			return
		if not cint(cfg.vehicle_swap):
			err(_("Vehicle change needs 'Allow Vehicle Change' on in Fleeto Settings."))
			return

		seen = set()
		for v in rows:
			if v.waybill in seen:
				err(_("Waybill {0} is listed more than once in Vehicle Changes.").format(v.waybill))
				continue
			seen.add(v.waybill)
			wb = res.waybills.get(v.waybill)
			if not wb:
				err(_("Vehicle Changes row {0}: waybill {1} is not part of this transfer.").format(v.idx, v.waybill))
				continue
			if wb.outsource:
				err(_("Waybill {0} is outsourced. Change its transporter on the waybill instead.").format(wb.name))
				continue
			new_vehicle = (v.new_vehicle or "").strip() or wb.vehicle
			new_driver = (v.new_driver or "").strip() or wb.driver
			if new_vehicle and not frappe.db.exists("Vehicle", new_vehicle):
				err(_("Vehicle {0} does not exist.").format(new_vehicle))
				continue
			if new_driver and not frappe.db.exists("Driver", new_driver):
				err(_("Driver {0} does not exist.").format(new_driver))
				continue
			change = frappe._dict(
				vehicle=new_vehicle,
				driver=new_driver,
				vehicle_changed=(new_vehicle or "") != (wb.vehicle or ""),
				driver_changed=(new_driver or "") != (wb.driver or ""),
			)
			if change.vehicle_changed or change.driver_changed:
				res.vehicle_changes[wb.name] = change

		if not res.vehicle_changes:
			return

		# after the change, no vehicle or driver may sit on two open waybills of this transfer
		open_wbs = [
			w for w in res.waybills.values() if w.docstatus == 1 and not is_terminal_way_bill_status(w.status)
		]
		for field in ("vehicle", "driver"):
			final = Counter()
			for w in open_wbs:
				value = (res.vehicle_changes.get(w.name) or {}).get(field) or w.get(field)
				if value:
					final[value] += 1
			for value, n in final.items():
				if n > 1:
					err(_("{0} {1} would be on {2} open waybills of this transfer.").format(_(field.title()), value, n))

		exclude = list(res.waybills)
		for name, change in res.vehicle_changes.items():
			wb = res.waybills[name]
			if wb.docstatus == 1 and not is_terminal_way_bill_status(wb.status):
				if change.vehicle_changed and change.vehicle:
					problem = _vehicle_problem(change.vehicle, exclude)
					if problem:
						err(_("Waybill {0}: {1}").format(name, problem))
				if change.driver_changed and change.driver and _driver_has_open_trip(change.driver, exclude_way_bill=exclude):
					err(_("Waybill {0}: driver {1} is on another open waybill.").format(name, change.driver))
			if wb.docstatus == 1:
				# expenses follow the vehicle (diesel) and the driver + vehicle (trip money); paid ones cannot move
				if change.vehicle_changed:
					paid = _paid_diesel_expenses(name)
					if paid:
						err(_("Waybill {0}: diesel expense {1} is paid, so the vehicle cannot change.").format(name, ", ".join(paid)))
				paid = _paid_trip_claims(name)
				if paid:
					err(_("Waybill {0}: trip money claim {1} is paid, so the vehicle or driver cannot change.").format(name, ", ".join(paid)))

	def _autopair(self):
		"""Swap only: when no pair_no is set, pair rows by order up to the smaller side. The extra rows of
		the bigger side stay unpaired (pair_no 0) and move like a Move."""
		if self.transfer_type != "Swap":
			return
		rows = self.containers or []
		if any(cint(r.pair_no) for r in rows):
			return
		s2r = [r for r in rows if r.direction == S2R]
		r2s = [r for r in rows if r.direction == R2S]
		n = min(len(s2r), len(r2s))
		for side in (s2r, r2s):
			for i, r in enumerate(side, 1):
				r.pair_no = i if i <= n else 0

	def _analyse(self):
		cfg = _settings()
		res = frappe._dict(
			errors=[], warnings=[], waybills={}, route_mismatches=[], row_info={}, counts=frappe._dict(),
			route_changed=False, repriced=0, new_rows=Counter(), qty_delta={}, analysed=False,
			route_rows={}, vehicle_changes={},
		)
		err = res.errors.append
		swap = self.transfer_type == "Swap"
		route_swap = cint(cfg.route_swap)  # any waybill route row may get a receiver route (Move or Swap)

		# 1. settings
		if not (cfg.move or cfg.swap):
			err(_("Container Transfer is disabled in Fleeto Settings."))
			return res
		if self.transfer_type == "Move" and not cfg.move:
			err(_("Container Move is disabled in Fleeto Settings."))
		if self.transfer_type == "Swap" and not cfg.swap:
			err(_("Container Swap is disabled in Fleeto Settings."))

		# 2. bookings
		if not (self.from_booking and self.to_booking):
			return res
		if self.from_booking == self.to_booking:
			err(_("From Booking and To Booking must be different."))
			return res
		for b in (self.from_booking, self.to_booking):
			if frappe.db.get_value(BOOKING_DT, b, "docstatus") == 2:
				err(_("Booking {0} is cancelled.").format(b))
		if res.errors:
			return res

		from_project = _booking_project(self.from_booking)
		to_project = _booking_project(self.to_booking)
		project_of = {self.from_booking: from_project, self.to_booking: to_project}

		for b in (self.from_booking, self.to_booking):
			if project_of[b] and frappe.db.get_value("Project", project_of[b], "custom_cstatus") == "Hold":
				err(_("Project {0} of booking {1} is on Hold.").format(project_of[b], b))
		for msg in _booking_block_messages(self.from_booking, self.to_booking, cfg):
			err(msg)

		sl_from = frappe.db.get_value(BOOKING_DT, self.from_booking, "custom_shipping_line")
		sl_to = frappe.db.get_value(BOOKING_DT, self.to_booking, "custom_shipping_line")
		if sl_from != sl_to:
			res.warnings.append(_("Shipping line differs: {0} vs {1}.").format(sl_from or "-", sl_to or "-"))

		# bookings with different routes are blocked unless Fleeto Settings allows it
		if not cfg.diff_routes:
			msg = _route_block_message(self.from_booking, self.to_booking)
			if msg:
				err(msg)
				return res

		# 3. slots and counts
		slots = {b: _booking_slots(b) for b in (self.from_booking, self.to_booking)}
		for key, b in (("from", self.from_booking), ("to", self.to_booking)):
			res.counts[f"{key}_booked"] = len(slots[b])
			res.counts[f"{key}_present"] = sum(1 for s in slots[b] if s.container_number)
		res.counts.to_free_slots = res.counts.to_booked - res.counts.to_present

		# 4. rows
		rows = self.containers or []
		if not rows:
			err(_("Add at least one container."))
			return res
		s2r = [r for r in rows if r.direction == S2R]
		r2s = [r for r in rows if r.direction == R2S]

		if self.transfer_type == "Move" and r2s:
			err(_("A Move allows only Sender to Receiver rows."))
		if self.transfer_type == "Swap":
			# unequal counts are allowed: rows without a partner move like a Move in their own direction
			for pair_no in sorted({cint(r.pair_no) for r in rows if cint(r.pair_no)}):
				sides = Counter(r.direction for r in rows if cint(r.pair_no) == pair_no)
				if sides[S2R] != 1 or sides[R2S] != 1:
					err(_("Swap pair {0} must have exactly one container on each side.").format(pair_no))

		for c, n in Counter(_norm(r.container_number) for r in rows).items():
			if n > 1:
				err(_("Container {0} appears more than once.").format(c))

		by_container = {b: {_norm(s.container_number): s for s in slots[b] if s.container_number} for b in slots}
		incoming = defaultdict(Counter)
		outgoing = defaultdict(Counter)
		moved_from = defaultdict(set)

		for r in rows:
			src, dst = self._src_dst(r)
			slot = by_container[src].get(_norm(r.container_number))
			if not slot:
				err(_("Row {0}: container {1} is not on booking {2}.").format(r.idx, r.container_number, src))
				continue
			t = _ctype(slot.container_type)
			res.row_info[r.idx] = frappe._dict(container_type=t, waybills=[], invoiced=0)
			outgoing[src][t] += 1
			incoming[dst][t] += 1
			moved_from[src].add(_norm(r.container_number))

		# Booking Container rows (same plan as _move_slots):
		#   swap pair (one row on each side with the same pair_no): the two containers trade rows;
		#   any other row: its row is deleted on the sender, and on the receiver it fills an empty row of
		#   the same type (see _receiver_uses_blank_slots) or gets a new row.
		partners = _swap_partners(rows) if swap else {}
		removed = Counter()
		blanks = {
			b: Counter(_ctype(s.container_type) for s in slots[b] if not s.container_number)
			for b in (self.from_booking, self.to_booking)
		}
		for r in rows:
			info = res.row_info.get(r.idx)
			if not info or r.idx in partners:
				continue
			src, dst = self._src_dst(r)
			removed[src] += 1
			t = info.container_type
			if _receiver_uses_blank_slots() and blanks[dst][t] > 0:
				blanks[dst][t] -= 1
			else:
				res.new_rows[dst] += 1
		for b in (self.from_booking, self.to_booking):
			if res.new_rows[b]:
				res.warnings.append(
					_("Booking {0}: {1} container(s) will be added as new row(s).").format(b, res.new_rows[b])
				)
			if removed[b]:
				res.warnings.append(
					_("Booking {0}: {1} container row(s) will be removed.").format(b, removed[b])
				)
		res.counts.to_new_rows = res.new_rows[self.to_booking]
		res.counts.from_new_rows = res.new_rows[self.from_booking]

		# custom_container_qty change per booking (shown before submit, applied on submit)
		if frappe.get_meta(BOOKING_DT).has_field(BOOKING_QTY_FIELD):
			res.qty_delta = _qty_deltas(removed, res.new_rows)

		# 5. waybills
		route_keys = {b: _booking_route_keys(b) for b in (self.from_booking, self.to_booking)}
		# routes the user selected from the receiver Sales Order: {waybill route row: booking route row}
		mapping = {
			m.waybill_route: m.to_route_row
			for m in (self.get("route_mapping") or [])
			if m.waybill_route and m.to_route_row
		}
		pairs = {}
		for r in rows:
			if r.idx not in res.row_info:
				continue
			src, dst = self._src_dst(r)
			info = res.row_info[r.idx]
			for wb_name in _waybills_for_container(r.container_number, src):
				info.waybills.append(wb_name)
				if wb_name in res.waybills:
					continue
				wb_fields = [
					"docstatus", "status", "sales_invoice", "invoicing_status", "outsource_transport", "company",
					"project", "vehicle", "driver",
				]
				if frappe.get_meta(WAYBILL_DT).has_field("petroapp_sync_status"):
					wb_fields.append("petroapp_sync_status")
				wb = frappe.db.get_value(WAYBILL_DT, wb_name, wb_fields, as_dict=True)
				if wb.sales_invoice or wb.invoicing_status == "Invoiced":
					info.invoiced = 1
					err(_("Waybill {0} is invoiced. Transfer blocked.").format(wb_name))

				containers = _waybill_containers(wb_name)
				extra = [c for c in containers if _norm(c) not in moved_from[src]]
				if extra:
					# Start with block. Later option: auto-tick companions or split the waybill.
					err(_("Waybill {0} also holds {1}. Include all its containers in the transfer.").format(wb_name, ", ".join(extra)))

				routes = _waybill_routes(wb_name)
				entry = frappe._dict(
					name=wb_name, from_booking=src, to_booking=dst, containers=containers, routes=routes,
					status=wb.status, docstatus=wb.docstatus, pricing=[], new_routes={}, route_src={},
					vehicle=wb.vehicle, driver=wb.driver, outsource=cint(wb.outsource_transport),
					petroapp=wb.get("petroapp_sync_status"), direction=r.direction,
					pair_no=cint(r.pair_no) if swap else 0,
				)
				res.waybills[wb_name] = entry

				# Route check against the receiving booking. A route that is not on it can be mapped to a
				# receiver route; with 'Allow Route Change in Transfer' any route row can be changed.
				effective_keys = []
				for rr in routes:
					key = _waybill_route_key(rr)
					mismatch = key not in route_keys[dst]
					mm = frappe._dict(
						waybill=wb_name, row=rr.name, dst=dst, text=_wb_route_label(rr), mapped=False, to_text="",
						mismatch=mismatch, route_name=rr.route_name or rr.route_master, activity=rr.activity,
						loading=rr.loading, off_loading=rr.off_loading,
						old_diesel=flt(rr.diesel_amount), new_diesel=flt(rr.diesel_amount),
						old_trip=flt(rr.trip_amount), new_trip=flt(rr.trip_amount),
					)
					to_row = mapping.get(rr.name)
					if to_row and not mismatch and not route_swap:
						err(
							_("Waybill {0}: route {1} is already on booking {2}. Changing it needs 'Allow Route Change' on in Fleeto Settings.").format(
								wb_name, mm.text, dst
							)
						)
						to_row = None
					if to_row:
						target = _booking_route_row(to_row)
						if not target or target.parent != dst:
							err(
								_("Waybill {0}: the selected route is not on booking {1}. Select the route again.").format(
									wb_name, dst
								)
							)
						else:
							entry.new_routes[rr.name] = {
								"route_master": target.project_route,
								"route_name": target.route_name,
								"activity": target.activity,
								"loading": target.loading,
								"off_loading": target.off_loading,
							}
							entry.route_src[rr.name] = to_row
							mm.mapped = True
							mm.to_text = _route_label(target)
							key = (
								_norm(target.project_route),
								_norm(target.activity),
								_norm(target.loading),
								_norm(target.off_loading),
							)
					if mismatch:
						res.route_mismatches.append(mm)
					if mismatch or route_swap:
						res.route_rows[rr.name] = mm
					effective_keys.append(key)

				# duplicate route + container on the receiving booking (Project Waybill duplicate rule),
				# checked against the route the waybill will have after the transfer
				pairs.setdefault(dst, _processed_pairs(dst))
				for rr, key in zip(routes, effective_keys):
					shown = entry.new_routes.get(rr.name) or rr
					for c in containers:
						if (key, _norm(c)) in pairs[dst]:
							err(
								_("Waybill {0}: route {1} ({2}) for container {3} is already processed on booking {4}.").format(
									wb_name, shown.get("route_name") or shown.get("route_master"), shown.get("activity") or "-", c, dst
								)
							)

				# draft waybills must still pass _sync_scope_from_assignment on next save
				if wb.docstatus == 0 and not cint(wb.outsource_transport) and project_of[dst] != wb.project:
					if project_of[dst] and not get_way_bill_scope_from_project(project_of[dst], wb.company):
						err(
							_("Draft waybill {0}: no active Fleet Truck Driver Assignment for project {1}.").format(
								wb_name, project_of[dst]
							)
						)

		res.analysed = True
		res.route_changed = bool(res.route_mismatches) or any(m.mapped for m in res.route_rows.values())
		if res.route_mismatches and not cfg.diff_routes:
			shown = "; ".join(f"{m.waybill}: {m.text}" for m in res.route_mismatches[:10])
			more = len(res.route_mismatches) - 10
			err(
				_("Routes not on the receiver booking: {0}{1}. Enable 'Allow Transfer Between Different Routes' in Fleeto Settings to proceed.").format(
					shown, f" (+{more} more)" if more > 0 else ""
				)
			)
		unmapped = [m for m in res.route_mismatches if not m.mapped]
		if cfg.diff_routes and unmapped:
			res.warnings.append(
				_("{0} waybill route(s) are not on the receiver booking and have no route selected. They keep their current route. Use Select Routes to pick one.").format(
					len(unmapped)
				)
			)

		# 6. route change and re-pricing, computed here so problems show before submit.
		#    Revenue / lolo come from the receiver project's route rate (with the waybill's new operation
		#    type, as Project Waybill._sync_route_billing_amounts does). A changed route always keeps km,
		#    fuel, diesel and trip money; the row is locked to this transfer (diesel_locked_by).
		op_type_of = {}
		for wb in res.waybills.values():
			dst_project = project_of[wb.to_booking]
			if wb.to_booking not in op_type_of:
				op_type_of[wb.to_booking] = _booking_waybill_operation_type(wb.to_booking)
			reprice = bool(dst_project) and (res.route_changed or project_of[wb.from_booking] != dst_project)
			for rr in wb.routes:
				new_route = wb.new_routes.get(rr.name)
				route_master = new_route["route_master"] if new_route else rr.route_master
				item = {"name": rr.name, "route": new_route}
				if new_route:
					item["lock"] = 1
				if reprice and route_master:
					try:
						amt = get_project_route_billing_amounts(dst_project, route_master, op_type_of[wb.to_booking])
					except Exception as e:
						err(_("Waybill {0}: cannot price route {1} on project {2}: {3}").format(wb.name, route_master, dst_project, e))
						continue
					item["revenue"] = flt(amt.get("revenue"))
					item["lolo"] = flt(amt.get("lolo"))
					res.repriced += 1
				elif not new_route:
					continue
				wb.pricing.append(item)

		# 7. vehicle / driver change (Move or Swap)
		self._analyse_vehicles(res, cfg)

		# 8. 'Cancel Current Waybill and Recreate on Receiver': submitted waybills are cancelled and copied
		for wb in res.waybills.values():
			wb.recreate = bool(cfg.recreate and wb.docstatus == 1)
			if wb.recreate:
				res.warnings.append(
					_("Waybill {0} will be cancelled and recreated on booking {1}.").format(wb.name, wb.to_booking)
				)

		delivered = [w.name for w in res.waybills.values() if w.status == "Delivered"]
		if delivered:
			res.warnings.append(
				_("{0} delivered waybill(s) will count toward the receiver's completed routes: {1}").format(len(delivered), ", ".join(delivered[:5]))
			)
		return res

	def _apply_analysis_to_doc(self, res):
		for k in ("from_booked", "from_present", "to_booked", "to_present", "to_free_slots"):
			if k in res.counts:
				self.set(k, res.counts[k])
		self.route_changed = 1 if res.route_changed else 0

		both = bool(self.from_booking and self.to_booking)
		full_empty_of = {}  # source booking -> F/E value, looked up once per booking
		last_of = {}  # source booking -> last activity per container, looked up once per booking
		for r in self.containers or []:
			info = res.row_info.get(r.idx)
			if info:
				r.container_type = info.container_type
				r.waybill_count = len(info.waybills)
				r.waybills = ", ".join(info.waybills)
				r.has_invoiced_waybill = info.invoiced
			if both and r.container_number:
				src = self._src_dst(r)[0]
				# F/E from the booking the container is leaving; a value set by hand is kept
				if src not in full_empty_of:
					full_empty_of[src] = _booking_full_empty(src)
				if not r.full_empty:
					r.full_empty = full_empty_of[src]
				# last activity of the container on its source booking
				if src not in last_of:
					last_of[src] = _last_activities(src)
				la = last_of[src].get(_norm(r.container_number))
				if la:
					r.last_activity = la.activity
					r.activity_date = la.activity_date

		# route selection: drop rows that no longer match a waybill route of this transfer, refresh the texts
		if res.analysed and (self.get("route_mapping") or []):
			by_row = res.route_rows
			keep = [m for m in self.route_mapping if m.waybill_route in by_row]
			if len(keep) != len(self.route_mapping):
				frappe.msgprint(
					_("Route selections for waybills no longer in this transfer were removed."),
					indicator="orange",
					alert=True,
				)
				self.set("route_mapping", keep)
			for m in self.route_mapping:
				mm = by_row[m.waybill_route]
				m.waybill = mm.waybill
				m.from_route = mm.text
				if mm.mapped:
					m.to_route = mm.to_text
				m.old_diesel_amount = mm.old_diesel
				m.new_diesel_amount = mm.new_diesel
				m.old_trip_amount = mm.old_trip
				m.new_trip_amount = mm.new_trip

		# vehicle changes: show the waybill's current vehicle, driver, status and swap pair
		if res.analysed:
			for v in self.get("vehicle_changes") or []:
				wb = res.waybills.get(v.waybill)
				if not wb:
					continue
				v.current_vehicle = wb.vehicle
				v.current_driver = wb.driver
				v.waybill_status = wb.status
				v.pair_no = wb.pair_no

	# ----- writes (on_submit) ---------------------------------------------
	def _move_slots(self, snapshot):
		"""Booking Container rows and custom_container_qty.

		- Swap pair (one row on each side with the same pair_no): the two containers trade rows (also when
		  the types differ; the row takes the incoming type). No row added or deleted, qty unchanged.
		- Any other row (every Move row, a Swap row without a partner): the container's row is DELETED on
		  the sender (qty -1). On the receiver it fills an empty row of the same type when
		  _receiver_uses_blank_slots() (qty unchanged), else it gets a new row (qty +1).
		Number, seal and weight travel with the container. The snapshot keeps every touched row (deleted
		rows in full) so cancel can put them back exactly."""
		f = _container_no_field()
		rows = self.containers
		partners = _swap_partners(rows) if self.transfer_type == "Swap" else {}
		priors = {}
		added = Counter()  # rows added to a booking
		removed = Counter()  # rows deleted from a booking
		snapshot.setdefault("slots_removed", [])

		def remember(slot):
			if slot.name not in priors:
				priors[slot.name] = {
					"name": slot.name,
					"container_number": slot.container_number,
					"container_seal": slot.container_seal,
					"container_weight": slot.container_weight,
					"container_type": slot.container_type,
				}

		def put(slot_name, src_slot, keep_type=None):
			values = {
				f: src_slot.container_number,
				"container_seal": src_slot.container_seal,
				"container_type": src_slot.container_type or keep_type,
			}
			if flt(src_slot.container_weight):
				values["container_weight"] = src_slot.container_weight
			frappe.db.set_value(BOOKING_CONTAINER_DT, slot_name, values, update_modified=False)
			snapshot["slots_filled"].append({"name": slot_name, "container_number": src_slot.container_number})

		# 1. read every outgoing row first, then clear the swap rows and delete the others
		carried = {}
		for r in rows:
			src, _dst = self._src_dst(r)
			slot = next(s for s in _booking_slots(src) if _norm(s.container_number) == _norm(r.container_number))
			carried[r.idx] = slot
		for r in rows:
			src, _dst = self._src_dst(r)
			slot = carried[r.idx]
			if r.idx in partners:
				remember(slot)
				frappe.db.set_value(
					BOOKING_CONTAINER_DT, slot.name, {f: None, "container_seal": None}, update_modified=False
				)
			else:
				full = frappe.db.get_value(BOOKING_CONTAINER_DT, slot.name, "*", as_dict=True)
				snapshot["slots_removed"].append(full)
				frappe.db.delete(BOOKING_CONTAINER_DT, {"name": slot.name})
				removed[src] += 1

		# 2. place each container on its destination
		used = set()
		for r in rows:
			_src, dst = self._src_dst(r)
			src_slot = carried[r.idx]
			partner = partners.get(r.idx)
			if partner:
				freed = carried[partner.idx]
				used.add(freed.name)
				put(freed.name, src_slot, freed.container_type)
				continue
			blank = None
			if _receiver_uses_blank_slots():
				ctype = _ctype(src_slot.container_type)
				blank = next(
					(
						s
						for s in _booking_slots(dst)
						if not s.container_number and s.name not in used and _ctype(s.container_type) == ctype
					),
					None,
				)
			if blank:
				used.add(blank.name)
				remember(blank)
				put(blank.name, src_slot)
				continue
			new_row = frappe.get_doc(
				{
					"doctype": BOOKING_CONTAINER_DT,
					"parent": dst,
					"parenttype": BOOKING_DT,
					"parentfield": BOOKING_CONTAINER_FIELD,
					"idx": _next_slot_idx(dst),
					f: src_slot.container_number,
					"container_type": src_slot.container_type,
					"container_seal": src_slot.container_seal,
					"container_weight": src_slot.container_weight,
				}
			)
			new_row.insert(ignore_permissions=True, ignore_mandatory=True)
			used.add(new_row.name)
			added[dst] += 1
			snapshot["slots_created"].append(new_row.name)
			snapshot["slots_filled"].append({"name": new_row.name, "container_number": src_slot.container_number})

		# 3. custom_container_qty: rows added - rows deleted. The change that was really applied is stored
		#    so cancel can give it back exactly.
		applied = {}
		for booking, delta in _qty_deltas(removed, added).items():
			change = _bump_container_qty(booking, delta)
			if change:
				applied[booking] = change
		snapshot["qty_added"] = dict(added)
		snapshot["qty_delta"] = applied
		snapshot["slots_prior"] = list(priors.values())

	def _repoint_waybills(self, plan, snapshot):
		header_cache = {}
		for wb in plan.waybills.values():
			if wb.to_booking not in header_cache:
				header_cache[wb.to_booking] = _header_updates(wb.to_booking)
			new = dict(header_cache[wb.to_booking])
			new["booking_number"] = wb.to_booking

			old_fields = ["booking_number", "invoicing_status", *[k for k in new if k != "booking_number"]]
			old = frappe.db.get_value(WAYBILL_DT, wb.name, list(dict.fromkeys(old_fields)), as_dict=True)

			has_damage = any(_norm(r.activity).startswith("DAMAGE") for r in wb.routes)
			status = _invoicing_status_after_move(
				old.invoicing_status, has_damage, _booking_project(wb.from_booking), new.get("project")
			)
			if status != old.invoicing_status:
				new["invoicing_status"] = status

			frappe.db.set_value(WAYBILL_DT, wb.name, new, update_modified=False)
			snapshot["waybills"].append({"name": wb.name, "to_booking": wb.to_booking, "old": dict(old)})

			# Route rows: selected route (route, activity, loading, off-loading) and re-priced revenue / lolo.
			# Trip money / diesel rates always stay (the row is locked to this transfer), so expenses are not re-created.
			by_name = {r.name: r for r in wb.routes}
			lock = _has_lock_field()
			route_notes = []
			for p in wb.pricing:
				old_row = by_name[p["name"]]
				snap = {"name": p["name"], "revenue": old_row.revenue, "lolo": old_row.lolo}
				values = {}
				if "revenue" in p:
					values["revenue"] = p["revenue"]
					values["lolo"] = p["lolo"]
				if p.get("route"):
					snap["route"] = {k: old_row.get(k) for k in ROUTE_FIELDS}
					values.update(p["route"])
					rates = {k: old_row.get(k) for k in (*DIESEL_FIELDS, TRIP_FIELD)}
					if lock:
						rates[LOCK_FIELD] = old_row.get(LOCK_FIELD)
					snap["rates"] = rates
				if lock and p.get("route"):
					values[LOCK_FIELD] = self.name if p.get("lock") else None
				if p.get("route"):
					route_notes.append(f"{_wb_route_label(old_row)} -> {_route_dict_label(p['route'])}")
				snapshot["routes"].append(snap)
				if values:
					frappe.db.set_value(WAYBILL_ROUTE_DT, p["name"], values, update_modified=False)

			frappe.get_doc(WAYBILL_DT, wb.name).add_comment(
				"Info", _("Moved from {0} to {1} by {2}").format(wb.from_booking, wb.to_booking, self.name)
			)
			change = plan.vehicle_changes.get(wb.name)
			wb.log_values = dict(
				containers=", ".join(wb.containers or []),
				swapped_with=self._swap_partner_text(wb, plan),
				from_booking=wb.from_booking,
				to_booking=wb.to_booking,
				route_change="\n".join(route_notes),
				vehicle_change=(
					_("Vehicle {0} -> {1}, driver {2} -> {3}").format(
						wb.vehicle or "-", change.vehicle or "-", wb.driver or "-", change.driver or "-"
					)
					if change
					else ""
				),
				diesel_trip_note=_("Diesel {0}, trip money {1} kept").format(
					_money(sum(flt(r.diesel_amount) for r in wb.routes)), _money(sum(flt(r.trip_amount) for r in wb.routes))
				),
			)
			if not wb.get("recreate"):
				_log_waybill(self, wb.name, "Moved", **wb.log_values)

	def _swap_partner_text(self, wb, plan):
		"""Swap: the containers (and their waybills) this waybill's containers were swapped with."""
		if self.transfer_type != "Swap" or not wb.pair_no:
			return ""
		other = R2S if wb.direction == S2R else S2R
		containers = [r.container_number for r in self.containers or [] if r.direction == other and cint(r.pair_no) == wb.pair_no]
		waybills = [w.name for w in plan.waybills.values() if w.direction == other and w.pair_no == wb.pair_no]
		text = ", ".join(containers)
		if waybills:
			text += " (" + _("waybill {0}").format(", ".join(waybills)) + ")"
		return text

	def _apply_fleet_changes(self, plan, snapshot):
		"""Vehicle / driver changes and new diesel / trip amounts.

		Submitted waybills are saved through Project Waybill (before_update_after_submit and
		on_update_after_submit): totals are re-summed from the route rows, the truck assignment is looked up
		again, and unpaid diesel / trip money expenses are cancelled and re-created for the new vehicle or
		amount. All waybills of this transfer are excluded from the 'vehicle on another open waybill' check,
		so two waybills can swap vehicles. Draft waybills only get the new values (expenses come later)."""
		exclude = list(plan.waybills)
		for wb in plan.waybills.values():
			change = plan.vehicle_changes.get(wb.name)
			if not change:
				continue
			cur = frappe.db.get_value(
				WAYBILL_DT, wb.name, ["vehicle", "driver", "truck_driver_assign", "docstatus"], as_dict=True
			)
			entry = {
				"name": wb.name,
				"old": {"vehicle": cur.vehicle, "driver": cur.driver, "truck_driver_assign": cur.truck_driver_assign},
				"diesel": bool(change.vehicle_changed),
				"trip": True,
				"saved": 0,
			}
			if cint(cur.docstatus) == 1:
				doc = frappe.get_doc(WAYBILL_DT, wb.name)
				if change:
					doc.vehicle = change.vehicle
					doc.driver = change.driver
					if change.driver_changed and doc.meta.has_field("driver_name"):
						doc.driver_name = _driver_name(change.driver)
				doc.flags.transfer_exclude_way_bills = exclude
				doc.flags.from_container_transfer = self.name
				doc.flags.ignore_permissions = True
				doc.save()
				entry["saved"] = 1
				if change:
					doc.add_comment(
						"Info",
						_("Vehicle {0} / driver {1} set by {2}").format(change.vehicle or "-", change.driver or "-", self.name),
					)
			else:
				values = _route_totals(wb.name)
				if change:
					values.update({"vehicle": change.vehicle, "driver": change.driver})
					if change.driver_changed and frappe.get_meta(WAYBILL_DT).has_field("driver_name"):
						values["driver_name"] = _driver_name(change.driver)
				if values:
					frappe.db.set_value(WAYBILL_DT, wb.name, values, update_modified=False)
			snapshot["fleet"].append(entry)

	def _recreate_waybills(self, plan, snapshot):
		"""Cancel each moved submitted waybill and submit a copy on the receiver booking.

		The copy is made from the moved waybill (receiver booking, header, routes, vehicle already applied),
		so it keeps the status, diesel cost, trip money and adjustment rows. Every record that links to the
		old waybill (diesel expenses, trip money claims, ...) is pointed at the copy first, so no expense is
		cancelled or re-created and nothing is posted to PetroApp. The old waybill is put back to its values
		from before the transfer and cancelled with reason 'Container Transfer'.
		Returns {old name: new name}."""
		pairs = {}
		targets = [wb for wb in plan.waybills.values() if wb.get("recreate")]
		if not targets:
			return pairs
		snapshot["recreated"] = []
		exclude = list(plan.waybills)
		for wb in targets:
			old = frappe.get_doc(WAYBILL_DT, wb.name)
			meta = frappe.get_meta(WAYBILL_DT)
			carried = {f: old.get(f) for f in CARRIED_WAYBILL_FIELDS if meta.has_field(f)}
			new = self._copy_waybill(old)
			new.flags.transfer_exclude_way_bills = [*exclude, new.name]
			exclude.append(new.name)
			new.insert()

			relinked = _relink_waybill(old.name, new.name)
			self._restore_waybill_before_cancel(old.name, snapshot)

			old = frappe.get_doc(WAYBILL_DT, wb.name)
			old.cancel_reason = TRANSFER_CANCEL_REASON
			old.cancel_reason_detail = _("Transferred to {0} by {1}").format(new.name, self.name)
			old.db_set("transferred_to", new.name, update_modified=False)
			old.flags.from_container_transfer = self.name
			old.flags.ignore_permissions = True
			# the transfer itself (Vehicle Changes row) still links the old waybill
			old.ignore_linked_doctypes = (DOCTYPE,)
			old.cancel()

			new = frappe.get_doc(WAYBILL_DT, new.name)
			new.flags.from_container_transfer = self.name
			new.flags.skip_expense_adjustment = True
			new.flags.ignore_permissions = True
			new.flags.transfer_exclude_way_bills = exclude
			new.submit()
			self._carry_status(carried, new.name)

			_log_waybill(
				self, old.name, "Cancelled By Transfer", source_waybill=new.name,
				containers=", ".join(wb.containers or []), swapped_with=(wb.get("log_values") or {}).get("swapped_with"),
				from_booking=wb.from_booking, to_booking=wb.to_booking,
				diesel_trip_note=_("Expenses now on {0}: {1}").format(new.name, ", ".join(relinked) or "-"),
			)
			_log_waybill(self, new.name, "Recreated From", source_waybill=old.name, **(wb.get("log_values") or {}))
			old.add_comment("Info", _("Cancelled by {0}; recreated as {1}").format(self.name, new.name))
			new.add_comment("Info", _("Recreated from {0} by {1}").format(old.name, self.name))
			snapshot["recreated"].append({"old": old.name, "new": new.name, "relinked": relinked})
			pairs[old.name] = new.name
		return pairs

	def _copy_waybill(self, old):
		new = frappe.copy_doc(old)
		new.posting_date = old.posting_date
		new.sales_invoice = None
		new.transferred_from = old.name
		new.petroapp_diesel_blocked = 1
		# the log starts again on the copy; the history stays on the cancelled waybill
		new.set(WAYBILL_LOG_FIELD, [])
		# adjustment rows are no_copy; they point at the same expenses, which move to the copy
		for table in ("diesel_adjustments", "trip_money_adjustments"):
			if new.meta.has_field(table):
				new.set(table, [])
				for row in old.get(table) or []:
					values = row.as_dict(no_default_fields=True)
					new.append(table, values)
		# diesel never changes: lock every route row to this transfer
		if _has_lock_field():
			for row in new.get("route_details") or []:
				row.set(LOCK_FIELD, self.name)
		new.flags.from_container_transfer = self.name
		new.flags.skip_expense_adjustment = True
		new.flags.ignore_permissions = True
		return new

	def _restore_waybill_before_cancel(self, name, snapshot):
		"""Put the old waybill's booking, header, routes, vehicle and driver back to their values from
		before the transfer, so the cancelled waybill shows where it was."""
		for w in snapshot.get("waybills", []):
			if w["name"] == name:
				frappe.db.set_value(WAYBILL_DT, name, w["old"], update_modified=False)
		rows = set(frappe.get_all(WAYBILL_ROUTE_DT, filters={"parent": name, "parenttype": WAYBILL_DT}, pluck="name"))
		for r in snapshot.get("routes", []):
			if r["name"] in rows:
				values = {"revenue": r["revenue"], "lolo": r["lolo"]}
				values.update(r.get("route") or {})
				values.update(r.get("rates") or {})
				frappe.db.set_value(WAYBILL_ROUTE_DT, r["name"], values, update_modified=False)
		for fl in snapshot.get("fleet", []):
			if fl["name"] == name:
				frappe.db.set_value(WAYBILL_DT, name, fl["old"], update_modified=False)

	def _carry_status(self, carried, new_name):
		"""The copy is submitted as Create; give it the old waybill's status, status times and PetroApp state,
		then sync the vehicle / driver allocation for that status."""
		frappe.db.set_value(WAYBILL_DT, new_name, carried, update_modified=False)
		sync_trip_allocation_for_way_bill(frappe.get_doc(WAYBILL_DT, new_name))

	def _reverse_fleet_changes(self, snap):
		"""Cancel: put the old vehicle / driver back and re-create expenses from the restored route rows."""
		exclude = [w["name"] for w in snap.get("waybills", [])]
		for fl in reversed(snap.get("fleet", [])):
			old = fl.get("old") or {}
			if fl.get("saved"):
				doc = frappe.get_doc(WAYBILL_DT, fl["name"])
				if doc.docstatus != 1:
					continue
				if (doc.driver or "") != (old.get("driver") or "") and doc.meta.has_field("driver_name"):
					doc.driver_name = _driver_name(old.get("driver"))
				doc.vehicle = old.get("vehicle")
				doc.driver = old.get("driver")
				doc.flags.transfer_exclude_way_bills = exclude
				doc.flags.from_container_transfer = self.name
				doc.flags.ignore_permissions = True
				doc.save()
			else:
				values = _route_totals(fl["name"])
				values.update({"vehicle": old.get("vehicle"), "driver": old.get("driver")})
				if frappe.get_meta(WAYBILL_DT).has_field("driver_name"):
					values["driver_name"] = _driver_name(old.get("driver"))
				frappe.db.set_value(WAYBILL_DT, fl["name"], values, update_modified=False)

	# ----- misc -------------------------------------------------------------
	def _snapshot(self):
		return json.loads(self.transfer_snapshot or "{}")

	@frappe.whitelist()
	def get_route_mapping_data(self):
		"""Data for the route selection: waybill routes that can get a receiver route (the ones not on the
		receiver booking, and with 'Allow Route Change' every route row) and the
		destination booking routes to pick from."""
		self._autopair()
		res = self._analyse()
		cfg = _settings()
		current = {m.waybill_route: m.to_route_row for m in (self.get("route_mapping") or []) if m.to_route_row}
		route_swap = cint(cfg.route_swap)
		items = [m for m in res.route_rows.values() if m.mismatch or route_swap]
		if not cfg.diff_routes:
			items = [m for m in items if not m.mismatch]
		destinations = sorted({m.dst for m in items})
		return {
			"enabled": cint(cfg.diff_routes or route_swap),
			"route_swap": cint(route_swap),
			"items": [
				{
					"waybill": m.waybill, "row": m.row, "text": m.text, "dst": m.dst,
					"selected": current.get(m.row), "route_name": m.route_name,
					"activity": m.activity, "loading": m.loading, "off_loading": m.off_loading,
					"mismatch": cint(m.mismatch), "old_diesel": m.old_diesel, "new_diesel": m.new_diesel,
					"old_trip": m.old_trip, "new_trip": m.new_trip,
				}
				for m in items
			],
			"routes": {
				b: [
					{
						"name": r.name, "label": _route_label(r), "route_name": r.route_name,
						"activity": r.activity, "loading": r.loading, "off_loading": r.off_loading,
					}
					for r in _booking_routes(b)
				]
				for b in destinations
			},
		}

	@frappe.whitelist()
	def get_vehicle_rows(self, swap_pairs=0):
		"""Waybills of this transfer for the Vehicle Changes table. With swap_pairs, the two waybills of each
		Swap pair (one on each side) get each other's vehicle and driver."""
		self._autopair()
		res = self._analyse()
		waybills = [w for w in res.waybills.values() if not w.outsource]
		new = {}
		skipped = 0
		if cint(swap_pairs):
			pairs = defaultdict(lambda: {S2R: [], R2S: []})
			for w in waybills:
				if w.pair_no:
					pairs[w.pair_no][w.direction].append(w)
			for p in pairs.values():
				if len(p[S2R]) != 1 or len(p[R2S]) != 1:
					skipped += 1
					continue
				a, b = p[S2R][0], p[R2S][0]
				new[a.name] = {"new_vehicle": b.vehicle, "new_driver": b.driver}
				new[b.name] = {"new_vehicle": a.vehicle, "new_driver": a.driver}
		return {
			"enabled": cint(_settings().vehicle_swap),
			"skipped": skipped,
			"rows": [
				{
					"waybill": w.name, "pair_no": w.pair_no, "waybill_status": w.status,
					"current_vehicle": w.vehicle, "current_driver": w.driver,
					**new.get(w.name, {}),
				}
				for w in waybills
			],
		}

	@frappe.whitelist()
	def get_impact(self):
		"""HTML for the 'Impact before submit' panel. Writes nothing."""
		self._autopair()
		res = self._analyse()
		h = []
		if res.errors:
			h.append("<div class='text-danger'><b>" + _("Blocked") + "</b><ul>")
			h += [f"<li>{escape_html(e)}</li>" for e in res.errors]
			h.append("</ul></div>")
		if res.warnings:
			h.append("<div class='text-warning'><b>" + _("Warnings") + "</b><ul>")
			h += [f"<li>{escape_html(w)}</li>" for w in res.warnings]
			h.append("</ul></div>")
		if res.route_changed:
			h.append("<p><span class='indicator-pill orange'>" + _("Route changed") + "</span></p>")
		if self.from_booking and self.to_booking:
			h.append(
				"<p>"
				+ _("Sender") + ": " + _link(BOOKING_DT, self.from_booking)
				+ " &rarr; "
				+ _("Receiver") + ": " + _link(BOOKING_DT, self.to_booking)
				+ "</p>"
			)
		h.append(
			"<p>"
			+ _("Waybills re-pointed: {0}. Route rows re-priced (revenue and lolo): {1}. Booking status and route flags are re-run.").format(
				len(res.waybills), res.repriced
			)
			+ " "
			+ _("Diesel cost and trip money always stay the same.")
			+ "</p>"
		)
		if res.waybills:
			h.append(
				"<table class='table table-bordered table-sm'><tr><th>" + _("Waybill") + "</th><th>" + _("From")
				+ "</th><th>" + _("To") + "</th><th>" + _("Status") + "</th><th>" + _("Containers")
				+ "</th><th>" + _("Route") + "</th><th>" + _("Diesel") + "</th><th>" + _("Trip Money")
				+ "</th><th>" + _("Vehicle / Driver") + "</th></tr>"
			)
			for w in res.waybills.values():
				changes, diesel, trip = [], [], []
				for m in res.route_rows.values():
					if m.waybill != w.name:
						continue
					if m.mapped:
						changes.append(f"{escape_html(m.text)} &rarr; {escape_html(m.to_text)}")
						diesel.append(
							_("{0} (kept)").format(_money(m.old_diesel))
							if flt(m.old_diesel) == flt(m.new_diesel)
							else f"{_money(m.old_diesel)} &rarr; {_money(m.new_diesel)}"
						)
						trip.append(
							_("{0} (kept)").format(_money(m.old_trip))
							if flt(m.old_trip) == flt(m.new_trip)
							else f"{_money(m.old_trip)} &rarr; {_money(m.new_trip)}"
						)
					elif m.mismatch:
						changes.append(f"{escape_html(m.text)} (" + _("unchanged") + ")")
				vc = res.vehicle_changes.get(w.name)
				fleet = f"{escape_html(w.vehicle or '-')} / {escape_html(w.driver or '-')}"
				if vc:
					fleet += f" &rarr; <b>{escape_html(vc.vehicle or '-')} / {escape_html(vc.driver or '-')}</b>"
				h.append(
					f"<tr><td>{_link(WAYBILL_DT, w.name)}</td>"
					f"<td>{_link(BOOKING_DT, w.from_booking)}</td>"
					f"<td>{_link(BOOKING_DT, w.to_booking)}</td>"
					f"<td>{escape_html(w.status or '')}</td><td>{escape_html(', '.join(w.containers))}</td>"
					f"<td>{'<br>'.join(changes)}</td><td>{'<br>'.join(diesel)}</td><td>{'<br>'.join(trip)}</td>"
					f"<td>{fleet}</td></tr>"
				)
			h.append("</table>")
		if res.counts:
			h.append(
				"<p>"
				+ _("Receiver: {0} of {1} present, {2} free, {3} new row(s) will be added").format(
					res.counts.get("to_present", 0),
					res.counts.get("to_booked", 0),
					res.counts.get("to_free_slots", 0),
					res.counts.get("to_new_rows", 0),
				)
				+ "</p>"
			)
		for b, d in (res.qty_delta or {}).items():
			h.append("<p>" + _("Container qty of {0}: {1}").format(_link(BOOKING_DT, b), f"{d:+d}") + "</p>")
		return "".join(h)

	# ----- details after submit ---------------------------------------------
	def _booking_card(self, label, booking, snap):
		"""One booking card for the 'Transfer details' panel (current state of the booking)."""
		bk = frappe.db.get_value(BOOKING_DT, booking, ["customer", "custom_shipping_line"], as_dict=True) or frappe._dict()
		project = _booking_project(booking)
		slots = _booking_slots(booking)
		present = sum(1 for s in slots if s.container_number)
		moved_out = [r.container_number for r in (self.containers or []) if self._src_dst(r)[0] == booking]
		moved_in = [r.container_number for r in (self.containers or []) if self._src_dst(r)[1] == booking]

		lines = [
			(_("Customer"), escape_html(bk.customer or "-")),
			(_("Project"), _link("Project", project) if project else "-"),
			(_("Shipping Line"), escape_html(bk.custom_shipping_line or "-")),
		]
		op = _booking_operation_type(booking)
		if op:
			lines.append((_("Operation Type"), escape_html(op)))
		lines.append((_("Containers"), _("{0} of {1} booked").format(present, len(slots))))
		if frappe.get_meta(BOOKING_DT).has_field(BOOKING_QTY_FIELD):
			lines.append((_("Container Qty"), str(cint(frappe.db.get_value(BOOKING_DT, booking, BOOKING_QTY_FIELD)))))
		qty_change = cint((snap.get("qty_delta") or {}).get(booking))
		if qty_change:
			lines.append((_("Container qty change"), f"{qty_change:+d}"))
		added = cint((snap.get("qty_added") or {}).get(booking))
		if added:
			lines.append((_("Rows added by this transfer"), str(added)))
		lines.append((_("Containers out"), escape_html(", ".join(moved_out)) or "-"))
		lines.append((_("Containers in"), escape_html(", ".join(moved_in)) or "-"))

		body = "".join(
			f"<div style='display:flex;gap:8px;padding:2px 0'><span class='text-muted' style='min-width:150px'>{k}</span><span>{v}</span></div>"
			for k, v in lines
		)
		return (
			"<div style='flex:1;min-width:280px;border:1px solid var(--border-color);border-radius:8px;padding:12px 14px'>"
			f"<div style='margin-bottom:6px'><b>{label}</b>: {_link(BOOKING_DT, booking)}</div>{body}</div>"
		)

	@frappe.whitelist()
	def get_submitted_details(self):
		"""HTML for the 'Transfer details' panel on a submitted or cancelled transfer. Writes nothing."""
		snap = self._snapshot()
		h = []
		if self.docstatus == 2:
			h.append(
				"<p class='text-muted'>" + _("This transfer is cancelled. The changes below were reversed.") + "</p>"
			)

		# 1. bookings
		h.append("<div style='display:flex;gap:12px;flex-wrap:wrap;margin-bottom:14px'>")
		h.append(self._booking_card(_("Sender"), self.from_booking, snap))
		h.append(self._booking_card(_("Receiver"), self.to_booking, snap))
		h.append("</div>")

		# 2. containers
		h.append("<p><b>" + _("Containers") + "</b></p>")
		h.append(
			"<div style='overflow-x:auto'><table class='table table-bordered table-sm'><tr><th>#</th><th>" + _("Direction")
			+ "</th><th>" + _("Container") + "</th><th>" + _("Type") + "</th><th>" + _("F/E")
			+ "</th><th>" + _("Waybills") + "</th></tr>"
		)
		for r in self.containers or []:
			wbs = ", ".join(_link(WAYBILL_DT, w.strip()) for w in (r.waybills or "").split(",") if w.strip())
			h.append(
				f"<tr><td>{r.idx}</td><td>{escape_html(r.direction or '')}</td><td>{escape_html(r.container_number or '')}</td>"
				f"<td>{escape_html(r.container_type or '')}</td><td>{escape_html(r.full_empty or '')}</td><td>{wbs or '-'}</td></tr>"
			)
		h.append("</table></div>")

		# 3. waybills (from the snapshot written on submit)
		route_rows = defaultdict(list)
		for r in snap.get("routes", []):
			cur = frappe.db.get_value(
				WAYBILL_ROUTE_DT,
				r["name"],
				["parent", "revenue", "lolo", "route_master", "route_name", "activity", "loading", "off_loading"],
				as_dict=True,
			)
			if cur:
				route_rows[cur.parent].append((r, cur))

		# waybills cancelled and recreated on the receiver ('Cancel Current Waybill and Recreate on Receiver')
		recreated = {p["old"]: p["new"] for p in snap.get("recreated") or []}
		if recreated:
			h.append(
				"<div class='alert alert-info' style='margin-bottom:10px'>" + _("Cancelled and recreated waybills: {0}").format(
					", ".join(f"{_link(WAYBILL_DT, o)} &rarr; {_link(WAYBILL_DT, n)}" for o, n in recreated.items())
				) + "</div>"
			)
			for old_name, new_name in recreated.items():
				# the old waybill's rows were put back before it was cancelled; the copy holds the new values
				new_rows = {
					r.idx: r
					for r in frappe.get_all(
						WAYBILL_ROUTE_DT,
						filters={"parent": new_name, "parenttype": WAYBILL_DT},
						fields=["idx", "revenue", "lolo", "route_master", "route_name", "activity", "loading", "off_loading"],
					)
				}
				rows = []
				for snap_row, cur in route_rows.get(old_name, []):
					idx = frappe.db.get_value(WAYBILL_ROUTE_DT, snap_row["name"], "idx")
					if idx in new_rows:
						rows.append((snap_row, new_rows[idx]))
				route_rows[old_name] = rows

		h.append("<p><b>" + _("Waybills") + "</b></p>")
		waybills = snap.get("waybills", [])
		if not waybills:
			h.append("<p class='text-muted'>" + _("No waybills were affected by this transfer.") + "</p>")
		else:
			h.append(
				"<div style='overflow-x:auto'><table class='table table-bordered table-sm'><tr><th>" + _("Waybill")
				+ "</th><th>" + _("Status") + "</th><th>" + _("From Booking") + "</th><th>" + _("To Booking")
				+ "</th><th>" + _("Containers") + "</th><th>" + _("Route") + "</th><th>" + _("Revenue")
				+ "</th><th>" + _("Lolo") + "</th><th>" + _("New Waybill") + "</th></tr>"
			)
			for w in waybills:
				status = frappe.db.get_value(WAYBILL_DT, w["name"], "status") or ""
				old_booking = (w.get("old") or {}).get("booking_number")
				changes, old_rev, new_rev, old_lolo, new_lolo = [], 0, 0, 0, 0
				for snap_row, cur in route_rows.get(w["name"], []):
					old_rev += flt(snap_row.get("revenue"))
					new_rev += flt(cur.revenue)
					old_lolo += flt(snap_row.get("lolo"))
					new_lolo += flt(cur.lolo)
					if snap_row.get("route"):
						changes.append(
							f"{escape_html(_route_dict_label(snap_row['route']))} &rarr; {escape_html(_route_dict_label(cur))}"
						)
				has_rows = bool(route_rows.get(w["name"]))
				rev = f"{_money(old_rev)} &rarr; {_money(new_rev)}" if has_rows else "-"
				lolo = f"{_money(old_lolo)} &rarr; {_money(new_lolo)}" if has_rows else "-"
				h.append(
					f"<tr><td>{_link(WAYBILL_DT, w['name'])}</td><td>{escape_html(status)}</td>"
					f"<td>{_link(BOOKING_DT, old_booking)}</td><td>{_link(BOOKING_DT, w['to_booking'])}</td>"
					f"<td>{escape_html(', '.join(_waybill_containers(w['name'])))}</td>"
					f"<td>{'<br>'.join(changes) or '-'}</td><td>{rev}</td><td>{lolo}</td>"
					f"<td>{_link(WAYBILL_DT, recreated[w['name']]) if w['name'] in recreated else '-'}</td></tr>"
				)
			h.append("</table></div>")

		# 4. vehicle / driver changes and re-created expenses (from the snapshot)
		fleet = snap.get("fleet", [])
		if fleet:
			h.append("<p><b>" + _("Vehicle and expense changes") + "</b></p>")
			h.append(
				"<div style='overflow-x:auto'><table class='table table-bordered table-sm'><tr><th>" + _("Waybill")
				+ "</th><th>" + _("Before") + "</th><th>" + _("Now") + "</th><th>" + _("Expenses re-created")
				+ "</th></tr>"
			)
			for fl in fleet:
				cur = frappe.db.get_value(WAYBILL_DT, fl["name"], ["vehicle", "driver"], as_dict=True) or frappe._dict()
				old = fl.get("old") or {}
				kinds = [k for k, on in ((_("Diesel"), fl.get("diesel")), (_("Trip money"), fl.get("trip"))) if on]
				h.append(
					f"<tr><td>{_link(WAYBILL_DT, fl['name'])}</td>"
					f"<td>{escape_html(old.get('vehicle') or '-')} / {escape_html(old.get('driver') or '-')}</td>"
					f"<td>{escape_html(cur.vehicle or '-')} / {escape_html(cur.driver or '-')}</td>"
					f"<td>{escape_html(', '.join(kinds)) if fl.get('saved') else _('No (draft waybill)')}</td></tr>"
				)
			h.append("</table></div>")
		return "".join(h)


# ---------------------------------------------------------------------------
# Whitelisted helpers for the form script
# ---------------------------------------------------------------------------
@frappe.whitelist()
def get_transfer_options():
	cfg = _settings()
	return {
		"move": cfg.move,
		"swap": cfg.swap,
		"diff_routes": cfg.diff_routes,
		"route_swap": cfg.route_swap,
		"vehicle_swap": cfg.vehicle_swap,
		"diff_projects": cfg.diff_projects,
		"diff_op_types": cfg.diff_op_types,
	}


# ----- transfer log panels (booking and waybill) -----------------------------
# One stylesheet for both panels; desk CSS variables keep it right in light and dark mode.
TRANSFER_LOG_CSS = """
<style>
.ct-log { display: flex; flex-direction: column; gap: 10px; }
.ct-log-title { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; flex-wrap: wrap; }
.ct-log-title b { font-size: 13px; }
.ct-log-title span { font-size: 11px; color: var(--text-muted); }
.ct-card { border: 1px solid var(--border-color); border-radius: 10px; background: var(--card-bg); padding: 12px 14px; }
.ct-card.ct-cancelled { opacity: .75; }
.ct-card.ct-cancelled .ct-card-name { text-decoration: line-through; }
.ct-card-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding-bottom: 10px;
	margin-bottom: 10px; border-bottom: 1px solid var(--border-color); }
.ct-card-head .ct-card-name { font-weight: 600; font-size: 13px; }
.ct-card-head .ct-date { font-size: 12px; color: var(--text-muted); }
.ct-card-head .ct-right { margin-left: auto; font-size: 12px; }
.ct-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px 18px; }
.ct-kv > span { display: block; font-size: 10.5px; text-transform: uppercase; letter-spacing: .03em;
	color: var(--text-muted); margin-bottom: 2px; }
.ct-kv > div { font-size: 12.5px; line-height: 1.5; overflow-wrap: anywhere; }
.ct-kv.ct-wide { grid-column: 1 / -1; }
.ct-log a { color: var(--primary); font-weight: 500; }
.ct-muted { color: var(--text-muted); }
.ct-pill { display: inline-block; padding: 2px 9px; border-radius: 999px; font-size: 11px; font-weight: 600;
	white-space: nowrap; }
.ct-green { background: var(--bg-green); color: var(--text-on-green); }
.ct-red { background: var(--bg-red); color: var(--text-on-red); }
.ct-orange { background: var(--bg-orange); color: var(--text-on-orange); }
.ct-blue { background: var(--bg-blue); color: var(--text-on-blue); }
.ct-purple { background: var(--bg-purple); color: var(--text-on-purple); }
.ct-gray { background: var(--bg-gray); color: var(--text-on-gray); }
.ct-plus { color: var(--green-600, #16a34a); font-weight: 600; }
.ct-minus { color: var(--red-600, #dc2626); font-weight: 600; }
.ct-arrow { color: var(--text-muted); margin: 0 4px; }
.ct-log-empty { padding: 18px; text-align: center; color: var(--text-muted); border: 1px dashed var(--border-color);
	border-radius: 10px; }
@media (max-width: 767px) { .ct-grid { grid-template-columns: minmax(0, 1fr); } }
</style>
"""
_STATUS_PILL = {0: ("Draft", "ct-gray"), 1: ("Submitted", "ct-green"), 2: ("Cancelled", "ct-red")}
_ACTION_PILL = {
	"Moved": "ct-blue",
	"Recreated From": "ct-purple",
	"Cancelled By Transfer": "ct-orange",
	"Transfer Cancelled": "ct-gray",
}
_DASH = "<span class='ct-muted'>-</span>"


def _pill(text, cls):
	return f"<span class='ct-pill {cls}'>{escape_html(text)}</span>" if text else ""


def _log_text(value):
	"""Escaped text; 'old -> new' gets an arrow and line breaks are kept."""
	if not value:
		return _DASH
	return escape_html(value).replace(" -&gt; ", " <span class='ct-arrow'>&rarr;</span> ").replace("\n", "<br>")


def _log_date(value):
	return f"<span class='ct-date'>{escape_html(formatdate(value))}</span>" if value else ""


def _log_card(head, items, cancelled=False, right=""):
	"""head: list of HTML bits for the header line; items: [(label, html, wide)]."""
	grid = "".join(
		f"<div class='ct-kv{' ct-wide' if wide else ''}'><span>{escape_html(label)}</span><div>{value or _DASH}</div></div>"
		for label, value, wide in items
	)
	right = f"<span class='ct-right'>{right}</span>" if right else ""
	return (
		f"<div class='ct-card{' ct-cancelled' if cancelled else ''}'>"
		f"<div class='ct-card-head'>{''.join(b for b in head if b)}{right}</div><div class='ct-grid'>{grid}</div></div>"
	)


def _log_panel(title, subtitle, cards, empty):
	if not cards:
		return TRANSFER_LOG_CSS + f"<div class='ct-log-empty'>{escape_html(empty)}</div>"
	return (
		TRANSFER_LOG_CSS
		+ f"<div class='ct-log'><div class='ct-log-title'><b>{escape_html(title)}</b><span>{escape_html(subtitle)}</span></div>"
		+ "".join(cards)
		+ "</div>"
	)


def _transfer_link(name):
	return f"<span class='ct-card-name'>{_link(DOCTYPE, name)}</span>" if name else ""


def get_waybill_transfer_summary(waybills):
	"""{waybill: text} from each waybill's Container Transfer Log, newest first, for reports:
	'CT-.. Moved: SAL-ORD-A -> SAL-ORD-B (reason)'; a cancelled transfer is marked."""
	if not waybills:
		return {}
	rows = frappe.db.sql(
		f"""
		select lg.parent, lg.container_transfer, lg.action, lg.from_booking, lg.to_booking, lg.source_waybill,
			ct.docstatus, ct.reason
		from `tab{WAYBILL_LOG_DT}` lg
		left join `tab{DOCTYPE}` ct on ct.name = lg.container_transfer
		where lg.parent in %(wbs)s and lg.parenttype = %(dt)s and lg.parentfield = %(field)s
		order by lg.idx desc
		""",
		{"wbs": tuple(waybills), "dt": WAYBILL_DT, "field": WAYBILL_LOG_FIELD},
		as_dict=True,
	)
	out = defaultdict(list)
	for r in rows:
		text = f"{r.container_transfer} {r.action}: {r.from_booking or '-'} -> {r.to_booking or '-'}"
		if r.source_waybill:
			text += f" [{r.source_waybill}]"
		if r.docstatus == 2:
			text += " " + _("(transfer cancelled)")
		if r.reason:
			text += f" ({r.reason})"
		out[r.parent].append(text)
	return {wb: "; ".join(texts) for wb, texts in out.items()}


def get_booking_container_transfers(booking):
	"""Containers that a submitted Container Transfer brought into or took out of a booking, latest first.
	Returns {"in": {container: info}, "out": {container: info}} with info = transfer, posting_date, reason,
	booking (the other booking)."""
	rows = frappe.db.sql(
		f"""
		select ct.name, ct.posting_date, ct.reason, ct.from_booking, ct.to_booking, ci.direction, ci.container_number
		from `tab{DOCTYPE}` ct
		inner join `tabFleeto Container Transfer Item` ci on ci.parent = ct.name and ci.parenttype = %(dt)s
		where ct.docstatus = 1 and (ct.from_booking = %(b)s or ct.to_booking = %(b)s)
		order by ct.posting_date desc, ct.creation desc
		""",
		{"dt": DOCTYPE, "b": booking},
		as_dict=True,
	)
	res = {"in": {}, "out": {}}
	for r in rows:
		src, dst = (r.from_booking, r.to_booking) if r.direction == S2R else (r.to_booking, r.from_booking)
		key, other = ("in", src) if dst == booking else ("out", dst)
		c = _norm(r.container_number)
		if c and c not in res[key]:
			res[key][c] = {"transfer": r.name, "posting_date": r.posting_date, "reason": r.reason, "booking": other}
	return res


@frappe.whitelist()
def get_waybill_transfer_log(waybill):
	"""HTML for the waybill's Container Transfer Log panel: its own log rows with each transfer's status."""
	frappe.has_permission(WAYBILL_DT, "read", waybill, throw=True)
	rows = frappe.get_all(
		WAYBILL_LOG_DT,
		filters={"parent": waybill, "parenttype": WAYBILL_DT, "parentfield": WAYBILL_LOG_FIELD},
		fields=[
			"container_transfer", "posting_date", "transfer_type", "action", "from_booking", "to_booking",
			"containers", "swapped_with", "route_change", "vehicle_change", "diesel_trip_note", "source_waybill",
		],
		order_by="idx desc",
	)
	names = list({r.container_transfer for r in rows if r.container_transfer})
	transfers = (
		{t.name: t for t in frappe.get_all(DOCTYPE, filters={"name": ["in", names]}, fields=["name", "docstatus", "reason"])}
		if names
		else {}
	)
	cards = []
	for r in rows:
		t = transfers.get(r.container_transfer) or frappe._dict()
		ds = t.docstatus
		label, cls = _STATUS_PILL.get(ds, ("", ""))
		old_new = (
			_("New waybill") if r.action == "Cancelled By Transfer" else _("Old waybill")
		) if r.source_waybill else _("Old / New Waybill")
		cards.append(
			_log_card(
				[
					_transfer_link(r.container_transfer),
					_log_date(r.posting_date),
					_pill(r.transfer_type, "ct-gray"),
					_pill(_(label) if label else "", cls),
					_pill(_(r.action) if r.action else "", _ACTION_PILL.get(r.action, "ct-gray")),
				],
				[
					(
						_("Bookings"),
						f"{_link(BOOKING_DT, r.from_booking) or _DASH} <span class='ct-arrow'>&rarr;</span> "
						f"{_link(BOOKING_DT, r.to_booking) or _DASH}",
						False,
					),
					(_("Containers"), _log_text(r.containers), False),
					(_("Swapped With"), _log_text(r.swapped_with), False),
					(old_new, _link(WAYBILL_DT, r.source_waybill), False),
					(_("Route Change"), _log_text(r.route_change), True),
					(_("Vehicle Change"), _log_text(r.vehicle_change), False),
					(_("Diesel / Trip Money"), _log_text(r.diesel_trip_note), False),
					(_("Reason"), _log_text(t.reason), True),
				],
				cancelled=ds == 2,
			)
		)
	return _log_panel(
		_("Container Transfer Log"),
		_("{0} entr(ies), newest first").format(len(rows)),
		cards,
		_("No container transfers"),
	)


@frappe.whitelist()
def get_booking_transfer_log(booking):
	"""HTML for the 'Container Transfer / Swapping Log' on a booking (Sales Order): every Container Transfer
	where this booking is the sender or the receiver, built from the transfers, their snapshots and the
	waybill log rows. Writes nothing."""
	frappe.has_permission(BOOKING_DT, "read", booking, throw=True)
	transfers = frappe.get_all(
		DOCTYPE,
		or_filters={"from_booking": booking, "to_booking": booking},
		fields=["name", "docstatus", "transfer_type", "posting_date", "from_booking", "to_booking", "transfer_snapshot", "reason"],
		order_by="creation desc",
	)
	cards = []
	for t in transfers:
		snap = json.loads(t.transfer_snapshot or "{}")
		sender = t.from_booking == booking
		other = t.to_booking if sender else t.from_booking
		items = frappe.get_all(
			"Fleeto Container Transfer Item",
			filters={"parent": t.name, "parenttype": DOCTYPE},
			fields=["direction", "container_number", "pair_no"],
			order_by="idx",
		)

		def label(i):
			pair = f" <span class='ct-muted'>#{cint(i.pair_no)}</span>" if t.transfer_type == "Swap" and cint(i.pair_no) else ""
			return escape_html(i.container_number or "") + pair

		out_dir, in_dir = (S2R, R2S) if sender else (R2S, S2R)
		outs = [label(i) for i in items if i.direction == out_dir]
		ins = [label(i) for i in items if i.direction == in_dir]

		recreated = {p["old"]: p["new"] for p in snap.get("recreated") or []}
		wbs = []
		for w in snap.get("waybills", []):
			left = (w.get("old") or {}).get("booking_number") == booking
			if not left and w.get("to_booking") != booking:
				continue
			text = (_("out") if left else _("in")) + f": {_link(WAYBILL_DT, w['name'])}"
			if w["name"] in recreated:
				text += " " + _("cancelled, new {0}").format(_link(WAYBILL_DT, recreated[w["name"]]))
			wbs.append(text)

		route_changes, vehicle_changes = [], []
		for lg in frappe.get_all(
			WAYBILL_LOG_DT,
			filters={"container_transfer": t.name, "action": ["in", ["Moved", "Recreated From"]]},
			fields=["parent", "route_change", "vehicle_change"],
		):
			if lg.route_change:
				route_changes.append(f"{_link(WAYBILL_DT, lg.parent)}: {_log_text(lg.route_change)}")
			if lg.vehicle_change:
				vehicle_changes.append(f"{_link(WAYBILL_DT, lg.parent)}: {_log_text(lg.vehicle_change)}")

		qty = cint((snap.get("qty_delta") or {}).get(booking))
		qty_html = ""
		if qty and t.docstatus == 1:
			qty_html = _("Qty") + f" <span class='{'ct-plus' if qty > 0 else 'ct-minus'}'>{'+' if qty > 0 else ''}{qty}</span>"
		label_s, cls_s = _STATUS_PILL.get(t.docstatus, ("", ""))
		cards.append(
			_log_card(
				[
					_transfer_link(t.name),
					_log_date(t.posting_date),
					_pill(t.transfer_type, "ct-gray"),
					_pill(_(label_s), cls_s),
					_pill(_("Sender") if sender else _("Receiver"), "ct-orange" if sender else "ct-blue"),
				],
				[
					(_("Other Booking"), _link(BOOKING_DT, other), False),
					(_("Waybills"), "<br>".join(wbs), False),
					(_("Containers Out"), ", ".join(outs), False),
					(_("Containers In"), ", ".join(ins), False),
					(_("Route Changes"), "<br>".join(route_changes), True),
					(_("Vehicle Changes"), "<br>".join(vehicle_changes), True),
					(_("Reason"), _log_text(t.reason), True),
				],
				cancelled=t.docstatus == 2,
				right=qty_html,
			)
		)
	return _log_panel(
		_("Container Transfer / Swapping Log"),
		_("{0} transfer(s) where this booking is the sender or the receiver, newest first").format(len(transfers)),
		cards,
		_("No container transfers"),
	)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def booking_link_query(doctype, txt, searchfield, start, page_len, filters):
	"""Search for the From / To Booking pickers. filters.other_booking is the booking picked on the other
	side: it is left out, and when Fleeto Settings does not allow a different project or operation type,
	only bookings with the same project / operation type are offered (each setting on its own).
	_analyse stays the real check."""
	from frappe.desk.reportview import build_match_conditions

	filters = frappe._dict(filters or {})
	other = filters.get("other_booking")
	meta = frappe.get_meta(BOOKING_DT)
	project_sql = "ifnull(nullif(so.custom_booking_project, ''), so.project)"
	conditions = ["so.docstatus < 2"]
	values = {"txt": f"%{txt or ''}%", "start": cint(start), "page_len": cint(page_len) or 20}

	search = ["so.name like %(txt)s", "so.customer like %(txt)s"]
	for f in ("customer_name", "custom_project_name", "custom_order_number_or_cro_number"):
		if meta.has_field(f):
			search.append(f"so.`{f}` like %(txt)s")
	conditions.append("(" + " or ".join(search) + ")")

	if other:
		conditions.append("so.name != %(other)s")
		values["other"] = other
		cfg = _settings()
		if not cfg.diff_projects:
			conditions.append(f"ifnull({project_sql}, '') = %(project)s")
			values["project"] = _booking_project(other) or ""
		if not cfg.diff_op_types and meta.has_field(BOOKING_OPERATION_FIELD):
			conditions.append(f"upper(trim(ifnull(so.`{BOOKING_OPERATION_FIELD}`, ''))) = %(op_type)s")
			values["op_type"] = _norm(_booking_operation_type(other))

	match = build_match_conditions(BOOKING_DT)
	if match:
		conditions.append(match.replace("`tabSales Order`", "so"))

	op_col = f"so.`{BOOKING_OPERATION_FIELD}`" if meta.has_field(BOOKING_OPERATION_FIELD) else "''"
	return frappe.db.sql(
		f"""
		select so.name, so.customer, {project_sql}, {op_col}
		from `tabSales Order` so
		where {" and ".join(conditions)}
		order by so.transaction_date desc, so.name desc
		limit %(start)s, %(page_len)s
		""",
		values,
	)


@frappe.whitelist()
def check_booking_routes(from_booking, to_booking):
	"""Called when a booking is selected. Returns {ok, message}; blocked when the bookings have
	different routes, projects or operation types and Fleeto Settings does not allow it."""
	if not (from_booking and to_booking):
		return {"ok": 1, "message": ""}
	for b in (from_booking, to_booking):
		frappe.has_permission(BOOKING_DT, "read", b, throw=True)
	cfg = _settings()
	msgs = _booking_block_messages(from_booking, to_booking, cfg)
	if not cfg.diff_routes:
		msgs.append(_route_block_message(from_booking, to_booking))
	msg = " ".join(m for m in msgs if m)
	return {"ok": 0 if msg else 1, "message": msg}


@frappe.whitelist()
def get_booking_summary(booking):
	frappe.has_permission(BOOKING_DT, "read", booking, throw=True)
	slots = _booking_slots(booking)
	last = _last_activities(booking)
	bk = frappe.db.get_value(BOOKING_DT, booking, ["customer", "custom_shipping_line"], as_dict=True) or {}

	containers = []
	for s in slots:
		if not s.container_number:
			continue
		la = last.get(_norm(s.container_number))
		containers.append(
			{
				"container_number": s.container_number,
				"container_type": s.container_type,
				"last_activity": la.activity if la else None,
				"activity_date": str(la.activity_date) if la and la.activity_date else None,
			}
		)
	return {
		"booked": len(slots),
		"present": len(containers),
		"free": sum(1 for s in slots if not s.container_number),
		"full_empty": _booking_full_empty(booking),
		"customer": bk.get("customer"),
		"project": _booking_project(booking),
		"shipping_line": bk.get("custom_shipping_line"),
		"containers": containers,
		"details": _booking_details(booking),
		"routes": [
			{
				"name": r.name,
				"route_name": r.route_name,
				"activity": r.activity,
				"loading": r.loading,
				"off_loading": r.off_loading,
			}
			for r in _booking_routes(booking)
		],
	}


# ---------------------------------------------------------------------------
# API for the 'container-transfer' page
# ---------------------------------------------------------------------------
def _transfer_values(data):
	"""Page payload -> field values of a Fleeto Container Transfer."""
	data = frappe.parse_json(data) or {}
	return {
		"doctype": DOCTYPE,
		"transfer_type": data.get("transfer_type") or "Move",
		"posting_date": data.get("posting_date"),
		"reason": data.get("reason"),
		"from_booking": data.get("from_booking"),
		"to_booking": data.get("to_booking"),
		"containers": [
			{"direction": c.get("direction"), "container_number": c.get("container_number")}
			for c in (data.get("containers") or [])
		],
		"route_mapping": [
			{"waybill_route": m.get("waybill_route"), "to_route_row": m.get("to_route_row")}
			for m in (data.get("route_mapping") or [])
		],
		"vehicle_changes": [
			{"waybill": v.get("waybill"), "new_vehicle": v.get("new_vehicle"), "new_driver": v.get("new_driver")}
			for v in (data.get("vehicle_changes") or [])
			if v.get("waybill") and (v.get("new_vehicle") or v.get("new_driver"))
		],
	}


def _impact_data(res):
	"""Structured impact for the page panel (same analysis as the form's Impact panel)."""
	return {
		"errors": [str(e) for e in res.errors],
		"warnings": [str(w) for w in res.warnings],
		"route_changed": bool(res.route_changed),
		"mapped": sum(1 for m in res.route_mismatches if m.mapped),
		"unmapped": sum(1 for m in res.route_mismatches if not m.mapped),
		"mismatches": [
			{"row": m.row, "waybill": m.waybill, "text": m.text, "mapped": bool(m.mapped)}
			for m in res.route_mismatches
		],
		"route_rows": [
			{
				"row": m.row, "waybill": m.waybill, "text": m.text, "to_text": m.to_text, "mapped": bool(m.mapped),
				"mismatch": bool(m.mismatch), "old_diesel": m.old_diesel, "new_diesel": m.new_diesel,
				"old_trip": m.old_trip, "new_trip": m.new_trip,
			}
			for m in res.route_rows.values()
		],
		"repriced": res.repriced,
		"waybills": [
			{
				"name": w.name,
				"from_booking": w.from_booking,
				"to_booking": w.to_booking,
				"status": w.status,
				"containers": w.containers,
				"vehicle": w.vehicle,
				"driver": w.driver,
				"outsource": w.outsource,
				"direction": w.direction,
				"pair_no": w.pair_no,
				"docstatus": w.docstatus,
			}
			for w in res.waybills.values()
		],
		"vehicle_changes": {
			name: {"vehicle": c.vehicle, "driver": c.driver} for name, c in (res.vehicle_changes or {}).items()
		},
		"counts": dict(res.counts),
		"new_rows": {b: n for b, n in res.new_rows.items() if n},
		"qty_delta": dict(res.qty_delta or {}),
	}


@frappe.whitelist()
def get_page_impact(data):
	"""Impact of an unsaved transfer. Writes nothing."""
	frappe.has_permission(DOCTYPE, "create", throw=True)
	doc = frappe.get_doc(_transfer_values(data))
	doc._autopair()
	return _impact_data(doc._analyse())


@frappe.whitelist()
def get_page_route_data(data):
	"""Data for the route selection card of the page."""
	frappe.has_permission(DOCTYPE, "create", throw=True)
	doc = frappe.get_doc(_transfer_values(data))
	return doc.get_route_mapping_data()


@frappe.whitelist()
def save_transfer(data, name=None, submit=0):
	"""Create a draft (or update the draft `name`) and optionally submit it."""
	values = _transfer_values(data)
	if name:
		doc = frappe.get_doc(DOCTYPE, name)
		if doc.docstatus != 0:
			frappe.throw(_("{0} is already submitted or cancelled.").format(name))
		doc.check_permission("write")
		doc.update({k: v for k, v in values.items() if k != "doctype"})
		doc.save()
	else:
		doc = frappe.get_doc(values)
		doc.insert()
	if cint(submit):
		doc.submit()
	return {"name": doc.name, "docstatus": doc.docstatus}