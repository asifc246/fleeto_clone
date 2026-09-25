# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from fleeto.api.project_waybill import apply_way_bill_status_timestamps, validate_way_bill_status_transition
from fleeto.api.project_route import get_project_route_billing_amounts
from fleeto.api.trip_expense import round_company_currency_amount
from fleeto.api.truck_driver_assign import (
    assert_allocation_available,
    find_active_assignment_for_way_bill,
    get_driver_ids_from_assignment,
    get_way_bill_scope_from_customer,
    get_way_bill_scope_from_project,
    sync_trip_allocation_for_way_bill,
)
from fleeto.api.waybill_cancel import (
    apply_vehicle_status_for_cancel_reason,
    validate_cancel_reason,
)


class ProjectWaybill(Document):
    def validate(self):
        self._set_default_company()
        self._sync_scope_from_assignment()
        self._sync_allow_branch_deliveries()
        self._clear_branch_deliveries_if_disabled()
        self._sync_invoicing_status_from_project()
        self._sync_route_billing_amounts()
        self._validate_containers()
        self.apply_auto_route_container_filter()
        self._validate_duplicate_route_activities()

        # Always calculate route and fuel totals on backend validation
        self._calculate_and_set_trip_totals()
        self._round_trip_totals()

        if int(self.docstatus or 0) == 0 or cint(self.outsource_transport):
            self.truck_driver_assign = None
        self._validate_truck_driver_assign()
        validate_way_bill_status_transition(self)
        apply_way_bill_status_timestamps(self)
        self.sync_containers_to_sales_order()
        self.calculate_weight_and_truck_qty()

    def before_update_after_submit(self):
        validate_way_bill_status_transition(self)
        apply_way_bill_status_timestamps(self)

    def on_submit(self):
        if cint(self.outsource_transport):
            self.truck_driver_assign = None
            self.db_set("truck_driver_assign", None, update_modified=False)
        else:
            assert_allocation_available(self.vehicle, self.driver, exclude_way_bill=self.name)

            assignment_name = find_active_assignment_for_way_bill(self)
            if assignment_name:
                self.truck_driver_assign = assignment_name
                self.db_set("truck_driver_assign", assignment_name, update_modified=False)
            elif self.driver:
                driver_status = (
                    frappe.db.get_value("Driver", self.driver, "custom_fleet_availability") or "Available"
                )
                if driver_status != "Available":
                    frappe.throw(
                        _(
                            "Driver {0} is not available. Use a driver from an active Fleet Truck Driver Assign."
                        ).format(self.driver),
                        title=_("Driver Not Available"),
                    )

            self._validate_truck_driver_assign()

        if self.get("containers"):
            for row in self.containers:
                frappe.db.set_value(row.doctype, row.name, "is_submitted_record", 1)

        # Update child rows in 'route_details' if not empty
        if self.get("route_details"):
            for row in self.route_details:
                frappe.db.set_value(row.doctype, row.name, "is_submitted_record", 1)
        sync_trip_allocation_for_way_bill(self)
        self.update_booking_status_by_route_completion()
        self.update_sales_order_route_details()
        self.set_non_chargeable_on_damage()

    def on_update(self):
        if getattr(self, "_action", None) == "submit":
            return
        self._sync_trip_allocation_if_needed()
        self.update_booking_status_by_route_completion()

    def after_insert(self):
        self.update_booking_status_by_route_completion()

    def on_update_after_submit(self):
        self._sync_trip_allocation_if_needed()
        self.update_booking_status_by_route_completion()

    def on_trash(self):
        self.update_booking_status_by_route_completion()

    def on_cancel(self):
        reason, detail = validate_cancel_reason(self.cancel_reason, self.cancel_reason_detail)
        self.cancel_reason = reason
        self.cancel_reason_detail = detail
        self.db_set(
            {
                "status": "Canceled",
                "cancel_reason": reason,
                "cancel_reason_detail": detail,
            },
            update_modified=False,
        )
        self.status = "Canceled"
        self._sync_trip_allocation_if_needed()
        apply_vehicle_status_for_cancel_reason(self.vehicle, reason)
        self.update_booking_status_by_route_completion()
        self.update_sales_order_route_details()

    def before_cancel(self):
        validate_cancel_reason(self.cancel_reason, self.cancel_reason_detail)

    # def _calculate_and_set_trip_totals(self):
    #     """Calculates total_trip_km, total_diesel_cost, total_trip_amount, and legs from child tables."""
    #     if self.transporter:
    #         self.total_trip_km = 0
    #         self.total_diesel_cost = 0
    #         self.total_trip_amount = 0
    #         self.legs = 0
    #         if self.meta.has_field("custom_total_trip_km"):
    #             self.custom_total_trip_km = 0
    #         if self.meta.has_field("custom_total_diesel_cost"):
    #             self.custom_total_diesel_cost = 0
    #         if self.meta.has_field("custom_total_trip_amount"):
    #             self.custom_total_trip_amount = 0
    #         if self.meta.has_field("custom_legs"):
    #             self.custom_legs = 0
    #         return

    #     routes = self.get("route_details") or []
    #     branch_routes = (self.get("route_branch_details") or []) if self.allow_branch_deliveries else []

    #     total_km = sum(flt(r.get("km")) for r in routes) + sum(flt(r.get("km")) for r in branch_routes)
    #     total_diesel = sum(flt(r.get("diesel_amount")) for r in routes) + sum(flt(r.get("diesel_amount")) for r in branch_routes)
    #     total_trip = sum(flt(r.get("trip_amount")) for r in routes) + sum(flt(r.get("trip_amount")) for r in branch_routes)
    #     legs_count = len(routes)

    #     self.total_trip_km = cint(total_km)
    #     self.total_diesel_cost = flt(total_diesel, 2)
    #     self.total_trip_amount = flt(total_trip, 2)
    #     self.legs = legs_count

    #     if self.meta.has_field("custom_total_trip_km"):
    #         self.custom_total_trip_km = cint(total_km)
    #     if self.meta.has_field("custom_total_diesel_cost"):
    #         self.custom_total_diesel_cost = flt(total_diesel, 2)
    #     if self.meta.has_field("custom_total_trip_amount"):
    #         self.custom_total_trip_amount = flt(total_trip, 2)
    #     if self.meta.has_field("custom_legs"):
    #         self.custom_legs = legs_count

    #     if routes:
    #         self.loading_location = routes[0].get("loading") or ""
    #         self.delivery_location = routes[-1].get("off_loading") or ""

    def _calculate_and_set_trip_totals(self):
        """Calculates total_trip_km, total_diesel_cost, total_trip_amount, and legs from child tables."""
        if self.transporter:
            self.total_trip_km = 0
            self.total_diesel_cost = 0
            self.total_trip_amount = 0
            self.legs = 0
            if self.meta.has_field("custom_total_trip_km"):
                self.custom_total_trip_km = 0
            if self.meta.has_field("custom_total_diesel_cost"):
                self.custom_total_diesel_cost = 0
            if self.meta.has_field("custom_total_trip_amount"):
                self.custom_total_trip_amount = 0
            if self.meta.has_field("custom_legs"):
                self.custom_legs = 0
            return

        routes = self.get("route_details") or []
        branch_routes = (self.get("route_branch_details") or []) if self.allow_branch_deliveries else []

        total_km = sum(flt(r.get("km")) for r in routes) + sum(flt(r.get("km")) for r in branch_routes)
        total_diesel = sum(flt(r.get("diesel_amount")) for r in routes) + sum(flt(r.get("diesel_amount")) for r in branch_routes)
        total_trip = sum(flt(r.get("trip_amount")) for r in routes) + sum(flt(r.get("trip_amount")) for r in branch_routes)
        legs_count = len(routes)

        self.total_trip_km = cint(total_km)
        self.total_diesel_cost = round(flt(total_diesel), 2)
        self.total_trip_amount = round(flt(total_trip), 2)
        self.legs = legs_count

        if self.meta.has_field("custom_total_trip_km"):
            self.custom_total_trip_km = cint(total_km)
        if self.meta.has_field("custom_total_diesel_cost"):
            self.custom_total_diesel_cost = round(flt(total_diesel), 2)
        if self.meta.has_field("custom_total_trip_amount"):
            self.custom_total_trip_amount = round(flt(total_trip), 2)
        if self.meta.has_field("custom_legs"):
            self.custom_legs = legs_count

        if routes:
            self.loading_location = routes[0].get("loading") or ""
            self.delivery_location = routes[-1].get("off_loading") or ""

    def _sync_trip_allocation_if_needed(self):
        if int(self.docstatus or 0) != 1 and getattr(self, "_action", None) != "cancel":
            return

        previous = self.get_doc_before_save()
        previous_snapshot = None
        if previous:
            previous_snapshot = frappe._dict(
                {
                    "vehicle": getattr(previous, "vehicle", None),
                    "driver": getattr(previous, "driver", None),
                    "status": getattr(previous, "status", None),
                }
            )

        sync_trip_allocation_for_way_bill(self, previous_snapshot)

    def _set_default_company(self):
        if self.company:
            return
        default_company = frappe.defaults.get_user_default("Company")
        if default_company:
            self.company = default_company

    # def _sync_scope_from_assignment(self):
    #     if cint(self.outsource_transport):
    #         if self.project:
    #             project_customer, project_company = frappe.db.get_value(
    #                 "Project", self.project, ["customer", "company"]
    #             ) or (None, None)
    #             if project_customer:
    #                 self.customer = project_customer
    #             if project_company and not self.company:
    #                 self.company = project_company
    #         return

    #     if self.project:
    #         scope = get_way_bill_scope_from_project(self.project, self.company)
    #         if not scope:
    #             frappe.throw(
    #                 _("No active Fleet Truck Driver Assignment was found for project {0}.").format(
    #                     self.project
    #                 ),
    #                 title=_("No Active Assignment"),
    #             )
    #         if scope.get("customer"):
    #             self.customer = scope["customer"]
    #         if scope.get("company"):
    #             self.company = scope["company"]
    #         return

    #     if self.customer:
    #         scope = get_way_bill_scope_from_customer(self.customer, self.company)
    #         if not scope:
    #             frappe.throw(
    #                 _("No active Fleet Truck Driver Assignment was found for customer {0}.").format(
    #                     self.customer
    #                 ),
    #                 title=_("No Active Assignment"),
    #             )
    #         if scope.get("project"):
    #             self.project = scope["project"]
    #         if scope.get("company"):
    #             self.company = scope["company"]

    def _sync_scope_from_assignment(self):
        if cint(self.outsource_transport):
            if self.project:
                project_customer, project_company = frappe.db.get_value(
                    "Project", self.project, ["customer", "company"]
                ) or (None, None)
                if project_customer:
                    self.customer = project_customer
                if project_company and not self.company:
                    self.company = project_company
            return

        if self.project:
            scope = get_way_bill_scope_from_project(self.project, self.company)
            if not scope:
                frappe.throw(
                    _("No active Fleet Truck Driver Assignment was found for project {0}.").format(
                        self.project
                    ),
                    title=_("No Active Assignment"),
                )
            if scope.get("customer"):
                self.customer = scope["customer"]
            if scope.get("company"):
                self.company = scope["company"]
            return

        if self.customer:
            scope = get_way_bill_scope_from_customer(self.customer, self.company)
            if not scope:
                frappe.throw(
                    _("No active Fleet Truck Driver Assignment was found for customer {0}.").format(
                        self.customer
                    ),
                    title=_("No Active Assignment"),
                )
            # Keep project empty for Customer-only Way Bills
            self.project = None
            if scope.get("company"):
                self.company = scope["company"]

    # def _round_trip_totals(self):
    #     diesel_precision = self.meta.get_field("total_diesel_cost").precision or 2
    #     self.total_diesel_cost = flt(self.total_diesel_cost, diesel_precision)

    #     if self.company:
    #         self.total_trip_amount = round_company_currency_amount(self.total_trip_amount, self.company)
    #     else:
    #         trip_precision = self.meta.get_field("total_trip_amount").precision or 2
    #         self.total_trip_amount = flt(self.total_trip_amount, trip_precision)

    #     for row in self.route_details or []:
    #         row.diesel_amount = flt(row.diesel_amount, diesel_precision)

    #     for row in self.route_branch_details or []:
    #         row.diesel_amount = flt(row.diesel_amount, diesel_precision)

    def _round_trip_totals(self):
        diesel_field = self.meta.get_field("total_diesel_cost")
        diesel_precision = cint(diesel_field.precision) if diesel_field and diesel_field.precision else 2
        self.total_diesel_cost = round(flt(self.total_diesel_cost), diesel_precision)

        if self.company:
            self.total_trip_amount = round_company_currency_amount(self.total_trip_amount, self.company)
        else:
            trip_field = self.meta.get_field("total_trip_amount")
            trip_precision = cint(trip_field.precision) if trip_field and trip_field.precision else 2
            self.total_trip_amount = round(flt(self.total_trip_amount), trip_precision)

        for row in self.route_details or []:
            row.diesel_amount = round(flt(row.diesel_amount), diesel_precision)

        for row in self.route_branch_details or []:
            row.diesel_amount = round(flt(row.diesel_amount), diesel_precision)

    def _sync_route_billing_amounts(self):
        if not self.project:
            return

        route_meta = frappe.get_meta("Route Details")
        has_revenue = route_meta.has_field("revenue")
        has_lolo = route_meta.has_field("lolo")
        if not has_revenue and not has_lolo:
            return

        for row in self.route_details or []:
            transport_route = (row.route_master or "").strip()
            if not transport_route:
                if has_revenue:
                    row.revenue = 0
                if has_lolo:
                    row.lolo = 0
                continue

            amounts = get_project_route_billing_amounts(self.project, transport_route)
            if has_revenue:
                row.revenue = amounts["revenue"]
            if has_lolo:
                row.lolo = amounts["lolo"]

    def _sync_allow_branch_deliveries(self):
        if not self.project:
            self.allow_branch_deliveries = 0
            return

        self.allow_branch_deliveries = cint(
            frappe.db.get_value("Project", self.project, "custom_allow_branch_deliveries")
        )

    def _sync_invoicing_status_from_project(self):
        if (self.invoicing_status or "") == "Invoiced":
            return
        if not self.project:
            return
        if not frappe.get_meta("Project").has_field("custom_is_chargeable"):
            return

        is_chargeable = cint(frappe.db.get_value("Project", self.project, "custom_is_chargeable"))
        if not is_chargeable:
            self.invoicing_status = "Non-chargeable"
        elif (self.invoicing_status or "") == "Non-chargeable":
            self.invoicing_status = "Uninvoiced"

    def _clear_branch_deliveries_if_disabled(self):
        if self.allow_branch_deliveries:
            return

        if self.route_branch_details:
            self.route_branch_details = []

    def _validate_containers(self):
        qty = cint(self.container_qty)
        if qty < 0:
            frappe.throw(_("Container Qty cannot be negative."))

        rows = self.get("containers") or []
        if qty == 0:
            if rows:
                self.set("containers", [])
            return

        if len(rows) > qty:
            frappe.throw(
                _("Number of containers ({0}) cannot exceed Container Qty ({1}).").format(
                    len(rows), qty
                ),
                title=_("Container Limit"),
            )

    def _validate_truck_driver_assign(self):
        if cint(self.outsource_transport) or not self.truck_driver_assign:
            return
        if not frappe.db.exists("Fleet Truck Driver Assign", self.truck_driver_assign):
            frappe.throw(_("Fleet Truck Driver Assign {0} was not found.").format(self.truck_driver_assign))

        assignment = frappe.get_doc("Fleet Truck Driver Assign", self.truck_driver_assign)
        if assignment.vehicle and self.vehicle and assignment.vehicle != self.vehicle:
            frappe.throw(_("Project Waybill vehicle must match Fleet Truck Driver Assign vehicle."))
        if self.driver and assignment.status == "Active":
            assigned_drivers = get_driver_ids_from_assignment(assignment)
            if assigned_drivers and self.driver not in assigned_drivers:
                frappe.throw(
                    _("Project Waybill driver must be one of the drivers assigned to this truck."),
                    title=_("Driver Not Assigned"),
                )

    def _validate_duplicate_route_activities(self):
        booking_no = self.get("booking_number")
        routes = self.get("route_details") or []
        containers = [
            (c.get("container_number") or "").strip().upper()
            for c in (self.get("containers") or [])
            if (c.get("container_number") or "").strip()
        ]
        materials = [
            (m.get("unique_name") or m.get("name") or "").strip()
            for m in (self.get("material_details") or [])
            if (m.get("unique_name") or m.get("name") or "").strip()
        ]

        if not booking_no or not routes:
            return

        def get_route_key(doc_or_dict):
            return (
                (doc_or_dict.get("route_master") or "").strip().upper(),
                (doc_or_dict.get("activity") or "").strip().upper(),
                (doc_or_dict.get("loading") or "").strip().upper(),
                (doc_or_dict.get("off_loading") or "").strip().upper(),
            )

        # 1. Check duplicates within the current document itself
        seen_in_current = set()
        for row in routes:
            r_key = get_route_key(row)
            if r_key in seen_in_current:
                frappe.throw(
                    _(
                        "Row #{0}: Route <b>{1}</b> with Activity <b>{2}</b> is listed multiple times in this Waybill."
                    ).format(
                        row.idx,
                        row.get("route_name") or row.get("route_master"),
                        row.get("activity"),
                    ),
                    title=_("Duplicate Route Activity"),
                )
            seen_in_current.add(r_key)

        filters = {
            "booking_number": booking_no,
            "docstatus": ["!=", 2],
        }
        if self.name and not self.name.startswith("new-"):
            filters["name"] = ["!=", self.name]

        existing_waybills = frappe.get_all("Project Waybill", filters=filters, pluck="name")
        if not existing_waybills:
            return

        child_route_doctype = self.meta.get_field("route_details").options or "Route Details"
        existing_routes = frappe.get_all(
            child_route_doctype,
            filters={
                "parent": ["in", existing_waybills],
                "parenttype": "Project Waybill",
            },
            fields=["parent", "route_master", "activity", "loading", "off_loading"],
        )

        if not existing_routes:
            return

        # Fetch existing containers and materials for completed booking records
        child_container_doctype = self.meta.get_field("containers").options or "Waybill Container"
        existing_container_records = frappe.get_all(
            child_container_doctype,
            filters={
                "parent": ["in", existing_waybills],
                "parenttype": "Project Waybill",
            },
            fields=["parent", "container_number"],
        )

        child_material_doctype = self.meta.get_field("material_details").options or "Waybill Material Details"
        existing_material_records = frappe.get_all(
            child_material_doctype,
            filters={
                "parent": ["in", existing_waybills],
                "parenttype": "Project Waybill",
            },
            fields=["parent", "unique_name", "material", "customer_name"],
        )

        wb_containers_map = {}
        for c in existing_container_records:
            parent = c.get("parent")
            c_no = (c.get("container_number") or "").strip().upper()
            if c_no:
                wb_containers_map.setdefault(parent, set()).add(c_no)

        wb_materials_map = {}
        for m in existing_material_records:
            parent = m.get("parent")
            u_name = (m.get("unique_name") or "").strip()
            if not u_name:
                mat = (m.get("material") or "").strip().upper()
                cust = (m.get("customer_name") or "").strip().upper()
                u_name = f"{mat}::{cust}"
            if u_name:
                wb_materials_map.setdefault(parent, set()).add(u_name)

        existing_container_combos = {}
        existing_material_combos = {}
        existing_plain_route_combos = {}

        for ex in existing_routes:
            parent = ex.get("parent")
            r_key = get_route_key(ex)
            wb_c_set = wb_containers_map.get(parent, set())
            wb_m_set = wb_materials_map.get(parent, set())

            if wb_c_set:
                for c_no in wb_c_set:
                    existing_container_combos[(r_key, c_no)] = parent
            elif wb_m_set:
                for u_name in wb_m_set:
                    existing_material_combos[(r_key, u_name)] = parent
            else:
                existing_plain_route_combos[r_key] = parent

        # 2. Validate current document against prior waybills
        is_container_mode = bool(containers)
        is_material_mode = bool(materials) and not is_container_mode

        for row in routes:
            current_r_key = get_route_key(row)
            r_label = row.get("route_name") or row.get("route_master")

            if is_container_mode:
                for c_no in containers:
                    if (current_r_key, c_no) in existing_container_combos:
                        ex_waybill = existing_container_combos[(current_r_key, c_no)]
                        frappe.throw(
                            _(
                                "Row #{0}: Route <b>{1}</b> with Activity <b>{2}</b> for Container <b>{3}</b> "
                                "has already been processed in Waybill <a href='/app/project-waybill/{4}' target='_blank'><b>{4}</b></a>."
                            ).format(
                                row.idx,
                                r_label,
                                row.get("activity"),
                                c_no,
                                ex_waybill,
                            ),
                            title=_("Duplicate Route Activity"),
                        )

            elif is_material_mode:
                for u_name in materials:
                    if (current_r_key, u_name) in existing_material_combos:
                        ex_waybill = existing_material_combos[(current_r_key, u_name)]
                        frappe.throw(
                            _(
                                "Row #{0}: Route <b>{1}</b> with Activity <b>{2}</b> for Material Line <b>{3}</b> "
                                "has already been processed in Waybill <a href='/app/project-waybill/{4}' target='_blank'><b>{4}</b></a>."
                            ).format(
                                row.idx,
                                r_label,
                                row.get("activity"),
                                u_name,
                                ex_waybill,
                            ),
                            title=_("Duplicate Route Activity"),
                        )

            else:
                # Flat route-only mode (no containers and no materials)
                if current_r_key in existing_plain_route_combos:
                    ex_waybill = existing_plain_route_combos[current_r_key]
                    frappe.throw(
                        _(
                            "Row #{0}: Route <b>{1}</b> with Activity <b>{2}</b> "
                            "has already been processed in Waybill <a href='/app/project-waybill/{3}' target='_blank'><b>{3}</b></a>."
                        ).format(
                            row.idx,
                            r_label,
                            row.get("activity"),
                            ex_waybill,
                        ),
                        title=_("Duplicate Route Activity"),
                    )

    def update_booking_status_by_route_completion(self):
        so_name = self.get("booking_number")
        if not so_name:
            return

        so_doctype = self.meta.get_field("booking_number").options or "Sales Order"
        if not frappe.db.exists(so_doctype, so_name):
            return

        child_doctype = self.meta.get_field("route_details").options or "Route Detail"
        so_doc = frappe.get_doc(so_doctype, so_name)
        total_routes = len(so_doc.get("custom_route_details") or [])

        active_waybills = frappe.get_all(
            "Project Waybill",
            filters={"booking_number": so_name, "docstatus": ["!=", 2]},
            pluck="name"
        )

        if getattr(self, "flags", {}).get("in_delete") or self.docstatus == 2:
            if self.name in active_waybills:
                active_waybills.remove(self.name)
        else:
            if self.name and self.name not in active_waybills:
                active_waybills.append(self.name)

        delivered_waybills = frappe.get_all(
            "Project Waybill",
            filters={
                "booking_number": so_name,
                "status": "Delivered",
                "docstatus": ["!=", 2]
            },
            pluck="name"
        )

        current_status = getattr(self, "status", None)
        is_active = not getattr(self, "flags", {}).get("in_delete") and self.docstatus != 2

        if is_active and current_status == "Delivered":
            if self.name and self.name not in delivered_waybills:
                delivered_waybills.append(self.name)
        else:
            if self.name in delivered_waybills:
                delivered_waybills.remove(self.name)

        completed_routes_count = 0
        if delivered_waybills:
            completed_routes_count = frappe.db.count(
                child_doctype,
                filters={
                    "parent": ["in", delivered_waybills],
                    "parenttype": "Project Waybill"
                }
            )

        if total_routes > 0 and completed_routes_count >= total_routes:
            new_status = "Delivered"
        elif len(active_waybills) > 0:
            new_status = "Work In Progress"
        else:
            new_status = "Pending"

        frappe.db.set_value(
            so_doctype,
            so_name,
            {
                "custom_total_routes": total_routes,
                "custom_completed_routes": completed_routes_count,
                "custom_document_status": new_status,
            },
            update_modified=True
        )

    def update_sales_order_route_details(self):
        booking_no = self.get("booking_number")
        if not booking_no:
            return

        if not frappe.db.exists("Sales Order", booking_no):
            return

        so = frappe.get_doc("Sales Order", booking_no)
        so_containers = so.get("custom_containers") or []
        so_container_numbers = [
            (c.get("container_no") or c.get("container_number") or "").strip().upper()
            for c in so_containers
            if (c.get("container_no") or c.get("container_number") or "").strip()
        ]
        target_container_qty = cint(so.get("custom_container_qty") or so.get("container_qty") or len(so_container_numbers) or 1)

        active_pwbs = frappe.get_all(
            "Project Waybill",
            filters={
                "booking_number": booking_no,
                "docstatus": ["!=", 2],
            },
            pluck="name",
        )

        route_completed_containers = {}
        route_processed_count = {}

        if active_pwbs:
            child_route_doctype = self.meta.get_field("route_details").options or "Route Details"
            pwb_routes = frappe.get_all(
                child_route_doctype,
                filters={"parent": ["in", active_pwbs], "parenttype": "Project Waybill"},
                fields=["parent", "route_master", "activity"],
            )

            child_container_doctype = self.meta.get_field("containers").options or "Waybill Container"
            pwb_containers = frappe.get_all(
                child_container_doctype,
                filters={"parent": ["in", active_pwbs], "parenttype": "Project Waybill"},
                fields=["parent", "container_number"],
            )

            pwb_to_containers = {}
            for c in pwb_containers:
                c_no = (c.get("container_number") or "").strip().upper()
                if c_no:
                    pwb_to_containers.setdefault(c.parent, set()).add(c_no)

            for r in pwb_routes:
                r_key = (
                    (r.get("route_master") or "").strip().upper(),
                    (r.get("activity") or "").strip().upper(),
                )
                route_processed_count[r_key] = route_processed_count.get(r_key, 0) + 1

                assigned_containers = pwb_to_containers.get(r.parent, set())
                if r_key not in route_completed_containers:
                    route_completed_containers[r_key] = set()
                for c_no in assigned_containers:
                    route_completed_containers[r_key].add(c_no)

        child_table_field = "custom_route_details" if hasattr(so, "custom_route_details") else "route_details"
        so_routes = so.get(child_table_field) or []

        for row in so_routes:
            r_key = (
                (row.get("project_route") or row.get("route_master") or "").strip().upper(),
                (row.get("activity") or "").strip().upper(),
            )

            if so_container_numbers:
                completed_set = route_completed_containers.get(r_key, set())
                all_done = all(c in completed_set for c in so_container_numbers)
            else:
                times_done = route_processed_count.get(r_key, 0)
                all_done = times_done >= target_container_qty

            new_status = 1 if all_done else 0
            child_doctype = row.doctype or "Booking Route Details"
            frappe.db.set_value(child_doctype, row.name, "is_waybill", new_status, update_modified=False)

        frappe.db.commit()

    def apply_auto_route_container_filter(self):
        if not self.booking_number:
            return

        routes = self.get("route_details") or []
        containers = self.get("containers") or []

        auto_filter_containers = (len(routes) == 1 and len(containers) > 1)
        auto_filter_routes = (len(containers) == 1 and len(routes) > 1)

        if not (auto_filter_containers or auto_filter_routes):
            return

        completed_pairs = self._get_completed_booking_combos()

        if auto_filter_containers:
            single_route = routes[0]
            r_key = self._get_normalized_route_key(single_route)

            valid_containers = []
            for c in containers:
                c_no = (c.get("container_number") or "").strip().upper()
                if (r_key, c_no) not in completed_pairs:
                    valid_containers.append(c)

            if not valid_containers:
                frappe.throw(
                    _("All containers in this booking have already been processed for Route {0} ({1}).").format(
                        single_route.get("route_name") or single_route.get("route_master"),
                        single_route.get("activity"),
                    ),
                    title=_("All Containers Processed"),
                )

            if len(valid_containers) != len(containers):
                self.set("containers", valid_containers)
                self.container_qty = len(valid_containers)

        elif auto_filter_routes:
            single_container = containers[0]
            c_no = (single_container.get("container_number") or "").strip().upper()

            valid_routes = []
            for r in routes:
                r_key = self._get_normalized_route_key(r)
                if (r_key, c_no) not in completed_pairs:
                    valid_routes.append(r)

            if not valid_routes:
                frappe.throw(
                    _("All routes in this booking have already been processed for Container {0}.").format(
                        single_container.get("container_number")
                    ),
                    title=_("All Routes Processed"),
                )

            if len(valid_routes) != len(routes):
                self.set("route_details", valid_routes)

    def _get_completed_booking_combos(self):
        completed_combos = set()
        filters = {
            "booking_number": self.booking_number,
            "docstatus": ["!=", 2],
        }
        if self.name:
            filters["name"] = ["!=", self.name]

        existing_pwbs = frappe.get_all("Project Waybill", filters=filters, pluck="name")
        if not existing_pwbs:
            return completed_combos

        child_route_doctype = self.meta.get_field("route_details").options or "Route Details"
        existing_routes = frappe.get_all(
            child_route_doctype,
            filters={"parent": ["in", existing_pwbs], "parenttype": "Project Waybill"},
            fields=["parent", "route_master", "activity", "loading", "off_loading"],
        )

        child_container_doctype = self.meta.get_field("containers").options or "Waybill Container"
        existing_containers = frappe.get_all(
            child_container_doctype,
            filters={"parent": ["in", existing_pwbs], "parenttype": "Project Waybill"},
            fields=["parent", "container_number"],
        )

        wb_containers_map = {}
        for c in existing_containers:
            c_no = (c.get("container_number") or "").strip().upper()
            if c_no:
                wb_containers_map.setdefault(c.get("parent"), set()).add(c_no)

        for r in existing_routes:
            r_key = self._get_normalized_route_key(r)
            wb_c_set = wb_containers_map.get(r.get("parent"), set())
            if wb_c_set:
                for c_no in wb_c_set:
                    completed_combos.add((r_key, c_no))
            else:
                completed_combos.add((r_key, None))

        return completed_combos

    @staticmethod
    def _get_normalized_route_key(doc_or_dict):
        return (
            (doc_or_dict.get("route_master") or "").strip().upper(),
            (doc_or_dict.get("activity") or "").strip().upper(),
            (doc_or_dict.get("loading") or "").strip().upper(),
            (doc_or_dict.get("off_loading") or "").strip().upper(),
        )

   

    def sync_containers_to_sales_order(self):
        """
        Syncs container numbers from Project Waybill back to Sales Order's custom_containers.
        Matches empty container slots in Sales Order by container_type and container_weight.
        """
        if not self.booking_number:
            return

        so = frappe.get_doc("Sales Order", self.booking_number)
        so_containers = so.get("custom_containers") or []

        if not so_containers:
            return

        updated = False

        for wb_c in self.get("containers") or []:
            wb_c_no = (wb_c.get("container_number") or "").strip().upper()
            if not wb_c_no:
                continue

            # Skip if this container number is already present in this SO
            already_in_so = any(
                (c.get("container_no") or c.get("container_number") or "").strip().upper() == wb_c_no
                for c in so_containers
            )
            if already_in_so:
                continue

            wb_type = (wb_c.get("container_type") or "20DC").strip()
            wb_weight = flt(wb_c.get("container_weight") or 0)

            # 1. Match empty slot by exact container_type and container_weight
            target_row = None
            for c in so_containers:
                c_no = (c.get("container_no") or c.get("container_number") or "").strip()
                c_type = (c.get("container_type") or "20DC").strip()
                c_weight = flt(c.get("container_weight") or 0)

                if not c_no and c_type == wb_type and (wb_weight == 0 or c_weight == wb_weight):
                    target_row = c
                    break

            # 2. Fallback: Match empty slot by container_type only
            if not target_row:
                for c in so_containers:
                    c_no = (c.get("container_no") or c.get("container_number") or "").strip()
                    c_type = (c.get("container_type") or "20DC").strip()
                    if not c_no and c_type == wb_type:
                        target_row = c
                        break

            # 3. Fallback: Match any remaining empty container slot
            if not target_row:
                for c in so_containers:
                    c_no = (c.get("container_no") or c.get("container_number") or "").strip()
                    if not c_no:
                        target_row = c
                        break

            # Assign the container number and weight to the slot
            if target_row:
                if hasattr(target_row, "container_no"):
                    target_row.container_no = wb_c_no
                else:
                    target_row.container_number = wb_c_no

                if wb_weight:
                    target_row.container_weight = wb_weight

                updated = True

        if updated:
            # Sales Orders are often already submitted (docstatus 1)
            if so.docstatus == 1:
                so.flags.ignore_validate_update_after_submit = True
                so.save(ignore_permissions=True)
            else:
                so.save(ignore_permissions=True)

    def set_non_chargeable_on_damage(self):
        route_details = self.get("route_details") or []
        has_damage = any(
            (row.get("activity") or "").strip().startswith("Damage")
            for row in route_details
        )
        if has_damage:
            self.db_set("invoicing_status", "Non-chargeable")

    def calculate_weight_and_truck_qty(self):
        rows = self.get("material_details") or []
        self.weight = sum(row.qty or 0.0 for row in rows)
        self.truck_qty = len(rows)


