"""Alerting: GitHub Issues (primary, free, triggers GitHub's own email notifications) and an
optional webhook (Slack/Discord) configured through a repository secret.

De-duplication uses two layers:
  1. data/state/alerts_sent.json ledger (committed with the data);
  2. a hidden marker ``<!-- pricing-radar:<id> -->`` in every issue body, checked against
     existing issues before creating a new one (protects against a lost ledger).
Without GITHUB_TOKEN/GITHUB_REPOSITORY the module runs in dry-run mode and changes nothing.
"""
from __future__ import annotations

import json
import os
from typing import List, Optional

from .log import log
from .models import utcnow

LABELS = {
    "pricing-change": ("0e8a16", "Pricing Radar: verified market change"),
    "source-discrepancy": ("fbca04", "Pricing Radar: official sources disagree"),
    "system-failure": ("b60205", "Pricing Radar: monitoring failure"),
    "weekly-brief": ("1d76db", "Pricing Radar: weekly market intelligence brief"),
    "test-alert": ("c5def5", "Pricing Radar: TEST notification — not market data"),
    "severity:high": ("d93f0b", ""), "severity:medium": ("fbca04", ""), "severity:low": ("c2e0c6", ""),
    "severity:critical": ("b60205", ""),
}


class GitHub:
    def __init__(self, token: str, repo: str, api: str = "https://api.github.com", session=None):
        import requests
        self.repo, self.api = repo, api.rstrip("/")
        self.s = session or requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                               "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "pricing-radar"})

    @classmethod
    def from_env(cls) -> Optional["GitHub"]:
        tok, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
        if not tok or not repo:
            return None
        return cls(tok, repo, os.environ.get("GITHUB_API_URL", "https://api.github.com"))

    def ensure_label(self, name: str) -> None:
        color, desc = LABELS.get(name, ("ededed", ""))
        r = self.s.get(f"{self.api}/repos/{self.repo}/labels/{name}", timeout=20)
        if r.status_code == 404:
            self.s.post(f"{self.api}/repos/{self.repo}/labels", json={"name": name, "color": color, "description": desc}, timeout=20)

    def find_marker(self, marker: str, label: str) -> Optional[int]:
        page = 1
        while page <= 10:
            r = self.s.get(f"{self.api}/repos/{self.repo}/issues", params={"labels": label, "state": "all", "per_page": 100, "page": page}, timeout=20)
            if r.status_code != 200:
                return None
            items = r.json()
            for it in items:
                if marker in (it.get("body") or ""):
                    return it["number"]
            if len(items) < 100:
                return None
            page += 1
        return None

    def create_issue(self, title: str, body: str, labels: List[str]) -> int:
        for l in labels:
            self.ensure_label(l)
        r = self.s.post(f"{self.api}/repos/{self.repo}/issues", json={"title": title, "body": body, "labels": labels}, timeout=30)
        r.raise_for_status()
        return r.json()["number"]

    def update_issue(self, number: int, **fields) -> None:
        r = self.s.patch(f"{self.api}/repos/{self.repo}/issues/{number}", json=fields, timeout=30)
        r.raise_for_status()

    def comment(self, number: int, body: str) -> None:
        r = self.s.post(f"{self.api}/repos/{self.repo}/issues/{number}/comments", json={"body": body}, timeout=30)
        r.raise_for_status()


def send_webhook(text: str, test: bool = False) -> Optional[int]:
    url = os.environ.get("RADAR_WEBHOOK_URL")
    if not url:
        return None
    import requests
    payload = {"text": text[:3500], "content": text[:1900]}  # Slack uses "text", Discord uses "content"
    try:
        r = requests.post(url, data=json.dumps(payload), headers={"Content-Type": "application/json"}, timeout=15)
        log("webhook_sent", status=r.status_code, test=test)
        return r.status_code
    except Exception as exc:
        log("webhook_failed", level="warn", error=str(exc)[:200])
        return None


def dispatch(dedup_id: str, title: str, body: str, labels: List[str], ledger: Optional[dict] = None,
             gh: Optional[GitHub] = None, webhook_text: Optional[str] = None, test: bool = False) -> dict:
    marker = f"<!-- pricing-radar:{dedup_id} -->"
    if ledger is not None and dedup_id in ledger:
        return {"id": dedup_id, "status": "duplicate_skipped", "issue": ledger[dedup_id].get("issue")}
    if gh is None:
        log("alert_dry_run", id=dedup_id, title=title)
        return {"id": dedup_id, "status": "dry_run"}
    existing = gh.find_marker(marker, labels[0])
    if existing:
        if ledger is not None:
            ledger[dedup_id] = {"issue": existing, "recorded_at": utcnow(), "title": title}
        return {"id": dedup_id, "status": "duplicate_skipped", "issue": existing}
    num = gh.create_issue(title, body + f"\n\n{marker}\n", labels)
    if ledger is not None:
        ledger[dedup_id] = {"issue": num, "recorded_at": utcnow(), "title": title}
    if webhook_text:
        send_webhook(webhook_text, test=test)
    log("alert_created", id=dedup_id, issue=num, test=test)
    return {"id": dedup_id, "status": "created", "issue": num}


