import logging

from fastapi import APIRouter, Response, status
from redis import Redis
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import DbSession, RedisClient
from app.api.schemas import CheckStatus, HealthOut

router = APIRouter(tags=["operación"])
logger = logging.getLogger(__name__)


def check_database(db: Session) -> CheckStatus:
    try:
        db.execute(text("SELECT 1"))
        return "ok"
    except Exception:
        logger.exception("Health check: la base de datos no responde")
        return "error"


def check_redis(redis: Redis) -> CheckStatus:
    try:
        redis.ping()
        return "ok"
    except Exception as exc:
        logger.error("Health check: Redis no responde (%s)", exc)
        return "error"


@router.get("/health", response_model=HealthOut)
def health(db: DbSession, redis: RedisClient, response: Response) -> HealthOut:
    """Estado de la API y sus dependencias. Responde 503 si alguna falla,
    para que un balanceador o Docker sepan que esta instancia no está sana."""
    checks: dict[str, CheckStatus] = {
        "api": "ok",
        "database": check_database(db),
        "redis": check_redis(redis),
    }
    healthy = all(v == "ok" for v in checks.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthOut(status="ok" if healthy else "degraded", checks=checks)