import frappe
from frappe.utils import cint, flt


# @frappe.whitelist()
# def get_pending_so_details(sales_order, current_waybill=None):
#     if not sales_order:
#         return {}

#     so = frappe.get_doc("Sales Order", sales_order)

#     filters = {
#         "booking_number": sales_order,
#         "docstatus": ["!=", 2],
#     }
#     if current_waybill and not current_waybill.startswith("new-"):
#         filters["name"] = ["!=", current_waybill]

#     existing_pwbs = frappe.get_all("Project Waybill", filters=filters, pluck="name")

#     completed_combos = set()
#     used_container_numbers = set()
#     # Stores: {(r_key, unique_name): {"qty": 0.0, "pallet_qty": 0.0}}
#     route_material_dispatched = {}

#     if existing_pwbs:
#         routes = frappe.get_all(
#             "Route Details",
#             filters={"parent": ["in", existing_pwbs], "parenttype": "Project Waybill"},
#             fields=["parent", "route_master", "activity", "loading", "off_loading"],
#         )
#         containers = frappe.get_all(
#             "Waybill Container",
#             filters={"parent": ["in", existing_pwbs], "parenttype": "Project Waybill"},
#             fields=["parent", "container_number"],
#         )
#         materials = frappe.get_all(
#             "Waybill Material Details",
#             filters={"parent": ["in", existing_pwbs], "parenttype": "Project Waybill"},
#             fields=["parent", "unique_name", "material", "customer_name", "qty", "pallet_qty"],
#         )

