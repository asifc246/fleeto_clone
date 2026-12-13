window.fleeto = window.fleeto || {};
fleeto.trip_expense_cap = fleeto.trip_expense_cap || {};

fleeto.trip_expense_cap.check_and_confirm = function (args, on_proceed) {
	if (!args?.way_bill_name || !args?.expense_type || flt(args.amount) <= 0) {
		on_proceed();
		return;
	}

	frappe.call({
		method: "fleeto.api.driver_payment.check_trip_expense_cap",
		args,
		callback(r) {
			const status = r.message || {};
			if (status.blocked) {
				frappe.msgprint({
					title: status.title || __("Trip Amount Limit Exceeded"),
					message: status.message,
					indicator: "red",
				});
				return;
			}

			if (status.requires_confirmation) {
				frappe.confirm(
					status.message,
					() => on_proceed(),
					() => {}
				);
				return;
			}

			on_proceed();
		},
	});
};

fleeto.trip_expense_cap.patch_save = function (frm) {
	if (frm.doc.docstatus !== 0 || frm._fleeto_cap_save_patched) {
		return;
	}

	frm._fleeto_cap_save_patched = true;
	const original_save = frm.save.bind(frm);

	frm.save = function (save_action, callback, btn, on_error) {
		if (frm._fleeto_cap_confirmed) {
			frm._fleeto_cap_confirmed = false;
			return original_save(save_action, callback, btn, on_error);
		}

		fleeto.trip_expense_cap.check_and_confirm(
			{
				way_bill_name: frm.doc.way_bill,
				amount: frm.doc.amount,
				expense_type: frm.doc.expense_type,
				trip_expense_name: frm.is_new() ? "" : frm.doc.name,
			},
			() => {
				frm._fleeto_cap_confirmed = true;
				original_save(save_action, callback, btn, on_error);
			}
		);
	};
};
