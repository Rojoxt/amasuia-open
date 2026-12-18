"""Eventos del ciudadano: listado, media firmada, purge ARCO.

Extraído de router.py (split por dominio).
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import imaging
from app.core.auth import (
    require_user,
)
from app.core.storage import get_storage
from app.database import get_db
from app.domains.vigilancia import evidence
from app.domains.vigilancia.models import (
    AuditLog,
    Camera,
    Event,
    MediaJob,
    Site,
)

log = logging.getLogger(__name__)

router = APIRouter()


@router.get("/events/my/")
async def my_events(
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> list[dict]:
    """Evidencia guardada del ciudadano: eventos propios con
    snapshot/clip disponible para descargar (T47+/evidencia)."""
    # Todos los sitios del ciudadano — con LIMIT 1 solo el primer
    # sitio aparecía y la evidencia de sitios adicionales (hogar +
    # negocio + sitios sim) era invisible para el dueño.
    site_ids = (
        (
            await db.execute(
                select(Site.id).where(Site.owner_user_id == str(claims["sub"]))
            )
        )
        .scalars()
        .all()
    )
    if not site_ids:
        return []
    q = (
        select(Event, Camera.name)
        .join(Camera, Event.camera_id == Camera.id)
        .where(Event.site_id.in_(site_ids))
        .order_by(Event.ts.desc())
        .limit(limit)
    )
    rows = (await db.execute(q)).all()
    return [
        {
            "id": ev.id,
            "camera_id": ev.camera_id,
            "camera_name": cam_name,
            "ts": ev.ts.isoformat(),
            "source": ev.source,
            "objects": ev.objects or [],
            "has_snapshot": bool(ev.snapshot_key),
            "has_clip": bool(ev.clip_key),
            "status": ev.status,
            # T34: ciphertext + content-key envuelta al ciudadano —
            # el cliente desenvuelve con su privkey y descifra.
            "enc_scheme": ev.enc_scheme,
            "wrapped_keys": ev.wrapped_keys,
        }
        for ev, cam_name in rows
    ]


@router.get("/events/{event_id}/media/{kind}/")
async def my_event_media(
    event_id: int,
    kind: str,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> Response:
    """Descarga directa del snapshot/clip de un evento propio —
    el propietario no necesita intermediario policial para ver SU
    evidencia (audit-on-read igual que staff)."""
    if kind not in ("snapshot", "clip", "clip_web", "poster", "redacted", "thumb"):
        raise HTTPException(404, "tipo inválido")
    ev = await db.get(Event, event_id)
    if not ev:
        raise HTTPException(404, "evento no encontrado")
    site = await db.get(Site, ev.site_id)
    if not site or site.owner_user_id != str(claims["sub"]):
        raise HTTPException(403, "el evento no es de tu sitio")
    if kind == "thumb":
        # T34: ciphertext no es miniaturizable server-side — se sirve
        # el blob tal cual; el cliente lo desenvuelve con su privkey.
        if ev.enc_scheme:
            if not ev.snapshot_key:
                raise HTTPException(404, "sin snapshot para miniatura")
            data = await get_storage().get(ev.snapshot_key)
            if data is None:
                raise HTTPException(404, "binario no disponible")
            return Response(
                content=data,
                media_type="application/octet-stream",
                headers={"Cache-Control": "private, max-age=3600"},
            )
        # Miniatura bajo demanda (la galería no debe descargar el JPEG
        # original completo por tarjeta): se genera una vez y se cachea
        # en storage como thumbs/ev{id}.jpg. Derivado, no evidencia —
        # el audit-log de vista no aplica.
        key = f"thumbs/ev{ev.id}.jpg"
        data = await get_storage().get(key)
        if data is None:
            if not ev.snapshot_key:
                raise HTTPException(404, "sin snapshot para miniatura")
            orig = await get_storage().get(ev.snapshot_key)
            if orig is None:
                raise HTTPException(404, "binario no disponible")
            data = imaging.thumbnail(orig)
            if data is None:
                raise HTTPException(422, "snapshot ilegible")
            try:
                await get_storage().put_at(key, data)
            except Exception:
                pass  # el thumb se sirve igual aunque el cache falle
        return Response(
            content=data,
            media_type="image/jpeg",
            headers={"Cache-Control": "private, max-age=3600"},
        )
    if kind == "redacted":
        # Copia difuminada del worker (T67) — compartible a terceros.
        key = f"redacted/ev{ev.id}.jpg"
        data = await get_storage().get(key)
        if data is None:
            raise HTTPException(404, "aún no hay copia redactada")
        db.add(
            AuditLog(
                actor_user_id=str(claims["sub"]),
                action="view_evidence",
                resource="event_redacted",
                resource_id=str(event_id),
                detail={"self_service": True},
            )
        )
        await db.commit()
        return Response(
            content=data,
            media_type="image/jpeg",
            headers={"Cache-Control": "no-store"},
        )
    if kind in ("clip_web", "poster"):
        # Derivado del worker (T62): mp4 H.264 web + poster JPEG.
        job = (
            (
                await db.execute(
                    select(MediaJob)
                    .where(
                        MediaJob.event_id == ev.id,
                        MediaJob.kind == "transcode",
                        MediaJob.status == "done",
                    )
                    .order_by(MediaJob.id.desc())
                )
            )
            .scalars()
            .first()
        )
        field = "web_key" if kind == "clip_web" else "poster_key"
        key = (job.result or {}).get(field) if job else None
        if not key:
            raise HTTPException(404, "derivado aún en procesamiento")
    else:
        key = ev.snapshot_key if kind == "snapshot" else ev.clip_key
        if not key:
            raise HTTPException(404, f"el evento no tiene {kind}")
    data = await get_storage().get(key)
    if data is None:
        raise HTTPException(404, "binario no disponible")
    db.add(
        AuditLog(
            actor_user_id=str(claims["sub"]),
            action="view_evidence",
            resource=f"event_{kind}",
            resource_id=str(event_id),
            detail={"self_service": True},
        )
    )
    await db.commit()
    if ev.enc_scheme:
        # El blob es ciphertext E2E — declararlo image/jpeg hacía que
        # un visor directo intentara renderizar bytes XSalsa20.
        media_type = "application/octet-stream"
    else:
        media_type = (
            "image/jpeg" if kind in ("snapshot", "poster") else "video/mp4"
        )
    return Response(
        content=data,
        media_type=media_type,
        headers={"Cache-Control": "no-store"},
    )


@router.get("/events/{event_id}/verify/")
async def my_event_verify(
    event_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """El propietario verifica la cadena de custodia de SU evidencia —
    recalcula hash, firma Ed25519 y eslabones previo/siguiente igual
    que /evidence/verify/ de staff (T40: verificable sin confiar en
    el operador)."""
    ev = await db.get(Event, event_id)
    if not ev:
        raise HTTPException(404, "evento no encontrado")
    site = await db.get(Site, ev.site_id)
    if not site or site.owner_user_id != str(claims["sub"]):
        raise HTTPException(403, "el evento no es de tu sitio")
    db.add(
        AuditLog(
            actor_user_id=str(claims["sub"]),
            action="verify_evidence",
            resource="event",
            resource_id=str(event_id),
            detail={"self_service": True},
        )
    )
    await db.commit()
    return await evidence.verify_event(db, ev)


class PurgeMediaIn(BaseModel):
    event_ids: list[int] = Field(min_length=1, max_length=200)


@router.post("/events/purge-media/")
async def purge_my_events_media(
    body: PurgeMediaIn,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Borrado de media por el propietario (selección múltiple en la
    galería). El EVENTO firmado y la cadena de hash sobreviven — solo
    se destruyen los binarios. Se respetan los mismos holds que la
    retención: caso abierto/tracking y entrega vigente a autoridad."""
    from app.worker import _has_active_delivery, _has_open_incident, purge_event_media

    rows = (
        (
            await db.execute(
                select(Event)
                .join(Site, Event.site_id == Site.id)
                .where(
                    Event.id.in_(body.event_ids),
                    Site.owner_user_id == str(claims["sub"]),
                )
            )
        )
        .scalars()
        .all()
    )
    found = {e.id for e in rows}
    skipped = [
        {"event_id": i, "reason": "not_found"} for i in body.event_ids if i not in found
    ]
    purged = []
    for ev in rows:
        if ev.media_purged_at is not None or not (ev.snapshot_key or ev.clip_key):
            skipped.append({"event_id": ev.id, "reason": "already_purged"})
            continue
        if await _has_open_incident(db, ev.id):
            skipped.append({"event_id": ev.id, "reason": "open_incident"})
            continue
        if await _has_active_delivery(db, ev.id):
            skipped.append({"event_id": ev.id, "reason": "legal_hold"})
            continue
        await purge_event_media(db, ev)
        # Las llaves se limpian para que la galería deje de ofrecer
        # medios que ya no existen — el registro y su firma quedan.
        ev.snapshot_key = None
        ev.clip_key = None
        purged.append(ev.id)
    db.add(
        AuditLog(
            actor_user_id=str(claims["sub"]),
            action="config_change",
            resource="event_media_purge",
            detail={"purged": purged, "skipped": len(skipped)},
        )
    )
    await db.commit()
    return {"purged": purged, "skipped": skipped}
