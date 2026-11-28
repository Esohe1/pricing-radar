"""Monnify collector.

Monnify's public site currently serves a bot-protection wall to automated clients. The
collector attempts a polite fetch; on a block the failure is logged and pricing relies on
manual verification records in data/manual/manual_records.json. Nothing is fabricated.
"""
from __future__ import annotations

from ..models import fee, status_value
from ..textutil import contains, flat, num, search, snippet
from .base import Collector, ExtractionError


class MonnifyCollector(Collector):
    provider_id = "monnify"

    def parse_mnf_pricing(self, text, src):
        t = flat(text)
        out = []
        m = search(r"cards?[^%]{0,60}?([\d.]+)\s*%[^.]{0,60}?capped at\s*(?:₦|NGN|N)\s*([\d,]+)", t)
        if m:
            out.append(self.obs(src, category="collection_fee", metric="local_fee", method="local_card", card_region="domestic",
                                value=fee(num(m.group(1)), cap=num(m.group(2)), cap_currency="NGN", text=m.group(0)),
                                evidence=snippet(t, m), label="Local cards"))
        m = search(r"(?:bank )?transfers?[^%]{0,60}?([\d.]+)\s*%[^.]{0,60}?capped at\s*(?:₦|NGN|N)\s*([\d,]+)", t)
        if m:
            out.append(self.obs(src, category="collection_fee", metric="local_fee", method="bank_transfer", card_region="domestic",
                                value=fee(num(m.group(1)), cap=num(m.group(2)), cap_currency="NGN", text=m.group(0)),
                                evidence=snippet(t, m), label="Bank transfers"))
        if not out:
            raise ExtractionError("No recognised Monnify pricing statements")
        return out

    def parse_mnf_developers(self, text, src):
        ev = contains(text, r"monnify")
        if not ev:
            raise ExtractionError("Developer portal not recognised")
        return [self.obs(src, category="feature", metric="feature:developer_docs", currency="any",
                         value=status_value("available", "Public developer documentation"), evidence=ev,
                         label="Public developer documentation")]
