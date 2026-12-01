"""Scraping "educado": respetar robots.txt y no saturar el sitio."""

import logging
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

logger = logging.getLogger(__name__)


class RobotsChecker:
    """Descarga y cachea el robots.txt de cada dominio.

    Comportamiento ante errores según el estándar (RFC 9309):
    - 404/410 (no existe): todo permitido.
    - 401/403: todo prohibido.
    - 5xx o error de red: se asume todo prohibido (no sabemos qué permite el sitio).
    """

    def __init__(self, user_agent: str, timeout: float = 10.0) -> None:
        self.user_agent = user_agent
        self.timeout = timeout
        self._parsers: dict[str, RobotFileParser] = {}

    def _parser_for(self, url: str) -> RobotFileParser:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._parsers:
            self._parsers[origin] = self._fetch(f"{origin}/robots.txt")
        return self._parsers[origin]

    def _fetch(self, robots_url: str) -> RobotFileParser:
        parser = RobotFileParser(robots_url)
        request = urllib.request.Request(robots_url, headers={"User-Agent": self.user_agent})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                parser.parse(response.read().decode("utf-8", errors="replace").splitlines())
                logger.info("robots.txt leído desde %s", robots_url)
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                parser.disallow_all = True
                logger.warning("robots.txt devolvió %d: todo prohibido", exc.code)
            elif 400 <= exc.code < 500:
                parser.allow_all = True
                logger.info("%s no existe (%d): todo permitido", robots_url, exc.code)
            else:
                parser.disallow_all = True
                logger.warning("robots.txt devolvió %d: se asume todo prohibido", exc.code)
        except (urllib.error.URLError, TimeoutError) as exc:
            parser.disallow_all = True
            logger.warning("No se pudo leer %s (%s): se asume todo prohibido", robots_url, exc)
        return parser

    def is_allowed(self, url: str) -> bool:
        return self._parser_for(url).can_fetch(self.user_agent, url)

    def crawl_delay(self, url: str) -> float | None:
        delay = self._parser_for(url).crawl_delay(self.user_agent)
        return float(delay) if delay is not None else None


class Throttle:
    """Garantiza un mínimo de `delay` segundos entre requests consecutivos."""

    def __init__(
        self,
        delay: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.delay = delay
        self._clock = clock
        self._sleep = sleep
        self._last: float | None = None

    def wait(self, min_delay: float | None = None) -> None:
        """Duerme lo necesario. `min_delay` permite imponer un Crawl-delay mayor."""
        delay = max(self.delay, min_delay or 0.0)
        if self._last is not None:
            remaining = delay - (self._clock() - self._last)
            if remaining > 0:
                self._sleep(remaining)
        self._last = self._clock()
