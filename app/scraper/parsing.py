"""Normalización de textos crudos -> datos tipados.

Funciones puras: no saben nada de Selenium, así que se testean sin navegador.
"""

import re
from decimal import Decimal, InvalidOperation

from app.scraper.exceptions import ParseError

_CURRENCIES = {"£": "GBP", "$": "USD", "€": "EUR"}
_PRICE_RE = re.compile(r"(?P<symbol>[£$€])\s*(?P<amount>\d+(?:\.\d{1,2})?)")
_RATINGS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


def parse_price(raw: str) -> tuple[Decimal, str]:
    """'£51.77' -> (Decimal('51.77'), 'GBP')."""
    match = _PRICE_RE.search(raw)
    if not match:
        raise ParseError(f"Precio con formato inesperado: {raw!r}")
    try:
        amount = Decimal(match["amount"])
    except InvalidOperation as exc:  # pragma: no cover - el regex ya lo garantiza
        raise ParseError(f"Monto inválido: {raw!r}") from exc
    return amount, _CURRENCIES[match["symbol"]]


def parse_rating(css_class: str) -> int:
    """'star-rating Three' -> 3."""
    for token in css_class.lower().split():
        if token in _RATINGS:
            return _RATINGS[token]
    raise ParseError(f"Rating con formato inesperado: {css_class!r}")


def parse_availability(raw: str) -> tuple[bool, str]:
    """'  In stock  ' -> (True, 'In stock')."""
    text = " ".join(raw.split())
    if not text:
        raise ParseError("Disponibilidad vacía")
    lowered = text.lower()
    in_stock = "in stock" in lowered and "out of stock" not in lowered
    return in_stock, text


def clean_quote_text(raw: str) -> str:
    """Quita las comillas tipográficas que envuelven cada cita."""
    text = raw.strip().strip('“”"').strip()
    if not text:
        raise ParseError("Texto de cita vacío")
    return text
