"""End-to-end monitoring run: retrieve → validate → compare → detect → intelligence →
persist → reports → alerts."""
from __future__ import annotations

import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

from . import alerts as alerting
from . import config, reports
from .collectors import get_collector
from .detect import (SEV_ORDER, apply_observations, baseline_discrepancies, cross_source_discrepancies,
                     merge_discrepancies)
from .http import Fetcher, FixtureFetcher
from .intelligence import baseline_insights, change_insight
from .log import log
from .models import sha, utcnow
from .pricing_model import build_schedules
from .store import State

ALLOWED_CCY = {"NGN", "USD", "GHS", "KES", "ZAR", "XOF", "EGP", "RWF", "USDT", "any"}
EXPECTED_BLOCK_KINDS = ("blocked_by_bot_protection", "access_restricted", "robots_disallowed")


def validate(observations: List[dict]) -> tuple:
    ok, bad, seen = [], [], {}
    for o in observations:
        v = o["value"]
        problems = []
        if o["currency"] not in ALLOWED_CCY:
            problems.append(f"unknown currency {o['currency']}")
        p = v.get("percent")
        if p is not None and not (0 <= p <= 15):
            problems.append(f"percent out of range: {p}")
        for f in ("fixed", "cap", "minimum", "fixed_waived_below"):
            if v.get(f) is not None and v[f] < 0:
                problems.append(f"negative {f}")
        if not o.get("source_url") or not o.get("evidence"):
            problems.append("missing source or evidence")
        if o["key"] in seen and seen[o["key"]] != o["fingerprint"]:
            problems.append("conflicting duplicate within one source")
        if problems:
            bad.append((o, problems))
            continue
        if o["key"] in seen:
            continue  # exact duplicate within the scan
        seen[o["key"]] = o["fingerprint"]
        ok.append(o)
    return ok, bad


def fixture_fetcher(fixtures_dir: Path, failures: Optional[Dict[str, str]] = None) -> FixtureFetcher:
    mapping = {}
    for p in config.providers():
        for s in p["sources"]:
            for ext in (".html", ".txt"):
                f = fixtures_dir / (s["id"] + ext)
                if f.exists():
                    mapping[s["url"]] = f
    return FixtureFetcher(mapping, failures)


def live_fetcher() -> Fetcher:
    cfg = config.providers_config()
    d = cfg["defaults"]
    return Fetcher(user_agent=cfg["user_agent"], timeout=d["timeout_seconds"], retries=d["retries"],
                   backoff=d["backoff_seconds"], min_interval=d["min_interval_seconds"])


def public_latest(state: State) -> List[dict]:
    return [o for o in state.latest.values() if o["verification_status"] in ("automated_extraction", "manually_verified")]


def derive(state: State, now: str) -> dict:
    """Recompute schedules, discrepancies and insights from the persisted state."""
    provs = config.providers()
    base = config.baseline_observations(state.dir)
    manual = config.manual_observations(state.dir)
    pub = public_latest(state)
    quiet = config.baseline_only_providers()
    withdraw_discrepancies(state, quiet)
    found = ([d for d in baseline_discrepancies(base, pub) if d["provider_id"] not in quiet]
             + [d for d in cross_source_discrepancies(pub) if d["provider_id"] not in quiet])
    for p in provs:  # provider-specific conflict rules on the latest preserved observations
        found += [d for d in get_collector(p).cross_source_checks([o for o in pub if o["provider_id"] == p["id"]])
                  if d["provider_id"] not in quiet]
    uniq = {d["id"]: d for d in found}
    new_disc = merge_discrepancies(state, list(uniq.values()), now, {p["id"]: p.get("preferred_source") for p in provs})
    schedules = build_schedules(provs, pub, base, manual)
    fx = {config.site_config()["fx_assumption_default"]["pair"]: config.site_config()["fx_assumption_default"]["rate"]}
    recent_fail = [f for f in state.failures if f["attempted_at"] >= (state.runs[-1]["started_at"] if state.runs else "")]
    names = {p["id"]: p["name"] for p in provs}
    insights = [change_insight(e, names.get(e["provider_id"], e["provider_id"])) for e in reversed(state.events)
                if not e.get("test") and e["provider_id"] not in quiet][:30]
    insights += baseline_insights(schedules, [d for d in state.discrepancies if d.get("active")], recent_fail, fx)
    state.write("derived/schedules.json", schedules)
    state.write("derived/insights.json", insights)
    return {"schedules": schedules, "insights": insights, "new_discrepancies": new_disc, "baselines": base, "manual": manual}


