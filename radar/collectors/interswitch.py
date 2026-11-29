"""Interswitch Payment Gateways — public-source collector.

Public observations are stored separately from the approved provider-supplied baseline
(data/baselines/approved_baselines.json). Differences raise source discrepancies; they
never replace the baseline.
"""
from __future__ import annotations

from ..models import fee, status_value
from ..textutil import contains, flat, num, search, snippet
from .base import Collector, ExtractionError

METHODS = [
    ("verve", r"\bVerve\b", "Verve cards"), ("visa", r"\bVisa\b", "Visa"), ("mastercard", r"Mastercard", "Mastercard"),
    ("amex", r"\bAMEX\b", "American Express"), ("bank_transfer", r"bank transfers?|Pay With Transfer", "Bank transfer"),
    ("ussd", r"\bUSSD\b", "USSD"), ("qr", r"\bQR\b", "QR codes"), ("quickteller", r"Quickteller", "Quickteller"),
    ("google_pay", r"Google Pay", "Google Pay"), ("opay", r"\bOPay\b", "OPay"), ("palmpay", r"PalmPay", "PalmPay"),
    ("pocket", r"\bPocket\b", "Pocket"),
]


def settlement(days, text, basis="business_days"):
    return {"kind": "settlement", "status": "published", "days": days, "basis": basis, "text": text}


