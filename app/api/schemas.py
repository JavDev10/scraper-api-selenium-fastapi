"""Contratos de entrada/salida de la API (independientes de las tablas)."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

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


class ScrapeJobCreate(BaseModel):
    source: Literal["books", "quotes"] = Field("books", description="Sitio a scrapear")
    pages: int = Field(1, ge=1, le=50, description="Cantidad máxima de páginas")


class ScrapeJobCreated(BaseModel):
    job_id: str
    status: Literal["queued"]


class ScrapeJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: str
    status: Literal["queued", "running", "finished", "failed"]
    source: str
    pages: int
    pages_processed: int
    items_scraped: int
    items_saved: int | None
    error: str | None
    enqueued_at: datetime | None
    started_at: datetime | None
    ended_at: datetime | None


CheckStatus = Literal["ok", "error"]


class HealthOut(BaseModel):
    status: Literal["ok", "degraded"]
    checks: dict[str, CheckStatus]
