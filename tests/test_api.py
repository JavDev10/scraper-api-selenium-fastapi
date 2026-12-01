"""Endpoints con TestClient: SQLite en memoria y Redis falso (fakeredis)."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from rq import Queue
from rq.job import Job
from sqlalchemy.orm import Session

from app.api import deps
from app.config import Settings
from app.db.models import BookRecord
from app.db.repository import upsert_books, upsert_quotes
from app.pipeline import ScrapeSummary
from app.queue import tasks
from app.queue.jobs import TASK_PATH
from app.scraper.exceptions import SelectorNotFoundError
from app.scraper.items import Quote
from app.worker import WindowsWorker
from tests.test_repository import make_book

# --- /health ---


def test_health_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checks": {"api": "ok", "database": "ok", "redis": "ok"},
    }


def test_health_degraded_when_redis_is_down(client: TestClient) -> None:
    class BrokenRedis:
        def ping(self) -> None:
            raise ConnectionError("Redis caído")

    client.app.dependency_overrides[deps.get_redis] = BrokenRedis
    response = client.get("/health")

    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["checks"]["redis"] == "error"


# --- /books y /quotes ---


@pytest.fixture
def seeded(db_session: Session) -> None:
    upsert_books(
        db_session,
        [
            make_book(1, "5.00"),
            make_book(2, "15.50"),
            make_book(3, "25.00", in_stock=False),
            make_book(4, "35.00"),
        ],
    )
    upsert_quotes(db_session, [Quote(text="Hola", author="Albert Einstein", tags=("x",))])
    db_session.commit()


@pytest.mark.usefixtures("seeded")
def test_list_books(client: TestClient) -> None:
    body = client.get("/books").json()
    assert body["total"] == 4
    assert body["limit"] == 20
    assert body["offset"] == 0
    assert body["items"][1]["price"] == 15.5  # número en el JSON, no string


@pytest.mark.usefixtures("seeded")
def test_list_books_with_filters_and_pagination(client: TestClient) -> None:
    params = {"min_price": 10, "max_price": 30, "in_stock": True, "limit": 1}
    body = client.get("/books", params=params).json()
    assert body["total"] == 1
    assert [b["title"] for b in body["items"]] == ["Libro 2"]

    page2 = client.get("/books", params={"limit": 2, "offset": 2}).json()
    assert [b["title"] for b in page2["items"]] == ["Libro 3", "Libro 4"]


@pytest.mark.parametrize(
    "params",
    [
        {"min_price": 50, "max_price": 10},  # rango invertido
        {"limit": 101},  # supera el máximo
        {"limit": 0},
        {"offset": -1},
        {"min_price": -5},
        {"in_stock": "quizas"},
    ],
)
def test_list_books_rejects_invalid_params(client: TestClient, params: dict) -> None:
    assert client.get("/books", params=params).status_code == 422


@pytest.mark.usefixtures("seeded")
def test_list_quotes_by_author(client: TestClient) -> None:
    body = client.get("/quotes", params={"author": "einstein"}).json()
    assert body["total"] == 1
    assert body["items"][0]["tags"] == ["x"]


# --- /scrape-jobs ---


def test_create_job_enqueues_without_scraping(client: TestClient, queue: Queue) -> None:
    response = client.post("/scrape-jobs", json={"source": "books", "pages": 3})

    assert response.status_code == 202
    job_id = response.json()["job_id"]
    assert response.json()["status"] == "queued"
    assert response.headers["location"] == f"/scrape-jobs/{job_id}"

    job = Job.fetch(job_id, connection=queue.connection)
    assert job.func_name == TASK_PATH
    assert job.args == ("books", 3)
    assert queue.count == 1  # quedó en la cola esperando a un worker


@pytest.mark.parametrize(
    "payload",
    [{"source": "amazon"}, {"pages": 0}, {"pages": 51}, {"source": "books", "pages": "dos"}],
)
def test_create_job_validates_payload(client: TestClient, payload: dict) -> None:
    assert client.post("/scrape-jobs", json=payload).status_code == 422


def test_get_job_queued(client: TestClient) -> None:
    job_id = client.post("/scrape-jobs", json={"source": "quotes", "pages": 2}).json()["job_id"]
    body = client.get(f"/scrape-jobs/{job_id}").json()

    assert body["status"] == "queued"
    assert body["source"] == "quotes"
    assert body["pages"] == 2
    assert body["items_scraped"] == 0


def test_get_unknown_job_returns_404(client: TestClient) -> None:
    assert client.get("/scrape-jobs/no-existe").status_code == 404


def run_worker_once(queue: Queue) -> None:
    """Ejecuta los jobs pendientes con un worker real de RQ y luego termina."""
    WindowsWorker([queue], connection=queue.connection).work(burst=True, logging_level=None)


def test_job_lifecycle_finished(
    client: TestClient, queue: Queue, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_scrape_and_store(
        source: str, pages: int, settings: Settings, on_page
    ) -> ScrapeSummary:
        on_page(1, 20)
        on_page(2, 40)
        return ScrapeSummary(source, pages, pages_processed=2, items_scraped=40, items_saved=38)

    # Se reemplaza solo el scraping; el código real del job (progreso, errores) se ejecuta.
    monkeypatch.setattr(tasks, "scrape_and_store", fake_scrape_and_store)
    job_id = client.post("/scrape-jobs", json={"source": "books", "pages": 2}).json()["job_id"]

    run_worker_once(queue)
    body = client.get(f"/scrape-jobs/{job_id}").json()

    assert body["status"] == "finished"
    assert body["pages_processed"] == 2
    assert body["items_scraped"] == 40
    assert body["items_saved"] == 38
    assert body["error"] is None
    assert body["started_at"] is not None
    assert body["ended_at"] is not None


def test_job_lifecycle_failed_with_explicit_error(
    client: TestClient, queue: Queue, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken_scrape(source: str, pages: int, settings: Settings, on_page) -> ScrapeSummary:
        on_page(1, 20)
        raise SelectorNotFoundError("article.product_pod", "https://books.toscrape.com/page-2")

    monkeypatch.setattr(tasks, "scrape_and_store", broken_scrape)
    job_id = client.post("/scrape-jobs", json={"source": "books", "pages": 2}).json()["job_id"]

    run_worker_once(queue)
    body = client.get(f"/scrape-jobs/{job_id}").json()

    assert body["status"] == "failed"
    assert body["items_saved"] is None
    assert body["error"].startswith("SelectorNotFoundError")
    assert "article.product_pod" in body["error"]


def test_create_job_returns_503_when_queue_is_down(client: TestClient) -> None:
    from redis.exceptions import ConnectionError as RedisConnectionError

    class BrokenQueue:
        def enqueue(self, *args, **kwargs):
            raise RedisConnectionError("sin conexión")

    client.app.dependency_overrides[deps.get_queue] = BrokenQueue
    response = client.post("/scrape-jobs", json={"source": "books", "pages": 1})
    assert response.status_code == 503


def test_book_price_keeps_exact_cents(db_session: Session, client: TestClient) -> None:
    upsert_books(db_session, [make_book(9, "19.99")])
    db_session.commit()

    assert db_session.get_one(BookRecord, 1).price == Decimal("19.99")  # exacto en la base
    assert client.get("/books").json()["items"][0]["price"] == 19.99  # número en el JSON
