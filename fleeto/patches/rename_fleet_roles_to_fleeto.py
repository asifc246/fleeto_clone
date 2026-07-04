import frappe

ROLE_RENAMES = (
	("Fleet User", "Fleeto User"),
	("Fleet Manager", "Fleeto Manager"),
)

ROLE_PROFILE_RENAMES = (
	("Fleet Operations", "Fleeto Operations"),
	("Fleet Administration", "Fleeto Administration"),
)


def execute():
	for old_name, new_name in ROLE_RENAMES:
		_rename_role(old_name, new_name)

	for old_name, new_name in ROLE_PROFILE_RENAMES:
		_rename_role_profile(old_name, new_name)

	_update_workspace_roles()
	frappe.db.commit()
	frappe.clear_cache()


def _rename_role(old_name: str, new_name: str):
	if frappe.db.exists("Role", new_name):
		if frappe.db.exists("Role", old_name):
			_merge_role_references(old_name, new_name)
			frappe.delete_doc("Role", old_name, force=1, ignore_permissions=True)
		return

	if not frappe.db.exists("Role", old_name):
		return

	frappe.rename_doc("Role", old_name, new_name, force=True)
	_update_role_references(old_name, new_name)


def _merge_role_references(old_name: str, new_name: str):
	_update_role_references(old_name, new_name)
	for parenttype in ("User", "Role Profile"):
		for row in frappe.get_all(
			"Has Role",
			filters={"parenttype": parenttype, "role": old_name},
			pluck="name",
		):
			frappe.delete_doc("Has Role", row, force=1, ignore_permissions=True)


def _update_role_references(old_name: str, new_name: str):
	for doctype in ("DocPerm", "Custom DocPerm", "Has Role"):
		frappe.db.sql(
			f"""
			UPDATE `tab{doctype}`
			SET role = %s
			WHERE role = %s
			""",
			(new_name, old_name),
		)


def _rename_role_profile(old_name: str, new_name: str):
	if frappe.db.exists("Role Profile", new_name):
		if frappe.db.exists("Role Profile", old_name):
			frappe.delete_doc("Role Profile", old_name, force=1, ignore_permissions=True)
		return

	if not frappe.db.exists("Role Profile", old_name):
		return

	frappe.rename_doc("Role Profile", old_name, new_name, force=True)
	frappe.db.set_value("Role Profile", new_name, "role_profile", new_name)


def _update_workspace_roles():
	role_map = dict(ROLE_RENAMES)
	for workspace_name in frappe.get_all("Workspace", filters={"module": "fleeto"}, pluck="name"):
		workspace = frappe.get_doc("Workspace", workspace_name)
		changed = False
		for row in workspace.roles or []:
			if row.role in role_map:
				row.role = role_map[row.role]
				changed = True
		if changed:
			workspace.flags.ignore_permissions = True
			workspace.save()
