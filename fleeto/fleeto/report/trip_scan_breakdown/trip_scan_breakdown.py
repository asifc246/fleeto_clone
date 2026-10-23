import json
import re

import frappe
from frappe import _
from frappe.utils import cint, flt

VIEWS = ("Legs", "Rule Results", "Container Checks")


def execute(filters=None):
	filters = filters or {}
	view = filters.get("view") or "Legs"

	inv = filters.get("sales_invoice")
	if not inv:
		return get_columns(view), []

	frappe.has_permission("Sales Invoice", "read", inv, throw=True)
	stored = frappe.db.get_value(
		"Sales Invoice",
		inv,
		["custom_trip_scan_data", "custom_trip_scan_breakdown"],
		as_dict=True,
	) or {}

	rows, summary = load_scan(stored.get("custom_trip_scan_data"), stored.get("custom_trip_scan_breakdown"))

	if view == "Rule Results":
		data = rule_rows(summary, filters)
	elif view == "Container Checks":
		data = container_check_rows(summary, filters)
	else:
		data = leg_rows(rows, filters)

	return (
		get_columns(view),
		data,
		build_message(summary),
		build_chart(summary, rows),
		build_report_summary(summary, rows),
	)


# ---------------------------------------------------------------- data loading

def load_scan(raw_data, raw_text):
	"""Return (leg_rows, summary). Structured data wins; the stored text breakdown fills any gaps."""
	rows, summary = [], None

	try:
		data = json.loads(raw_data) if raw_data else []
	except Exception:
		data = []

	if isinstance(data, dict):
		rows = data.get("rows") or []
		summary = data.get("summary")
	elif isinstance(data, list):
		rows = data

	# Reasons are stored once in summary["rejections"]; legs point to them by position
	pool = (summary or {}).get("rejections") or []
	for r in rows:
		if "rej_id" in r and "closest_rejections" not in r:
			i = r["rej_id"]
			r["closest_rejections"] = pool[i] if isinstance(i, int) and 0 <= i < len(pool) else ""

	if not summary or not summary.get("rules") or not summary.get("counts"):
		parsed_summary, parsed_rows = parse_breakdown_text(raw_text)
		if summary:
			for key, val in parsed_summary.items():
				if not summary.get(key):
					summary[key] = val
		else:
			summary = parsed_summary

		if not rows and parsed_rows:
			rows = parsed_rows

	counts = summary.setdefault("counts", {})
	if rows:
		billed = sum(1 for r in rows if r.get("status") == "Billed")
		counts.setdefault("legs", len(rows))
		counts.setdefault("billed", billed)
		counts.setdefault("unbilled", len(rows) - billed)

	return rows, summary


