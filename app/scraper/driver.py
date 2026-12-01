"""Creación del WebDriver de Chrome (local o remoto)."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.remote.webdriver import WebDriver

from app.config import Settings

logger = logging.getLogger(__name__)


def build_chrome_options(settings: Settings) -> Options:
    options = Options()
    options.add_argument("--headless=new")  # sin ventana: necesario en servidores
    options.add_argument("--no-sandbox")  # requerido al correr como root en contenedores
    options.add_argument("--disable-dev-shm-usage")  # /dev/shm es chico en Docker
    options.add_argument("--window-size=1366,768")
    options.add_argument(f"--user-agent={settings.user_agent}")
    # No necesitamos imágenes para extraer texto: páginas más rápidas y menos tráfico.
    options.add_argument("--blink-settings=imagesEnabled=false")
    return options


@contextmanager
def create_driver(settings: Settings) -> Iterator[WebDriver]:
    """Context manager: garantiza driver.quit() aunque el scraping falle.

    Sin esto, un error dejaría procesos de Chrome huérfanos consumiendo memoria.
    """
    options = build_chrome_options(settings)
    if settings.selenium_remote_url:
        logger.info("Conectando a Chrome remoto en %s", settings.selenium_remote_url)
        driver: WebDriver = webdriver.Remote(
            command_executor=settings.selenium_remote_url, options=options
        )
    else:
        # Selenium Manager descarga automáticamente el chromedriver compatible.
        logger.info("Iniciando Chrome headless local")
        driver = webdriver.Chrome(options=options)

    driver.set_page_load_timeout(settings.page_load_timeout)
    try:
        yield driver
    finally:
        driver.quit()
