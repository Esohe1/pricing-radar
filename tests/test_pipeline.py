"""Change detection, false-positive prevention, persistence, discrepancies and alerts."""
import json

import pytest

from radar import config, paths
from radar.pipeline import fixture_fetcher, run_daily, run_weekly
from radar.simulate import simulated_change
from radar.store import State

T = ["2026-02-02T07:15:00Z", "2026-02-03T07:15:00Z", "2026-02-04T07:15:00Z", "2026-02-05T07:15:00Z"]


def edit(fixtures_dir, name, a, b):
    p = fixtures_dir / name
    s = p.read_text()
    assert a in s, a
    p.write_text(s.replace(a, b))


def run(data_dir, fixtures_dir, t, failures=None, **kw):
    return run_daily(data_dir=data_dir, fetcher=fixture_fetcher(fixtures_dir, failures), mode="fixture", send_alerts=False, now=t, **kw)


def test_first_run_establishes_baselines_not_changes(data_dir, fixtures_dir):
    r = run(data_dir, fixtures_dir, T[0])
    assert r["summary"]["baselines_established"] > 100
    assert r["summary"]["changed"] == 0 and r["summary"]["new_events"] == []
    st = State(data_dir)
    assert st.events == [] and len(st.history) == len(st.latest)


def test_rerun_without_changes_creates_no_events(data_dir, fixtures_dir):
    run(data_dir, fixtures_dir, T[0])
    r = run(data_dir, fixtures_dir, T[1])
    assert r["summary"]["changed"] == 0 and r["summary"]["unchanged"] > 100
    st = State(data_dir)
    assert len(st.history) == len(st.latest)  # re-confirmations are counted, not duplicated
    assert all(o["confirmations"] == 2 for o in st.latest.values())


def test_genuine_change_detected_with_severity_and_impact(data_dir, fixtures_dir):
    run(data_dir, fixtures_dir, T[0])
    edit(fixtures_dir, "psk-support-pricing.html", "1.5% + NGN 100 (all local channels", "1.6% + NGN 100 (all local channels")
    r = run(data_dir, fixtures_dir, T[1])
    evs = r["summary"]["new_events"]
    assert len(evs) == 1
    e = evs[0]
    assert e["provider_id"] == "paystack" and e["metric"] == "local_fee"
    ch = {c["field"]: c for c in e["changes"]}
    assert ch["percent"]["previous"] == 1.5 and ch["percent"]["new"] == 1.6
    assert ch["percent"]["absolute_change"] == 0.1 and ch["percent"]["relative_change_pct"] == 6.67
    assert e["severity"] in ("medium", "high") and e["material"]
    assert e["impact_estimate"]["rows"]
    st = State(data_dir)
    assert len(st.history) == len(st.latest) + 1
    keys = [h["observed_at"] for h in st.history]
    assert keys == sorted(keys)


def test_formatting_only_change_is_not_a_price_change(data_dir, fixtures_dir):
    run(data_dir, fixtures_dir, T[0])
    edit(fixtures_dir, "psk-support-pricing.html", "Nigeria (NGN)</p>", "Nigeria (NGN)</p><p>   </p>")
    edit(fixtures_dir, "flw-pricing.html", "Simple, transparent and fair pricing", "Simple and fair pricing")
    r = run(data_dir, fixtures_dir, T[1])
    assert r["summary"]["new_events"] == [] and r["summary"]["changed"] == 0


def test_missing_field_is_extraction_gap_and_preserves_last_value(data_dir, fixtures_dir):
    run(data_dir, fixtures_dir, T[0])
    st0 = State(data_dir)
    key = next(k for k, o in st0.latest.items() if o["provider_id"] == "paystack" and o["metric"] == "local_fee" and o["country"] == "NG")
    edit(fixtures_dir, "psk-support-pricing.html", "All local transaction fees are capped at NGN 2,000, while", "Local transaction fees apply, while")
    r = run(data_dir, fixtures_dir, T[1])
    assert r["summary"]["extraction_gaps"] == 1 and r["summary"]["new_events"] == []
    st = State(data_dir)
    assert st.latest[key]["value"]["cap"] == 2000
    assert any(f["kind"] == "field_missing" for f in st.failures)


