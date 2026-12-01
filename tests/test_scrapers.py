"""Extracción con Selenium sobre HTML guardado en tests/fixtures (sin internet).

Chrome headless abre los fixtures con file://. Para simular que "el sitio cambió",
se modifica el DOM con JavaScript dentro del test.
"""

from collections.abc import Callable
from decimal import Decimal

import pytest
from selenium.webdriver.remote.webdriver import WebDriver

from app.config import Settings
from app.scraper.books import BooksScraper, parse_books
from app.scraper.exceptions import SelectorNotFoundError
from app.scraper.politeness import Throttle
from app.scraper.quotes import parse_quotes
from tests.conftest import FIXTURES_DIR

pytestmark = pytest.mark.selenium

BOOKS_URL = "https://books.toscrape.com/"
QUOTES_URL = "https://quotes.toscrape.com/js/"

LoadFixture = Callable[[str], WebDriver]


# --- books.toscrape.com ---


def test_parse_books_extracts_all_items(load_fixture: LoadFixture) -> None:
    books = parse_books(load_fixture("books_page1.html"), BOOKS_URL)

    assert len(books) == 20
    first = books[0]
    assert first.title == "A Light in the Attic"  # título completo, no el truncado
    assert first.price == Decimal("51.77")
    assert first.currency == "GBP"
    assert first.rating == 3
    assert first.in_stock is True
    assert first.availability == "In stock"
    assert first.product_url == (
        "https://books.toscrape.com/catalogue/a-light-in-the-attic_1000/index.html"
    )
    assert first.image_url.startswith("https://books.toscrape.com/media/cache/")


def test_parse_books_all_fields_valid(load_fixture: LoadFixture) -> None:
    books = parse_books(load_fixture("books_page1.html"), BOOKS_URL)
    assert all(b.price > 0 and 1 <= b.rating <= 5 and b.title for b in books)
    assert len({b.product_url for b in books}) == 20  # sin duplicados


def test_books_fail_explicitly_when_site_changes(load_fixture: LoadFixture) -> None:
    driver = load_fixture("books_page1.html")
    # Simulamos un rediseño: el sitio renombra la clase de los productos.
    driver.execute_script(
        "document.querySelectorAll('article.product_pod')"
        ".forEach(a => a.className = 'product-card')"
    )
    with pytest.raises(SelectorNotFoundError, match=r"article\.product_pod"):
        parse_books(driver, BOOKS_URL)


def test_books_fail_when_a_required_field_disappears(load_fixture: LoadFixture) -> None:
    driver = load_fixture("books_page1.html")
    driver.execute_script("document.querySelectorAll('p.price_color').forEach(p => p.remove())")
    with pytest.raises(SelectorNotFoundError, match=r"p\.price_color"):
        parse_books(driver, BOOKS_URL)


# --- quotes.toscrape.com/js ---


def test_parse_quotes_extracts_rendered_content(load_fixture: LoadFixture) -> None:
    quotes = parse_quotes(load_fixture("quotes_js_page1.html"), QUOTES_URL)

    assert len(quotes) == 10
    assert quotes[0].author == "Albert Einstein"
    assert quotes[0].text.startswith("The world as we have created it")
    assert not quotes[0].text.startswith("“")  # comillas tipográficas removidas
    assert quotes[0].tags == ("change", "deep-thoughts", "thinking", "world")


def test_quotes_without_tags_are_valid(load_fixture: LoadFixture) -> None:
    driver = load_fixture("quotes_js_page1.html")
    driver.execute_script("document.querySelectorAll('div.tags').forEach(t => t.remove())")
    quotes = parse_quotes(driver, QUOTES_URL)
    assert len(quotes) == 10
    assert all(q.tags == () for q in quotes)


# --- Flujo completo del scraper (navegación + espera + reintentos) ---


class AllowAllRobots:
    def is_allowed(self, url: str) -> bool:
        return True

    def crawl_delay(self, url: str) -> None:
        return None


def make_scraper(chrome: WebDriver, start_url: str, **settings: float) -> BooksScraper:
    class FixtureBooksScraper(BooksScraper):
        pass

    FixtureBooksScraper.start_url = start_url
    config = Settings(scrape_delay_seconds=0, retry_backoff_seconds=0.01, **settings)
    return FixtureBooksScraper(chrome, config, robots=AllowAllRobots(), throttle=Throttle(0))


def test_scrape_reports_progress(chrome: WebDriver) -> None:
    scraper = make_scraper(chrome, (FIXTURES_DIR / "books_page1.html").as_uri())
    progress: list[tuple[int, int]] = []

    books = scraper.scrape(max_pages=1, on_page=lambda p, n: progress.append((p, n)))

    assert len(books) == 20
    assert progress == [(1, 20)]


def test_scrape_fails_with_explicit_message_after_retries(chrome: WebDriver) -> None:
    # Una página que carga bien pero no tiene libros (como si cambiara el sitio).
    empty_page = "data:text/html,<html><head><title>Rediseño</title></head><body></body></html>"
    scraper = make_scraper(chrome, empty_page, element_wait_timeout=0.3, max_retries=2)

    with pytest.raises(SelectorNotFoundError) as exc_info:
        scraper.scrape(max_pages=1)

    message = str(exc_info.value)
    assert "article.product_pod" in message
    assert "Rediseño" in message  # incluye el título para diagnosticar rápido
