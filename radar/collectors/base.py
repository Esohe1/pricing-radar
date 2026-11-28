"""Collector base class. One subclass per provider; one ``parse_<source_id>`` method per source."""
from __future__ import annotations

from typing import Dict, List, Optional

from ..log import log
from ..models import make_observation, sha, status_value, utcnow
from ..textutil import contains, to_text


class ExtractionError(Exception):
    """Raised when a page was retrieved but the expected pricing anchors were not found."""


class Collector:
    provider_id = ""

    def __init__(self, provider_cfg: dict):
        self.cfg = provider_cfg
        self.product = provider_cfg["product"]
        self.sources = {s["id"]: s for s in provider_cfg["sources"]}
        self.observed_at = utcnow()
        self.scan_id: Optional[str] = None

    # -- helpers ----------------------------------------------------------------------------
    def obs(self, src: dict, **kw) -> dict:
        kw.setdefault("observed_at", self.observed_at)
        kw.setdefault("scan_id", self.scan_id)
        return make_observation(provider_id=self.provider_id, product=self.product, source=src, **kw)

    def feature(self, src: dict, text: str, name: str, pattern: str, label: str,
                category: str = "feature", missing: Optional[str] = None) -> Optional[dict]:
        """Record a feature as available only when the source text supports it.

        When the phrase is absent we record nothing (absence on one page is not evidence of
        unavailability) unless ``missing`` is explicitly provided.
        """
        ev = contains(text, pattern)
        if ev:
            return self.obs(src, category=category, metric=f"{'method' if category == 'payment_method' else 'feature'}:{name}",
                            value=status_value("available", label), evidence=ev, label=label, currency="any")
        if missing:
            return self.obs(src, category=category, metric=f"feature:{name}", value=status_value(missing, label),
                            evidence=f"Not mentioned on {src['url']}", label=label, currency="any")
        return None

    def features(self, src: dict, text: str, spec: List[tuple], category: str = "feature") -> List[dict]:
        out = []
        for name, pattern, label in spec:
            o = self.feature(src, text, name, pattern, label, category=category)
            if o:
                out.append(o)
        return out

    # -- main loop --------------------------------------------------------------------------
    def collect(self, fetcher, observed_at: Optional[str] = None, scan_id: Optional[str] = None) -> Dict[str, list]:
        self.observed_at = observed_at or utcnow()
        self.scan_id = scan_id
        observations: List[dict] = []
        failures: List[dict] = []
        source_results: List[dict] = []
        for sid, src in self.sources.items():
            res = fetcher.get(src["url"])
            sr = {"provider_id": self.provider_id, "source_id": sid, "url": src["url"], "type": src.get("type"),
                  "attempted_at": self.observed_at, "ok": False, "status_code": res.status_code,
                  "error_kind": res.error_kind, "observations": 0}
            if not res.ok:
                failures.append(self._failure(src, res.error_kind or "unknown", res.error or "", res.status_code))
                source_results.append(sr)
                continue
            parser = getattr(self, "parse_" + sid.replace("-", "_"), None)
            if parser is None:
                failures.append(self._failure(src, "no_parser", "No parser registered for this source", 200))
                source_results.append(sr)
                continue
            try:
                found = [o for o in parser(to_text(res.text), src) if o]
            except ExtractionError as exc:
                failures.append(self._failure(src, "extraction_failed", str(exc), 200))
                log("extraction_failed", level="warn", provider=self.provider_id, source=sid, error=str(exc))
                source_results.append(sr)
                continue
            if not found:
                failures.append(self._failure(src, "extraction_empty", "Page retrieved but no recognised facts", 200))
                source_results.append(sr)
                continue
            sr.update(ok=True, observations=len(found))
            observations.extend(found)
            source_results.append(sr)
            log("source_parsed", provider=self.provider_id, source=sid, observations=len(found))
        return {"observations": observations, "failures": failures, "sources": source_results,
                "discrepancies": self.cross_source_checks(observations)}

    def _failure(self, src: dict, kind: str, message: str, status: Optional[int]) -> dict:
        return {"id": "fail_" + sha(self.scan_id or "", src["id"], kind), "scan_id": self.scan_id,
                "provider_id": self.provider_id, "source_id": src["id"], "url": src["url"], "kind": kind,
                "status_code": status, "message": message[:300], "attempted_at": self.observed_at}

    def cross_source_checks(self, observations: List[dict]) -> List[dict]:
        """Provider-specific conflict rules. Generic cross-source checks live in detect.py."""
        return []