#         pwb_containers = {}
#         for c in containers:
#             c_no = (c.get("container_number") or "").strip().upper()
#             if c_no:
#                 used_container_numbers.add(c_no)
#                 pwb_containers.setdefault(c.parent, set()).add(c_no)

#         pwb_materials = {}
#         for m in materials:
#             u_name = (m.get("unique_name") or "").strip()
#             if not u_name:
#                 mat = (m.get("material") or "").strip().upper()
#                 cust = (m.get("customer_name") or "").strip().upper()
#                 u_name = f"{mat}::{cust}"

#             pwb_materials.setdefault(m.parent, []).append({
#                 "key": u_name,
#                 "qty": flt(m.get("qty")),
#                 "pallet_qty": flt(m.get("pallet_qty")),
#             })

#         for r in routes:
#             r_key = (
#                 (r.get("route_master") or "").strip().upper(),
#                 (r.get("activity") or "").strip().upper(),
#                 (r.get("loading") or "").strip().upper(),
#                 (r.get("off_loading") or "").strip().upper(),
#             )
#             c_list = pwb_containers.get(r.parent, set())
#             if c_list:
#                 for c_no in c_list:
#                     completed_combos.add((r_key, c_no))
#             else:
#                 completed_combos.add((r_key, None))

#             m_list = pwb_materials.get(r.parent, [])
#             for m_item in m_list:
#                 combo_key = (r_key, m_item["key"])
#                 if combo_key not in route_material_dispatched:
#                     route_material_dispatched[combo_key] = {"qty": 0.0, "pallet_qty": 0.0}
#                 route_material_dispatched[combo_key]["qty"] += m_item["qty"]
#                 route_material_dispatched[combo_key]["pallet_qty"] += m_item["pallet_qty"]

