"""SeerBit collector.

The pricing page lists nine countries in tabbed blocks. Only the first block (Nigeria) is
extracted as NGN pricing. The page states the cap applies to *local cards*; for other local
methods the cap is recorded as not disclosed.
"""
from __future__ import annotations

from ..models import fee, status_value
from ..textutil import contains, flat, num, search, snippet
from .base import Collector, ExtractionError


class SeerBitCollector(Collector):
    provider_id = "seerbit"

    def parse_sbt_pricing(self, text, src):
        t = flat(text)
        block = search(r"Nigeria\s+Nigeria\s+Ghana.*?South Africa\s+(Local Payment Methods.*?)(?:Mobile Money|$)", t)
        if not block:
            raise ExtractionError("Nigeria pricing block not located; refusing to guess country")
        b = block.group(1)
        out = []
        m = search(r"Local Payment Methods\s*([\d.]+)\s*%\s*Features:\s*Accept payments via ([^.]*?)\s*Fees for local cards are capped at NGN\s*([\d,]+)", b)
        if not m:
            raise ExtractionError("Nigeria local rate not found")
        pct, methods, cap = num(m.group(1)), m.group(2), num(m.group(3))
        out.append(self.obs(src, category="collection_fee", metric="local_fee", method="local_card", card_region="domestic",
                            value=fee(pct, cap=cap, cap_currency="NGN", text=m.group(0)), evidence=snippet(b, m), label="Local cards"))
        for meth, label in [("bank_transfer", "Bank transfer"), ("ussd", "USSD")]:
            if label.lower() in methods.lower():
                out.append(self.obs(src, category="collection_fee", metric="local_fee", method=meth, card_region="domestic",
                                    value=fee(pct, cap_status="not_disclosed", text=f"{pct}% local payment methods; cap stated for local cards only"),
                                    evidence=snippet(b, m), label=label,
                                    notes="Source states the NGN cap for local cards only; cap for this method not disclosed."))
        for name, label in [("local_card", "Local cards"), ("bank_transfer", "Bank transfer"), ("ussd", "USSD"),
                            ("bank_account", "Bank account"), ("qr", "QR")]:
            if label.lower() in methods.lower():
                out.append(self.obs(src, category="payment_method", metric="method:" + name, currency="any",
                                    value=status_value("available", label), evidence="Accept payments via " + methods, label=label))
        m = search(r"International Cards\s*([\d.]+)\s*%\s*Features:\s*International transactions are settled in your local currency or USD", b)
        if m:
            out.append(self.obs(src, category="collection_fee", metric="international_fee", method="card", card_region="international",
                                network="cards_generic", currency="any", value=fee(num(m.group(1)), cap_status="none_stated", text=m.group(0)),
                                evidence=snippet(b, m), label="International cards"))
            out.append(self.obs(src, category="feature", metric="feature:usd_settlement", currency="any",
                                value=status_value("available", "International transactions settled in local currency or USD"),
                                evidence=snippet(b, m), label="USD settlement (international)"))
        ev = contains(b, r"Enterprise\s*Customizable")
        if ev:
            out.append(self.obs(src, category="feature", metric="feature:negotiated_enterprise_pricing", currency="any",
                                value=status_value("available", "Volume-based enterprise pricing"), evidence=ev, label="Negotiated enterprise pricing"))
        out += self.features(src, t, [("recurring_billing", r"Recurring Payments", "Recurring billing"),
                                      ("payment_links", r"Payment Link", "Payment links"),
                                      ("virtual_accounts", r"Virtual Accounts", "Virtual accounts"),
                                      ("pos", r"In-Person Payments", "In-person (POS) payments"),
                                      ("developer_docs", r"Documentation", "Developer documentation and plugins")])
        ev = contains(t, r"PCI-DSS certified")
        if ev:
            out.append(self.obs(src, category="claim", metric="claim:security", currency="any",
                                value={"kind": "claim", "status": "published", "text": "PCI-DSS certified processor"},
                                evidence=ev, label="PCI-DSS certified", notes="Provider-published claim; not independently verified."))
        return out

    def parse_sbt_docs(self, text, src):
        if "seerbit" not in text.lower():
            raise ExtractionError("Documentation not recognised")
        return [self.obs(src, category="feature", metric="feature:developer_docs", currency="any",
                         value=status_value("available", "Public developer documentation"),
                         evidence="Public developer documentation reachable: " + src["url"], label="Public developer documentation")]
