"""Browser tests with Playwright: rendering, navigation, filters, simulator, CSV export,
mobile layout and the JavaScript fee engine. The site is served under a sub-path
(/pricing-radar/) to mirror GitHub Pages project sites."""
import functools
import http.server
import json
import shutil
import socketserver
import threading
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e
pw = pytest.importorskip("playwright.sync_api")

ROOT = Path(__file__).resolve().parents[2]
VEC = json.loads((ROOT / "tests" / "fixtures" / "fee_vectors.json").read_text())
ROUTES = ["", "profiles/interswitch", "profiles/monnify", "profiles/bachs", "compare", "simulator", "intelligence", "history",
          "alerts/changes", "alerts/discrepancies", "alerts/failures", "alerts/test", "briefs", "health", "methodology", "about"]


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    from radar.pipeline import fixture_fetcher, run_daily, run_weekly
    from radar.publish import build_site
    tmp = tmp_path_factory.mktemp("e2e")
    data = tmp / "data"
    for sub in ("baselines", "manual"):
        shutil.copytree(ROOT / "data" / sub, data / sub)
    run_daily(data_dir=data, fetcher=fixture_fetcher(ROOT / "tests" / "fixtures" / "sources"), mode="fixture", send_alerts=False, now="2026-04-06T07:15:00Z")
    run_weekly(data_dir=data, now="2026-04-06T07:35:00Z", send_alerts=False)
    serve = tmp / "serve"
    build_site(serve / "pricing-radar", site_url="http://127.0.0.1/pricing-radar/", data_dir=data, now="2026-04-06T08:00:00Z")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(serve))
    handler.log_message = lambda *a: None
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/pricing-radar/"
    httpd.shutdown()


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def page(browser):
    ctx = browser.new_context(viewport={"width": 1366, "height": 900}, accept_downloads=True)
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and pg.errors.append(m.text))
    yield pg
    ctx.close()


def test_all_routes_render_without_errors(page, base_url):
    page.goto(base_url)
    page.wait_for_selector("text=Local card fee per transaction")
    for r in ROUTES:
        page.goto(base_url + "#/" + r)
        page.wait_for_selector("main h1")
        assert page.locator("main h1").inner_text().strip()
    assert page.errors == []


def test_navigation_and_benchmark(page, base_url):
    page.goto(base_url)
    page.click("nav >> text=Compare Gateways")
    page.wait_for_selector("#cmpTable")
    assert page.locator("nav a[aria-current=page]").inner_text() == "Compare Gateways"
    page.select_option("#benchmark", "paystack")
    page.click("nav >> text=Market Intelligence")
    page.wait_for_selector("text=Benchmark position: Paystack")


def test_compare_filters_and_csv(page, base_url):
    page.goto(base_url + "#/compare")
    page.wait_for_selector("#cmpTable")
    page.click("[data-grp=pricing]")
    rows = page.locator("#cmpTable tbody tr").count()
    page.click("[data-grp=all]")
    assert page.locator("#cmpTable tbody tr").count() > rows
    page.uncheck("[data-sel=seerbit]")
    assert "SeerBit" not in page.inner_text("#cmpTable thead")
    with page.expect_download() as dl:
        page.click("#cmpCsv")
    text = Path(dl.value.path()).read_text()
    assert text.startswith("item,group,") and "Local card" in text


def test_simulator_values_and_exports(page, base_url):
    page.goto(base_url + "#/simulator")
    page.wait_for_selector("#simTable")
    page.fill("[name=amount]", "100000")
    page.fill("[name=count]", "10")
    page.wait_for_timeout(400)
    table = page.inner_text("#simTable")
    assert "₦1,500.00" in table  # Interswitch 1.5% of 100,000
    assert "₦1,600.00" in table  # Paystack 1.5% + 100
    page.fill("[name=amount]", "2499")
    page.wait_for_timeout(400)
    assert "Fixed fee waived" in page.inner_text("#simTable")
    with page.expect_download() as dl:
        page.click("#dlCsv")
    assert "fee_per_txn_NGN" in Path(dl.value.path()).read_text()
    with page.expect_download() as dl:
        page.click("#dlReport")
    assert "## Assumptions" in Path(dl.value.path()).read_text()


def test_simulator_requires_fx_for_mixed_currencies(page, base_url):
    page.goto(base_url + "#/simulator")
    page.wait_for_selector("#simTable")
    page.select_option("[name=repCcy]", "USD")
    page.fill("[name=fx]", "")
    page.wait_for_timeout(400)
    assert "never converts currencies without one" in page.inner_text("main")


def test_js_fee_engine_matches_shared_vectors(page, base_url):
    page.goto(base_url)
    res = page.evaluate("""async (vec) => {
      const m = await import('./assets/js/fees.js');
      return vec.vectors.map((v) => {
        const opts = { txnCurrency: v.txn_currency || 'NGN', fx: v.fx || null, vatMode: v.vat_mode || 'exclude',
          include3ds: !!v.include_3ds, issuerRegion: v.issuer_region || 'non_us', override: v.override || null };
        try { const r = m.computeFee(vec.rules[v.rule], v.amount, opts); return { name: v.name, fee: r.fee, flags: r.flags }; }
        catch (e) { return { name: v.name, fxError: e instanceof m.FxRequired }; }
      });
    }""", VEC)
    for v, r in zip(VEC["vectors"], res):
        if v.get("expect_fx_error"):
            assert r.get("fxError"), v["name"]
            continue
        assert abs(r["fee"] - v["fee"]) < 0.005, (v["name"], r)
        for f in v.get("flags_include", []):
            assert f in r["flags"], (v["name"], f)


def test_history_honest_empty_state_and_test_area(page, base_url):
    page.goto(base_url + "#/history")
    assert "Not enough history to chart yet" in page.inner_text("main")
    page.goto(base_url + "#/alerts/test")
    t = page.inner_text("main")
    assert "TEST AREA" in t and "TEST" in t
    page.goto(base_url + "#/alerts/changes")
    assert "No live pricing alerts" in page.inner_text("main")


def test_mobile_layout_and_navigation(browser, base_url):
    ctx = browser.new_context(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    for r in ["", "simulator", "compare", "profiles/bachs", "health"]:
        pg.goto(base_url + "#/" + r)
        pg.wait_for_selector("main h1")
        assert pg.evaluate("document.documentElement.scrollWidth") <= 376, r
    pg.click("#menuBtn")
    pg.wait_for_selector("#sidebar.open")
    pg.click("#nav >> text=Methodology")
    pg.wait_for_selector("text=How Pricing Radar knows")
    assert not pg.evaluate("document.getElementById('sidebar').classList.contains('open')")
    ctx.close()


def test_theme_toggle_and_keyboard(page, base_url):
    page.goto(base_url)
    page.wait_for_selector("main h1")
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.className") == "skip"
    page.click("#themeToggle")
    assert page.evaluate("document.documentElement.getAttribute('data-theme')") in ("dark", "light")
