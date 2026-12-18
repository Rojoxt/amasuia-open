"""Worker de procesamiento de media (T60).

Proceso separado del API (`python -m app.worker`): consume
`amasuia:mediaq` (Redis Streams, consumer group `media-workers`) y
ejecuta jobs de la tabla `media_jobs` — la fuente de verdad.

Tipos de job:
- `probe`: lee el clip del storage y registra sha256, tamaño y duración
  (parseo de box mvhd, sin ffmpeg) — base para T62 (transcode+poster)
  y para verificación de integridad de evidencia.
- `transcode`/`detect`: T62/T61 (misma cola, otros processors).
"""

import asyncio
import hashlib
import logging
import os
import time
from datetime import UTC, datetime, timedelta

from redis.exceptions import TimeoutError as RedisTimeout
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.cache import get_redis
from app.core.storage import get_storage
from app.database import SessionLocal
from app.domains.vigilancia.mediaq import GROUP, MAX_ATTEMPTS, STREAM
from app.domains.vigilancia.models import (
    AuditLog,
    Camera,
    Detection,
    Event,
    Incident,
    IncidentEvent,
    IncidentStatHourly,
    MediaJob,
    Site,
)

log = logging.getLogger("amasuia.worker")


def _mvhd_duration(payload: bytes) -> float | None:
    """Busca el box mvhd dentro de moov y devuelve duración en segundos."""
    i, n = 0, len(payload)
    while i + 8 <= n:
        size = int.from_bytes(payload[i : i + 4], "big")
        typ = payload[i + 4 : i + 8]
        if size < 8 or i + size > n + 8:
            break
        if typ == b"mvhd" and size >= 32:
            if payload[i + 8] == 1:  # versión 1: campos de 64 bits
                timescale = int.from_bytes(payload[i + 28 : i + 32], "big")
                duration = int.from_bytes(payload[i + 32 : i + 40], "big")
            else:
                timescale = int.from_bytes(payload[i + 20 : i + 24], "big")
                duration = int.from_bytes(payload[i + 24 : i + 28], "big")
            return round(duration / timescale, 2) if timescale else None
        i += size
    return None


def mp4_duration_s(data: bytes) -> float | None:
    """Duración de un mp4 leyendo sus boxes de top-level (moov→mvhd)."""
    i, n = 0, len(data)
    while i + 8 <= n:
        size = int.from_bytes(data[i : i + 4], "big")
        typ = data[i + 4 : i + 8]
        if typ == b"moov" and size >= 8:
            return _mvhd_duration(data[i + 8 : i + size])
        if size < 8:
            break
        i += size
    return None


async def _probe(db: AsyncSession, job: MediaJob) -> dict:
    ev = await db.get(Event, job.event_id)
    if not ev or not ev.clip_key:
        raise ValueError("evento sin clip asociado")
    data = await get_storage().get(ev.clip_key)
    if data is None:
        raise ValueError(f"clip {ev.clip_key} no encontrado en storage")
    return {
        "size_bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "duration_s": mp4_duration_s(data),
    }


async def _ffmpeg(args: list[str], timeout_s: int = 120) -> None:
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        *args,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, err = await asyncio.wait_for(proc.communicate(), timeout_s)
    except TimeoutError:
        proc.kill()
        raise RuntimeError("ffmpeg timeout") from None
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg rc={proc.returncode}: {err.decode()[:300]}")


async def _transcode(db: AsyncSession, job: MediaJob) -> dict:
    """T62: H.265/whatever → H.264 mp4 web (faststart) + poster JPEG.

    El clip original NUNCA se toca — la copia web es derivada y vive
    en `web/`/`posters/` junto a la evidencia."""
    import shutil
    import tempfile
    from pathlib import Path

    ev = await db.get(Event, job.event_id)
    if not ev or not ev.clip_key:
        raise ValueError("evento sin clip asociado")
    data = await get_storage().get(ev.clip_key)
    if data is None:
        raise ValueError(f"clip {ev.clip_key} no encontrado en storage")
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg no instalado en la imagen del worker")
    storage = get_storage()
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "in.mp4"
        dst = Path(td) / "out.mp4"
        poster = Path(td) / "poster.jpg"
        src.write_bytes(data)
        await _ffmpeg(
            [
                "-i",
                str(src),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "28",
                "-an",
                "-movflags",
                "+faststart",
                str(dst),
            ]
        )
        out_bytes = dst.read_bytes()
        await _ffmpeg(
            ["-ss", "1", "-i", str(src), "-frames:v", "1", "-q:v", "4", str(poster)]
        )
        poster_bytes = poster.read_bytes() if poster.exists() else None
    web_key = await storage.put("web", out_bytes, "mp4")
    result = {
        "web_key": web_key,
        "size_in": len(data),
        "size_out": len(out_bytes),
    }
    if poster_bytes:
        result["poster_key"] = await storage.put("posters", poster_bytes, "jpg")
    return result


