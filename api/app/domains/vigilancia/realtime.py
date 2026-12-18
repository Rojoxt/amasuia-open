"""Realtime para el dashboard policial (R24 spec).

El ingest publica cada incidente nuevo/actualizado al canal Redis
`amasuia:incidents`; el WS `/vigilancia/realtime/` lo reenvía a los
operadores staff autenticados. Outbound-only, escala con Redis pub/sub.
"""

import asyncio
import json
import logging

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import POLICE_ROLES, _claim_districts, verify_staff_token
from app.core.cache import get_redis
from app.database import get_db
from app.domains.vigilancia.models import Site, StaffDistrict

log = logging.getLogger(__name__)

router = APIRouter(tags=["realtime"])

CHANNEL = "amasuia:incidents"


async def publish_incident(payload: dict) -> None:
    """Publica un incidente al canal (llamado desde el ingest)."""
    try:
        await get_redis().publish(CHANNEL, json.dumps(payload))
    except Exception as e:
        log.warning("realtime publish falló: %s", e)


async def _authority_districts(db: AsyncSession, claims: dict) -> frozenset[str]:
    """Distritos de la autoridad: claims del JWT + asignaciones en BD
    (misma unión que `_resolve_scope` del REST — N6 doble opt-in)."""
    districts = _claim_districts(claims)
    sub = str(claims.get("sub"))
    rows = (
        (
            await db.execute(
                select(StaffDistrict.district_code).where(StaffDistrict.user_sub == sub)
            )
        )
        .scalars()
        .all()
    )
    return districts | frozenset(rows)


async def _site_visible_to_districts(
    db: AsyncSession,
    site_id: int | None,
    districts: frozenset[str],
    cache: dict[int, bool],
) -> bool:
    """Misma regla que `incident_where`: sitio opted-in municipal y su
    distrito dentro del scope. Fail-closed: sitio/distrito desconocido
    o mensaje sin site_id → no se reenvía a la autoridad."""
    if site_id is None:
        return False
    if site_id in cache:
        return cache[site_id]
    site = await db.get(Site, site_id)
    ok = bool(site and site.municipal_opt_in and site.district_code in districts)
    cache[site_id] = ok
    return ok


@router.websocket("/vigilancia/realtime/")
async def realtime_ws(websocket: WebSocket, db: AsyncSession = Depends(get_db)) -> None:
    """WS staff: stream de incidentes en tiempo real.

    Auth: el operador envía el JWT staff como subprotocolo
    `Sec-WebSocket-Protocol: bearer.<token>` (recomendado — la query
    string queda en access logs) o como `?token=<jwt>` (legacy).
    La admin key también funciona en ambos canales.

    Scope: la autoridad (rol policial) solo recibe incidentes de
    sitios `municipal_opt_in` en sus distritos — el mismo filtro que
    el REST (antes el WS reenviaba el feed nacional completo)."""
    subprotocol = websocket.headers.get("sec-websocket-protocol", "")
    if subprotocol.startswith("bearer."):
        token = subprotocol[len("bearer.") :]
    else:
        token = websocket.query_params.get("token", "")
    claims = verify_staff_token(token) if token else None
    if not claims:
        await websocket.close(code=4401, reason="token inválido o sin acceso")
        return
    # R24: el feed de incidentes es del dashboard policial — un staff
    # municipal sin rol de autoridad no debe recibir el stream.
    districts: frozenset[str] | None = None
    if claims.get("sub") != "admin-key":
        roles = {str(r).lower() for r in claims.get("roles", [])}
        if claims.get("role"):
            roles.add(str(claims["role"]).lower())
        if not roles & POLICE_ROLES:
            await websocket.close(code=4403, reason="se requiere rol de autoridad")
            return
        # N6: la autoridad queda limitada a sus distritos (claims +
        # StaffDistrict en BD). Vacío = no recibe nada (fail-closed,
        # igual que el REST que le devuelve []).
        districts = await _authority_districts(db, claims)
    # RFC 6455: el servidor debe hacer echo del subprotocolo ofrecido
    # por el cliente (bearer.<jwt>), no de un nombre distinto.
    await websocket.accept(subprotocol=subprotocol or None)
    pubsub = get_redis().pubsub()
    await pubsub.subscribe(CHANNEL)
    scope_cache: dict[int, bool] = {}
    # El loop solo lee pubsub: sin un receive concurrente el handler
    # nunca se entera de que el cliente se fue y queda colgado — en
    # shutdown/reload uvicorn espera la tarea indefinidamente
    # ("Waiting for background tasks"). Este recv_task detecta el
    # disconnect (o cualquier frame del cliente) y saca al loop.
    recv_task = asyncio.create_task(websocket.receive_text())
    try:
        while True:
            if recv_task.done():
                recv_task.result()  # levanta WebSocketDisconnect
                # Frame de texto inesperado del cliente: lo ignoramos
                # y seguimos escuchando.
                recv_task = asyncio.create_task(websocket.receive_text())
            msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if msg and msg.get("data"):
                data = msg["data"]
                text = data if isinstance(data, str) else data.decode()
                if districts is not None:
                    try:
                        site_id = json.loads(text).get("site_id")
                        visible = await _site_visible_to_districts(
                            db, site_id, districts, scope_cache
                        )
                    except Exception as e:
                        log.warning("realtime scope check falló: %s", e)
                        visible = False
                    if not visible:
                        await asyncio.sleep(0.05)
                        continue
                # decode_responses=True → data ya es str; .decode() solo
                # aplica si el cliente se construye sin decode_responses.
                try:
                    await websocket.send_text(text)
                except WebSocketDisconnect:
                    raise
                except Exception as e:
                    # Un mensaje corrupto no debe tirar el stream de
                    # todos los operadores conectados.
                    log.warning("realtime send falló: %s", e)
            await asyncio.sleep(0.05)
    except WebSocketDisconnect:
        pass
    finally:
        recv_task.cancel()
        await pubsub.unsubscribe(CHANNEL)
        await pubsub.aclose()
