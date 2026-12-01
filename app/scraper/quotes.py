"""Scraper de https://quotes.toscrape.com/js/ (contenido generado con JavaScript).

Con requests + BeautifulSoup este sitio devuelve CERO citas, porque el HTML que envía
el servidor solo trae un <script>. Selenium ejecuta ese JavaScript como un navegador
real y por eso sí ve las citas.
"""

from selenium.webdriver.common.by import By

from app.scraper.base import BaseScraper, SearchContext, find_all, find_one
from app.scraper.items import Quote
from app.scraper.parsing import clean_quote_text
from app.scraper.selectors import QUOTES


class QuotesScraper(BaseScraper[Quote]):
    source = "quotes"
    start_url = QUOTES.start_url
    item_selector = QUOTES.item
    next_page_selector = QUOTES.next_page

    def parse_page(self, context: SearchContext, page_url: str) -> list[Quote]:
        return parse_quotes(context, page_url)


def parse_quotes(context: SearchContext, page_url: str) -> list[Quote]:
    quotes: list[Quote] = []
    for block in find_all(context, QUOTES.item, page_url):
        text = clean_quote_text(find_one(block, QUOTES.text, page_url).text)
        author = find_one(block, QUOTES.author, page_url).text.strip()
        # Tags opcionales: find_elements (sin validar) porque una cita puede no tener.
        tags = tuple(
            t.text.strip() for t in block.find_elements(By.CSS_SELECTOR, QUOTES.tags) if t.text
        )
        quotes.append(Quote(text=text, author=author, tags=tags))
    return quotes
