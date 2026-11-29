"""Public export boundary, secret scanning and production build."""
import json
import re
import subprocess

import pytest

from radar import paths
from radar.pipeline import fixture_fetcher, run_daily
from radar.publish import SecretLeak, build_site, scan_for_secrets

FORBIDDEN_KEYS = {"scan_id_internal", "token", "secret", "password", "raw_html", "alerts", "GITHUB_TOKEN"}


@pytest.fixture
def built(data_dir, fixtures_dir, tmp_path):
    run_daily(data_dir=data_dir, fetcher=fixture_fetcher(fixtures_dir), mode="fixture", send_alerts=False, now="2026-03-02T07:15:00Z")
    return build_site(tmp_path / "site", site_url="https://example.github.io/pricing-radar", data_dir=data_dir, now="2026-03-02T08:00:00Z")


def keys(o, acc):
    if isinstance(o, dict):
        for k, v in o.items():
            acc.add(k)
            keys(v, acc)
    elif isinstance(o, list):
        for v in o:
            keys(v, acc)
    return acc


def test_only_allow_listed_files_and_fields(built):
    files = sorted(p.name for p in (built / "data").iterdir())
    assert files == sorted(["meta.json", "providers.json", "pricing.json", "events.json", "discrepancies.json", "failures.json", "runs.json",
                            "insights.json", "history.json", "sources.json", "briefs.json", "daily.json", "test_alerts.json", "severity.json"])
    for f in (built / "data").iterdir():
        assert not (keys(json.loads(f.read_text()), set()) & FORBIDDEN_KEYS), f.name


def test_test_events_quarantined(built):
    events = json.loads((built / "data" / "events.json").read_text())
    assert all(not e.get("test") for e in events)
    t = json.loads((built / "data" / "test_alerts.json").read_text())
    assert t["events"] and all(e["test"] for e in t["events"]) and "TEST" in t["label"]


def test_subpath_meta_and_placeholders(built):
    html = (built / "index.html").read_text()
    assert "%%" not in html
    assert 'content="https://example.github.io/pricing-radar/assets/og-image.png"' in html
    assert 'href="./assets/css/app.css"' in html and 'src="./assets/js/app.js"' in html
    # no absolute-root asset paths that would break under /<repo>/
    assert not re.search(r'(src|href)="/(?!/)', html)
    for js in (built / "assets" / "js").glob("*.js"):
        assert not re.search(r"fetch\(\s*['\"`]/", js.read_text())
    assert (built / ".nojekyll").exists() and (built / "404.html").exists() and (built / "assets" / "og-image.png").exists()


def test_meta_reflects_fixture_mode(built):
    meta = json.loads((built / "data" / "meta.json").read_text())
    assert meta["data_mode"] == "fixture" and meta["provider_count"] == 6
    assert set(meta["providers_priced"]) == {"interswitch", "paystack", "flutterwave", "monnify", "seerbit", "bachs"}


def test_interswitch_public_fees_not_published(built):
    raw = json.loads((built / "data" / "providers.json").read_text())
    provs = {p["id"]: p for p in (raw["providers"] if isinstance(raw, dict) else raw)}
    isw = provs["interswitch"]
    assert isw["baseline"] and not [o for o in isw["observations"] if o["category"] in ("collection_fee", "collection_surcharge", "payout_fee", "tax", "settlement")]
    assert not [d for d in json.loads((built / "data" / "discrepancies.json").read_text()) if d["provider_id"] == "interswitch"]
    hist = json.loads((built / "data" / "history.json").read_text())
    assert not [h for h in (hist.get("series", hist) if isinstance(hist, dict) else hist) if isinstance(h, dict) and h.get("provider_id") == "interswitch"]


def test_secret_scanner_blocks_leaks():
    samples = ["ghp_" + "a" * 36, "https://hooks.slack" + ".com/services/T000/B000/XXX", "-----BEGIN RSA " + "PRIVATE KEY-----", "sk_" + "live_abcdefghijkl"]
    for s in samples:
        with pytest.raises(SecretLeak):
            scan_for_secrets(s)
    scan_for_secrets('{"text": "1.5% capped at NGN 2,000"}')


def test_repository_contains_no_secrets():
    out = subprocess.run(["git", "ls-files"], cwd=paths.ROOT, capture_output=True, text=True)
    files = out.stdout.split() if out.returncode == 0 and out.stdout else [str(p.relative_to(paths.ROOT)) for p in paths.ROOT.rglob("*")
                                                                          if p.is_file() and not any(x in p.parts for x in (".venv", "_site", ".git", "node_modules"))]
    for f in files:
        p = paths.ROOT / f
        if p.suffix in (".png", ".jpg", ".ico") or not p.is_file():
            continue
        scan_for_secrets(p.read_text(encoding="utf-8", errors="ignore"))
