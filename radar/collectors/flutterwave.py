"""Flutterwave collector (Nigeria pricing page)."""
from __future__ import annotations

from ..models import fee, status_value
from ..textutil import contains, flat, num, search, snippet
from .base import Collector, ExtractionError


class FlutterwaveCollector(Collector):
    provider_id = "flutterwave"

    def parse_flw_pricing(self, text, src):
        t = flat(text)
        if not search(r"Collections for Nigeria", t):
            raise ExtractionError("Nigeria collections section not found; refusing to guess country")
        out = []
        m = search(r"LOCAL TRANSACTIONS[^%]{0,40}?([\d.]+)\s*%\s*per transaction\s*([\d.]+)\s*% transaction fee \+ ([\d.]+)\s*% platform fee", t)
        if not m:
            m2 = search(r"LOCAL TRANSACTIONS[^%]{0,40}?([\d.]+)\s*%", t)
            if not m2:
                raise ExtractionError("Local transaction rate not found")
            pct, note = num(m2.group(1)), m2.group(0)
            ev = snippet(t, m2)
        else:
            pct, note, ev = num(m.group(1)), f"{m.group(2)}% transaction fee + {m.group(3)}% platform fee", snippet(t, m)
        local_sec = search(r"LOCAL TRANSACTIONS(.*?)(?:INTERNATIONAL TRANSACTIONS|$)", t)
        cap = search(r"capped at\s*(?:₦|NGN)\s*([\d,]+)", local_sec.group(1)) if local_sec else None  # anchored to the local section
        out.append(self.obs(src, category="collection_fee", metric="local_fee", method="all_local", card_region="domestic",
                            value=fee(pct, cap=num(cap.group(1)) if cap else None, cap_currency="NGN" if cap else None,
                                      cap_status="stated" if cap else "not_disclosed", text=note),
                            evidence=ev, label="Local transactions (all payment methods)",
                            notes=None if cap else "No fee cap is stated on the source page. Treated as not disclosed, not as uncapped."))
        m = search(r"INTERNATIONAL TRANSACTIONS\s*([\d.]+)\s*%", t)
        if m:
            out.append(self.obs(src, category="collection_fee", metric="international_fee", method="card", card_region="international",
                                network="cards_generic", currency="NGN", value=fee(num(m.group(1)), cap_status="none_stated", text=m.group(0)),
                                evidence=snippet(t, m, 90), label="International transactions"))
        tiers = []
        for pat, lo, hi in [(r"at NGN 5,000 and below\s*NGN\s*([\d,]+)", 0, 5000),
                            (r"from NGN 5,001 to NGN 50,000\s*NGN\s*([\d,]+)", 5001, 50000),
                            (r"above NGN 50,000\s*NGN\s*([\d,]+)", 50001, None)]:
            mm = search(pat, t)
            if mm:
                tiers.append({"min": lo, "max": hi, "fee": num(mm.group(1)), "currency": "NGN"})
        if tiers:
            out.append(self.obs(src, category="payout_fee", metric="transfer_fee", method="bank_transfer_out", card_region="na",
                                value={"kind": "tiered", "status": "published", "tiers": tiers, "text": "Transfers for Nigeria"},
                                evidence=contains(t, r"Transfers for Nigeria.{0,200}") or "Transfers for Nigeria", label="Transfers to bank / mobile money"))
        m = search(r"subject to a ([\d.]+)\s*% Value Added Tax", t)
        if m:
            out.append(self.obs(src, category="tax", metric="vat", value={"kind": "tax", "status": "published", "treatment": "exclusive",
                                "rate": num(m.group(1)), "text": m.group(0)}, evidence=snippet(t, m), label="VAT treatment"))
        ev = contains(t, r"receive your money the next day for local payments")
        if ev:
            out.append(self.obs(src, category="settlement", metric="bank_settlement", method="local",
                                value={"kind": "settlement", "status": "published", "days": 1, "basis": "days",
                                       "text": "Next day for local payments"}, evidence=ev, label="Settlement to bank"))
        ev = contains(t, r"International cards are charged and settled in your local currency by default")
        if ev:
            out.append(self.obs(src, category="settlement", metric="international_settlement_currency", method="card", currency="any",
                                value={"kind": "settlement", "status": "published", "days": None, "currency": "local_default",
                                       "text": "International cards settled in local currency by default"}, evidence=ev,
                                label="International settlement currency"))
        out += self.features(src, t, [("payment_links", r"Payment Links", "Payment links"), ("invoicing", r"Invoices", "Invoicing"),
                                      ("multi_currency", r"30\+ Currencies", "30+ currencies accepted"),
                                      ("payouts", r"Payout & Transfers", "Payouts and transfers")])
        out += self.features(src, t, [("cards", r"Debit & Credit cards", "Debit and credit cards"), ("bank_account", r"Bank Account", "Bank account"),
                                      ("mobile_money", r"Mobile money", "Mobile money"), ("pos", r"\bPOS\b", "POS"),
                                      ("visa_qr", r"VISA QR", "Visa QR"), ("bank_transfer", r"Bank Transfer", "Bank transfer"),
                                      ("ussd", r"\bUSSD\b", "USSD")], category="payment_method")
        return out

    def parse_flw_dev_docs(self, text, src):
        out = self.features(src, text, [("recurring_billing", r"Subscriptions", "Recurring billing (subscriptions)"),
                                        ("developer_docs", r"SDK|webhooks", "Developer SDKs, plugins and webhooks"),
                                        ("card_tokenization", r"Card Tokenization", "Card tokenization"),
                                        ("bulk_transfers", r"Bulk Transfers", "Bulk transfers")])
        if not out:
            raise ExtractionError("Developer documentation not recognised")
        return out

    def parse_flw_status(self, text, src):
        if "flutterwave" not in text.lower():
            raise ExtractionError("Status page not recognised")
        return [self.obs(src, category="feature", metric="feature:public_status_page", currency="any",
                         value=status_value("available", "Public status page"), evidence="Public status page reachable: " + src["url"],
                         label="Public status page")]
