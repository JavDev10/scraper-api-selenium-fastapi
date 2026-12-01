from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import DbSession
from app.api.schemas import BookOut, BookPage, QuoteOut, QuotePage
from app.db.repository import list_books, list_quotes

router = APIRouter(tags=["datos"])

Limit = Annotated[int, Query(ge=1, le=100, description="Ítems por página")]
Offset = Annotated[int, Query(ge=0, description="Ítems a saltar")]


@router.get("/books", response_model=BookPage)
def get_books(
    db: DbSession,
    min_price: Annotated[Decimal | None, Query(ge=0, description="Precio mínimo")] = None,
    max_price: Annotated[Decimal | None, Query(ge=0, description="Precio máximo")] = None,
    in_stock: Annotated[bool | None, Query(description="Solo disponibles / agotados")] = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> BookPage:
    """Libros guardados, con filtros y paginación (limit/offset)."""
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "min_price no puede ser mayor que max_price"
        )
    page = list_books(
        db, min_price=min_price, max_price=max_price, in_stock=in_stock, limit=limit, offset=offset
    )
    return BookPage(
        total=page.total,
        limit=limit,
        offset=offset,
        items=[BookOut.model_validate(b) for b in page.items],
    )


@router.get("/quotes", response_model=QuotePage)
def get_quotes(
    db: DbSession,
    author: Annotated[str | None, Query(description="Filtra por autor (parcial)")] = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> QuotePage:
    """Citas guardadas (fuente quotes.toscrape.com/js)."""
    page = list_quotes(db, author=author, limit=limit, offset=offset)
    return QuotePage(
        total=page.total,
        limit=limit,
        offset=offset,
        items=[QuoteOut.model_validate(q) for q in page.items],
    )
