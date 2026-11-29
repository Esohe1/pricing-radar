"""Provider extraction against saved, trimmed fixtures of official pages."""
import pytest

from radar import config
from radar.collectors import get_collector
from radar.pipeline import fixture_fetcher

from .conftest import FIX


def collect(pid, fetcher=None):
    p = config.provider_map()[pid]
    return get_collector(p).collect(fetcher or fixture_fetcher(FIX), observed_at="2026-01-01T07:15:00Z", scan_id="t")


def find(obs, **kw):
    out = [o for o in obs if all(o.get(k) == v for k, v in kw.items())]
    assert out, f"no observation matching {kw}"
    return out


def test_paystack_nigeria_row():
    r = collect("paystack")
    o = find(r["observations"], metric="local_fee", country="NG", source_id="psk-support-pricing")[0]["value"]
    assert (o["percent"], o["fixed"], o["cap"], o["fixed_waived_below"]) == (1.5, 100, 2000, 2500)
    intl = find(r["observations"], metric="international_fee", network="visa_mastercard_verve")[0]["value"]
    assert (intl["percent"], intl["fixed"]) == (3.9, 100)
    assert find(r["observations"], metric="international_fee", network="amex")[0]["value"]["percent"] == 4.5
    assert find(r["observations"], metric="usd_card_fee", network="visa_mastercard_verve")[0]["currency"] == "USD"
    va = find(r["observations"], metric="virtual_account_fee")[0]["value"]
    assert (va["percent"], va["cap"]) == (1.0, 300)


def test_country_and_currency_separation():
    r = collect("paystack")
    ng = [o for o in r["observations"] if o["country"] == "NG" and o["category"] == "collection_fee"]
    other = [o for o in r["observations"] if o["country"] != "NG"]
    assert {o["country"] for o in other} >= {"KE", "GH", "ZA", "EG", "CI"}
    assert all(o["currency"] != "NGN" for o in other)
    assert all(o["currency"] in ("NGN", "USD") for o in ng)
    # Kenya's 2.9% must never appear as a Nigerian rate.
    assert all(o["value"]["percent"] != 2.9 for o in ng)


def test_seerbit_only_nigeria_block():
    r = collect("seerbit")
    local = find(r["observations"], metric="local_fee", method="local_card")
    assert len(local) == 1 and local[0]["value"]["percent"] == 1.5 and local[0]["value"]["cap"] == 2000
    assert find(r["observations"], metric="international_fee")[0]["value"]["percent"] == 4.8
    # South Africa's 1.10% block (which the page labels with an NGN cap) must not leak in.
    assert all(o["value"].get("percent") != 1.1 for o in r["observations"])
    bt = find(r["observations"], metric="local_fee", method="bank_transfer")[0]["value"]
    assert bt["cap"] is None and bt["cap_status"] == "not_disclosed"


def test_flutterwave_cap_not_disclosed_and_vat():
    r = collect("flutterwave")
    local = find(r["observations"], metric="local_fee")[0]["value"]
    assert local["percent"] == 2.0 and local["cap"] is None and local["cap_status"] == "not_disclosed"
    assert find(r["observations"], metric="vat")[0]["value"]["rate"] == 7.5
    tiers = find(r["observations"], metric="transfer_fee")[0]["value"]["tiers"]
    assert [t["fee"] for t in tiers] == [10, 25, 50]
    assert find(r["observations"], category="payout_fee")  # payout fees kept separate from collection


def test_bachs_region_specific_card_charges_and_conflict():
    r = collect("bachs")
    base = find(r["observations"], metric="global_card_fee", source_id="bch-docs-fees")[0]
    assert base["card_region"] == "us_issued" and base["value"]["percent"] == 5.0 and base["value"]["fixed"] == 0.4
    assert base["value"]["fixed_currency"] == "USD"
    sur = find(r["observations"], metric="non_us_card_surcharge")[0]["value"]
    assert sur["percent"] == 1.5
    assert find(r["observations"], metric="three_ds_fee", source_id="bch-docs-fees")[0]["value"]["fixed"] == 0.03
    head = find(r["observations"], metric="global_card_fee", source_id="bch-pricing")[0]["value"]
    assert head["percent"] == 5.0 and head["fixed"] == 0.4
    assert len(r["discrepancies"]) == 1 and r["discrepancies"][0]["preferred_source"] == "bch-docs-fees"
    # balance availability is recorded separately from bank settlement
    avail = find(r["observations"], metric="balance_availability", currency="NGN")
    assert all(o["value"]["basis"] == "balance_availability" for o in avail)
    assert not [o for o in r["observations"] if o["metric"] == "bank_settlement"]
    w = find(r["observations"], metric="withdrawal_fee", currency="USD")[0]["value"]
    assert (w["percent"], w["minimum"], w["cap"]) == (1.0, 1.0, 15.0)