def test_failed_request_preserves_last_successful_observation(data_dir, fixtures_dir):
    run(data_dir, fixtures_dir, T[0])
    before = {k: v["fingerprint"] for k, v in State(data_dir).latest.items()}
    r = run(data_dir, fixtures_dir, T[1], failures={"https://flutterwave.com/ng/pricing/": "timeout"})
    assert r["summary"]["new_events"] == []
    st = State(data_dir)
    flw = [o for o in st.latest.values() if o["source_id"] == "flw-pricing"]
    assert flw and all(o["last_confirmed_at"] == T[0] for o in flw)  # age is visible, value kept
    assert {k: v["fingerprint"] for k, v in st.latest.items()} == before
    assert st.sources["flw-pricing"]["consecutive_failures"] == 1 and st.sources["flw-pricing"]["last_success_at"] == T[0]


def test_event_ids_are_stable_and_deduplicated(data_dir, fixtures_dir):
    run(data_dir, fixtures_dir, T[0])
    edit(fixtures_dir, "psk-support-pricing.html", "1.5% + NGN 100 (all local channels", "1.6% + NGN 100 (all local channels")
    a = run(data_dir, fixtures_dir, T[1])["summary"]["new_events"]
    b = run(data_dir, fixtures_dir, T[2])["summary"]["new_events"]
    assert len(a) == 1 and b == []
    assert len(State(data_dir).events) == 1
    sim1, sim2 = simulated_change()["events"], simulated_change()["events"]
    assert [e["id"] for e in sim1] == [e["id"] for e in sim2]


def test_discrepancies_baseline_and_cross_source(data_dir, fixtures_dir, compare_isw):
    run(data_dir, fixtures_dir, T[0])
    d = State(data_dir).discrepancies
    isw = [x for x in d if x["provider_id"] == "interswitch"]
    assert isw and all(x["kind"] == "baseline_vs_public" and x["preferred_source"] == "isw-approved-baseline" for x in isw)
    assert any("3.5%" in x["description"] and "4.5%" in x["description"] for x in isw)
    bachs = [x for x in d if x["provider_id"] == "bachs"]
    assert any(x["metric"] == "international_card_fee" for x in bachs)
    assert any(x["metric"] == "mobile_money_fee" for x in bachs)
    # baseline never replaced: schedule still uses 3.8% / 3.5%
    sched = json.loads((data_dir / "derived" / "schedules.json").read_text())["interswitch"]
    intl = {tuple(r["networks"]): r["percent"] for r in sched["rules"] if r["method"] == "intl_card"}
    assert intl[("visa",)] == 3.8 and intl[("mastercard",)] == 3.8 and intl[("amex",)] == 3.5
    assert all(r["verification_status"] == "provider_supplied_authorised" for r in sched["rules"])
    # re-running does not duplicate discrepancies
    run(data_dir, fixtures_dir, T[1])
    assert len(State(data_dir).discrepancies) == len(d)


def test_unverified_provider_excluded_from_pricing(data_dir, fixtures_dir):
    wall = (fixtures_dir / "blocked-cloudflare.html").read_text()
    for name in ("mnf-pricing.html", "mnf-developers.html"):
        (fixtures_dir / name).write_text(wall)
    run(data_dir, fixtures_dir, T[0])
    sched = json.loads((data_dir / "derived" / "schedules.json").read_text())
    assert sched["monnify"]["status"] == "unverified" and sched["monnify"]["rules"] == []


