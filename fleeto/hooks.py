app_name = "fleeto"
app_title = "fleeto"
app_publisher = "atta"
app_description = "Fleet Mangement System"
app_email = "attahussi@gmail.com"
app_license = "mit"

# Apps
# ------------------

required_apps = ["erpnext", "hrms"]

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "fleeto",
# 		"logo": "/assets/fleeto/logo.png",
# 		"title": "fleeto",
# 		"route": "/fleeto",
# 		"has_permission": "fleeto.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/fleeto/css/fleeto.css"
# app_include_js = "/assets/fleeto/js/fleeto.js"
# app_include_js = "/assets/fleeto/js/fleeto.js"

# include js, css files in header of web template
# web_include_css = "/assets/fleeto/css/fleeto.css"
# web_include_js = "/assets/fleeto/js/fleeto.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "fleeto/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
doctype_js = {
	"Project": "public/js/project.js",
	"Project Waybill": [
		"public/js/project_waybill_status.js",
		"public/js/trip_expense_cap.js",
		"public/js/waybill_eir_integration.js",
		"public/js/container_damage.js",
	],
	"EIR": ["public/js/container_damage.js"],
	"Container Repair": ["public/js/container_damage.js"],
	"Fleet Trip Expense": "public/js/trip_expense_cap.js",
	"Vehicle": "public/js/vehicle.js",
	"Sales Order": "public/js/project_booking.js",
	"Blanket Order": "public/js/blanket_order.js",
	"Sales Invoice": "public/js/sales_invoice.js",
	"Customer": "public/js/customer.js",
}
doctype_list_js = {
	"Project Waybill": "public/js/project_waybill_status.js",
	"Project": "public/js/project_list.js",
}

doc_events = {
	"Payment Entry": {
		"on_submit": "fleeto.api.driver_payment.on_payment_entry_submit",
		"on_cancel": "fleeto.api.driver_payment.on_payment_entry_cancel",
	},
	"Project": {
		"validate": "fleeto.api.project_route.validate_project_routes",
	},
	"Sales Order": {
		"validate": "fleeto.api.project_booking.validate_sales_order_routes",
		"on_change": "fleeto.api.project_booking.populate_empty_material_unique_names",
	},
	"Sales Invoice": {
		"on_submit": "fleeto.api.sales_invoice.on_submit_sales_invoice",
		"on_cancel": "fleeto.api.sales_invoice.on_cancel_sales_invoice",
	},
	"Expense Claim": {
		"validate": [
			"fleeto.api.trip_expense.validate_expense_claim_trip_cap",
			"fleeto.api.trip_expense.apply_project_cost_center_on_expense_claim",
		],
		"on_submit": "fleeto.api.trip_expense.make_negative_expense_claim_gl_entries",
		"on_cancel": "fleeto.api.trip_expense.make_negative_expense_claim_gl_entries",
	},
	"Vehicle": {
		"validate": "fleeto.api.vehicle.validate_vehicle_license_plate",
	},
	"Purchase Order": {
		"on_submit": "fleeto.api.invoicing_process.sync_waybill_purchase_order_status",
		"on_update_after_submit": "fleeto.api.invoicing_process.sync_waybill_purchase_order_status",
		"on_cancel": "fleeto.api.invoicing_process.sync_waybill_purchase_order_status",
	},
	"Driver": {"validate": "fleeto.api.driver_payment.driver_mobile_number_fetch"},
	"Employee": {"validate": "fleeto.api.driver_payment.employee_mobile_number_fetch"},
}

override_doctype_class = {
	"Payment Entry": "fleeto.overrides.payment_entry.FleetoPaymentEntry",
}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "fleeto/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "fleeto.utils.jinja_methods",
# 	"filters": "fleeto.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "fleeto.install.before_install"
# after_install = "fleeto.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "fleeto.uninstall.before_uninstall"
# after_uninstall = "fleeto.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "fleeto.utils.before_app_install"
# after_app_install = "fleeto.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "fleeto.utils.before_app_uninstall"
# after_app_uninstall = "fleeto.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "fleeto.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"fleeto.tasks.all"
# 	],
# 	"daily": [
# 		"fleeto.tasks.daily"
# 	],
# 	"hourly": [
# 		"fleeto.tasks.hourly"
# 	],
# 	"weekly": [
# 		"fleeto.tasks.weekly"
# 	],
# 	"monthly": [
# 		"fleeto.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "fleeto.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "fleeto.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "fleeto.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["fleeto.utils.before_request"]
# after_request = ["fleeto.utils.after_request"]

# Job Events
# ----------
# before_job = ["fleeto.utils.before_job"]
# after_job = ["fleeto.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"fleeto.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }
app_include_css = [
	"/assets/fleeto/css/custom_desk.css",
	"/assets/fleeto/css/fleeto_diesel_tab.css",
]
# app_include_js = "/assets/fleeto/js/route_fuel_calc.js"

app_include_js = [
	"/assets/fleeto/js/route_fuel_calc.js",
	"/assets/fleeto/js/vehicle_entry_quick.js",
	"/assets/fleeto/js/container_damage.js",
	"/assets/fleeto/js/yard_slot_dialog.js",
]

fixtures = [
	{"dt": "Custom Field", "filters": [["module", "=", "fleeto"]]},
	{"dt": "Property Setter", "filters": [["module", "=", "fleeto"]]},
	{"dt": "Role", "filters": [["name", "in", ["Fleeto User", "Fleeto Manager"]]]},
	{"dt": "Role Profile", "filters": [["name", "in", ["Fleeto Operations", "Fleeto Administration"]]]},
	{"dt": "Custom DocPerm", "filters": [["role", "in", ["Fleeto User", "Fleeto Manager"]]]},
]

after_migrate = ["fleeto.api.eir_setup.after_migrate"]