#     # 1. Parse Sales Order Containers
#     raw_containers = so.get("custom_containers") or []
#     all_so_containers = []
#     for c in raw_containers:
#         c_no = (c.get("container_no") or c.get("container_number") or "").strip().upper()
#         all_so_containers.append({
#             "container_number": c_no,
#             "container_type": c.get("container_type") or "20DC",
#             "container_weight": cint(c.get("container_weight") or 1000),
#             "container_seal":c.get("container_seal")
#         })

#     # 2. Parse Sales Order Materials using unique_name
#     raw_materials = so.get("custom_material_details") or []
#     all_so_materials = []
#     for m in raw_materials:
#         u_name = (m.get("unique_name") or m.get("name") or "").strip()
#         if not u_name:
#             mat = (m.get("material") or "").strip().upper()
#             cust = (m.get("customer_name") or "").strip().upper()
#             u_name = f"{mat}::{cust}"

#         all_so_materials.append({
#             "key": u_name,
#             "unique_name": u_name,
#             "material": m.get("material") or "",
#             "customer_name": m.get("customer_name") or "",
#             "qty": flt(m.get("qty")),
#             "pallet_qty": flt(m.get("pallet_qty")),
#         })

#     # 3. Parse Pending Routes
#     raw_routes = so.get("custom_route_details") or []
#     pending_routes = []