def parse_breakdown_text(text):
	"""Rebuild summary and fallback rows from the text stored in custom_trip_scan_breakdown."""
	out = {
		"counts": {},
		"rules": [],
		"missing_waybills": [],
		"no_route_waybills": [],
		"container_notes": {},
		"filters": {},
	}
	fallback_rows = []
	if not text:
		return out, fallback_rows

	counts = out["counts"]
	container = None
	current_rt_rule = None
	in_unbilled_section = False

	for line in text.splitlines():
		raw = line.rstrip()
		line = raw.strip()

		if not line:
			continue

		# Metadata headers
		m = re.match(r"TRIP SCAN BREAKDOWN \| Project: (.*?) \| Customer: (.*)$", line)
		if m:
			out["project"], out["customer"] = m.group(1).strip(), m.group(2).strip()
			continue

		m = re.match(r"Mode: (.*?) \| Include non-delivered: (Yes|No)", line)
		if m:
			out["mode"] = m.group(1).strip()
			out["include_non_delivered"] = m.group(2) == "Yes"
			continue

		m = re.match(r"Filters:\s*posting\s*([^\s|]*)\s*to\s*([^\s|]*)\s*\|\s*vessel\s*([^\s|]*)\s*to\s*([^\s|]*)\s*\|\s*POs:\s*(.*)$", line)
		if m:
			p_from = "" if m.group(1) == "-" else m.group(1)
			p_to = "" if m.group(2) == "-" else m.group(2)
			v_from = "" if m.group(3) == "-" else m.group(3)
			v_to = "" if m.group(4) == "-" else m.group(4)
			pos_raw = m.group(5).strip()
			pos = [] if pos_raw in ("-", "") else [p.strip() for p in pos_raw.split(",") if p.strip()]

			out["filters"] = {
				"posting_from": p_from,
				"posting_to": p_to,
				"vessel_from": v_from,
				"vessel_to": v_to,
				"customer_pos": pos,
			}
			continue

		# Counts
		m = re.match(
			r"Waybills scanned: (\d+) \| found: (\d+) \| missing: (\d+) \| without route details \(skipped\): (\d+)", line
		)
		if m:
			counts.update(
				waybills_scanned=cint(m.group(1)),
				waybills_found=cint(m.group(2)),
				waybills_missing=cint(m.group(3)),
				waybills_no_routes=cint(m.group(4)),
			)
			continue

		m = re.match(r"Containers/targets: (\d+) \| Legs scanned: (\d+) \| Billed: (\d+) \| Not billed: (\d+)", line)
		if m:
			counts.update(
				containers=cint(m.group(1)), legs=cint(m.group(2)), billed=cint(m.group(3)), unbilled=cint(m.group(4))
			)
			continue

		m = re.match(r"Rules: (\d+) Round Trip, (\d+) Per Leg \| Invoice lines produced: (\d+)", line)
		if m:
			counts.update(rt_rules=cint(m.group(1)), pl_rules=cint(m.group(2)), invoice_lines=cint(m.group(3)))
			continue

		# Missing or skipped waybills
		if line.startswith("Waybills not found:"):
			out["missing_waybills"] = [w.strip() for w in line.split(":", 1)[1].split(",") if w.strip()]
			continue
		if line.startswith("Waybills skipped (no Route Details):"):
			out["no_route_waybills"] = [w.strip() for w in line.split(":", 1)[1].split(",") if w.strip()]
			continue

		# Rules parsing
		m = re.match(r"\[(RT|PL) P(-?\d+)\] (.*?): (APPLIED|NOT APPLIED|IGNORED)\b(.*)$", line)
		if m:
			kind = "Round Trip" if m.group(1) == "RT" else "Per Leg"
			status = {"APPLIED": "Applied", "NOT APPLIED": "Not Applied", "IGNORED": "Ignored"}[m.group(4)]
			rule = {
				"kind": kind,
				"priority": cint(m.group(2)),
				"label": m.group(3).strip(),
				"status": status,
				"qty": 0,
				"rate": 0,
				"uom": "",
				"amount": 0,
				"waybills": [],
			}
			q = re.search(r"qty (\S+) x (\S+) (.*?) = (\S+) \| Waybills: (.*)$", m.group(5))
			if q:
				rule.update(
					qty=flt(q.group(1)),
					rate=flt(q.group(2)),
					uom=q.group(3).strip(),
					amount=flt(q.group(4)),
					waybills=[w.strip() for w in q.group(5).split(",") if w.strip()],
				)
			out["rules"].append(rule)
			continue

		# Section tracking for unbilled fallback rows
		if line.startswith("== NOT BILLED LEGS"):
			in_unbilled_section = True
			continue
		elif line.startswith("=="):
			in_unbilled_section = False

		if in_unbilled_section:
			parts = [p.strip() for p in line.split("|")]
			if len(parts) >= 6:
				route_raw = parts[2]
				route_name = route_raw.split("[")[0].strip()
				loading, offloading = "", ""
				route_bracket = re.search(r"\[(.*?)>(.*?)\]", route_raw)
				if route_bracket:
					loading = route_bracket.group(1).strip()
					offloading = route_bracket.group(2).strip()

				fallback_rows.append({
					"waybill": parts[0],
					"container": parts[1],
					"route": route_name,
					"loading": loading,
					"off_loading": offloading,
					"activity": parts[3],
					"operation_type": parts[4],
					"container_type": parts[5],
					"status": "Not Billed",
					"applied_rule": "",
					"closest_rejections": "",
				})
			continue

		# Container audit parsing
		m = re.match(r"CONTAINER (.*?) \(.*?\) \| Waybills:", line)
		if m:
			container = m.group(1).strip()
			current_rt_rule = None
			continue

		m = re.match(r"(RT P-?\d+ '.*?').*sequence needs \d+ leg", line)
		if m:
			current_rt_rule = m.group(1)
			continue

		m = re.match(r"[-•]?\s*(Cycle \d+: .*|RT P-?\d+ .*)$", line)
		if m and container:
			note_text = m.group(1)
			if note_text.startswith("Cycle") and current_rt_rule:
				note_text = f"{current_rt_rule}: {note_text}"
			out["container_notes"].setdefault(container, []).append(note_text)

	out["invoice_total"] = sum(flt(r["amount"]) for r in out["rules"])
	return out, fallback_rows


