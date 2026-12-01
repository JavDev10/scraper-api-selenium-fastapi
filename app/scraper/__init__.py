"""Punto de entrada del scraper: elegir fuente, crear driver, ejecutar."""

from app.config import Settings
from app.scraper.base import BaseScraper, ProgressCallback
from app.scraper.books import BooksScraper
from app.scraper.driver import create_driver
from app.scraper.items import Book, Quote
from app.scraper.quotes import QuotesScraper

# Registro de fuentes disponibles. Agregar un sitio nuevo = una clase + una línea aquí.
SCRAPERS: dict[str, type[BaseScraper[Book]] | type[BaseScraper[Quote]]] = {
    BooksScraper.source: BooksScraper,
    QuotesScraper.source: QuotesScraper,
}


def run_scrape(
    source: str,
    pages: int,
    settings: Settings,
    on_page: ProgressCallback | None = None,
) -> list[Book] | list[Quote]:
    try:
        scraper_cls = SCRAPERS[source]
    except KeyError:
        raise ValueError(f"Fuente desconocida {source!r}. Opciones: {sorted(SCRAPERS)}") from None

    pages = min(pages, settings.max_pages)
    with create_driver(settings) as driver:
        return scraper_cls(driver, settings).scrape(pages, on_page=on_page)


__all__ = ["SCRAPERS", "Book", "Quote", "run_scrape"]
