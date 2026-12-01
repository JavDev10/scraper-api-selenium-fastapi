from decimal import Decimal

import pytest

from app.scraper.exceptions import ParseError
from app.scraper.parsing import (
    clean_quote_text,
    parse_availability,
    parse_price,
    parse_rating,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("£51.77", (Decimal("51.77"), "GBP")),
        ("  £ 10.00 ", (Decimal("10.00"), "GBP")),
        ("$5", (Decimal("5"), "USD")),
        ("€99.9", (Decimal("99.9"), "EUR")),
        ("Â£51.77", (Decimal("51.77"), "GBP")),  # texto mal decodificado: igual funciona
    ],
)
def test_parse_price(raw: str, expected: tuple[Decimal, str]) -> None:
    assert parse_price(raw) == expected


@pytest.mark.parametrize("raw", ["", "gratis", "51.77", "¥100"])
def test_parse_price_invalid_raises(raw: str) -> None:
    with pytest.raises(ParseError, match="Precio"):
        parse_price(raw)


@pytest.mark.parametrize(
    ("css_class", "expected"),
    [("star-rating One", 1), ("star-rating Three", 3), ("star-rating five", 5)],
)
def test_parse_rating(css_class: str, expected: int) -> None:
    assert parse_rating(css_class) == expected


def test_parse_rating_unknown_raises() -> None:
    with pytest.raises(ParseError, match="Rating"):
        parse_rating("star-rating Six")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("\n    In stock\n  ", (True, "In stock")),
        ("In stock (22 available)", (True, "In stock (22 available)")),
        ("Out of stock", (False, "Out of stock")),
    ],
)
def test_parse_availability(raw: str, expected: tuple[bool, str]) -> None:
    assert parse_availability(raw) == expected


def test_parse_availability_empty_raises() -> None:
    with pytest.raises(ParseError):
        parse_availability("   ")


def test_clean_quote_text_strips_curly_quotes() -> None:
    assert clean_quote_text("“Hola mundo.”") == "Hola mundo."


def test_clean_quote_text_empty_raises() -> None:
    with pytest.raises(ParseError):
        clean_quote_text("“”")
