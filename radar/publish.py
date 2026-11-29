"""Public data export boundary and static-site build.

Only allow-listed fields from approved publication data reach the website. Raw HTML,
logs, environment variables, alert ledgers and test fixtures are never exported (the
simulated TEST example is exported to its own clearly labelled file). The serialized
output is scanned for secret-like strings before anything is written.
"""
from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from . import config, paths
from .intelligence import change_insight
from .pipeline import derive, next_runs, parse_ts
from .store import State, read_json
from .models import utcnow

OBS_FIELDS = ("key", "comparison_key", "provider_id", "product", "country", "currency", "category", "metric", "label", "method",
              "card_region", "network", "value", "source_id", "source_url", "source_type", "evidence", "observed_at",
              "first_observed_at", "last_confirmed_at", "confirmations", "verification_status", "notes")
EVENT_FIELDS = ("id", "provider_id", "product", "country", "currency", "category", "metric", "label", "method", "card_region", "network",
                "previous_value", "new_value", "changes", "previous_observed_at", "observed_at", "source_id", "source_url",
                "source_type", "evidence", "verification_status", "severity", "material", "impact_estimate", "test")
DISC_FIELDS = ("id", "provider_id", "kind", "metric", "title", "description", "sources", "preferred_source", "resolution_policy",
               "status", "first_detected", "last_seen", "active", "country", "currency", "superseded_by")
FAIL_FIELDS = ("provider_id", "source_id", "url", "kind", "status_code", "message", "attempted_at", "scan_id")
RUN_FIELDS = ("scan_id", "mode", "started_at", "finished_at", "status", "attempted_sources", "successful_sources", "failed_sources",
              "observations", "baselines_established", "unchanged", "changed", "extraction_gaps", "new_events")
SITE_FIELDS = ("product_name", "tagline", "description", "publisher", "creator", "disclosure", "schedule", "fx_assumption_default")

SECRET_PATTERNS = [r"ghp_[A-Za-z0-9]{20,}", r"github_pat_[A-Za-z0-9_]{20,}", r"gh[osu]_[A-Za-z0-9]{20,}", r"sk_live_[A-Za-z0-9]{8,}",
                   r"xox[abprs]-[A-Za-z0-9-]{10,}", r"hooks\.slack\.com/services/", r"discord(?:app)?\.com/api/webhooks/",
                   r"-----BEGIN [A-Z ]*PRIVATE KEY-----", r"AKIA[0-9A-Z]{16}"]


class SecretLeak(Exception):
    pass


def pick(d: dict, fields) -> dict:
    return {k: d.get(k) for k in fields if k in d}


def scan_for_secrets(payload: str) -> None:
    for pat in SECRET_PATTERNS:
        if re.search(pat, payload):
            raise SecretLeak(f"Refusing to publish: output matches secret pattern {pat!r}")


def hours_since(ts: str, now: str) -> float:
    return round((parse_ts(now) - parse_ts(ts)).total_seconds() / 3600, 1)


