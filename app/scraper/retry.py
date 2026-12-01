"""Reintentos con backoff exponencial.

Implementación propia (en vez de una librería como tenacity) porque es corta y así se
entiende y se testea completa. `sleep` es inyectable para que los tests no esperen.
"""

import logging
import random
import time
from collections.abc import Callable

logger = logging.getLogger(__name__)


def summarize(exc: BaseException) -> str:
    """Una línea legible: las excepciones de Selenium traen un stacktrace de Chrome."""
    message = getattr(exc, "msg", None) or str(exc)
    first_line = message.strip().splitlines()[0] if message.strip() else ""
    return f"{type(exc).__name__}: {first_line}" if first_line else type(exc).__name__


def retry_call[T](
    func: Callable[[], T],
    *,
    retry_on: tuple[type[BaseException], ...],
    attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    sleep: Callable[[float], None] = time.sleep,
    description: str = "operación",
) -> T:
    """Ejecuta `func`; si lanza una excepción de `retry_on`, espera y reintenta.

    Espera base_delay * 2^(intento-1) (1s, 2s, 4s...) con un ±20% de jitter, para que
    varios workers fallando a la vez no reintenten exactamente sincronizados.
    En el último intento la excepción se propaga tal cual.
    """
    if attempts < 1:
        raise ValueError("attempts debe ser >= 1")

    for attempt in range(1, attempts + 1):
        try:
            return func()
        except retry_on as exc:
            if attempt == attempts:
                logger.error("%s falló tras %d intentos: %s", description, attempts, summarize(exc))
                raise
            delay = min(max_delay, base_delay * 2 ** (attempt - 1))
            delay *= random.uniform(0.8, 1.2)
            logger.warning(
                "%s falló (intento %d/%d): %s. Reintentando en %.1fs",
                description,
                attempt,
                attempts,
                summarize(exc),
                delay,
            )
            sleep(delay)

    raise AssertionError("inalcanzable")  # pragma: no cover
