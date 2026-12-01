"""Encolar jobs y consultar su estado (lado de la API)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from redis import Redis
from rq import Queue
from rq.exceptions import NoSuchJobError
from rq.job import Job, JobStatus

from app.config import get_settings

TASK_PATH = "app.queue.tasks.scrape_job"

PublicStatus = Literal["queued", "running", "finished", "failed"]

# RQ tiene muchos estados internos; la API expone solo cuatro, fáciles de entender.
_STATUS_MAP: dict[JobStatus, PublicStatus] = {
    JobStatus.CREATED: "queued",
    JobStatus.QUEUED: "queued",
    JobStatus.DEFERRED: "queued",
    JobStatus.SCHEDULED: "queued",
    JobStatus.STARTED: "running",
    JobStatus.FINISHED: "finished",
    JobStatus.FAILED: "failed",
    JobStatus.STOPPED: "failed",
    JobStatus.CANCELED: "failed",
}


@dataclass(frozen=True)
class JobInfo:
    job_id: str
    status: PublicStatus
    source: str
    pages: int
    pages_processed: int
    items_scraped: int
    items_saved: int | None
    error: str | None
    enqueued_at: datetime | None
    started_at: datetime | None
    ended_at: datetime | None


def enqueue_scrape(queue: Queue, source: str, pages: int) -> Job:
    settings = get_settings()
    return queue.enqueue(
        TASK_PATH,
        source,
        pages,
        job_timeout=settings.job_timeout_seconds,
        result_ttl=settings.job_result_ttl_seconds,  # cuánto se guarda un job terminado
        failure_ttl=settings.job_result_ttl_seconds,  # y uno fallido
        meta={"source": source, "pages": pages, "pages_processed": 0, "items_scraped": 0},
        description=f"scrape {source} ({pages} páginas)",
    )


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def get_job_info(redis: Redis, job_id: str) -> JobInfo | None:
    try:
        job = Job.fetch(job_id, connection=redis)
    except NoSuchJobError:
        return None

    raw_status = job.get_status(refresh=False)
    status = _STATUS_MAP.get(raw_status, "queued") if raw_status else "queued"
    meta: dict[str, Any] = job.meta
    result: dict[str, Any] = (job.return_value() or {}) if status == "finished" else {}

    error = meta.get("error")
    if status == "failed" and not error:
        # Fallos fuera de nuestro código (timeout del job, worker muerto...).
        latest = job.latest_result()
        exc_string = latest.exc_string if latest else None
        lines = exc_string.strip().splitlines() if exc_string else []
        error = lines[-1] if lines else f"Job terminó con estado {raw_status}"

    return JobInfo(
        job_id=job.id,
        status=status,
        source=meta.get("source", ""),
        pages=int(meta.get("pages", 0)),
        pages_processed=int(result.get("pages_processed", meta.get("pages_processed", 0))),
        items_scraped=int(result.get("items_scraped", meta.get("items_scraped", 0))),
        items_saved=result.get("items_saved"),
        error=error,
        enqueued_at=_utc(job.enqueued_at),
        started_at=_utc(job.started_at),
        ended_at=_utc(job.ended_at),
    )
