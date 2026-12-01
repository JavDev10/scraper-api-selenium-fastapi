"""Aplicación FastAPI.

Desarrollo:   uvicorn app.api.main:app --reload
Producción:   gunicorn (ver gunicorn.conf.py)
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import books, health, scrape_jobs
from app.config import get_settings
from app.db.session import init_db
from app.logging_config import setup_logging


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Se ejecuta una vez al arrancar cada proceso de la API.
    setup_logging(get_settings().log_level)
    init_db()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="Scraper Service",
        description="Scraping con Selenium, cola de trabajos Redis + RQ y API REST.",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.include_router(health.router)
    app.include_router(scrape_jobs.router)
    app.include_router(books.router)
    return app


app = create_app()
