"""Configuración centralizada, leída de variables de entorno (o de un archivo .env).

Usar variables de entorno permite que el mismo código corra en local, en Docker y en
un servidor con systemd cambiando solo la configuración, nunca el código.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Selenium ---
    # Si está definida, se usa un Chrome remoto (p. ej. el contenedor
    # selenium/standalone-chrome). Si no, se lanza Chrome local en modo headless.
    selenium_remote_url: str | None = None
    page_load_timeout: float = 30.0
    element_wait_timeout: float = 10.0
    # Nombre con el que nos identificamos ante el sitio y ante robots.txt.
    bot_name: str = "PortfolioScraper"
    user_agent: str = (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0 Safari/537.36 PortfolioScraper/1.0"
    )

    # --- Cortesía y robustez ---
    scrape_delay_seconds: float = 1.0
    max_retries: int = 3
    retry_backoff_seconds: float = 1.0
    max_pages: int = 50

    # --- Base de datos ---
    # SQLite por defecto; para PostgreSQL: postgresql+psycopg://user:pass@host/db
    database_url: str = "sqlite:///./data/scraper.db"

    # --- Cola de trabajos (Redis + RQ) ---
    redis_url: str = "redis://localhost:6379/0"
    queue_name: str = "scraping"
    job_timeout_seconds: int = 1800  # un job que tarde más se considera colgado
    job_result_ttl_seconds: int = 86400  # se puede consultar el estado durante 24 h

    # --- Logging ---
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    """Devuelve una única instancia (se lee el entorno una sola vez)."""
    return Settings()
