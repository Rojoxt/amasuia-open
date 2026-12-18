"""Ingest de eventos desde edge/push y registro de agentes.

Extraído de router.py (split por dominio).
"""

import asyncio
import hashlib
import logging
import re
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import imaging
from app.core.auth import (
    require_user,
)
from app.core.cache import dedup_mark, dedup_seen
from app.core.device_auth import get_agent, hash_device_key, require_ingest
from app.core.storage import decode_b64, get_storage
from app.database import get_db
from app.domains.vigilancia import service, usage
from app.domains.vigilancia.models import (
    Agent,
    AuditLog,
    Camera,
    Event,
    Incident,
    Site,
)
from app.domains.vigilancia.realtime import publish_incident
from app.domains.vigilancia.schemas import (
    AgentRegisterIn,
    EventBatchIn,
)

log = logging.getLogger(__name__)

router = APIRouter()


@router.post("/agents/register/")
async def register_agent(
    body: AgentRegisterIn,
    site_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Provisiona un agente: devuelve device_key en claro UNA sola vez.

    Idempotente ante re-ejecuciones del setup: si el sitio ya tiene un
    agente en `provisioning` que jamás conectó (`last_seen_at` NULL),
    se REUTILIZA la fila rotando su device_key en vez de crear un
    duplicado. Re-correr el wizard (doble click, setup reinstalado,
    pareo fallido) es un retry del mismo enrollment — no un segundo
    box físico. Antes de este guard, cada re-run apilaba un agente
    zombie en provisioning (observado en prod: 4 filas en el mismo
    minuto, y un duplicado compitiendo con el agente real del sitio).
    Un segundo box genuino no se ve afectado: para cuando se provisiona,
    el primero ya hizo heartbeat y salió de `provisioning`."""
    site = await db.get(Site, site_id)
    if not site or site.owner_user_id != str(claims["sub"]):
        raise HTTPException(404, "sitio no encontrado")
    device_key = secrets.token_urlsafe(32)
    existing = (
        await db.execute(
            select(Agent)
            .where(
                Agent.site_id == site.id,
                Agent.status == "provisioning",
                Agent.last_seen_at.is_(None),
                Agent.decommissioned_at.is_(None),
            )
            .order_by(Agent.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if existing is not None:
        existing.device_key_hash = hash_device_key(device_key)
        existing.kind = body.kind
        if body.model is not None:
            existing.model = body.model
        if body.serial is not None:
            existing.serial = body.serial
        if body.caps is not None:
            existing.caps = body.caps
        db.add(
            AuditLog(
                actor_user_id=str(claims["sub"]),
                action="agent_reprovision",
                resource="agent",
                resource_id=str(existing.id),
                detail={"site_id": site.id},
            )
        )
        await db.commit()
        return {
            "agent_id": existing.id,
            "device_key": device_key,
            "reused": True,
        }
    agent = Agent(
        site_id=site.id,
        kind=body.kind,
        model=body.model,
        serial=body.serial,
        caps=body.caps,
        device_key_hash=hash_device_key(device_key),
        status="provisioning",
    )
    db.add(agent)
    await db.commit()
    return {"agent_id": agent.id, "device_key": device_key}


@router.post("/ingest/events/")
async def ingest_events(
    body: EventBatchIn,
    db: AsyncSession = Depends(get_db),
    agent: Agent = Depends(get_agent),
) -> dict:
    """Recibe eventos del agente. Idempotente por (camera,ts,signature).

    Cada evento corre dentro de un SAVEPOINT: uno defectuoso (b64
    inválido, dato corrupto) se marca `rejected` sin abortar el batch.
    """
    accepted, deduped, rejected, incidents_created = 0, 0, 0, 0
    # Estado por evento, en orden — el edge lo usa para hacer ack
    # preciso del buffer offline (antes solo había un contador y el
    # ack posicional podía borrar eventos no subidos).
    from app.core.ratelimit import allowed

    # Tope por agente (L10): el ingest era el único endpoint write sin
    # rate limit — un agente comprometido podía inundar la tabla de
    # eventos y la cola de incidentes.
    if not await allowed(f"ingest:{agent.id}", limit=120, window_s=60):
        raise HTTPException(429, "demasiados batches — reduce la frecuencia")
    # La marca dedup y el despacho van post-commit: una key marcada
    # antes de tiempo perdía el evento si el savepoint fallaba; un
    # WhatsApp enviado antes del commit alertaba incidentes fantasma.
    dedup_done: list[str] = []
    pending_notify: list[dict] = []
    pending_alerts: list[tuple[int, int, int]] = []  # site, incident, cam
    accepted_events: list = []  # (event, camera) para el matcher T20
    batch_seen: set[str] = set()  # duplicados dentro del mismo batch
    statuses: list[str] = []
    detect_ids: list[int] = []  # T61: encolar tras el commit del batch
    agent.last_seen_at = datetime.now(UTC)
    if agent.status == "provisioning":
        agent.status = "online"
    site = await db.get(Site, agent.site_id)
    requires_e2e = bool(site and site.evidence_pubkey)
    for ev in body.events:
        dedup_key = (
            f"amasuia:ev:{ev.camera_id}:{ev.ts.isoformat()}:{ev.signature_sha256 or ''}"
        )
        # Idempotencia bajo concurrencia (M27): dedup_seen (Redis, se
        # marca post-commit) no cubre replays EN VUELO — dos batches con
        # el mismo evento leían "no visto" a la vez e insertaban filas
        # duplicadas. El advisory lock por dedup-key serializa replays
        # concurrentes y el SELECT verifica la fila ya comprometida;
        # Redis queda como fast-path para replays secuenciales.
        # SQLite (tests) no tiene advisory locks — se omite por dialecto;
        # en Postgres un fallo aborta la tx (fail-closed).
        if service.pg_advisory_supported(db):
            await db.execute(
                text(
                    "SELECT pg_advisory_xact_lock(hashtextextended(:k, 7332))"
                ),
                {"k": dedup_key},
            )
        dup_row = None
        if ev.signature_sha256:
            dup_row = (
                await db.execute(
                    select(Event.id)
                    .where(
                        Event.camera_id == ev.camera_id,
                        Event.ts == ev.ts,
                        Event.signature_sha256 == ev.signature_sha256,
                    )
                    .limit(1)
                )
            ).scalar_one_or_none()
        if (
            dedup_key in batch_seen
            or dup_row is not None
            or await dedup_seen(dedup_key)
        ):
            deduped += 1
            statuses.append("deduped")
            continue
        batch_seen.add(dedup_key)
        try:
            async with db.begin_nested():
                camera = await db.get(Camera, ev.camera_id)
                if (
                    not camera
                    or camera.site_id != agent.site_id
                    or camera.status in ("inactive", "removed")
                ):
                    # cámara ajena al sitio, desactivada por el usuario
                    # o borrada (soft-delete): descartar
                    statuses.append("dropped")
                    continue
                snapshot_key = None
                snap_sha = None
                snap_bytes = 0
                snap_phash = None
                appearance = None
                enc_scheme = ev.enc_scheme
                wrapped_keys = ev.wrapped_keys
                if ev.snapshot_b64:
                    # Cap antes de decodificar — un b64 ilimitado se
                    # materializaba entero en memoria (snapshot >5MB
                    # no es realista: frames reales ~150-300KB).
                    if len(ev.snapshot_b64) > 7 * 1024 * 1024:
                        raise ValueError("snapshot_b64 excede 5MB")
                    snap_sha = hashlib.sha256(ev.snapshot_b64.encode()).hexdigest()
                    snap_data = decode_b64(ev.snapshot_b64)
                    citizen_key = (wrapped_keys or {}).get("citizen")
                    if requires_e2e and (
                        enc_scheme != "e2e-v1"
                        or not isinstance(citizen_key, str)
                        or not re.fullmatch(r"[0-9a-fA-F]{160}", citizen_key)
                        or len(snap_data) <= 40
                        or snap_data.startswith(b"\xff\xd8\xff")
                    ):
                        enc_scheme = wrapped_keys = None
                        log.warning("snapshot omitido: sitio E2E, cámara %s", camera.id)
                    else:
                        snap_bytes = len(snap_data)
                        # T34: con enc_scheme el blob es ciphertext, no JPEG —
                        # se guarda tal cual; pHash/color no aplican.
                        snapshot_key = await get_storage().put(
                            "snapshots", snap_data, "bin" if ev.enc_scheme else "jpg"
                        )
                        # T65: pHash en hilo — decodificar JPEG es CPU-bloqueante.
                        if not ev.enc_scheme:
                            snap_phash = await asyncio.to_thread(
                                imaging.phash, snap_data
                            )
                        # T79: color dominante por detección (bbox) — señal
                        # débil de apariencia para el matcher de tracking.
                        if ev.objects and not ev.enc_scheme:
                            appearance = []
                            for o in ev.objects:
                                if not isinstance(o, dict) or not o.get("class"):
                                    continue
                                color = await asyncio.to_thread(
                                    imaging.dominant_color, snap_data, o.get("bbox")
                                )
                                appearance.append({"class": o["class"], "color": color})
                event = Event(
                    camera_id=camera.id,
                    agent_id=agent.id,
                    site_id=camera.site_id,
                    ts=ev.ts,
                    source=ev.source,
                    objects=ev.objects,
                    audio_hits=ev.audio_hits,
                    appearance=appearance,
                    snapshot_key=snapshot_key,
                    snapshot_sha256=snap_sha,
                    snapshot_phash=snap_phash,
                    signature_sha256=ev.signature_sha256,
                    signature_ed25519=ev.signature_ed25519,
                    severity_tentative=ev.severity_tentative,
                    enc_scheme=enc_scheme,
                    wrapped_keys=wrapped_keys,
                )
                db.add(event)
                await db.flush()
                # Clip que subió antes que el evento (buffer del
                # edge): enlazar el pending_clip por (camera_id, ts).
                from app.domains.vigilancia.models import PendingClip

                pc = (
                    await db.execute(
                        select(PendingClip)
                        .where(
                            PendingClip.camera_id == camera.id,
                            (PendingClip.enc_scheme == "e2e-v1")
                            if requires_e2e and enc_scheme == "e2e-v1"
                            else (not requires_e2e),
                            PendingClip.ts.between(
                                event.ts - timedelta(minutes=2),
                                event.ts + timedelta(minutes=2),
                            ),
                        )
                        .order_by(
                            func.abs(
                                func.extract("epoch", PendingClip.ts)
                                - event.ts.timestamp()
                            )
                        )
                        .limit(1)
                    )
                ).scalar_one_or_none()
                if pc:
                    event.clip_key = pc.clip_key
                    if pc.enc_scheme and not event.enc_scheme:
                        event.enc_scheme = pc.enc_scheme
                    await db.delete(pc)
                # T33 ledger: encadena el evento al último del sitio.
                # Un evento alterado a posteriori rompe los enlaces
                # siguientes — verificable en /evidence/verify/.
                await service.link_event_to_chain(db, event, snap_sha)
                # Firma del edge verificada AL INGERIR con la pubkey
                # pinneada — contra el content-hash recomputado, NO
                # contra el chain hash (son hashes distintos: claimed
                # = sha256(contenido canónico) que firma el edge).
                from app.domains.vigilancia import evidence

                recomputed = evidence.content_hash(
                    ev.camera_id,
                    ev.ts,
                    ev.source,
                    ev.objects,
                    snap_sha or evidence.snapshot_sha(None),
                )
                event.signature_valid = service.verify_event_signature(
                    agent.evidence_pubkey,
                    ev.signature_ed25519,
                    ev.signature_sha256,
                    recomputed,
                )
                if event.signature_valid is False:
                    log.warning(
                        "evento %s agent %s: firma ed25519 inválida o "
                        "hash no coincide con el contenido",
                        event.id,
                        agent.id,
                    )
                usage.bump(camera, bytes_n=snap_bytes, events=1)
                if snapshot_key:
                    detect_ids.append(event.id)
                if ev.source == "signal_restored":
                    # T68: el VideoLoss Stop del XVR reactiva la cámara
                    # y auto-resuelve sus incidents de señal abiertos.
                    camera.status = "active"
                    await service.resolve_signal_incidents(db, camera)
                    incident, created, escalated = None, False, False
                else:
                    if ev.source == "signal_lost":
                        camera.status = "offline"
                    (
                        incident,
                        created,
                        escalated,
                    ) = await service.create_or_correlate_incident(db, event, camera)
        except Exception as e:
            log.warning(
                "ingest evento rechazado cam=%s ts=%s: %s", ev.camera_id, ev.ts, e
            )
            rejected += 1
            statuses.append("rejected")
            continue
        if created or escalated:
            if created:
                incidents_created += 1
            pending_notify.append(
                {
                    "type": "incident.new" if created else "incident.escalated",
                    "incident_id": incident.id,
                    "kind": incident.kind,
                    "severity": incident.severity,
                    "site_id": incident.site_id,
                    "ts": incident.opened_at.isoformat()
                    if incident.opened_at
                    else None,
                }
            )
        # Verify-queue solo en la transición a high/critical — antes se
        # encolaba por cada evento correlacionado (spam de la cola).
        if (created or escalated) and incident.severity in ("high", "critical"):
            await service.queue_for_verification(db, event, priority=10)
        # WhatsApp al owner solo al crear el incidente o al escalar su
        # severidad — no por cada evento correlacionado (anti-spam, R23).
        if created or escalated:
            pending_alerts.append((camera.site_id, incident.id, camera.id))
        accepted += 1
        statuses.append("accepted")
        dedup_done.append(dedup_key)
        accepted_events.append((event, camera))
    await db.commit()
    # Post-commit: recién aquí el batch es real — dedup, realtime y
    # alertas solo para lo que efectivamente quedó persistido.
    for k in dedup_done:
        await dedup_mark(k, ttl=600)
    for msg in pending_notify:
        await publish_incident(msg)
    for site_id, incident_id, camera_id in pending_alerts:
        site = await db.get(Site, site_id)
        inc = await db.get(Incident, incident_id)
        cam = await db.get(Camera, camera_id)
        if site and inc and cam:
            await service.dispatch_owner_alert(db, site, inc, cam)
    if pending_alerts:
        await db.commit()  # filas Alert del despacho post-commit
    # T61: 2ª pasada del worker sobre snapshots — fuera del savepoint
    # por-evento (enqueue hace su propio commit y rompería el batch).
    from app.config import settings as _cfg

    if detect_ids and _cfg.detect_model:
        from app.core import models_registry
        from app.domains.vigilancia.mediaq import enqueue

        mv = await models_registry.model_version(_cfg.detect_model)
        for eid in detect_ids:
            await enqueue(db, eid, "detect", model_version=mv or "-")
    # T20: matcher de tracking — post-commit y fuera del savepoint por
    # evento: una sesión activa convierte cada evento nuevo en posible
    # eslabón de la ruta de escape. Con 0 sesiones cuesta 1 lectura
    # Redis por batch.
    if accepted_events:
        from app.domains.vigilancia import tracking as _tracking

        await _tracking.match_events(db, accepted_events)
    return {
        "accepted": accepted,
        "deduped": deduped,
        "rejected": rejected,
        "incidents_created": incidents_created,
        "statuses": statuses,
    }


@router.post("/ingest/push/")
async def ingest_push(
    camera_id: int = Query(...),
    token: str | None = Query(None, max_length=200),
    request: Request = ...,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Cámaras que empujan eventos por HTTP directo (tier sin box).

    Auth: token por cámara (?token=) o X-Ingest-Key global como fallback.
    Las cámaras no pueden enviar headers custom — por eso el token va en URL.
    """
    camera = await db.get(Camera, camera_id)
    if token:
        if (
            not camera
            or not camera.push_token_hash
            or hash_device_key(token) != camera.push_token_hash
        ):
            raise HTTPException(401, "token push inválido")
    else:
        await require_ingest(request)
    if not camera or camera.agent_id is not None:
        raise HTTPException(404, "cámara no registrada en modo config-only")
    from app.core.ratelimit import allowed

    # Cámara config-only sin tope = eventos+incidentes ilimitados por
    # un endpoint que solo exige un token en la URL.
    if not await allowed(f"push:{camera_id}", limit=60, window_s=60):
        raise HTTPException(429, "demasiados eventos push")
    event = Event(
        camera_id=camera.id,
        agent_id=None,
        site_id=camera.site_id,
        ts=datetime.now(UTC),
        source="push",
    )
    db.add(event)
    await db.flush()
    await service.link_event_to_chain(db, event)
    incident, _, _ = await service.create_or_correlate_incident(db, event, camera)
    await db.commit()
    return {
        "event_id": event.id,
        "incident_id": incident.id if incident else None,
    }
