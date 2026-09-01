frappe.ui.form.on('Yard Gate Pass', {
    // يعمل الكود عند اختيار بوليصة الشحن
    project_waybill: function(frm) {
        if (frm.doc.project_waybill) {
            // جلب بيانات بوليصة الشحن من قاعدة البيانات
            frappe.model.with_doc('Project Waybill', frm.doc.project_waybill, function() {
                let waybill_doc = frappe.model.get_doc('Project Waybill', frm.doc.project_waybill);
                
                // تأكد من تغيير 'containers' إلى اسم الحقل الفعلي للجدول الفرعي في بوليصة الشحن
                if (waybill_doc.containers && waybill_doc.containers.length > 0) {
                    let container_options = ['']; // خيار فارغ في البداية
                    
                    // المرور على كل سطور الحاويات في البوليصة
                    waybill_doc.containers.forEach(row => {
                        // تأكد من تغيير 'container_number' إلى اسم الحقل الفعلي في الجدول الفرعي
                        if(row.container_number) {
                            container_options.push(row.container_number);
                        }
                    });
                    
                    // تحويل حقل رقم الحاوية إلى قائمة منسدلة تحتوي على أرقام الحاويات الخاصة بهذه البوليصة فقط
                    frm.set_df_property('container_number', 'options', container_options.join('\n'));
                    
                    // إذا كانت البوليصة تحتوي على حاوية واحدة فقط، قم باختيارها تلقائياً لتسهيل العمل
                    if (container_options.length === 2) { // 2 لأن الأول فارغ
                        frm.set_value('container_number', container_options[1]);
                    }
                } else {
                    frappe.msgprint(__('لا توجد حاويات مسجلة في بوليصة الشحن هذه.'));
                    frm.set_df_property('container_number', 'options', '');
                    frm.set_value('container_number', '');
                }
            });
        } else {
            // تفريغ الحقل إذا تم مسح رقم البوليصة
            frm.set_df_property('container_number', 'options', '');
            frm.set_value('container_number', '');
        }
    }
});