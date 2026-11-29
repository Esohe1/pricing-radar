"""Build per-provider fee schedules (the pricing database the simulator reads) from the
approved baselines and the latest successful public observations.

Identical rules apply to every provider:
  * Interswitch Payment Gateways uses its approved provider-supplied baseline (configured
    via ``pricing_basis: approved_baseline``); every other provider uses public observations.
  * Only Nigeria (country NG) collection rules are used for the Nigerian simulator.
  * When several official sources describe the same rule, the provider's configured
    ``preferred_source`` wins, then the more specific source type.
  * Values that are unverified or manual-verification-required are never priced.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from .detect import NETWORK_COVERS

SIM_METHODS = ("local_card", "bank_transfer", "ussd", "virtual_account", "intl_card")
SOURCE_RANK = {"provider_supplied": 0, "official_documentation": 2, "official_support": 2, "official_pricing_page": 3,
               "official_product_page": 4, "official_blog": 5, "manual": 6}
PRICEABLE = ("automated_extraction", "provider_supplied_authorised", "manually_verified")


def _targets(o: dict) -> List[tuple]:
    """Map an observation to (method, networks, txn_currency, specificity)."""
    m, meth = o["metric"], o["method"]
    if m == "local_fee":
        if meth == "all_local":
            return [(x, (), "NGN", 1) for x in ("local_card", "bank_transfer", "ussd")]
        if meth in SIM_METHODS:
            return [(meth, (), "NGN", 2)]
    if m == "virtual_account_fee":
        return [("virtual_account", (), "NGN", 2)]
    if m in ("international_fee", "usd_card_fee", "global_card_fee"):
        nets = tuple(sorted(NETWORK_COVERS.get(o["network"], {o["network"]})))
        ccy = "USD" if m == "usd_card_fee" else o["currency"]
        return [("intl_card", nets, ccy, 2 if o["network"] not in ("cards_generic", "any") else 1)]
    return []


def _surcharges(pool: List[dict], source_id: str) -> List[dict]:
    out = []
    for o in pool:
        if o["category"] != "collection_surcharge" or o["source_id"] != source_id:
            continue
        v = o["value"]
        cond = {"non_us_card_surcharge": "non_us_issued", "three_ds_fee": "three_ds"}.get(o["metric"], "always")
        out.append({"label": o["label"], "percent": v.get("percent"), "fixed": v.get("fixed"), "fixed_currency": v.get("fixed_currency"),
                    "condition": cond, "source_url": o["source_url"], "evidence": o["evidence"]})
    return out


SYM = {"NGN": "NGN ", "USD": "$"}


def _amt(v, ccy):
    if v is None:
        return ""
    return f"{SYM.get(ccy, (ccy or '') + ' ')}{v:,.2f}".replace(".00", "") if v < 100 else f"{SYM.get(ccy, (ccy or '') + ' ')}{v:,.0f}"


def summarise(v: dict) -> str:
    """Canonical, source-neutral one-line description of a fee rule."""
    parts = []
    if v.get("percent") is not None:
        parts.append(f"{v['percent']:g}%")
    if v.get("fixed"):
        parts.append(("+ " if parts else "") + _amt(v["fixed"], v.get("fixed_currency")))
    s = " ".join(parts) or "—"
    if v.get("fixed_waived_below"):
        s += f" (fixed fee waived under {_amt(v['fixed_waived_below'], v.get('waiver_currency'))})"
    if v.get("minimum") is not None:
        s += f", minimum {_amt(v['minimum'], v.get('min_currency'))}"
    if v.get("cap") is not None:
        s += f", capped at {_amt(v['cap'], v.get('cap_currency'))}"
    elif v.get("cap_status") == "not_disclosed":
        s += ", cap not disclosed"
    return s


def build_schedules(providers: List[dict], public_obs: List[dict], baselines: List[dict], manual: List[dict]) -> Dict[str, dict]:
    schedules = {}
    for p in providers:
        pid = p["id"]
        use_baseline = p.get("pricing_basis") == "approved_baseline"
        pub = [o for o in public_obs + [m for m in manual if m["verification_status"] == "manually_verified"]
               if o["provider_id"] == pid and o["verification_status"] in PRICEABLE]
        pool = [b for b in baselines if b["provider_id"] == pid] if use_baseline else pub
        pool = [o for o in pool if o["country"] == "NG" or o["category"] == "collection_surcharge"]
        pref = p.get("preferred_source")
        cands: Dict[tuple, List[tuple]] = {}
        for o in pool:
            if o["category"] != "collection_fee" or o["value"].get("kind") != "fee":
                continue
            for meth, nets, ccy, spec in _targets(o):
                rank = -1 if pref and o["source_id"] == pref else SOURCE_RANK.get(o["source_type"], 9)
                cands.setdefault((meth, nets, ccy), []).append((-spec, rank, o["source_id"], o))
        # VAT treatment: baseline first, then public observations (labelled with their source).
        vat_obs = [o for o in pool if o["category"] == "tax"] or [o for o in pub if o["category"] == "tax"]
        vat = {"treatment": "not_disclosed", "rate": None, "source_url": None, "source_type": None,
               "note": "VAT treatment not stated in accessible official sources; estimates are conditional."}
        if vat_obs:
            v = vat_obs[0]
            note = v["evidence"] + (" (public source; baseline silent on VAT)" if use_baseline else "")
            if use_baseline and p.get("compare_public_to_baseline") is False:
                note = f"VAT {v['value'].get('treatment') or 'treatment'} as stated on the provider's official public page; the baseline is silent on VAT."
            vat = {"treatment": v["value"].get("treatment"), "rate": v["value"].get("rate"), "source_url": v["source_url"],
                   "source_type": v["source_type"], "note": note}
        rules = []
        for (meth, nets, ccy), lst in sorted(cands.items(), key=lambda kv: (SIM_METHODS.index(kv[0][0]), kv[0][1], kv[0][2])):
            lst.sort(key=lambda t: (t[0], t[1], t[2]))
            o = lst[0][3]
            v = o["value"]
            rules.append({
                "id": f"{pid}:{meth}:{'-'.join(nets) or 'all'}:{ccy}", "provider_id": pid, "method": meth, "networks": list(nets),
                "txn_currency": ccy, "label": o["label"], "text": summarise(v), "source_text": v.get("text"),
                "percent": v.get("percent"), "fixed": v.get("fixed"), "fixed_currency": v.get("fixed_currency"),
                "cap": v.get("cap"), "cap_currency": v.get("cap_currency"), "cap_status": v.get("cap_status"),
                "minimum": v.get("minimum"), "min_currency": v.get("min_currency"),
                "fixed_waived_below": v.get("fixed_waived_below"), "waiver_currency": v.get("waiver_currency"),
                "surcharges": _surcharges(pool, o["source_id"]) if meth == "intl_card" else [],
                "vat": {"treatment": vat["treatment"], "rate": vat["rate"]},
                "source_id": o["source_id"], "source_url": o["source_url"], "source_type": o["source_type"],
                "verification_status": o["verification_status"], "observed_at": o["observed_at"], "evidence": o["evidence"],
                "notes": o.get("notes"),
                "alternatives": [{"source_id": t[3]["source_id"], "source_url": t[3]["source_url"], "text": t[3]["value"].get("text")}
                                 for t in lst[1:] if t[3]["fingerprint"] != o["fingerprint"]],
            })
        status = "approved_baseline" if use_baseline and rules else ("public_observation" if rules else "unverified")
        schedules[pid] = {
            "provider_id": pid, "name": p["name"], "short_name": p["short_name"], "pricing_basis": p.get("pricing_basis"),
            "status": status, "rules": rules, "vat": vat,
            "methods_priced": sorted({r["method"] for r in rules}, key=SIM_METHODS.index),
        }
    return schedules


def select_rule(schedule: dict, method: str, network: Optional[str] = None, txn_currency: str = "NGN") -> Optional[dict]:
    cands = [r for r in schedule["rules"] if r["method"] == method and (method != "intl_card" or network in r["networks"])]
    if not cands:
        return None
    for want in (txn_currency, "any"):
        for r in cands:
            if r["txn_currency"] == want:
                return r
    return cands[0]
