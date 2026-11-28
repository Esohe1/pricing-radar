"""Command-line entry point: ``python -m radar <command>``."""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import paths


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="radar", description="Pricing Radar monitoring pipeline")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("daily", help="retrieve sources, detect changes, update history, alert")
    d.add_argument("--fixtures", help="use saved fixtures from this directory instead of live retrieval")
    d.add_argument("--no-alerts", action="store_true")
    d.add_argument("--data-dir")
    w = sub.add_parser("weekly", help="generate the weekly intelligence brief")
    w.add_argument("--no-alerts", action="store_true")
    w.add_argument("--data-dir")
    b = sub.add_parser("build-site", help="export approved public data and build the static site")
    b.add_argument("--out")
    b.add_argument("--site-url", default=os.environ.get("SITE_URL", ""))
    b.add_argument("--data-dir")
    t = sub.add_parser("test-alert", help="send a clearly labelled TEST alert from isolated fixture data")
    t.add_argument("--no-issue", action="store_true")
    sub.add_parser("simulate", help="print the isolated simulated price change")
    a = ap.parse_args(argv)

    if a.cmd == "daily":
        from .pipeline import fixture_fetcher, run_daily
        fetcher = fixture_fetcher(paths.Path(a.fixtures)) if a.fixtures else None
        res = run_daily(data_dir=a.data_dir, fetcher=fetcher, mode="fixture" if a.fixtures else "live",
                        send_alerts=not a.no_alerts, site_url=os.environ.get("SITE_URL", ""))
        print(json.dumps({"run": res["run"], "alerts": res["alerts"]}, indent=2, default=str))
        return 0 if res["run"]["status"] != "error" else 1
    if a.cmd == "weekly":
        from .pipeline import run_weekly
        res = run_weekly(data_dir=a.data_dir, send_alerts=not a.no_alerts, site_url=os.environ.get("SITE_URL", ""))
        print(json.dumps({"brief": res["brief"]["id"], "headline": res["brief"]["headline"], "alert": res["alert"]}, indent=2))
        return 0
    if a.cmd == "build-site":
        from .publish import build_site
        out = build_site(paths.Path(a.out) if a.out else None, a.site_url, a.data_dir)
        print(f"Site built at {out}")
        return 0
    if a.cmd in ("test-alert", "simulate"):
        from . import alerts, config
        from .intelligence import change_insight
        from .simulate import simulated_change
        sim = simulated_change()
        names = {p["id"]: p["name"] for p in config.providers()}
        if a.cmd == "simulate":
            print(json.dumps(sim, indent=2, default=str))
            return 0
        if not sim["events"]:
            print("Simulation produced no events", file=sys.stderr)
            return 1
        gh = None if a.no_issue else alerts.GitHub.from_env()
        run_id = os.environ.get("GITHUB_RUN_ID", "local")
        results = []
        for ev in sim["events"]:
            ins = change_insight(ev, names[ev["provider_id"]])
            title, body, hook = alerts.event_issue(ev, ins, names[ev["provider_id"]], os.environ.get("SITE_URL", ""), test=True)
            # Ledger is None: TEST alerts are never recorded in the live alert ledger or history.
            results.append(alerts.dispatch(f"test_{run_id}_{ev['id']}", title, body, ["test-alert"], None, gh, hook, test=True))
        print(json.dumps(results, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
