"""GitHub Actions workflow syntax and safety properties."""
from pathlib import Path

import pytest
import yaml

WF = Path(__file__).resolve().parent.parent / ".github" / "workflows"


def load(name):
    d = yaml.safe_load((WF / name).read_text())
    d["on"] = d.pop(True, d.get("on"))  # YAML 1.1 parses `on:` as boolean True
    return d


@pytest.mark.parametrize("name", sorted(p.name for p in WF.glob("*.yml")))
def test_valid_yaml_with_minimal_default_permissions(name):
    d = load(name)
    assert d["jobs"] and d["on"]
    assert d["permissions"] == {"contents": "read"}, "workflow-level permissions must be read-only"
    for job in d["jobs"].values():
        assert "runs-on" in job and job.get("steps")
        for step in job["steps"]:
            if "uses" in step:
                assert "@" in step["uses"], "actions must be pinned to a version"


def test_daily_monitor_schedule_and_pipeline():
    d = load("monitor.yml")
    assert d["on"]["schedule"][0]["cron"] == "15 7 * * *"
    assert "workflow_dispatch" in d["on"]
    assert d["concurrency"] == {"group": "pricing-radar-data", "cancel-in-progress": False}
    steps = " ".join(str(s.get("run", "")) + str(s.get("uses", "")) for s in d["jobs"]["monitor"]["steps"])
    for needle in ("pip install", "pytest", "radar daily", "git push", "radar build-site", "upload-pages-artifact"):
        assert needle in steps
    assert d["jobs"]["monitor"]["permissions"] == {"contents": "write", "issues": "write"}
    dep = d["jobs"]["deploy"]
    assert dep["needs"] == "monitor" and dep["permissions"] == {"pages": "write", "id-token": "write"}
    assert "deploy-pages" in dep["steps"][0]["uses"]


def test_weekly_brief_schedule():
    d = load("weekly-brief.yml")
    assert d["on"]["schedule"][0]["cron"] == "35 7 * * 1"
    assert d["concurrency"]["group"] == "pricing-radar-data"


def test_test_alert_is_manual_and_cannot_write_data():
    d = load("test-alert.yml")
    assert list(d["on"].keys()) == ["workflow_dispatch"]
    perms = d["jobs"]["test-alert"]["permissions"]
    assert perms["contents"] == "read" and perms["issues"] == "write"
    runs = " ".join(str(s.get("run", "")) for s in d["jobs"]["test-alert"]["steps"])
    assert "radar test-alert" in runs and "git push" not in runs and "git diff --exit-code -- data" in runs


def test_ci_runs_browser_tests():
    runs = " ".join(str(s.get("run", "")) for s in load("ci.yml")["jobs"]["test"]["steps"])
    assert "playwright install" in runs and "-m e2e" in runs


def test_secrets_only_referenced_never_inlined():
    for p in WF.glob("*.yml"):
        t = p.read_text()
        assert "ghp_" not in t and "hooks.slack" not in t
        for line in t.splitlines():
            if "RADAR_WEBHOOK_URL:" in line or "GITHUB_TOKEN:" in line or "GH_TOKEN:" in line:
                assert "${{ secrets." in line
