"""Tablas de la base de datos (SQLAlchemy 2.0, estilo tipado)."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, DateTime, Dialect, Numeric, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator[datetime]):
    """Guarda en UTC y devuelve fechas con zona horaria.

    SQLite no almacena la zona horaria: sin esto, la API devolvería
    '2026-12-01T01:10:37' y el cliente no sabría si es UTC u hora local.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("Se esperaba un datetime con zona horaria")
        return value.astimezone(UTC) if value is not None else None

    def process_result_value(self, value: Any, dialect: Dialect) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value


class Base(DeclarativeBase):
    pass


class BookRecord(Base):
    __tablename__ = "books"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Clave natural: la URL del producto identifica al libro en el sitio.
    # Es la columna del upsert (re-scrapear actualiza, no duplica).
    product_url: Mapped[str] = mapped_column(String(500), unique=True)
    title: Mapped[str] = mapped_column(String(500))
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), index=True)
    currency: Mapped[str] = mapped_column(String(3))
    rating: Mapped[int]
    in_stock: Mapped[bool] = mapped_column(index=True)
    availability: Mapped[str] = mapped_column(String(100))
    image_url: Mapped[str] = mapped_column(String(500))
    # Fechas en UTC.
    first_seen_at: Mapped[datetime] = mapped_column(UTCDateTime)
    last_scraped_at: Mapped[datetime] = mapped_column(UTCDateTime)


class QuoteRecord(Base):
    __tablename__ = "quotes"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Hash de autor + texto: identifica la cita sin indexar un texto largo.
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    text: Mapped[str] = mapped_column(Text)
    author: Mapped[str] = mapped_column(String(200), index=True)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    first_seen_at: Mapped[datetime] = mapped_column(UTCDateTime)
    last_scraped_at: Mapped[datetime] = mapped_column(UTCDateTime)
