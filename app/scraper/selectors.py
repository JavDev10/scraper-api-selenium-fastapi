"""Selectores CSS y URLs de cada sitio: el ÚNICO lugar con conocimiento del HTML.

Cuando un sitio cambia su estructura, el job falla con un SelectorNotFoundError que
nombra el selector roto; se corrige aquí y no hay que tocar nada más.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class BooksSelectors:
    start_url: str = "https://books.toscrape.com/"
    item: str = "article.product_pod"
    # El texto del <a> viene truncado ("A Light in the ..."); el título completo
    # está en su atributo "title".
    title_link: str = "h3 > a"
    price: str = "p.price_color"
    availability: str = "p.availability"
    # El rating es una clase CSS: <p class="star-rating Three">
    rating: str = "p.star-rating"
    image: str = "div.image_container img"
    next_page: str = "li.next > a"


@dataclass(frozen=True)
class QuotesSelectors:
    # Versión /js/: las citas NO están en el HTML, las genera JavaScript al cargar.
    start_url: str = "https://quotes.toscrape.com/js/"
    item: str = "div.quote"
    text: str = "span.text"
    author: str = "small.author"
    tags: str = "div.tags a.tag"  # opcional: algunas citas no tienen tags
    next_page: str = "li.next > a"


BOOKS = BooksSelectors()
QUOTES = QuotesSelectors()
