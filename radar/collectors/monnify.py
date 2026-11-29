"""Monnify collector.

Reads the pricing table on https://www.monnify.com/pricing. The table lists, for Nigeria:

* Bank Transfer, Direct Debit: 1.5% capped at NGN 2,000, shown with "/ NGN 500 FLAT".
  Monnify does not say which merchants or transactions the NGN 500 flat option applies to.
  It is recorded as a separate, unpriced option with that caveat. Estimates use the 1.5%
  capped rate that the page headline and calculator also state.
* Local Cards, USSD: 1.5% capped at NGN 2,000.
* International Cards: 4%, no cap stated.
* Cash Collection: 4%, no cap stated on this page.
* Payouts: NGN 10 / 20 / 40 by amount band.
* "All rates are VAT exclusive."

Some networks block automated clients with a bot challenge. A block is logged as a failure,
never bypassed, and nothing is fabricated.
"""
from __future__ import annotations

from ..models import fee, status_value
from ..textutil import contains, flat, num, search, snippet
from .base import Collector, ExtractionError

NGN = r"(?:₦|NGN|N)\s*"
FLAT_NOTE = ("Monnify's pricing table lists \"{flat}\" next to this rate for Bank Transfer and Direct Debit. Monnify does not "
             "publish which merchants or transactions qualify for the flat option, so cost estimates use 1.5% capped at NGN 2,000.")


