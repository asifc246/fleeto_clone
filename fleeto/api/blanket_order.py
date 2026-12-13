import json
from collections import defaultdict
import frappe
from frappe import _ as __
from frappe.utils import cint
from frappe.model.mapper import get_mapped_doc


def _get_project_waybill_matching_data(
    blanket_order,
    customer=None,
    project=None,
    from_date=None,
    to_date=None,
    include_non_delivered=0,
    selected_waybills=None
):
    """
    Fetches templates strictly present in the Blanket Order items child table
    and matches against Waybills, handling multiple containers and multiple routes per Waybill.
    """
    bo_doc = frappe.get_doc("Blanket Order", blanket_order)
    customer = customer or bo_doc.customer
    project = project or bo_doc.custom_project

    # Extract distinct templates present in the Blanket Order items child table
    item_template_names = list({
        row.custom_operation_price_rule_template
        for row in bo_doc.items
        if row.custom_operation_price_rule_template
    })

    if not item_template_names:
        return {
            "bo_doc": bo_doc,
            "templates": [],
            "template_details": [],
            "matched_waybill_rows": [],
            "item_summary": {}
        }

    # Fetch only the templates defined in Blanket Order items
    templates = frappe.get_all(
        "Operation Pricing Rule Template",
        filters={"name": ["in", item_template_names]},
        fields=["name", "title", "item_code", "item_name", "rate", "uom"]
    )

    item_summary = {
        t.name: {
            "qty": 0,
            "rate": t.rate or 0,
            "item_code": t.item_code,
            "item_name": t.item_name,
            "uom": t.uom,
            "template": t.name,
            "waybills": set()
        } for t in templates
    }

    template_details = []
    for t in templates:
        legs = frappe.get_all(
            "Operation Pricing Rule Table",
            filters={"parent": t.name},
            fields=["leg", "loading", "off_loading", "operation_type", "activity"],
            order_by="idx asc"
        )
        template_details.append({
            "template": t,
            "legs": [
                {
                    "leg": (l.leg or "").strip().lower(),
                    "loading": (l.loading or "").strip().lower(),
                    "off_loading": (l.off_loading or "").strip().lower(),
                    "activity": (l.activity or "").strip().lower(),
                    "operation_type": (l.operation_type or "").strip().lower()
                } for l in legs
            ],
            "leg_count": len(legs)
        })

    # Prioritize multi-leg templates first (Greedy matching)
    template_details.sort(key=lambda x: x["leg_count"], reverse=True)

    wb_filters = {
        "customer": customer,
        "project": project,
        "docstatus": 1
    }

    if selected_waybills:
        wb_filters["name"] = ["in", selected_waybills]
    else:
        if from_date and to_date:
            wb_filters["posting_date"] = ["between", [from_date, to_date]]
        elif from_date:
            wb_filters["posting_date"] = [">=", from_date]
        elif to_date:
            wb_filters["posting_date"] = ["<=", to_date]

        if not cint(include_non_delivered):
            wb_filters["status"] = "Delivered"

    waybills = frappe.get_all(
        "Project Waybill",
        filters=wb_filters,
        fields=["name", "posting_date", "status", "operation_type", "creation"],
        order_by="posting_date asc, creation asc"
    )

    if not waybills:
        return {
            "bo_doc": bo_doc,
            "templates": templates,
            "template_details": template_details,
            "matched_waybill_rows": [],
            "item_summary": item_summary
        }

    waybill_names = [wb.name for wb in waybills]
    wb_dict = {wb.name: wb for wb in waybills}

    # Fetch all containers for the matched waybills
    containers = frappe.get_all(
        "Waybill Container",
        filters={"parent": ["in", waybill_names]},
        fields=["parent", "container_number", "container_type"],
        order_by="idx asc"
    )

    # Fetch all routes/legs for the matched waybills
    routes = frappe.get_all(
        "Route Details",
        filters={"parent": ["in", waybill_names]},
        fields=["parent", "route_master", "loading", "off_loading", "activity"],
        order_by="idx asc"
    )

    # Map containers by waybill
    wb_containers_map = defaultdict(list)
    for c in containers:
        c_no = (c.container_number or "").strip()
        if c_no:
            wb_containers_map[c.parent].append(c_no)

    # Map ordered routes by waybill
    wb_routes_map = defaultdict(list)
    for r in routes:
        wb_routes_map[r.parent].append(r)

    # Build container execution history
    # Key: (container_number, waybill_id) to ensure isolated matching per container execution
    container_legs = defaultdict(list)

    for wb in waybills:
        wb_id = wb.name
        c_list = wb_containers_map.get(wb_id, [])
        r_list = wb_routes_map.get(wb_id, [])

        if not r_list:
            continue

        for r_info in r_list:
            leg_data = {
                "waybill": wb_id,
                "route_master": (r_info.route_master or "").strip().lower(),
                "loading": (r_info.loading or "").strip().lower(),
                "off_loading": (r_info.off_loading or "").strip().lower(),
                "activity": (r_info.activity or "").strip().lower(),
                "operation_type": (wb.operation_type or "").strip().lower()
            }

            if c_list:
                # Distribute each route leg to every container loaded on this waybill
                for c_no in c_list:
                    container_legs[c_no].append(leg_data)
            else:
                # Fallback for waybills without container numbers (bulk/loose cargo)
                container_legs[f"NO_CONTAINER_{wb_id}"].append(leg_data)

    def leg_matches(t_leg, ex_leg):
        route_match = (t_leg["leg"] == ex_leg["route_master"]) if t_leg["leg"] else (
            t_leg["loading"] == ex_leg["loading"] and t_leg["off_loading"] == ex_leg["off_loading"]
        )
        act_match = not t_leg["activity"] or (t_leg["activity"] == ex_leg["activity"])
        op_match = not t_leg["operation_type"] or (t_leg["operation_type"] == ex_leg["operation_type"])
        return route_match and act_match and op_match

    matched_waybill_ids = set()

    # Match templates against each container's sequential leg history
    for c_no, executed_legs in container_legs.items():
        used_leg_indices = set()

        for t_info in template_details:
            t_legs = t_info["legs"]
            t_len = len(t_legs)
            if t_len == 0:
                continue

            while True:
                available_indices = [idx for idx in range(len(executed_legs)) if idx not in used_leg_indices]
                if len(available_indices) < t_len:
                    break

                matched_subset = []
                temp_used = set()

                for t_leg in t_legs:
                    found_idx = None
                    for idx in available_indices:
                        if idx not in temp_used and leg_matches(t_leg, executed_legs[idx]):
                            found_idx = idx
                            break
                    if found_idx is not None:
                        temp_used.add(found_idx)
                        matched_subset.append(found_idx)
                    else:
                        break

                if len(matched_subset) == t_len:
                    used_leg_indices.update(matched_subset)
                    tmpl = t_info["template"]
                    key = tmpl.name
                    item_summary[key]["qty"] += 1
                    for idx in matched_subset:
                        wb_name = executed_legs[idx]["waybill"]
                        item_summary[key]["waybills"].add(wb_name)
                        matched_waybill_ids.add(wb_name)
                else:
                    break

    matched_rows = []
    for wb_id in matched_waybill_ids:
        wb = wb_dict.get(wb_id)
        if wb:
            matched_rows.append({
                "name": wb.name,
                "posting_date": wb.posting_date,
                "status": wb.status,
                "operation_type": wb.operation_type
            })

    matched_rows.sort(key=lambda x: x["posting_date"] or "", reverse=True)

    return {
        "bo_doc": bo_doc,
        "templates": templates,
        "matched_waybill_rows": matched_rows,
        "item_summary": item_summary
    }