def test_monnify_schedule_and_simulated_fees(data_dir, fixtures_dir):
    from radar.fees import compute_fee
    run(data_dir, fixtures_dir, T[0])
    m = json.loads((data_dir / "derived" / "schedules.json").read_text())["monnify"]
    assert m["status"] == "public_observation"
    rules = {r["method"]: r for r in m["rules"]}
    assert set(rules) == {"local_card", "bank_transfer", "ussd", "intl_card"}
    assert rules["intl_card"]["percent"] == 4 and set(rules["intl_card"]["networks"]) == {"visa", "mastercard"}
    assert "500 FLAT" in rules["bank_transfer"]["notes"]
    assert m["vat"]["treatment"] == "exclusive"
    assert compute_fee(rules["local_card"], 50000)["fee"] == 750
    assert compute_fee(rules["bank_transfer"], 500000)["fee"] == 2000  # cap, not the unpublished-condition flat option


def test_amex_baseline_discrepancy_consolidated(data_dir, fixtures_dir, compare_isw):
    run(data_dir, fixtures_dir, T[0])
    amex = [d for d in State(data_dir).discrepancies if d["provider_id"] == "interswitch" and "AMEX" in d["title"] and d["active"]]
    assert len(amex) == 1
    d = amex[0]
    assert {s["source_id"] for s in d["sources"]} == {"isw-approved-baseline", "isw-blog-redefining", "isw-blog-zero-setup"}
    assert len(d["merged_ids"]) == 2 and d["id"] == d["merged_ids"][0]
    assert "3.5%" in d["description"] and "2 official public sources" in d["description"]
    sched = json.loads((data_dir / "derived" / "schedules.json").read_text())
    bachs_intl = [r for r in sched["bachs"]["rules"] if r["method"] == "intl_card"][0]
    assert bachs_intl["source_id"] == "bch-docs-fees" and {s["condition"] for s in bachs_intl["surcharges"]} == {"non_us_issued", "three_ds"}


@pytest.fixture
def compare_isw(monkeypatch):
    """Turn baseline-vs-public comparison back on for Interswitch to exercise the generic logic."""
    real = config.providers

    def provs():
        return [dict(p, compare_public_to_baseline=True) if p["id"] == "interswitch" else p for p in real()]
    monkeypatch.setattr(config, "providers", provs)


def test_interswitch_not_compared_or_alerted_by_default(data_dir, fixtures_dir):
    gh = FakeGH()
    run_daily(data_dir=data_dir, fetcher=fixture_fetcher(fixtures_dir), mode="fixture", send_alerts=True, now=T[0], gh=gh)
    st = State(data_dir)
    assert not [d for d in st.discrepancies if d["provider_id"] == "interswitch"]
    assert [d for d in st.discrepancies if d["provider_id"] == "bachs"]
    assert not [i for i in gh.issues if "Interswitch" in i["title"]]
    # baseline still the only Interswitch pricing
    sched = json.loads((data_dir / "derived" / "schedules.json").read_text())["interswitch"]
    intl = {tuple(r["networks"]): r["percent"] for r in sched["rules"] if r["method"] == "intl_card"}
    assert intl == {("amex",): 3.5, ("mastercard",): 3.8, ("visa",): 3.8}


def test_previously_opened_interswitch_issues_are_closed(data_dir, fixtures_dir, monkeypatch):
    gh = FakeGH()
    real = config.providers
    monkeypatch.setattr(config, "providers", lambda: [dict(p, compare_public_to_baseline=True) if p["id"] == "interswitch" else p for p in real()])
    run_daily(data_dir=data_dir, fetcher=fixture_fetcher(fixtures_dir), mode="fixture", send_alerts=True, now=T[0], gh=gh)
    isw = [i for i in gh.issues if "Interswitch" in i["title"]]
    assert isw
    monkeypatch.setattr(config, "providers", real)
    run_daily(data_dir=data_dir, fetcher=fixture_fetcher(fixtures_dir), mode="fixture", send_alerts=True, now=T[1], gh=gh)
    assert all(i["state"] == "closed" and i["comments"] for i in isw)
    assert not [d for d in State(data_dir).discrepancies if d["provider_id"] == "interswitch"]
    assert all(v.get("title") == "(withdrawn)" for k, v in State(data_dir).alerts.items() if v.get("issue") in {i["n"] for i in isw})
    n = len(gh.issues)
    run_daily(data_dir=data_dir, fetcher=fixture_fetcher(fixtures_dir), mode="fixture", send_alerts=True, now=T[2], gh=gh)
    assert len(gh.issues) == n and all(len(i["comments"]) == 1 for i in isw)