def build_public_data(data_dir=None, now: str = None, include_test_example: bool = True) -> Dict[str, Any]:
    now = now or utcnow()
    state = State(data_dir)
    derived = derive(state, now)
    provs = config.providers()
    site = config.site_config()
    sev = config.severity_config()
    stale_h = sev.get("stale_after_hours", 72)
    live_runs = [r for r in state.runs if r.get("mode") == "live"]
    runs = live_runs or state.runs
    last_attempt = runs[-1] if runs else None
    last_success = next((r for r in reversed(runs) if r["status"] in ("success", "partial")), None)

    quiet = config.baseline_only_providers()
    fee_cats = ("collection_fee", "collection_surcharge", "payout_fee", "tax", "settlement")
    hidden = lambda o: o.get("provider_id") in quiet and o.get("category") in fee_cats  # noqa: E731
    latest = [pick(o, OBS_FIELDS) for o in state.latest.values() if not hidden(o)]
    for o in latest:
        o["age_hours"] = hours_since(o["last_confirmed_at"], now) if o.get("last_confirmed_at") else None
        o["stale"] = o["age_hours"] is not None and o["age_hours"] > stale_h
    baselines = [pick(o, OBS_FIELDS) for o in derived["baselines"]]
    manual = [pick(o, OBS_FIELDS) for o in derived["manual"]]

    sources = []
    for p in provs:
        for s in p["sources"]:
            reg = state.sources.get(s["id"], {})
            age = hours_since(reg["last_success_at"], now) if reg.get("last_success_at") else None
            sources.append({"provider_id": p["id"], "source_id": s["id"], "url": s["url"], "type": s["type"], "purpose": s.get("purpose"),
                            "last_attempt_at": reg.get("last_attempt_at"), "last_success_at": reg.get("last_success_at"),
                            "last_ok": reg.get("last_ok"), "last_error_kind": reg.get("last_error_kind"), "last_status": reg.get("last_status"),
                            "consecutive_failures": reg.get("consecutive_failures", 0), "observations": reg.get("last_observations", 0),
                            "age_hours": age, "stale": age is None or age > stale_h})

    profiles = []
    for p in provs:
        sch = derived["schedules"][p["id"]]
        profiles.append({"id": p["id"], "name": p["name"], "short_name": p["short_name"], "product": p["product"], "website": p["website"],
                         "pricing_basis": p.get("pricing_basis"), "preferred_source": p.get("preferred_source"), "status": sch["status"],
                         "observations": [o for o in latest if o["provider_id"] == p["id"]],
                         "baseline": [o for o in baselines if o["provider_id"] == p["id"]],
                         "manual": [o for o in manual if o["provider_id"] == p["id"]],
                         "sources": [s for s in sources if s["provider_id"] == p["id"]]})

    events = [pick(e, EVENT_FIELDS) for e in state.events if not e.get("test") and not hidden(e)]
    hist: Dict[str, dict] = {}
    for h in state.history:
        if hidden(h) or h["category"] not in ("collection_fee", "collection_surcharge", "payout_fee", "settlement"):
            continue
        s = hist.setdefault(h["key"], {"key": h["key"], "provider_id": h["provider_id"], "label": h["label"], "metric": h["metric"],
                                       "method": h["method"], "currency": h["currency"], "country": h["country"], "network": h["network"],
                                       "card_region": h["card_region"], "source_id": h["source_id"], "source_url": h["source_url"],
                                       "verification_status": h["verification_status"], "points": []})
        v = h["value"]
        s["points"].append({"observed_at": h["observed_at"], "percent": v.get("percent"), "fixed": v.get("fixed"), "cap": v.get("cap"),
                            "fixed_waived_below": v.get("fixed_waived_below"), "days": v.get("days"), "text": v.get("text")})

    test_alerts = {"label": "TEST — simulated from isolated fixture data. Not market events.", "events": []}
    if include_test_example:
        from .simulate import simulated_change
        names = {p["id"]: p["name"] for p in provs}
        sim = simulated_change()
        for e in sim["events"]:
            e2 = pick(e, EVENT_FIELDS)
            e2["test"] = True
            e2["insight"] = change_insight(e, names.get(e["provider_id"], e["provider_id"]))
            test_alerts["events"].append(e2)

    briefs = []
    wdir = state.dir / "reports" / "weekly"
    for f in sorted(wdir.glob("*.json"), reverse=True) if wdir.exists() else []:
        b = read_json(f, dict)
        md = f.with_suffix(".md")
        b["markdown"] = md.read_text(encoding="utf-8") if md.exists() else ""
        briefs.append(b)
    daily = []
    ddir = state.dir / "reports" / "daily"
    for f in sorted(ddir.glob("*.json"), reverse=True)[:30] if ddir.exists() else []:
        d = read_json(f, dict)
        d["markdown"] = f.with_suffix(".md").read_text(encoding="utf-8") if f.with_suffix(".md").exists() else ""
        daily.append(d)

    failures = [pick(f, FAIL_FIELDS) for f in state.failures[-300:]]
    meta = {
        "generated_at": now, "site": pick(site, SITE_FIELDS), "default_benchmark": config.providers_config()["default_benchmark"],
        "last_attempted_scan": pick(last_attempt, RUN_FIELDS) if last_attempt else None,
        "last_successful_scan": pick(last_success, RUN_FIELDS) if last_success else None,
        "next_runs": next_runs(now), "provider_count": len(provs), "source_count": len(sources),
        "sources_ok": sum(1 for s in sources if s["last_ok"]), "observation_count": len(latest),
        "event_count": len(events), "active_discrepancies": sum(1 for d in state.discrepancies if d.get("active")),
        "data_mode": last_attempt["mode"] if last_attempt else "none", "stale_after_hours": stale_h,
        "providers_priced": [k for k, s in derived["schedules"].items() if s["rules"]],
    }
    return {
        "meta.json": meta,
        "providers.json": profiles,
        "pricing.json": {"schedules": derived["schedules"], "fx_default": site["fx_assumption_default"], "vat_default_rate": 7.5,
                         "scenarios": _scenarios(), "reference_scenarios": sev.get("reference_scenarios", [])},
        "events.json": events,
        "discrepancies.json": [pick(d, DISC_FIELDS) for d in state.discrepancies],
        "failures.json": failures,
        "runs.json": [pick(r, RUN_FIELDS) for r in state.runs[-120:]],
        "insights.json": derived["insights"],
        "history.json": list(hist.values()),
        "sources.json": sources,
        "briefs.json": briefs,
        "daily.json": daily,
        "test_alerts.json": test_alerts,
        "severity.json": sev,
    }