def run_daily(data_dir=None, fetcher=None, mode: str = "live", send_alerts: bool = True, now: Optional[str] = None,
              gh=None, site_url: str = "") -> dict:
    now = now or utcnow()
    state = State(data_dir)
    scan_id = "scan_" + now.replace(":", "").replace("-", "")[:15] + "_" + sha(now, mode, n=4)
    run = {"scan_id": scan_id, "mode": mode, "started_at": now, "status": "running", "attempted_sources": 0, "successful_sources": 0,
           "failed_sources": 0, "observations": 0, "error": None}
    log("run_started", scan_id=scan_id, mode=mode)
    failures: List[dict] = []
    summary: dict = {}
    try:
        fetcher = fetcher or live_fetcher()
        all_obs: List[dict] = []
        sources: List[dict] = []
        for p in config.providers():
            res = get_collector(p).collect(fetcher, observed_at=now, scan_id=scan_id)
            all_obs += res["observations"]
            failures += res["failures"]
            sources += res["sources"]
        ok, bad = validate(all_obs)
        for o, probs in bad:
            failures.append({"id": "fail_" + sha(scan_id, o["key"], "validation"), "scan_id": scan_id, "provider_id": o["provider_id"],
                             "source_id": o["source_id"], "url": o["source_url"], "kind": "validation_failed", "status_code": 200,
                             "attempted_at": now, "message": "; ".join(probs)})
        summary = apply_observations(state, ok, config.severity_config(), scan_id)
        state.failures += failures
        _update_source_registry(state, sources, now)
        run.update(attempted_sources=len(sources), successful_sources=sum(1 for s in sources if s["ok"]),
                   failed_sources=sum(1 for s in sources if not s["ok"]), observations=len(ok),
                   baselines_established=summary["baselines_established"], unchanged=summary["unchanged"],
                   changed=summary["changed"], extraction_gaps=summary["extraction_gaps"], new_events=len(summary["new_events"]))
        run["status"] = "success" if run["successful_sources"] else "failed"
        if run["successful_sources"] and run["failed_sources"]:
            run["status"] = "partial"
    except Exception as exc:  # the run must still record itself and alert
        run.update(status="error", error="".join(traceback.format_exception_only(type(exc), exc)) + traceback.format_exc()[-1500:])
        log("run_error", level="error", scan_id=scan_id, error=str(exc))
    run["finished_at"] = utcnow()
    state.runs.append(run)
    derived = derive(state, now)
    daily = reports.daily_report(state, run, summary, derived, failures)
    state.write(f"reports/daily/{now[:10]}.json", daily)
    state.write(f"reports/daily/{now[:10]}.md", reports.daily_markdown(daily))
    alert_results = []
    if send_alerts:
        gh = gh if gh is not None else alerting.GitHub.from_env()
        alert_results = send_run_alerts(state, run, summary, derived, failures, gh, site_url)
    state.save()
    log("run_finished", scan_id=scan_id, status=run["status"], alerts=len(alert_results))
    return {"run": run, "summary": summary, "derived": derived, "alerts": alert_results, "failures": failures, "state": state}


def _update_source_registry(state: State, sources: List[dict], now: str) -> None:
    reg = state.sources
    for s in sources:
        r = reg.setdefault(s["source_id"], {"source_id": s["source_id"], "provider_id": s["provider_id"], "url": s["url"], "type": s["type"],
                                            "last_success_at": None, "consecutive_failures": 0})
        r.update(last_attempt_at=now, last_status=s["status_code"], last_error_kind=s["error_kind"], last_ok=s["ok"],
                 last_observations=s["observations"])
        if s["ok"]:
            r["last_success_at"] = now
            r["consecutive_failures"] = 0
        else:
            r["consecutive_failures"] = r.get("consecutive_failures", 0) + 1


def send_run_alerts(state, run, summary, derived, failures, gh, site_url="") -> List[dict]:
    names = {p["id"]: p["name"] for p in config.providers()}
    sev_min = config.severity_config().get("material_min_severity", "medium")
    out = []
    for ev in summary.get("new_events", []):
        if ev.get("test") or SEV_ORDER[ev["severity"]] < SEV_ORDER[sev_min] or ev["provider_id"] in config.baseline_only_providers():
            continue
        ins = change_insight(ev, names.get(ev["provider_id"], ev["provider_id"]))
        title, body, hook = alerting.event_issue(ev, ins, names.get(ev["provider_id"], ev["provider_id"]), site_url)
        out.append(alerting.dispatch(ev["id"], title, body, ["pricing-change", "severity:" + ev["severity"]], state.alerts, gh, hook))
    # Every active discrepancy that has never been alerted (ledger + issue-marker dedup), not
    # only those first seen in this run — so data seeded before alerting was enabled still alerts.
    for d in [x for x in state.discrepancies if x.get("active") and x["id"] not in state.alerts]:
        title, body, hook = alerting.discrepancy_issue(d, names.get(d["provider_id"], d["provider_id"]))
        out.append(alerting.dispatch(d["id"], title, body, ["source-discrepancy"], state.alerts, gh, hook))
    out += reconcile_discrepancy_issues(state, gh, names)
    unexpected = [f for f in failures if f["kind"] not in EXPECTED_BLOCK_KINDS]
    if run["status"] in ("error", "failed") or unexpected:
        sig = "sysfail_" + sha(run["status"], sorted((f["source_id"], f["kind"]) for f in unexpected))
        title, body, hook = alerting.failure_issue(run, unexpected or failures)
        out.append(alerting.dispatch(sig, title, body, ["system-failure"], state.alerts, gh, hook))
    return out


