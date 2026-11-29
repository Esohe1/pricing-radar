"""Change detection, false-positive prevention and source-discrepancy detection.

Rules
  * Like-for-like only: observations are compared on the full key (provider, product,
    country, currency, category, metric, method, card region, network, source).
  * The first observation of a key establishes a baseline; it is never a change event.
  * Only value fingerprints are compared, so evidence wording / formatting never triggers.
  * A previously numeric field that is now missing is an *extraction gap*, not a change:
    the last successful observation is preserved and the gap is logged.
  * Failed requests never touch the latest store.
  * Event ids are deterministic (key + old fingerprint + new fingerprint) so re-running a
    scan cannot create duplicate events.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from .fees import compute_fee
from .models import MATERIAL_FIELDS, sha

NUMERIC_FIELDS = ("percent", "fixed", "cap", "minimum", "fixed_waived_below", "days", "rate")
SEV_ORDER = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}

NETWORK_COVERS = {
    "visa": {"visa"}, "mastercard": {"mastercard"}, "amex": {"amex"}, "verve": {"verve"},
    "visa_mastercard": {"visa", "mastercard"}, "visa_mastercard_verve": {"visa", "mastercard", "verve"},
    "cards_generic": {"visa", "mastercard"}, "any": {"visa", "mastercard", "amex", "verve"},
}
METHOD_COVERS = {"all_local": {"all_local", "local_card", "bank_transfer", "ussd"}}


def max_sev(*levels: str) -> str:
    return max(levels, key=lambda s: SEV_ORDER.get(s, 0)) if levels else "info"


def field_changes(old: dict, new: dict) -> List[dict]:
    out = []
    for f in MATERIAL_FIELDS:
        a, b = old.get(f), new.get(f)
        if a == b:
            continue
        ch = {"field": f, "previous": a, "new": b}
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
            ch["absolute_change"] = round(b - a, 6)
            ch["relative_change_pct"] = round((b - a) / a * 100, 2) if a else None
        out.append(ch)
    return out


def is_extraction_gap(old: dict, new: dict) -> bool:
    """Numeric field present before, missing now → treat as an extraction gap."""
    for f in NUMERIC_FIELDS:
        if isinstance(old.get(f), (int, float)) and new.get(f) is None:
            return True
    if old.get("tiers") and not new.get("tiers"):
        return True
    return False


def impact_estimate(obs_old: dict, obs_new: dict, severity_cfg: dict) -> Optional[dict]:
    """Mathematical estimate of monthly fee impact on illustrative reference scenarios."""
    if obs_new["category"] not in ("collection_fee", "collection_surcharge"):
        return None
    v_old, v_new = obs_old["value"], obs_new["value"]
    ccys = {v_old.get("fixed_currency"), v_old.get("cap_currency"), v_new.get("fixed_currency"), v_new.get("cap_currency")} - {None}
    if obs_new["currency"] not in ("NGN", "any") or ccys - {"NGN"}:
        return None
    rows = []
    for sc in severity_cfg.get("reference_scenarios", []):
        a = compute_fee(v_old, sc["amount"])["fee"]
        b = compute_fee(v_new, sc["amount"])["fee"]
        rows.append({"scenario": sc["label"], "amount": sc["amount"], "monthly_count": sc["monthly_count"],
                     "fee_before": a, "fee_after": b, "monthly_change": round((b - a) * sc["monthly_count"], 2)})
    return {"basis": "Illustrative reference scenarios from config/severity.json (not market data).", "currency": "NGN", "rows": rows}


def severity_for(changes: List[dict], obs_new: dict, impact: Optional[dict], cfg: dict) -> str:
    th = cfg.get("thresholds", {})
    levels = ["info"]

    def band(value, key):
        t = th.get(key, {})
        v = abs(value)
        for lvl in ("high", "medium", "low"):
            if lvl in t and v >= t[lvl]:
                return lvl
        return "info"

    for ch in changes:
        if ch["field"] == "percent" and ch.get("absolute_change") is not None:
            levels.append(band(ch["absolute_change"], "rate_change_pp"))
        if ch.get("relative_change_pct") is not None and ch["field"] in ("percent", "fixed", "cap", "fixed_waived_below", "minimum"):
            levels.append(band(ch["relative_change_pct"], "relative_change_pct"))
        if ch["field"] in ("cap", "fixed_waived_below") and (ch["previous"] is None or ch["new"] is None):
            levels.append("high")
        if ch["field"] == "status":
            fmap = cfg.get("feature_change_severity", {})
            levels.append(fmap.get(f"{ch['previous']}->{ch['new']}", fmap.get("default", "low")))
        if ch["field"] == "days":
            levels.append(cfg.get("settlement_change_severity", "medium"))
    if impact:
        worst = max((abs(r["monthly_change"]) for r in impact["rows"]), default=0)
        levels.append(band(worst, "monthly_cost_impact_ngn"))
    return max_sev(*levels)


def apply_observations(state, observations: List[dict], severity_cfg: dict, scan_id: str, test: bool = False) -> dict:
    """Merge a scan's successful observations into ``state``; return a summary."""
    summary = {"baselines_established": 0, "unchanged": 0, "changed": 0, "extraction_gaps": 0, "new_events": []}
    existing_ids = {e["id"] for e in state.events}
    for o in observations:
        prev = state.latest.get(o["key"])
        if prev is None:
            o = dict(o, first_observed_at=o["observed_at"], last_confirmed_at=o["observed_at"], confirmations=1)
            state.latest[o["key"]] = o
            state.history.append(_hist(o))
            summary["baselines_established"] += 1
            continue
        if prev["fingerprint"] == o["fingerprint"]:
            prev["last_confirmed_at"] = o["observed_at"]
            prev["confirmations"] = prev.get("confirmations", 1) + 1
            prev["evidence"] = o["evidence"]  # refresh wording without creating an event
            prev["scan_id"] = o["scan_id"]
            summary["unchanged"] += 1
            continue
        if is_extraction_gap(prev["value"], o["value"]):
            summary["extraction_gaps"] += 1
            state.failures.append({"id": "fail_" + sha(scan_id, o["key"], "gap"), "scan_id": scan_id, "provider_id": o["provider_id"],
                                   "source_id": o["source_id"], "url": o["source_url"], "kind": "field_missing",
                                   "status_code": 200, "attempted_at": o["observed_at"],
                                   "message": f"{o['metric']}: a previously observed value is missing; last successful observation preserved."})
            continue
        changes = field_changes(prev["value"], o["value"])
        if not changes:
            prev["last_confirmed_at"] = o["observed_at"]
            summary["unchanged"] += 1
            continue
        impact = impact_estimate(prev, o, severity_cfg)
        sev = severity_for(changes, o, impact, severity_cfg)
        ev = {
            "id": "evt_" + sha(o["key"], prev["fingerprint"], o["fingerprint"]),
            "test": test,
            "provider_id": o["provider_id"], "product": o["product"], "country": o["country"], "currency": o["currency"],
            "category": o["category"], "metric": o["metric"], "label": o["label"], "method": o["method"],
            "card_region": o["card_region"], "network": o["network"], "key": o["key"],
            "previous_value": prev["value"], "new_value": o["value"], "changes": changes,
            "previous_observed_at": prev["observed_at"], "observed_at": o["observed_at"],
            "source_id": o["source_id"], "source_url": o["source_url"], "source_type": o["source_type"],
            "evidence": o["evidence"], "previous_evidence": prev["evidence"], "verification_status": o["verification_status"],
            "severity": sev, "material": SEV_ORDER[sev] >= SEV_ORDER[severity_cfg.get("material_min_severity", "medium")],
            "impact_estimate": impact, "scan_id": scan_id,
        }
        new = dict(o, first_observed_at=o["observed_at"], last_confirmed_at=o["observed_at"], confirmations=1,
                   previous_fingerprint=prev["fingerprint"])
        state.latest[o["key"]] = new
        state.history.append(_hist(new))
        summary["changed"] += 1
        if ev["id"] not in existing_ids:
            state.events.append(ev)
            existing_ids.add(ev["id"])
            summary["new_events"].append(ev)
    return summary