@frappe.whitelist()
def get_waybills_for_dialog(
    blanket_order,
    customer=None,
    project=None,
    from_date=None,
    to_date=None,
    include_non_delivered=0
):
    """Returns only Project Waybills that match the templates defined in Blanket Order items."""
    data = _get_project_waybill_matching_data(
        blanket_order=blanket_order,
        customer=customer,
        project=project,
        from_date=from_date,
        to_date=to_date,
        include_non_delivered=include_non_delivered
    )
    return data.get("matched_waybill_rows", [])


@frappe.whitelist()
def get_waybill_items_for_blanket_order(
    blanket_order,
    customer=None,
    project=None,
    from_date=None,
    to_date=None,
    waybills=None,
    fetch_automatically=0,
    include_non_delivered=0
):
    if isinstance(waybills, str):
        try:
            waybills = json.loads(waybills)
        except Exception:
            waybills = [w.strip() for w in waybills.split(",") if w.strip()]
    waybills = waybills or []

    matching_result = _get_project_waybill_matching_data(
        blanket_order=blanket_order,
        customer=customer,
        project=project,
        from_date=from_date,
        to_date=to_date,
        include_non_delivered=include_non_delivered,
        selected_waybills=None if cint(fetch_automatically) else waybills
    )

    bo_doc = matching_result.get("bo_doc")
    item_summary = matching_result.get("item_summary", {})

    if not item_summary:
        frappe.msgprint(__("No Operation Pricing Rule Templates are selected in the Items table."))
        return {"status": "no_templates", "rows_added": 0}

    # Update existing rows in the items table
    for row in bo_doc.items:
        template_name = row.custom_operation_price_rule_template
        if template_name and template_name in item_summary:
            data = item_summary[template_name]
            sorted_waybills = sorted(list(data["waybills"])) if data["waybills"] else []

            row.qty = data["qty"]
            row.rate = data["rate"]
            row.custom_waybills = ", ".join(sorted_waybills) if sorted_waybills else ""
        else:
            row.qty = 0
            row.custom_waybills = ""

    bo_doc.save()
    return {"status": "success", "rows_added": len(bo_doc.items)}


@frappe.whitelist()
def make_sales_invoice(source_name, target_doc=None):
    def set_missing_values(source, target):
        target.run_method("set_missing_values")
        target.run_method("calculate_taxes_and_totals")

    doclist = get_mapped_doc(
        "Blanket Order",
        source_name,
        {
            "Blanket Order": {
                "doctype": "Sales Invoice",
                "field_map": {
                    "customer": "customer",
                    "company": "company",
                    "custom_project": "project"
                },
                "validation": {
                    "docstatus": ["in", [0, 1]]
                }
            },
            "Blanket Order Item": {
                "doctype": "Sales Invoice Item",
                "field_map": {
                    "name": "blanket_order_item",
                    "parent": "blanket_order",
                    "item_code": "item_code",
                    "item_name": "item_name",
                    "qty": "qty",
                    "rate": "rate",
                    "custom_uom": "uom",
                    "custom_operation_price_rule_template": "custom_operation_price_rule_template",
                    "custom_waybills": "custom_waybills"
                },
                "condition": lambda doc: doc.qty > 0
            }
        },
        target_doc,
        set_missing_values
    )

    return doclist