def withdraw_discrepancies(state, providers: set) -> None:
    """Remove stored discrepancies for providers that are not compared publicly; mark any issue
    already opened for them so it is closed on the next alerting run."""
    if not providers:
        return
    keep = []
    for d in state.discrepancies:
        if d["provider_id"] in providers:
            led = state.alerts.get(d["id"])
            if led:
                led.update(withdrawn=True, title="(withdrawn)")
        else:
            keep.append(d)
    state.discrepancies[:] = keep


def _sources_sig(d: dict) -> str:
    return sha(sorted((s["source_id"], s.get("value")) for s in d["sources"]))


def reconcile_discrepancy_issues(state, gh, names: dict) -> List[dict]:
    """Keep already-open discrepancy issues in step with consolidation.

    * An alerted discrepancy whose evidence gained sources has its issue body rewritten, so one
      issue carries the evidence from every source (dedup marker preserved).
    * An alerted discrepancy now superseded by a consolidated one has its issue closed with a
      pointer to the surviving issue.
    """
    out = []
    if gh is None or not hasattr(gh, "update_issue"):
        return out
    for did, led in state.alerts.items():
        if led.get("withdrawn") and led.get("issue") and not led.get("closed"):
            gh.comment(led["issue"], "Closed. Pricing Radar no longer publishes this comparison.")
            gh.update_issue(led["issue"], state="closed", state_reason="not_planned")
            led.update(closed=True, closed_at=utcnow())
            out.append({"id": did, "status": "closed_withdrawn", "issue": led["issue"]})
    by_id = {d["id"]: d for d in state.discrepancies}
    for d in state.discrepancies:
        led = state.alerts.get(d["id"])
        if not led or not led.get("issue"):
            continue
        if d.get("active"):
            sig = _sources_sig(d)
            if "sources_sig" not in led and len(d.get("merged_ids", [])) <= 1:
                led["sources_sig"] = sig  # legacy entry, evidence unchanged
            if led.get("sources_sig") != sig:
                title, body, _ = alerting.discrepancy_issue(d, names.get(d["provider_id"], d["provider_id"]))
                gh.update_issue(led["issue"], title=title, body=body + f"\n\n<!-- pricing-radar:{d['id']} -->\n")
                led.update(sources_sig=sig, title=title, updated_at=utcnow())
                out.append({"id": d["id"], "status": "updated", "issue": led["issue"]})
        elif d.get("superseded_by") and not led.get("closed"):
            target = state.alerts.get(d["superseded_by"], {}).get("issue")
            if not target or not by_id.get(d["superseded_by"], {}).get("active"):
                continue
            gh.comment(led["issue"], f"Consolidated into #{target}, which now lists the evidence from every official source that states "
                                     f"this value. Closing this duplicate. (Discrepancy `{d['id']}` superseded by `{d['superseded_by']}`.)")
            gh.update_issue(led["issue"], state="closed", state_reason="not_planned")
            led.update(closed=True, superseded_by=d["superseded_by"], closed_at=utcnow())
            out.append({"id": d["id"], "status": "closed_superseded", "issue": led["issue"], "into": target})
    return out


def run_weekly(data_dir=None, now: Optional[str] = None, send_alerts: bool = True, gh=None, site_url: str = "") -> dict:
    now = now or utcnow()
    state = State(data_dir)
    derived = derive(state, now)
    brief = reports.weekly_brief(state, derived, now)
    state.write(f"reports/weekly/{brief['id']}.json", brief)
    state.write(f"reports/weekly/{brief['id']}.md", reports.weekly_markdown(brief))
    res = None
    if send_alerts:
        gh = gh if gh is not None else alerting.GitHub.from_env()
        body = reports.weekly_markdown(brief) + (f"\n\nDashboard: {site_url}#/briefs" if site_url else "")
        res = alerting.dispatch("weekly_" + brief["id"], f"[Pricing Radar] Weekly market intelligence brief — {brief['id']}", body,
                                ["weekly-brief"], state.alerts, gh, f"Pricing Radar weekly brief {brief['id']} published.")
    state.save()
    return {"brief": brief, "alert": res}


def week_id(dt: datetime) -> str:
    y, w, _ = dt.isocalendar()
    return f"{y}-W{w:02d}"


def parse_ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def next_runs(now: str) -> dict:
    t = parse_ts(now)
    d = t.replace(hour=7, minute=15, second=0, microsecond=0)
    if d <= t:
        d += timedelta(days=1)
    w = t.replace(hour=7, minute=35, second=0, microsecond=0) + timedelta(days=(7 - t.weekday()) % 7)
    if w <= t:
        w += timedelta(days=7)
    f = lambda x: x.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return {"daily": f(d), "weekly": f(w)}
