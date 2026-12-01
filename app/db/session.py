"""Engine y sesiones de SQLAlchemy."""

from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.db.models import Base


def _sqlite_pragmas(dbapi_connection: Any, _record: Any) -> None:
    cursor = dbapi_connection.cursor()
    # WAL: lectores (la API) no se bloquean mientras un escritor (el worker) guarda.
    cursor.execute("PRAGMA journal_mode=WAL")
    # Si la base está ocupada, esperar hasta 5s en vez de fallar al instante.
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


def make_engine(database_url: str) -> Engine:
    url = make_url(database_url)
    connect_args: dict[str, Any] = {}

    if url.get_backend_name() == "sqlite":
        # FastAPI atiende requests en varios threads; la conexión debe poder compartirse.
        connect_args["check_same_thread"] = False
        if url.database and url.database != ":memory:":
            Path(url.database).parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(database_url, connect_args=connect_args, pool_pre_ping=True)
    if url.get_backend_name() == "sqlite":
        event.listen(engine, "connect", _sqlite_pragmas)
    return engine


@lru_cache
def get_engine() -> Engine:
    return make_engine(get_settings().database_url)


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def init_db(engine: Engine | None = None) -> None:
    """Crea las tablas si no existen (en un proyecto mayor: migraciones con Alembic)."""
    Base.metadata.create_all(engine or get_engine())


def session_scope() -> Iterator[Session]:
    """Generador de sesiones; FastAPI lo usa como dependencia."""
    with get_sessionmaker()() as session:
        yield session
