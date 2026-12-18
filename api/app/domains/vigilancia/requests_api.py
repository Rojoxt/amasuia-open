"""Evidencia on-demand por reporte ciudadano (R41/T98).

Un vecino reporta un incidente con su ubicación; las cámaras con
`assist_reports` dentro del radio reciben la solicitud por pull del
edge y responden con una captura que entra a la cadena de custodia
como evento normal. El consentimiento es por cámara (flag del dueño)
y el alcance está acotado (radio ≤1km, rate limit, dedup).

Spec: specs/amasuia-platform/ONDEMAND-EVIDENCE.md
"""

import logging
from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import PLATFORM_ROLES, require_active_user, require_user
from app.core.push_client import send_push
from app.core.ratelimit import allowed
from app.database import get_db
from app.domains.vigilancia import service
from app.domains.vigilancia.helpers import _point
from app.domains.vigilancia.helpers import haversine_m as _haversine_m
from app.domains.vigilancia.models import (
    Agent,
    Alert,
    AuditLog,
    Camera,
    DeviceToken,
    Event,
    EvidenceRequest,
    EvidenceRequestTarget,
    ExternalInbound,
    Incident,
    Site,
    UserProfile,
)

log = logging.getLogger(__name__)

router = APIRouter()

REQUEST_TTL = timedelta(minutes=30)
RETRO_REQUEST_TTL = timedelta(hours=24)
MAX_RADIUS_M = 1000
RETRO_MAX_RADIUS_M = 500
RETRO_MAX_WINDOW = timedelta(hours=6)
RETRO_MAX_AGE = timedelta(hours=48)
RETRO_ALLOWED_CLASSES = frozenset({"dog", "person", "cat", "car"})
RETRO_CAMERA_DAILY_CAP = 5
DEDUP_RADIUS_M = 200
DEDUP_WINDOW = timedelta(minutes=30)
# Anti-acoso: nadie puede usar el sistema para barrer la ciudad a
# voluntad — 10 solicitudes/hora por reporter; en retro 3/día.
RL_LIMIT, RL_WINDOW = 10, 3600
RETRO_RL_LIMIT, RETRO_RL_WINDOW = 3, 86400


