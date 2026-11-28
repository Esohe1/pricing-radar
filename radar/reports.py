"""Daily and weekly intelligence reports (JSON + Markdown)."""
from __future__ import annotations

from datetime import timedelta
from typing import List

from . import config
from .fees import compute_fee
from .intelligence import ngn
from .pricing_model import select_rule

SNAPSHOT_AMOUNTS = (5_000, 50_000, 500_000)


def snapshot(schedules: dict) -> List[dict]:
    rows = []
    for s in schedules.values():
        r = select_rule(s, "local_card")
        row = {"provider_id": s["provider_id"], "name": s["name"], "status": s["status"], "rule": r["text"] if r else None,
               "verification_status": r["verification_status"] if r else "unverified", "fees": {}}
        for a in SNAPSHOT_AMOUNTS:
            row["fees"][str(a)] = compute_fee(r, a)["fee_pre_vat"] if r else None
        rows.append(row)
    return rows


def daily_report(state, run, summary, derived, failures) -> dict:
    names = {p["id"]: p["name"] for p in config.providers()}
    new_events = summary.get("new_events", []) if summary else []
    return {
        "id": run["started_at"][:10], "type": "daily", "generated_at": run.get("finished_at"), "run": {k: v for k, v in run.items() if k != "error"},
        "run_error": bool(run.get("error")),
        "changes": [{"id": e["id"], "provider": names.get(e["provider_id"]), "label": e["label"], "severity": e["severity"],
                     "previous": e["previous_value"].get("text"), "new": e["new_value"].get("text"), "source_url": e["source_url"]} for e in new_events],
        "new_discrepancies": [{"id": d["id"], "provider": names.get(d["provider_id"]), "title": d["title"]} for d in derived["new_discrepancies"]],
        "active_discrepancies": sum(1 for d in state.discrepancies if d.get("active")),
        "failures": [{"provider": names.get(f["provider_id"]), "source_id": f["source_id"], "kind": f["kind"], "url": f["url"]} for f in failures],
        "snapshot": snapshot(derived["schedules"]),
        "top_insights": [{"id": i["id"], "title": i["title"], "what": i["what"]} for i in derived["insights"][:6]],
    }


def daily_markdown(r: dict) -> str:
    run = r["run"]
    L = [f"# Pricing Radar — daily report {r['id']}", "", f"Run `{run['scan_id']}` · status **{run['status']}** · sources {run.get('successful_sources')}/{run.get('attempted_sources')} retrieved", ""]
    L += ["## Verified changes"] + ([f"- **{c['provider']}** — {c['label']}: {c['previous']} → {c['new']} ({c['severity']}) [source]({c['source_url']})" for c in r["changes"]] or ["- No verified pricing changes detected."])
    L += ["", "## Source discrepancies"] + ([f"- New: **{d['provider']}** — {d['title']}" for d in r["new_discrepancies"]] or ["- No new discrepancies."]) + [f"- Active discrepancies under review: {r['active_discrepancies']}"]
    L += ["", "## Retrieval issues"] + ([f"- {f['provider']} · `{f['source_id']}` · {f['kind']}" for f in r["failures"]] or ["- None."])
    L += ["", "## Local card fee snapshot (pre-VAT, per transaction)", "", "| Provider | Rule | " + " | ".join(ngn(a) for a in SNAPSHOT_AMOUNTS) + " |", "|---|---|" + "---|" * len(SNAPSHOT_AMOUNTS)]
    for s in r["snapshot"]:
        L.append(f"| {s['name']} | {s['rule'] or 'Not verified'} | " + " | ".join(ngn(s['fees'][str(a)]) if s['fees'][str(a)] is not None else "—" for a in SNAPSHOT_AMOUNTS) + " |")
    L += ["", "## Key insights"] + [f"- **{i['title']}** — {i['what']}" for i in r["top_insights"]]
    L += ["", "_Independent research project. Interswitch Payment Gateways figures are provider-supplied, authorised reference data; other figures come from official public sources._"]
    return "\n".join(L) + "\n"


