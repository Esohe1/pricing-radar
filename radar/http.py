"""Polite HTTP retrieval: robots.txt, timeouts, bounded retries, per-host rate limits.

Bot protections (Cloudflare challenges, 403 walls) are *recorded*, never bypassed.
"""
from __future__ import annotations

import time
import urllib.robotparser
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Optional
from urllib.parse import urlparse

from .log import log

CHALLENGE_MARKERS = ("Just a moment...", "Attention Required! | Cloudflare", "cf-browser-verification",
                     "challenge-platform", "Enable JavaScript and cookies to continue")


@dataclass
class FetchResult:
    url: str
    ok: bool
    status_code: Optional[int] = None
    text: str = ""
    error_kind: Optional[str] = None   # timeout | network | http_error | blocked_by_bot_protection | robots_disallowed | not_found
    error: Optional[str] = None
    final_url: Optional[str] = None
    elapsed_ms: int = 0
    attempts: int = 0
    content_type: str = ""


def looks_like_challenge(text: str, status: Optional[int]) -> bool:
    head = text[:6000]
    return any(m in head for m in CHALLENGE_MARKERS) and (status in (403, 429, 503) or "challenge-platform" in head)


@dataclass
class Fetcher:
    user_agent: str
    timeout: float = 25
    retries: int = 2
    backoff: float = 3
    min_interval: float = 4
    sleep: Callable[[float], None] = time.sleep
    session: object = None
    _last_hit: Dict[str, float] = field(default_factory=dict)
    _robots: Dict[str, Optional[urllib.robotparser.RobotFileParser]] = field(default_factory=dict)

    def __post_init__(self):
        if self.session is None:
            import requests  # local import keeps tests light
            self.session = requests.Session()
            self.session.headers.update({"User-Agent": self.user_agent, "Accept": "text/html,text/plain,*/*",
                                         "Accept-Language": "en-NG,en;q=0.8"})

    # -- robots.txt -------------------------------------------------------------------------
    def allowed(self, url: str) -> bool:
        p = urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self.session.get(base + "/robots.txt", timeout=self.timeout)
                if r.status_code == 200 and not looks_like_challenge(r.text, r.status_code):
                    rp.parse(r.text.splitlines())
                    self._robots[base] = rp
                else:
                    # No readable robots.txt: proceed (standard behaviour) but log it.
                    log("robots_unavailable", host=p.netloc, status=r.status_code)
                    self._robots[base] = None
            except Exception as exc:  # network failure reading robots
                log("robots_error", level="warn", host=p.netloc, error=str(exc))
                self._robots[base] = None
        rp = self._robots[base]
        return True if rp is None else rp.can_fetch(self.user_agent, url)

    def _throttle(self, host: str) -> None:
        last = self._last_hit.get(host)
        if last is not None:
            wait = self.min_interval - (time.monotonic() - last)
            if wait > 0:
                self.sleep(wait)
        self._last_hit[host] = time.monotonic()

    # -- fetch ------------------------------------------------------------------------------
    def get(self, url: str) -> FetchResult:
        host = urlparse(url).netloc
        if not self.allowed(url):
            log("fetch_skipped_robots", level="warn", url=url)
            return FetchResult(url, False, error_kind="robots_disallowed", error="Disallowed by robots.txt")
        attempt = 0
        last: Optional[FetchResult] = None
        while attempt <= self.retries:
            attempt += 1
            self._throttle(host)
            t0 = time.monotonic()
            try:
                r = self.session.get(url, timeout=self.timeout, allow_redirects=True)
                ms = int((time.monotonic() - t0) * 1000)
                if "charset" not in r.headers.get("content-type", "").lower():
                    r.encoding = "utf-8"  # HTML5 default; avoids requests' ISO-8859-1 fallback mangling ₦
                text = r.text or ""
                ctype = r.headers.get("content-type", "")
                if looks_like_challenge(text, r.status_code) or (r.status_code == 403 and "cloudflare" in text.lower()):
                    last = FetchResult(url, False, r.status_code, "", "blocked_by_bot_protection",
                                       "Source is protected by a bot challenge; not bypassed.", r.url, ms, attempt, ctype)
                    break  # never retry around a bot wall
                if r.status_code == 404:
                    last = FetchResult(url, False, 404, "", "not_found", "HTTP 404", r.url, ms, attempt, ctype)
                    break
                if r.status_code in (403, 401):
                    last = FetchResult(url, False, r.status_code, "", "access_restricted", f"HTTP {r.status_code}", r.url, ms, attempt, ctype)
                    break
                if r.status_code == 429 or r.status_code >= 500:
                    last = FetchResult(url, False, r.status_code, "", "http_error", f"HTTP {r.status_code}", r.url, ms, attempt, ctype)
                    retry_after = r.headers.get("retry-after")
                    delay = float(retry_after) if retry_after and retry_after.isdigit() else self.backoff * attempt
                    if attempt <= self.retries:
                        self.sleep(min(delay, 60))
                    continue
                if r.status_code != 200:
                    last = FetchResult(url, False, r.status_code, "", "http_error", f"HTTP {r.status_code}", r.url, ms, attempt, ctype)
                    break
                res = FetchResult(url, True, 200, text, None, None, r.url, ms, attempt, ctype)
                log("fetch_ok", url=url, status=200, ms=ms, attempts=attempt, bytes=len(text))
                return res
            except Exception as exc:  # timeouts and connection errors
                kind = "timeout" if "timeout" in type(exc).__name__.lower() or "timed out" in str(exc).lower() else "network"
                last = FetchResult(url, False, None, "", kind, str(exc)[:300], None,
                                   int((time.monotonic() - t0) * 1000), attempt)
                if attempt <= self.retries:
                    self.sleep(self.backoff * attempt)
        assert last is not None
        log("fetch_failed", level="warn", url=url, kind=last.error_kind, status=last.status_code, attempts=last.attempts)
        return last


class FixtureFetcher:
    """Serves saved fixtures by source id or URL. Missing fixtures simulate failures."""

    def __init__(self, mapping: Dict[str, Path], failures: Optional[Dict[str, str]] = None):
        self.mapping = mapping
        self.failures = failures or {}

    def get(self, url: str) -> FetchResult:
        if url in self.failures:
            kind = self.failures[url]
            return FetchResult(url, False, 403 if kind == "blocked_by_bot_protection" else None, "", kind, f"simulated {kind}")
        path = self.mapping.get(url)
        if not path or not Path(path).exists():
            return FetchResult(url, False, None, "", "network", "fixture missing (simulated network failure)")
        text = Path(path).read_text(encoding="utf-8")
        if looks_like_challenge(text, 403):
            return FetchResult(url, False, 403, "", "blocked_by_bot_protection", "fixture is a bot challenge page")
        return FetchResult(url, True, 200, text, final_url=url, attempts=1)
