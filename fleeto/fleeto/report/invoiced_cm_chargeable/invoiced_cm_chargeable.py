from fleeto.fleeto.report.invoiced_chargeable.invoiced_chargeable import execute_for_type


def execute(filters=None):
	return execute_for_type(filters, chargeable_type="Container Movement")