#     for r in raw_routes:
#         if cint(r.get("is_waybill") or r.get("custom_is_waybill")):
#             continue

#         r_master = (r.get("project_route") or r.get("route_master") or "").strip().upper()
#         r_activity = (r.get("activity") or "").strip().upper()
#         r_load = (r.get("loading") or "").strip().upper()
#         r_offload = (r.get("off_loading") or "").strip().upper()
#         r_key = (r_master, r_activity, r_load, r_offload)

#         # Check Container Completion
#         assigned = [c for c in all_so_containers if c["container_number"]]
#         unassigned = [c for c in all_so_containers if not c["container_number"]]

#         containers_done = True
#         if all_so_containers:
#             containers_done = (
#                 len(unassigned) == 0
#                 and all((r_key, c["container_number"]) in completed_combos for c in assigned)
#             )
#         else:
#             if not all_so_materials:
#                 containers_done = (r_key, None) in completed_combos

#         # Check Material Completion
#         materials_done = True
#         if all_so_materials:
#             for m in all_so_materials:
#                 dispatched = route_material_dispatched.get(
#                     (r_key, m["key"]), {"qty": 0.0, "pallet_qty": 0.0}
#                 )
#                 if dispatched["qty"] < m["qty"] or dispatched["pallet_qty"] < m["pallet_qty"]:
#                     materials_done = False
#                     break