class MonnifyCollector(Collector):
    provider_id = "monnify"

    def parse_mnf_pricing(self, text, src):
        t = flat(text)
        out = []

        # Bank Transfer, Direct Debit row (with the optional flat-fee alternative).
        bt = search(r"Bank Transfer,\s*Direct Debit\s*([\d.]+)\s*%\s*capped at\s*" + NGN + r"([\d,]+)(?:\s*/\s*" + NGN + r"([\d,]+)\s*FLAT)?", t)
        flat_fee = num(bt.group(3)) if bt and bt.group(3) else None
        if bt:
            note = FLAT_NOTE.format(flat=f"/ ₦{flat_fee:,.0f} FLAT") if flat_fee else None
            out.append(self.obs(src, category="collection_fee", metric="local_fee", method="bank_transfer", card_region="domestic",
                                value=fee(num(bt.group(1)), cap=num(bt.group(2)), cap_currency="NGN",
                                          text=f"Bank Transfer, Direct Debit: {bt.group(1)}% capped at ₦{bt.group(2)}"),
                                evidence=snippet(t, bt), label="Bank transfers", notes=note))
            if flat_fee:
                out.append(self.obs(src, category="collection_fee", metric="flat_fee_option", method="bank_transfer", card_region="domestic",
                                    value=fee(fixed=flat_fee, fixed_currency="NGN", cap_status="not_applicable",
                                              text=f"₦{flat_fee:,.0f} flat (alternative listed for Bank Transfer and Direct Debit)"),
                                    evidence=snippet(t, bt), label="Bank transfer / direct debit flat-fee option",
                                    notes="Listed beside the 1.5% capped rate. Eligibility conditions are not published; "
                                          "confirm with Monnify. Not used in cost estimates."))
        else:
            m = search(r"bank transfer fee of\s*([\d.]+)\s*%\s*capped at\s*" + NGN + r"([\d,]+)", t)
            if m:
                out.append(self.obs(src, category="collection_fee", metric="local_fee", method="bank_transfer", card_region="domestic",
                                    value=fee(num(m.group(1)), cap=num(m.group(2)), cap_currency="NGN", text=m.group(0)),
                                    evidence=snippet(t, m), label="Bank transfers"))

        # Local Cards, USSD row.
        m = search(r"Local Cards,\s*USSD\s*([\d.]+)\s*%\s*capped at\s*" + NGN + r"([\d,]+)", t)
        if m:
            for meth, label in (("local_card", "Local cards"), ("ussd", "USSD")):
                out.append(self.obs(src, category="collection_fee", metric="local_fee", method=meth, card_region="domestic",
                                    value=fee(num(m.group(1)), cap=num(m.group(2)), cap_currency="NGN",
                                              text=f"Local Cards, USSD: {m.group(1)}% capped at ₦{m.group(2)}"),
                                    evidence=snippet(t, m), label=label))

        # International Cards row: percentage only, no cap stated.
        m = search(r"International Cards\s*([\d.]+)\s*%(?!\s*capped)", t)
        if m:
            nets = contains(t, r"accepts card payments from [^.]{0,60}")
            out.append(self.obs(src, category="collection_fee", metric="international_fee", method="card", card_region="international",
                                network="cards_generic", currency="any",
                                value=fee(num(m.group(1)), cap_status="none_stated", text=f"International Cards: {m.group(1)}%"),
                                evidence=snippet(t, m), label="International cards",
                                notes="Applies to internationally issued cards. No cap or fixed fee stated; rates are VAT exclusive."
                                      + (" Card networks accepted: Verve, Visa and Mastercard (AMEX not listed)." if nets and "verve" in nets.lower() else "")))

        # Cash Collection row.
        m = search(r"Cash Collection\s*([\d.]+)\s*%(?!\s*capped)", t)
        if m:
            out.append(self.obs(src, category="collection_fee", metric="local_fee", method="cash_deposit", card_region="domestic",
                                value=fee(num(m.group(1)), cap_status="none_stated", text=f"Cash Collection: {m.group(1)}%"),
                                evidence=snippet(t, m), label="Cash collection (agent deposit)"))

        if not out:
            raise ExtractionError("No recognised Monnify pricing statements")

        # Payout bands.
        tiers = []
        for pat, lo, hi in ((r"Amount\s*<\s*" + NGN + r"10,000\s*" + NGN + r"([\d,]+)", 0, 9999),
                            (r"Amount\s*≥\s*" + NGN + r"10,000\s*" + NGN + r"([\d,]+)", 10000, 49999),
                            (r"Amount\s*≥\s*" + NGN + r"50,000\s*" + NGN + r"([\d,]+)", 50000, None)):
            mm = search(pat, t)
            if mm:
                tiers.append({"min": lo, "max": hi, "fee": num(mm.group(1)), "currency": "NGN"})
        if len(tiers) == 3:
            ev = contains(t, r"Payouts\s*Amount\s*<.{0,80}")
            out.append(self.obs(src, category="payout_fee", metric="transfer_fee", method="bank_transfer_out", card_region="na",
                                value={"kind": "tiered", "status": "published", "tiers": tiers,
                                       "text": "Payouts: ₦10 under ₦10,000; ₦20 from ₦10,000; ₦40 from ₦50,000"},
                                evidence=ev or "Payouts", label="Transfers to bank (payouts)"))

        m = search(r"All rates are VAT exclusive", t)
        if m:
            out.append(self.obs(src, category="tax", metric="vat", value={"kind": "tax", "status": "published", "treatment": "exclusive",
                                "rate": None, "text": m.group(0)}, evidence="* " + m.group(0), label="VAT treatment"))

        ev = contains(t, r"Monnify settles same day by 10PM") or contains(t, r"Funds settled by 10pm \(T\+0\)")
        if ev:
            out.append(self.obs(src, category="settlement", metric="bank_settlement", method="local",
                                value={"kind": "settlement", "status": "published", "days": 0, "basis": "days",
                                       "text": "Same day (T+0) by 10PM for local transactions, including weekends and public holidays"},
                                evidence=ev, label="Settlement to bank"))

        for name, label, pat in (("local_card", "Local cards", r"Local Cards"), ("bank_transfer", "Bank transfer", r"Bank Transfer"),
                                 ("ussd", "USSD", r"USSD"), ("direct_debit", "Direct debit", r"Direct Debit"),
                                 ("cash", "Cash collection (agents)", r"Cash Collection")):
            ev = contains(t, pat)
            if ev:
                out.append(self.obs(src, category="payment_method", metric="method:" + name, currency="any",
                                    value=status_value("available", label), evidence=ev, label=label))
        return out

    def parse_mnf_developers(self, text, src):
        ev = contains(text, r"monnify")
        if not ev:
            raise ExtractionError("Developer portal not recognised")
        return [self.obs(src, category="feature", metric="feature:developer_docs", currency="any",
                         value=status_value("available", "Public developer documentation"), evidence=ev,
                         label="Public developer documentation")]
