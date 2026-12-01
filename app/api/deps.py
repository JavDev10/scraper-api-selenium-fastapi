"""Dependencias inyectables. En los tests se reemplazan con app.dependency_overrides."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from redis import Redis
from rq import Queue
from sqlalchemy.orm import Session

from app.db.session import session_scope
from app.queue import connection


def get_db() -> Iterator[Session]:
    yield from session_scope()


def get_redis() -> Redis:
    return connection.get_redis()


def get_queue() -> Queue:
    return connection.get_queue()


DbSession = Annotated[Session, Depends(get_db)]
RedisClient = Annotated[Redis, Depends(get_redis)]
JobQueue = Annotated[Queue, Depends(get_queue)]
