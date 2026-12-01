"""Fixtures compartidas. Ningún test usa internet, Redis real ni la base de datos real."""

import os

# Antes de importar la app: los tests nunca deben tocar ./data ni un Redis real.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["REDIS_URL"] = "redis://127.0.0.1:1/0"

from collections.abc import Iterator
from pathlib import Path

import fakeredis
import pytest
from fastapi.testclient import TestClient
from rq import Queue
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.remote.webdriver import WebDriver
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import deps
from app.api.main import create_app
from app.config import Settings
from app.db.models import Base

FIXTURES_DIR = Path(__file__).parent / "fixtures"


# --- Base de datos ---


@pytest.fixture
def engine() -> Iterator[Engine]:
    # SQLite en memoria + StaticPool: todas las sesiones comparten LA MISMA conexión,
    # si no, cada conexión vería su propia base vacía.
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(engine: Engine) -> Iterator[Session]:
    with sessionmaker(bind=engine, expire_on_commit=False)() as session:
        yield session


# --- Redis / cola ---


@pytest.fixture
def fake_redis() -> fakeredis.FakeRedis:
    return fakeredis.FakeRedis()


@pytest.fixture
def queue(fake_redis: fakeredis.FakeRedis) -> Queue:
    return Queue("scraping", connection=fake_redis)


# --- API ---


@pytest.fixture
def client(engine: Engine, fake_redis: fakeredis.FakeRedis, queue: Queue) -> Iterator[TestClient]:
    app = create_app()
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db() -> Iterator[Session]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[deps.get_db] = override_db
    app.dependency_overrides[deps.get_redis] = lambda: fake_redis
    app.dependency_overrides[deps.get_queue] = lambda: queue
    # Sin "with": no se ejecuta el lifespan (que crearía la base real).
    yield TestClient(app)


# --- Selenium ---


@pytest.fixture(scope="session")
def chrome() -> Iterator[WebDriver]:
    """Chrome headless real, compartido por todos los tests de Selenium (arrancarlo es lento)."""
    from app.scraper.driver import create_driver

    settings = Settings(selenium_remote_url=None)
    try:
        driver_cm = create_driver(settings)
        driver = driver_cm.__enter__()
    except WebDriverException as exc:
        pytest.skip(f"Chrome no disponible: {exc.msg}")
    yield driver
    driver_cm.__exit__(None, None, None)


@pytest.fixture
def load_fixture(chrome: WebDriver):
    def _load(name: str) -> WebDriver:
        chrome.get((FIXTURES_DIR / name).as_uri())
        return chrome

    return _load
