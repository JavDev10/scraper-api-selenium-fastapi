import logging

from fastapi import APIRouter, HTTPException, Response, status
from redis.exceptions import RedisError

from app.api.deps import JobQueue, RedisClient
from app.api.schemas import ScrapeJobCreate, ScrapeJobCreated, ScrapeJobOut
from app.queue.jobs import enqueue_scrape, get_job_info

router = APIRouter(prefix="/scrape-jobs", tags=["jobs"])
logger = logging.getLogger(__name__)


@router.post("", status_code=status.HTTP_202_ACCEPTED, response_model=ScrapeJobCreated)
def create_scrape_job(
    body: ScrapeJobCreate, queue: JobQueue, response: Response
) -> ScrapeJobCreated:
    """Encola un scraping y responde de inmediato (202 Accepted).

    La API NO scrapea: un scraping tarda segundos o minutos y bloquearía el request.
    Un worker de RQ lo ejecuta en segundo plano; el estado se consulta con GET.
    """
    try:
        job = enqueue_scrape(queue, body.source, body.pages)
    except RedisError as exc:
        logger.error("No se pudo encolar el job: %s", exc)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Cola no disponible") from exc

    logger.info("Job %s encolado: source=%s pages=%d", job.id, body.source, body.pages)
    response.headers["Location"] = f"/scrape-jobs/{job.id}"
    return ScrapeJobCreated(job_id=job.id, status="queued")


@router.get("/{job_id}", response_model=ScrapeJobOut)
def get_scrape_job(job_id: str, redis: RedisClient) -> ScrapeJobOut:
    """Estado del job: queued, running, finished o failed, con su progreso."""
    try:
        info = get_job_info(redis, job_id)
    except RedisError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Cola no disponible") from exc
    if info is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Job {job_id!r} no existe o expiró")
    return ScrapeJobOut.model_validate(info)
