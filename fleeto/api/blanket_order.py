import frappe
from collections import defaultdict
from frappe import _ as __

@frappe.whitelist()
def get_waybill_items_for_blanket_order(customer, project, from_date, to_date, blanket_order):
    # 1. Fetch matching Delivered Waybills
    waybills = frappe.get_all(
        "Project Waybill",
        filters={
            "customer": customer,
            "project": project,
            "status": "Delivered",
            "docstatus": ["in", [0, 1]],
            "posting_date": ["between", [from_date, to_date]]
        },
        fields=["name", "posting_date", "operation_type", "creation"],
        order_by="posting_date asc, creation asc"
    )

    if not waybills:
        frappe.msgprint(__("No delivered Project Waybills found matching customer, project, and dates."))
        return {"status": "no_records", "rows_added": 0}

    waybill_names = [wb.name for wb in waybills]

    # 2. Fetch Containers and Route Details
    containers = frappe.get_all(
        "Waybill Container",
        filters={"parent": ["in", waybill_names]},
        fields=["parent", "container_number", "container_type"]
    )
    
    routes = frappe.get_all(
        "Route Details",
        filters={"parent": ["in", waybill_names]},
        fields=["parent", "route_master", "loading", "off_loading", "activity"]
    )

    wb_container_map = {c.parent: c.container_number for c in containers if c.container_number}
    wb_route_map = {r.parent: r for r in routes}

    # Group executed legs chronologically per container_number
    container_legs = defaultdict(list)
    for wb in waybills:
        wb_id = wb.name
        c_no = wb_container_map.get(wb_id)
        r_info = wb_route_map.get(wb_id)
        
        container_key = c_no if c_no else f"NO_CONTAINER_{wb_id}"
        
        if r_info:
            container_legs[container_key].append({
                "waybill": wb_id,
                "route_master": r_info.route_master,
                "loading": (r_info.loading or "").strip().lower(),
                "off_loading": (r_info.off_loading or "").strip().lower(),
                "activity": (r_info.activity or "").strip().lower(),
                "operation_type": (wb.operation_type or "").strip().lower()
            })

    # 3. Fetch Pricing Rule Templates for this Project
    templates = frappe.get_all(
        "Operation Pricing Rule Template",
        filters={"project": project},
        fields=["name", "title", "item_code", "item_name", "rate", "uom"]
    )

    if not templates:
        frappe.msgprint(__("No Operation Pricing Rule Templates found for Project: {0}").format(project))
        return {"status": "no_templates", "rows_added": 0}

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
                    "leg": l.leg,
                    "loading": (l.loading or "").strip().lower(),
                    "off_loading": (l.off_loading or "").strip().lower(),
                    "activity": (l.activity or "").strip().lower(),
                    "operation_type": (l.operation_type or "").strip().lower()
                } for l in legs
            ],
            "leg_count": len(legs)
        })

    template_details.sort(key=lambda x: x["leg_count"], reverse=True)

    # 4. Pattern match sequential container legs & collect waybills
    item_summary = defaultdict(lambda: {
        "qty": 0,
        "rate": 0,
        "item_code": "",
        "item_name": "",
        "uom": "",
        "template": "",
        "waybills": set()
    })

    for c_no, executed_legs in container_legs.items():
        matched_indices = set()

        for t_info in template_details:
            t_legs = t_info["legs"]
            t_len = len(t_legs)
            if t_len == 0:
                continue

            for i in range(len(executed_legs) - t_len + 1):
                indices = list(range(i, i + t_len))
                if any(idx in matched_indices for idx in indices):
                    continue

                is_match = True
                matched_wb_ids = []

                for step, t_leg in enumerate(t_legs):
                    ex_leg = executed_legs[i + step]
                    
                    route_match = (t_leg["leg"] == ex_leg["route_master"]) if t_leg["leg"] else (
                        t_leg["loading"] == ex_leg["loading"] and t_leg["off_loading"] == ex_leg["off_loading"]
                    )
                    act_match = not t_leg["activity"] or (t_leg["activity"] == ex_leg["activity"])
                    op_match = not t_leg["operation_type"] or (t_leg["operation_type"] == ex_leg["operation_type"])

                    if not (route_match and act_match and op_match):
                        is_match = False
                        break
                    
                    matched_wb_ids.append(ex_leg["waybill"])

                if is_match:
                    matched_indices.update(indices)
                    tmpl = t_info["template"]
                    key = tmpl.name
                    item_summary[key]["qty"] += 1
                    item_summary[key]["rate"] = tmpl.rate
                    item_summary[key]["item_code"] = tmpl.item_code
                    item_summary[key]["item_name"] = tmpl.item_name
                    item_summary[key]["uom"] = tmpl.uom
                    item_summary[key]["template"] = tmpl.name
                    item_summary[key]["waybills"].update(matched_wb_ids)

    if not item_summary:
        frappe.msgprint(__("Delivered waybills found ({0}), but none matched the leg sequences in your Pricing Templates.").format(len(waybills)))
        return {"status": "no_match", "rows_added": 0}

    # 5. Populate Blanket Order items with tracked waybills
    bo_doc = frappe.get_doc("Blanket Order", blanket_order)
    bo_doc.set("items", [])

    for tmpl_name, data in item_summary.items():
        sorted_waybills = sorted(list(data["waybills"]))
        bo_doc.append("items", {
            "item_code": data["item_code"],
            "item_name": data["item_name"],
            "qty": data["qty"],
            "rate": data["rate"],
            "custom_uom": data["uom"],
            "custom_operation_price_rule_template": data["template"],
            "custom_waybills": ", ".join(sorted_waybills)
        })

    bo_doc.save()
    return {"status": "success", "rows_added": len(item_summary)}

from frappe.model.mapper import get_mapped_doc

@frappe.whitelist()
def make_sales_invoice(source_name, target_doc=None):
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
                    "docstatus": ["=", 1]  # Source Blanket Order must be submitted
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
                }
            }
        },
        target_doc
    )

    return doclist