def _hist(o: dict) -> dict:
    keep = ("id", "key", "comparison_key", "provider_id", "product", "country", "currency", "category", "metric", "label", "method",
            "card_region", "network", "value", "fingerprint", "source_id", "source_url", "source_type", "evidence",
            "observed_at", "verification_status", "scan_id")
    return {k: o.get(k) for k in keep}


# -- source discrepancies -------------------------------------------------------------------
def _fee_fields(v: dict) -> tuple:
    return tuple(v.get(k) for k in ("percent", "fixed", "cap"))


def baseline_discrepancies(baselines: List[dict], public: List[dict]) -> List[dict]:
    """Approved baseline vs automated public observations for the same provider.

    Public sources that state the *same* differing value for one baseline rule are consolidated
    into a single discrepancy that carries evidence from every source. Its ID is the one the
    first source (by source ID) would have had alone, so an existing alert is kept; the IDs of
    the other per-source records are listed in ``merged_ids`` so they can be marked superseded.
    """
    out = []
    for b in baselines:
        if b["category"] != "collection_fee":
            continue
        groups: Dict[tuple, List[dict]] = {}
        for p in public:
            if p["provider_id"] != b["provider_id"] or p["metric"] != b["metric"] or p["card_region"] != b["card_region"]:
                continue
            if p["method"] not in METHOD_COVERS.get(b["method"], {b["method"]}):
                continue
            if not (NETWORK_COVERS.get(b["network"], {b["network"]}) & NETWORK_COVERS.get(p["network"], {p["network"]})):
                continue
            if _fee_fields(b["value"]) == _fee_fields(p["value"]):
                continue
            groups.setdefault(_fee_fields(p["value"]), []).append(p)
        for _, ps in sorted(groups.items(), key=lambda kv: str(kv[0])):
            ps = sorted(ps, key=lambda o: (o["source_id"], o["key"]))
            ids = ["disc_" + sha("baseline", b["key"], p["key"], b["fingerprint"], p["fingerprint"]) for p in ps]
            stated = "; ".join(f"{p['source_type'].replace('_', ' ')} `{p['source_id']}` states {p['value'].get('text')} ({p['label']})" for p in ps)
            n = f"{len(ps)} official public sources" if len(ps) > 1 else "Public source"
            out.append({
                "id": ids[0], "merged_ids": ids,
                "provider_id": b["provider_id"], "kind": "baseline_vs_public", "metric": b["metric"],
                "title": f"{b['label']}: approved baseline differs from " + ("official public pages" if len(ps) > 1 else "an official public page"),
                "description": f"Approved baseline: {b['value'].get('text')}. {n}: {stated}.",
                "sources": [
                    {"source_id": b["source_id"], "url": b["source_url"], "value": b["value"].get("text"),
                     "evidence": "Provider-supplied, authorised reference data", "verification_status": b["verification_status"]},
                ] + [{"source_id": p["source_id"], "url": p["source_url"], "value": p["value"].get("text"), "evidence": p["evidence"],
                      "verification_status": p["verification_status"]} for p in ps],
                "preferred_source": b["source_id"],
                "resolution_policy": "Approved baseline retained for benchmarking. Public page flagged for review; never silently replaced.",
                "status": "open_review_required",
            })
    return out


