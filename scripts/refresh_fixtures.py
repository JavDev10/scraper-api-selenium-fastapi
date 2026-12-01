"""Regenera los fixtures HTML de los tests con el DOM ya renderizado por Chrome.

    python -m scripts.refresh_fixtures

Útil cuando un sitio cambia: se actualizan los fixtures y los selectores, y los tests
confirman que el parseo vuelve a funcionar. Se eliminan los <script> para que el
fixture sea HTML estático (sin red ni JavaScript al abrirlo en los tests).
"""

from pathlib import Path

from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

from app.config import get_settings
from app.scraper.driver import create_driver
from app.scraper.selectors import BOOKS, QUOTES

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"

PAGES = {
    "books_page1.html": (BOOKS.start_url, BOOKS.item),
    "quotes_js_page1.html": (QUOTES.start_url, QUOTES.item),
}


def main() -> None:
    FIXTURES.mkdir(parents=True, exist_ok=True)
    settings = get_settings()
    with create_driver(settings) as driver:
        for filename, (url, wait_for) in PAGES.items():
            driver.get(url)
            WebDriverWait(driver, settings.element_wait_timeout).until(
                ec.presence_of_element_located((By.CSS_SELECTOR, wait_for))
            )
            driver.execute_script("document.querySelectorAll('script').forEach(s => s.remove())")
            html = driver.execute_script("return document.documentElement.outerHTML")
            (FIXTURES / filename).write_text(f"<!DOCTYPE html>\n{html}\n", encoding="utf-8")
            print(f"Guardado {filename} desde {url}")


if __name__ == "__main__":
    main()
