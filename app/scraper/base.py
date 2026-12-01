"""Lógica común a todos los scrapers: navegar, esperar, paginar, reintentar."""

import logging
from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import ClassVar
from urllib.parse import urljoin

from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

from app.config import Settings
from app.scraper.exceptions import (
    PageLoadError,
    RobotsDisallowedError,
    ScraperError,
    SelectorNotFoundError,
)
from app.scraper.politeness import RobotsChecker, Throttle
from app.scraper.retry import retry_call

logger = logging.getLogger(__name__)

# Firma del callback de progreso: (páginas procesadas, ítems acumulados).
ProgressCallback = Callable[[int, int], None]

# Algo donde se pueden buscar elementos: el driver completo o un WebElement.
SearchContext = WebDriver | WebElement


def find_all(context: SearchContext, selector: str, url: str) -> list[WebElement]:
    """Como find_elements, pero una lista vacía es un error explícito."""
    elements = context.find_elements(By.CSS_SELECTOR, selector)
    if not elements:
        raise SelectorNotFoundError(selector, url)
    return elements


def find_one(context: SearchContext, selector: str, url: str) -> WebElement:
    return find_all(context, selector, url)[0]


def required_attr(element: WebElement, name: str, selector: str, url: str) -> str:
    """Atributo tal cual está en el HTML (get_dom_attribute no lo resuelve ni lo altera)."""
    value = element.get_dom_attribute(name)
    if not value:
        raise SelectorNotFoundError(f"{selector}[{name}]", url)
    return value


class BaseScraper[T](ABC):
    """Recorre páginas siguiendo el link "next" y extrae ítems de cada una.

    Las subclases solo definen: URL inicial, selector de ítems, selector del link
    "siguiente" y cómo convertir la página en ítems (parse_page).
    """

    source: ClassVar[str]
    start_url: ClassVar[str]
    item_selector: ClassVar[str]
    next_page_selector: ClassVar[str]

    def __init__(
        self,
        driver: WebDriver,
        settings: Settings,
        robots: RobotsChecker | None = None,
        throttle: Throttle | None = None,
    ) -> None:
        self.driver = driver
        self.settings = settings
        self.robots = robots or RobotsChecker(settings.bot_name)
        self.throttle = throttle or Throttle(settings.scrape_delay_seconds)

    # --- A implementar por cada sitio ---

    @abstractmethod
    def parse_page(self, context: SearchContext, page_url: str) -> list[T]:
        """Extrae los ítems de la página ya cargada."""

    # --- Flujo común ---

    def scrape(self, max_pages: int, on_page: ProgressCallback | None = None) -> list[T]:
        logger.info("Inicio scraping de %r (máx. %d páginas)", self.source, max_pages)
        items: list[T] = []
        url: str | None = self.start_url
        pages_done = 0

        while url and pages_done < max_pages:
            self.open(url)
            page_items = self.parse_page(self.driver, url)
            items.extend(page_items)
            pages_done += 1
            logger.info(
                "Página %d procesada: %d ítems (total %d) - %s",
                pages_done,
                len(page_items),
                len(items),
                url,
            )
            if on_page:
                on_page(pages_done, len(items))
            url = self.next_page_url(url)

        if not items:
            # Defensa extra: nunca devolvemos un resultado vacío como si fuera un éxito.
            raise ScraperError(f"El scraping de {self.source!r} no extrajo ningún ítem")

        logger.info("Fin scraping de %r: %d páginas, %d ítems", self.source, pages_done, len(items))
        return items

    def open(self, url: str) -> None:
        """Carga `url` y espera a que aparezcan los ítems, con reintentos y backoff."""
        if not self.robots.is_allowed(url):
            raise RobotsDisallowedError(url)
        self.throttle.wait(self.robots.crawl_delay(url))

        try:
            retry_call(
                lambda: self._load_and_wait(url),
                retry_on=(PageLoadError, TimeoutException),
                attempts=self.settings.max_retries,
                base_delay=self.settings.retry_backoff_seconds,
                description=f"Carga de {url}",
            )
        except TimeoutException as exc:
            # La página cargó pero los ítems nunca aparecieron: o el sitio cambió,
            # o la URL no es la esperada (p. ej. una página de error).
            raise SelectorNotFoundError(self.item_selector, url, self.driver.title) from exc

    def _load_and_wait(self, url: str) -> None:
        try:
            self.driver.get(url)
        except WebDriverException as exc:
            reason = (exc.msg or type(exc).__name__).splitlines()[0]
            raise PageLoadError(url, reason) from exc

        # Espera explícita: clave en sitios con JavaScript, donde el contenido aparece
        # DESPUÉS de que el navegador termina de cargar el HTML.
        timeout = self.settings.element_wait_timeout
        WebDriverWait(self.driver, timeout).until(
            ec.presence_of_element_located((By.CSS_SELECTOR, self.item_selector)),
            message=f"{self.item_selector!r} no apareció en {timeout:g}s",
        )

    def next_page_url(self, current_url: str) -> str | None:
        links = self.driver.find_elements(By.CSS_SELECTOR, self.next_page_selector)
        if not links:
            logger.info("No hay más páginas después de %s", current_url)
            return None
        href = links[0].get_dom_attribute("href")
        return urljoin(current_url, href) if href else None
