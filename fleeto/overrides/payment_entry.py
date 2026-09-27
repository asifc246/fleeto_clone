from hrms.overrides.employee_payment_entry import EmployeePaymentEntry


class FleetoPaymentEntry(EmployeePaymentEntry):
	def validate(self):
		dimensions = dict(self.flags.get("fleeto_payment_dimensions") or {})
		is_fleeto_payment = bool(self.flags.get("fleeto_driver_payment"))

		if is_fleeto_payment:
			from fleeto.api.driver_payment import get_default_bank_account

			project = (self.project or dimensions.get("project") or "").strip() or None
			dimensions["project"] = project
			dimensions["paid_from"] = get_default_bank_account(self.company, project)
			self.flags.fleeto_payment_dimensions = dimensions

		super().validate()

		if is_fleeto_payment and dimensions:
			from fleeto.api.driver_payment import _apply_fleeto_payment_settings

			_apply_fleeto_payment_settings(self, dimensions)

	def set_missing_ref_details(
		self,
		force: bool = False,
		update_ref_details_only_for: list | None = None,
		reference_exchange_details: dict | None = None,
	) -> None:
		if self.flags.get("fleeto_driver_payment"):
			return
		return super().set_missing_ref_details(
			force=force,
			update_ref_details_only_for=update_ref_details_only_for,
			reference_exchange_details=reference_exchange_details,
		)
