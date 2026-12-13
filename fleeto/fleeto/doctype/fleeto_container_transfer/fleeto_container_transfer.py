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
  * Incoming containers fill a blank slot of the same type on the receiving booking. If none is available,
    a new Booking Container row is added to that booking.
  * Sales Order custom_container_qty changes by the net effect per booking:
        new rows added to the booking  -  max(containers out - containers in, 0)
    so a Move lowers the sender by the number moved out, a new row raises the receiver, and a Swap
    leaves both unchanged. The change that was really applied is stored in the snapshot for cancel.
  * Container rows get F/E (full_empty) from the source booking's custom_operation_type when blank, and
    last_activity / activity_date from the latest waybill route activity of the container on its booking.
  * When 'Allow Transfer Between Different Routes' is on, waybill routes that are not on the receiver
    booking can be mapped (route_mapping table) to a route row of the receiver Sales Order. A mapped
    waybill route row takes the selected route, activity, loading and off-loading and is re-priced.
    Unmapped rows keep their current route.
  * on_submit stores a snapshot; cancel reverses from it (restores slots, deletes created rows,
    reverses custom_container_qty, restores old route values). The snapshot also feeds the
    'Transfer details' panel shown after submit.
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
from frappe.utils import cint, escape_html, flt

from fleeto.api.project_booking import SO_TO_WAYBILL_FIELD_MAP
from fleeto.api.project_route import get_project_route_billing_amounts
from fleeto.api.truck_driver_assign import get_way_bill_scope_from_project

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
	)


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


