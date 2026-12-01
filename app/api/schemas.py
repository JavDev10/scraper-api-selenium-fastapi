"""Contratos de entrada/salida de la API (independientes de las tablas)."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, PlainSerializer

# Decimal exacto en Python; número (no string) en el JSON de respuesta.
Money = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]


class BookOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    price: Money
    currency: str
    rating: int
    in_stock: bool
    availability: str
    product_url: str
    image_url: str
    last_scraped_at: datetime


class BookPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[BookOut]


class QuoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str
    author: str
    tags: list[str]
    last_scraped_at: datetime


class QuotePage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[QuoteOut]


CheckStatus = Literal["ok", "error"]


class HealthOut(BaseModel):
    status: Literal["ok", "degraded"]
    checks: dict[str, CheckStatus]
