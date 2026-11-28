"""Isolated price-change simulation for tests and TEST alerts.

Runs the real pipeline twice inside a throw-away temporary data directory using saved
fixtures, with a deliberate edit to one fixture between runs. Nothing touches data/state,
so simulated events can never enter the live pricing history.
"""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from . import paths
from .pipeline import fixture_fetcher, run_daily

T0 = "2026-01-05T07:15:00Z"
T1 = "2026-01-06T07:15:00Z"
EDITS = {"psk-support-pricing.html": [("1.5% + NGN 100 (all local channels", "1.6% + NGN 100 (all local channels"),
                                       ("capped at NGN 2,000, while", "capped at NGN 2,500, while")]}


def simulated_change() -> dict:
    with tempfile.TemporaryDirectory(prefix="radar-sim-") as tmp:
        tmp = Path(tmp)
        data, fx = tmp / "data", tmp / "fixtures"
        for sub in ("baselines", "manual"):
            shutil.copytree(paths.DATA / sub, data / sub)
        shutil.copytree(paths.FIXTURES / "sources", fx)
        first = run_daily(data_dir=data, fetcher=fixture_fetcher(fx), mode="fixture", send_alerts=False, now=T0)
        for fname, pairs in EDITS.items():
            p = fx / fname
            s = p.read_text(encoding="utf-8")
            for a, b in pairs:
                assert a in s, f"simulation anchor missing: {a}"
                s = s.replace(a, b)
            p.write_text(s, encoding="utf-8")
        second = run_daily(data_dir=data, fetcher=fixture_fetcher(fx), mode="fixture", send_alerts=False, now=T1)
        events = [dict(e, test=True) for e in second["summary"]["new_events"]]
        return {"first_summary": {k: v for k, v in first["summary"].items() if k != "new_events"},
                "second_summary": {k: v for k, v in second["summary"].items() if k != "new_events"},
                "events": events}
