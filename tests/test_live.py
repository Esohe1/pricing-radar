"""Live retrieval against official sources (opt-in: pytest -m live). Asserts that every
source either parses successfully or fails with a recorded, non-bypassed reason."""
import pytest

from radar import config
from radar.collectors import get_collector
from radar.pipeline import live_fetcher

pytestmark = pytest.mark.live


@pytest.mark.parametrize("pid", [p["id"] for p in config.providers()])
def test_live_provider(pid):
    r = get_collector(config.provider_map()[pid]).collect(live_fetcher(), scan_id="live-test")
    for f in r["failures"]:
        assert f["kind"] in ("blocked_by_bot_protection", "access_restricted", "robots_disallowed", "timeout", "network", "http_error"), f
    if pid != "monnify":
        assert r["observations"], f"{pid}: no observations retrieved"
