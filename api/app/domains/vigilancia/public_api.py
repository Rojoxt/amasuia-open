"""Superficie pública/ops sin auth o con rate-limit.

Extraído de router.py (split por dominio).
"""

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy import Numeric, cast, func, select
from sqlalchemy.dialects.postgresql import JSONPATH
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import imaging
from app.core.auth import (
    require_platform,
)
from app.core.cache import get_redis
from app.core.storage import get_storage
from app.database import get_db
from app.domains.vigilancia.helpers import (
    _geom_geojson_public,
)
from app.domains.vigilancia.models import (
    Camera,
    ChatMessage,
    ContactRequest,
    Detection,
    Event,
    Incident,
    MediaJob,
    Site,
)
from app.domains.vigilancia.schemas import (
    ContactIn,
)

log = logging.getLogger(__name__)

router = APIRouter()


@router.get("/map/density/")
async def map_density(request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    """Densidad pública de la red — solo sitios con municipal_opt_in.

    Agrega cámaras en celdas de ~1.1km (geom redondeada a 2 decimales):
    nunca expone coordenadas exactas ni cámaras individuales (N6).
    """
    from app.core.ratelimit import allowed

    ip = request.client.host if request.client else "unknown"
    if not await allowed(f"mapdensity:{ip}", limit=30, window_s=60):
        raise HTTPException(429, "demasiadas solicitudes — intenta más tarde")
    geom = func.coalesce(Camera.geom, Site.geom)
    expr_lat = func.round(func.ST_Y(geom).cast(Numeric), 2)
    expr_lon = func.round(func.ST_X(geom).cast(Numeric), 2)
    q = (
        select(
            expr_lat.label("lat"),
            expr_lon.label("lon"),
            func.count().label("count"),
        )
        .join(Site, Camera.site_id == Site.id)
        .where(Site.municipal_opt_in.is_(True))
        .where(Camera.status != "removed")
        .where(func.coalesce(Camera.geom, Site.geom).isnot(None))
        .group_by(expr_lat, expr_lon)
    )
    cells = [
        {"lat": float(r.lat), "lon": float(r.lon), "count": r.count}
        for r in (await db.execute(q)).all()
    ]
    total = await db.scalar(
        select(func.count())
        .select_from(Camera)
        .join(Site, Camera.site_id == Site.id)
        .where(Site.municipal_opt_in.is_(True))
        .where(Camera.status != "removed")
    )
    return {"cells": cells, "total": total or 0, "cell_km": 1.1}


@router.get("/compat/")
async def compat_matrix(
    request: Request,
    brand: str | None = Query(None, max_length=40),
    model: str | None = Query(None, max_length=80),
) -> dict:
    """Matriz de compatibilidad por marca (y modelo si hay match).

    Datos no sensibles — público. La app la usa en el onboarding para
    decirle al usuario si su cámara entra por eventos, polling o XVR."""
    import yaml

    from app.core.ratelimit import allowed

    ip = request.client.host if request.client else "unknown"
    if not await allowed(f"compat:{ip}", limit=30, window_s=60):
        raise HTTPException(429, "demasiadas solicitudes — intenta más tarde")

    path = Path(__file__).resolve().parents[2] / "data" / "compat-matrix.yaml"
    with open(path, encoding="utf-8") as f:
        matrix = yaml.safe_load(f)
    brands = matrix.get("brands", {})
    if brand:
        key = brand.lower()
        entry = brands.get(key)
        return {
            "version": matrix.get("version"),
            "brand": key,
            "supported": entry is not None,
            "adapter": (entry or {}).get("adapter"),
            "entry": entry,
            "model": model,
        }
    return {
        "version": matrix.get("version"),
        "updated": matrix.get("updated"),
        "brands": brands,
        "totals": matrix.get("totals"),
        "deployment_notes": matrix.get("deployment_notes"),
    }


@router.post("/contact/", status_code=201)
async def contact_request(
    body: ContactIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Registra un lead de contacto. Público, rate-limit 5/hora por IP."""
    from app.core.ratelimit import allowed

    ip = request.client.host if request.client else "unknown"
    if not await allowed(f"amasuia:contact:{ip}", limit=5, window_s=3600):
        raise HTTPException(429, "demasiadas solicitudes — intenta más tarde")
    lead = ContactRequest(
        nombre=body.nombre,
        email=body.email,
        telefono=body.telefono,
        organizacion=body.organizacion,
        mensaje=body.mensaje,
    )
    db.add(lead)
    await db.commit()
    log.info("contacto #%s: %s <%s>", lead.id, lead.nombre, lead.email)
    return {"id": lead.id, "status": "received"}


@router.get("/contact/")
async def contact_list(
    status: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_platform),
) -> list[dict]:
    """Leads de contacto — solo plataforma (PII: nombre/email/teléfono)."""
    q = select(ContactRequest).order_by(ContactRequest.id.desc()).limit(200)
    if status:
        q = q.where(ContactRequest.status == status)
    rows = (await db.execute(q)).scalars().all()
    return [
        {
            "id": c.id,
            "nombre": c.nombre,
            "email": c.email,
            "telefono": c.telefono,
            "organizacion": c.organizacion,
            "mensaje": c.mensaje,
            "status": c.status,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }
        for c in rows
    ]


@router.get("/public/stats/")
async def public_stats(request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    """Métricas públicas MEDIDAS de la red para la landing — reemplaza
    los números estáticos de marketing por datos reales de la DB.
    Rate-limit por IP; solo conteos agregados, cero PII ni ubicación."""
    from app.core.ratelimit import allowed

    ip = request.client.host if request.client else "unknown"
    if not await allowed(f"pubstats:{ip}", limit=30, window_s=60):
        raise HTTPException(429, "demasiadas solicitudes")

    cameras_active = await db.scalar(
        select(func.count()).select_from(Camera).where(Camera.status == "active")
    )
    events_total = await db.scalar(select(func.count()).select_from(Event))
    incidents_total = await db.scalar(select(func.count()).select_from(Incident))
    sites_federated = await db.scalar(
        select(func.count()).select_from(Site).where(Site.municipal_opt_in.is_(True))
    )
    # Latencia real evento→incidente (promedio sobre first_event)
    avg_latency = await db.scalar(
        select(func.avg(func.extract("epoch", Incident.opened_at - Event.ts)))
        .join(Event, Incident.first_event_id == Event.id)
        .where(Incident.opened_at.is_not(None))
    )
    return {
        "cameras_active": cameras_active or 0,
        "events_processed": events_total or 0,
        "incidents_total": incidents_total or 0,
        "sites_federated": sites_federated or 0,
        "avg_event_to_incident_s": round(float(avg_latency), 1)
        if avg_latency is not None
        else None,
        "measured_at": datetime.now(UTC).isoformat(),
    }


@router.get("/ops/metrics/")
async def ops_metrics(
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_platform),
) -> dict:
    """Métricas operativas (plataforma): salud de la cola de media (T67
    backpressure) y tasa de falsos positivos observada (T66) — base
    del reporte de calidad sin dataset etiquetado todavía."""
    pending = await db.scalar(
        select(func.count(MediaJob.id)).where(
            MediaJob.status.in_(("queued", "running"))
        )
    )
    failed = await db.scalar(
        select(func.count(MediaJob.id)).where(MediaJob.status == "failed")
    )
    resolved = await db.scalar(
        select(func.count(Incident.id)).where(Incident.status == "resolved")
    )
    false_pos = await db.scalar(
        select(func.count(Incident.id)).where(Incident.status == "false_positive")
    )
    detections = await db.scalar(select(func.count(Detection.id)))
    try:
        dropped = int(await get_redis().get("amasuia:mediaq:dropped") or 0)
    except Exception:
        dropped = None
    closed = (resolved or 0) + (false_pos or 0)
    runtime = ChatMessage.meta["runtime"]
    approvals = runtime["approvals"]
    calls = runtime["tool_calls"]
    counts = [func.count().label("turns")]
    for decision in ("timeout", "denied", "pending", "approved"):
        counts.append(
            func.count()
            .filter(approvals.contains([{"decision": decision}]))
            .label(f"approval_{decision}")
        )
    for name, tool, key in (
        ("evidence", "amasuia_create_evidence_request", "id"),
        ("support", "amasuia_escalate_to_human", "ticket_id"),
    ):
        attempted = calls.contains([{"name": tool}])
        path = (
            f'$[*] ? (@.name == "{tool}" && @.result.{key}.type() == "number"'
            f' && @.result.{key} > 0)'
        )
        receipt = func.jsonb_path_exists(calls, cast(path, JSONPATH))
        counts.extend((
            func.count().filter(attempted).label(f"{name}_attempted"),
            func.count().filter(receipt).label(f"{name}_with_receipt"),
            func.count().filter(attempted & ~receipt).label(f"{name}_no_receipt"),
        ))
    chat = await db.execute(
        select(*counts).select_from(ChatMessage).where(
            ChatMessage.role == "assistant",
            ChatMessage.created_at >= datetime.now(UTC) - timedelta(hours=24),
        )
    )
    return {
        "chat_web_24h": dict(chat.mappings().one()),
        "mediaq_pending": pending or 0,
        "mediaq_failed": failed or 0,
        "mediaq_dropped": dropped,
        "detections_total": detections or 0,
        "incidents_resolved": resolved or 0,
        "incidents_false_positive": false_pos or 0,
        # Tasa de FP observada = lo que el operador/usuario cerró como
        # falso positivo sobre todo lo cerrado — proxy honesto de T66.
        "false_positive_rate": round(false_pos / closed, 4) if closed else None,
    }


@router.get("/public/cameras/")
async def public_cameras(
    request: Request, db: AsyncSession = Depends(get_db)
) -> list[dict]:
    """Listado público de cámaras con opt-in — solo metadatos
    comunitarios (nombre, zona, ubicación). Cero PII."""
    from app.core.ratelimit import allowed

    ip = request.client.host if request.client else "unknown"
    if not await allowed(f"pubcams:{ip}", limit=30, window_s=60):
        raise HTTPException(429, "demasiadas solicitudes — intenta más tarde")
    rows = (
        (
            await db.execute(
                select(Camera).where(
                    Camera.is_public.is_(True), Camera.status == "active"
                )
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": c.id,
            "name": c.name,
            "zone_hint": c.zone_hint,
            "geom": _geom_geojson_public(c.geom, c.id),
        }
        for c in rows
    ]


@router.get("/public/cameras/{camera_id}/snapshot/")
async def public_camera_snapshot(
    camera_id: int,
    request: Request,
    thumb: bool = Query(False),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Último snapshot de una cámara pública — sin auth (R37).

    Rate-limit por IP; el binario es el último frame ya almacenado por
    el pipeline de eventos — no se abre stream vivo ni se expone la
    cámara más allá de lo que el owner ya compartió."""
    from app.core.ratelimit import allowed

    ip = request.client.host if request.client else "unknown"
    if not await allowed(f"pubsnap:{ip}", limit=30, window_s=60):
        raise HTTPException(429, "demasiadas solicitudes")
    cam = await db.get(Camera, camera_id)
    if not cam or not cam.is_public or cam.status != "active":
        raise HTTPException(404, "cámara pública no encontrada")
    # T67: si existe derivado redactado (detect→redact en cámara
    # pública) el público ve la copia difuminada — caras/placas no se
    # exponen aunque el owner haya optado por federar la cámara.
    red_ev = (
        await db.execute(
            select(MediaJob.event_id)
            .join(Event, MediaJob.event_id == Event.id)
            .where(
                Event.camera_id == cam.id,
                MediaJob.kind == "redact",
                MediaJob.status == "done",
            )
            .order_by(MediaJob.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if red_ev is not None:
        data = await get_storage().get(f"redacted/ev{red_ev}.jpg")
        if data is not None:
            # ?thumb=1: listados públicos descargan el derivado
            # reducido (~480px), no el JPEG completo.
            if thumb:
                data = imaging.thumbnail(data) or data
            return Response(
                content=data,
                media_type="image/jpeg",
                headers={
                    "Cache-Control": "public, max-age=30",
                    "X-Redacted": "true",
                },
            )
    snap_key = (
        await db.execute(
            select(Event.snapshot_key)
            .where(Event.camera_id == cam.id, Event.snapshot_key.is_not(None))
            .order_by(Event.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if not snap_key:
        raise HTTPException(404, "sin imagen disponible")
    data = await get_storage().get(snap_key)
    if data is None:
        raise HTTPException(404, "imagen no disponible")
    if thumb:
        data = imaging.thumbnail(data) or data
    return Response(
        content=data,
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=30", "X-Redacted": "false"},
    )
