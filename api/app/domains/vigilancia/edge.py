"""Endpoints del edge: heartbeat + pull de configuración (R9, R30).

El agente (box/dhop/heop) hace polling ligero: heartbeat cada ~30s y
descarga su config de cámaras/reglas. Todo outbound-only — nada inbound.
"""

import base64
import hashlib
import logging
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.device_auth import get_agent
from app.core.storage import get_storage
from app.database import get_db
from app.domains.vigilancia import service, usage
from app.domains.vigilancia.helpers import _strip_url_credentials, caps_channel
from app.domains.vigilancia.models import (
    Agent,
    AuditLog,
    Camera,
    CameraRule,
    EvidenceRequest,
    EvidenceRequestTarget,
    IncidentEvent,
    PendingClip,
    Site,
)

log = logging.getLogger(__name__)

router = APIRouter(prefix="/vigilancia/edge", tags=["edge"])


@router.post("/heartbeat/")
async def heartbeat(
    body: dict,
    db: AsyncSession = Depends(get_db),
    agent: Agent = Depends(get_agent),
) -> dict:
    """Heartbeat del agente: reporta salud, caps, firmware.

    Payload: {firmware_ver?, caps?, cameras_healthy?: int}"""
    agent.last_seen_at = datetime.now(UTC)
    if agent.status in ("provisioning", "offline"):
        agent.status = "online"
    # Medición WAN atribuible (track 1): contadores acumulados por
    # operación — una fila por heartbeat, los deltas y resets se
    # resuelven en análisis.
    net = body.get("net_bytes")
    if isinstance(net, dict) and net:
        from app.domains.vigilancia.models import AgentNetSample

        clean = {
            str(k): int(v)
            for k, v in net.items()
            if isinstance(v, (int, float)) and v >= 0
        }
        if clean:
            db.add(AgentNetSample(agent_id=agent.id, counters=clean))
    if body.get("firmware_ver"):
        agent.firmware_ver = body["firmware_ver"]
    if body.get("caps"):
        new_caps = dict(body["caps"])
        claimed = new_caps.get("evidence_pubkey")
        if claimed:
            if agent.evidence_pubkey is None:
                # Pinning: la primera pubkey anunciada queda fijada —
                # sin esto, cualquiera con la device_key podía rotar
                # la clave y re-firmar el historial de evidencia.
                agent.evidence_pubkey = claimed
            elif claimed != agent.evidence_pubkey and (agent.caps or {}).get(
                "repin_requested"
            ):
                # Re-pin autorizado por el owner (spec GEO-IA A0): una
                # reinstalación legítima pierde la privada y genera una
                # nueva — el owner autoriza UNA rotación vía portal y el
                # siguiente heartbeat la fija. Audit trail completo.
                log.warning(
                    "agent %s: evidence_pubkey re-pinneada %s… → %s… "
                    "(autorizada por owner)",
                    agent.id,
                    agent.evidence_pubkey[:12],
                    claimed[:12],
                )
                db.add(
                    AuditLog(
                        actor_user_id=f"agent:{agent.id}",
                        action="evidence_key_repinned",
                        resource="agent",
                        resource_id=str(agent.id),
                        detail={
                            "old": agent.evidence_pubkey[:12],
                            "new": claimed[:12],
                        },
                    )
                )
                agent.evidence_pubkey = claimed
                caps = dict(agent.caps or {})
                caps.pop("repin_requested", None)
                agent.caps = caps
            elif claimed != agent.evidence_pubkey:
                log.warning(
                    "agent %s: intento de rotar evidence_pubkey %s… → %s… "
                    "rechazado (rotación requiere acción admin)",
                    agent.id,
                    agent.evidence_pubkey[:12],
                    claimed[:12],
                )
                db.add(
                    AuditLog(
                        actor_user_id=f"agent:{agent.id}",
                        action="pubkey_change_rejected",
                        resource="agent",
                        resource_id=str(agent.id),
                        detail={
                            "pinned": agent.evidence_pubkey[:12],
                            "claimed": claimed[:12],
                        },
                    )
                )
                new_caps["evidence_pubkey"] = agent.evidence_pubkey
        agent.caps = {**(agent.caps or {}), **new_caps}
    # last_ping por cámara: el campo que consume la app móvil. El
    # latido del agente no prueba que la cámara viva — ping solo a las
    # no marcadas offline (signal_lost ya las pone en offline). Antes
    # el heartbeat las pintaba todas vivas y una RTSP muerta se veía
    # "en línea". `cameras_status` opcional ({id: "ok"|"down"}) permite
    # reporte por cámara cuando el agente lo implemente.
    now = datetime.now(UTC).isoformat()
    cam_status = body.get("cameras_status") or {}
    cameras = (
        (await db.execute(select(Camera).where(Camera.site_id == agent.site_id)))
        .scalars()
        .all()
    )
    for cam in cameras:
        # 'removed' (soft-delete) e 'inactive' (pausada por el usuario)
        # son estados deliberados — un ping nunca los resucita.
        if cam.status in ("removed", "inactive"):
            continue
        reported = cam_status.get(str(cam.id))
        if reported in ("down", "offline"):
            cam.status = "offline"
            continue  # sin ping — la app la muestra caída, no viva
        if reported == "ok":
            cam.status = "active"
        if cam.status != "offline":
            cam.caps = {**(cam.caps or {}), "last_ping": now}
    await db.commit()
    return {
        "status": "ok",
        "agent_id": agent.id,
        "server_time": datetime.now(UTC).isoformat(),
    }


