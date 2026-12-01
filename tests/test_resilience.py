"""Reintentos, pausas entre requests y robots.txt (sin red: todo simulado)."""

import io
import urllib.error

import pytest

from app.scraper import politeness
from app.scraper.politeness import RobotsChecker, Throttle
from app.scraper.retry import retry_call

# --- retry_call ---


class Flaky:
    """Falla las primeras `failures` llamadas y luego devuelve "ok"."""

    def __init__(self, failures: int, exc: type[Exception] = ConnectionError) -> None:
        self.failures = failures
        self.exc = exc
        self.calls = 0

    def __call__(self) -> str:
        self.calls += 1
        if self.calls <= self.failures:
            raise self.exc(f"fallo {self.calls}")
        return "ok"


def test_retry_succeeds_after_transient_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("random.uniform", lambda a, b: 1.0)  # sin jitter: esperas exactas
    sleeps: list[float] = []
    func = Flaky(failures=2)

    result = retry_call(
        func, retry_on=(ConnectionError,), attempts=3, base_delay=1.0, sleep=sleeps.append
    )

    assert result == "ok"
    assert func.calls == 3
    assert sleeps == [1.0, 2.0]  # backoff exponencial


def test_retry_gives_up_and_reraises() -> None:
    func = Flaky(failures=5)
    with pytest.raises(ConnectionError, match="fallo 3"):
        retry_call(func, retry_on=(ConnectionError,), attempts=3, sleep=lambda _: None)
    assert func.calls == 3


def test_retry_does_not_retry_unexpected_errors() -> None:
    func = Flaky(failures=1, exc=ValueError)
    with pytest.raises(ValueError):
        retry_call(func, retry_on=(ConnectionError,), attempts=3, sleep=lambda _: None)
    assert func.calls == 1


def test_retry_delay_is_capped() -> None:
    sleeps: list[float] = []
    func = Flaky(failures=4)
    retry_call(
        func,
        retry_on=(ConnectionError,),
        attempts=5,
        base_delay=10,
        max_delay=15,
        sleep=sleeps.append,
    )
    assert max(sleeps) <= 15 * 1.2


# --- Throttle ---


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def test_throttle_waits_between_requests() -> None:
    clock = FakeClock()
    throttle = Throttle(delay=2.0, clock=clock, sleep=clock.sleep)

    throttle.wait()  # primer request: sin espera
    clock.now += 0.5  # pasaron 0.5s procesando la página
    throttle.wait()

    assert clock.slept == [pytest.approx(1.5)]


def test_throttle_respects_crawl_delay_if_larger() -> None:
    clock = FakeClock()
    throttle = Throttle(delay=1.0, clock=clock, sleep=clock.sleep)
    throttle.wait()
    throttle.wait(min_delay=5.0)
    assert clock.slept == [pytest.approx(5.0)]


# --- robots.txt ---


def fake_urlopen(body: str | None = None, status: int | None = None):
    def _urlopen(request, timeout):
        if status is not None:
            raise urllib.error.HTTPError(request.full_url, status, "error", {}, None)
        return io.BytesIO(body.encode())

    return _urlopen


ROBOTS = """
User-agent: *
Disallow: /admin/
Crawl-delay: 3
"""


def test_robots_rules_are_applied(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(politeness.urllib.request, "urlopen", fake_urlopen(ROBOTS))
    robots = RobotsChecker("TestBot")

    assert robots.is_allowed("https://example.com/catalogue/page-1.html")
    assert not robots.is_allowed("https://example.com/admin/panel")
    assert robots.crawl_delay("https://example.com/") == 3.0


@pytest.mark.parametrize(("status", "allowed"), [(404, True), (403, False), (503, False)])
def test_robots_http_errors_follow_rfc(
    monkeypatch: pytest.MonkeyPatch, status: int, allowed: bool
) -> None:
    monkeypatch.setattr(politeness.urllib.request, "urlopen", fake_urlopen(status=status))
    assert RobotsChecker("TestBot").is_allowed("https://example.com/x") is allowed


def test_robots_is_fetched_once_per_domain(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def counting_urlopen(request, timeout):
        calls.append(request.full_url)
        return io.BytesIO(b"User-agent: *\nAllow: /\n")

    monkeypatch.setattr(politeness.urllib.request, "urlopen", counting_urlopen)
    robots = RobotsChecker("TestBot")
    for page in range(5):
        robots.is_allowed(f"https://example.com/page-{page}.html")

    assert calls == ["https://example.com/robots.txt"]