class FakeGH:
    def __init__(self):
        self.issues = []

    def find_marker(self, marker, label):
        return next((i["n"] for i in self.issues if marker in i["body"]), None)

    def create_issue(self, title, body, labels):
        self.issues.append({"n": len(self.issues) + 1, "title": title, "body": body, "labels": labels, "state": "open", "comments": []})
        return len(self.issues)

    def update_issue(self, number, **fields):
        self.issues[number - 1].update(fields)

    def comment(self, number, body):
        self.issues[number - 1]["comments"].append(body)


def test_existing_duplicate_amex_issues_are_reconciled(data_dir, fixtures_dir, compare_isw):
    """Issues opened per source before consolidation: the survivor is rewritten, the duplicate closed."""
    gh = FakeGH()
    run_daily(data_dir=data_dir, fetcher=fixture_fetcher(fixtures_dir), mode="fixture", send_alerts=True, now=T[0], gh=gh)
    st = State(data_dir)
    amex = next(d for d in st.discrepancies if "AMEX" in d["title"] and d["active"])
    keep, dup = amex["merged_ids"]
    # Simulate the pre-consolidation world: a second per-source discrepancy with its own issue.
    st.discrepancies.append(dict(amex, id=dup, merged_ids=[dup], sources=amex["sources"][:1] + amex["sources"][2:], active=True))
    st.alerts[keep].pop("sources_sig", None)
    n = gh.create_issue("dup", f"old <!-- pricing-radar:{dup} -->", ["source-discrepancy"])
    st.alerts[dup] = {"issue": n, "recorded_at": T[0], "title": "dup"}
    gh.issues[st.alerts[keep]["issue"] - 1]["body"] = "old single-source body"
    st.save()
    run_daily(data_dir=data_dir, fetcher=fixture_fetcher(fixtures_dir), mode="fixture", send_alerts=True, now=T[1], gh=gh)
    st = State(data_dir)
    survivor = gh.issues[st.alerts[keep]["issue"] - 1]
    assert "isw-blog-redefining" in survivor["body"] and "isw-blog-zero-setup" in survivor["body"] and f"pricing-radar:{keep}" in survivor["body"]
    assert gh.issues[n - 1]["state"] == "closed" and f"#{st.alerts[keep]['issue']}" in gh.issues[n - 1]["comments"][0]
    assert next(d for d in st.discrepancies if d["id"] == dup)["superseded_by"] == keep
    count = len(gh.issues)
    run_daily(data_dir=data_dir, fetcher=fixture_fetcher(fixtures_dir), mode="fixture", send_alerts=True, now=T[2], gh=gh)
    assert len(gh.issues) == count and len(gh.issues[n - 1]["comments"]) == 1