#         if not (containers_done and materials_done):
#             pending_routes.append(r.as_dict() if hasattr(r, "as_dict") else dict(r))

#     # 4. Build Pending Containers
#     pending_containers = []
#     if all_so_containers and pending_routes:
#         for c in all_so_containers:
#             c_no = c["container_number"]
#             if not c_no:
#                 pending_containers.append({
#                     "container_number": "",
#                     "container_type": c["container_type"],
#                     "container_weight": c["container_weight"],
#                     "container_seal":c["container_seal"]
#                 })
#             else:
#                 has_pending = False
#                 for r in pending_routes:
#                     r_master = (r.get("project_route") or r.get("route_master") or "").strip().upper()
#                     r_activity = (r.get("activity") or "").strip().upper()
#                     r_load = (r.get("loading") or "").strip().upper()
#                     r_offload = (r.get("off_loading") or "").strip().upper()
#                     r_key = (r_master, r_activity, r_load, r_offload)

#                     if (r_key, c_no) not in completed_combos:
#                         has_pending = True
#                         break
#                 if has_pending:
#                     pending_containers.append(c)

#     # 5. Build Pending Materials
#     pending_materials = []
#     if all_so_materials and pending_routes:
#         for m in all_so_materials:
#             max_balance_qty = 0.0
#             max_balance_pallet_qty = 0.0

#             for r in pending_routes:
#                 r_master = (r.get("project_route") or r.get("route_master") or "").strip().upper()
#                 r_activity = (r.get("activity") or "").strip().upper()
#                 r_load = (r.get("loading") or "").strip().upper()
#                 r_offload = (r.get("off_loading") or "").strip().upper()
#                 r_key = (r_master, r_activity, r_load, r_offload)

#                 disp = route_material_dispatched.get((r_key, m["key"]), {"qty": 0.0, "pallet_qty": 0.0})
#                 rem_qty = max(0.0, m["qty"] - disp["qty"])
#                 rem_pallet = max(0.0, m["pallet_qty"] - disp["pallet_qty"])

#                 if rem_qty > max_balance_qty:
#                     max_balance_qty = rem_qty
#                 if rem_pallet > max_balance_pallet_qty:
#                     max_balance_pallet_qty = rem_pallet

#             if max_balance_qty > 0 or max_balance_pallet_qty > 0:
#                 pending_materials.append({
#                     "unique_name": m["unique_name"],
#                     "material": m["material"],
#                     "customer_name": m["customer_name"],
#                     "qty": max_balance_qty,
#                     "pallet_qty": max_balance_pallet_qty,
#                 })

#     return {
#         "so": {
#             "customer": so.get("customer") or "",
#             "company": so.get("company") or "",
#             "project": so.get("custom_booking_project") or so.get("project") or "",
#             "customer_po": so.get("custom_order_number_or_cro_number") or so.get("po_no") or "",
#             "total_trip_km": so.get("custom_total_trip_km") or so.get("total_trip_km") or 0,
#             "total_diesel_cost": so.get("custom_total_diesel_cost") or so.get("total_diesel_cost") or 0,
#             "total_trip_amount": so.get("custom_total_trip_amount") or so.get("total_trip_amount") or 0,
#             "legs": so.get("custom_legs") or so.get("legs") or 0,
#             "custom_operation_template": so.get("custom_operation_template") or "",
#             "custom_operation_type": so.get("custom_operation_type") or "",
#             "custom_remarks": so.get("custom_remarks") or "",
#             "custom_to_type": so.get("custom_to_type") or "",
#             "custom_shipping_line": so.get("custom_shipping_line") or "",
#             "custom_vessel": so.get("custom_vessel") or "",
#             "custom_voy": so.get("custom_voy") or "",
#             "custom_pol": so.get("custom_pol") or "",
#             "custom_plant": so.get("custom_plant") or "",
#             "custom_vessel_departure_date": so.get("custom_vessel_departure_date") or "",
#         },
#         "pending_routes": pending_routes,
#         "pending_containers": pending_containers,
#         "pending_materials": pending_materials,
#     }

import re

def normalize_str(val):
    if not val:
        return ""
    # Replace non-breaking spaces (\u00a0) and multiple whitespace with single space
    return re.sub(r"\s+", " ", str(val)).strip().upper()

