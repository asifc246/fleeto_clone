# Copyright (c) 2026, atta and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import date_diff, cstr

def execute(filters=None):
    columns = get_columns()
    data = get_data(filters)
    return columns, data

def get_columns():
    return [
        {"fieldname": "customer", "label": "Customer", "fieldtype": "Link", "options": "Customer", "width": 140},
        {"fieldname": "order_no", "label": "Order No", "fieldtype": "Data", "width": 120},
        {"fieldname": "waybill", "label": "EIR/WAYBILL", "fieldtype": "Link", "options": "Project Waybill", "width": 150},
        {"fieldname": "container_number", "label": "Container No", "fieldtype": "Data", "width": 120},
        {"fieldname": "size", "label": "Size", "fieldtype": "Data", "width": 80},
        {"fieldname": "is_empty", "label": "F/E", "fieldtype": "Data", "width": 60},
        {"fieldname": "gate_in_date", "label": "Gate In Date", "fieldtype": "Date", "width": 110},
        {"fieldname": "gate_in_time", "label": "Gate In Time", "fieldtype": "Time", "width": 100},
        {"fieldname": "gate_out_date", "label": "Gate Out Date", "fieldtype": "Date", "width": 110},
        {"fieldname": "gate_out_time", "label": "Gate Out Time", "fieldtype": "Time", "width": 100},
        {"fieldname": "no_days", "label": "No Days", "fieldtype": "Int", "width": 80},
        {"fieldname": "transporter", "label": "Transporter", "fieldtype": "Link", "options": "Supplier", "width": 120},
        {"fieldname": "truck_no", "label": "Truck No", "fieldtype": "Link", "options": "Vehicle", "width": 100},
        {"fieldname": "driver_name", "label": "Driver Name", "fieldtype": "Data", "width": 140},
        {"fieldname": "load_place", "label": "Load Place", "fieldtype": "Data", "width": 120},
        {"fieldname": "unload_place", "label": "Unload Place", "fieldtype": "Data", "width": 120}
    ]

def get_data(filters):
    conditions = ""
    if filters:
        if filters.get("customer"):
            conditions += f" AND w.customer = '{filters.get('customer')}'"
        if filters.get("project_waybill"):
            conditions += f" AND w.name = '{filters.get('project_waybill')}'"
        # إضافة فلتر المشروع إلى بوليصة الشحن
        if filters.get("project"):
            conditions += f" AND w.project = '{filters.get('project')}'"

    waybills_sql = f"""
        SELECT
            w.customer, w.customer_po as order_no, w.name as waybill,
            w.transporter, w.vehicle as truck_no, w.driver_name, 
            w.loading_location as load_place, w.delivery_location as unload_place,
            w.operation_type,
            c.container_number, c.container_type as size
        FROM
            `tabProject Waybill` w
        INNER JOIN
            `tabWaybill Container` c ON c.parent = w.name
        WHERE
            w.docstatus = 1 {conditions}
    """
    data = frappe.db.sql(waybills_sql, as_dict=True)

    # تجهيز فلاتر EIR
    eir_filters = {"docstatus": 1} # يمكن تغييرها إلى ["in", [0, 1]] لظهور المسودات
    
    # إضافة فلتر الساحة (Yard) إذا تم اختياره
    if filters and filters.get("yard"):
        eir_filters["yard"] = filters.get("yard")

    eirs = frappe.db.get_all(
        "EIR",
        filters=eir_filters,
        fields=["project_waybill", "container_number", "gate_pass_type", "date_and_time"]
    )

    eir_map = {}
    for eir in eirs:
        wb_key = cstr(eir.project_waybill).strip().upper()
        cnt_key = cstr(eir.container_number).strip().upper()
        key = (wb_key, cnt_key)
        
        if key not in eir_map:
            eir_map[key] = {"IN": None, "OUT": None}
        
        eir_map[key][eir.gate_pass_type] = eir.date_and_time

    final_data = []
    
    for row in data:
        if row.operation_type == "EMPTY CONTAINER":
            row.is_empty = "E"
        elif row.operation_type == "FULL CONTAINER":
            row.is_empty = "F"
        else:
            row.is_empty = "-"

        wb_row = cstr(row.waybill).strip().upper()
        cnt_row = cstr(row.container_number).strip().upper()
        key = (wb_row, cnt_row)
        
        movement = eir_map.get(key, {})
        
        # إذا تم تفعيل فلتر الساحة، وهذه الحاوية لا تمتلك أي حركة في هذه الساحة، قم بتخطيها
        if filters and filters.get("yard") and not movement:
            continue
        
        gate_in = movement.get("IN")
        gate_out = movement.get("OUT")

        if gate_in:
            row.gate_in_date = gate_in.date()
            row.gate_in_time = gate_in.time()
        
        if gate_out:
            row.gate_out_date = gate_out.date()
            row.gate_out_time = gate_out.time()
            
        if gate_in and gate_out:
            row.no_days = date_diff(gate_out.date(), gate_in.date())
        else:
            row.no_days = 0
            
        final_data.append(row)

    return final_data