def test_alerts_separate_types_and_deduplicate(data_dir, fixtures_dir):
    gh = FakeGH()
    run_daily(data_dir=data_dir, fetcher=fixture_fetcher(fixtures_dir), mode="fixture", send_alerts=True, now=T[0], gh=gh)
    disc = [i for i in gh.issues if "source-discrepancy" in i["labels"]]
    assert disc and not [i for i in gh.issues if "pricing-change" in i["labels"]]
    edit(fixtures_dir, "psk-support-pricing.html", "1.5% + NGN 100 (all local channels", "1.6% + NGN 100 (all local channels")
    run_daily(data_dir=data_dir, fetcher=fixture_fetcher(fixtures_dir), mode="fixture", send_alerts=True, now=T[1], gh=gh)
    chg = [i for i in gh.issues if "pricing-change" in i["labels"]]
    assert len(chg) == 1
    body = chg[0]["body"]
    for needle in ("Provider", "Affected payment method", "Previous value", "New value", "absolute", "Source evidence", "Observation date",
                   "Severity", "Potential merchant impact", "Potential commercial implications", "Recommended next actions"):
        assert needle in body
    n = len(gh.issues)
    run_daily(data_dir=data_dir, fetcher=fixture_fetcher(fixtures_dir), mode="fixture", send_alerts=True, now=T[2], gh=gh)
    assert len(gh.issues) == n  # no duplicates
    # ledger lost → marker check still prevents duplicates
    st = State(data_dir); st.alerts = {}; st.save()
    run_daily(data_dir=data_dir, fetcher=fixture_fetcher(fixtures_dir), mode="fixture", send_alerts=True, now=T[3], gh=gh)
    assert len(gh.issues) == n


def test_preexisting_discrepancies_alert_once_when_alerting_enabled(data_dir, fixtures_dir):
    run(data_dir, fixtures_dir, T[0])  # alerts disabled: discrepancies recorded, nothing sent
    gh = FakeGH()
    run_daily(data_dir=data_dir, fetcher=fixture_fetcher(fixtures_dir), mode="fixture", send_alerts=True, now=T[1], gh=gh)
    disc = [i for i in gh.issues if "source-discrepancy" in i["labels"]]
    assert len(disc) == len([d for d in State(data_dir).discrepancies if d["active"]]) > 0
    run_daily(data_dir=data_dir, fetcher=fixture_fetcher(fixtures_dir), mode="fixture", send_alerts=True, now=T[2], gh=gh)
    assert len([i for i in gh.issues if "source-discrepancy" in i["labels"]]) == len(disc)


def test_system_failure_alert_only_for_unexpected_failures(data_dir, fixtures_dir):
    gh = FakeGH()
    run_daily(data_dir=data_dir, fetcher=fixture_fetcher(fixtures_dir), mode="fixture", send_alerts=True, now=T[0], gh=gh)
    assert not [i for i in gh.issues if "system-failure" in i["labels"]]  # bot walls are expected
    run_daily(data_dir=data_dir, fetcher=fixture_fetcher(fixtures_dir, {"https://flutterwave.com/ng/pricing/": "network"}),
              mode="fixture", send_alerts=True, now=T[1], gh=gh)
    sys = [i for i in gh.issues if "system-failure" in i["labels"]]
    assert len(sys) == 1 and "flw-pricing" in sys[0]["body"]


def test_simulated_change_never_touches_live_history():
    before = (paths.DATA / "state" / "events.json").read_text() if (paths.DATA / "state" / "events.json").exists() else None
    sim = simulated_change()
    assert sim["events"] and all(e["test"] for e in sim["events"])
    after = (paths.DATA / "state" / "events.json").read_text() if (paths.DATA / "state" / "events.json").exists() else None
    assert before == after


def test_weekly_brief(data_dir, fixtures_dir):
    run(data_dir, fixtures_dir, T[0])
    gh = FakeGH()
    r = run_weekly(data_dir=data_dir, now="2026-02-09T07:35:00Z", gh=gh)
    assert r["brief"]["id"] == "2026-W07" and (data_dir / "reports" / "weekly" / "2026-W07.md").exists()
    assert len(gh.issues) == 1 and "weekly-brief" in gh.issues[0]["labels"]
    run_weekly(data_dir=data_dir, now="2026-02-09T08:00:00Z", gh=gh)
    assert len(gh.issues) == 1
    assert (data_dir / "reports" / "daily" / "2026-02-02.json").exists()
