# Scraper Service: Selenium + FastAPI + Redis/RQ

Servicio que **extrae datos de sitios web con Selenium**, los procesa **en segundo plano con una cola de trabajos (Redis + RQ)**, los guarda en una base de datos y los expone mediante una **API REST con FastAPI**, servida en producción con **Gunicorn + Uvicorn** y desplegable con **Docker Compose** o como **servicios systemd**.

Fuentes de práctica (sitios hechos para aprender scraping):

| Fuente   | Sitio                                                            | Por qué                                                                                                                                       |
| -------- | ---------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| `books`  | [books.toscrape.com](https://books.toscrape.com)                 | Catálogo paginado: precios, stock y rating.                                                                                                   |
| `quotes` | [quotes.toscrape.com/js](https://quotes.toscrape.com/js/)        | El contenido **se genera con JavaScript**: con `requests` + BeautifulSoup se obtienen 0 citas. Un navegador real como Selenium es necesario. |

## Arquitectura

```
 Cliente
   │  POST /scrape-jobs ──► 202 {job_id}           (responde al instante)
   │  GET  /scrape-jobs/{id}, /books, /quotes, /health
   ▼
┌───────────────────────────────┐
│ API FastAPI                   │
│ Gunicorn ─┬─ UvicornWorker    │
│           └─ UvicornWorker    │
└──────┬─────────────────▲──────┘
       │ encola job      │ lee datos y estado
       ▼                 │
┌─────────────┐    ┌─────┴──────────┐
│ Redis       │    │ SQLite         │
│ (cola + job │    │ (o PostgreSQL) │
│  meta)      │    └─────▲──────────┘
└──────┬──────┘          │ guarda (upsert, 1 transacción)
       │ toma job        │
       ▼                 │
┌────────────────────────┴──┐  WebDriver  ┌─────────────────┐   HTTP   ┌────────────────┐
│ Worker RQ                 │ ──────────► │ Chrome headless │ ───────► │ sitio objetivo │
│ python -m app.worker      │ ◄────────── │ (local o Grid)  │ ◄─────── │ (toscrape.com) │
│ progreso → job.meta       │     DOM     └─────────────────┘   HTML   └────────────────┘
└───────────────────────────┘
```

**Flujo:** la API **no scrapea**: valida la petición, encola un job en Redis y responde `202 Accepted` al instante. Un worker de RQ toma el job, maneja Chrome con Selenium página por página (respetando robots.txt y una pausa entre requests), informa el progreso en Redis y al final guarda todo en la base en **una sola transacción**.

### Estructura

```
app/
├── config.py            # configuración por variables de entorno (pydantic-settings)
├── logging_config.py    # logs con el id del job en cada línea
├── pipeline.py          # scrapear + guardar (lo usan la CLI y el worker)
├── worker.py            # entrypoint del worker de RQ
├── scraper/
│   ├── selectors.py     # ★ TODOS los selectores CSS y URLs: lo único que cambia si cambia el sitio
│   ├── base.py          # navegación, espera explícita, paginación, reintentos
│   ├── books.py         # scraper de books.toscrape.com
│   ├── quotes.py        # scraper de quotes.toscrape.com/js (JavaScript)
│   ├── parsing.py       # normalización pura: "£51.77" → Decimal("51.77"), "Three" → 3
│   ├── politeness.py    # robots.txt (RFC 9309) + throttle entre requests
│   ├── retry.py         # reintentos con backoff exponencial y jitter
│   ├── driver.py        # Chrome headless local o remoto (Selenium Grid)
│   └── exceptions.py    # errores explícitos (SelectorNotFoundError, PageLoadError…)
├── db/                  # SQLAlchemy 2.0: modelos, sesión, repositorio con upsert
├── queue/               # conexión Redis, encolado, estado de jobs, tarea del worker
└── api/                 # FastAPI: rutas, schemas Pydantic, dependencias
deploy/                  # units systemd + install.sh para servidor Linux sin Docker
tests/                   # pytest: parseo con fixtures HTML, API con TestClient
gunicorn.conf.py         # configuración de producción
Dockerfile, docker-compose.yml
```

## Robustez: pensado para cuando el sitio cambia

| Problema                                 | Solución                                                                                                                                                                                                     |
| ---------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| El sitio cambia su HTML                  | Selectores en **un solo archivo** (`app/scraper/selectors.py`).                                                                                                                                              |
| Un selector deja de encontrar elementos  | El job **falla** con `SelectorNotFoundError` indicando selector, URL y título de la página. **Nunca se guardan datos vacíos** y la transacción es todo o nada.                                                |
| Fallos de red o páginas lentas           | **Reintentos con backoff exponencial** (1s, 2s, 4s… con jitter) por página.                                                                                                                                  |
| Contenido que aparece después de cargar  | **Esperas explícitas** (`WebDriverWait`) por el selector de los ítems, nunca `sleep` fijos.                                                                                                                  |
| Saber qué pasó en cada ejecución         | **Logs por job**: inicio, cada página procesada, errores y fin, con `[job=<id>]` en cada línea. Progreso consultable en vivo por la API.                                                                     |
| No saturar ni violar reglas del sitio    | `robots.txt` verificado por URL (con caché por dominio y `Crawl-delay`) + pausa mínima configurable entre requests.                                                                                         |
| Chrome se cuelga o pierde memoria        | En Linux el worker de RQ hace `fork()` por job (si el hijo muere, el worker sigue). Timeout por job. En systemd, `MemoryMax=2G`.                                                                              |

Ejemplo real de error cuando un selector se rompe:

```
SelectorNotFoundError: El selector 'article.product_pod' no encontró elementos en https://books.toscrape.com/
(título de la página: 'All products | Books to Scrape - Sandbox'). Si el sitio cambió su HTML, actualiza app/scraper/selectors.py.
```

El título demuestra que la página **sí cargó**: el problema es el HTML, no la red.

## Cómo correrlo en local

Requisitos: **Python 3.12**, **Google Chrome** y **Docker** (solo para Redis).

```bash
# 1. Entorno virtual y dependencias
python -m venv .venv
source .venv/bin/activate          # Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

# 2. Scraper por consola (no necesita Redis ni API)
python -m app.scraper --source books --pages 2                  # imprime JSON
python -m app.scraper --source quotes --pages 1 --output q.json
python -m app.scraper --source books --pages 3 --save           # guarda en data/scraper.db

# 3. Redis
docker run -d --name scraper-redis -p 6379:6379 redis:7.4-alpine

# 4. Worker y API (en dos terminales)
python -m app.worker
uvicorn app.api.main:app --reload       # http://localhost:8000/docs
```

> **Windows:** Gunicorn no corre en Windows (usa `fork()` y `fcntl`), por eso en local se usa `uvicorn --reload`. El worker detecta Windows y usa `SimpleWorker` de RQ. En producción (Linux/Docker) se usa Gunicorn y el `Worker` normal con `fork()`.

La configuración se toma de variables de entorno o de un archivo `.env` (ver `app/config.py`): `DATABASE_URL`, `REDIS_URL`, `SELENIUM_REMOTE_URL`, `SCRAPE_DELAY_SECONDS`, `MAX_RETRIES`, `LOG_LEVEL`…

## Cómo correrlo con Docker

```bash
docker compose up --build -d
docker compose ps                       # api, worker, redis, selenium: healthy
docker compose logs -f worker           # ver el scraping en vivo
```

| Servicio   | Qué es                                                                                                           |
| ---------- | ---------------------------------------------------------------------------------------------------------------- |
| `api`      | Gunicorn con 2 workers `UvicornWorker` → http://localhost:8000 (docs en `/docs`)                                   |
| `worker`   | Worker de RQ. Escalar: `docker compose up -d --scale worker=2`                                                     |
| `redis`    | Cola de trabajos, con persistencia (`appendonly`)                                                                  |
| `selenium` | `selenium/standalone-chrome`. **Puedes ver el navegador trabajando** en http://localhost:7900 (contraseña `secret`) |

Una sola imagen sirve para la API y el worker (cambia el comando) y corre con usuario sin privilegios. En Mac con Apple Silicon se reemplaza la imagen por `selenium/standalone-chromium`.

## Uso de la API

Documentación interactiva (OpenAPI) en **http://localhost:8000/docs**.

```bash
# Encolar un scraping → 202 Accepted
curl -X POST http://localhost:8000/scrape-jobs \
     -H "Content-Type: application/json" \
     -d '{"source": "books", "pages": 3}'
# {"job_id":"24951250-4a19-4256-a909-a68d5f40328c","status":"queued"}

# Consultar el estado (queued → running → finished | failed)
curl http://localhost:8000/scrape-jobs/24951250-4a19-4256-a909-a68d5f40328c
# {"job_id":"2495…","status":"running","source":"books","pages":3,
#  "pages_processed":2,"items_scraped":40,"items_saved":null,"error":null, …}

# …cuando termina:
# {"status":"finished","pages_processed":3,"items_scraped":60,"items_saved":60,"error":null,
#  "enqueued_at":"2026-12-01T01:13:55.97Z","started_at":"…","ended_at":"2026-12-01T01:14:02.57Z"}

# Libros con filtros y paginación
curl "http://localhost:8000/books?min_price=20&max_price=50&in_stock=true&limit=2&offset=0"
# {"total":30,"limit":2,"offset":0,"items":[{"id":4,"title":"Sharp Objects","price":47.82,
#   "currency":"GBP","rating":4,"in_stock":true,"availability":"In stock",
#   "product_url":"https://books.toscrape.com/catalogue/sharp-objects_997/index.html", …},
#   {"id":6,"title":"The Requiem Red","price":22.65, …}]}

# Citas (fuente con JavaScript), filtrando por autor
curl -X POST http://localhost:8000/scrape-jobs -H "Content-Type: application/json" \
     -d '{"source": "quotes", "pages": 3}'
curl "http://localhost:8000/quotes?author=einstein"

# Salud de la API y sus dependencias (503 si algo falla)
curl http://localhost:8000/health
# {"status":"ok","checks":{"api":"ok","database":"ok","redis":"ok"}}
```

| Método | Ruta                  | Descripción                                                                         |
| ------ | --------------------- | ----------------------------------------------------------------------------------- |
| POST   | `/scrape-jobs`        | Encola un scraping. Body: `source` (`books`/`quotes`), `pages` (1-50). Devuelve `job_id`. |
| GET    | `/scrape-jobs/{id}`   | Estado, páginas procesadas, ítems extraídos/guardados y error si falló. 404 si no existe. |
| GET    | `/books`              | Filtros `min_price`, `max_price`, `in_stock`; paginación `limit` (1-100) y `offset`. |
| GET    | `/quotes`             | Filtro `author` (búsqueda parcial) y paginación.                                     |
| GET    | `/health`             | Estado de la API, Redis y la base de datos.                                          |

## Despliegue en un servidor Linux sin Docker (systemd)

En `deploy/` están los archivos para correrlo como servicios del sistema:

- **`scraper-api.service`**: Gunicorn + Uvicorn. `Type=notify` (Gunicorn avisa a systemd cuando está listo), `systemctl reload` recarga los workers sin cortar conexiones y se reinicia si se cae.
- **`scraper-worker@.service`**: un *template*. `systemctl enable --now scraper-worker@1 scraper-worker@2` levanta 2 workers con el mismo archivo. Usa `SIGTERM` para un apagado ordenado (RQ termina el job en curso) y `MemoryMax=2G` para que Chrome no tumbe el servidor.
- **`scraper.env.example`**: variables de entorno (se copia a `/etc/scraper-service/scraper.env`).
- **`install.sh`**: instala Python, Redis y Chrome, crea el usuario de sistema `scraper`, el venv y habilita los servicios.

Ambos servicios corren con un usuario sin privilegios y con *hardening* de systemd: `ProtectSystem=strict` deja todo el disco de solo lectura excepto `/var/lib/scraper-service`, donde vive la base. Los logs van a journald:

```bash
sudo bash deploy/install.sh
journalctl -u scraper-api -u 'scraper-worker@*' -f
```

En un servidor real se pondría nginx delante de Gunicorn (TLS, compresión), que escucha en `127.0.0.1:8000`.

## Tests y calidad

```bash
pytest                 # 64 tests, ~7 s, sin internet
ruff check . && ruff format --check .
```

- **Parseo con fixtures HTML** (`tests/fixtures/`): Chrome headless abre el DOM ya renderizado con `file://`. Para simular que *el sitio cambió* se modifica el DOM con JavaScript dentro del test y se verifica el `SelectorNotFoundError`. Si Chrome no está instalado, estos tests se saltan.
- **Funciones puras**: precios, rating, reintentos (con `sleep` inyectado, sin esperas reales), throttle (con reloj falso), robots.txt (con respuestas HTTP simuladas).
- **API con `TestClient`**: SQLite en memoria y `fakeredis`. El ciclo de vida de un job (`queued → finished/failed`) se prueba con un **worker real de RQ** en modo *burst*, reemplazando solo la función de scraping.
- Los fixtures se regeneran con `python -m scripts.refresh_fixtures` cuando el sitio cambia.

## Decisiones técnicas

- **Selenium en vez de requests/BeautifulSoup**: necesario para sitios que renderizan con JavaScript. Para optimizar se desactivan las imágenes y se usan esperas explícitas.
- **Extracción separada de normalización**: Selenium obtiene textos crudos y funciones puras los convierten. La lógica de conversión se testea sin navegador.
- **RQ en vez de Celery**: más simple (solo Redis, sin broker adicional) y suficiente para jobs de scraping. Celery tendría sentido con flujos complejos (chains, chords) o varios brokers.
- **Upsert por clave natural** (`INSERT … ON CONFLICT DO UPDATE`): re-scrapear es idempotente y actualiza precios/stock sin duplicar. Es atómico en la base, así que dos jobs concurrentes no chocan.
- **`Decimal` para precios**: el dinero no tolera los errores de redondeo de `float`. En el JSON se expone como número.
- **SQLite en modo WAL**: la API lee mientras el worker escribe. Con varios servidores se cambia `DATABASE_URL` a PostgreSQL sin tocar código.
- **`uvicorn_worker.UvicornWorker`**: `uvicorn.workers.UvicornWorker` está deprecado y el equipo de Uvicorn lo movió al paquete `uvicorn-worker` (misma clase).

### Posibles mejoras

- Migraciones con Alembic en lugar de `create_all`.
- Métricas (Prometheus) y alertas cuando un job falla con `SelectorNotFoundError`.
- Jobs programados (p. ej. `rq-scheduler` o un timer de systemd) para re-scrapear periódicamente.
- Scraping del detalle de cada libro (UPC, stock exacto, descripción).
- Autenticación y rate limiting en la API.

## Qué aprendí

- **Por qué Selenium y no solo `requests`**: en `quotes.toscrape.com/js` el HTML que envía el servidor no trae ninguna cita, solo un `<script>`. Entender *cuándo* hace falta un navegador real (y cuándo no) es la decisión más importante de un scraper.
- **Las esperas explícitas son la clave de la estabilidad**: `WebDriverWait` por un selector concreto elimina los fallos intermitentes que causan los `sleep()` fijos.
- **Un scraper debe fallar fuerte**: un sitio que cambia no lanza errores por sí solo; devuelve listas vacías. Convertir "no encontré nada" en un error explícito, con el selector y la URL, hace que el arreglo tome minutos y no días.
- **Separar API y trabajo pesado con una cola**: la API responde en milisegundos y los workers escalan de forma independiente. Encolar la tarea por nombre (`"app.queue.tasks.scrape_job"`) evita que la API cargue Selenium.
- **Diferencias de plataforma**: Gunicorn y el worker de RQ dependen de `fork()`, que no existe en Windows. Eso explica por qué en producción se usa Linux y por qué el aislamiento por proceso protege al worker de un Chrome que se cuelga.
- **Gunicorn + Uvicorn**: Gunicorn gestiona procesos (reinicios, recarga en caliente, reciclado para fugas de memoria) y Uvicorn aporta el servidor ASGI asíncrono que necesita FastAPI.
- **Detalles que muerden en producción**: SQLite no guarda zona horaria (agregué un tipo que siempre devuelve UTC); Chrome en Docker necesita `shm_size` grande; robots.txt tiene reglas formales para errores 4xx/5xx (RFC 9309); y fijar versiones de imágenes evita sorpresas.
- **Testear sin internet**: guardar el DOM renderizado como fixture y simular cambios del sitio con JavaScript permite probar el caso "el sitio cambió" de forma determinista.