def cross_source_discrepancies(public: List[dict]) -> List[dict]:
    """Same provider + comparison key, different official sources, different values."""
    groups: Dict[str, List[dict]] = {}
    for o in public:
        if o["category"] in ("collection_fee", "payout_fee", "collection_surcharge"):
            groups.setdefault(o["comparison_key"], []).append(o)
    out = []
    for ck, obs in groups.items():
        fps = {o["fingerprint"] for o in obs}
        if len(obs) < 2 or len(fps) < 2:
            continue
        if len({_fee_fields(o["value"]) for o in obs}) < 2:
            continue
        obs = sorted(obs, key=lambda o: o["source_id"])
        out.append({
            "id": "disc_" + sha("cross", ck, sorted(fps)), "provider_id": obs[0]["provider_id"], "kind": "cross_source_conflict",
            "metric": obs[0]["metric"], "title": f"{obs[0]['label']}: official sources disagree",
            "description": "; ".join(f"{o['source_id']}: {o['value'].get('text')}" for o in obs),
            "sources": [{"source_id": o["source_id"], "url": o["source_url"], "value": o["value"].get("text"), "evidence": o["evidence"],
                         "verification_status": o["verification_status"]} for o in obs],
            "preferred_source": None, "country": obs[0]["country"], "currency": obs[0]["currency"],
            "resolution_policy": "Both values preserved. The more specific documentation is preferred where configured; flagged for review.",
            "status": "open_review_required",
        })
    return out


def merge_discrepancies(state, found: List[dict], now: str, provider_pref: Dict[str, Optional[str]]) -> List[dict]:
    """Upsert discrepancies; return the ones that are new this run."""
    by_id = {d["id"]: d for d in state.discrepancies}
    new = []
    for d in found:
        if d.get("preferred_source") is None and provider_pref.get(d["provider_id"]):
            d["preferred_source"] = provider_pref[d["provider_id"]]
        if d["id"] in by_id:
            cur = by_id[d["id"]]
            cur["last_seen"] = now
            cur["active"] = True
            cur.pop("superseded_by", None)
            # Keep the stored record in step with the current evidence (e.g. a source consolidated in).
            for k in ("title", "description", "sources", "merged_ids"):
                if k in d:
                    cur[k] = d[k]
        else:
            d = dict(d, first_detected=now, last_seen=now, active=True)
            state.discrepancies.append(d)
            by_id[d["id"]] = d
            new.append(d)
    seen = {d["id"] for d in found}
    merged_into = {m: d["id"] for d in found for m in d.get("merged_ids", []) if m != d["id"]}
    for d in state.discrepancies:
        if d["id"] not in seen:
            d["active"] = False
            if d["id"] in merged_into:
                d["superseded_by"] = merged_into[d["id"]]
    return new