class EvidenceRequestIn(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    radius_m: int = Field(300, ge=50, le=MAX_RADIUS_M)
    incident_id: int | None = None
    note: str | None = Field(None, max_length=500)
    ts_from: datetime | None = None
    ts_to: datetime | None = None
    class_hint: str | None = Field(None, max_length=20)


class ConsentDecisionIn(BaseModel):
    approve: bool


def _norm_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _validate_retro_params(
    *,
    now: datetime,
    radius_m: int,
    ts_from: datetime | None,
    ts_to: datetime | None,
    class_hint: str | None,
) -> tuple[bool, datetime | None, datetime | None]:
    is_retro = ts_from is not None or ts_to is not None
    t_from = _norm_utc(ts_from)
    t_to = _norm_utc(ts_to)
    if class_hint is not None and class_hint not in RETRO_ALLOWED_CLASSES:
        raise HTTPException(422, "class_hint inválido (dog|person|cat|car)")
    if not is_retro:
        return False, None, None
    if t_from is None or t_to is None:
        raise HTTPException(422, "búsqueda retro requiere ts_from y ts_to")
    if t_from >= t_to:
        raise HTTPException(422, "ts_from debe ser anterior a ts_to")
    if t_to > now + timedelta(minutes=5):
        raise HTTPException(422, "ts_to no puede estar en el futuro")
    if t_to - t_from > RETRO_MAX_WINDOW:
        raise HTTPException(422, "ventana máxima de búsqueda retro es 6 horas")
    if now - t_from > RETRO_MAX_AGE:
        raise HTTPException(422, "búsqueda retro limitada a las últimas 48 horas")
    if radius_m > RETRO_MAX_RADIUS_M:
        raise HTTPException(422, "radio máximo de búsqueda retro es 500m")
    return True, t_from, t_to


async def _notify_user(
    db: AsyncSession,
    *,
    user_id: str,
    title: str,
    body: str,
    site_id: int | None = None,
    data: dict | None = None,
) -> None:
    """Push Expo + fila Alert in-app para la campana del navbar.

    Una sola fila por aviso (recipient=user_id — lo auditable es que el
    usuario fue avisado, no cada token). La fila ES la notificación
    in-app (status `sent` aunque no haya tokens push): my-alerts la
    resuelve por payload->>'user_id'. Los tokens muertos que reporte
    Expo se desactivan igual que en el dispatch de incidentes."""
    tokens = (
        (
            await db.execute(
                select(DeviceToken).where(
                    DeviceToken.user_id == str(user_id),
                    DeviceToken.disabled_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    now = datetime.now(UTC)
    if tokens:
        dead = await send_push([t.token for t in tokens], title, body, data=data or {})
        for t in tokens:
            if t.token in dead:
                t.disabled_at = now
    payload = {
        "user_id": str(user_id),
        "title": title,
        "message": body,
        **(data or {}),
    }
    if site_id is not None:
        payload["site_id"] = site_id
    db.add(
        Alert(
            incident_id=None,
            channel="push",
            recipient=str(user_id),
            payload=payload,
            status="sent",
            sent_at=now,
        )
    )


async def expire_evidence_requests(db: AsyncSession, now: datetime) -> int:
    """Cierra solicitudes vencidas y avisa solo por las filas que reclamó."""
    overdue = (
        EvidenceRequest.status.in_(("pending", "partial")),
        EvidenceRequest.expires_at <= now,
    )
    expired_ids = select(EvidenceRequest.id).where(*overdue)
    overdue_targets = (
        select(EvidenceRequestTarget.id)
        .where(
            EvidenceRequestTarget.request_id.in_(expired_ids),
            EvidenceRequestTarget.status.in_(
                ("queued", "awaiting_consent", "consented", "searching")
            ),
        )
        .order_by(EvidenceRequestTarget.id)
        .with_for_update()
        .cte("overdue_evidence_targets")
    )
    await db.execute(
        update(EvidenceRequestTarget)
        .where(EvidenceRequestTarget.id.in_(select(overdue_targets.c.id)))
        .values(status="expired")
    )
    overdue_requests = (
        expired_ids.order_by(EvidenceRequest.id)
        .with_for_update(key_share=True)
        .cte("overdue_evidence_requests")
    )
    cameras_with_results = (
        select(func.count(EvidenceRequestTarget.id))
        .where(
            EvidenceRequestTarget.request_id == EvidenceRequest.id,
            or_(
                EvidenceRequestTarget.status == "uploaded",
                EvidenceRequestTarget.evidence_event_id.is_not(None),
            ),
        )
        .scalar_subquery()
    )
    closed = (
        await db.execute(
            update(EvidenceRequest)
            .where(EvidenceRequest.id.in_(select(overdue_requests.c.id)))
            .values(status="expired", fulfilled_count=cameras_with_results)
            .returning(
                EvidenceRequest.id,
                EvidenceRequest.search_mode,
                EvidenceRequest.reporter_sub,
                EvidenceRequest.fulfilled_count,
            )
        )
    ).all()
    for req in closed:
        if req.search_mode != "retro":
            continue
        reported = await db.scalar(
            select(Alert.id)
            .where(
                Alert.recipient == req.reporter_sub,
                Alert.payload["type"].astext == "retro_result",
                Alert.payload["request_id"].astext == str(req.id),
            )
            .limit(1)
        )
        if reported is not None:
            continue
        if req.fulfilled_count:
            title = "Búsqueda vecinal con resultados"
            body = (
                f"La búsqueda venció con coincidencias de {req.fulfilled_count} "
                "cámara(s). Puedes revisarlas en Red Vecinal."
            )
        else:
            title = "Búsqueda vecinal cerrada"
            body = "La solicitud venció y se cerraron las revisiones pendientes."
        await _notify_user(
            db,
            user_id=req.reporter_sub,
            title=title,
            body=body,
            data={"type": "retro_result", "request_id": req.id, "status": "expired"},
        )
    return len(closed)


def _retro_coverage(
    rows: Iterable[tuple[str, dict | None]],
) -> dict[str, int]:
    """Resume la revisión sin exponer cámaras ni detalles de sus agentes."""
    coverage = {"reviewed": 0, "without_history": 0, "incomplete": 0, "limited": 0}
    for status, detail in rows:
        info = detail or {}
        if info.get("reason") in ("history_empty", "history_unavailable") or (
            status == "no_match" and info.get("scanned") == 0
        ):
            coverage["without_history"] += 1
            continue
        if status in ("uploaded", "no_match"):
            coverage["reviewed"] += 1
        if (
            status in ("skipped", "failed")
            or (status == "uploaded" and info.get("reason") == "participation_revoked")
            or any(
                type(info.get(key)) is int and info[key] > 0
                for key in ("unreadable", "unclassified")
            )
        ):
            coverage["incomplete"] += 1
        if status == "uploaded" and info.get("limit_reached") is True:
            coverage["limited"] += 1
    return coverage


async def refresh_request_status(db: AsyncSession, req: EvidenceRequest) -> None:
    """Recalcula fulfilled_count/status de la solicitud tras cada respuesta."""
    await db.flush()
    await db.refresh(req, with_for_update={"key_share": True})
    if req.status not in ("pending", "partial"):
        return
    rows = (
        await db.execute(
            select(EvidenceRequestTarget.status, EvidenceRequestTarget.detail).where(
                EvidenceRequestTarget.request_id == req.id
            )
        )
    ).all()
    statuses = [status for status, _ in rows]
    uploaded = statuses.count("uploaded")
    req.fulfilled_count = uploaded
    terminal = {"uploaded", "no_match", "denied", "skipped", "failed", "expired"}
    if not rows or not all(s in terminal for s in statuses):
        if uploaded > 0 and req.status == "pending":
            req.status = "partial"
        return
    if uploaded == len(rows):
        req.status = "fulfilled"
    elif uploaded > 0:
        req.status = "partial"
    elif all(s == "denied" for s in statuses):
        req.status = "denied"
    elif req.search_mode == "retro" and any(s == "no_match" for s in statuses):
        req.status = "no_match"
    elif all(s == "expired" for s in statuses):
        req.status = "expired"
    else:
        req.status = "partial"
    if req.search_mode == "live" and uploaded:
        await _notify_user(
            db,
            user_id=req.reporter_sub,
            title="Posible coincidencia en vivo",
            body="Se guardó una captura cifrada. Revísala en Mis incidencias.",
            data={"type": "live_result", "request_id": req.id, "status": req.status},
        )
    # Aviso al reporter al cerrarse la búsqueda retro. Esta rama solo se
    # alcanza cuando el último target pendiente termina — los terminales
    # no vuelven a responder ni a decidir consentimiento — así que el
    # aviso no se duplica en la práctica.
    if req.search_mode == "retro":
        coverage = _retro_coverage(rows)
        if uploaded > 0:
            title = "Búsqueda vecinal con resultados"
            body = (
                f"{uploaded} cámara(s) encontraron posibles coincidencias "
                "en tu búsqueda. Revísalas desde tu caso."
            )
        elif req.status == "no_match" and coverage["reviewed"]:
            title = "Búsqueda vecinal sin coincidencias"
            body = (
                "Las cámaras que lo permitieron revisaron su historial y "
                "no encontraron coincidencias en esa ventana."
            )
        elif coverage["without_history"] or coverage["incomplete"]:
            title = "Búsqueda vecinal sin historial disponible"
            body = "Las cámaras no tuvieron capturas que pudieran revisar por completo."
        else:
            title = "Búsqueda vecinal cerrada"
            body = (
                "La búsqueda terminó sin respuesta de las cámaras "
                "cercanas (rechazada o expirada)."
            )
        if (uploaded or coverage["reviewed"]) and (
            coverage["without_history"] or coverage["incomplete"]
        ):
            body += " Parte del historial quedó sin revisar."
        if coverage["limited"]:
            body += " Algunas cámaras alcanzaron el límite de resultados."
        await _notify_user(
            db,
            user_id=req.reporter_sub,
            title=title,
            body=body,
            data={
                "type": "retro_result",
                "request_id": req.id,
                "status": req.status,
            },
        )


def _request_out(
    r: EvidenceRequest, targets: list | None = None, *, has_targets: bool | None = None
) -> dict:
    if targets is not None:
        has_targets = bool(targets)
    status = r.status
    # Las búsquedas anteriores a este cambio podían quedar pendientes sin cámaras.
    if r.search_mode == "retro" and status == "pending" and has_targets is False:
        status = "no_cameras"
    out = {
        "id": r.id,
        "status": status,
        "search_mode": r.search_mode,
        "lat": r.lat,
        "lon": r.lon,
        "radius_m": r.radius_m,
        "note": r.note,
        "class_hint": r.class_hint,
        "ts_from": r.ts_from.isoformat() if r.ts_from else None,
        "ts_to": r.ts_to.isoformat() if r.ts_to else None,
        "incident_id": r.incident_id,
        "fulfilled_count": r.fulfilled_count,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "expires_at": r.expires_at.isoformat() if r.expires_at else None,
        # Sin pubkey del reporter los matches retro no pueden sellarse —
        # la UI debe empujar al usuario a publicar su clave (EncryptionPanel).
        "has_reporter_pubkey": bool(r.reporter_pubkey),
    }
    if targets is not None:
        out["targets"] = targets
    return out


def _target_out(t: EvidenceRequestTarget) -> dict:
    return {
        "id": t.id,
        "camera_id": t.camera_id,
        "agent_id": t.agent_id,
        "status": t.status,
        "match_count": t.match_count,
        "evidence_event_id": t.evidence_event_id,
        "consent_at": t.consent_at.isoformat() if t.consent_at else None,
        "responded_at": t.responded_at.isoformat() if t.responded_at else None,
    }


async def revoke_camera_retro_requests(db: AsyncSession, camera_id: int) -> int:
    """Retira las búsquedas históricas pendientes de la cámara bloqueada."""
    now = datetime.now(UTC)
    rows = (
        await db.execute(
            select(EvidenceRequestTarget, EvidenceRequest)
            .join(
                EvidenceRequest,
                EvidenceRequestTarget.request_id == EvidenceRequest.id,
            )
            .where(
                EvidenceRequestTarget.camera_id == camera_id,
                EvidenceRequestTarget.status.in_(
                    ("awaiting_consent", "consented", "searching")
                ),
                EvidenceRequest.search_mode.in_(("retro", "live")),
                EvidenceRequest.status.in_(("pending", "partial")),
                EvidenceRequest.expires_at > now,
            )
            .order_by(EvidenceRequestTarget.id)
            .with_for_update(of=EvidenceRequestTarget)
        )
    ).all()
    affected = {}
    for target, req in rows:
        target.status = "uploaded" if target.evidence_event_id is not None else "denied"
        target.responded_at = now
        target.detail = {**(target.detail or {}), "reason": "participation_revoked"}
        affected[req.id] = req
    for request_id in sorted(affected):
        await refresh_request_status(db, affected[request_id])
    return len(rows)


async def _incident_visible_to_reporter(
    db: AsyncSession, incident_id: int, sub: str
) -> bool:
    """El reporter solo adjunta evidencia a casos propios: sitio suyo
    o denuncia WhatsApp que él originó (external_inbounds.user_id)."""
    inc = await db.get(Incident, incident_id)
    if inc is None:
        raise HTTPException(404, "incidente no encontrado")
    site = await db.get(Site, inc.site_id)
    if site and site.owner_user_id == sub:
        return True
    row = await db.scalar(
        select(ExternalInbound.id)
        .where(
            ExternalInbound.incident_id == incident_id,
            ExternalInbound.user_id == sub,
        )
        .limit(1)
    )
    return row is not None


async def resolve_reporter_pubkey(db: AsyncSession, reporter_sub: str) -> str | None:
    """Pubkey X25519 del reporter: la del perfil o, en su defecto, la
    publicada al activar el cifrado E2E de su sitio — EncryptionPanel no
    escribe el perfil; sin este fallback todo retro quedaba fail-closed
    en la práctica."""
    profile = (
        (
            await db.execute(
                select(UserProfile).where(UserProfile.sub == str(reporter_sub))
            )
        )
        .scalars()
        .first()
    )
    if profile and profile.pubkey:
        return profile.pubkey
    site = (
        (
            await db.execute(
                select(Site).where(Site.owner_user_id == str(reporter_sub)).limit(1)
            )
        )
        .scalars()
        .first()
    )
    return site.evidence_pubkey if site else None


async def issue_evidence_request(
    db: AsyncSession,
    *,
    reporter_sub: str,
    reporter_phone: str | None,
    latitude: float,
    longitude: float,
    radius_m: int,
    note: str | None,
    incident_id: int | None,
    ts_from: datetime | None = None,
    ts_to: datetime | None = None,
    class_hint: str | None = None,
    ip: str | None = None,
    owned_site_id: int | None = None,
    live: bool = False,
    color_hint: str | None = None,
) -> tuple[EvidenceRequest, bool, list]:
    """Núcleo compartido (JWT y WhatsApp inbound): dedup por reporter +
    creación + targets `assist_reports` + audit. NO commitea — el
    caller decide cuándo persistir junto a su propia escritura.

    Devuelve (request, created, targets): si created=False es un dup de una
    solicitud abierta reciente y equivalente del mismo reporter a <200m."""
    now = datetime.now(UTC)
    is_retro, t_from, t_to = _validate_retro_params(
        now=now,
        radius_m=radius_m,
        ts_from=ts_from,
        ts_to=ts_to,
        class_hint=None if live else class_hint,
    )

    if live and (
        ts_from is not None
        or ts_to is not None
        or class_hint not in {"cat", "dog", "motorcycle"}
        or color_hint not in (None, "white")
    ):
        raise HTTPException(422, "Orden en vivo inválida")
    mode = "live" if live else "retro" if is_retro else "forward"
    requires_consent = is_retro or live
    if live:
        note = "En vivo · blanco" if color_hint == "white" else "En vivo"
    if service.pg_advisory_supported(db):
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 7334))"),
            {"key": f"{mode}:{reporter_sub}"},
        )

    if owned_site_id is not None:
        owned_site = await db.scalar(
            select(Site.id)
            .where(Site.id == owned_site_id, Site.owner_user_id == reporter_sub)
            .with_for_update(read=True)
        )
        if owned_site is None or not is_retro:
            raise HTTPException(403, "Instalación no disponible")
        note = f"Solo instalación propia {owned_site_id}"

    recent_query = select(EvidenceRequest).where(
        EvidenceRequest.reporter_sub == reporter_sub,
        EvidenceRequest.search_mode == mode,
        EvidenceRequest.status.in_(
            ("pending", "partial") if is_retro else ("pending", "partial", "no_cameras")
        ),
        EvidenceRequest.expires_at > now,
        EvidenceRequest.created_at >= now - DEDUP_WINDOW,
        EvidenceRequest.incident_id == incident_id,
        EvidenceRequest.ts_from == t_from,
        EvidenceRequest.ts_to == t_to,
        EvidenceRequest.class_hint == class_hint,
        EvidenceRequest.radius_m == radius_m,
        EvidenceRequest.note == note,
    )
    if is_retro:
        recent_query = recent_query.where(
            EvidenceRequest.lat == latitude,
            EvidenceRequest.lon == longitude,
            select(EvidenceRequestTarget.id)
            .where(EvidenceRequestTarget.request_id == EvidenceRequest.id)
            .exists(),
        )
    recent = await db.scalars(
        recent_query.order_by(
            EvidenceRequest.created_at.desc(), EvidenceRequest.id.desc()
        )
    )
    for r in recent:
        if owned_site_id is not None:
            continue
        if is_retro or _haversine_m(latitude, longitude, r.lat, r.lon) < DEDUP_RADIUS_M:
            return r, False, []

    point = _point(longitude, latitude)
    from geoalchemy2 import Geography

    cameras = (
        await db.execute(
            select(Camera, Site)
            .join(Site, Camera.site_id == Site.id)
            .where(
                Camera.assist_reports.is_(True),
                Camera.status.in_(["active", "following"]),
                Site.id == owned_site_id if owned_site_id is not None else True,
                or_(
                    func.ST_DWithin(Camera.geom.cast(Geography), point, radius_m),
                    (
                        Camera.geom.is_(None)
                        & func.ST_DWithin(Site.geom.cast(Geography), point, radius_m)
                    ),
                ),
            )
        )
    ).all()

    if requires_consent and cameras:
        participating = set(
            await db.scalars(
                select(Camera.id)
                .where(
                    Camera.id.in_([camera.id for camera, _ in cameras]),
                    Camera.assist_reports.is_(True),
                )
                .order_by(Camera.id)
                .with_for_update(read=True)
            )
        )
        cameras = [
            (camera, site) for camera, site in cameras if camera.id in participating
        ]

    # Tope diario por cámara en retro: un vecino popular no se convierte
    # en centro de cómputo gratuito ni en blanco de spam.
    busy_cams: set[int] = set()
    if requires_consent and cameras:
        cam_ids = [cam.id for cam, _ in cameras]
        if service.pg_advisory_supported(db):
            await db.execute(
                text(
                    """
                    SELECT pg_advisory_xact_lock(
                        hashtextextended(
                            'retro-camera-quota:' || CAST(camera_id AS text), 7334
                        )
                    )
                    FROM unnest(CAST(:camera_ids AS bigint[])) AS candidates(camera_id)
                    ORDER BY camera_id
                    """
                ),
                {"camera_ids": cam_ids},
            )
        counts = (
            await db.execute(
                select(
                    EvidenceRequestTarget.camera_id,
                    func.count(EvidenceRequestTarget.id),
                )
                .join(
                    EvidenceRequest,
                    EvidenceRequestTarget.request_id == EvidenceRequest.id,
                )
                .where(
                    EvidenceRequestTarget.camera_id.in_(cam_ids),
                    EvidenceRequest.search_mode.in_(("retro", "live")),
                    EvidenceRequestTarget.created_at >= now - timedelta(days=1),
                )
                .group_by(EvidenceRequestTarget.camera_id)
            )
        ).all()
        busy_cams = {cid for cid, cnt in counts if cnt >= RETRO_CAMERA_DAILY_CAP}

    # R51: los matches retro se sellan para el reporter (regla 13) — se
    # captura su pubkey X25519 del perfil en el momento de la creación.
    # Si no tiene clave publicada queda NULL y el edge hace fail-closed
    # (nunca manda evidencia retro sin cifrar).
    reporter_pubkey = None
    if requires_consent:
        reporter_pubkey = await resolve_reporter_pubkey(db, reporter_sub)

    if live:
        compatible_agents = set(
            await db.scalars(
                select(Agent.id).where(
                    Agent.id.in_({cam.agent_id for cam, _ in cameras if cam.agent_id}),
                    Agent.caps["live_search_v1"].astext == "true",
                )
            )
        )
        cameras = sorted(
            (
                (cam, site)
                for cam, site in cameras
                if cam.agent_id in compatible_agents and cam.id not in busy_cams
            ),
            key=lambda pair: pair[0].id,
        )[:1]
    req = EvidenceRequest(
        reporter_sub=reporter_sub,
        reporter_phone=reporter_phone,
        lat=latitude,
        lon=longitude,
        radius_m=radius_m,
        note=note,
        incident_id=incident_id,
        status="pending",
        search_mode=mode,
        ts_from=t_from,
        ts_to=t_to,
        class_hint=class_hint,
        reporter_pubkey=reporter_pubkey,
        expires_at=now
        + (
            timedelta(minutes=15)
            if live
            else RETRO_REQUEST_TTL
            if requires_consent
            else REQUEST_TTL
        ),
    )
    db.add(req)
    await db.flush()
    targets = []
    initial_target_status = "awaiting_consent" if requires_consent else "queued"
    for cam, _site in cameras:
        if requires_consent and cam.id in busy_cams:
            continue
        t = EvidenceRequestTarget(
            request_id=req.id,
            camera_id=cam.id,
            agent_id=cam.agent_id,
            status=initial_target_status,
        )
        db.add(t)
        targets.append(t)
    if requires_consent and not targets:
        req.status = "no_cameras"
    if requires_consent and targets:
        # Aviso activo a los dueños (dedup por owner — varias cámaras del
        # mismo sitio generan UN solo aviso). Privacidad: sin identidad
        # del reporter ni ubicación exacta — la ventana y el detalle se
        # ven en la bandeja de consentimiento de Mi Cuenta.
        targeted_cam_ids = {t.camera_id for t in targets}
        notified: set[str] = set()
        kind_txt = {
            "dog": "una mascota (perro)",
            "cat": "una mascota (gato)",
            "person": "una persona",
            "car": "un vehículo",
        }.get(class_hint or "", "evidencia")
        for cam, site in cameras:
            owner = str(site.owner_user_id) if site.owner_user_id else None
            if cam.id not in targeted_cam_ids or not owner or owner in notified:
                continue
            notified.add(owner)
            await _notify_user(
                db,
                user_id=owner,
                title="Solicitud de búsqueda vecinal",
                body=(
                    f"Un vecino busca {kind_txt} cerca de tu zona. "
                    + (
                        "¿Permites que tu cámara haga una búsqueda en vivo? "
                        if live
                        else "¿Permites que tu cámara revise su historial? "
                    )
                    + "Nada sale de tu equipo si no hay coincidencias. "
                    "Decide en Mi Cuenta."
                ),
                site_id=site.id,
                data={"type": "retro_consent", "request_id": req.id},
            )
    db.add(
        AuditLog(
            actor_user_id=reporter_sub[:64],
            action="evidence_request_retro" if requires_consent else "evidence_request",
            resource="evidence_request",
            resource_id=str(req.id),
            ip=ip or "",
            detail={
                "lat": latitude,
                "lon": longitude,
                "radius_m": radius_m,
                "targets": len(targets),
                "incident_id": incident_id,
                "search_mode": mode,
                "class_hint": class_hint,
                "owners_notified": len(notified) if requires_consent and targets else 0,
            },
        )
    )
    return req, True, targets


@router.post("/evidence-requests/", status_code=201)
async def create_evidence_request(
    body: EvidenceRequestIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_active_user),
) -> dict:
    """Crea una solicitud de evidencia (forward R41 o retro R51) y encola
    targets de las cámaras `assist_reports` dentro del radio."""
    sub = str(claims["sub"])
    ip = request.client.host if request.client else "unknown"
    is_retro, _, _ = _validate_retro_params(
        now=datetime.now(UTC),
        radius_m=body.radius_m,
        ts_from=body.ts_from,
        ts_to=body.ts_to,
        class_hint=body.class_hint,
    )
    if is_retro:
        if not await allowed(
            f"amasuia:rl:retro:{sub}",
            limit=RETRO_RL_LIMIT,
            window_s=RETRO_RL_WINDOW,
            strict=True,  # anti-acoso vecinal: fail-closed si Redis cae
        ):
            raise HTTPException(
                429, "límite diario de búsquedas históricas alcanzado (máx 3/día)"
            )
    if not await allowed(
        f"amasuia:rl:evreq:{sub}:{ip}", limit=RL_LIMIT, window_s=RL_WINDOW
    ):
        raise HTTPException(429, "demasiadas solicitudes de evidencia")

    if body.incident_id is not None and not await _incident_visible_to_reporter(
        db, body.incident_id, sub
    ):
        raise HTTPException(404, "incidente no encontrado")

    req, created, targets = await issue_evidence_request(
        db,
        reporter_sub=sub,
        reporter_phone=None,
        latitude=body.latitude,
        longitude=body.longitude,
        radius_m=body.radius_m,
        note=body.note,
        incident_id=body.incident_id,
        ts_from=body.ts_from,
        ts_to=body.ts_to,
        class_hint=body.class_hint,
        ip=ip,
    )
    if not created:
        return {"status": "dup", "request": _request_out(req)}
    await db.commit()
    log.info(
        "evidence_request %s (%s): %d cámaras target (radio %dm)",
        req.id,
        req.search_mode,
        len(targets),
        body.radius_m,
    )
    return {
        "status": "created",
        "request": _request_out(req, [_target_out(t) for t in targets]),
    }


@router.get("/evidence-requests/")
async def list_my_evidence_requests(
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> list[dict]:
    """Solicitudes del reporter autenticado (más recientes primero)."""
    sub = str(claims["sub"])
    rows = (
        (
            await db.execute(
                select(EvidenceRequest)
                .where(EvidenceRequest.reporter_sub == sub)
                .order_by(EvidenceRequest.created_at.desc())
                .limit(50)
            )
        )
        .scalars()
        .all()
    )
    retro_ids = [r.id for r in rows if r.search_mode == "retro"]
    by_request = defaultdict(list)
    if retro_ids:
        target_rows = await db.execute(
            select(
                EvidenceRequestTarget.request_id,
                EvidenceRequestTarget.status,
                EvidenceRequestTarget.detail,
            ).where(EvidenceRequestTarget.request_id.in_(retro_ids))
        )
        for req_id, status, detail in target_rows:
            by_request[req_id].append((status, detail))
    return [
        {
            **_request_out(r, has_targets=bool(by_request[r.id])),
            "coverage": _retro_coverage(by_request[r.id]),
        }
        if r.search_mode == "retro"
        else _request_out(r)
        for r in rows
    ]


@router.get("/evidence-requests/pending-consent/")
async def list_pending_consent(
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> list[dict]:
    """Bandeja del dueño de cámaras: búsquedas históricas que piden permiso.

    Privacidad mutua: jamás expone `reporter_sub` ni `reporter_phone` al
    dueño — solo la ventana horaria, clase buscada y nota descriptiva."""
    sub = str(claims["sub"])
    now = datetime.now(UTC)
    rows = (
        await db.execute(
            select(EvidenceRequestTarget, EvidenceRequest, Camera)
            .join(
                EvidenceRequest,
                EvidenceRequestTarget.request_id == EvidenceRequest.id,
            )
            .join(Camera, EvidenceRequestTarget.camera_id == Camera.id)
            .join(Site, Camera.site_id == Site.id)
            .where(
                Site.owner_user_id == sub,
                Camera.assist_reports.is_(True),
                EvidenceRequestTarget.status == "awaiting_consent",
                EvidenceRequest.status.in_(["pending", "partial"]),
                EvidenceRequest.expires_at > now,
            )
            .order_by(EvidenceRequest.created_at.desc())
            .limit(50)
        )
    ).all()
    return [
        {
            "target_id": t.id,
            "request_id": r.id,
            "camera_id": cam.id,
            "camera_name": cam.name,
            "search_mode": r.search_mode,
            "ts_from": r.ts_from.isoformat() if r.ts_from else None,
            "ts_to": r.ts_to.isoformat() if r.ts_to else None,
            "class_hint": r.class_hint,
            "note": r.note,
            "expires_at": r.expires_at.isoformat(),
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for t, r, cam in rows
    ]


@router.get("/evidence-requests/helped/")
async def list_helped_requests(
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> list[dict]:
    """Transparencia mutua (R52): historial de búsquedas/reportes donde
    participaron cámaras del dueño — sin exponer evidencia ajena."""
    sub = str(claims["sub"])
    rows = (
        await db.execute(
            select(EvidenceRequestTarget, EvidenceRequest, Camera)
            .join(
                EvidenceRequest,
                EvidenceRequestTarget.request_id == EvidenceRequest.id,
            )
            .join(Camera, EvidenceRequestTarget.camera_id == Camera.id)
            .join(Site, Camera.site_id == Site.id)
            .where(
                Site.owner_user_id == sub,
                EvidenceRequestTarget.status != "awaiting_consent",
            )
            .order_by(EvidenceRequestTarget.created_at.desc())
            .limit(50)
        )
    ).all()
    return [
        {
            "target_id": t.id,
            "request_id": r.id,
            "camera_id": cam.id,
            "camera_name": cam.name,
            "search_mode": r.search_mode,
            "status": t.status,
            "match_count": t.match_count,
            "class_hint": r.class_hint,
            "consent_at": t.consent_at.isoformat() if t.consent_at else None,
            "responded_at": t.responded_at.isoformat() if t.responded_at else None,
            "created_at": t.created_at.isoformat() if t.created_at else None,
        }
        for t, r, cam in rows
    ]


@router.post("/evidence-requests/{target_id}/consent/")
async def decide_consent(
    target_id: int,
    body: ConsentDecisionIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_active_user),
) -> dict:
    """El dueño de la cámara aprueba o rechaza una búsqueda histórica.
    Fail-closed: solo el owner del sitio de la cámara puede decidir."""
    sub = str(claims["sub"])
    row = (
        await db.execute(
            select(EvidenceRequestTarget, EvidenceRequest, Camera)
            .join(
                EvidenceRequest,
                EvidenceRequestTarget.request_id == EvidenceRequest.id,
            )
            .join(Camera, EvidenceRequestTarget.camera_id == Camera.id)
            .join(Site, Camera.site_id == Site.id)
            .where(EvidenceRequestTarget.id == target_id, Site.owner_user_id == sub)
            .with_for_update(of=EvidenceRequestTarget)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "solicitud no encontrada")
    target, req, cam = row

    now = datetime.now(UTC)
    if req.expires_at <= now or req.status not in ("pending", "partial"):
        raise HTTPException(410, "la solicitud ya expiró")

    if target.status != "awaiting_consent":
        return {"target_id": target.id, "status": target.status}
    if not cam.assist_reports:
        raise HTTPException(410, "la cámara dejó de participar")

    target.consent_at = now
    if body.approve:
        target.status = "consented"
    else:
        target.status = "denied"
        target.responded_at = now
        await refresh_request_status(db, req)

    ip = request.client.host if request.client else "unknown"
    db.add(
        AuditLog(
            actor_user_id=sub[:64],
            action="evidence_consent",
            resource="evidence_request_target",
            resource_id=str(target.id),
            ip=ip,
            detail={
                "request_id": req.id,
                "camera_id": cam.id,
                "approve": body.approve,
            },
        )
    )
    await db.commit()
    return {"target_id": target.id, "status": target.status}


def _request_visible(req: EvidenceRequest, claims: dict) -> None:
    """Reporter dueño de la solicitud, o staff dentro de scope."""
    sub = str(claims.get("sub"))
    roles = {str(r).lower() for r in claims.get("roles", [])}
    if claims.get("role"):
        roles.add(str(claims["role"]).lower())
    if roles & PLATFORM_ROLES:
        return
    if req.reporter_sub != sub:
        raise HTTPException(404, "solicitud no encontrada")


@router.get("/evidence-requests/{request_id}/")
async def evidence_request_detail(
    request_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Detalle de la solicitud + estado por cámara."""
    req = await db.get(EvidenceRequest, request_id)
    if req is None:
        raise HTTPException(404, "solicitud no encontrada")
    _request_visible(req, claims)
    targets = (
        (
            await db.execute(
                select(EvidenceRequestTarget)
                .where(EvidenceRequestTarget.request_id == req.id)
                .order_by(EvidenceRequestTarget.id)
            )
        )
        .scalars()
        .all()
    )
    return _request_out(req, [_target_out(t) for t in targets])


async def _request_events(db: AsyncSession, request_id: int) -> list[Event]:
    """Eventos de evidencia vinculados a la solicitud — el edge los
    etiqueta en objects[0].request_id al responder (ondemand/retro)."""
    return (
        (
            await db.execute(
                select(Event)
                .where(
                    Event.source == "ondemand_request",
                    Event.objects[0]["request_id"].astext == str(request_id),
                )
                .order_by(Event.ts)
            )
        )
        .scalars()
        .all()
    )


@router.get("/evidence-requests/{request_id}/evidence/")
async def evidence_request_evidence(
    request_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> list[dict]:
    """Matches de la búsqueda visibles para el reporter.

    Privacidad de la red: NO se expone camera_id, nombre ni ubicación
    de la cámara que capturó — el reporter ve la evidencia, no qué
    vecino la produjo (regla 12 del spec). Los blobs son ciphertext
    sellado a su pubkey: el cliente desenvuelve y descifra local."""
    req = await db.get(EvidenceRequest, request_id)
    if req is None:
        raise HTTPException(404, "solicitud no encontrada")
    _request_visible(req, claims)
    events = await _request_events(db, request_id)
    return [
        {
            "seq": i + 1,
            "event_id": ev.id,
            "ts": ev.ts.isoformat() if ev.ts else None,
            "class": (ev.objects or [{}])[0].get("class"),
            "description_ciphertext": (
                (ev.objects or [{}])[0].get("description_ciphertext")
                if req.search_mode == "live"
                else None
            ),
            "has_snapshot": bool(ev.snapshot_key),
            "has_clip": bool(ev.clip_key),
            "enc_scheme": ev.enc_scheme,
            "wrapped_keys": ev.wrapped_keys,
            "signature_valid": ev.signature_valid,
        }
        for i, ev in enumerate(events)
    ]


@router.get("/evidence-requests/{request_id}/media/{event_id}/{kind}/")
async def evidence_request_media(
    request_id: int,
    event_id: int,
    kind: str,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> Response:
    """Descarga del blob de un match — mismo contrato que
    events/{id}/media/: ciphertext tal cual (octet-stream) para que el
    cliente lo desenvuelva con su privkey. Audit-on-read."""
    from app.core.storage import get_storage

    if kind not in ("snapshot", "clip"):
        raise HTTPException(404, "tipo inválido")
    req = await db.get(EvidenceRequest, request_id)
    if req is None:
        raise HTTPException(404, "solicitud no encontrada")
    _request_visible(req, claims)
    ev = await db.get(Event, event_id)
    if ev is None or (ev.objects or [{}])[0].get("request_id") != request_id:
        # 404 y no 403: no revelar ni la existencia del evento.
        raise HTTPException(404, "evidencia no encontrada")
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
            resource=f"request_{kind}",
            resource_id=str(event_id),
            detail={"request_id": request_id, "retro": True},
        )
    )
    await db.commit()
    if ev.enc_scheme:
        media_type = "application/octet-stream"
    else:
        media_type = "image/jpeg" if kind == "snapshot" else "video/mp4"
    return Response(
        content=data,
        media_type=media_type,
        headers={"Cache-Control": "no-store"},
    )
