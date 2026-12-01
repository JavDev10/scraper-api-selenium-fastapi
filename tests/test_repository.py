from decimal import Decimal

from sqlalchemy.orm import Session

from app.db.repository import list_books, list_quotes, upsert_books, upsert_quotes
from app.scraper.items import Book, Quote


def make_book(n: int, price: str = "10.00", in_stock: bool = True) -> Book:
    return Book(
        title=f"Libro {n}",
        price=Decimal(price),
        currency="GBP",
        rating=3,
        in_stock=in_stock,
        availability="In stock" if in_stock else "Out of stock",
        product_url=f"https://books.toscrape.com/catalogue/libro-{n}/index.html",
        image_url=f"https://books.toscrape.com/media/{n}.jpg",
    )


def test_upsert_books_is_idempotent_and_updates(db_session: Session) -> None:
    upsert_books(db_session, [make_book(1, "10.00"), make_book(2, "20.00")])
    db_session.commit()
    first_seen = list_books(db_session).items[0].first_seen_at

    # Segundo scraping: el libro 1 cambió de precio.
    upsert_books(db_session, [make_book(1, "12.50"), make_book(2, "20.00")])
    db_session.commit()
    db_session.expire_all()

    page = list_books(db_session)
    assert page.total == 2  # no se duplicó
    book1 = page.items[0]
    assert book1.price == Decimal("12.50")  # se actualizó
    assert book1.first_seen_at == first_seen  # se conservó la primera vez visto
    assert book1.last_scraped_at >= first_seen
    assert book1.last_scraped_at.tzinfo is not None  # siempre con zona horaria


def test_upsert_deduplicates_within_batch(db_session: Session) -> None:
    assert upsert_books(db_session, [make_book(1), make_book(1)]) == 1


def test_list_books_filters_and_paginates(db_session: Session) -> None:
    upsert_books(
        db_session,
        [
            make_book(1, "5.00"),
            make_book(2, "15.00"),
            make_book(3, "25.00", in_stock=False),
            make_book(4, "35.00"),
        ],
    )
    db_session.commit()

    assert list_books(db_session, min_price=Decimal("10")).total == 3
    assert list_books(db_session, max_price=Decimal("15")).total == 2
    assert list_books(db_session, in_stock=False).total == 1

    page = list_books(db_session, min_price=Decimal("10"), limit=2, offset=0)
    assert page.total == 3
    assert [b.title for b in page.items] == ["Libro 2", "Libro 3"]
    page2 = list_books(db_session, min_price=Decimal("10"), limit=2, offset=2)
    assert [b.title for b in page2.items] == ["Libro 4"]


def test_upsert_quotes_and_filter_by_author(db_session: Session) -> None:
    quotes = [
        Quote(text="Cita A", author="Albert Einstein", tags=("ciencia",)),
        Quote(text="Cita B", author="Jane Austen", tags=()),
    ]
    upsert_quotes(db_session, quotes)
    upsert_quotes(db_session, quotes)  # repetir no duplica
    db_session.commit()

    assert list_quotes(db_session).total == 2
    einstein = list_quotes(db_session, author="einstein")
    assert einstein.total == 1
    assert einstein.items[0].tags == ["ciencia"]