@router.get("/config/")
async def edge_config(
    db: AsyncSession = Depends(get_db),
    agent: Agent = Depends(get_agent),
) -> dict:
    """Config del sitio del agente: cámaras + reglas activas.

    El agente la usa para saber qué streams escuchar y qué reglas
    aplicar (zonas, líneas, dwell, horarios, audio)."""
    from app.config import settings
    from app.domains.vigilancia.models import Site

    site = await db.get(Site, agent.site_id)
    cameras = (
        (
            await db.execute(
                select(Camera).where(
                    Camera.site_id == agent.site_id,
                    Camera.status.notin_(["inactive", "removed"]),
                )
            )
        )
        .scalars()
        .all()
    )
    cam_ids = [c.id for c in cameras]
    rules: dict[int, list[dict]] = {}
    if cam_ids:
        rows = (
            (
                await db.execute(
                    select(CameraRule).where(
                        CameraRule.camera_id.in_(cam_ids),
                        CameraRule.enabled.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        for r in rows:
            rules.setdefault(r.camera_id, []).append(
                {"id": r.id, "kind": r.kind, "config": r.config}
            )
    return {
        "agent_id": agent.id,
        "site_id": agent.site_id,
        # Pubkey Ed25519 del manifiesto de modelos — el edge la usa
        # para verificar la firma de /models/ antes de confiar en
        # los sha256 internos (defensa contra manifiesto adulterado).
        "models_pubkey": settings.models_pubkey or None,
        # T34: pubkey X25519 del ciudadano — presente = el edge cifra
        # snapshot/clip con SealedBox y la nube solo ve ciphertext.
        "evidence_pubkey": site.evidence_pubkey if site else None,
        # E2E multi-dispositivo (fase 1): pubkeys X25519 activas del
        # dueño del sitio — el edge envuelve cada content-key para
        # TODAS (fase 2 las consume; hoy es aditivo e inofensivo).
        "e2e_recipients": await _e2e_recipients(db, site),
        "e2e_signed_recipients": {
            field: site.signed_e2e_policy[field] for field in ("payload", "signature")
        }
        if site and site.signed_e2e_policy
        else None,
        "cameras": [
            {
                "id": c.id,
                "name": c.name,
                "brand": c.brand,
                "model": c.model,
                "stream_main": c.stream_main,
                "stream_sub": c.stream_sub,
                "has_audio": c.has_audio,
                "has_analytics": c.has_analytics,
                "zone_hint": c.zone_hint,
                "rules": rules.get(c.id, []),
                # Umbral por cámara (caps.detection_sensitivity): 0-1,
                # más alto = más sensible. El edge lo invierte a conf.
                "detection_sensitivity": (c.caps or {}).get("detection_sensitivity"),
            }
            for c in cameras
        ],
    }


async def _e2e_recipients(db, site) -> list[dict]:
    """Pubkeys activas de dispositivos E2E del dueño del sitio."""
    if not site or not site.owner_user_id:
        return []
    from app.domains.vigilancia.models import E2EDevice

    rows = (
        (
            await db.execute(
                select(E2EDevice).where(
                    E2EDevice.owner_user_id == site.owner_user_id,
                    E2EDevice.status == "active",
                )
            )
        )
        .scalars()
        .all()
    )
    return [{"device_id": d.id, "pubkey": d.pubkey} for d in rows]


class EdgeCameraIn(BaseModel):
    """Alta de cámara por el propio edge (wizard de primer arranque).

    El edge descubre/provisiona el dispositivo en la LAN del hogar y lo
    registra bajo SU sitio con device_key — el ciudadano no tiene que
    abrir la web para darlo de alta. Las credenciales LAN jamás viajan:
    este payload solo lleva metadatos."""

    name: str | None = None
    brand: str | None = None
    model: str | None = None
    zone_hint: str | None = None  # IP del dispositivo o texto libre
    has_audio: bool = False
    stream_url: str | None = None
    # Metadata completa del fingerprint de provisión: deviceType,
    # machineName, serial, firmware, canales del XVR, canales con video
    # verificado, puertos abiertos, onvif… todo lo que el edge pudo
    # leer del equipo. Nunca credenciales (no salen del box).
    caps: dict | None = None


@router.post("/cameras/")
async def edge_register_camera(
    body: EdgeCameraIn,
    db: AsyncSession = Depends(get_db),
    agent: Agent = Depends(get_agent),
) -> dict:
    """Registra una cámara del sitio del agente. Dedup por IP+canal:
    mismo IP y mismo canal devuelve el id existente (el wizard es
    idempotente); mismo IP con canal distinto es otra cámara del
    XVR — un XVR de 16 canales da de alta 16 cámaras, no una."""
    # Dedup por IP+canal es check-then-insert: bajo concurrencia dos wizards
    # con la misma IP no veían la fila del otro y creaban cámaras
    # duplicadas (M27). Advisory lock por sitio serializa el alta —
    # omitido por dialecto en SQLite (tests); en Postgres un fallo
    # aborta la tx (fail-closed, ver service.pg_advisory_supported).
    if service.pg_advisory_supported(db):
        await db.execute(
            text("SELECT pg_advisory_xact_lock(7333, :site)"),
            {"site": agent.site_id},
        )
    src = f"{body.zone_hint or ''} {body.stream_url or ''}"
    ips = set(re.findall(r"\d+\.\d+\.\d+\.\d+", src))
    existing = (
        (
            await db.execute(
                select(Camera).where(
                    Camera.site_id == agent.site_id,
                    Camera.status != "removed",
                )
            )
        )
        .scalars()
        .all()
    )
    for cam in existing:
        known = set(
            re.findall(
                r"\d+\.\d+\.\d+\.\d+",
                f"{cam.zone_hint or ''} {cam.stream_main or ''}",
            )
        )
        if ips & known and caps_channel(cam.caps) == caps_channel(body.caps):
            changed = False
            for field in ("brand", "model"):
                val = getattr(body, field)
                if val and getattr(cam, field) != val:
                    setattr(cam, field, val)
                    changed = True
            if body.caps:
                merged = {**(cam.caps or {}), **body.caps}
                if merged != (cam.caps or {}):
                    cam.caps = merged
                    changed = True
            if changed:
                await db.commit()
            return {
                "id": cam.id,
                "name": cam.name,
                "status": cam.status,
                "deduped": True,
                "enriched": changed,
            }
    name = body.name or f"{body.brand or 'cámara'} {body.zone_hint or ''}".strip()
    cam = Camera(
        site_id=agent.site_id,
        agent_id=agent.id,
        name=name[:200],
        brand=body.brand,
        model=body.model,
        stream_main=_strip_url_credentials(body.stream_url),
        zone_hint=body.zone_hint,
        has_audio=body.has_audio,
        caps=body.caps or None,
        # Geo-IA spec B: las cámaras del XVR comparten la posición del
        # sitio — sin este fallback las 131 del piloto quedaron con
        # geom NULL y el matcher de tracking las ignora por completo.
        geom=(await db.get(Site, agent.site_id)).geom,
        status="active",
    )
    db.add(cam)
    db.add(
        AuditLog(
            actor_user_id=f"agent:{agent.id}",
            action="camera_registered_by_edge",
            resource="camera",
            resource_id="pending",
            detail={"name": cam.name, "brand": cam.brand, "zone_hint": cam.zone_hint},
        )
    )
    await db.commit()
    await db.refresh(cam)
    return {"id": cam.id, "name": cam.name, "status": cam.status}


class ClipIn(BaseModel):
    camera_id: int
    ts: datetime
    clip_b64: str
    event_id: int | None = None
    # T34: clip cifrado con la content-key del evento — el evento ya
    # trae wrapped_keys; aquí solo se marca el esquema.
    enc_scheme: str | None = None


@router.post("/clips/")
async def upload_clip(
    body: ClipIn,
    db: AsyncSession = Depends(get_db),
    agent: Agent = Depends(get_agent),
) -> dict:
    """Clip de evidencia del edge (T09/R3): mp4 de 8-12s del RTSP.

    Se almacena vía Storage (local en dev / S3 en prod) y se enlaza al
    evento si se indica `event_id`."""
    from app.core.storage import decode_b64, get_storage
    from app.domains.vigilancia.models import Event

    cam = await db.get(Camera, body.camera_id)
    if not cam or cam.site_id != agent.site_id:
        raise HTTPException(404, "cámara no encontrada")
    if cam.status in ("removed", "inactive"):
        # borrada o pausada por el usuario — el edge ya no debería
        # emitir clips suyos; evidencia histórica sigue legible.
        raise HTTPException(409, "cámara desactivada o eliminada")
    # Rechazar por tamaño ANTES de decodificar: un b64 enorme se
    # materializaba entero en memoria antes del check de 50MB.
    if len(body.clip_b64) > 70 * 1024 * 1024:  # ~50MB en base64
        raise HTTPException(413, "clip excede 50MB")
    try:
        data = decode_b64(body.clip_b64)
    except Exception:
        raise HTTPException(400, "clip_b64 inválido") from None
    if len(data) > 50 * 1024 * 1024:
        raise HTTPException(413, "clip excede 50MB")
    site = await db.get(Site, cam.site_id)
    if (
        site
        and site.evidence_pubkey
        and (body.enc_scheme != "e2e-v1" or len(data) <= 40 or data[4:8] == b"ftyp")
    ):
        raise HTTPException(400, "el sitio requiere un clip cifrado e2e-v1")
    # Idempotencia: el edge reintenta el upload cuando la respuesta
    # se pierde (p. ej. 504 del proxy tras escribir). Si el clip ya
    # existe para (cam, ts) — enlazado a un evento o pendiente —
    # devolver la key existente sin volver a almacenar.
    if body.event_id:
        dup_ev = await db.get(Event, body.event_id)
        if dup_ev and dup_ev.camera_id == cam.id and dup_ev.clip_key:
            return {"clip_key": dup_ev.clip_key, "camera_id": cam.id}
    else:
        dup = (
            await db.execute(
                select(Event.clip_key)
                .where(
                    Event.camera_id == cam.id,
                    Event.clip_key.isnot(None),
                    Event.ts.between(
                        body.ts - timedelta(minutes=2),
                        body.ts + timedelta(minutes=2),
                    ),
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if not dup:
            dup = (
                await db.execute(
                    select(PendingClip.clip_key)
                    .where(
                        PendingClip.camera_id == cam.id,
                        PendingClip.ts == body.ts,
                    )
                    .limit(1)
                )
            ).scalar_one_or_none()
        if dup:
            return {"clip_key": dup, "camera_id": cam.id}
    # T34: clip cifrado — el blob no es mp4 reproducible, se guarda
    # como binario; el media-worker debe saltearse (no decodifica).
    key = await get_storage().put("clips", data, "bin" if body.enc_scheme else "mp4")
    usage.bump(cam, bytes_n=len(data))
    linked_ev = None
    if body.event_id:
        ev = await db.get(Event, body.event_id)
        if ev and ev.camera_id == cam.id:
            ev.clip_key = key
            if body.enc_scheme and not ev.enc_scheme:
                ev.enc_scheme = body.enc_scheme
            linked_ev = ev
    else:
        # El edge sube el clip ANTES de flushear el evento (todavía
        # no tiene id de DB): enlazar por (cam,ts) — el evento sin
        # clip más cercano dentro de ±2min. Ventana generosa porque
        # el buffer puede retrasar el evento tras el clip.
        ts_epoch = body.ts.timestamp()
        ev = (
            await db.execute(
                select(Event)
                .where(
                    Event.camera_id == cam.id,
                    Event.clip_key.is_(None),
                    Event.ts.between(
                        body.ts - timedelta(minutes=2),
                        body.ts + timedelta(minutes=2),
                    ),
                )
                .order_by(func.abs(func.extract("epoch", Event.ts) - ts_epoch))
                .limit(1)
            )
        ).scalar_one_or_none()
        if ev:
            ev.clip_key = key
            if body.enc_scheme and not ev.enc_scheme:
                ev.enc_scheme = body.enc_scheme
            linked_ev = ev
        else:
            # El evento aún no llega (sigue en el buffer del edge):
            # encolar — ingest lo enlaza por (camera_id, ts).
            db.add(
                PendingClip(
                    camera_id=cam.id,
                    ts=body.ts,
                    clip_key=key,
                    enc_scheme=body.enc_scheme,
                )
            )
    await db.commit()
    if linked_ev is not None and not body.enc_scheme:
        # T60: cada clip con evento entra a la cola de procesamiento
        # (probe → transcode/detect). Idempotente por clip+versión.
        # Con enc_scheme el blob es ciphertext — nada que procesar
        # server-side (T34: la nube opera sobre ciphertext).
        from app.domains.vigilancia.mediaq import enqueue

        await enqueue(db, linked_ev.id, "probe")
    return {"clip_key": key, "camera_id": cam.id}


class LiveFrameIn(BaseModel):
    camera_id: int
    frame_b64: str
    # T23: stream=true → frame efímero a Redis para MJPEG live-stream
    # (no va a storage ni cuenta como live-frame persistido).
    stream: bool = False


@router.post("/live-frame/")
async def live_frame(
    body: LiveFrameIn,
    db: AsyncSession = Depends(get_db),
    agent: Agent = Depends(get_agent),
) -> dict:
    """Frame periódico del edge para live-view-lite (T23 parcial).

    Sobrescribe `live/cam{id}.jpg` — staff lo lee police-only con
    audit; nunca es evidencia (no va al ledger ni a deliveries)."""
    from app.core.storage import decode_b64, get_storage

    cam = await db.get(Camera, body.camera_id)
    if not cam or cam.site_id != agent.site_id:
        raise HTTPException(404, "cámara no encontrada")
    if cam.status in ("removed", "inactive"):
        raise HTTPException(409, "cámara desactivada o eliminada")
    from app.domains.vigilancia.live_stream import require_clear_live_allowed

    require_clear_live_allowed(await db.get(Site, cam.site_id))
    if len(body.frame_b64) > 3 * 1024 * 1024:  # ~2MB en base64
        raise HTTPException(413, "frame excede 2MB")
    try:
        data = decode_b64(body.frame_b64)
    except Exception:
        raise HTTPException(400, "frame_b64 inválido") from None
    if not data.startswith(b"\xff\xd8"):
        raise HTTPException(400, "frame no es JPEG")
    if body.stream:
        # Frame de stream MJPEG (T23): solo Redis, efímero — nunca
        # storage, nunca evidencia, nunca audit de lectura extra.
        from app.domains.vigilancia.live_stream import push_frame

        await push_frame(cam.id, data)
        return {"streamed": True}
    key = await get_storage().put_at(f"live/cam{cam.id}.jpg", data)
    usage.bump(cam, bytes_n=len(data))
    cam.caps = {**(cam.caps or {}), "live_frame_at": datetime.now(UTC).isoformat()}
    await db.commit()
    return {"stored": key}


@router.get("/evidence-requests/")
async def edge_evidence_requests(
    db: AsyncSession = Depends(get_db),
    agent: Agent = Depends(get_agent),
) -> dict:
    """Cola de solicitudes on-demand (R41 forward + R51 retro consentidas)
    para las cámaras del sitio del agente."""
    from app.domains.vigilancia.requests_api import expire_evidence_requests

    now = datetime.now(UTC)
    await expire_evidence_requests(db, now)
    # Retro: SOLO targets explícitamente consentidos por el dueño ('consented').
    # 'awaiting_consent' y 'denied' jamás se sirven al edge.
    rows = (
        await db.execute(
            select(EvidenceRequestTarget, EvidenceRequest)
            .join(
                EvidenceRequest,
                EvidenceRequestTarget.request_id == EvidenceRequest.id,
            )
            .join(Camera, EvidenceRequestTarget.camera_id == Camera.id)
            .where(
                Camera.site_id == agent.site_id,
                or_(
                    EvidenceRequest.search_mode != "live",
                    (EvidenceRequestTarget.agent_id == agent.id)
                    & (Camera.agent_id == agent.id)
                    & ((agent.caps or {}).get("live_search_v1") is True)
                    & (EvidenceRequestTarget.status == "consented"),
                ),
                EvidenceRequestTarget.status.in_(["queued", "consented"]),
                EvidenceRequest.status.in_(["pending", "partial"]),
                EvidenceRequest.expires_at > now,
                or_(
                    EvidenceRequest.search_mode.not_in(("retro", "live")),
                    Camera.assist_reports.is_(True),
                ),
            )
            .order_by(EvidenceRequest.created_at)
        )
    ).all()
    await db.commit()
    return {
        "requests": [
            {
                "target_id": t.id,
                "request_id": r.id,
                "camera_id": t.camera_id,
                "search_mode": r.search_mode,
                "status": t.status,
                "requester_pubkey": r.reporter_pubkey
                if r.search_mode == "live"
                else None,
                "color_hint": "white"
                if r.search_mode == "live" and r.note == "En vivo · blanco"
                else None,
                "ts_from": r.ts_from.isoformat() if r.ts_from else None,
                "ts_to": r.ts_to.isoformat() if r.ts_to else None,
                "class_hint": r.class_hint,
                "lat": r.lat,
                "lon": r.lon,
                "radius_m": r.radius_m,
                "note": r.note,
                "incident_id": r.incident_id,
                # R51: pubkey del reporter — los matches retro se sellan
                # para ella (no para el dueño de la cámara). NULL = el
                # edge debe reportar e2e_unavailable, jamás subir claro.
                "reporter_pubkey": r.reporter_pubkey,
                "expires_at": r.expires_at.isoformat(),
            }
            for t, r in rows
        ]
    }


class EvidenceRespondIn(BaseModel):
    outcome: str = "captured"  # captured|no_match|skipped|failed
    snapshot_b64: str | None = None
    description_ciphertext: str | None = Field(default=None, max_length=4096)
    clip_key: str | None = None
    enc_scheme: str | None = None
    wrapped_keys: dict | None = None
    detail: dict | None = None
    final: bool = True
    # Custodia: el edge firma la captura on-demand igual que un evento
    # de ingest (ts = reloj del edge; firma Ed25519 sobre el contenido
    # canónico, incluido el b64 del blob que se almacena).
    ts: datetime | None = None
    signature_sha256: str | None = None
    signature_ed25519: str | None = None


@router.post("/evidence-requests/{target_id}/respond/")
async def edge_evidence_respond(
    target_id: int,
    body: EvidenceRespondIn,
    db: AsyncSession = Depends(get_db),
    agent: Agent = Depends(get_agent),
) -> dict:
    """Respuesta del edge a una solicitud on-demand (R41/R51).

    `captured` exige un snapshot e2e-v1 con la clave de contenido sellada.
    Las referencias a clips carecen de un vínculo verificable con esa clave.
    En modo retro, `final=False` mantiene el target en `searching` hasta el
    último envío. `no_match` cierra sin subir frames.
    """
    from app.domains.vigilancia import evidence
    from app.domains.vigilancia.models import Event
    from app.domains.vigilancia.requests_api import refresh_request_status

    if body.outcome not in ("captured", "no_match", "skipped", "failed"):
        raise HTTPException(400, "outcome inválido")

    row = (
        await db.execute(
            select(EvidenceRequestTarget, EvidenceRequest, Camera)
            .join(
                EvidenceRequest,
                EvidenceRequestTarget.request_id == EvidenceRequest.id,
            )
            .join(Camera, EvidenceRequestTarget.camera_id == Camera.id)
            .where(
                EvidenceRequestTarget.id == target_id, Camera.site_id == agent.site_id
            )
            .with_for_update(of=EvidenceRequestTarget)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "target no encontrado")
    target, req, cam = row
    # Idempotente: una respuesta terminal no se re-procesa (el edge
    # reintenta si la respuesta se pierde — no duplicar evidencia).
    terminal = {"uploaded", "no_match", "denied", "skipped", "failed", "expired"}
    if target.status in terminal:
        return {
            "status": target.status,
            "evidence_event_id": target.evidence_event_id,
            "match_count": target.match_count,
        }
    # "partial" = ya hubo una captura pero quedan targets en cola —
    # sigue abierta a respuestas hasta expirar (bug: marcarla expired
    # aquí mataba todas las cámaras restantes de la misma solicitud).
    if req.status not in ("pending", "partial") or req.expires_at <= datetime.now(UTC):
        return {"status": "expired"}
    if req.search_mode == "live" and (
        target.agent_id != agent.id
        or cam.agent_id != agent.id
        or not cam.assist_reports
        or target.status != "consented"
    ):
        raise HTTPException(403, "Orden en vivo sin consentimiento vigente")
    if req.search_mode == "retro" and (
        not cam.assist_reports or target.status not in ("consented", "searching")
    ):
        raise HTTPException(403, "búsqueda histórica sin consentimiento")
    if body.outcome == "no_match":
        target.status = "no_match"
        target.match_count = target.match_count or 0
        target.detail = body.detail
        target.responded_at = datetime.now(UTC)
        await refresh_request_status(db, req)
        await db.commit()
        return {"status": "no_match", "request_status": req.status}
    if body.outcome != "captured":
        target.status = body.outcome
        target.detail = body.detail
        target.responded_at = datetime.now(UTC)
        await refresh_request_status(db, req)
        await db.commit()
        return {"status": target.status}

    if body.clip_key is not None:
        raise HTTPException(400, "captured no admite referencias a clips")
    if not body.snapshot_b64 or body.enc_scheme != "e2e-v1":
        raise HTTPException(400, "captured exige snapshot cifrado e2e-v1")
    wrapped = body.wrapped_keys or {}
    wrapped_key = wrapped.get("citizen")
    # SealedBox agrega 48 bytes a la clave de contenido de 32 bytes.
    if (
        wrapped.keys() != {"citizen"}
        or not isinstance(wrapped_key, str)
        or not re.fullmatch(r"[0-9a-fA-F]{160}", wrapped_key)
    ):
        raise HTTPException(400, "clave de contenido sellada inválida")
    if len(body.snapshot_b64) > 3 * 1024 * 1024:  # ~2MB en base64
        raise HTTPException(413, "snapshot excede 2MB")
    try:
        data = base64.b64decode(body.snapshot_b64, validate=True)
    except ValueError:
        raise HTTPException(400, "snapshot_b64 inválido") from None
    # SecretBox incluye un nonce de 24 bytes y una etiqueta de 16 bytes.
    if len(data) <= 40:
        raise HTTPException(400, "snapshot cifrado incompleto")

    # La firma cubre el SHA-256 del base64 original del blob cifrado.
    snap_sha = hashlib.sha256(body.snapshot_b64.encode()).hexdigest()
    event_ts = body.ts or datetime.now(UTC)
    if event_ts.tzinfo is None:
        event_ts = event_ts.replace(tzinfo=UTC)
    obj_meta = {"class": req.class_hint or "ondemand", "request_id": req.id}
    if req.search_mode == "live":
        try:
            description = base64.b64decode(
                body.description_ciphertext or "", validate=True
            )
        except ValueError:
            raise HTTPException(400, "Descripción cifrada inválida") from None
        if not body.final or len(description) <= 40 or not body.ts:
            raise HTTPException(400, "Resultado en vivo incompleto")
        obj_meta.update(
            search_mode="live", description_ciphertext=body.description_ciphertext
        )
        digest = evidence.content_hash(
            cam.id, event_ts, "ondemand_request", [obj_meta], snap_sha
        )
        if not service.verify_event_signature(
            agent.evidence_pubkey, body.signature_ed25519, body.signature_sha256, digest
        ):
            raise HTTPException(400, "Firma de resultado en vivo inválida")
    next_seq = (target.match_count or 0) + 1
    suffix = "" if next_seq == 1 and body.final else f"-m{next_seq}"
    snapshot_key = await get_storage().put_at(
        f"ondemand/req{req.id}/cam{cam.id}{suffix}.bin", data
    )

    if req.search_mode == "retro":
        obj_meta["search_mode"] = "retro"
    event = Event(
        camera_id=cam.id,
        agent_id=agent.id,
        site_id=cam.site_id,
        ts=event_ts,
        source="ondemand_request",
        objects=[obj_meta],
        snapshot_key=snapshot_key,
        snapshot_sha256=snap_sha,
        enc_scheme=body.enc_scheme,
        wrapped_keys=body.wrapped_keys,
        signature_sha256=body.signature_sha256,
        signature_ed25519=body.signature_ed25519,
        severity_tentative="low",
        status="new",
    )
    db.add(event)
    await db.flush()
    await service.link_event_to_chain(db, event, snap_sha)
    # Firma del edge verificada al responder — idéntico a ingest:
    # Ed25519 sobre el content-hash recomputado contra la pubkey
    # pinneada del agente.
    recomputed = evidence.content_hash(
        cam.id,
        event_ts,
        "ondemand_request",
        event.objects,
        snap_sha,
    )
    event.signature_valid = service.verify_event_signature(
        agent.evidence_pubkey,
        body.signature_ed25519,
        body.signature_sha256,
        recomputed,
    )
    if req.incident_id:
        db.add(IncidentEvent(incident_id=req.incident_id, event_id=event.id))
    target.match_count = next_seq
    target.evidence_event_id = event.id
    if body.final:
        target.status = "uploaded"
        target.responded_at = datetime.now(UTC)
    else:
        target.status = "searching"
    if body.detail:
        target.detail = body.detail
    await refresh_request_status(db, req)
    db.add(
        AuditLog(
            actor_user_id=f"agent:{agent.id}",
            action="evidence_respond",
            resource="evidence_request",
            resource_id=str(req.id),
            detail={
                "target_id": target.id,
                "camera_id": cam.id,
                "event_id": event.id,
                "enc_scheme": body.enc_scheme,
                "search_mode": req.search_mode,
                "final": body.final,
            },
        )
    )
    await db.commit()
    return {
        "status": target.status,
        "evidence_event_id": event.id,
        "match_count": target.match_count,
        "request_status": req.status,
    }


def _ota_availability(current: str, latest: str, url: str) -> dict[str, bool]:
    """Los Edge de Windows anteriores a 1.4.5 requieren instalación manual."""
    if not urlsplit(url).path.lower().endswith("-windows.zip"):
        return {"update_available": latest != current}
    current_match = re.fullmatch(r"(\d{1,6})\.(\d{1,6})\.(\d{1,6})", current)
    latest_match = re.fullmatch(r"(\d{1,6})\.(\d{1,6})\.(\d{1,6})", latest)
    current_version = tuple(map(int, current_match.groups())) if current_match else ()
    latest_version = tuple(map(int, latest_match.groups())) if latest_match else ()
    newer = bool(latest_version and latest_version > current_version)
    manual = newer and current_version < (1, 4, 5)
    return {"update_available": newer and not manual, "manual_update_required": manual}


@router.get("/ota/")
async def ota_check(
    current: str = "1.0.0",
    agent: Agent = Depends(get_agent),
) -> dict:
    """OTA check del agente (T12/R13): devuelve la última versión
    disponible con sha256 del paquete para verificación del edge.

    Si existe un manifiesto firmado en storage (`ota_manifest_key` +
    `.sig`), se sirve con `signature` — el edge la verifica Ed25519
    sobre `version|url|sha256|mandatory` antes de bajar el paquete.
    Sin manifiesto en storage cae a las vars OTA_* (sin firma —
    el edge solo lo acepta si no exige firma)."""
    from app.config import settings

    manifest = await _load_ota_manifest()
    if manifest is not None:
        return {
            "current": current,
            "latest": manifest["version"],
            "url": manifest["url"],
            "sha256": manifest["sha256"],
            "mandatory": bool(manifest.get("mandatory", False)),
            "signature": manifest.get("signature"),
            **_ota_availability(current, manifest["version"], manifest["url"]),
        }
    return {
        "current": current,
        "latest": settings.ota_version,
        "url": settings.ota_url,
        "sha256": settings.ota_sha256,
        "mandatory": settings.ota_mandatory,
        **_ota_availability(current, settings.ota_version, settings.ota_url),
    }


async def _load_ota_manifest() -> dict | None:
    """Manifiesto OTA firmado desde storage: `ota/manifest.yaml` con
    sidecar `.sig` (Ed25519 hex sobre el canonical
    `version|url|sha256|mandatory`). Devuelve None si no existe o el
    yaml es inválido — el endpoint cae al fallback OTA_*."""
    import yaml

    from app.config import settings
    from app.core.storage import get_storage

    storage = get_storage()
    raw = await storage.get(settings.ota_manifest_key)
    if raw is None:
        return None
    try:
        doc = yaml.safe_load(raw) or {}
    except yaml.YAMLError:
        return None
    # Normalizar ANTES de canonicalizar: el edge verifica la firma
    # sobre `str()` de los valores del JSON response — bool debe ser
    # "True"/"False" python en ambos lados, version siempre string.
    doc["version"] = str(doc.get("version", ""))
    doc["mandatory"] = bool(doc.get("mandatory", False))
    canonical = "|".join(
        str(doc.get(k, "")) for k in ("version", "url", "sha256", "mandatory")
    ).encode()
    sig_b = await storage.get(settings.ota_manifest_key + ".sig")
    sig = sig_b.decode().strip() if sig_b else None
    # Verificación server-side también: si MODELS_PUBKEY está
    # configurada, un manifiesto con firma mala O AUSENTE no se sirve
    # (fail-closed — un manifest.yaml sin .sig es un artefacto roto del
    # pipeline de release, no un update válido).
    if sig and settings.models_pubkey:
        from app.domains.vigilancia.evidence import verify_ed25519

        if not verify_ed25519(settings.models_pubkey, sig, canonical):
            log.error("ota manifest: firma inválida — no se sirve")
            return None
    elif sig is None:
        if settings.models_pubkey:
            log.error("ota manifest sin .sig con verificación activa — no se sirve")
            return None
        log.warning("ota manifest sin firma (.sig ausente)")
    doc["signature"] = sig
    # El edge espera `latest` — se mapea en ota_check.
    return doc


@router.get("/models/")
async def models_manifest(
    agent: Agent = Depends(get_agent),
) -> dict:
    """Manifiesto de modelos ML (T64): el edge lo consulta en cada
    heartbeat y baja artefactos nuevos via /models/file/. La `signature`
    Ed25519 cubre el yaml completo — el edge la verifica con la pubkey
    de plataforma antes de confiar en los sha256 internos."""
    import base64

    from app.core import models_registry

    manifest = await models_registry.load_manifest()
    if manifest is None:
        raise HTTPException(404, "no hay manifiesto de modelos")
    # Bytes crudos firmados — el edge verifica la firma sobre esto,
    # no sobre el JSON re-serializado (el orden de campos cambiaría).
    raw = await models_registry.load_manifest_raw()
    manifest["manifest_raw_b64"] = base64.b64encode(raw).decode() if raw else None
    return manifest


@router.get("/models/file/{name}/")
async def models_file(
    name: str,
    agent: Agent = Depends(get_agent),
) -> Response:
    """Descarga del artefacto ONNX referenciado por el manifiesto —
    solo archivos declarados en models.yaml (nada de paths libres)."""
    from app.core import models_registry

    info = await models_registry.model_info(name)
    if not info:
        raise HTTPException(404, "modelo no está en el manifiesto")
    data = await get_storage().get(f"models/{info['file']}")
    if data is None:
        raise HTTPException(404, "artefacto no disponible")
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={
            "X-SHA256": info.get("sha256", ""),
            "Cache-Control": "no-store",
        },
    )
