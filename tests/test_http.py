"""Retrieval behaviour: retries, timeouts, bot walls, robots.txt, encoding."""
from radar.http import Fetcher


class Resp:
    def __init__(self, status, text="", headers=None):
        self.status_code, self.text, self.headers, self.url = status, text, headers or {"content-type": "text/html; charset=utf-8"}, "https://x"
        self.encoding = "utf-8"


class Session:
    def __init__(self, script, robots="User-agent: *\nAllow: /\n"):
        self.script, self.calls, self.robots, self.headers = list(script), [], robots, {}

    def get(self, url, **kw):
        if url.endswith("/robots.txt"):
            return Resp(200, self.robots)
        self.calls.append(url)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def fetcher(session):
    return Fetcher(user_agent="PricingRadarTest", retries=2, backoff=0, min_interval=0, sleep=lambda s: None, session=session)


def test_retries_on_server_error_then_succeeds():
    s = Session([Resp(503), Resp(200, "<html>ok</html>")])
    r = fetcher(s).get("https://example.com/p")
    assert r.ok and r.attempts == 2 and len(s.calls) == 2


def test_gives_up_after_bounded_retries():
    s = Session([Resp(500), Resp(500), Resp(500), Resp(200, "never")])
    r = fetcher(s).get("https://example.com/p")
    assert not r.ok and r.error_kind == "http_error" and len(s.calls) == 3


def test_timeout_recorded():
    class Timeout(Exception):
        pass
    s = Session([Timeout("read timed out")] * 3)
    r = fetcher(s).get("https://example.com/p")
    assert not r.ok and r.error_kind == "timeout"


def test_bot_challenge_is_not_retried_or_bypassed():
    page = '<html><head><title>Just a moment...</title></head><body><script src="/cdn-cgi/challenge-platform/x"></script></body></html>'
    s = Session([Resp(403, page), Resp(200, "should never be requested")])
    r = fetcher(s).get("https://example.com/pricing")
    assert not r.ok and r.error_kind == "blocked_by_bot_protection" and len(s.calls) == 1


def test_robots_disallow_respected():
    s = Session([Resp(200, "x")], robots="User-agent: *\nDisallow: /private\n")
    r = fetcher(s).get("https://example.com/private/page")
    assert not r.ok and r.error_kind == "robots_disallowed" and s.calls == []


def test_missing_charset_defaults_to_utf8():
    class R(Resp):
        @property
        def text(self):
            return "₦2,000" if self.encoding == "utf-8" else "â¦2,000"

        @text.setter
        def text(self, v):
            pass
    resp = R(200, headers={"content-type": "text/html"})
    resp.encoding = "ISO-8859-1"
    r = fetcher(Session([resp])).get("https://example.com/p")
    assert "₦" in r.text