def weekly_brief(state, derived, now: str) -> dict:
    from .pipeline import parse_ts, week_id
    t = parse_ts(now)
    since = (t - timedelta(days=7)).isoformat().replace("+00:00", "Z")
    names = {p["id"]: p["name"] for p in config.providers()}
    events = [e for e in state.events if not e.get("test") and e["observed_at"] >= since]
    runs = [r for r in state.runs if r["started_at"] >= since]
    disc_new = [d for d in state.discrepancies if d.get("first_detected", "") >= since]
    disc_active = [d for d in state.discrepancies if d.get("active")]
    ins = derived["insights"]
    return {
        "id": week_id(t), "type": "weekly", "generated_at": now, "period_start": since, "period_end": now,
        "headline": (f"{len(events)} verified pricing change{'s' if len(events) != 1 else ''} this week" if events
                     else "No verified pricing changes this week"),
        "scan_health": {"runs": len(runs), "successful_or_partial": sum(1 for r in runs if r["status"] in ("success", "partial")),
                        "failed": sum(1 for r in runs if r["status"] in ("failed", "error"))},
        "changes": [{"provider": names.get(e["provider_id"]), "label": e["label"], "severity": e["severity"], "previous": e["previous_value"].get("text"),
                     "new": e["new_value"].get("text"), "observed_at": e["observed_at"], "source_url": e["source_url"]} for e in events],
        "discrepancies_new": [{"provider": names.get(d["provider_id"]), "title": d["title"]} for d in disc_new],
        "discrepancies_active": [{"provider": names.get(d["provider_id"]), "title": d["title"], "description": d["description"]} for d in disc_active],
        "snapshot": snapshot(derived["schedules"]),
        "insights": [{"id": i["id"], "title": i["title"], "what": i["what"], "actions": i["actions"][:3], "confidence": i["confidence"]} for i in ins[:8]],
        "coverage": {s["name"]: s["status"] for s in derived["schedules"].values()},
        "disclosure": config.site_config()["disclosure"],
    }


def weekly_markdown(b: dict) -> str:
    L = [f"# Pricing Radar weekly brief — {b['id']}", "", f"**{b['headline']}.** Period {b['period_start'][:10]} to {b['period_end'][:10]}.", "",
         f"Monitoring runs: {b['scan_health']['runs']} ({b['scan_health']['successful_or_partial']} successful or partial, {b['scan_health']['failed']} failed).", ""]
    L += ["## Verified market changes"] + ([f"- **{c['provider']}** — {c['label']}: {c['previous']} → {c['new']} ({c['severity']}, {c['observed_at'][:10]}) [source]({c['source_url']})" for c in b["changes"]]
                                           or ["- None observed. Rates below are unchanged from the previous observations."])
    L += ["", "## Source discrepancies under review"] + ([f"- **{d['provider']}** — {d['title']}" for d in b["discrepancies_active"]] or ["- None."])
    L += ["", "## Local card fee snapshot (pre-VAT, per transaction)", "", "| Provider | Rule | " + " | ".join(ngn(a) for a in SNAPSHOT_AMOUNTS) + " |", "|---|---|" + "---|" * len(SNAPSHOT_AMOUNTS)]
    for s in b["snapshot"]:
        L.append(f"| {s['name']} | {s['rule'] or 'Not verified'} | " + " | ".join(ngn(s['fees'][str(a)]) if s['fees'][str(a)] is not None else "—" for a in SNAPSHOT_AMOUNTS) + " |")
    L += ["", "## Intelligence and recommended actions"]
    for i in b["insights"]:
        L += [f"### {i['title']}", i["what"], ""] + [f"- {a}" for a in i["actions"]] + [f"_Confidence: {i['confidence']}_", ""]
    L += ["## Coverage"] + [f"- {k}: {v.replace('_', ' ')}" for k, v in b["coverage"].items()]
    L += ["", f"_{b['disclosure']}_"]
    return "\n".join(L) + "\n"
