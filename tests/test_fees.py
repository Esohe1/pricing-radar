import json
from pathlib import Path

import pytest

from radar.fees import FxRequired, cap_threshold, compute_fee
from radar.pricing_model import select_rule, summarise

VEC = json.loads((Path(__file__).parent / "fixtures" / "fee_vectors.json").read_text())


@pytest.mark.parametrize("v", VEC["vectors"], ids=[v["name"] for v in VEC["vectors"]])
def test_fee_vectors(v):
    rule = VEC["rules"][v["rule"]]
    kw = dict(txn_currency=v.get("txn_currency", "NGN"), fx=v.get("fx"), vat_mode=v.get("vat_mode", "exclude"),
              include_3ds=v.get("include_3ds", False), issuer_region=v.get("issuer_region", "non_us"), override=v.get("override"))
    if v.get("expect_fx_error"):
        with pytest.raises(FxRequired):
            compute_fee(rule, v["amount"], **kw)
        return
    r = compute_fee(rule, v["amount"], **kw)
    assert r["fee"] == pytest.approx(v["fee"], abs=0.005)
    if "vat" in v:
        assert r["vat"] == pytest.approx(v["vat"], abs=0.005)
    for f in v.get("flags_include", []):
        assert f in r["flags"]
    for f in v.get("flags_exclude", []):
        assert f not in r["flags"]


def test_paystack_waiver_boundary_exact():
    rule = VEC["rules"]["paystack_local"]
    below, at = compute_fee(rule, 2499.99), compute_fee(rule, 2500)
    assert "fixed_fee_waived" in below["flags"] and "fixed_fee_waived" not in at["flags"]
    assert at["fee"] - below["fee"] == pytest.approx(100.0, abs=0.01)


def test_cap_is_per_transaction_not_monthly():
    rule = VEC["rules"]["interswitch_local"]
    # 1,000 transactions of NGN 10,000: each 150 — the NGN 2,000 cap must not apply to the monthly total.
    per = compute_fee(rule, 10_000)["fee"]
    assert per == 150 and per * 1000 == 150_000


def test_cap_threshold():
    assert cap_threshold(VEC["rules"]["interswitch_local"]) == pytest.approx(133333.33, abs=0.01)
    assert cap_threshold(VEC["rules"]["paystack_local"]) == pytest.approx(126666.67, abs=0.01)
    assert cap_threshold(VEC["rules"]["flutterwave_local"]) is None


def test_select_rule_prefers_transaction_currency():
    sched = {"rules": [
        {"method": "intl_card", "networks": ["visa"], "txn_currency": "NGN", "id": "ngn"},
        {"method": "intl_card", "networks": ["visa"], "txn_currency": "USD", "id": "usd"},
        {"method": "intl_card", "networks": ["amex"], "txn_currency": "any", "id": "amex"},
    ]}
    assert select_rule(sched, "intl_card", "visa", "USD")["id"] == "usd"
    assert select_rule(sched, "intl_card", "visa", "NGN")["id"] == "ngn"
    assert select_rule(sched, "intl_card", "amex", "USD")["id"] == "amex"
    assert select_rule(sched, "intl_card", "verve", "NGN") is None
    assert select_rule(sched, "local_card") is None


def test_summary_text():
    assert summarise(VEC["rules"]["paystack_local"]) == "1.5% + NGN 100 (fixed fee waived under NGN 2,500), capped at NGN 2,000"
    assert summarise(VEC["rules"]["flutterwave_local"]) == "2%, cap not disclosed"
