"""Bachs collector.

Bachs publishes two official sources that currently disagree:
  * docs.bachs.io/for-you/fees — base card rate for US-issued cards, +1.5% for cards issued
    outside the US, $0.03 3-D Secure fee, mobile money 3.5% (GH/KE) and 4.5% (RW).
  * bachs.io/pricing — international cards "5% + 40¢" without the non-US surcharge;
    mobile money 2% (GH/KE) and 3% (other markets).
Both are preserved. The more specific documentation is preferred for the provisional
benchmark and a source discrepancy is raised for review.
"""
from __future__ import annotations

from ..models import fee, sha, status_value
from ..textutil import contains, flat, num, search, snippet
from .base import Collector, ExtractionError


class BachsCollector(Collector):
    provider_id = "bachs"

    def parse_bch_docs_fees(self, text, src):
        t = flat(text)
        out = []
        m = search(r"Checkout bank transfer\s*([\d.]+)\s*% capped at NGN\s*([\d,]+)", t)
        if not m:
            raise ExtractionError("NGN checkout bank transfer fee not found")
        out.append(self.obs(src, category="collection_fee", metric="local_fee", method="bank_transfer", card_region="domestic",
                            value=fee(num(m.group(1)), cap=num(m.group(2)), cap_currency="NGN", text=m.group(0)),
                            evidence=snippet(t, m), label="Checkout bank transfer"))
        m = search(r"Virtual account deposit\s*([\d.]+)\s*% capped at NGN\s*([\d,]+)", t)
        if m:
            out.append(self.obs(src, category="collection_fee", metric="virtual_account_fee", method="virtual_account",
                                value=fee(num(m.group(1)), cap=num(m.group(2)), cap_currency="NGN", text=m.group(0)),
                                evidence=snippet(t, m), label="Virtual account deposit"))
        m = search(r"Local Cards\s*([\d.]+)\s*%\s*Nigerian-issued", t)
        if m:
            out.append(self.obs(src, category="collection_fee", metric="local_fee", method="local_card", card_region="domestic",
                                value=fee(num(m.group(1)), cap_status="not_disclosed", text=m.group(0)), evidence=snippet(t, m),
                                label="Local cards (Nigerian-issued Visa/Mastercard)",
                                notes="No cap stated for local cards in the fee documentation."))
        m = search(r"Cards\s*([\d.]+)\s*%\s*\+\s*\$([\d.]+)\s*Visa, Mastercard, and major digital wallets issued in the US", t)
        if m:
            out.append(self.obs(src, category="collection_fee", metric="global_card_fee", method="card", card_region="us_issued",
                                network="visa_mastercard", currency="USD",
                                value=fee(num(m.group(1)), fixed=num(m.group(2)), fixed_currency="USD", cap_status="none_stated", text=m.group(0)),
                                evidence=snippet(t, m), label="Global cards — base rate (US-issued)"))
        m = search(r"International Cards\s*\+([\d.]+)\s*% on top of the base rate\s*Charged when the card was issued outside the US", t)
        if m:
            out.append(self.obs(src, category="collection_surcharge", metric="non_us_card_surcharge", method="card", card_region="non_us_issued",
                                network="visa_mastercard", currency="USD", value=fee(num(m.group(1)), cap_status="none_stated", text=m.group(0)),
                                evidence=snippet(t, m), label="Surcharge: card issued outside the US"))
        m = search(r"3D Secure\s*\$([\d.]+) per payment", t)
        if m:
            out.append(self.obs(src, category="collection_surcharge", metric="three_ds_fee", method="card", card_region="any",
                                network="visa_mastercard", currency="USD", value=fee(fixed=num(m.group(1)), fixed_currency="USD",
                                                                                   cap_status="none_stated", text=m.group(0)),
                                evidence=snippet(t, m), label="3-D Secure fee (when used)"))
        for pat, ccs in [(r"([\d.]+)\s*%\s*Ghana \(GHS\) and Kenya \(KES\)", [("GH", "GHS"), ("KE", "KES")]),
                         (r"([\d.]+)\s*%\s*Rwanda \(RWF\)", [("RW", "RWF")])]:
            mm = search(pat, t)
            if mm:
                for cc, ccy in ccs:
                    out.append(self.obs(src, category="collection_fee", metric="mobile_money_fee", method="mobile_money", country=cc,
                                        currency=ccy, value=fee(num(mm.group(1)), text=mm.group(0)), evidence=snippet(t, mm),
                                        label=f"Mobile money ({ccy})"))
        m = search(r"USDT / USDC\s*([\d.]+)\s*%\s*Supported EVM", t)
        if m:
            out.append(self.obs(src, category="collection_fee", metric="crypto_fee", method="stablecoin", country="GLOBAL", currency="USDT",
                                value=fee(num(m.group(1)), text=m.group(0)), evidence=snippet(t, m), label="Stablecoin payments"))
        m = search(r"Bank transfer\s*Withdraw from\s*Fee\s*NGN\s*NGN\s*([\d,]+) flat\s*USD\s*([\d.]+)%, minimum \$([\d.]+), capped at \$([\d.]+)", t)
        if m:
            out.append(self.obs(src, category="payout_fee", metric="withdrawal_fee", method="bank_transfer_out", currency="NGN",
                                value=fee(fixed=num(m.group(1)), fixed_currency="NGN", cap_status="none_stated", text=f"NGN {m.group(1)} flat"),
                                evidence=snippet(t, m), label="Withdrawal to bank (from NGN balance)"))
            out.append(self.obs(src, category="payout_fee", metric="withdrawal_fee", method="bank_transfer_out", currency="USD",
                                value=fee(num(m.group(2)), minimum=num(m.group(3)), min_currency="USD", cap=num(m.group(4)), cap_currency="USD",
                                          text=f"{m.group(2)}%, minimum ${m.group(3)}, capped at ${m.group(4)}"),
                                evidence=snippet(t, m), label="Withdrawal to bank (from USD balance)"))
        for metric, pat, label in [("dispute_fee", r"Dispute / Chargeback\s*\$([\d.]+) per dispute", "Dispute / chargeback"),
                                   ("early_dispute_warning_fee", r"Early dispute warning\s*\$([\d.]+) per payment", "Early dispute warning")]:
            mm = search(pat, t)
            if mm:
                out.append(self.obs(src, category="other_fee", metric=metric, method="card", currency="USD",
                                    value=fee(fixed=num(mm.group(1)), fixed_currency="USD", cap_status="none_stated", text=mm.group(0)),
                                    evidence=snippet(t, mm), label=label))
        ev = contains(t, r"Refund\s*No Bachs fee")
        if ev:
            out.append(self.obs(src, category="other_fee", metric="refund_fee", currency="any", value=status_value("stated_none", "No Bachs refund fee"),
                                evidence=ev, label="Refund fee"))
        ev = contains(t, r"no setup fees, no monthly costs")
        if ev:
            for metric, label in [("setup_fee", "Setup fee"), ("monthly_fee", "Monthly fee")]:
                out.append(self.obs(src, category="platform_fee", metric=metric, currency="any",
                                    value=status_value("stated_none", label + ": none stated"), evidence=ev, label=label))
        ev = contains(t, r"takes from no time for NGN to two days for USD")
        if ev:
            out.append(self.obs(src, category="settlement", metric="balance_availability", method="NGN", currency="NGN",
                                value={"kind": "settlement", "status": "published", "days": 0, "basis": "balance_availability",
                                       "text": "NGN collections available in Bachs balance immediately"}, evidence=ev,
                                label="Balance availability (NGN)",
                                notes="Availability in the Bachs balance, not settlement into a bank account; bank payout requires a withdrawal."))
        return out

    def parse_bch_pricing(self, text, src):
        t = flat(text)
        out = []
        m = search(r"Bank transfer\s*Direct bank transfers to Nigerian accounts\.\s*([\d.]+)\s*%\s*capped at\s*₦\s*([\d,]+)", t)
        if not m:
            raise ExtractionError("Headline NGN bank transfer fee not found")
        out.append(self.obs(src, category="collection_fee", metric="local_fee", method="bank_transfer", card_region="domestic",
                            value=fee(num(m.group(1)), cap=num(m.group(2)), cap_currency="NGN", text=m.group(0)),
                            evidence=snippet(t, m), label="Bank transfer"))
        m = search(r"Dedicated NGN account numbers[^.]*\.\s*([\d.]+)\s*%\s*capped at\s*₦\s*([\d,]+)", t)
        if m:
            out.append(self.obs(src, category="collection_fee", metric="virtual_account_fee", method="virtual_account",
                                value=fee(num(m.group(1)), cap=num(m.group(2)), cap_currency="NGN", text=m.group(0)),
                                evidence=snippet(t, m), label="Dedicated NGN accounts"))
        m = search(r"Local cards\s*(?:[^%]{0,80}?)([\d.]+)\s*%", t)
        if m:
            out.append(self.obs(src, category="collection_fee", metric="local_fee", method="local_card", card_region="domestic",
                                value=fee(num(m.group(1)), cap_status="not_disclosed", text=m.group(0)), evidence=snippet(t, m), label="Local cards"))
        m = search(r"International cards.{0,260}?([\d.]+)\s*%\s*\+\s*([\d.]+)\s*¢", t)
        if m:
            out.append(self.obs(src, category="collection_fee", metric="global_card_fee", method="card", card_region="international",
                                network="visa_mastercard", currency="USD",
                                value=fee(num(m.group(1)), fixed=round(num(m.group(2)) / 100, 2), fixed_currency="USD", cap_status="none_stated",
                                          text=f"{m.group(1)}% + {m.group(2)}¢"),
                                evidence=snippet(t, m, 20), label="International cards (headline)"))
        m = search(r"\+\s*([\d.]+)\s*¢ when your buyer approves the payment with their bank \(3D Secure\)", t)
        if m:
            out.append(self.obs(src, category="collection_surcharge", metric="three_ds_fee", method="card", card_region="any",
                                network="visa_mastercard", currency="USD",
                                value=fee(fixed=round(num(m.group(1)) / 100, 2), fixed_currency="USD", cap_status="none_stated", text=m.group(0)),
                                evidence=snippet(t, m), label="3-D Secure fee (when used)"))
        m = search(r"Ghana & Kenya.{0,80}?([\d.]+)\s*%", t)
        if m:
            for cc, ccy in [("GH", "GHS"), ("KE", "KES")]:
                out.append(self.obs(src, category="collection_fee", metric="mobile_money_fee", method="mobile_money", country=cc, currency=ccy,
                                    value=fee(num(m.group(1)), text=m.group(0)), evidence=snippet(t, m), label=f"Mobile money ({ccy})"))
        ev = contains(t, r"Instant NGN settlement")
        if ev:
            out.append(self.obs(src, category="settlement", metric="headline_settlement_claim", method="NGN", currency="NGN",
                                value={"kind": "settlement", "status": "published", "days": 0, "basis": "marketing_claim",
                                       "text": "Instant NGN settlement (to Bachs balance)"}, evidence=ev, label="Headline settlement claim"))
        ev = contains(t, r"Pass fees to your customers, or absorb them")
        if ev:
            out.append(self.obs(src, category="feature", metric="feature:pass_fees_to_customer", currency="any",
                                value=status_value("available", "Pass fees to customers"), evidence=ev, label="Pass fees to customers"))
        return out

    def parse_bch_balances(self, text, src):
        t = flat(text)
        out = []
        m = search(r"\|\s*NGN\s*\|\s*Immediately\s*\|", t)
        if not m:
            raise ExtractionError("NGN availability timetable not found")
        out.append(self.obs(src, category="settlement", metric="balance_availability", method="NGN", currency="NGN",
                            value={"kind": "settlement", "status": "published", "days": 0, "basis": "balance_availability",
                                   "text": "Immediately available in Bachs balance"}, evidence=snippet(t, m),
                            label="Balance availability (NGN)",
                            notes="Funds become withdrawable in the Bachs balance; moving them to a bank account is a separate payout."))
        m = search(r"\|\s*USD, including card payments and crypto\s*\|\s*(\d+) days after the payment\s*\|", t)
        if m:
            out.append(self.obs(src, category="settlement", metric="balance_availability", method="USD", currency="USD",
                                value={"kind": "settlement", "status": "published", "days": int(m.group(1)), "basis": "calendar_days_balance",
                                       "text": f"{m.group(1)} days after payment"}, evidence=snippet(t, m), label="Balance availability (USD, cards)"))
        ev = contains(t, r"Saturday or Sunday moves to the following Monday")
        if ev:
            out.append(self.obs(src, category="settlement", metric="weekend_card_rule", method="card", currency="any",
                                value={"kind": "settlement", "status": "published", "days": None, "basis": "rule",
                                       "text": "Card availability falling on a weekend moves to Monday"}, evidence=ev, label="Weekend rule for cards"))
        return out

    def parse_bch_llms(self, text, src):
        out = self.features(src, text, [("recurring_billing", r"How subscriptions work", "Recurring billing (subscriptions)"),
                                        ("free_trials", r"free trial", "Free trials"),
                                        ("invoicing", r"invoices", "Invoices via customer portal"),
                                        ("marketplace_sub_accounts", r"Connect \(Sub accounts\)|Build a marketplace", "Marketplace sub-accounts"),
                                        ("automatic_payouts", r"automatic payouts", "Automatic payouts"),
                                        ("developer_docs", r"sandbox|SDK", "Sandbox and SDKs")])
        if not out:
            raise ExtractionError("Documentation index not recognised")
        return out

    # -- provider-specific conflict rules -----------------------------------------------------
    def cross_source_checks(self, observations):
        by = {(o["source_id"], o["metric"], o["card_region"]): o for o in observations}
        base = by.get(("bch-docs-fees", "global_card_fee", "us_issued"))
        sur = by.get(("bch-docs-fees", "non_us_card_surcharge", "non_us_issued"))
        head = by.get(("bch-pricing", "global_card_fee", "international"))
        out = []
        if base and sur and head:
            eff = round((base["value"]["percent"] or 0) + (sur["value"]["percent"] or 0), 4)
            if abs(eff - (head["value"]["percent"] or 0)) > 1e-9:
                out.append({
                    "id": "disc_" + sha("bachs", "international_cards", eff, head["value"]["percent"]),
                    "provider_id": "bachs", "kind": "cross_source_conflict", "metric": "international_card_fee",
                    "title": "Bachs international card pricing differs between pricing page and fee documentation",
                    "description": (f"Pricing page shows international cards at {head['value']['text']}. Fee documentation shows "
                                    f"{base['value']['text']} for US-issued cards plus {sur['value']['percent']}% for cards issued outside "
                                    f"the US (effective {eff}% + ${base['value']['fixed']} for most Nigerian buyers' foreign cards)."),
                    "sources": [
                        {"source_id": head["source_id"], "url": head["source_url"], "value": head["value"]["text"], "evidence": head["evidence"]},
                        {"source_id": base["source_id"], "url": base["source_url"], "value": base["value"]["text"], "evidence": base["evidence"]},
                        {"source_id": sur["source_id"], "url": sur["source_url"], "value": sur["value"]["text"], "evidence": sur["evidence"]},
                    ],
                    "preferred_source": "bch-docs-fees",
                    "resolution_policy": "More specific fee documentation preferred for the provisional benchmark; flagged for review.",
                    "status": "open_review_required",
                })
        return out