def _scenarios() -> List[dict]:
    return [
        {"id": "sme", "label": "SME checkout", "amount": 15000, "count": 400, "method": "local_card", "ccy": "NGN",
         "dist": [[2500, 35], [10000, 40], [40000, 25]]},
        {"id": "ecommerce", "label": "E-commerce", "amount": 45000, "count": 3000, "method": "local_card", "ccy": "NGN",
         "dist": [[8000, 30], [30000, 40], [120000, 30]]},
        {"id": "subscriptions", "label": "Subscriptions", "amount": 4500, "count": 8000, "method": "local_card", "ccy": "NGN",
         "dist": [[2000, 30], [4500, 50], [15000, 20]]},
        {"id": "enterprise", "label": "Large enterprise", "amount": 250000, "count": 20000, "method": "bank_transfer", "ccy": "NGN",
         "dist": [[50000, 30], [250000, 50], [1500000, 20]]},
        {"id": "international", "label": "International business", "amount": 120, "count": 1500, "method": "intl_card", "ccy": "USD",
         "network": "visa", "dist": [[40, 40], [120, 40], [600, 20]]},
    ]


def write_public_data(out_dir: Path, payload: Dict[str, Any]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, obj in payload.items():
        text = json.dumps(obj, ensure_ascii=False, indent=None, separators=(",", ":"), default=str)
        scan_for_secrets(text)
        (out_dir / name).write_text(text, encoding="utf-8")


def build_site(out: Path = None, site_url: str = "", data_dir=None, now: str = None) -> Path:
    out = Path(out or paths.SITE_OUT)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(paths.SITE_SRC, out)
    payload = build_public_data(data_dir, now)
    write_public_data(out / "data", payload)
    site_url = site_url.rstrip("/") + "/" if site_url else ""
    for page in ("index.html",):
        p = out / page
        html = p.read_text(encoding="utf-8")
        html = html.replace("%%SITE_URL%%", site_url).replace("%%OG_IMAGE%%", (site_url or "./") + "assets/og-image.png")
        html = html.replace("%%BUILD_TIME%%", payload["meta.json"]["generated_at"])
        p.write_text(html, encoding="utf-8")
        scan_for_secrets(html)
    shutil.copy(out / "index.html", out / "404.html")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    (out / "robots.txt").write_text("User-agent: *\nAllow: /\n" + (f"Sitemap: {site_url}sitemap.xml\n" if site_url else ""), encoding="utf-8")
    if site_url:
        (out / "sitemap.xml").write_text(
            f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>{site_url}</loc>'
            f'<lastmod>{payload["meta.json"]["generated_at"][:10]}</lastmod></url></urlset>\n', encoding="utf-8")
    return out