@frappe.whitelist()
def get_pending_so_details(sales_order, current_waybill=None):
    if not sales_order:
        return {}

    so = frappe.get_doc("Sales Order", sales_order)

    filters = {
        "booking_number": sales_order,
        "docstatus": ["!=", 2],
    }
    if current_waybill and not current_waybill.startswith("new-"):
        filters["name"] = ["!=", current_waybill]

    existing_pwbs = frappe.get_all("Project Waybill", filters=filters, pluck="name")

    completed_combos = set()
    used_container_numbers = set()
    route_material_dispatched = {}

    if existing_pwbs:
        routes = frappe.get_all(
            "Route Details",
            filters={"parent": ["in", existing_pwbs], "parenttype": "Project Waybill"},
            fields=["parent", "route_master", "activity", "loading", "off_loading"],
        )
        containers = frappe.get_all(
            "Waybill Container",
            filters={"parent": ["in", existing_pwbs], "parenttype": "Project Waybill"},
            fields=["parent", "container_number"],
        )
        materials = frappe.get_all(
            "Waybill Material Details",
            filters={"parent": ["in", existing_pwbs], "parenttype": "Project Waybill"},
            fields=["parent", "unique_name", "material", "customer_name", "qty", "pallet_qty"],
        )

        pwb_containers = {}
        for c in containers:
            c_no = normalize_str(c.get("container_number"))
            if c_no:
                used_container_numbers.add(c_no)
                pwb_containers.setdefault(c.parent, set()).add(c_no)

        pwb_materials = {}
        for m in materials:
            u_name = (m.get("unique_name") or "").strip()
            if not u_name:
                mat = normalize_str(m.get("material"))
                cust = normalize_str(m.get("customer_name"))
                u_name = f"{mat}::{cust}"

            pwb_materials.setdefault(m.parent, []).append({
                "key": u_name,
                "qty": flt(m.get("qty")),
                "pallet_qty": flt(m.get("pallet_qty")),
            })

        for r in routes:
            r_key = (
                normalize_str(r.get("route_master")),
                normalize_str(r.get("activity")),
                normalize_str(r.get("loading")),
                normalize_str(r.get("off_loading")),
            )
            c_list = pwb_containers.get(r.parent, set())
            if c_list:
                for c_no in c_list:
                    completed_combos.add((r_key, c_no))
            else:
                completed_combos.add((r_key, None))

            m_list = pwb_materials.get(r.parent, [])
            for m_item in m_list:
                combo_key = (r_key, m_item["key"])
                if combo_key not in route_material_dispatched:
                    route_material_dispatched[combo_key] = {"qty": 0.0, "pallet_qty": 0.0}
                route_material_dispatched[combo_key]["qty"] += m_item["qty"]
                route_material_dispatched[combo_key]["pallet_qty"] += m_item["pallet_qty"]

    # 1. Parse Sales Order Containers
    raw_containers = so.get("custom_containers") or []
    all_so_containers = []
    for c in raw_containers:
        c_no = normalize_str(c.get("container_no") or c.get("container_number"))
        all_so_containers.append({
            "container_number": c_no,
            "container_type": c.get("container_type") or "20DC",
            "container_weight": cint(c.get("container_weight") or 1000),
            "container_seal": c.get("container_seal"),
        })

    # 2. Parse Sales Order Materials
    raw_materials = so.get("custom_material_details") or []
    all_so_materials = []
    for m in raw_materials:
        u_name = (m.get("unique_name") or m.get("name") or "").strip()
        if not u_name:
            mat = normalize_str(m.get("material"))
            cust = normalize_str(m.get("customer_name"))
            u_name = f"{mat}::{cust}"

        all_so_materials.append({
            "key": u_name,
            "unique_name": u_name,
            "material": m.get("material") or "",
            "customer_name": m.get("customer_name") or "",
            "qty": flt(m.get("qty")),
            "pallet_qty": flt(m.get("pallet_qty")),
        })

    # 3. Parse Pending Routes
    raw_routes = so.get("custom_route_details") or []
    pending_routes = []

    for r in raw_routes:
        r_master = normalize_str(r.get("project_route") or r.get("route_master"))
        r_activity = normalize_str(r.get("activity"))
        r_load = normalize_str(r.get("loading"))
        r_offload = normalize_str(r.get("off_loading"))
        r_key = (r_master, r_activity, r_load, r_offload)

        # Check Containers
        assigned = [c for c in all_so_containers if c["container_number"]]
        unassigned = [c for c in all_so_containers if not c["container_number"]]

        containers_done = True
        if all_so_containers:
            containers_done = (
                len(unassigned) == 0
                and all((r_key, c["container_number"]) in completed_combos for c in assigned)
            )
        else:
            if not all_so_materials:
                containers_done = (r_key, None) in completed_combos

        # Check Materials
        materials_done = True
        if all_so_materials:
            for m in all_so_materials:
                dispatched = route_material_dispatched.get(
                    (r_key, m["key"]), {"qty": 0.0, "pallet_qty": 0.0}
                )
                # If any line still has remaining qty or pallets, this route is NOT done
                if (m["qty"] - dispatched["qty"]) > 0.001 or (m["pallet_qty"] - dispatched["pallet_qty"]) > 0.001:
                    materials_done = False
                    break

        # ONLY treat route as complete if BOTH containers and materials are completed
        if not (containers_done and materials_done):
            pending_routes.append(r.as_dict() if hasattr(r, "as_dict") else dict(r))

    # 4. Build Pending Containers
    pending_containers = []
    if all_so_containers and pending_routes:
        for c in all_so_containers:
            c_no = c["container_number"]
            if not c_no:
                pending_containers.append(c)
            else:
                has_pending = False
                for r in pending_routes:
                    r_master = normalize_str(r.get("project_route") or r.get("route_master"))
                    r_activity = normalize_str(r.get("activity"))
                    r_load = normalize_str(r.get("loading"))
                    r_offload = normalize_str(r.get("off_loading"))
                    r_key = (r_master, r_activity, r_load, r_offload)

                    if (r_key, c_no) not in completed_combos:
                        has_pending = True
                        break
                if has_pending:
                    pending_containers.append(c)

    # 5. Build Pending Materials
    pending_materials = []
    if all_so_materials and pending_routes:
        for m in all_so_materials:
            max_balance_qty = 0.0
            max_balance_pallet_qty = 0.0

            for r in pending_routes:
                r_master = normalize_str(r.get("project_route") or r.get("route_master"))
                r_activity = normalize_str(r.get("activity"))
                r_load = normalize_str(r.get("loading"))
                r_offload = normalize_str(r.get("off_loading"))
                r_key = (r_master, r_activity, r_load, r_offload)

                disp = route_material_dispatched.get((r_key, m["key"]), {"qty": 0.0, "pallet_qty": 0.0})
                rem_qty = max(0.0, m["qty"] - disp["qty"])
                rem_pallet = max(0.0, m["pallet_qty"] - disp["pallet_qty"])

                if rem_qty > max_balance_qty:
                    max_balance_qty = rem_qty
                if rem_pallet > max_balance_pallet_qty:
                    max_balance_pallet_qty = rem_pallet

            if max_balance_qty > 0.001 or max_balance_pallet_qty > 0.001:
                pending_materials.append({
                    "unique_name": m["unique_name"],
                    "material": m["material"],
                    "customer_name": m["customer_name"],
                    "qty": max_balance_qty,
                    "pallet_qty": max_balance_pallet_qty,
                })

    return {
        "so": {
            "customer": so.get("customer") or "",
            "company": so.get("company") or "",
            "project": so.get("custom_booking_project") or so.get("project") or "",
            "customer_po": so.get("custom_order_number_or_cro_number") or so.get("po_no") or "",
            "total_trip_km": so.get("custom_total_trip_km") or so.get("total_trip_km") or 0,
            "total_diesel_cost": so.get("custom_total_diesel_cost") or so.get("total_diesel_cost") or 0,
            "total_trip_amount": so.get("custom_total_trip_amount") or so.get("total_trip_amount") or 0,
            "legs": so.get("custom_legs") or so.get("legs") or 0,
            "custom_operation_template": so.get("custom_operation_template") or "",
            "custom_operation_type": so.get("custom_operation_type") or "",
            "custom_remarks": so.get("custom_remarks") or "",
            "custom_to_type": so.get("custom_to_type") or "",
            "custom_shipping_line": so.get("custom_shipping_line") or "",
            "custom_vessel": so.get("custom_vessel") or "",
            "custom_voy": so.get("custom_voy") or "",
            "custom_pol": so.get("custom_pol") or "",
            "custom_plant": so.get("custom_plant") or "",
            "custom_vessel_departure_date": so.get("custom_vessel_departure_date") or "",
            "custom_cro_number": so.get("custom_cro_number") or "",
            "custom_weight": so.get("custom_weight") or 0,
            "custom_material": so.get("custom_material") or "",
            "custom_shipment_type": so.get("custom_shipment_type") or "",
            "custom_trailer_type": so.get("custom_trailer_type") or "",
            "custom_truck_qty": so.get("custom_truck_qty") or 0,
            "custom_delivery_number": so.get("custom_delivery_number") or "",
            "custom_shipment_number": so.get("custom_shipment_number") or "",
        },
        "pending_routes": pending_routes,
        "pending_containers": pending_containers,
        "pending_materials": pending_materials,
    }

@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def get_project_operation_templates(doctype, txt, searchfield, start, page_len, filters):
    project = filters.get("project")
    if not project:
        return []

    return frappe.db.sql("""
        SELECT DISTINCT child.operation_template
        FROM `tabOperations Table` child
        WHERE child.parent = %(project)s
        AND child.parenttype = 'Project'
        AND child.operation_template LIKE %(txt)s
        ORDER BY child.operation_template ASC
        LIMIT %(page_len)s OFFSET %(start)s
    """, {
        "project": project,
        "txt": f"%{txt}%",
        "start": start,
        "page_len": page_len
    })

@frappe.whitelist()
def flag_submitted_child_records(docname, doctype):
    """
    Standalone function without 'self'.
    Fetches the doc, flags existing child rows, and saves the flag in the database.
    """
    if not docname or not doctype:
        frappe.throw(_("Missing required parameters: docname and doctype"))

    doc = frappe.get_doc(doctype, docname)

    if doc.docstatus != 1:
        frappe.throw(_("This action is only allowed on submitted documents."))

    tables = ['containers', 'route_details']

    for table_name in tables:
        child_rows = doc.get(table_name) or []
        for row in child_rows:
            if not row.is_submitted_record:
                # Update DB directly for submitted child records
                frappe.db.set_value(row.doctype, row.name, "is_submitted_record", 1)

    frappe.db.commit()
    return True

