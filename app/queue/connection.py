from functools import lru_cache

from redis import Redis
from rq import Queue

from app.config import get_settings


@lru_cache
def get_redis() -> Redis:
    # Un solo cliente por proceso: internamente mantiene un pool de conexiones.
    return Redis.from_url(get_settings().redis_url, socket_connect_timeout=3)


def get_queue() -> Queue:
    return Queue(get_settings().queue_name, connection=get_redis())
