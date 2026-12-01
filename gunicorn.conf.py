"""Configuración de Gunicorn para producción.

Gunicorn es el gestor de procesos: levanta N workers, los reinicia si mueren y hace
recargas sin cortar el servicio (kill -HUP). Cada worker es un proceso Uvicorn
(UvicornWorker) que corre la app ASGI de FastAPI. Así sumamos lo mejor de ambos:
la robustez de Gunicorn y el rendimiento asíncrono de Uvicorn.

Nota: Gunicorn usa fork() y fcntl, por lo que solo corre en Linux/macOS (o Docker).
"""

import multiprocessing
import os

from app.db.session import init_db

bind = os.getenv("GUNICORN_BIND", "0.0.0.0:8000")

# Regla clásica: 2 x CPUs + 1. En contenedores conviene fijarlo con WEB_CONCURRENCY,
# porque cpu_count() ve los CPUs del host, no los asignados al contenedor.
workers = int(os.getenv("WEB_CONCURRENCY", multiprocessing.cpu_count() * 2 + 1))

# `uvicorn.workers.UvicornWorker` está deprecado; el equipo de Uvicorn lo movió
# al paquete `uvicorn-worker`, que es la misma clase mantenida por separado.
worker_class = "uvicorn_worker.UvicornWorker"

timeout = 30  # un worker que no responde en 30s se reinicia
graceful_timeout = 30  # tiempo para terminar requests en curso al apagar
keepalive = 5

# Reciclar cada worker tras ~1000 requests: mitiga fugas de memoria lentas.
# El jitter evita que todos se reinicien a la vez.
max_requests = 1000
max_requests_jitter = 100

accesslog = "-"  # stdout: lo recogen Docker o journald
errorlog = "-"
loglevel = os.getenv("LOG_LEVEL", "info").lower()

# Si hay un proxy inverso (nginx) delante, confiar en sus cabeceras X-Forwarded-*.
forwarded_allow_ips = os.getenv("FORWARDED_ALLOW_IPS", "127.0.0.1")


def on_starting(server: object) -> None:
    """Se ejecuta UNA vez en el proceso maestro, antes de crear los workers.

    Crear las tablas aquí evita que varios workers intenten crearlas a la vez.
    """
    init_db()