def test_interswitch_public_observations_are_not_baseline():
    r = collect("interswitch")
    pub = find(r["observations"], metric="international_fee", network="amex")
    assert {o["value"]["percent"] for o in pub} == {4.5}
    assert all(o["verification_status"] == "automated_extraction" for o in r["observations"])
    assert find(r["observations"], metric="claim:reliability")[0]["notes"].startswith("Provider-published claim")


def test_blocked_source_is_recorded_not_bypassed(tmp_path):
    wall = (FIX / "blocked-cloudflare.html").read_text()
    for name in ("mnf-pricing.html", "mnf-developers.html"):
        (tmp_path / name).write_text(wall)
    r = collect("monnify", fixture_fetcher(tmp_path))
    assert r["observations"] == []
    assert {f["kind"] for f in r["failures"]} == {"blocked_by_bot_protection"}


def test_monnify_pricing_table():
    r = collect("monnify")
    assert r["failures"] == []
    obs = r["observations"]
    for meth in ("local_card", "ussd", "bank_transfer"):
        v = find(obs, metric="local_fee", method=meth)[0]["value"]
        assert (v["percent"], v["cap"], v["cap_currency"]) == (1.5, 2000, "NGN")
    bt = find(obs, metric="local_fee", method="bank_transfer")[0]
    assert "500 FLAT" in bt["notes"] and "does not publish which merchants" in bt["notes"]
    flat = find(obs, metric="flat_fee_option", method="bank_transfer")[0]["value"]
    assert (flat["fixed"], flat["fixed_currency"], flat["percent"]) == (500, "NGN", None)
    intl = find(obs, metric="international_fee")[0]
    assert intl["value"]["percent"] == 4 and intl["value"]["cap"] is None and intl["value"]["cap_status"] == "none_stated"
    assert intl["network"] == "cards_generic" and "AMEX not listed" in intl["notes"]
    assert find(obs, metric="local_fee", method="cash_deposit")[0]["value"]["percent"] == 4
    tiers = find(obs, metric="transfer_fee")[0]["value"]["tiers"]
    assert [(t["min"], t["max"], t["fee"]) for t in tiers] == [(0, 9999, 10), (10000, 49999, 20), (50000, None, 40)]
    assert find(obs, metric="vat")[0]["value"]["treatment"] == "exclusive"
    assert find(obs, metric="bank_settlement")[0]["value"]["days"] == 0
    assert find(obs, metric="method:direct_debit")


def test_missing_source_is_a_failure_not_zero():
    r = collect("paystack", fixture_fetcher(FIX, failures={"https://support.paystack.com/en/articles/2130306": "network"}))
    assert not [o for o in r["observations"] if o["metric"] == "local_fee"]
    assert any(f["source_id"] == "psk-support-pricing" and f["kind"] == "network" for f in r["failures"])


def test_layout_change_is_extraction_failure(tmp_path):
    (tmp_path / "flw-pricing.html").write_text("<html><body><p>Collections for Nigeria</p><p>Something new</p></body></html>")
    r = collect("flutterwave", fixture_fetcher(tmp_path))
    assert any(f["kind"] == "extraction_failed" for f in r["failures"])
    assert not r["observations"] or all(o["metric"] != "local_fee" for o in r["observations"])


@pytest.mark.parametrize("pid", ["interswitch", "paystack", "flutterwave", "seerbit", "bachs"])
def test_every_observation_has_provenance(pid):
    for o in collect(pid)["observations"]:
        assert o["source_url"].startswith("https://") and o["evidence"] and o["observed_at"] and o["verification_status"]
        assert o["source_type"]