# ---------------------------------------------------------------- row builders

def _get_list_filter(filters, key):
	val = filters.get(key)
	if not val:
		return set()
	if isinstance(val, (list, tuple, set)):
		return {str(x).strip().lower() for x in val if str(x).strip()}
	if isinstance(val, str):
		return {x.strip().lower() for x in val.split(",") if x.strip()}
	return {str(val).strip().lower()}


def leg_rows(rows, filters):
	if filters.get("status"):
		rows = [r for r in rows if r.get("status") == filters["status"]]

	# MultiSelect support for waybill
	waybill_needles = _get_list_filter(filters, "waybill")
	if waybill_needles:
		rows = [r for r in rows if any(n in (r.get("waybill") or "").lower() for n in waybill_needles)]

	# Search support for container
	if filters.get("container"):
		needle = filters["container"].strip().lower()
		rows = [r for r in rows if needle in (r.get("container") or "").lower()]

	return rows


def rule_rows(summary, filters):
	data = []
	for r in summary.get("rules") or []:
		if filters.get("status") in ("Applied", "Not Applied", "Ignored") and r.get("status") != filters["status"]:
			continue
		if filters.get("rule_type") and r.get("kind") != filters["rule_type"]:
			continue

		data.append({
			"kind": r.get("kind"),
			"priority": r.get("priority"),
			"label": r.get("label"),
			"result": r.get("status"),
			"qty": r.get("qty"),
			"uom": r.get("uom"),
			"rate": r.get("rate"),
			"amount": r.get("amount"),
			"waybills": ", ".join(r.get("waybills") or []),
		})
	return data


def container_check_rows(summary, filters):
	data = []
	pool = summary.get("rejections") or []
	container_needle = (filters.get("container") or "").strip().lower()

	for container, notes in (summary.get("container_notes") or {}).items():
		if container_needle and container_needle not in container.lower():
			continue

		for note in notes:
			if isinstance(note, int):
				note = pool[note] if 0 <= note < len(pool) else ""
			if note:
				data.append({"container": container, "note": note})
	return data


# ---------------------------------------------------------------- presentation

def esc(v):
	return frappe.utils.escape_html("" if v is None else str(v))


