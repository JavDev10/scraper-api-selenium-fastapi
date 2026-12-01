"""Logging con el id del job en cada línea.

El id del job se guarda en una ContextVar: cualquier logger, en cualquier módulo,
lo incluye automáticamente sin tener que pasarlo como parámetro.
"""

import logging
from contextvars import ContextVar

job_id_var: ContextVar[str] = ContextVar("job_id", default="-")

LOG_FORMAT = "%(asctime)s %(levelname)-7s [job=%(job_id)s] %(name)s: %(message)s"


class JobIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.job_id = job_id_var.get()
        return True


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    handler.addFilter(JobIdFilter())

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())

    # Selenium y urllib3 son muy verbosos en DEBUG; los dejamos en WARNING.
    for noisy in ("selenium", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