# -- issue bodies ---------------------------------------------------------------------------
def _fmt_val(v: dict) -> str:
    return v.get("text") or json.dumps({k: v.get(k) for k in ("percent", "fixed", "cap", "fixed_waived_below", "days", "status") if v.get(k) is not None})


def event_issue(ev: dict, insight: dict, provider_name: str, site_url: str = "", test: bool = False) -> tuple:
    tag = "[TEST] " if test else ""
    title = f"{tag}[Pricing Radar] {provider_name}: {ev['label']} changed ({ev['severity']})"
    lines = []
    if test:
        lines += ["> **TEST NOTIFICATION** — generated from isolated fixture data. This is not a real market event and is never written to the pricing history.", ""]
    lines += [f"## {provider_name} — {ev['label']}", "",
              "| Field | Detail |", "|---|---|",
              f"| Provider | {provider_name} |", f"| Affected payment method | {ev['method']} · {ev['card_region']} · {ev['network']} ({ev['currency']}, {ev['country']}) |",
              f"| Previous value | {_fmt_val(ev['previous_value'])} |", f"| New value | {_fmt_val(ev['new_value'])} |"]
    for c in ev["changes"]:
        if c.get("absolute_change") is not None:
            rel = f", {c['relative_change_pct']:+.2f}%" if c.get("relative_change_pct") is not None else ""
            lines.append(f"| Change in `{c['field']}` | {c['previous']} → {c['new']} (absolute {c['absolute_change']:+g}{rel}) |")
        else:
            lines.append(f"| Change in `{c['field']}` | {c['previous']} → {c['new']} |")
    lines += [f"| Observation date | {ev['observed_at']} (previous: {ev['previous_observed_at']}) |", f"| Severity | **{ev['severity']}** |",
              f"| Source | {ev['source_url']} ({ev['source_type'].replace('_', ' ')}) |", "", "### Source evidence", f"> {ev['evidence']}", ""]
    lines += ["### Potential merchant impact (mathematical estimate)"]
    lines += [f"- {e}" for e in insight["estimates"]] or ["- Not computable for this change type."]
    lines += ["", "### Potential commercial implications (hypotheses, not conclusions)"] + [f"- {h}" for h in insight["hypotheses"]]
    lines += ["", f"**Affected segments:** {', '.join(insight['segments'])}", "", "### Recommended next actions"] + [f"- [ ] {a}" for a in insight["actions"]]
    lines += ["", "---", f"Event ID `{ev['id']}` · Pricing Radar · independent research project." + (f" Dashboard: {site_url}" if site_url else "")]
    hook = f"{tag}Pricing Radar: {provider_name} {ev['label']}: {_fmt_val(ev['previous_value'])} → {_fmt_val(ev['new_value'])} ({ev['severity']}). {ev['source_url']}"
    return title, "\n".join(lines), hook


def discrepancy_issue(d: dict, provider_name: str) -> tuple:
    title = f"[Pricing Radar] Source discrepancy — {provider_name}: {d['title']}"
    lines = [f"## {d['title']}", "", d["description"], "", "| Source | Value | Evidence |", "|---|---|---|"]
    for s in d["sources"]:
        lines.append(f"| [{s['source_id']}]({s['url']}) | {s['value']} | {s['evidence']} |")
    lines += ["", f"**Resolution policy:** {d['resolution_policy']}", f"**Preferred source for benchmarking:** {d.get('preferred_source') or 'not set'}",
              "", "### Requested review", "- [ ] Confirm which statement reflects the current rate card.", "- [ ] Update the outdated source or record the confirmed value.",
              "", f"Discrepancy ID `{d['id']}`"]
    return title, "\n".join(lines), f"Pricing Radar discrepancy: {provider_name} — {d['title']}"


def failure_issue(run: dict, failures: List[dict]) -> tuple:
    title = f"[Pricing Radar] Monitoring failure — {run['scan_id']}"
    lines = ["## Monitoring run needs attention", "", f"Run `{run['scan_id']}` ({run.get('mode')}) finished with status **{run['status']}**.",
             f"Sources attempted: {run.get('attempted_sources')}, successful: {run.get('successful_sources')}.", "",
             "| Provider | Source | Failure | Detail |", "|---|---|---|---|"]
    for f in failures:
        lines.append(f"| {f['provider_id']} | [{f['source_id']}]({f['url']}) | {f['kind']} | {f.get('message', '')[:120]} |")
    if run.get("error"):
        lines += ["", "### Pipeline error", f"```\n{run['error'][:1500]}\n```"]
    lines += ["", "Last successful observations were preserved; no pricing change was inferred from these failures."]
    return title, "\n".join(lines), f"Pricing Radar monitoring failure: {run['scan_id']} ({len(failures)} source issues)"
