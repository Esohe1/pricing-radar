"""Paystack collector.

The Nigeria row of the official support pricing table is parsed; other country rows are
recorded under their own country/currency so they can never be mistaken for NGN rates.
"""
from __future__ import annotations

import re

from ..models import fee, status_value
from ..textutil import contains, flat, num, search, snippet
from .base import Collector, ExtractionError

OTHER_COUNTRIES = [("CI", "XOF", r"Côte d.Ivoire \(XOF\)"), ("EG", "EGP", r"Egypt \(EGP\)"), ("GH", "GHS", r"Ghana \(GHS\)"),
                   ("KE", "KES", r"Kenya \(KES\)"), ("ZA", "ZAR", r"South Africa \(ZAR\)")]


class PaystackCollector(Collector):
    provider_id = "paystack"

    def parse_psk_support_pricing(self, text, src):
        t = flat(text)
        out = []
        ng = search(r"Nigeria \(NGN\)(.*?)(?:South Africa \(ZAR\)|Passing transaction fees|$)", t)
        if not ng:
            raise ExtractionError("Nigeria (NGN) row not found")
        row = ng.group(1)
        m = search(r"([\d.]+)\s*%\s*\+\s*NGN\s*([\d,]+)\s*\(all local channels[^)]*\)", row)
        cap = search(r"local transaction fees are capped at NGN\s*([\d,]+)", row)  # anchored: the row also has a virtual-account cap
        waiver = search(r"NGN\s*([\d,]+) fee is waived for transactions under NGN\s*([\d,]+)", row)
        if not m:
            raise ExtractionError("Local NGN rate not found in Nigeria row")
        out.append(self.obs(src, category="collection_fee", metric="local_fee", method="all_local", card_region="domestic",
                            value=fee(num(m.group(1)), fixed=num(m.group(2)), fixed_currency="NGN",
                                      cap=num(cap.group(1)) if cap else None, cap_currency="NGN" if cap else None,
                                      fixed_waived_below=num(waiver.group(2)) if waiver else None,
                                      waiver_currency="NGN" if waiver else None, text=m.group(0)),
                            evidence=flat(m.group(0) + " " + (cap.group(0) if cap else "") + " " + (waiver.group(0) if waiver else "")),
                            label="Local transactions (all local channels)"))
        # International (NGN-denominated) then USD transactions, in table order.
        intl = re.findall(r"([\d.]+)\s*%\s*(?:\+\s*NGN\s*([\d,]+)\s*)?\(via ([^)]*)\)", row)
        cards = [x for x in intl if "local channels" not in x[2]]
        if len(cards) >= 4:
            for (pct, fixed, via), (ccy, label) in zip(cards[:4], [("NGN", "International"), ("NGN", "International"), ("USD", "USD"), ("USD", "USD")]):
                network = "amex" if "American Express" in via else "visa_mastercard_verve"
                metric = "international_fee" if ccy == "NGN" else "usd_card_fee"
                out.append(self.obs(src, category="collection_fee", metric=metric, method="card", card_region="international",
                                    network=network, currency=ccy,
                                    value=fee(num(pct), fixed=num(fixed) if fixed else None, fixed_currency="NGN" if fixed else None,
                                              cap_status="none_stated", text=f"{pct}%{' + NGN ' + fixed if fixed else ''} (via {via})"),
                                    evidence=f"{label} transactions: {pct}%{' + NGN ' + fixed if fixed else ''} (via {via})",
                                    label=f"{label} cards ({via})"))
        m = search(r"([\d.]+)\s*%\s*per transaction\s*\(capped at NGN\s*([\d,]+)\)", row)
        if m:
            out.append(self.obs(src, category="collection_fee", metric="virtual_account_fee", method="virtual_account", card_region="na",
                                value=fee(num(m.group(1)), cap=num(m.group(2)), cap_currency="NGN", text=m.group(0)),
                                evidence="Dedicated Virtual Accounts: " + m.group(0), label="Dedicated virtual accounts"))
        ev = contains(row, r"Direct Debit")
        if ev:
            out.append(self.obs(src, category="payment_method", metric="method:direct_debit", currency="any",
                                value=status_value("available", "Direct debit"), evidence=ev, label="Direct debit"))
        ev = contains(t, r"As a Nigerian business, you can now pass the fees to your customers")
        if ev:
            out.append(self.obs(src, category="feature", metric="feature:pass_fees_to_customer", currency="any",
                                value=status_value("available", "Pass fees to customers"), evidence=ev, label="Pass fees to customers"))
        # Other countries: headline local rate only, under their own country & currency.
        for cc, ccy, pat in OTHER_COUNTRIES:
            mm = search(pat + r"\s*([\d.]+)\s*%([^|]{0,60}?)(?=\s*[\d.]+\s*%|\s*N/A|$)", t)
            if mm:
                out.append(self.obs(src, category="collection_fee", metric="local_fee_headline", method="headline", card_region="domestic",
                                    country=cc, currency=ccy, value=fee(num(mm.group(1)), text=flat(mm.group(0))[:120]),
                                    evidence=flat(mm.group(0))[:160], label=f"Local headline rate ({ccy})"))
        return out

    def parse_psk_pricing(self, text, src):
        """Headline pricing page. Frequently protected by a bot challenge, in which case the
        fetch fails before this parser runs and the failure is logged (never bypassed)."""
        t = flat(text)
        m = search(r"Local transactions?\s*([\d.]+)\s*%\s*\+\s*(?:₦|NGN)\s*([\d,]+)", t)
        if not m:
            raise ExtractionError("Headline local rate not found")
        return [self.obs(src, category="collection_fee", metric="local_fee", method="all_local", card_region="domestic",
                         value=fee(num(m.group(1)), fixed=num(m.group(2)), fixed_currency="NGN", text=m.group(0)),
                         evidence=snippet(t, m), label="Local transactions")]

    def parse_psk_status(self, text, src):
        if "paystack" not in text.lower():
            raise ExtractionError("Status page not recognised")
        return [self.obs(src, category="feature", metric="feature:public_status_page", currency="any",
                         value=status_value("available", "Public status page"), evidence="Public status page reachable: " + src["url"],
                         label="Public status page")]