async def _detect(db: AsyncSession, job: MediaJob) -> dict:
    """T61: 2ª pasada YOLO (modelo del registro firmado) sobre el
    snapshot → filas Detection normalizadas. bbox queda en [0..1]."""
    from app.core import detector, models_registry

    ev = await db.get(Event, job.event_id)
    if not ev or not ev.snapshot_key:
        raise ValueError("evento sin snapshot")
    if ev.media_purged_at:
        raise ValueError("media ya purgada por retención")
    if ev.enc_scheme:
        # T34/E2E: el snapshot es ciphertext SealedBox — el cloud no
        # puede (ni debe) inferir sobre plaintext. La detección visual
        # de sitios cifrados corre en edge (T61 fase 2). Marcar done
        # evita reintentos quemando CPU sobre bytes que PIL rechaza.
        return {"detections": 0, "skipped": "snapshot cifrado (E2E)"}
    data = await get_storage().get(ev.snapshot_key)
    if data is None:
        raise ValueError(f"snapshot {ev.snapshot_key} no está en storage")
    model_name = settings.detect_model
    if not model_name:
        raise RuntimeError("DETECT_MODEL no configurado")
    # Dedup defensivo: un job encolado con versión placeholder ("-")
    # resolvería a la misma versión real de uno ya hecho y el UPDATE
    # final chocaría con uq_media_job. Se detecta antes de gastar CPU
    # en inferencia.
    mv = await models_registry.model_version(model_name)
    if mv and mv != job.model_version:
        dup = await db.scalar(
            select(MediaJob.id).where(
                MediaJob.event_id == job.event_id,
                MediaJob.kind == "detect",
                MediaJob.model_version == mv,
                MediaJob.status == "done",
                MediaJob.id != job.id,
            )
        )
        if dup:
            return {"detections": 0, "superseded_by": dup}
    model_path = await models_registry.ensure_model(model_name)
    det = detector.get_detector(str(model_path), settings.detect_confidence)
    dets = await asyncio.to_thread(det.infer, data)
    # La versión que corrió de verdad queda en el job — el registro
    # puede haber rotado entre el enqueue y la ejecución.
    mv = await models_registry.model_version(model_name)
    if mv:
        job.model_version = mv
    counts: dict[str, int] = {}
    stored = 0
    for d in dets:
        if d["cls"] not in _DETECT_ALLOWLIST:
            continue  # C0 espejo: vase/surfboard/bottle no son señal
        counts[d["cls"]] = counts.get(d["cls"], 0) + 1
        stored += 1
        db.add(
            Detection(
                event_id=ev.id,
                model_version=job.model_version,
                cls=d["cls"],
                score=d["score"],
                bbox=d["bbox"],
            )
        )
    escalated = await _feedback_incident(db, ev, set(counts))
    return {"detections": stored, "by_class": counts, "escalated": escalated}


