"""Ítems extraídos, independientes de Selenium y de la base de datos."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class Book:
    title: str
    price: Decimal  # Decimal y no float: el dinero no tolera errores de redondeo
    currency: str
    rating: int  # 1 a 5
    in_stock: bool
    availability: str
    product_url: str
    image_url: str


@dataclass(frozen=True, slots=True)
class Quote:
    text: str
    author: str
    tags: tuple[str, ...]
