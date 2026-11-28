"""Rules-based commercial intelligence (no LLM, no paid API).

Every insight separates three kinds of statement:
  facts       — verbatim-backed observations from official sources or the approved baseline
  estimates   — arithmetic on those facts (fee engine), with assumptions stated
  hypotheses  — strategic possibilities worth testing, explicitly not conclusions
It never asserts merchant behaviour, market share, migration, revenue outcomes or
competitor intent, and never recommends coordinating prices with competitors.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from .fees import FxRequired, cap_threshold, compute_fee
from .pricing_model import select_rule

LOCAL_AMOUNTS = (2_500, 10_000, 50_000, 250_000, 1_000_000)


def ngn(x: Optional[float]) -> str:
    if x is None:
        return "—"
    return f"NGN {x:,.0f}" if abs(x) >= 100 else f"NGN {x:,.2f}"


def fee_at(s: dict, method: str, amount: float, network: Optional[str] = None, ccy: str = "NGN", fx=None, **kw):
    r = select_rule(s, method, network, ccy)
    if not r:
        return None, None
    try:
        return compute_fee(r, amount, ccy, fx=fx, **kw), r
    except FxRequired:
        return None, r


def _ev(rule: dict) -> dict:
    return {"label": rule["label"], "url": rule["source_url"], "text": rule["evidence"], "verification_status": rule["verification_status"]}


def _insight(**kw) -> dict:
    base = {"kind": "baseline", "priority": 2, "facts": [], "estimates": [], "hypotheses": [], "segments": [], "acquisition": "",
            "retention": "", "positioning": "", "questions": [], "actions": [], "evidence": [], "confidence": "medium", "providers": []}
    base.update(kw)
    return base


def baseline_insights(schedules: Dict[str, dict], discrepancies: List[dict], failures: List[dict], fx: dict) -> List[dict]:
    out: List[dict] = []
    priced = {k: s for k, s in schedules.items() if s["rules"]}
    unpriced = [s["name"] for s in schedules.values() if not s["rules"]]

    # 1. Local card pricing structure and fee at reference ticket sizes.
    facts, ests, evid = [], [], []
    for s in priced.values():
        r = select_rule(s, "local_card")
        if not r:
            continue
        facts.append(f"{s['name']}: {r['text']} ({r['verification_status'].replace('_', ' ')})")
        evid.append(_ev(r))
        row = []
        for a in LOCAL_AMOUNTS:
            f = compute_fee(r, a)
            row.append(f"{ngn(a)} → {ngn(f['fee_pre_vat'])} ({f['effective_pct']:.2f}%)" + ("*" if "cap_not_disclosed" in f["flags"] else ""))
        ests.append(f"{s['short_name']}: " + "; ".join(row))
    out.append(_insight(
        id="ins_local_card_structure", priority=1, title="Local card pricing: same headline rate, different shapes",
        what="Most monitored gateways publish a 1.5%–2.0% local rate, but fixed fees, waivers and caps make the effective cost diverge sharply by ticket size.",
        facts=facts, estimates=ests + ["* cap not disclosed by the source — estimate is uncapped and may overstate fees on large tickets.",
                                       "Estimates exclude VAT unless VAT is selected in the simulator."],
        hypotheses=["Hypothesis: headline-rate messaging alone under-represents cost differences for merchants at either end of the ticket-size range."],
        why_it_matters="Merchants compare headline percentages; their real cost depends on their ticket-size mix.",
        segments=["Low-ticket SMEs", "Mid-ticket e-commerce", "High-ticket enterprises"],
        acquisition="Ticket-size-specific cost comparisons are a more defensible acquisition message than headline rates.",
        retention="Merchants whose average ticket grows past a provider's cap threshold see falling effective rates on capped pricing.",
        positioning="Any provider can publish worked examples by ticket size to make its structure legible.",
        questions=["Which merchant segments in your pipeline cluster below NGN 10,000 or above NGN 150,000 per transaction?"],
        actions=["Run the simulator with your own merchant ticket-size distribution.", "Validate estimates against actual invoices before external use."],
        evidence=evid, confidence="high", providers=list(priced)))

    # 2. Cap thresholds.
    facts, ests, evid = [], [], []
    for s in priced.values():
        r = select_rule(s, "local_card")
        if not r:
            continue
        t = cap_threshold(r)
        if t:
            ests.append(f"{s['short_name']}: cap of {ngn(r['cap'])} binds from about {ngn(t)} per transaction.")
            evid.append(_ev(r))
        elif r.get("cap_status") == "not_disclosed":
            facts.append(f"{s['short_name']}: no local card cap is stated in the accessible source.")
            evid.append(_ev(r))
    out.append(_insight(
        id="ins_cap_thresholds", priority=1, title="Where fee caps start to matter",
        what="Caps are applied per transaction. Above the threshold, every additional naira of ticket value is processed at no extra fee.",
        facts=facts, estimates=ests,
        hypotheses=["Hypothesis: for high-ticket merchants, a disclosed cap is a stronger proof point than a lower headline percentage."],
        why_it_matters="High-ticket merchants (travel, education, B2B, electronics) can see effective rates well below 1% under capped pricing.",
        segments=["Large enterprises", "Travel and education", "B2B collections"],
        acquisition="Cap disclosure can be decisive in high-ticket sales conversations.",
        retention="Uncapped or undisclosed caps create uncertainty for growing merchants.",
        positioning="Providers with stated caps can make the threshold explicit; providers without stated caps can clarify their terms.",
        questions=["Is the absence of a stated cap an uncapped rate or an omission from the page? Confirm with the provider's terms."],
        actions=["Confirm undisclosed caps through official terms before using comparisons externally."],
        evidence=evid, confidence="high", providers=list(priced)))

    # 3. Fixed fee and waiver effects on small tickets.
    for s in priced.values():
        r = select_rule(s, "local_card")
        if not r or not r.get("fixed"):
            continue
        w = r.get("fixed_waived_below")
        lo = compute_fee(r, (w or 1000) - 1)
        hi = compute_fee(r, w or 1000)
        out.append(_insight(
            id=f"ins_fixed_fee_{s['provider_id']}", priority=2, title=f"{s['short_name']}: the fixed fee dominates small tickets",
            what=f"{s['name']} adds {ngn(r['fixed'])} per local transaction" + (f", waived below {ngn(w)}." if w else "."),
            facts=[f"{r['text']}" + (f"; fixed fee waived for transactions under {ngn(w)}" if w else "")],
            estimates=[f"At {ngn((w or 1000) - 1)}: fee {ngn(lo['fee_pre_vat'])} ({lo['effective_pct']:.2f}%).",
                       f"At {ngn(w or 1000)}: fee {ngn(hi['fee_pre_vat'])} ({hi['effective_pct']:.2f}%)."],
            hypotheses=["Hypothesis: merchants with many tickets just above the waiver threshold are the most sensitive to this structure."],
            why_it_matters="A fixed fee creates a step in effective cost at the waiver threshold.",
            segments=["Low-ticket SMEs", "Food delivery", "Bill payments"],
            acquisition="Low-ticket segments may respond to cost comparisons at their real ticket sizes.",
            retention="Merchants near the threshold may notice the step on statements.",
            positioning="Providers without fixed fees can show worked examples at NGN 2,500–10,000; providers with waivers can highlight them.",
            questions=["What share of a target merchant's transactions fall between NGN 2,500 and NGN 10,000?"],
            actions=["Model the merchant's real distribution in the simulator's distribution mode."],
            evidence=[_ev(r)], confidence="high", providers=[s["provider_id"]]))

    # 4. International card spread with explicit FX assumption.
    rate = fx.get("USD/NGN")
    usd = 100
    facts, ests, evid = [], [], []
    for s in priced.values():
        for net in ("visa", "amex"):
            r = select_rule(s, "intl_card", net, "USD")
            if not r:
                continue
            f_us = compute_fee(r, usd, "USD", fx=fx, issuer_region="us")
            f_non = compute_fee(r, usd, "USD", fx=fx, issuer_region="non_us")
            facts.append(f"{s['short_name']} ({net.upper()}): {r['text']}" + ("; plus surcharges: " + ", ".join(x["label"] for x in r["surcharges"]) if r["surcharges"] else ""))
            evid.append(_ev(r))
            if f_us["fee_pre_vat"] != f_non["fee_pre_vat"]:
                ests.append(f"{s['short_name']} ({net.upper()}) on USD {usd}: US-issued ${f_us['fee_pre_vat']:.2f}; non-US-issued ${f_non['fee_pre_vat']:.2f}.")
            else:
                ests.append(f"{s['short_name']} ({net.upper()}) on USD {usd}: ${f_non['fee_pre_vat']:.2f} ({f_non['effective_pct']:.2f}%)"
                            + (" — NGN fixed fee converted at the stated FX assumption" if "fx_converted" in f_non["flags"] else ""))
    out.append(_insight(
        id="ins_international_spread", priority=1, title="International card pricing spans a wide range",
        what="Published international card rates range from mid-3% to above 6% once issuer-region surcharges are included.",
        facts=facts, estimates=ests + [f"FX assumption for fixed fees: USD/NGN {rate:,.0f} (illustrative; editable in the simulator)." if rate else "No FX assumption set."],
        hypotheses=["Hypothesis: international-facing merchants (diaspora commerce, travel, SaaS) evaluate effective international cost and USD settlement together."],
        why_it_matters="International volume carries the highest fee rates, so small rate gaps produce large absolute differences.",
        segments=["International businesses", "Travel and hospitality", "Diaspora e-commerce", "SaaS"],
        acquisition="Issuer-region-specific pricing should be disclosed in like-for-like comparisons.",
        retention="USD settlement availability and rate certainty matter to merchants holding USD costs.",
        positioning="Providers can publish worked USD examples that include all surcharges.",
        questions=["What share of a target merchant's foreign cards are issued outside the US?", "Which providers settle in USD for which flows?"],
        actions=["Model international scenarios with explicit FX assumptions; never compare NGN and USD amounts without one."],
        evidence=evid, confidence="medium", providers=list(priced)))

    # 5. Settlement vs balance availability.
    out.append(_insight(
        id="ins_settlement_definitions", priority=2, title="“Instant settlement” and “T+1” are not the same measurement",
        what="Some providers describe availability inside a provider balance; others describe settlement into the merchant's bank account.",
        facts=["Balance availability (funds withdrawable inside a provider wallet) and bank settlement (funds credited to the merchant's bank) are recorded separately in this dataset."],
        hypotheses=["Hypothesis: merchants compare settlement claims at face value unless the definition is made explicit."],
        why_it_matters="Cash-flow comparisons are only valid like-for-like.",
        segments=["SMEs with tight working capital", "Marketplaces", "Logistics"],
        acquisition="Clear definitions reduce the risk of over-claiming in comparisons.",
        retention="Merchants who discover a gap between claim and bank receipt may lose trust.",
        positioning="Every provider can state both the balance-availability time and the bank-settlement time.",
        questions=["Does a withdrawal from the provider balance to a bank incur a fee or delay?"],
        actions=["See Gateway Profiles → Settlement for each provider's recorded definitions."],
        confidence="high", providers=list(schedules)))

    # 6. VAT transparency.
    vf = [f"{s['short_name']}: VAT {s['vat']['treatment'].replace('_', ' ')}" + (f" at {s['vat']['rate']}%" if s["vat"].get("rate") else "")
          for s in schedules.values()]
    out.append(_insight(
        id="ins_vat_transparency", priority=3, title="VAT treatment is disclosed unevenly",
        what="Where a source does not state VAT treatment, Pricing Radar shows conditional estimates instead of definitive rankings.",
        facts=vf, estimates=["At Nigeria's 7.5% VAT rate, a VAT-exclusive NGN 2,000 capped fee costs NGN 2,150 in total."],
        hypotheses=["Hypothesis: explicit VAT statements reduce friction in procurement-led enterprise deals."],
        why_it_matters="A 7.5% difference on fees can change rankings between closely priced providers.",
        segments=["Enterprises with procurement review", "Finance teams"],
        acquisition="Transparent tax treatment simplifies side-by-side evaluation.",
        retention="Unexpected VAT lines on invoices can trigger cost reviews.",
        positioning="Any provider can state VAT treatment next to each rate.",
        questions=["Is each provider's rate VAT-inclusive or exclusive?"],
        actions=["Use the simulator's VAT modes to see where rankings depend on tax assumptions."],
        confidence="high", providers=list(schedules)))

    # 7. Source discrepancies.
    for d in discrepancies:
        if not d.get("active", True):
            continue
        out.append(_insight(
            id="ins_" + d["id"], kind="discrepancy", priority=1, title=d["title"],
            what=d["description"], facts=[f"{x['source_id']}: {x['value']}" for x in d["sources"]],
            hypotheses=["Hypothesis: inconsistent public pricing statements can create avoidable friction in sales and onboarding conversations."],
            why_it_matters="Merchants and analysts may quote whichever figure they find first.",
            segments=["All merchant segments"], acquisition="Consistent public pricing supports credible comparisons.",
            retention="Inconsistent statements may prompt existing merchants to query their pricing.",
            positioning="Align official pages with the current rate card.",
            questions=["Which statement reflects the current standard rate card?"],
            actions=["Request review by the provider's pricing or content owner.", d["resolution_policy"]],
            evidence=[{"label": x["source_id"], "url": x["url"], "text": x["evidence"], "verification_status": x.get("verification_status")} for x in d["sources"]],
            confidence="high", providers=[d["provider_id"]]))

    # 8. Coverage gaps.
    blocked = sorted({f["source_id"] for f in failures if f["kind"] in ("blocked_by_bot_protection", "access_restricted")})
    if unpriced or blocked:
        out.append(_insight(
            id="ins_coverage_gaps", kind="coverage", priority=3, title="Coverage gaps and manual verification queue",
            what="Some official sources cannot be read automatically. Pricing Radar records these as gaps instead of guessing.",
            facts=([f"No verified pricing for: {', '.join(unpriced)}."] if unpriced else []) +
                  ([f"Sources blocked by bot protection or access restrictions (not bypassed): {', '.join(blocked)}."] if blocked else []),
            why_it_matters="Comparisons exclude providers without verified pricing.", segments=[],
            questions=["Can the provider's pricing be confirmed manually from the official page?"],
            actions=["Fill in data/manual/manual_records.json after checking the official page in a browser."],
            confidence="high", providers=[]))
    return out


def change_insight(ev: dict, provider_name: str) -> dict:
    """Template-driven insight for one verified change event."""
    ups = [c for c in ev["changes"] if isinstance(c.get("absolute_change"), (int, float))]
    direction = "increase" if ups and ups[0]["absolute_change"] > 0 else ("decrease" if ups else "change")
    field_txt = "; ".join(f"{c['field']}: {c['previous']} → {c['new']}" for c in ev["changes"])
    ests = []
    if ev.get("impact_estimate"):
        for r in ev["impact_estimate"]["rows"]:
            ests.append(f"{r['scenario']} ({r['monthly_count']:,} × {ngn(r['amount'])}): {ngn(r['fee_before'])} → {ngn(r['fee_after'])} per transaction; "
                        f"{'+' if r['monthly_change'] >= 0 else ''}{ngn(r['monthly_change'])} per month (illustrative scenario).")
    hyp = {
        "increase": ["Hypothesis: affected merchants may review their processing costs; this is an opening for transparent cost comparisons, not a prediction of switching.",
                     "Hypothesis: existing merchants of this provider in the affected segment may raise pricing questions."],
        "decrease": ["Hypothesis: the change may make this provider more attractive to the affected segment; check whether your own value proposition for that segment is clear.",
                     "Hypothesis: merchants elsewhere may cite this rate in renewal conversations."],
    }.get(direction, ["Hypothesis: the capability change may matter to merchants who rely on it."])
    return _insight(
        id="ins_" + ev["id"], kind="change", priority=1 if ev["severity"] in ("high", "critical") else 2,
        title=f"{provider_name}: {ev['label']} {direction}", what=f"{ev['label']} ({ev['method']}, {ev['currency']}) — {field_txt}.",
        facts=[f"Previously: {ev['previous_value'].get('text')} (observed {ev['previous_observed_at'][:10]})",
               f"Now: {ev['new_value'].get('text')} (observed {ev['observed_at'][:10]})"],
        estimates=ests, hypotheses=hyp,
        why_it_matters="Verified price movements change like-for-like cost comparisons for affected merchant segments.",
        segments=_segments(ev), acquisition="Review whether comparison messaging for the affected segment is still accurate.",
        retention="Brief account teams so they can answer merchant questions with verified figures.",
        positioning="Position on verified, like-for-like cost and service differences only.",
        questions=["Is the change universal or limited to a segment, channel or new merchants?", "Is a corresponding terms update published?"],
        actions=["Verify the change on the official source.", "Re-run affected simulator scenarios.", "Brief commercial teams with the evidence link.",
                 "Do not coordinate pricing responses with competitors; decide independently."],
        evidence=[{"label": ev["source_id"], "url": ev["source_url"], "text": ev["evidence"], "verification_status": ev["verification_status"]}],
        confidence="high" if ev["verification_status"] in ("automated_extraction", "manually_verified") else "medium",
        providers=[ev["provider_id"]], severity=ev["severity"], event_id=ev["id"])


def _segments(ev: dict) -> List[str]:
    if ev["method"] in ("card",) or ev["card_region"] in ("international", "us_issued", "non_us_issued"):
        return ["International businesses", "Travel", "Diaspora e-commerce"]
    if any(c["field"] == "cap" for c in ev["changes"]):
        return ["Large enterprises", "High-ticket merchants"]
    if any(c["field"] in ("fixed", "fixed_waived_below") for c in ev["changes"]):
        return ["Low-ticket SMEs", "Food delivery", "Bill payments"]
    return ["SMEs", "E-commerce", "Enterprises"]