def _qty_deltas(outgoing, incoming, new_rows):
	"""custom_container_qty change per booking.

	outgoing / incoming / new_rows: {booking: count}.
	change = new rows added  -  max(containers out - containers in, 0)
	  Move: sender  -N          receiver  +new rows (0 when blank slots are used)
	  Swap: both 0 (out equals in, no new rows)
	"""
	deltas = {}
	for b in set(outgoing) | set(incoming) | set(new_rows):
		d = cint(new_rows.get(b)) - max(cint(outgoing.get(b)) - cint(incoming.get(b)), 0)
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
	return frappe.get_all(
		WAYBILL_ROUTE_DT,
		filters={"parent": waybill, "parenttype": WAYBILL_DT},
		fields=["name", "route_master", "route_name", "activity", "loading", "off_loading", "revenue", "lolo"],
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
	NOTE: Project Waybill.update_sales_order_route_details calls frappe.db.commit().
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
		}
		self._move_slots(snapshot)
		self._repoint_waybills(plan, snapshot)
		# store the snapshot BEFORE recalculation (recalculation commits)
		self.db_set("transfer_snapshot", json.dumps(snapshot, default=str), update_modified=False)
		_recalculate_bookings(
			{w.name: w.to_booking for w in plan.waybills.values()}, (self.from_booking, self.to_booking)
		)
		for b in (self.from_booking, self.to_booking):
			frappe.get_doc(BOOKING_DT, b).add_comment("Info", _("Container transfer {0}").format(self.name))

	def before_cancel(self):
		snap = self._snapshot()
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
		f = _container_no_field()
		for s in snap.get("slots_filled", []):
			if frappe.db.get_value(BOOKING_CONTAINER_DT, s["name"], f) != s["container_number"]:
				frappe.throw(
					_("Container slot for {0} changed after the transfer. Cannot reverse automatically.").format(
						s["container_number"]
					)
				)

	def on_cancel(self):
		snap = self._snapshot()
		f = _container_no_field()
		for w in snap.get("waybills", []):
			frappe.db.set_value(WAYBILL_DT, w["name"], w["old"], update_modified=False)
		for r in snap.get("routes", []):
			values = {"revenue": r["revenue"], "lolo": r["lolo"]}
			values.update(r.get("route") or {})  # old route, activity, loading, off-loading when a route was mapped
			frappe.db.set_value(WAYBILL_ROUTE_DT, r["name"], values, update_modified=False)
		# restore every pre-existing slot that was touched to its prior values
		for s in snap.get("slots_prior", []):
			frappe.db.set_value(
				BOOKING_CONTAINER_DT,
				s["name"],
				{f: s["container_number"], "container_seal": s["container_seal"], "container_weight": s["container_weight"]},
				update_modified=False,
			)
		# remove rows that this transfer added to the receiving booking
		created = snap.get("slots_created", [])
		if created:
			frappe.db.delete(BOOKING_CONTAINER_DT, {"name": ["in", created]})
		# give custom_container_qty back what this transfer changed. Transfers submitted before
		# qty_delta existed only stored the rows they added (qty_added).
		deltas = snap.get("qty_delta")
		if deltas is None:
			deltas = snap.get("qty_added") or {}
		for booking, d in deltas.items():
			_bump_container_qty(booking, -cint(d))
		_recalculate_bookings(
			{w["name"]: w["old"]["booking_number"] for w in snap.get("waybills", [])},
			(self.from_booking, self.to_booking),
		)

	# ----- analysis (read-only) -------------------------------------------
	def _src_dst(self, row):
		if row.direction == S2R:
			return self.from_booking, self.to_booking
		return self.to_booking, self.from_booking

	def _autopair(self):
		"""Swap only: pair rows by order when pair_no is blank."""
		if self.transfer_type != "Swap":
			return
		rows = self.containers or []
		if all(cint(r.pair_no) for r in rows):
			return
		for i, r in enumerate([r for r in rows if r.direction == S2R], 1):
			r.pair_no = i
		for i, r in enumerate([r for r in rows if r.direction == R2S], 1):
			r.pair_no = i

	def _analyse(self):
		cfg = _settings()
		res = frappe._dict(
			errors=[], warnings=[], waybills={}, route_mismatches=[], row_info={}, counts=frappe._dict(),
			route_changed=False, repriced=0, new_rows=Counter(), qty_delta={}, analysed=False,
		)
		err = res.errors.append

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
			if not s2r or len(s2r) != len(r2s):
				err(_("A Swap needs the same number of containers in each direction."))
			elif Counter(cint(r.pair_no) for r in s2r) != Counter(cint(r.pair_no) for r in r2s):
				err(_("Swap pair numbers must match one row on each side."))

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

		# slot capacity per booking and type: incoming first uses blank slots and slots freed by outgoing.
		# Anything beyond that is added as a NEW row on the booking (no error).
		for b in (self.from_booking, self.to_booking):
			blanks = Counter(_ctype(s.container_type) for s in slots[b] if not s.container_number)
			for t, n in incoming[b].items():
				short = n - blanks[t] - outgoing[b][t]
				if short > 0:
					res.new_rows[b] += short
			if res.new_rows[b]:
				res.warnings.append(
					_("Booking {0}: {1} container(s) will be added as new row(s) because no free slot is available.").format(
						b, res.new_rows[b]
					)
				)
		res.counts.to_new_rows = res.new_rows[self.to_booking]
		res.counts.from_new_rows = res.new_rows[self.from_booking]

		# custom_container_qty change per booking (shown before submit, applied on submit)
		if frappe.get_meta(BOOKING_DT).has_field(BOOKING_QTY_FIELD):
			res.qty_delta = _qty_deltas(
				{b: sum(outgoing[b].values()) for b in outgoing},
				{b: sum(incoming[b].values()) for b in incoming},
				res.new_rows,
			)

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
				wb = frappe.db.get_value(
					WAYBILL_DT,
					wb_name,
					["docstatus", "status", "sales_invoice", "invoicing_status", "outsource_transport", "company", "project"],
					as_dict=True,
				)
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
					status=wb.status, docstatus=wb.docstatus, pricing=[], new_routes={},
				)
				res.waybills[wb_name] = entry

				# route check against the receiving booking; a mismatch can be mapped to a receiver route
				effective_keys = []
				for rr in routes:
					key = _waybill_route_key(rr)
					if key not in route_keys[dst]:
						mm = frappe._dict(
							waybill=wb_name, row=rr.name, dst=dst, text=_wb_route_label(rr), mapped=False, to_text="",
							route_name=rr.route_name or rr.route_master, activity=rr.activity,
							loading=rr.loading, off_loading=rr.off_loading,
						)
						to_row = mapping.get(rr.name)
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
								mm.mapped = True
								mm.to_text = _route_label(target)
								key = (
									_norm(target.project_route),
									_norm(target.activity),
									_norm(target.loading),
									_norm(target.off_loading),
								)
						res.route_mismatches.append(mm)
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
		res.route_changed = bool(res.route_mismatches)
		if res.route_changed and not cfg.diff_routes:
			shown = "; ".join(f"{m.waybill}: {m.text}" for m in res.route_mismatches[:10])
			more = len(res.route_mismatches) - 10
			err(
				_("Routes not on the receiver booking: {0}{1}. Enable 'Allow Transfer Between Different Routes' in Fleeto Settings to proceed.").format(
					shown, f" (+{more} more)" if more > 0 else ""
				)
			)
		unmapped = [m for m in res.route_mismatches if not m.mapped]
		if res.route_changed and cfg.diff_routes and unmapped:
			res.warnings.append(
				_("{0} waybill route(s) are not on the receiver booking and have no route selected. They keep their current route. Use Select Routes to pick one.").format(
					len(unmapped)
				)
			)

		# 6. route change and re-pricing (revenue and lolo only), computed here so problems show before submit
		for wb in res.waybills.values():
			dst_project = project_of[wb.to_booking]
			reprice = bool(dst_project) and (res.route_changed or project_of[wb.from_booking] != dst_project)
			for rr in wb.routes:
				new_route = wb.new_routes.get(rr.name)
				route_master = new_route["route_master"] if new_route else rr.route_master
				item = {"name": rr.name, "route": new_route}
				if reprice and route_master:
					try:
						amt = get_project_route_billing_amounts(dst_project, route_master)
					except Exception as e:
						err(_("Waybill {0}: cannot price route {1} on project {2}: {3}").format(wb.name, route_master, dst_project, e))
						continue
					item["revenue"] = flt(amt.get("revenue"))
					item["lolo"] = flt(amt.get("lolo"))
					res.repriced += 1
				elif not new_route:
					continue
				wb.pricing.append(item)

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

		# route selection: drop rows that no longer match a mismatching waybill route, refresh the texts
		if res.analysed and (self.get("route_mapping") or []):
			by_row = {m.row: m for m in res.route_mismatches}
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

	# ----- writes (on_submit) ---------------------------------------------
	def _move_slots(self, snapshot):
		f = _container_no_field()
		rows = self.containers
		priors = {}
		qty_added = Counter()  # rows added to a booking
		out_n = Counter()  # containers leaving a booking
		in_n = Counter()  # containers arriving at a booking

		def remember(slot):
			if slot.name not in priors:
				priors[slot.name] = {
					"name": slot.name,
					"container_number": slot.container_number,
					"container_seal": slot.container_seal,
					"container_weight": slot.container_weight,
				}

		carried = {}
		# 1. clear all outgoing slots first so swaps can reuse them
		for r in rows:
			src, _dst = self._src_dst(r)
			slot = next(s for s in _booking_slots(src) if _norm(s.container_number) == _norm(r.container_number))
			remember(slot)
			carried[r.idx] = slot
			out_n[src] += 1
			frappe.db.set_value(
				BOOKING_CONTAINER_DT, slot.name, {f: None, "container_seal": None}, update_modified=False
			)
		# 2. fill a blank slot of the same type on the destination; if none, add a new row.
		#    Number, seal and weight travel with the container.
		used = set()
		for r in rows:
			_src, dst = self._src_dst(r)
			src_slot = carried[r.idx]
			in_n[dst] += 1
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
				values = {f: src_slot.container_number, "container_seal": src_slot.container_seal}
				if flt(src_slot.container_weight):
					values["container_weight"] = src_slot.container_weight
				frappe.db.set_value(BOOKING_CONTAINER_DT, blank.name, values, update_modified=False)
				snapshot["slots_filled"].append({"name": blank.name, "container_number": src_slot.container_number})
			else:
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
				qty_added[dst] += 1
				snapshot["slots_created"].append(new_row.name)
				snapshot["slots_filled"].append({"name": new_row.name, "container_number": src_slot.container_number})

		# 3. custom_container_qty: sender goes down by what left, receiver goes up by rows added.
		#    The change that was really applied is stored so cancel can give it back exactly.
		applied = {}
		for booking, delta in _qty_deltas(out_n, in_n, qty_added).items():
			change = _bump_container_qty(booking, delta)
			if change:
				applied[booking] = change
		snapshot["qty_added"] = dict(qty_added)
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
			# Trip money / diesel rates stay, so expenses are not re-created.
			by_name = {r.name: r for r in wb.routes}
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
				snapshot["routes"].append(snap)
				if values:
					frappe.db.set_value(WAYBILL_ROUTE_DT, p["name"], values, update_modified=False)

			frappe.get_doc(WAYBILL_DT, wb.name).add_comment(
				"Info", _("Moved from {0} to {1} by {2}").format(wb.from_booking, wb.to_booking, self.name)
			)

	# ----- misc -------------------------------------------------------------
	def _snapshot(self):
		return json.loads(self.transfer_snapshot or "{}")

	@frappe.whitelist()
	def get_route_mapping_data(self):
		"""Data for the route selection: mismatching waybill routes and the receiver routes to pick from."""
		self._autopair()
		res = self._analyse()
		cfg = _settings()
		current = {m.waybill_route: m.to_route_row for m in (self.get("route_mapping") or []) if m.to_route_row}
		destinations = sorted({m.dst for m in res.route_mismatches})
		return {
			"enabled": cint(cfg.diff_routes),
			"items": [
				{
					"waybill": m.waybill, "row": m.row, "text": m.text, "dst": m.dst,
					"selected": current.get(m.row), "route_name": m.route_name,
					"activity": m.activity, "loading": m.loading, "off_loading": m.off_loading,
				}
				for m in res.route_mismatches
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
			+ _("Waybills re-pointed: {0}. Route rows re-priced (revenue and lolo): {1}. Trip money and diesel stay on the waybills. Booking status and route flags are re-run.").format(
				len(res.waybills), res.repriced
			)
			+ "</p>"
		)
		if res.waybills:
			h.append(
				"<table class='table table-bordered table-sm'><tr><th>" + _("Waybill") + "</th><th>" + _("From")
				+ "</th><th>" + _("To") + "</th><th>" + _("Status") + "</th><th>" + _("Containers")
				+ "</th><th>" + _("Route") + "</th></tr>"
			)
			for w in res.waybills.values():
				changes = []
				for m in res.route_mismatches:
					if m.waybill != w.name:
						continue
					if m.mapped:
						changes.append(f"{escape_html(m.text)} &rarr; {escape_html(m.to_text)}")
					else:
						changes.append(f"{escape_html(m.text)} (" + _("unchanged") + ")")
				h.append(
					f"<tr><td>{_link(WAYBILL_DT, w.name)}</td>"
					f"<td>{_link(BOOKING_DT, w.from_booking)}</td>"
					f"<td>{_link(BOOKING_DT, w.to_booking)}</td>"
					f"<td>{escape_html(w.status or '')}</td><td>{escape_html(', '.join(w.containers))}</td>"
					f"<td>{'<br>'.join(changes)}</td></tr>"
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

		h.append("<p><b>" + _("Waybills") + "</b></p>")
		waybills = snap.get("waybills", [])
		if not waybills:
			h.append("<p class='text-muted'>" + _("No waybills were affected by this transfer.") + "</p>")
		else:
			h.append(
				"<div style='overflow-x:auto'><table class='table table-bordered table-sm'><tr><th>" + _("Waybill")
				+ "</th><th>" + _("Status") + "</th><th>" + _("From Booking") + "</th><th>" + _("To Booking")
				+ "</th><th>" + _("Containers") + "</th><th>" + _("Route") + "</th><th>" + _("Revenue")
				+ "</th><th>" + _("Lolo") + "</th></tr>"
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
					f"<td>{'<br>'.join(changes) or '-'}</td><td>{rev}</td><td>{lolo}</td></tr>"
				)
			h.append("</table></div>")
		return "".join(h)


# ---------------------------------------------------------------------------
# Whitelisted helpers for the form script
# ---------------------------------------------------------------------------
@frappe.whitelist()
def get_transfer_options():
	cfg = _settings()
	return {"move": cfg.move, "swap": cfg.swap, "diff_routes": cfg.diff_routes}


@frappe.whitelist()
def check_booking_routes(from_booking, to_booking):
	"""Called when a booking is selected. Returns {ok, message}; blocked when the bookings have
	different routes and 'Allow Transfer Between Different Routes' is off."""
	if _settings().diff_routes or not (from_booking and to_booking):
		return {"ok": 1, "message": ""}
	for b in (from_booking, to_booking):
		frappe.has_permission(BOOKING_DT, "read", b, throw=True)
	msg = _route_block_message(from_booking, to_booking)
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
		"repriced": res.repriced,
		"waybills": [
			{
				"name": w.name,
				"from_booking": w.from_booking,
				"to_booking": w.to_booking,
				"status": w.status,
				"containers": w.containers,
			}
			for w in res.waybills.values()
		],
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