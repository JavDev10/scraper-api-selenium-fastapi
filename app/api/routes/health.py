import logging

from fastapi import APIRouter, Response, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import DbSession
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


@router.get("/health", response_model=HealthOut)
def health(db: DbSession, response: Response) -> HealthOut:
    """Estado de la API y sus dependencias. Responde 503 si alguna falla,
    para que un balanceador o Docker sepan que esta instancia no está sana."""
    checks: dict[str, CheckStatus] = {"database": check_database(db)}
    healthy = all(v == "ok" for v in checks.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthOut(status="ok" if healthy else "degraded", checks=checks)