class InterswitchCollector(Collector):
    provider_id = "interswitch"

    def parse_isw_ipg(self, text, src):
        out = self.features(src, text, [
            ("split_payments", r"Split Payments", "Split payments"),
            ("hosted_fields", r"Hosted Fields", "Hosted fields (custom checkout UI)"),
            ("refund_api", r"Refund API", "Refund API"),
            ("two_factor_auth", r"double factor authentication", "Two-factor transaction authentication"),
        ])
        out += self.features(src, text, METHODS, category="payment_method")
        if not out:
            raise ExtractionError("No recognised IPG product capabilities on page")
        return out

    def parse_isw_blog_zero_setup(self, text, src):
        t = flat(text)
        out = []
        m = search(r"Local transactions\s*([\d.]+)\s*%\s*,?\s*capped at\s*(?:₦|NGN)\s*([\d,]+)", t)
        if not m:
            raise ExtractionError("Local transaction rate not found")
        out.append(self.obs(src, category="collection_fee", metric="local_fee", method="all_local", card_region="domestic",
                            value=fee(num(m.group(1)), cap=num(m.group(2)), cap_currency="NGN", text=m.group(0)),
                            evidence=snippet(t, m), label="Local transactions"))
        m = search(r"International transactions\s*([\d.]+)\s*%\s*\(Mastercard and Visa\)\s*,?\s*AMEX\s*([\d.]+)\s*%", t)
        if m:
            out.append(self.obs(src, category="collection_fee", metric="international_fee", method="card", card_region="international",
                                network="visa_mastercard", currency="any", value=fee(num(m.group(1)), cap_status="none_stated", text=f"{m.group(1)}% (Mastercard and Visa)"),
                                evidence=snippet(t, m), label="International cards (Visa, Mastercard)"))
            out.append(self.obs(src, category="collection_fee", metric="international_fee", method="card", card_region="international",
                                network="amex", currency="any", value=fee(num(m.group(2)), cap_status="none_stated", text=f"{m.group(2)}% (AMEX)"),
                                evidence=snippet(t, m), label="International cards (AMEX)"))
        for name, pat, label in [("setup_fee", r"No setup fees", "Setup fee"), ("integration_fee", r"No integration fees", "Integration fee"),
                                 ("onboarding_fee", r"No onboarding charges", "Onboarding fee")]:
            ev = contains(t, pat)
            if ev:
                out.append(self.obs(src, category="platform_fee", metric=name, value=status_value("stated_none", label + ": none stated"),
                                    evidence=ev, label=label, currency="any"))
        ev = contains(t, r"T\+1 settlement|next business day")
        if ev:
            out.append(self.obs(src, category="settlement", metric="bank_settlement", method="local",
                                value=settlement(1, "T+1, next business day"), evidence=ev, label="Settlement to bank"))
        out += self.features(src, t, [
            ("payment_links", r"payment links", "Payment links"),
            ("recurring_billing", r"recurring billing", "Recurring billing"),
            ("usd_settlement", r"USD payments are settled in dollars", "USD settlement"),
            ("multi_currency", r"multi-currency support", "Multi-currency acceptance"),
            ("developer_apis", r"Developer-friendly APIs", "Developer APIs, plugins and no-code links"),
        ])
        out += self.features(src, t, METHODS, category="payment_method")
        for name, pat, label in [("reliability", r"99\.8% transaction success rate", "Published transaction success rate"),
                                 ("security", r"PCI DSS compliant[^.]*", "PCI DSS compliance and fraud monitoring")]:
            mm = search(pat, t)
            ev = mm.group(0) if mm else None  # the claim itself, without neighbouring rate text
            if ev:
                out.append(self.obs(src, category="claim", metric="claim:" + name, value={"kind": "claim", "status": "published", "text": label},
                                    evidence=ev, label=label, currency="any",
                                    notes="Provider-published claim. Not independently measured by Pricing Radar."))
        return out

    def parse_isw_blog_redefining(self, text, src):
        t = flat(text)
        out = []
        m = search(r"([\d.]+)\s*%\s*for local cards\s*\(capped at\s*(?:₦|NGN)\s*([\d,]+)\)", t)
        if not m:
            raise ExtractionError("Local card rate statement not found")
        out.append(self.obs(src, category="collection_fee", metric="local_fee", method="local_card", card_region="domestic",
                            value=fee(num(m.group(1)), cap=num(m.group(2)), cap_currency="NGN", text=m.group(0)),
                            evidence=snippet(t, m), label="Local cards"))
        m = search(r"([\d.]+)\s*%\s*for international cards", t)
        if m:
            out.append(self.obs(src, category="collection_fee", metric="international_fee", method="card", card_region="international",
                                network="cards_generic", currency="any", value=fee(num(m.group(1)), cap_status="none_stated", text=m.group(0)),
                                evidence=snippet(t, m), label="International cards"))
        m = search(r"([\d.]+)\s*%\s*for AMEX", t)
        if m:
            out.append(self.obs(src, category="collection_fee", metric="international_fee", method="card", card_region="international",
                                network="amex", currency="any", value=fee(num(m.group(1)), cap_status="none_stated", text=m.group(0)),
                                evidence=snippet(t, m), label="AMEX"))
        ev = contains(t, r"\(VAT exclusive\)")
        if ev:
            out.append(self.obs(src, category="tax", metric="vat", currency="NGN",
                                value={"kind": "tax", "status": "published", "treatment": "exclusive", "rate": None,
                                       "text": "Fees stated VAT exclusive"}, evidence=ev, label="VAT treatment"))
        ev = contains(t, r"Settlement is T\+1")
        if ev:
            out.append(self.obs(src, category="settlement", metric="bank_settlement", method="local",
                                value=settlement(1, "T+1"), evidence=ev, label="Settlement to bank"))
        out += self.features(src, t, [("usd_settlement", r"USD settlement", "USD settlement (eligible flows)"),
                                      ("tokenization", r"tokenization", "Card tokenization"),
                                      ("sdks_plugins", r"SDKs and plugins", "SDKs and plugins")])
        return out

    def parse_isw_docs(self, text, src):
        if "interswitch" not in text.lower():
            raise ExtractionError("Documentation portal content not recognised")
        return [self.obs(src, category="feature", metric="feature:developer_docs", currency="any",
                         value=status_value("available", "Public developer documentation"),
                         evidence=text[:160], label="Public developer documentation")]

    def parse_isw_docs_llms(self, text, src):
        return self.features(src, text, [
            ("split_payments", r"Split Payments", "Split payments"),
            ("payment_links", r"Payment Links", "Payment links"),
            ("recurring_billing", r"Recurring Payments", "Recurring billing"),
            ("split_settlement_reports", r"Split Settlement Report", "Split settlement reporting"),
            ("invoicing", r"Invoice", "Invoicing"),
        ])
