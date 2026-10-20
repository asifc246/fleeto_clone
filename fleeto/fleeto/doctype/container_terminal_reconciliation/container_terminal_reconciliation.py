import frappe
from frappe.model.document import Document
from frappe.utils.file_manager import get_file_path
from datetime import datetime
import pandas as pd

class ContainerTerminalReconciliation(Document):
    def validate(self):
        if self.excel_file:
            self.execute_reconciliation()

    def execute_reconciliation(self):
        file_path = get_file_path(self.excel_file)
        
        # قراءة الملف بدون افتراض أي عناوين مسبقة
        df_raw = pd.read_excel(file_path, header=None)
        
        # البحث عن السطر الذي يحتوي فعلياً على "Unit Nbr" أو "V-State"
        header_row_idx = None
        for idx, row in df_raw.head(15).iterrows():
            row_str = " ".join([str(x).upper() for x in row.values])
            if "UNIT NBR" in row_str or ("V-STATE" in row_str and "TIME OUT" in row_str):
                header_row_idx = idx
                break
                
        if header_row_idx is None:
            # إذا لم يجد العناوين بالاسم، يبدأ من السطر الأول
            header_row_idx = 0

        # قراءة البيانات بدءاً من سطر العناوين المحدد
        df = pd.read_excel(file_path, skiprows=header_row_idx)
        df.columns = [str(c).strip() for c in df.columns]

        # تحديد العمود الدقيق لرقم الحاوية (مطابقة تامة لـ Unit Nbr أو البحث عن عمود به نمط الحاويات)
        unit_col = None
        for col in df.columns:
            if col.strip().upper() == "UNIT NBR":
                unit_col = col
                break
        
        # إذا لم يجده بالاسم الصريح، يبحث عن عمود يحمل نمط أرقام الحاويات (مثل MNBU...)
        if not unit_col:
            for col in df.columns:
                sample_vals = df[col].dropna().astype(str).head(10).tolist()
                # فحص هل القيم تحتوي على كود خط ملاحي + أرقام
                if any(len(v.strip()) >= 10 and v.strip()[:4].isalpha() and v.strip()[4:10].isdigit() for v in sample_vals):
                    unit_col = col
                    break

        if not unit_col:
            frappe.throw(f"تعذر تحديد عمود رقم الحاوية (Unit Nbr). أسماء الأعمدة المقروءة: {', '.join(df.columns)}")

        # تحديد باقي الأعمدة
        v_state_col = next((c for c in df.columns if c.strip().upper() == "V-STATE"), None)
        time_col = next((c for c in df.columns if "TIME OUT" in c.strip().upper()), None)
        obd_col = next((c for c in df.columns if "OUT OBD" in c.strip().upper()), None)
        truck_col = next((c for c in df.columns if "O/B ACTUAL VISIT" in c.strip().upper() or "VISIT" in c.strip().upper()), None)
        transporter_col = next((c for c in df.columns if "TRUCKING CO NAME" in c.strip().upper() or "TRANSPORTER" in c.strip().upper()), None)
        line_col = next((c for c in df.columns if "LINE OP" in c.strip().upper()), None)

        # فلترة Departed فقط
        if v_state_col:
            df = df[df[v_state_col].astype(str).str.strip().str.upper() == "DEPARTED"]

        self.set("matched_containers", [])
        self.set("unmatched_containers", [])

        matched_count = 0
        unmatched_count = 0
        wc_meta = frappe.get_meta("Waybill Container")

        for _, row in df.iterrows():
            cont_no = str(row.get(unit_col, "")).strip().upper()
            
            # استبعاد أسماء الأعمدة والأسماء النصية غير الصالحة كأرقام حاويات
            if not cont_no or cont_no in ["NAN", "NONE", "", "UNIT NBR", "TRUCKING CO NAME"]:
                continue
            
            # التأكد أن القيمة على الأقل تحتوي على أرقام وليست مجرد اسم شركة
            if not any(char.isdigit() for char in cont_no):
                continue

            # قراءة الوقت
            raw_time = str(row.get(time_col, "")).strip() if time_col else ""
            parsed_time = None
            try:
                parsed_time = datetime.strptime(raw_time, "%y-%b-%d %H%M")
            except Exception:
                parsed_time = frappe.utils.now_datetime()

            clean_cont = cont_no.replace(" ", "").replace("-", "")

            # الاستعلام المباشر لمطابقة رقم الحاوية مع Waybill Container
            query = """
                SELECT 
                    wc.name AS row_id,
                    wc.parent AS waybill_id,
                    pw.customer,
                    pw.status
                FROM 
                    `tabWaybill Container` wc
                INNER JOIN 
                    `tabProject Waybill` pw ON wc.parent = pw.name
                WHERE 
                    REPLACE(REPLACE(UPPER(TRIM(wc.container_number)), ' ', ''), '-', '') = %s
                    AND wc.parenttype = 'Project Waybill'
                    AND pw.docstatus < 2
                LIMIT 1
            """
            waybill_cont = frappe.db.sql(query, (clean_cont,), as_dict=True)

            if waybill_cont:
                matched_count += 1
                wb = waybill_cont[0]
                self.append("matched_containers", {
                    "container_number": cont_no,
                    "project_waybill": wb.waybill_id,
                    "customer": wb.customer,
                    "time_out": parsed_time,
                    "out_obd": str(row.get(obd_col, "")) if obd_col else "",
                    "vehicle_plate": str(row.get(truck_col, "")) if truck_col else "",
                    "transporter_name": str(row.get(transporter_col, "")) if transporter_col else ""
                })

                # تحديث حالة السطر في البوليصة
                update_dict = {}
                if wc_meta.has_field("terminal_released"):
                    update_dict["terminal_released"] = 1
                if wc_meta.has_field("terminal_time_out"):
                    update_dict["terminal_time_out"] = parsed_time

                if update_dict:
                    frappe.db.set_value("Waybill Container", wb.row_id, update_dict, update_modified=False)

                self.check_waybill_invoicing_readiness(wb.waybill_id)
            else:
                unmatched_count += 1
                self.append("unmatched_containers", {
                    "container_number": cont_no,
                    "time_out": parsed_time,
                    "out_obd": str(row.get(obd_col, "")) if obd_col else "",
                    "vehicle_plate": str(row.get(truck_col, "")) if truck_col else "",
                    "line_op": str(row.get(line_col, "")) if line_col else ""
                })

        self.total_departed_containers = len(df)
        self.total_matched_containers = matched_count
        self.total_unmatched_containers = unmatched_count
        self.reconciliation_status = "Processed"

    def check_waybill_invoicing_readiness(self, waybill_id):
        if not frappe.get_meta("Waybill Container").has_field("terminal_released"):
            return
        total = frappe.db.count("Waybill Container", {"parent": waybill_id, "parenttype": "Project Waybill"})
        released = frappe.db.count("Waybill Container", {"parent": waybill_id, "parenttype": "Project Waybill", "terminal_released": 1})
        if total > 0 and total == released:
            frappe.db.set_value("Project Waybill", waybill_id, "invoicing_status", "Uninvoiced")