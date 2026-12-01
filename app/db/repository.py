"""Acceso a datos: guardar ítems scrapeados y consultarlos.

Toda la SQL vive aquí; la API y el worker solo llaman funciones con nombres claros.
"""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import BookRecord, QuoteRecord
from app.scraper.items import Book, Quote


def _dialect_insert(session: Session) -> Any:
    """INSERT ... ON CONFLICT existe en SQLite y PostgreSQL, pero cada uno con su import."""
    dialect = session.get_bind().dialect.name
    if dialect == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    elif dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:  # pragma: no cover
        raise NotImplementedError(f"Upsert no soportado para {dialect!r}")
    return insert


def upsert_books(session: Session, books: Sequence[Book]) -> int:
    """Inserta o actualiza libros por product_url. Devuelve cuántos se procesaron.

    El upsert es atómico en la base (no "leer y luego escribir"), así que dos jobs
    guardando el mismo libro a la vez no generan duplicados ni errores.
    """
    if not books:
        return 0
    now = datetime.now(UTC)
    # Deduplicar por URL dentro del lote: ON CONFLICT no admite la misma clave dos veces.
    rows = {
        b.product_url: {
            "product_url": b.product_url,
            "title": b.title,
            "price": b.price,
            "currency": b.currency,
            "rating": b.rating,
            "in_stock": b.in_stock,
            "availability": b.availability,
            "image_url": b.image_url,
            "first_seen_at": now,
            "last_scraped_at": now,
        }
        for b in books
    }
    insert = _dialect_insert(session)
    stmt = insert(BookRecord).values(list(rows.values()))
    updatable = ("title", "price", "currency", "rating", "in_stock", "availability", "image_url")
    stmt = stmt.on_conflict_do_update(
        index_elements=[BookRecord.product_url],
        # first_seen_at NO se actualiza: conserva cuándo vimos el libro por primera vez.
        set_={col: stmt.excluded[col] for col in (*updatable, "last_scraped_at")},
    )
    session.execute(stmt)
    return len(rows)


def quote_fingerprint(author: str, text: str) -> str:
    return hashlib.sha256(f"{author}\n{text}".encode()).hexdigest()


def upsert_quotes(session: Session, quotes: Sequence[Quote]) -> int:
    if not quotes:
        return 0
    now = datetime.now(UTC)
    rows = {
        (fp := quote_fingerprint(q.author, q.text)): {
            "fingerprint": fp,
            "text": q.text,
            "author": q.author,
            "tags": list(q.tags),
            "first_seen_at": now,
            "last_scraped_at": now,
        }
        for q in quotes
    }
    insert = _dialect_insert(session)
    stmt = insert(QuoteRecord).values(list(rows.values()))
    stmt = stmt.on_conflict_do_update(
        index_elements=[QuoteRecord.fingerprint],
        set_={"tags": stmt.excluded.tags, "last_scraped_at": stmt.excluded.last_scraped_at},
    )
    session.execute(stmt)
    return len(rows)


@dataclass(frozen=True)
class Page[T]:
    total: int
    items: list[T]


def list_books(
    session: Session,
    *,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    in_stock: bool | None = None,
    limit: int = 20,
    offset: int = 0,
) -> Page[BookRecord]:
    query = select(BookRecord)
    if min_price is not None:
        query = query.where(BookRecord.price >= min_price)
    if max_price is not None:
        query = query.where(BookRecord.price <= max_price)
    if in_stock is not None:
        query = query.where(BookRecord.in_stock == in_stock)

    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    # Orden estable (por id): sin ORDER BY la paginación puede repetir o saltar filas.
    items = session.scalars(query.order_by(BookRecord.id).limit(limit).offset(offset)).all()
    return Page(total=total, items=list(items))


def list_quotes(
    session: Session,
    *,
    author: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> Page[QuoteRecord]:
    query = select(QuoteRecord)
    if author:
        query = query.where(QuoteRecord.author.ilike(f"%{author}%"))
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = session.scalars(query.order_by(QuoteRecord.id).limit(limit).offset(offset)).all()
    return Page(total=total, items=list(items))
