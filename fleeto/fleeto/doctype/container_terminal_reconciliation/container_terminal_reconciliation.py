import frappe
from frappe.model.document import Document
from frappe.utils.file_manager import get_file_path
from frappe.utils import time_diff_in_hours, now_datetime
from datetime import datetime
import pandas as pd

class ContainerTerminalReconciliation(Document):
    def validate(self):
        if self.excel_file:
            self.execute_reconciliation()

    def parse_sheet_data(self, file_url, is_gate_out=False):
        """دالة ذكية لقراءة شيت الحاويات والتفاصيل وتجاوز جداول الـ Pivot"""
        file_path = get_file_path(file_url)
        excel_app = pd.ExcelFile(file_path)
        target_df = None
        header_row_idx = 0

        for sheet in excel_app.sheet_names:
            df_preview = pd.read_excel(file_path, sheet_name=sheet, header=None)
            for idx, row in df_preview.head(20).iterrows():
                row_str = " ".join([str(x).strip().upper() for x in row.values if pd.notna(x)])
                if ("UNIT NBR" in row_str or "CONTAINER" in row_str) and "COUNT OF" not in row_str:
                    header_row_idx = idx
                    target_df = pd.read_excel(file_path, sheet_name=sheet, skiprows=header_row_idx)
                    break
            if target_df is not None:
                break

        if target_df is None:
            return {}

        df = target_df
        df.columns = [str(c).strip() for c in df.columns]

        # تحديد عمود الحاوية
        unit_col = next((c for c in df.columns if c.strip().upper() == "UNIT NBR"), None)
        if not unit_col:
            unit_col = next((c for c in df.columns if "UNIT NBR" in c.upper() and "COUNT" not in c.upper()), None)

        time_col = next((c for c in df.columns if "TIME" in c.upper()), None)
        v_state_col = next((c for c in df.columns if "V-STATE" in c.upper() or "STATE" in c.upper()), None)
        obd_col = next((c for c in df.columns if "OBD" in c.upper()), None)
        truck_col = next((c for c in df.columns if "VISIT" in c.upper() or "TRUCK" in c.upper()), None)
        transporter_col = next((c for c in df.columns if "TRUCKING" in c.upper() or "TRANSPORTER" in c.upper()), None)

        # فلترة Departed لملفات الخروج فقط
        if is_gate_out and v_state_col:
            df = df[df[v_state_col].astype(str).str.strip().str.upper() == "DEPARTED"]

        records = {}
        for _, row in df.iterrows():
            cont_no = str(row.get(unit_col, "")).strip().upper()
            if not cont_no or cont_no in ["NAN", "NONE", ""] or not any(char.isdigit() for char in cont_no):
                continue
            
            clean_cont = cont_no.replace(" ", "").replace("-", "")
            
            raw_time = str(row.get(time_col, "")).strip() if time_col else ""
            parsed_time = None
            try:
                parsed_time = datetime.strptime(raw_time, "%y-%b-%d %H%M")
            except Exception:
                parsed_time = now_datetime()

            records[clean_cont] = {
                "container_no": cont_no,
                "time": parsed_time,
                "obd": str(row.get(obd_col, "")) if obd_col else "",
                "truck": str(row.get(truck_col, "")) if truck_col else "",
                "transporter": str(row.get(transporter_col, "")) if transporter_col else ""
            }
        return records

    def execute_reconciliation(self):
        # 1. قراءة ملف Gate-Out
        gate_out_data = self.parse_sheet_data(self.excel_file, is_gate_out=True)
        
        # 2. قراءة ملف Gate-In (إن وُجد)
        gate_in_data = {}
        if getattr(self, "gate_in_file", None):
            gate_in_data = self.parse_sheet_data(self.gate_in_file, is_gate_out=False)

        # تفريغ الجداول الفرعية الأربعة
        self.set("matched_containers", [])
        self.set("pending_yard_containers", [])
        self.set("direct_sea_containers", [])
        self.set("unmatched_containers", [])

        # 3. جلب جميع حاويات بوالص الشحن المعتمدة
        system_containers = frappe.db.sql("""
            SELECT 
                wc.name AS row_id,
                wc.parent AS waybill_id,
                UPPER(REPLACE(REPLACE(TRIM(wc.container_number), ' ', ''), '-', '')) AS clean_cont,
                wc.container_number,
                pw.customer,
                pw.status,
                pw.material_movement,
                pw.posting_date
            FROM 
                `tabWaybill Container` wc
            INNER JOIN 
                `tabProject Waybill` pw ON wc.parent = pw.name
            WHERE 
                wc.parenttype = 'Project Waybill'
                AND pw.docstatus < 2
        """, as_dict=True)

        matched_system_keys = set()
        wc_meta = frappe.get_meta("Waybill Container")

        for row in system_containers:
            c_key = row.clean_cont
            has_in = c_key in gate_in_data
            has_out = c_key in gate_out_data

            # الحالة 3: دخلت البحر مباشرة (Direct to Sea)
            if (row.material_movement == "Direct" and has_out) or (has_out and not has_in and getattr(self, "gate_in_file", None)):
                matched_system_keys.add(c_key)
                out_info = gate_out_data[c_key]
                self.append("direct_sea_containers", {
                    "container_number": row.container_number,
                    "project_waybill": row.waybill_id,
                    "customer": row.customer,
                    "time_out": out_info["time"],
                    "out_obd": out_info["obd"],
                    "vehicle_plate": out_info["truck"]
                })
                self.mark_released(row.row_id, out_info["time"], wc_meta)
                self.check_waybill_invoicing_readiness(row.waybill_id)

            # الحالة 2: دخلت المحطة وخزنت ثم خرجت للبحر (Staged & Loaded)
            elif has_out:
                matched_system_keys.add(c_key)
                out_info = gate_out_data[c_key]
                in_time = gate_in_data[c_key]["time"] if has_in else None
                
                # حساب أيام التخزين إن توفر وقت الدخول والخروج
                dwell = 0
                if in_time and out_info["time"]:
                    dwell = max(0, int(time_diff_in_hours(out_info["time"], in_time) / 24))

                self.append("matched_containers", {
                    "container_number": row.container_number,
                    "project_waybill": row.waybill_id,
                    "customer": row.customer,
                    "time_out": out_info["time"],
                    "out_obd": out_info["obd"],
                    "vehicle_plate": out_info["truck"],
                    "transporter_name": out_info["transporter"]
                })
                self.mark_released(row.row_id, out_info["time"], wc_meta)
                self.check_waybill_invoicing_readiness(row.waybill_id)

            # الحالة 1: دخلت عندهم ولم تخرج بعد (In Yard / Pending)
            elif has_in and not has_out:
                in_time = gate_in_data[c_key]["time"]
                dwell = max(0, int(time_diff_in_hours(now_datetime(), in_time) / 24)) if in_time else 0

                self.append("pending_yard_containers", {
                    "container_number": row.container_number,
                    "project_waybill": row.waybill_id,
                    "customer": row.customer,
                    "time_in": in_time,
                    "dwell_days": dwell,
                    "vehicle_plate": gate_in_data[c_key]["truck"]
                })

        # 4. الحاويات التي خرجت في المحطة ولكن لم يتم العثور عليها في النظام
        for c_key, out_info in gate_out_data.items():
            if c_key not in matched_system_keys:
                self.append("unmatched_containers", {
                    "container_number": out_info["container_no"],
                    "time_out": out_info["time"],
                    "out_obd": out_info["obd"],
                    "vehicle_plate": out_info["truck"]
                })

        # الإحصائيات
        self.total_departed_containers = len(gate_out_data)
        self.total_matched_containers = len(self.matched_containers)
        self.total_direct_sea_containers = len(self.direct_sea_containers)
        self.total_pending_yard_containers = len(self.pending_yard_containers)
        self.total_unmatched_containers = len(self.unmatched_containers)
        self.reconciliation_status = "Processed"

    def mark_released(self, row_id, exit_time, wc_meta):
        update_dict = {}
        if wc_meta.has_field("terminal_released"):
            update_dict["terminal_released"] = 1
        if wc_meta.has_field("terminal_time_out"):
            update_dict["terminal_time_out"] = exit_time
        if update_dict:
            frappe.db.set_value("Waybill Container", row_id, update_dict, update_modified=False)

    def check_waybill_invoicing_readiness(self, waybill_id):
        if not frappe.get_meta("Waybill Container").has_field("terminal_released"):
            return
        total = frappe.db.count("Waybill Container", {"parent": waybill_id, "parenttype": "Project Waybill"})
        released = frappe.db.count("Waybill Container", {"parent": waybill_id, "parenttype": "Project Waybill", "terminal_released": 1})
        if total > 0 and total == released:
            frappe.db.set_value("Project Waybill", waybill_id, "invoicing_status", "Uninvoiced")