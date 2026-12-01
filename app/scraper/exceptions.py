"""Errores del scraper, con mensajes pensados para quien tenga que arreglarlo."""


class ScraperError(Exception):
    """Base de todos los errores del scraper."""


class SelectorNotFoundError(ScraperError):
    """Un selector obligatorio no encontró nada: probablemente el sitio cambió."""

    def __init__(self, selector: str, url: str, page_title: str | None = None) -> None:
        self.selector = selector
        self.url = url
        detail = f" (título de la página: {page_title!r})" if page_title else ""
        super().__init__(
            f"El selector {selector!r} no encontró elementos en {url}{detail}. "
            "Si el sitio cambió su HTML, actualiza app/scraper/selectors.py."
        )


class ParseError(ScraperError):
    """Se encontró el elemento, pero su contenido no tiene el formato esperado."""


class PageLoadError(ScraperError):
    """La página no cargó (red caída, DNS, timeout de carga...)."""

    def __init__(self, url: str, reason: str) -> None:
        self.url = url
        super().__init__(f"No se pudo cargar {url}: {reason}")


class RobotsDisallowedError(ScraperError):
    """robots.txt no permite visitar la URL."""

    def __init__(self, url: str) -> None:
        self.url = url
        super().__init__(f"robots.txt no permite acceder a {url}")
