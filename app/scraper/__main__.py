"""Uso por consola:

python -m app.scraper --source books --pages 2
python -m app.scraper --source quotes --pages 1 --output quotes.json
python -m app.scraper --source books --pages 3 --save   # guarda en la base de datos
"""

import argparse
import json
import logging
import sys
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path

from app.config import get_settings
from app.logging_config import setup_logging
from app.scraper import SCRAPERS, run_scrape
from app.scraper.exceptions import ScraperError

logger = logging.getLogger("app.scraper.cli")


def _json_default(value: object) -> object:
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"No serializable: {type(value)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scraper con Selenium (Chrome headless)")
    parser.add_argument("--source", choices=sorted(SCRAPERS), default="books")
    parser.add_argument("--pages", type=int, default=1, help="Cantidad máxima de páginas")
    parser.add_argument("--output", type=Path, help="Guardar resultado en un archivo JSON")
    parser.add_argument("--save", action="store_true", help="Guardar en la base de datos")
    args = parser.parse_args(argv)

    settings = get_settings()
    setup_logging(settings.log_level)

    if args.save:
        # Import local: la CLI sigue funcionando sin base de datos si no se usa --save.
        from app.pipeline import scrape_and_store

        try:
            summary = scrape_and_store(args.source, args.pages, settings)
        except ScraperError as exc:
            logger.error("Scraping fallido, no se guardó nada: %s", exc)
            return 1
        logger.info("Resumen: %s", summary)
        return 0

    try:
        items = run_scrape(args.source, args.pages, settings)
    except ScraperError as exc:
        logger.error("Scraping fallido: %s", exc)
        return 1

    data = [asdict(item) for item in items]
    payload = json.dumps(data, ensure_ascii=False, indent=2, default=_json_default)
    if args.output:
        args.output.write_text(payload, encoding="utf-8")
        logger.info("%d ítems guardados en %s", len(data), args.output)
    else:
        sys.stdout.write(payload + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