async def _feedback_incident(db: AsyncSession, ev, classes: set) -> bool:
    """Spec GEO-IA C2: la segunda pasada cloud detecta lo que el nano
    del edge no vio (prod: person×943 cloud vs 39 edge) — si el incidente
    ligado al evento tiene severidad menor que la que indica la
    co-ocurrencia detectada, se eleva. Solo metadatos de incidente,
    nunca evidencia. Devuelve True si escaló."""
    if not classes:
        return False
    from app.domains.vigilancia.service import (
        _SEVERITY_RANK,
        cooccurrence_boost,
    )

    boost = cooccurrence_boost(classes)
    # person sola: el incidente de un motion vacío era 'low' genérico —
    # la confirmación cloud de persona lo eleva a 'med' mínimo.
    if boost is None and "person" in classes:
        boost = "med"
    if boost is None:
        return False
    row = (
        await db.execute(
            select(Incident)
            .join(IncidentEvent, IncidentEvent.incident_id == Incident.id)
            .where(
                IncidentEvent.event_id == ev.id,
                Incident.status.in_(["open", "tracking"]),
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if row is None:
        return False
    if _SEVERITY_RANK.get(row.severity, 0) >= _SEVERITY_RANK[boost]:
        return False
    old_sev = row.severity
    row.severity = boost
    if boost == "critical" and row.kind != "armed_intrusion":
        row.kind = "armed_intrusion"
    db.add(
        AuditLog(
            actor_user_id="worker:detect",
            action="incident_escalated_cloud",
            resource="incident",
            resource_id=str(row.id),
            detail={
                "event_id": ev.id,
                "from": old_sev,
                "to": boost,
                "classes": sorted(classes),
            },
        )
    )
    log.info(
        "incidente %s escalado %s→%s por detección cloud (ev %s: %s)",
        row.id, old_sev, boost, ev.id, sorted(classes),
    )
    return True


# Allowlist server-side (spec GEO-IA C0 espejo): el detector cloud
# ve de todo a confianza 0.25 — prod acumuló vase×261, surfboard×94,
# bottle×409 en escenas exteriores de Lima. Clases sin relevancia
# operativa no se persisten: reducen ruido en evaluación y evitan
# que el feedback loop considere falsos positivos COCO.
_DETECT_ALLOWLIST = {
    "person",
    "car", "truck", "bus", "motorcycle", "bicycle",
    "knife",
    "tv", "backpack", "suitcase", "handbag", "laptop", "cell phone",
    "dog",
}

# Clases cuyo bbox se difumina en la copia redactada (T67): personas
# enteras; en vehículos solo la banda inferior (zona de la placa).
_REDACT_FULL = {"person"}
_REDACT_PLATE = {"car", "truck", "bus", "motorcycle"}


async def _redact(db: AsyncSession, job: MediaJob) -> dict:
    """T67: copia JPEG del snapshot con cajas difuminadas →
    `redacted/ev{id}.jpg`. La evidencia firmada original no se toca;
    la copia es la que se puede compartir a terceros."""
    from app.core import imaging

    ev = await db.get(Event, job.event_id)
    if not ev or not ev.snapshot_key:
        raise ValueError("evento sin snapshot")
    data = await get_storage().get(ev.snapshot_key)
    if data is None:
        raise ValueError(f"snapshot {ev.snapshot_key} no está en storage")
    rows = (
        await db.execute(
            select(Detection.cls, Detection.bbox).where(Detection.event_id == ev.id)
        )
    ).all()
    boxes = []
    for cls, (x1, y1, x2, y2) in rows:
        if cls in _REDACT_FULL:
            boxes.append([x1, y1, x2, y2])
        elif cls in _REDACT_PLATE:
            mid = y1 + (y2 - y1) * 0.6  # tercio inferior ≈ placa
            boxes.append([x1, mid, x2, y2])
    out = await asyncio.to_thread(imaging.blur_boxes, data, boxes)
    if out is None:
        raise ValueError("no se pudo decodificar el snapshot")
    key = await get_storage().put_at(f"redacted/ev{ev.id}.jpg", out)
    return {"redacted_key": key, "boxes": len(boxes)}


PROCESSORS = {
    "probe": _probe,
    "transcode": _transcode,
    "detect": _detect,
    "redact": _redact,
}


async def process_job(db: AsyncSession, job: MediaJob) -> bool:
    """Claim atómico + ejecución. False si otro consumer ya lo tomó.

    Con 2+ workers el check `status == 'queued'` no atómico dejaba que
    ambos procesaran el mismo job cuando sweep_queued republicaba el
    mensaje. UPDATE ... WHERE status='queued' es el único claim válido:
    solo un consumer puede ganarlo."""
    claimed = await db.execute(
        update(MediaJob)
        .where(MediaJob.id == job.id, MediaJob.status == "queued")
        .values(
            status="running",
            started_at=datetime.now(UTC),
            attempts=MediaJob.attempts + 1,
        )
    )
    if claimed.rowcount == 0:
        return False
    await db.commit()
    await db.refresh(job)
    try:
        job.result = await PROCESSORS[job.kind](db, job)
        job.status = "done"
    except Exception as e:
        # P2: rollback antes de registrar el fallo — sin esto el commit
        # final arrastraba el trabajo parcial del intento (detections
        # insertadas antes del error quedaban persistidas y cada retry
        # las duplicaba; el escalamiento de incidente también quedaba
        # a medias). Tras rollback el job queda expired: leer attempts
        # recarga el valor commiteado en el claim y las mutaciones de
        # estado se commitean solas, sin arrastre.
        await db.rollback()
        # tras rollback el job queda expired y el lazy-load implícito
        # no existe en asyncio (MissingGreenlet) — refresh explícito
        # para recargar attempts/status commiteados en el claim.
        await db.refresh(job)
        job.last_error = str(e)[:500]
        if job.attempts >= MAX_ATTEMPTS:
            job.status = "failed"
            log.error("media job %s falló definitivo: %s", job.id, e)
        else:
            job.status = "queued"  # reintento en el próximo sweep
            log.warning("media job %s reintento %s: %s", job.id, job.attempts, e)
    job.finished_at = datetime.now(UTC) if job.status in ("done", "failed") else None
    await db.commit()
    # Pipeline: probe OK → transcode para web (H.265 del XVR no
    # reproduce en todos los browsers; el poster alimenta el modal).
    if job.status == "done" and job.kind == "probe":
        from app.domains.vigilancia.mediaq import enqueue

        await enqueue(db, job.event_id, "transcode")
    # T67: detect OK sobre cámara pública → copia redactada para
    # compartir (personas y placas difuminadas).
    if job.status == "done" and job.kind == "detect":
        ev = await db.get(Event, job.event_id)
        cam = await db.get(Camera, ev.camera_id) if ev else None
        if cam and cam.is_public:
            from app.domains.vigilancia.mediaq import enqueue

            await enqueue(db, job.event_id, "redact")
    # P1: el feedback cloud escalaba la severidad del incidente pero la
    # alerta nunca salía — un high/critical confirmado a las 3AM solo
    # quedaba en audit_log. Mismo patrón que ingest: despacho post-commit
    # y la transición de severidad como anti-spam natural (nunca degrada,
    # cada nivel se alerta una sola vez por incidente).
    escalated = bool((job.result or {}).get("escalated"))
    if job.status == "done" and job.kind == "detect" and escalated:
        from app.domains.vigilancia import service
        from app.domains.vigilancia.realtime import publish_incident

        ev = await db.get(Event, job.event_id)
        inc = (
            await db.execute(
                select(Incident)
                .join(IncidentEvent, IncidentEvent.incident_id == Incident.id)
                .where(IncidentEvent.event_id == job.event_id)
                .limit(1)
            )
        ).scalar_one_or_none()
        if ev and inc:
            site = await db.get(Site, inc.site_id)
            cam = await db.get(Camera, ev.camera_id)
            await publish_incident(
                {
                    "type": "incident.escalated",
                    "incident_id": inc.id,
                    "kind": inc.kind,
                    "severity": inc.severity,
                    "site_id": inc.site_id,
                    "ts": datetime.now(UTC).isoformat(),
                }
            )
            if site and cam:
                await service.dispatch_owner_alert(db, site, inc, cam)
                await db.commit()  # filas Alert del despacho
    return True


async def _handle(db: AsyncSession, job_id: int) -> None:
    job = await db.get(MediaJob, job_id)
    if job is None:
        return  # job inexistente — el stream no es fuente de verdad
    await process_job(db, job)  # el claim atómico descarta si ya no está queued


async def process_pending(consumer: str = "worker-1", batch: int = 8) -> int:
    """Drena lo disponible sin bloquear (tests y sweeps). Devuelve n."""
    r = get_redis()
    await _ensure_group(r)
    done = 0
    # 1) pendientes propios (crash recovery) 2) nuevos
    for last_id in ("0", ">"):
        while True:
            try:
                entries = await r.xreadgroup(
                    GROUP, consumer, {STREAM: last_id}, count=batch, block=1
                )
            except RedisTimeout:
                break
            msgs = dict(entries[0][1]) if entries else {}
            if not msgs:
                break
            async with SessionLocal() as db:
                for msg_id, fields in msgs.items():
                    await _handle(db, int(fields["job_id"]))
                    await r.xack(STREAM, GROUP, msg_id)
                    done += 1
            if last_id == "0":
                break
    return done


async def sweep_queued() -> int:
    """Republica jobs 'queued' sin mensaje en el stream (xadd falló o
    se perdió). Garantiza que el stream no sea requisito de entrega."""
    n = 0
    async with SessionLocal() as db:
        ids = (
            (await db.execute(select(MediaJob.id).where(MediaJob.status == "queued")))
            .scalars()
            .all()
        )
    r = get_redis()
    for job_id in ids:
        await r.xadd(STREAM, {"job_id": str(job_id)}, maxlen=10000, approximate=True)
        n += 1
    return n


STALE_RUNNING_S = 600


async def sweep_stale_running(threshold_s: int = STALE_RUNNING_S) -> int:
    """Jobs 'running' más viejos que el umbral son huérfanos: el worker
    murió entre el claim y el commit final. Vuelven a 'queued' —
    sweep_queued los republica. En prod ya apareció un job así y se
    limpió a mano; esto lo hace automático."""
    cutoff = datetime.now(UTC) - timedelta(seconds=threshold_s)
    async with SessionLocal() as db:
        res = await db.execute(
            update(MediaJob)
            .where(
                MediaJob.status == "running",
                MediaJob.started_at.is_not(None),
                MediaJob.started_at < cutoff,
            )
            .values(status="queued", last_error="recovered: stale running")
        )
        await db.commit()
    n = res.rowcount or 0
    if n:
        log.warning("media jobs huérfanos re-encolados: %d", n)
    return n


# Auto-cierre por inactividad: sin actividad nueva un incidente 'open'
# deja de ser accionable — si no expira, la cola del panel municipal
# crece sin límite y se vuelve inútil en semanas.
AUTOCLOSE_IDLE_H = settings.autoclose_idle_map() or {
    "low": 2,
    "med": 6,
    "high": 24,
    "critical": 72,
}


async def sweep_autoclose_incidents() -> int:
    """Expira incidentes open/tracking sin eventos recientes (status
    'expired', terminal y distinguible de resolución humana). La
    última actividad es el ts del evento correlacionado más nuevo;
    sin eventos cae a opened_at."""
    now = datetime.now(UTC)
    n = 0
    async with SessionLocal() as db:
        for sev, hours in AUTOCLOSE_IDLE_H.items():
            last_ev = (
                select(func.max(Event.ts))
                .join(IncidentEvent, IncidentEvent.event_id == Event.id)
                .where(IncidentEvent.incident_id == Incident.id)
                .correlate(Incident)
                .scalar_subquery()
            )
            res = await db.execute(
                update(Incident)
                .where(
                    Incident.status.in_(("open", "tracking")),
                    Incident.severity == sev,
                    func.coalesce(last_ev, Incident.opened_at)
                    < now - timedelta(hours=hours),
                )
                .values(
                    status="expired",
                    resolved_at=now,
                    resolution_note="auto-cierre por inactividad",
                )
            )
            n += res.rowcount or 0
        await db.commit()
    if n:
        log.info("auto-cierre: %d incidentes expirados por inactividad", n)
    return n


EVIDENCE_EXPIRY_INTERVAL_S = 60


async def sweep_evidence_expiry() -> int:
    """Cierra solicitudes de evidencia aunque los agentes estén desconectados."""
    from app.domains.vigilancia.requests_api import expire_evidence_requests

    async with SessionLocal() as db:
        count = await expire_evidence_requests(db, datetime.now(UTC))
        await db.commit()
    if count:
        log.info("solicitudes de evidencia vencidas: %d", count)
    return count


async def _ensure_group(r) -> None:
    try:
        await r.xgroup_create(STREAM, GROUP, id="0", mkstream=True)
    except Exception as e:
        if "BUSYGROUP" not in str(e):
            raise


# T63 — consistencia DB↔storage: keys referenciadas que no existen
# (volumen recreado, borrado manual) se detectan y quedan en el log.
CONSISTENCY_INTERVAL_S = 1800
CONSISTENCY_BATCH = 500


async def sweep_storage_consistency() -> dict:
    """Verifica que snapshot/clip keys de eventos recientes existan en
    storage. Reporta — no borra nada (la DB es la fuente de verdad)."""
    from app.core.storage import get_storage

    storage = get_storage()
    checked, missing = 0, []
    async with SessionLocal() as db:
        rows = (
            await db.execute(
                select(Event.id, Event.snapshot_key, Event.clip_key)
                .where(
                    Event.media_purged_at.is_(None),
                    (Event.snapshot_key.is_not(None)) | (Event.clip_key.is_not(None)),
                )
                .order_by(Event.id.desc())
                .limit(CONSISTENCY_BATCH)
            )
        ).all()
    for ev_id, snap, clip in rows:
        for key in (snap, clip):
            if not key:
                continue
            checked += 1
            if await storage.get(key) is None:
                missing.append((ev_id, key))
    # La marca es diagnóstico, no borrado: media_missing_at queda para
    # que la API distinga "sin media" de "media ausente" y el ciudadano
    # no vea un ícono de evidencia que da 404. Reaparece → se limpia.
    missing_ids = {ev_id for ev_id, _ in missing}
    seen_ids = {ev_id for ev_id, _, _ in rows}
    now = datetime.now(UTC)
    async with SessionLocal() as db:
        if missing_ids:
            await db.execute(
                update(Event)
                .where(Event.id.in_(missing_ids), Event.media_missing_at.is_(None))
                .values(media_missing_at=now)
            )
        healed_ids = seen_ids - missing_ids
        if healed_ids:
            await db.execute(
                update(Event)
                .where(Event.id.in_(healed_ids), Event.media_missing_at.is_not(None))
                .values(media_missing_at=None)
            )
        await db.commit()
    if missing:
        log.error(
            "consistencia storage: %d keys faltantes de %d verificadas: %s",
            len(missing),
            checked,
            missing[:10],
        )
    else:
        log.info("consistencia storage: %d keys OK", checked)
    return {"checked": checked, "missing": missing}


BACKFILL_BATCH = 50
BACKFILL_MAX_BATCHES = 10


async def backfill_phash(batch: int = BACKFILL_BATCH) -> int:
    """T65 retroactivo: calcula snapshot_phash de eventos históricos
    que tienen binario pero no hash. "" = sin binario o ilegible —
    centinela falsy: hamming() lo ignora y no se reintenta."""
    from sqlalchemy import update

    from app.core import imaging

    storage = get_storage()
    n = 0
    async with SessionLocal() as db:
        rows = (
            await db.execute(
                select(Event.id, Event.snapshot_key)
                .where(
                    Event.snapshot_key.is_not(None),
                    Event.snapshot_phash.is_(None),
                )
                .order_by(Event.id.desc())
                .limit(batch)
            )
        ).all()
        for ev_id, key in rows:
            data = await storage.get(key)
            h = (
                await asyncio.to_thread(imaging.phash, data)
                if data is not None
                else None
            )
            await db.execute(
                update(Event).where(Event.id == ev_id).values(snapshot_phash=h or "")
            )
            if h:
                n += 1
        await db.commit()
    return n


async def backfill_clip_jobs(batch: int = BACKFILL_BATCH) -> int:
    """Clips subidos antes del pipeline de media no tienen media_job —
    encola probe (que encadena transcode) para los que falten."""
    from app.domains.vigilancia.mediaq import enqueue

    has_probe = (
        select(MediaJob.id)
        .where(MediaJob.event_id == Event.id, MediaJob.kind == "probe")
        .exists()
    )
    n = 0
    async with SessionLocal() as db:
        rows = (
            (
                await db.execute(
                    select(Event.id)
                    .where(Event.clip_key.is_not(None), ~has_probe)
                    .order_by(Event.id.desc())
                    .limit(batch)
                )
            )
            .scalars()
            .all()
        )
        for ev_id in rows:
            await enqueue(db, ev_id, "probe")
            n += 1
    return n


# Retención de evidencia por plan de producto (días de binarios).
# El evento y su chain_hash NUNCA se borran — solo el binario.
PLAN_RETENTION_DAYS = {
    "free": 7,
    "vecino": 30,
    "pro": 90,
    "municipal": 365,
}
RETENTION_BATCH = 100


async def _has_open_incident(db: AsyncSession, event_id: int) -> bool:
    from app.domains.vigilancia.models import Incident, IncidentEvent

    return (
        await db.execute(
            select(Incident.id)
            .join(IncidentEvent, IncidentEvent.incident_id == Incident.id)
            .where(
                IncidentEvent.event_id == event_id,
                Incident.status.in_(["open", "tracking"]),
            )
            .limit(1)
        )
    ).scalar_one_or_none() is not None


async def _has_active_delivery(db: AsyncSession, event_id: int) -> bool:
    """Legal hold: la media de un evento entregado a la autoridad con
    un enlace aun vigente (no revocado, no expirado) no puede purgarse
    — la URL entregada debe seguir descargando (cadena de custodia)."""
    from app.domains.vigilancia.models import (
        EvidenceDelivery,
        IncidentEvent,
    )

    now = datetime.now(UTC)
    direct = await db.scalar(
        select(EvidenceDelivery.id)
        .where(
            EvidenceDelivery.event_id == event_id,
            EvidenceDelivery.revoked_at.is_(None),
            EvidenceDelivery.expires_at > now,
        )
        .limit(1)
    )
    if direct:
        return True
    return (
        await db.scalar(
            select(EvidenceDelivery.id)
            .join(
                IncidentEvent,
                IncidentEvent.incident_id == EvidenceDelivery.incident_id,
            )
            .where(
                IncidentEvent.event_id == event_id,
                EvidenceDelivery.revoked_at.is_(None),
                EvidenceDelivery.expires_at > now,
            )
            .limit(1)
        )
    ) is not None


async def purge_event_media(db: AsyncSession, ev: Event) -> int:
    """Borra los binarios de un evento (snapshot, clip, derivados web/
    poster del transcode y la copia redactada). Devuelve n borrados."""
    storage = get_storage()
    keys = [k for k in (ev.snapshot_key, ev.clip_key) if k]
    keys.append(f"redacted/ev{ev.id}.jpg")
    results = (
        (await db.execute(select(MediaJob.result).where(MediaJob.event_id == ev.id)))
        .scalars()
        .all()
    )
    for res in results:
        for k in ("web_key", "poster_key"):
            if res and res.get(k):
                keys.append(res[k])
    n = 0
    for key in keys:
        try:
            await storage.delete(key)
            n += 1
        except Exception as e:
            log.warning("retención: no se pudo borrar %s: %s", key, e)
    ev.media_purged_at = datetime.now(UTC)
    return n


async def sweep_retention(batch: int = RETENTION_BATCH) -> int:
    """Purgado por retención del plan del sitio (T-retención).

    Salta eventos ligados a incidents abiertos/en tracking — la
    evidencia de un caso vivo nunca expira por plan."""
    from datetime import timedelta

    from app.domains.vigilancia.models import Site

    min_days = min(PLAN_RETENTION_DAYS.values())
    cutoff = datetime.now(UTC) - timedelta(days=min_days)
    purged = 0
    async with SessionLocal() as db:
        rows = (
            await db.execute(
                select(Event, Site.plan)
                .join(Site, Site.id == Event.site_id)
                .where(
                    Event.ts < cutoff,
                    Event.media_purged_at.is_(None),
                    (Event.snapshot_key.is_not(None)) | (Event.clip_key.is_not(None)),
                )
                .order_by(Event.ts.asc())
                .limit(batch)
            )
        ).all()
        for ev, plan in rows:
            days = PLAN_RETENTION_DAYS.get(plan or "vecino", 30)
            if ev.ts > datetime.now(UTC) - timedelta(days=days):
                continue  # dentro de la retención de su plan
            if await _has_open_incident(db, ev.id):
                continue  # evidencia de caso abierto — jamás purgar
            if await _has_active_delivery(db, ev.id):
                continue  # legal hold: entrega a autoridad aún vigente
            await purge_event_media(db, ev)
            purged += 1
        await db.commit()
    if purged:
        log.info("retención: %d eventos purgados de media", purged)
    return purged


# T46 — digest diario: "ayer tu red captó N eventos, M incidencias".
# Hora de envío en UTC (13 = 08:00 Lima, UTC-5). Un lock NX en Redis
# garantiza una sola corrida diaria aunque haya varios workers.
DIGEST_HOUR_UTC = settings.digest_hour_utc


async def sweep_tracking() -> int:
    """Sesiones de tracking sin punto nuevo en `tracking_lost_ttl_s`
    -> 'lost' + el incidente vuelve a 'open' + limpieza del cache
    Redis para que el ingest vuelva a costo cero."""
    from app.domains.vigilancia import tracking as _tracking
    from app.domains.vigilancia.models import Incident, TrackingSession

    cutoff = datetime.now(UTC) - timedelta(
        seconds=settings.tracking_lost_ttl_s
    )
    n = 0
    async with SessionLocal() as db:
        rows = (
            (
                await db.execute(
                    select(TrackingSession).where(
                        TrackingSession.status == "active",
                        func.coalesce(
                            TrackingSession.last_point_ts,
                            TrackingSession.started_at,
                        )
                        < cutoff,
                    )
                )
            )
            .scalars()
            .all()
        )
        for s in rows:
            s.status = "lost"
            s.ended_at = datetime.now(UTC)
            # T80: el incidente solo vuelve a 'open' cuando no quedan
            # otras sesiones activas — con N sujetos por incidente,
            # perder uno no desarma el cerco de los demás.
            inc = await db.get(Incident, s.incident_id)
            if inc and inc.status == "tracking":
                others = await db.scalar(
                    select(func.count(TrackingSession.id)).where(
                        TrackingSession.incident_id == s.incident_id,
                        TrackingSession.status == "active",
                    )
                )
                if not others:
                    inc.status = "open"
            n += 1
        await db.commit()
    for s in rows:
        await _tracking.drop_session(s.id)
    if n:
        log.info("tracking: %d sesiones perdidas por inactividad", n)
    return n


async def sweep_daily_digest() -> int:
    """Resumen de las últimas 24h por sitio → WhatsApp al owner.

    Solo sitios con contact_phone y ≥1 cámara. El silencio total
    también se reporta: cero eventos en 24h suele significar cámaras
    caídas, no 'todo tranquilo'."""
    from datetime import timedelta

    from sqlalchemy import func

    from app.core.comms_client import CommsClient
    from app.domains.vigilancia.models import Alert, Incident, Site

    now = datetime.now(UTC)
    if now.hour != DIGEST_HOUR_UTC:
        return 0
    r = get_redis()
    if not await r.set(
        f"amasuia:digest:{now.date().isoformat()}", "1", nx=True, ex=129600
    ):
        return 0  # otro worker ya lo envió hoy
    since = now - timedelta(hours=24)
    sent = 0
    async with SessionLocal() as db:
        sites = (
            (await db.execute(select(Site).where(Site.contact_phone.is_not(None))))
            .scalars()
            .all()
        )
        for site in sites:
            cams = (
                await db.execute(
                    select(Camera.status, func.count())
                    .where(Camera.site_id == site.id)
                    .group_by(Camera.status)
                )
            ).all()
            if not cams:
                continue
            status_map = dict(cams)
            offline = status_map.get("offline", 0)
            total_cams = sum(status_map.values())
            ev_count = await db.scalar(
                select(func.count(Event.id))
                .join(Camera, Event.camera_id == Camera.id)
                .where(Camera.site_id == site.id, Event.ts >= since)
            )
            inc_rows = (
                await db.execute(
                    select(Incident.severity, func.count())
                    .where(Incident.site_id == site.id)
                    .where(Incident.opened_at >= since)
                    .group_by(Incident.severity)
                )
            ).all()
            inc_map = dict(inc_rows)
            inc_total = sum(inc_map.values())
            sev_txt = ", ".join(f"{sev}:{n}" for sev, n in sorted(inc_map.items()))
            lines = [
                f"[Amasuia] Resumen diario — {site.name}",
                f"Eventos: {ev_count or 0} · Incidencias: {inc_total}"
                + (f" ({sev_txt})" if sev_txt else ""),
                f"Cámaras: {total_cams - offline}/{total_cams} activas"
                + (" — revisa las caídas" if offline else ""),
            ]
            if not ev_count:
                lines.append(
                    "Cero eventos en 24h — si debió haber actividad, "
                    "verifica la conexión de tus cámaras."
                )
            try:
                await CommsClient().send_whatsapp(site.contact_phone, "\n".join(lines))
                status, sent_at = "sent", now
            except Exception as e:
                log.warning("digest WA falló site %s: %s", site.id, e)
                status, sent_at = "failed", None
            db.add(
                Alert(
                    incident_id=None,
                    channel="whatsapp",
                    recipient=site.contact_phone,
                    status=status,
                    sent_at=sent_at,
                    payload={
                        "kind": "daily_digest",
                        "site": site.name,
                        # site_id permite que my-alerts (outer join por
                        # payload->>'site_id') muestre el digest en /alertas.
                        "site_id": site.id,
                        "events": ev_count or 0,
                        "incidents": inc_total,
                    },
                )
            )
            sent += 1
        await db.commit()
    if sent:
        log.info("digest diario enviado a %d sitios", sent)
    return sent


# Estadísticas municipal: agregado materializado por hora — los
# dashboards de tendencia/heatmap leen esta tabla, no incidents.
STATS_HOURLY_WINDOW_H = 48


async def publish_anchor(anchor) -> None:
    """Publica el ancla fuera de la DB del operador.

    - s3://bucket/public/anchors/site-N/<ts>-<id>.json — prefijo de
      lectura pública: el ciudadano guarda la URL y verifica offline.
    - POST al webhook ANCHOR_PUBLISH_URL si está configurado (otra
      organización, transparency log, gateway TSA).

    Best-effort: la fila ya está persistida; un fallo aquí se loguea
    y el siguiente ciclo firma un ancla nueva — nunca bloquea el
    anclaje."""
    import json as _json

    payload = {
        "anchor_id": anchor.id,
        "site_id": anchor.site_id,
        "head_event_id": anchor.head_event_id,
        "chain_head": anchor.chain_head,
        "events_count": anchor.events_count,
        "anchored_at": anchor.anchored_at.isoformat(),
        "signature": anchor.signature,
        "algo": "ed25519",
    }
    if settings.anchor_publish_s3 and settings.s3_endpoint_url:
        try:
            key = (
                f"public/anchors/site-{anchor.site_id}/"
                f"{anchor.anchored_at:%Y%m%dT%H%M%SZ}-{anchor.id}.json"
            )
            # Reusa el cliente boto3 compartido (to_thread incluido) —
            # antes instanciaba un cliente nuevo y bloqueaba el loop.
            await get_storage().put_at(
                key, _json.dumps(payload).encode(), content_type="application/json"
            )
        except Exception as e:
            log.warning("publicar ancla %s en S3 falló: %s", anchor.id, e)
    if settings.anchor_publish_url:
        try:
            import httpx

            async with httpx.AsyncClient(timeout=10) as c:
                r = await c.post(settings.anchor_publish_url, json=payload)
                if r.status_code >= 300:
                    log.warning("webhook de ancla respondió %s", r.status_code)
        except Exception as e:
            log.warning("publicar ancla %s en webhook falló: %s", anchor.id, e)


async def sweep_chain_anchors() -> int:
    """Ancla periódica del ledger (R31 endurecido): firma el chain
    head de cada sitio que tuvo eventos nuevos desde su último ancla.

    El ancla es exportable por el ciudadano — una copia fuera del
    sistema (digest WhatsApp, papel) prueba que ese estado existía en
    ese instante; el operador no puede reescribir historia anterior
    sin que el ancla conservada lo delate."""
    if not settings.anchor_privkey:
        return 0
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )

    from app.domains.vigilancia.models import ChainAnchor, Site

    priv = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(settings.anchor_privkey))
    n = 0
    new_anchors: list = []
    async with SessionLocal() as db:
        site_ids = (await db.execute(select(Site.id))).scalars().all()
        for site_id in site_ids:
            head = (
                await db.execute(
                    select(Event.id, Event.chain_hash)
                    .where(
                        Event.site_id == site_id,
                        Event.chain_hash.is_not(None),
                    )
                    .order_by(Event.id.desc())
                    .limit(1)
                )
            ).first()
            if not head:
                continue
            last_anchor = (
                await db.execute(
                    select(ChainAnchor)
                    .where(ChainAnchor.site_id == site_id)
                    .order_by(ChainAnchor.id.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
            if last_anchor and last_anchor.head_event_id >= head.id:
                continue  # sin eventos nuevos — no generar ruido
            count = await db.scalar(
                select(func.count(Event.id)).where(
                    Event.site_id == site_id, Event.chain_hash.is_not(None)
                )
            )
            ts = datetime.now(UTC)
            from app.domains.vigilancia import evidence as _ev

            msg = _ev.anchor_message(site_id, head.id, head.chain_hash, count, ts)
            anchor = ChainAnchor(
                site_id=site_id,
                head_event_id=head.id,
                chain_head=head.chain_hash,
                events_count=count,
                anchored_at=ts,
                signature=priv.sign(msg.encode()).hex(),
            )
            db.add(anchor)
            await db.flush()
            new_anchors.append(anchor)
            n += 1
        await db.commit()
    # Publicación externa (post-commit): una copia fuera de la DB del
    # operador es lo que convierte el ancla en prueba contra el propio
    # operador — S3 público y/o webhook configurable por despliegue.
    for anchor in new_anchors:
        await publish_anchor(anchor)
    if n:
        log.info("anclas de cadena: %d sitios anclados", n)
    return n


async def sweep_stats_hourly(hours: int = STATS_HOURLY_WINDOW_H) -> int:
    """Recalcula buckets (hora, distrito, kind) de las últimas N h —
    upsert idempotente por la constraint uq_ish."""
    from datetime import timedelta

    from sqlalchemy.dialects.postgresql import insert as pg_insert

    since = (datetime.now(UTC) - timedelta(hours=hours)).replace(
        minute=0, second=0, microsecond=0
    )
    async with SessionLocal() as db:
        rows = (
            await db.execute(
                select(
                    func.date_trunc("hour", Incident.opened_at).label("b"),
                    Incident.district_code,
                    Incident.kind,
                    func.count(),
                )
                .where(Incident.opened_at >= since)
                .group_by("b", Incident.district_code, Incident.kind)
            )
        ).all()
        for b, district, kind, n in rows:
            await db.execute(
                pg_insert(IncidentStatHourly)
                .values(
                    bucket_hour=b,
                    district_code=district,
                    kind=kind,
                    count=n,
                )
                .on_conflict_do_update(constraint="uq_ish", set_={"count": n})
            )
        await db.commit()
    if rows:
        log.info("stats horarias: %d buckets actualizados", len(rows))
    return len(rows)


async def run_forever() -> None:
    consumer = f"w-{os.uname().nodename}-{os.getpid()}"
    log.info("media-worker %s escuchando %s", consumer, STREAM)
    r = get_redis()
    await _ensure_group(r)
    last_consistency = 0.0
    next_evidence_expiry = 0.0
    while True:
        try:
            now = time.monotonic()
            if now >= next_evidence_expiry:
                await sweep_evidence_expiry()
                next_evidence_expiry = now + EVIDENCE_EXPIRY_INTERVAL_S
            try:
                entries = await r.xreadgroup(
                    GROUP, consumer, {STREAM: ">"}, count=8, block=5000
                )
            except RedisTimeout:
                # BLOCK expiró — idle normal, no es un error de redis.
                entries = None
            if not entries:
                await sweep_queued()  # recoge reencolados sin mensaje
            # Los sweeps corren por tiempo, no solo con la cola vacía —
            # con carga sostenida de detect la rama idle nunca se
            # ejecutaba y retención/anclas/stats morían de hambre.
            if time.time() - last_consistency > CONSISTENCY_INTERVAL_S:
                last_consistency = time.time()
                await sweep_stale_running()
                await sweep_storage_consistency()
                for _ in range(BACKFILL_MAX_BATCHES):
                    if await backfill_phash() < BACKFILL_BATCH:
                        break
                b = await backfill_clip_jobs()
                if b:
                    log.info("backfill: %d clips encolados a probe", b)
                await sweep_retention()
                await sweep_autoclose_incidents()
                await sweep_tracking()
                await sweep_daily_digest()
                await sweep_stats_hourly()
                await sweep_chain_anchors()
            if not entries:
                continue
            async with SessionLocal() as db:
                for msg_id, fields in entries[0][1]:
                    await _handle(db, int(fields["job_id"]))
                    await r.xack(STREAM, GROUP, msg_id)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.error("media-worker loop error: %s", e)
            await asyncio.sleep(5)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_forever())


if __name__ == "__main__":
    main()