@frappe.whitelist()
def unflag_submitted_child_records(docname, doctype):
    if not docname or not doctype:
        frappe.throw(_("Missing required parameters: docname and doctype"))

    doc = frappe.get_doc(doctype, docname)

    if doc.docstatus != 1:
        frappe.throw(_("This action is only allowed on submitted documents."))

    tables = ['containers', 'route_details']

    for table_name in tables:
        child_rows = doc.get(table_name) or []
        for row in child_rows:
            if row.is_submitted_record:
                frappe.db.set_value(row.doctype, row.name, "is_submitted_record", 0, update_modified=False)

    # Touch parent modified timestamp so frm.reload_doc() detects the change
    frappe.db.set_value(doctype, docname, "modified", frappe.utils.now())
    frappe.db.commit()
    return True

import frappe
from frappe.utils import cint


@frappe.whitelist()
def get_previous_outsource_fleet(current_waybill=None, project=None, customer=None, transporter=None):
    """
    Retrieves the most recent vehicle and driver from previous Project Waybills 
    where outsource_transport is enabled.
    """
    base_filters = [
        ["outsource_transport", "=", 1],
        ["docstatus", "<", 2],
    ]

    if current_waybill and frappe.db.exists("Project Waybill", current_waybill):
        base_filters.append(["name", "!=", current_waybill])

    # Contextual priority: Transporter -> Project -> Customer
    context_filters = list(base_filters)
    if transporter:
        context_filters.append(["transporter", "=", transporter])
    elif project:
        context_filters.append(["project", "=", project])
    elif customer:
        context_filters.append(["customer", "=", customer])

    data = frappe.db.get_value(
        "Project Waybill",
        filters=context_filters,
        fieldname=["vehicle", "driver"],
        as_dict=True,
        order_by="creation desc",
    )

    # Fallback to the latest global outsourced record if no contextual match was found
    if not data and (transporter or project or customer):
        data = frappe.db.get_value(
            "Project Waybill",
            filters=base_filters,
            fieldname=["vehicle", "driver"],
            as_dict=True,
            order_by="creation desc",
        )

    return data or {}

import json

@frappe.whitelist()
def get_or_create_reverse_route(project_name, row_data):
    if isinstance(row_data, str):
        row_data = json.loads(row_data)

    raw_loading = (row_data.get("loading") or "").strip()
    raw_off_loading = (row_data.get("off_loading") or "").strip()

    if not raw_loading or not raw_off_loading:
        frappe.throw(_("Loading and Off Loading are required to process a RoundTrip."))

    reverse_loading = raw_off_loading
    reverse_off_loading = raw_loading

    # 1. Pull metrics from Project master if current row has 0 values
    km = flt(row_data.get("km"))
    fuel_average = flt(row_data.get("fuel_average")) or 2.7
    diesel_price = flt(row_data.get("diesel_price")) or 1.79
    trip_amount = flt(row_data.get("trip_amount"))
    required_time = flt(row_data.get("required_time"))
    revenue = flt(row_data.get("revenue"))
    lolo = flt(row_data.get("lolo"))

    if (not km or not trip_amount) and project_name:
        proj_leg = frappe.db.get_value(
            "Fleet Route",
            {
                "parent": project_name,
                "parentfield": "custom_fleeto_project_routes",
                "loading": raw_loading,
                "off_loading": raw_off_loading,
            },
            ["km", "fuel_average", "diesel_price", "trip_amount", "required_time", "revenue", "lolo"],
            as_dict=True,
        )
        if proj_leg:
            km = flt(proj_leg.km) or km
            fuel_average = flt(proj_leg.fuel_average) or fuel_average
            diesel_price = flt(proj_leg.diesel_price) or diesel_price
            trip_amount = flt(proj_leg.trip_amount) or trip_amount
            required_time = flt(proj_leg.required_time) or required_time
            revenue = flt(proj_leg.revenue) or revenue
            lolo = flt(proj_leg.lolo) or lolo

    diesel_liters = round(km / fuel_average, 2) if fuel_average else 0
    diesel_amount = round(diesel_liters * diesel_price, 2)

    # 2. Check or create Transport Route master
    suggested_route_name = f"{reverse_loading.upper()} / {reverse_off_loading.upper()}"
    existing_route = frappe.db.get_value(
        "Transport Route",
        {"loading": reverse_loading.upper(), "off_loading": reverse_off_loading.upper()},
        "name",
    )

    if not existing_route:
        if frappe.db.exists("Transport Route", suggested_route_name):
            existing_route = suggested_route_name
        else:
            new_tr = frappe.get_doc({
                "doctype": "Transport Route",
                "route_name": suggested_route_name,
                "loading": reverse_loading.upper(),
                "off_loading": reverse_off_loading.upper(),
                "route_type": "OneWay",
                "route_region": "Local",
                "activity": row_data.get("activity") or "Empty Collection",
            })
            new_tr.insert(ignore_permissions=True)
            existing_route = new_tr.name

    # 3. Sync to Project (custom_fleeto_project_routes) so waybill_route_query validates it
    if project_name and frappe.db.exists("Project", project_name):
        try:
            project = frappe.get_doc("Project", project_name)
            already_in_project = any(
                (r.loading or "").strip().upper() == reverse_loading.upper()
                and (r.off_loading or "").strip().upper() == reverse_off_loading.upper()
                for r in project.custom_fleeto_project_routes
            )
            if not already_in_project:
                project.append("custom_fleeto_project_routes", {
                    "transport_route": existing_route,
                    "route_name": existing_route,
                    "loading": reverse_loading,
                    "off_loading": reverse_off_loading,
                    "route_type": "OneWay",
                    "km": km,
                    "fuel_average": fuel_average,
                    "diesel_liters": diesel_liters,
                    "diesel_price": diesel_price,
                    "diesel_amount": diesel_amount,
                    "trip_amount": trip_amount,
                    "required_time": required_time,
                    "revenue": revenue,
                    "lolo": lolo,
                })
                project.save(ignore_permissions=True)
        except Exception as e:
            frappe.log_error(f"Error syncing to Project: {str(e)}")

    # Return with 'project_route' populated
    return {
        "status": "success",
        "row": {
            "route_master": existing_route,
            "transport_route": existing_route,
            "route_name": existing_route,
            "loading": reverse_loading,
            "off_loading": reverse_off_loading,
            "route_type": "OneWay",
            "km": km,
            "fuel_average": fuel_average,
            "diesel_liters": diesel_liters,
            "diesel_price": diesel_price,
            "diesel_amount": diesel_amount,
            "trip_amount": trip_amount,
            "required_time": required_time,
            "revenue": revenue,
            "lolo": lolo,
        },
    }


def flt(val):
    try:
        return float(val) if val is not None else 0.0
    except (ValueError, TypeError):
        return 0.0

@frappe.whitelist()
def search_sales_orders_for_waybill():
    return frappe.db.sql("""
        SELECT 
            so.name,
            so.customer,
            so.project,
            so.custom_booking_project,
            so.custom_order_number_or_cro_number,
            so.custom_cro_number,
            so.custom_operation_type,
            GROUP_CONCAT(DISTINCT bc.container_number SEPARATOR ', ') AS container_numbers
        FROM `tabSales Order` so
        LEFT JOIN `tabBooking Container` bc 
            ON bc.parent = so.name 
            AND bc.parentfield = 'custom_containers'
            AND IFNULL(bc.container_number, '') != ''
        WHERE so.docstatus = 1
        GROUP BY so.name
        ORDER BY so.creation DESC
        LIMIT 50
    """, as_dict=True)