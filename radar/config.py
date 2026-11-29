"""Configuration, approved baselines and manual records loaders."""
from __future__ import annotations

from typing import List

from . import paths
from .models import make_observation
from .store import read_json


def providers_config() -> dict:
    return read_json(paths.CONFIG / "providers.json", dict)


def severity_config() -> dict:
    return read_json(paths.CONFIG / "severity.json", dict)


def site_config() -> dict:
    return read_json(paths.CONFIG / "site.json", dict)


def providers() -> List[dict]:
    return [p for p in providers_config()["providers"] if p.get("enabled", True)]


def baseline_only_providers() -> set:
    """Approved-baseline providers whose public fee pages are not compared with, or shown
    beside, the baseline (``compare_public_to_baseline: false``). Their public pages are still
    read for monitoring health and non-fee facts; the baseline is never replaced either way."""
    return {p["id"] for p in providers() if p.get("pricing_basis") == "approved_baseline"
            and p.get("compare_public_to_baseline") is False}


def provider_map() -> dict:
    return {p["id"]: p for p in providers()}


def baseline_observations(data_dir=None) -> List[dict]:
    doc = read_json(paths.data_dir(data_dir) / "baselines" / "approved_baselines.json", lambda: {"baselines": []})
    out = []
    for b in doc.get("baselines", []):
        for it in b["items"]:
            o = make_observation(
                provider_id=b["provider_id"], product=b["product"], source=b["source"], category=it["category"],
                metric=it["metric"], value=it["value"], evidence=it["value"].get("text", ""),
                country=it.get("country", "NG"), currency=it.get("currency", "NGN"), method=it.get("method", "all"),
                card_region=it.get("card_region", "na"), network=it.get("network", "any"),
                verification="provider_supplied_authorised", observed_at=b["authorised_on"], label=it.get("label"),
                notes=b["label"] + ". " + b["statement"])
            out.append(o)
    return out


def manual_observations(data_dir=None) -> List[dict]:
    doc = read_json(paths.data_dir(data_dir) / "manual" / "manual_records.json", lambda: {"records": []})
    out = []
    for r in doc.get("records", []):
        status = r.get("verification_status", "manual_verification_required")
        o = make_observation(
            provider_id=r["provider_id"], product=r["product"], source=r["source"], category=r["category"], metric=r["metric"],
            value=r["value"], evidence=r.get("evidence", ""), country=r.get("country", "NG"), currency=r.get("currency", "NGN"),
            method=r.get("method", "all"), card_region=r.get("card_region", "na"), network=r.get("network", "any"),
            verification=status, observed_at=r.get("verified_on") or "2026-11-28T00:00:00Z", label=r.get("label"),
            notes=(f"Manually verified by {r['verified_by']} on {r['verified_on']}." if status == "manually_verified"
                   else "Manual verification record: automated extraction unavailable. Not a successful scan."))
        out.append(o)
    return out