def build_message(summary):
	if not summary:
		return None

	f = summary.get("filters") or {}
	bits = []
	if summary.get("project"):
		bits.append(f"<b>{_('Project')}:</b> {esc(summary['project'])}")
	if summary.get("customer"):
		bits.append(f"<b>{_('Customer')}:</b> {esc(summary['customer'])}")
	if summary.get("mode"):
		bits.append(f"<b>{_('Mode')}:</b> {esc(summary['mode'])}")
	if "include_non_delivered" in summary:
		bits.append(
			f"<b>{_('Statuses')}:</b> {_('All') if summary['include_non_delivered'] else _('Delivered only')}"
		)
	if f.get("posting_from") or f.get("posting_to"):
		bits.append(f"<b>{_('Posting')}:</b> {esc(f.get('posting_from') or '…')} → {esc(f.get('posting_to') or '…')}")
	if f.get("vessel_from") or f.get("vessel_to"):
		bits.append(f"<b>{_('Vessel')}:</b> {esc(f.get('vessel_from') or '…')} → {esc(f.get('vessel_to') or '…')}")
	if f.get("customer_pos"):
		bits.append(f"<b>{_('POs')}:</b> {esc(', '.join(f['customer_pos']))}")

	html = ""
	if summary.get("rows_dropped"):
		html += (
			'<div style="padding:8px 12px;border-radius:8px;background:#fef3c7;color:#92400e;margin-bottom:6px;">'
			+ _("Large scan: {0} billed leg row(s) are not listed. All not-billed legs and totals are complete.").format(
				summary["rows_dropped"]
			)
			+ "</div>"
		)
	if bits:
		html += (
			'<div style="padding:8px 12px;border-radius:8px;background:#e8f2ff;color:#0b3d75;margin-bottom:6px;">'
			+ " &nbsp;|&nbsp; ".join(bits)
			+ "</div>"
		)
	if summary.get("missing_waybills"):
		html += (
			'<div style="padding:8px 12px;border-radius:8px;background:#fee2e2;color:#991b1b;margin-bottom:6px;">'
			f"<b>{_('Waybills not found')}:</b> {esc(', '.join(summary['missing_waybills']))}</div>"
		)
	if summary.get("no_route_waybills"):
		html += (
			'<div style="padding:8px 12px;border-radius:8px;background:#fef3c7;color:#92400e;margin-bottom:6px;">'
			f"<b>{_('Skipped (no Route Details)')}:</b> {esc(', '.join(summary['no_route_waybills']))}</div>"
		)
	return html or None


def build_chart(summary, rows):
	counts = summary.get("counts") or {}
	billed = cint(counts.get("billed"))
	unbilled = cint(counts.get("unbilled"))
	if not (billed or unbilled):
		return None
	return {
		"data": {"labels": [_("Billed"), _("Not Billed")], "datasets": [{"values": [billed, unbilled]}]},
		"type": "donut",
		"colors": ["#16a34a", "#dc2626"],
		"height": 220,
	}


def build_report_summary(summary, rows):
	c = summary.get("counts") or {}
	out = []

	def add(label, key, indicator=None):
		if c.get(key) is None:
			return
		item = {"label": _(label), "value": c.get(key), "datatype": "Int"}
		if indicator:
			item["indicator"] = indicator
		out.append(item)

	add("Waybills", "waybills_scanned", "blue")
	add("Containers", "containers", "blue")
	add("Legs Scanned", "legs")
	add("Billed", "billed", "green")
	add("Not Billed", "unbilled", "red")
	add("Invoice Lines", "invoice_lines", "orange")
	if summary.get("invoice_total") is not None:
		out.append({"label": _("Total from Rules"), "value": flt(summary["invoice_total"]), "datatype": "Float", "indicator": "green"})
	return out


def get_columns(view="Legs"):
	def c(label, fn, w=120, ft="Data", opt=None):
		d = {"label": _(label), "fieldname": fn, "fieldtype": ft, "width": w}
		if opt:
			d["options"] = opt
		return d

	if view == "Rule Results":
		return [
			c("Type", "kind", 100),
			c("Priority", "priority", 80, "Int"),
			c("Rule / Item", "label", 380),
			c("Result", "result", 110),
			c("Qty", "qty", 80, "Float"),
			c("UOM", "uom", 70),
			c("Rate", "rate", 100, "Float"),
			c("Amount", "amount", 110, "Float"),
			c("Waybills", "waybills", 380),
		]

	if view == "Container Checks":
		return [
			c("Container", "container", 180),
			c("Round Trip Check", "note", 900),
		]

	return [
		c("Status", "status", 90),
		c("Waybill", "waybill", 140, "Link", "Project Waybill"),
		c("Booking No", "booking_number", 120),
		c("Container", "container", 130),
		c("Type", "container_type", 70),
		c("Route", "route", 180),
		c("Loading", "loading", 130),
		c("Off Loading", "off_loading", 130),
		c("Activity", "activity", 130),
		c("Operation", "operation_type", 120),
		c("Billed By Rule", "applied_rule", 260),
		c("Closest Rejections", "closest_rejections", 450),
	]