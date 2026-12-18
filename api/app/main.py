"""Entrypoint FastAPI de amasuia-api."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError

from app import __version__
from app.config import settings
from app.core.logging import setup_logging
from app.domains.auth.router import router as auth_router
from app.domains.geo.router import router as geo_router
from app.domains.health.router import router as health_router
from app.domains.vigilancia.downloads_api import (
    staff_router as downloads_staff_router,
)
from app.domains.vigilancia.edge import router as edge_router
from app.domains.vigilancia.legal_api import staff_router as legal_staff_router
from app.domains.vigilancia.media import router as media_router
from app.domains.vigilancia.realtime import router as realtime_router
from app.domains.vigilancia.router import router as vigilancia_router
from app.domains.vigilancia.staff import router as staff_router

setup_logging()
settings.validate_production()


async def _watchdog_loop() -> None:
    """T42: barrido periódico de salud de flota (agents stale→offline).
    T45: a cada NOTIFY_INTERVAL_S também corre `notify_owners`, que
    alerta o propietario por WhatsApp sobre issues novos do fleet."""
    import time

    from app.database import SessionLocal
    from app.domains.vigilancia import watchdog

    last_notify = 0.0
    while True:
        try:
            async with SessionLocal() as session:
                await watchdog.sweep(session)
                now = time.monotonic()
                if now - last_notify >= watchdog.NOTIFY_INTERVAL_S:
                    await watchdog.notify_owners(session)
                    # alertas internas (ops): mismas cadencia, recipients
                    # distintos — el equipo actúa donde el owner no puede
                    await watchdog.notify_staff(session)
                    last_notify = now
        except Exception:
            logging.getLogger(__name__).exception("watchdog sweep falló")
        await asyncio.sleep(watchdog.SWEEP_INTERVAL_S)


@asynccontextmanager
async def _lifespan(app: FastAPI):
    task = asyncio.create_task(_watchdog_loop())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(
    title="amasuia-api",
    version=__version__,
    lifespan=_lifespan,
    docs_url="/docs" if settings.app_env == "development" else None,
)


@app.exception_handler(RequestValidationError)
async def _validation_exc(request: Request, exc: RequestValidationError):
    """422 serializable aunque el input sea binario.

    El handler por defecto de FastAPI corre `jsonable_encoder` sobre
    `exc.errors()` — si el `input` contiene bytes no-UTF8 (un body
    binario enviado con Content-Type incorrecto) lanza
    UnicodeDecodeError y el request termina en 500 en vez de 422."""
    errors = jsonable_encoder(
        exc.errors(),
        custom_encoder={
            bytes: lambda b: b.decode("utf-8", errors="replace"),
        },
    )
    return JSONResponse(status_code=422, content={"detail": errors})


_BIND_INPUT_MARKERS = (
    "out of int64 range",
    "invalid byte sequence for encoding",
    "invalid input for query argument",
)


@app.exception_handler(DBAPIError)
async def _dbapi_exc(request: Request, exc: DBAPIError):
    """Errores de bind causados por input del cliente -> 422.

    Pydantic valida `int` de Python (precision arbitraria): un path
    param como `99999999999999999999` pasa la validacion y revienta
    en el bind de asyncpg (`value out of int64 range`). Igual un str
    con `\\x00` (`invalid byte sequence for encoding "UTF8"`). Son
    errores del INPUT, no del servidor: 422. Cualquier otro
    DBAPIError (conexion caida, constraint, etc.) sigue siendo 500 —
    se re-lanza para no enmascarar fallos reales."""
    msg = str(getattr(exc, "orig", exc) or exc)
    if any(m in msg for m in _BIND_INPUT_MARKERS):
        return JSONResponse(
            status_code=422,
            content={"detail": "parámetro fuera de rango o inválido"},
        )
    raise exc


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list(),
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    # allow_credentials es obligatorio para que el navegador envíe la
    # cookie HttpOnly `amasuia_rt` en login/refresh/logout (auth por
    # cookie, modo web). Los orígenes ya son explícitos — nunca '*'.
    allow_credentials=True,
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-Request-ID",
        "X-Admin-API-Key",
        "X-Ingest-Key",
        "X-Device-Key",
        "X-Device-Id",
        "X-Auth-Mode",
    ],
)

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(vigilancia_router)
app.include_router(geo_router)
app.include_router(edge_router)
app.include_router(staff_router)
app.include_router(legal_staff_router)
app.include_router(downloads_staff_router)
app.include_router(media_router)
app.include_router(realtime_router)
