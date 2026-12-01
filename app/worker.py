"""Worker de RQ: toma jobs de la cola de Redis y los ejecuta.

    python -m app.worker

En Linux usa el Worker estándar, que hace fork() por cada job: si Chrome se cuelga o
pierde memoria, muere el proceso hijo y el worker sigue sano para el próximo job.
Windows no tiene fork() ni SIGALRM, así que en desarrollo local se usa SimpleWorker
(ejecuta el job en el mismo proceso) con timeouts basados en hilos.
"""

import logging
import os

from rq import Queue, SimpleWorker, Worker
from rq.timeouts import TimerDeathPenalty

from app.config import get_settings
from app.db.session import init_db
from app.logging_config import setup_logging
from app.queue.connection import get_redis

logger = logging.getLogger("app.worker")


class WindowsWorker(SimpleWorker):
    death_penalty_class = TimerDeathPenalty


def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)
    init_db()

    redis = get_redis()
    queue = Queue(settings.queue_name, connection=redis)
    worker_cls: type[Worker] = WindowsWorker if os.name == "nt" else Worker

    logger.info("Worker %s escuchando la cola %r", worker_cls.__name__, settings.queue_name)
    worker = worker_cls([queue], connection=redis)
    # logging_level=None: no dejamos que RQ reconfigure el logging que ya armamos.
    worker.work(with_scheduler=False, logging_level=None)


if __name__ == "__main__":
    main()
