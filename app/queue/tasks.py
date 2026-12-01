"""Funciones que ejecuta el worker de RQ.

Este módulo solo se importa en el worker: la API encola por nombre
("app.queue.tasks.scrape_job") y nunca carga Selenium.
"""

import logging
from typing import Any

from rq import get_current_job

from app.config import get_settings
from app.logging_config import job_id_var
from app.pipeline import scrape_and_store

logger = logging.getLogger(__name__)


def scrape_job(source: str, pages: int) -> dict[str, Any]:
    job = get_current_job()
    token = job_id_var.set(job.id if job else "local")

    def report_progress(pages_processed: int, items_scraped: int) -> None:
        # job.meta vive en Redis: la API lo lee para mostrar el avance en tiempo real.
        if job:
            job.meta.update(pages_processed=pages_processed, items_scraped=items_scraped)
            job.save_meta()

    logger.info("Job iniciado: source=%s pages=%d", source, pages)
    try:
        summary = scrape_and_store(source, pages, get_settings(), on_page=report_progress)
    except Exception as exc:
        # Mensaje limpio para la API (el traceback completo queda en el log y en RQ).
        if job:
            job.meta["error"] = f"{type(exc).__name__}: {exc}"
            job.save_meta()
        logger.exception("Job fallido")
        raise
    else:
        logger.info(
            "Job terminado: %d páginas, %d ítems extraídos, %d guardados",
            summary.pages_processed,
            summary.items_scraped,
            summary.items_saved,
        )
        return {
            "pages_processed": summary.pages_processed,
            "items_scraped": summary.items_scraped,
            "items_saved": summary.items_saved,
        }
    finally:
        job_id_var.reset(token)
