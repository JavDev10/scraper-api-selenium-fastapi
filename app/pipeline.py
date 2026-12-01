"""Scrapear + guardar: el flujo completo que usan la CLI y (más adelante) el worker."""

import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.config import Settings
from app.db.repository import upsert_books, upsert_quotes
from app.db.session import get_sessionmaker, init_db
from app.scraper import Book, Quote, run_scrape
from app.scraper.base import ProgressCallback

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ScrapeSummary:
    source: str
    pages_requested: int
    pages_processed: int
    items_scraped: int
    items_saved: int


def save_items(session: Session, source: str, items: list[Book] | list[Quote]) -> int:
    if source == "books":
        return upsert_books(session, [i for i in items if isinstance(i, Book)])
    if source == "quotes":
        return upsert_quotes(session, [i for i in items if isinstance(i, Quote)])
    raise ValueError(f"Fuente desconocida: {source!r}")


def scrape_and_store(
    source: str,
    pages: int,
    settings: Settings,
    on_page: ProgressCallback | None = None,
) -> ScrapeSummary:
    pages_processed = 0

    def track_progress(pages_done: int, items_so_far: int) -> None:
        nonlocal pages_processed
        pages_processed = pages_done
        if on_page:
            on_page(pages_done, items_so_far)

    # 1) Scrapear todo. Si algo falla, se lanza la excepción y NO se guarda nada.
    items = run_scrape(source, pages, settings, on_page=track_progress)

    # 2) Guardar en UNA transacción: o se guardan todos los ítems o ninguno.
    init_db()
    with get_sessionmaker()() as session, session.begin():
        saved = save_items(session, source, items)

    logger.info("Guardados %d ítems de %r en la base de datos", saved, source)
    return ScrapeSummary(
        source=source,
        pages_requested=pages,
        pages_processed=pages_processed,
        items_scraped=len(items),
        items_saved=saved,
    )
