"""Scraper de https://books.toscrape.com."""

from urllib.parse import urljoin

from app.scraper.base import BaseScraper, SearchContext, find_all, find_one, required_attr
from app.scraper.items import Book
from app.scraper.parsing import parse_availability, parse_price, parse_rating
from app.scraper.selectors import BOOKS


class BooksScraper(BaseScraper[Book]):
    source = "books"
    start_url = BOOKS.start_url
    item_selector = BOOKS.item
    next_page_selector = BOOKS.next_page

    def parse_page(self, context: SearchContext, page_url: str) -> list[Book]:
        return parse_books(context, page_url)


def parse_books(context: SearchContext, page_url: str) -> list[Book]:
    """Extrae todos los libros de una página de listado ya renderizada.

    Es una función (no un método) para poder testearla con HTML de fixtures sin
    instanciar el scraper completo.
    """
    books: list[Book] = []
    for article in find_all(context, BOOKS.item, page_url):
        link = find_one(article, BOOKS.title_link, page_url)
        title = required_attr(link, "title", BOOKS.title_link, page_url)
        href = required_attr(link, "href", BOOKS.title_link, page_url)

        price, currency = parse_price(find_one(article, BOOKS.price, page_url).text)

        # .text solo devuelve texto visible; textContent incluye todo el nodo.
        availability_el = find_one(article, BOOKS.availability, page_url)
        in_stock, availability = parse_availability(
            availability_el.get_property("textContent") or ""
        )

        rating_el = find_one(article, BOOKS.rating, page_url)
        rating = parse_rating(required_attr(rating_el, "class", BOOKS.rating, page_url))

        image_el = find_one(article, BOOKS.image, page_url)
        image_src = required_attr(image_el, "src", BOOKS.image, page_url)

        books.append(
            Book(
                title=title.strip(),
                price=price,
                currency=currency,
                rating=rating,
                in_stock=in_stock,
                availability=availability,
                product_url=urljoin(page_url, href),
                image_url=urljoin(page_url, image_src),
            )
        )
    return books
