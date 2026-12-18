"""T23 — live-view continuo: relay MJPEG edge→Redis→API→cliente.

El edge empuja frames JPEG a ``POST /edge/live-frame/`` con
``stream:true`` → la API los guarda en Redis ``amasuia:livef:{cam}``
(SETEX, sin storage — son efímeros, nunca evidencia). Los endpoints
``*/live-stream/`` sirven ``multipart/x-mixed-replace`` leyendo el
último frame — latencia ~300ms, sin SFU ni WebRTC infra.

Auth idéntica al live-frame: citizen (owner) y police (scope) con
audit-on-read. El stream nunca toca el ledger ni deliveries.
"""

import asyncio
import base64
import logging

from fastapi import HTTPException
from fastapi.responses import StreamingResponse

from app.core.cache import get_redis
from app.domains.vigilancia.models import Site

log = logging.getLogger(__name__)

POLL_S = 0.15
MAX_STREAM_S = 120  # corta el stream si el cliente no desconecta


def require_clear_live_allowed(site: Site | None) -> None:
    """La vista en vivo heredada acepta JPEG y no es compatible con E2E."""
    if site is None:
        raise HTTPException(404, "sitio no encontrado")
    if site.evidence_pubkey:
        raise HTTPException(403, "vista en vivo en claro deshabilitada para sitio E2E")


def live_key(camera_id: int) -> str:
    return f"amasuia:livef:{camera_id}"


async def push_frame(camera_id: int, jpeg: bytes) -> None:
    """Guarda el frame vivo en Redis (lo llama el endpoint edge).
    Base64: el client Redis corre con decode_responses y el JPEG
    binario no sobrevive utf-8."""
    import base64

    try:
        await get_redis().set(
            live_key(camera_id), base64.b64encode(jpeg).decode(), ex=15
        )
    except Exception as e:
        log.debug("live stream push falló cam=%s: %s", camera_id, e)


async def mjpeg_stream(camera_id: int):
    """Generador MJPEG: emite un frame por cada actualización del edge.

    Sin frame nuevo → silencio (el <img>/canvas del cliente conserva
    el último). Keepalive cada ~2s con un boundary vacío evita que
    proxies corten por inactividad."""
    last = None
    idle_ticks = 0
    elapsed = 0.0
    while elapsed < MAX_STREAM_S:
        try:
            raw = await get_redis().get(live_key(camera_id))
            data = base64.b64decode(raw) if raw else None
        except Exception:
            data = None
        if data and data != last:
            last = data
            idle_ticks = 0
            yield (
                b"--frame\r\nContent-Type: image/jpeg\r\n"
                + f"Content-Length: {len(data)}\r\n\r\n".encode()
                + data
                + b"\r\n"
            )
        else:
            idle_ticks += 1
            if idle_ticks % 14 == 0:  # ~2s sin frame → keepalive
                yield b"--frame\r\nContent-Type: text/plain\r\n\r\n\n"
        await asyncio.sleep(POLL_S)
        elapsed += POLL_S


def stream_response(camera_id: int) -> StreamingResponse:
    return StreamingResponse(
        mjpeg_stream(camera_id),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store"},
    )
