"""Transaction-level fee engine. Mirrored exactly by site/assets/js/fees.js and verified
against the shared vectors in tests/fixtures/fee_vectors.json.

Order of operations (per transaction, never against monthly volume):
  1. percentage fee  = amount × percent
  2. fixed fee       = fixed (waived when amount < waiver threshold)
  3. minimum         = raise subtotal to the minimum, if any
  4. cap             = lower subtotal to the cap, if a cap is stated
  5. surcharges      = conditional extras applied after the cap (e.g. non-US card, 3-D Secure)
  6. VAT             = optional, by the selected VAT mode and the provider's stated treatment
Amounts in other currencies are converted only with an explicit FX assumption.
"""
from __future__ import annotations

from typing import Dict, Optional

DEFAULT_VAT_RATE = 7.5


class FxRequired(Exception):
    def __init__(self, pair: str):
        super().__init__(f"An explicit exchange-rate assumption is required for {pair}")
        self.pair = pair


def convert(amount: Optional[float], from_ccy: Optional[str], to_ccy: str, fx: Optional[Dict[str, float]], flags: set) -> Optional[float]:
    if amount is None:
        return None
    if not from_ccy or from_ccy in ("any", to_ccy):
        return amount
    fx = fx or {}
    direct, inverse = f"{from_ccy}/{to_ccy}", f"{to_ccy}/{from_ccy}"
    if fx.get(direct):
        flags.add("fx_converted")
        return amount * fx[direct]
    if fx.get(inverse):
        flags.add("fx_converted")
        return amount / fx[inverse]
    raise FxRequired(direct)


def r2(x: float) -> float:
    return float(f"{x + 1e-12:.2f}") if x >= 0 else float(f"{x - 1e-12:.2f}")


def compute_fee(rule: dict, amount: float, txn_currency: str = "NGN", fx: Optional[Dict[str, float]] = None,
                vat_mode: str = "exclude", include_3ds: bool = False, issuer_region: str = "non_us",
                override: Optional[dict] = None) -> dict:
    """Return the fee for one transaction under ``rule``."""
    flags: set = set()
    rule = dict(rule)
    if override:
        for k in ("percent", "fixed", "cap"):
            if override.get(k) is not None:
                rule[k] = override[k]
                if k == "cap":
                    rule["cap_status"] = "stated"
                    rule["cap_currency"] = rule.get("cap_currency") or txn_currency
                if k == "fixed":
                    rule["fixed_currency"] = rule.get("fixed_currency") or txn_currency
        flags.add("negotiated_override")
    pct = rule.get("percent") or 0.0
    components = []
    pct_fee = amount * pct / 100.0
    components.append({"label": f"{pct:g}% of amount", "amount": pct_fee})
    fixed = convert(rule.get("fixed"), rule.get("fixed_currency"), txn_currency, fx, flags) or 0.0
    waiver = convert(rule.get("fixed_waived_below"), rule.get("waiver_currency"), txn_currency, fx, flags)
    if fixed and waiver is not None and amount < waiver:
        flags.add("fixed_fee_waived")
        components.append({"label": "Fixed fee waived (below threshold)", "amount": 0.0})
        fixed = 0.0
    elif fixed:
        components.append({"label": "Fixed fee", "amount": fixed})
    subtotal = pct_fee + fixed
    minimum = convert(rule.get("minimum"), rule.get("min_currency"), txn_currency, fx, flags)
    if minimum is not None and subtotal < minimum:
        flags.add("minimum_applied")
        components.append({"label": "Raised to minimum", "amount": minimum - subtotal})
        subtotal = minimum
    cap = convert(rule.get("cap"), rule.get("cap_currency"), txn_currency, fx, flags)
    if cap is not None and subtotal > cap:
        flags.add("cap_applied")
        components.append({"label": "Capped", "amount": cap - subtotal})
        subtotal = cap
    if cap is None and rule.get("cap_status") == "not_disclosed":
        flags.add("cap_not_disclosed")
    for s in rule.get("surcharges") or []:
        cond = s.get("condition")
        if cond == "non_us_issued" and issuer_region != "non_us":
            continue
        if cond == "three_ds" and not include_3ds:
            continue
        extra = amount * (s.get("percent") or 0) / 100.0 + (convert(s.get("fixed"), s.get("fixed_currency"), txn_currency, fx, flags) or 0.0)
        components.append({"label": s.get("label", "Surcharge"), "amount": extra})
        subtotal += extra
        flags.add("surcharge_applied")
    vat_info = rule.get("vat") or {"treatment": "not_disclosed", "rate": None}
    treatment = vat_info.get("treatment") or "not_disclosed"
    vat_rate = vat_info.get("rate") or DEFAULT_VAT_RATE
    vat = 0.0
    if vat_mode != "exclude":
        if treatment == "exclusive" or (treatment == "not_disclosed" and vat_mode == "add_where_exclusive_or_unknown"):
            vat = subtotal * vat_rate / 100.0
            if treatment == "not_disclosed":
                flags.add("vat_assumed")
        elif treatment == "not_disclosed":
            flags.add("vat_status_unknown")
    if treatment == "not_disclosed":
        flags.add("vat_treatment_not_disclosed")
    total = subtotal + vat
    return {
        "fee_pre_vat": r2(subtotal), "vat": r2(vat), "fee": r2(total),
        "effective_pct": round(total / amount * 100.0, 4) if amount else 0.0,
        "net": r2(amount - total), "components": [{"label": c["label"], "amount": r2(c["amount"])} for c in components],
        "flags": sorted(flags),
    }


def cap_threshold(rule: dict) -> Optional[float]:
    """Smallest transaction amount at which the stated cap binds (same currency as cap)."""
    pct, cap = rule.get("percent"), rule.get("cap")
    if not pct or cap is None:
        return None
    if rule.get("fixed") and rule.get("fixed_currency") not in (None, rule.get("cap_currency")):
        return None
    return round((cap - (rule.get("fixed") or 0)) / (pct / 100.0), 2)
