"""Observation data model.

An *observation* is one fact read from one source at one moment. Observations are
compared like-for-like using ``key`` (provider, product, country, currency, category,
metric, method, card region, network and source). The value fingerprint covers the
value only, so evidence-text or formatting changes never register as price changes.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Optional

FEATURE_STATUSES = ("available", "unavailable", "coming_soon", "not_disclosed", "unverified")

VERIFICATION_STATUSES = (
    "automated_extraction",          # parsed by a collector from an official public source
    "provider_supplied_authorised",  # approved baseline supplied by the provider/creator
    "manually_verified",             # a person checked an official source and recorded it
    "manual_verification_required",  # automated extraction unavailable; value not confirmed
    "test_fixture",                  # isolated test data, never published as market data
)

SOURCE_TYPES = (
    "official_pricing_page", "official_documentation", "official_blog", "official_support",
    "official_product_page", "status_page", "provider_supplied", "manual",
)

CATEGORIES = (
    "collection_fee",   # fees on money collected from customers
    "collection_surcharge",
    "payout_fee",       # fees on withdrawals / transfers out
    "settlement",       # settlement to bank or balance availability
    "platform_fee",     # setup, integration, monthly
    "tax",
    "feature",
    "payment_method",
    "currency",
    "claim",            # reliability / security / track-record claims (as published)
    "other_fee",
)

# Numeric value fields that constitute a material price change.
MATERIAL_FIELDS = (
    "percent", "fixed", "cap", "minimum", "fixed_waived_below", "amount", "days",
    "status", "treatment", "rate", "tiers", "cap_status",
)


def utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha(*parts: Any, n: int = 12) -> str:
    raw = "|".join(json.dumps(p, sort_keys=True, default=str) if not isinstance(p, str) else p for p in parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:n]


def fingerprint(value: dict) -> str:
    clean = {k: v for k, v in value.items() if k in MATERIAL_FIELDS or k in (
        "fixed_currency", "cap_currency", "min_currency", "waiver_currency", "unit", "kind", "currency", "currencies")}
    return sha(clean, n=16)


def comparison_key(provider_id: str, product: str, country: str, currency: str, category: str,
                   metric: str, method: str, card_region: str, network: str) -> str:
    return "|".join([provider_id, product, country, currency, category, metric, method, card_region, network])


def make_observation(
    *, provider_id: str, product: str, source: dict, category: str, metric: str, value: dict,
    evidence: str, country: str = "NG", currency: str = "NGN", method: str = "all",
    card_region: str = "na", network: str = "any", verification: str = "automated_extraction",
    observed_at: Optional[str] = None, scan_id: Optional[str] = None, notes: Optional[str] = None,
    label: Optional[str] = None,
) -> dict:
    assert category in CATEGORIES, category
    assert verification in VERIFICATION_STATUSES, verification
    if "status" in value:
        assert value["status"] in FEATURE_STATUSES + ("published", "stated_none"), value["status"]
    observed_at = observed_at or utcnow()
    ckey = comparison_key(provider_id, product, country, currency, category, metric, method, card_region, network)
    key = ckey + "|" + source["id"]
    fp = fingerprint(value)
    evidence = " ".join((evidence or "").split())
    if len(evidence) > 320:
        evidence = evidence[:317] + "..."
    return {
        "id": "obs_" + sha(key, fp, observed_at),
        "key": key,
        "comparison_key": ckey,
        "provider_id": provider_id,
        "product": product,
        "country": country,
        "currency": currency,
        "category": category,
        "metric": metric,
        "label": label or metric.replace("_", " ").replace("feature:", "").replace("method:", ""),
        "method": method,
        "card_region": card_region,
        "network": network,
        "value": value,
        "fingerprint": fp,
        "source_id": source["id"],
        "source_url": source["url"],
        "source_type": source.get("type", "manual"),
        "evidence": evidence,
        "observed_at": observed_at,
        "verification_status": verification,
        "scan_id": scan_id,
        "notes": notes,
    }


def fee(percent: Optional[float] = None, fixed: Optional[float] = None, fixed_currency: Optional[str] = None,
        cap: Optional[float] = None, cap_currency: Optional[str] = None, cap_status: Optional[str] = None,
        minimum: Optional[float] = None, min_currency: Optional[str] = None,
        fixed_waived_below: Optional[float] = None, waiver_currency: Optional[str] = None,
        text: str = "") -> dict:
    """Structured fee value. ``cap_status`` distinguishes a stated cap from one not disclosed."""
    v: dict = {"kind": "fee", "status": "published", "percent": percent, "fixed": fixed,
               "fixed_currency": fixed_currency, "cap": cap, "cap_currency": cap_currency,
               "cap_status": cap_status or ("stated" if cap is not None else "not_disclosed"),
               "minimum": minimum, "min_currency": min_currency,
               "fixed_waived_below": fixed_waived_below, "waiver_currency": waiver_currency, "text": text}
    return v


def status_value(status: str, text: str = "") -> dict:
    assert status in FEATURE_STATUSES + ("stated_none",), status
    return {"kind": "status", "status": status, "text": text}
