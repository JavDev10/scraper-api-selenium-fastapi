# Una sola imagen para la API y el worker: mismo código, distinto comando.
# No incluye Chrome: en Docker el worker usa el contenedor selenium/standalone-chrome.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Usuario sin privilegios: si alguien compromete la app, no es root en el contenedor.
RUN useradd --create-home --uid 1000 appuser

# Primero solo requirements: Docker cachea esta capa y no reinstala dependencias
# cada vez que cambia el código.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY gunicorn.conf.py .

RUN mkdir -p /app/data && chown appuser:appuser /app/data
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"

CMD ["gunicorn", "app.api.main:app", "-c", "gunicorn.conf.py"]
