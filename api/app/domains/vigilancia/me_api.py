"""Cuenta del ciudadano: perfil, agentes, alertas, soporte, devices.

Extraído de router.py (split por dominio).
"""

import ipaddress
import logging
import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import Integer, and_, cast, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import (
    require_active_user,
    require_user,
)
from app.core.device_auth import hash_device_key
from app.database import get_db
from app.domains.vigilancia import service, usage
from app.domains.vigilancia.chat_report_profile import profile_folios
from app.domains.vigilancia.models import (
    Agent,
    Alert,
    AuditLog,
    Camera,
    ContactRequest,
    Event,
    EvidenceRequestTarget,
    Incident,
    IncidentEvent,
    Site,
    UserProfile,
)
from app.domains.vigilancia.realtime import publish_incident
from app.domains.vigilancia.report_appeals import (
    ReportAppealEligibility,
    ReportAppealIn,
    ReportAppealOut,
    appeal_out,
    appealable_report_review,
    find_report_appeal,
    list_report_appeals,
)
from app.domains.vigilancia.report_standing import (
    active_report_suspension,
    get_report_standing,
)
from app.domains.vigilancia.schemas import (
    ProfilePatchIn,
)
from app.domains.vigilancia.verifications_api import phone_verification_matches

log = logging.getLogger(__name__)

router = APIRouter()


@router.get("/me/profile/")
async def get_my_profile(
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Perfil de aplicación: nombre visible y teléfono (editables) +
    email/roles desde el JWT (solo lectura, fuente: identity)."""
    p = (
        (
            await db.execute(
                select(UserProfile).where(UserProfile.sub == str(claims["sub"]))
            )
        )
        .scalars()
        .first()
    )
    roles = claims.get("roles") or ([claims["role"]] if claims.get("role") else [])
    return {
        "sub": claims.get("sub"),
        # El JWT no siempre trae `email` — fallback al capturado en login.
        "email": claims.get("email") or (p.email if p else None),
        "roles": roles,
        "display_name": p.display_name if p else None,
        "phone": p.phone if p else None,
        "pubkey": p.pubkey if p else None,
    }


@router.patch("/me/profile/")
async def update_my_profile(
    body: ProfilePatchIn,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Upsert del perfil editable. Campos no enviados se conservan."""
    sub = str(claims["sub"])
    p = await db.scalar(
        select(UserProfile).where(UserProfile.sub == sub).with_for_update()
    )
    if p is None:
        p = UserProfile(sub=sub)
        db.add(p)
    if body.display_name is not None:
        p.display_name = body.display_name
    if body.phone is not None and body.phone != p.phone:
        p.phone = body.phone
        p.phone_verified_at = None
    if body.pubkey is not None:
        # T34: pubkey X25519 — la autoridad la publica para recibir
        # content-keys re-envueltas (access_grants).
        p.pubkey = body.pubkey.lower()
    await db.commit()
    return {"display_name": p.display_name, "phone": p.phone, "pubkey": p.pubkey}


@router.get("/me/chat-reports/")
async def my_chat_reports(
    limit: int = Query(25, ge=1, le=100),
    before: int | None = Query(None, gt=0, le=9223372036854775807),
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_active_user),
) -> dict:
    """Folios preliminares propios y estado de reportes, incluso sin sitio."""
    sub = str(claims["sub"])
    page = await profile_folios(db, sub, limit, before)
    return {**page, "standing": await get_report_standing(db, sub)}


@router.get("/me/report-standing/")
async def my_report_standing(
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    return await get_report_standing(db, str(claims["sub"]))


async def _require_owned_report(
    db: AsyncSession, incident_id: int, sub: str, *, lock: bool = False
) -> None:
    report = select(Incident.id).where(
        Incident.id == incident_id,
        Incident.kind == "citizen_report",
        Incident.reporter_sub == sub,
    )
    if await db.scalar(report.with_for_update() if lock else report) is None:
        raise HTTPException(404, "reporte no encontrado")


@router.get("/me/reports/{incident_id}/appeals/")
async def my_report_appeals(
    incident_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> list[ReportAppealOut]:
    await _require_owned_report(db, incident_id, str(claims["sub"]))
    return await list_report_appeals(db, incident_id)


@router.get("/me/reports/{incident_id}/appeal-eligibility/")
async def my_report_appeal_eligibility(
    incident_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> ReportAppealEligibility:
    await _require_owned_report(db, incident_id, str(claims["sub"]))
    review = await appealable_report_review(db, incident_id)
    if review and not await find_report_appeal(db, incident_id, review.id):
        return ReportAppealEligibility(review_id=review.id)
    return ReportAppealEligibility(review_id=None)


@router.post("/me/reports/{incident_id}/appeals/")
async def submit_report_appeal(
    incident_id: int,
    body: ReportAppealIn,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> ReportAppealOut:
    sub = str(claims["sub"])
    await _require_owned_report(db, incident_id, sub, lock=True)
    review = await appealable_report_review(db, incident_id)
    if not review or review.id != body.review_id:
        raise HTTPException(409, "el veredicto indicado no admite una apelación")

    detail = {"review_id": review.id, "reason": body.reason.strip()}
    existing = await find_report_appeal(db, incident_id, review.id)
    if existing:
        if existing.detail != detail:
            raise HTTPException(409, "ya existe una apelación para este veredicto")
        return appeal_out(existing)

    appeal = AuditLog(
        actor_user_id=sub[:64],
        action="report_appeal",
        resource="incident",
        resource_id=str(incident_id),
        detail=detail,
    )
    db.add(appeal)
    await db.flush()
    result = appeal_out(appeal)
    await db.commit()
    return result


@router.get("/agents/my/")
async def my_agents(
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> list[dict]:
    """Agentes edge del ciudadano (por sitios propios) — heartbeat y salud.

    Excluye los retirados ('removed') — un edge eliminado con evidencia
    conserva la fila por custodia pero no es inventario activo."""
    q = (
        select(Agent)
        .join(Site, Agent.site_id == Site.id)
        .where(
            Site.owner_user_id == str(claims["sub"]),
            Agent.status != "removed",
        )
    )
    rows = (await db.execute(q)).scalars().all()
    return [
        {
            "id": a.id,
            "site_id": a.site_id,
            "kind": a.kind,
            "model": a.model,
            "status": a.status,
            "last_seen_at": a.last_seen_at.isoformat() if a.last_seen_at else None,
            "caps": a.caps or {},
        }
        for a in rows
    ]


@router.post("/agents/{agent_id}/pairing/")
async def agent_pairing(
    agent_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Payload de pareo para el edge (QR en la web → APK lo escanea).

    El device_key solo se revela en provisioning — para parear DESPUÉS
    (teléfono nuevo, box reinstalado) se genera uno nuevo. Rotación con
    gracia: la nueva key queda pendiente y la activa sigue válida hasta
    que el nuevo equipo haga su primer heartbeat — generar el código y
    no completar el pareo ya no desconecta al edge en producción
    (M-fix UX; antes la rotación era inmediata y un usuario podía
    brickear su propio box sin saberlo). Para revocar un equipo
    comprometido de inmediato, el camino es decommission, no pairing.
    Incluye el ingest key global — el mismo secreto que ya recibe
    cualquier box vía agent.env; el device_key es lo que autentica.
    """
    agent = await db.get(Agent, agent_id)
    if not agent:
        raise HTTPException(404, "agente no encontrado")
    site = await db.get(Site, agent.site_id)
    if not site or site.owner_user_id != str(claims["sub"]):
        raise HTTPException(403, "el agente no es de tu sitio")
    if agent.decommissioned_at is not None:
        raise HTTPException(410, "agente dado de baja")
    from app.config import settings

    device_key = secrets.token_urlsafe(32)
    agent.pending_device_key_hash = hash_device_key(device_key)
    db.add(
        AuditLog(
            actor_user_id=str(claims["sub"]),
            action="agent_pairing",
            resource="agent",
            resource_id=str(agent_id),
            detail={"site_id": agent.site_id, "grace": True},
        )
    )
    await db.commit()
    return {
        "v": 1,
        "api_base": str(settings.public_api_url).rstrip("/"),
        "ingest_api_key": settings.ingest_api_key,
        "device_key": device_key,
        "agent_id": agent.id,
        "site_id": agent.site_id,
        "kind": agent.kind,
    }


@router.post("/agents/{agent_id}/evidence-key/repin/")
async def repin_evidence_key(
    agent_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Autoriza UNA rotación de la evidence_pubkey pinneada (spec GEO-IA A0).

    El heartbeat rechaza rotaciones por defecto (anti-spoof: la device_key
    no debe bastar para re-firmar el historial). Pero una reinstalación
    legítima del edge pierde la llave privada y genera una nueva — sin
    re-pin, toda firma posterior queda inválida permanentemente (prod
    piloto 2026-12: 0/3619 válidas).

    Flujo: el owner del sitio autoriza aquí → el PRÓXIMO heartbeat del
    agente fija la pubkey que el edge esté anunciando como nueva pin,
    con audit log. Una sola rotación por autorización.
    """
    agent = await db.get(Agent, agent_id)
    if not agent:
        raise HTTPException(404, "agente no encontrado")
    site = await db.get(Site, agent.site_id)
    if not site or site.owner_user_id != str(claims["sub"]):
        raise HTTPException(403, "el agente no es de tu sitio")
    if agent.decommissioned_at is not None:
        raise HTTPException(410, "agente dado de baja")
    caps = dict(agent.caps or {})
    if caps.get("repin_requested"):
        return {"status": "already_pending", "agent_id": agent_id}
    caps["repin_requested"] = True
    agent.caps = caps
    db.add(
        AuditLog(
            actor_user_id=str(claims["sub"]),
            action="evidence_key_repin_requested",
            resource="agent",
            resource_id=str(agent_id),
            detail={
                "site_id": agent.site_id,
                "pinned": (agent.evidence_pubkey or "")[:12],
            },
        )
    )
    await db.commit()
    return {
        "status": "pending",
        "agent_id": agent_id,
        "detail": "el próximo heartbeat del edge fijará su nueva clave",
    }


@router.delete("/agents/{agent_id}/", status_code=204)
async def delete_agent(
    agent_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> None:
    """Retira un edge del inventario (caso típico: registrado por error).

    Si hay eventos, cámaras o destinos de solicitudes de evidencia que
    referencian al agente, el retiro revoca su device_key y conserva su fila.
    El borrado físico se reserva para agentes sin esas referencias.
    """
    agent = await db.get(Agent, agent_id)
    if not agent:
        raise HTTPException(404, "agente no encontrado")
    site = await db.get(Site, agent.site_id)
    if not site or site.owner_user_id != str(claims["sub"]):
        raise HTTPException(403, "el agente no es de tu sitio")
    if agent.status == "removed":
        return  # idempotente — ya retirado
    has_references = await db.scalar(
        select(
            or_(
                select(Event.id).where(Event.agent_id == agent.id).exists(),
                select(Camera.id).where(Camera.agent_id == agent.id).exists(),
                select(EvidenceRequestTarget.id)
                .where(EvidenceRequestTarget.agent_id == agent.id)
                .exists(),
            )
        )
    )
    now = datetime.now(UTC)
    if has_references:
        agent.status = "removed"
        # Decommission mata la device_key al instante (device_auth la
        # rechaza) — un edge retirado no puede seguir ingiriendo.
        agent.decommissioned_at = now
        caps = dict(agent.caps or {})
        caps["removed_at"] = now.isoformat()
        agent.caps = caps
        outcome = "removed"
    else:
        await db.delete(agent)
        outcome = "deleted"
    db.add(
        AuditLog(
            actor_user_id=str(claims["sub"]),
            action="agent_delete",
            resource="agent",
            resource_id=str(agent_id),
            detail={"site_id": agent.site_id, "outcome": outcome},
        )
    )
    await db.commit()


class CitizenReportIn(BaseModel):
    description: str = Field(max_length=500)
    camera_id: int | None = None


@router.post("/incidents/report/")
async def report_suspicion(
    body: CitizenReportIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_active_user),
) -> dict:
    """ "Vi algo raro" — el ciudadano levanta un incidente manual
    (kind citizen_report, severidad low) que llega al dashboard
    staff por realtime como cualquier detección."""
    from app.core.ratelimit import allowed

    sub = str(claims["sub"])
    profile = await db.scalar(
        select(UserProfile).where(UserProfile.sub == sub).with_for_update()
    )
    suspended_until = active_report_suspension(profile)
    if suspended_until:
        raise HTTPException(
            403,
            detail={
                "error": "reports_suspended",
                "reason": "abuso confirmado en reportes previos",
                "reports_suspended_until": suspended_until.isoformat(),
            },
        )
    if not await phone_verification_matches(db, profile):
        raise HTTPException(403, "verifica tu teléfono antes de reportar")

    # Sin tope un ciudadano podía generar incidentes + realtime + push
    # ilimitados — spam operativo contra el panel municipal.
    if not await allowed(f"report:{claims['sub']}", limit=10, window_s=300):
        raise HTTPException(429, "demasiados reportes — espera unos minutos")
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
        raise HTTPException(404, "registra tu sitio primero")
    camera = None
    site = None
    if body.camera_id:
        camera = await db.get(Camera, body.camera_id)
        # Multi-sitio: la cámara puede ser de cualquier sitio del
        # ciudadano — el reporte cuelga del sitio de esa cámara.
        if not camera or camera.site_id not in site_ids:
            raise HTTPException(404, "cámara no encontrada")
        site = await db.get(Site, camera.site_id)
    else:
        site = await db.get(Site, site_ids[0])
    cam_id = (
        camera.id
        if camera
        else (
            await db.scalar(
                select(Camera.id)
                .where(
                    Camera.site_id == site.id,
                    Camera.status.notin_(["removed", "inactive"]),
                )
                .limit(1)
            )
        )
    )
    if not cam_id:
        raise HTTPException(400, "tu sitio no tiene cámaras registradas")
    event = Event(
        camera_id=cam_id,
        site_id=site.id,
        ts=datetime.now(UTC),
        source="citizen_report",
        objects=[{"class": "report", "note": body.description}],
        severity_tentative="low",
    )
    db.add(event)
    await db.flush()
    # El reporte también es un evento del ledger: sin chain_hash
    # rompía la cadena del sitio para el siguiente evento real.
    await service.link_event_to_chain(db, event)
    incident = Incident(
        site_id=site.id,
        geom=camera.geom if camera else site.geom,
        kind="citizen_report",
        reporter_sub=sub,
        severity="low",
        first_event_id=event.id,
        district_code=site.district_code,
    )
    db.add(incident)
    await db.flush()
    service.refresh_priority_and_sla(incident, 0.5)
    db.add(IncidentEvent(incident_id=incident.id, event_id=event.id))
    await db.commit()
    await publish_incident(
        {
            "type": "incident.new",
            "incident_id": incident.id,
            "kind": "citizen_report",
            "severity": "low",
            "site_id": site.id,
            "ts": incident.opened_at.isoformat() if incident.opened_at else None,
        }
    )
    return {"incident_id": incident.id, "status": "open"}


class SupportIn(BaseModel):
    category: str = Field(pattern="^(soporte|sospecha|facturacion|instalacion)$")
    subject: str = Field(min_length=3, max_length=140)
    message: str = Field(min_length=10, max_length=2000)
    nombre: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=200)


@router.post("/support/")
async def support_ticket(
    body: SupportIn,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Ticket de soporte del ciudadano → contact_requests con la
    categoría en `organizacion` (mismo canal de atención que la
    landing, marcado como soporte)."""
    ticket = ContactRequest(
        nombre=body.nombre,
        email=body.email,
        organizacion=f"soporte:{body.category}",
        mensaje=f"[{body.subject}] {body.message}",
        status="new",
        user_sub=str(claims["sub"]),
    )
    db.add(ticket)
    await db.commit()
    return {"ticket_id": ticket.id, "status": "new"}


@router.get("/support/my/")
async def my_tickets(
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> list[dict]:
    """Historial de tickets del ciudadano autenticado."""
    rows = (
        (
            await db.execute(
                select(ContactRequest)
                .where(ContactRequest.user_sub == str(claims["sub"]))
                .order_by(ContactRequest.created_at.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    out = []
    for t in rows:
        # organizacion="soporte:{cat}", mensaje="[{subject}] {body}"
        cat = (t.organizacion or "").removeprefix("soporte:")
        subject = t.mensaje or ""
        if subject.startswith("[") and "]" in subject:
            subject = subject[1 : subject.index("]")]
        out.append(
            {
                "id": t.id,
                "category": cat,
                "subject": subject,
                "status": t.status,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
        )
    return out


@router.get("/usage/my/")
async def my_usage(
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> list[dict]:
    """Uso real por cámara del ciudadano (T48): bytes/eventos hoy y
    acumulado — base del medidor N2 con datos medidos, no estimados."""
    q = (
        select(Camera)
        .join(Site, Camera.site_id == Site.id)
        .where(
            Site.owner_user_id == str(claims["sub"]),
            Camera.status != "removed",
        )
    )
    cameras = (await db.execute(q)).scalars().all()
    return [usage.usage_out(c) for c in cameras]


@router.get("/alerts/my-alerts/")
async def my_alerts(
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> list[dict]:
    """Alertas destinadas al ciudadano autenticado (por sitios propios).

    Las alertas sin incidente (watchdog de flota, digest diario) llevan
    incident_id NULL: el join es LEFT para no ocultarlas — el aviso
    'edge offline' al dueño es exactamente el que debe verse en /alertas.
    """
    # Alert no tiene columna site_id: las alertas de incidente se
    # resuelven por el join; las huérfanas (watchdog/digest) por
    # payload->>'site_id' — el watchdog lo guarda ahí (ver watchdog.py).
    orphan_site_ids = select(Site.id).where(Site.owner_user_id == str(claims["sub"]))
    q = (
        select(Alert, Incident)
        .outerjoin(Incident, Alert.incident_id == Incident.id)
        .outerjoin(Site, Incident.site_id == Site.id)
        .where(
            or_(
                Site.owner_user_id == str(claims["sub"]),
                and_(
                    Alert.incident_id.is_(None),
                    cast(Alert.payload["site_id"].astext, Integer).in_(orphan_site_ids),
                ),
                # Avisos dirigidos a un usuario concreto sin sitio de por
                # medio (consentimiento retro, resultado de búsqueda) —
                # el reporter puede no tener cámaras propias.
                and_(
                    Alert.incident_id.is_(None),
                    Alert.payload["user_id"].astext == str(claims["sub"]),
                ),
            )
        )
        .order_by(Alert.created_at.desc())
        .limit(limit)
    )
    rows = (await db.execute(q)).all()
    return [
        {
            "id": a.id,
            "incident_id": a.incident_id,
            "channel": a.channel,
            "payload": a.payload,
            "message": (a.payload or {}).get("message")
            or (a.payload or {}).get("body")
            or (a.payload or {}).get("detail"),
            "status": a.status,
            "severity": i.severity if i else None,
            "kind": i.kind if i else (a.payload or {}).get("kind"),
            "sent_at": (a.sent_at or a.created_at).isoformat()
            if (a.sent_at or a.created_at)
            else None,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a, i in rows
    ]


@router.post("/alerts/{alert_id}/acknowledge/")
async def acknowledge_alert(
    alert_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """El ciudadano marca la alerta como vista (status → acked)."""
    alert = await db.get(Alert, alert_id)
    if not alert:
        raise HTTPException(404, "alerta no encontrada")
    user_id = str(claims["sub"])
    if alert.incident_id is not None:
        # Solo el dueño del sitio del incidente puede acusarla
        incident = await db.get(Incident, alert.incident_id)
        site = await db.get(Site, incident.site_id) if incident else None
        allowed = bool(site and site.owner_user_id == user_id)
    else:
        payload = alert.payload or {}
        allowed = payload.get("user_id") == user_id
        if not allowed and payload.get("site_id") is not None:
            try:
                payload_site_id = int(payload["site_id"])
            except (TypeError, ValueError):
                payload_site_id = None
            site = None
            if payload_site_id is not None:
                site = await db.get(Site, payload_site_id)
            allowed = bool(site and site.owner_user_id == user_id)
    if not allowed:
        raise HTTPException(403, "alerta ajena")
    alert.status = "acked"
    await db.commit()
    return {"id": alert.id, "status": alert.status}


@router.post("/devices/")
async def register_device_token(
    body: dict,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Registra token FCM/push del dispositivo del ciudadano (R23)."""
    from app.domains.vigilancia.models import DeviceToken

    token = body.get("token", "")
    if not token or len(token) < 20:
        raise HTTPException(400, "token inválido")
    existing = (
        await db.execute(select(DeviceToken).where(DeviceToken.token == token))
    ).scalar_one_or_none()
    if existing:
        # Re-registro: el token puede venir de otro usuario (teléfono
        # cambió de dueño) o estar disabled por un DeviceNotRegistered
        # viejo — se reactiva y re-asigna.
        existing.user_id = str(claims["sub"])
        existing.platform = body.get("platform", existing.platform)
        existing.last_seen_at = datetime.now(UTC)
        existing.disabled_at = None
        await db.commit()
        return {"id": existing.id, "status": "exists"}
    dt = DeviceToken(
        user_id=str(claims["sub"]),
        token=token,
        platform=body.get("platform", "android"),
        last_seen_at=datetime.now(UTC),
    )
    db.add(dt)
    await db.commit()
    return {"id": dt.id, "status": "registered"}


@router.get("/geo/suggest/")
async def geo_suggest(request: Request, claims: dict = Depends(require_user)) -> dict:
    """Ubicación aproximada por geolocalización de la IP pública del
    cliente — autocompleta el onboarding cuando el usuario no comparte
    GPS. Precisión: distrito/ciudad (suficiente para centrar el mapa y
    que el usuario la ajuste). Devuelve lat/lon null si no se puede."""
    import httpx

    fwd = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    ip = fwd or (request.client.host if request.client else "")
    try:
        addr = ipaddress.ip_address(ip)
        if addr.is_private or addr.is_loopback or addr.is_link_local:
            return {"lat": None, "lon": None, "source": None}
    except ValueError:
        return {"lat": None, "lon": None, "source": None}
    try:
        async with httpx.AsyncClient(timeout=4) as client:
            r = await client.get(
                f"http://ip-api.com/json/{ip}?fields=status,lat,lon,city,regionName"
            )
            data = r.json()
        if data.get("status") == "success":
            return {
                "lat": data["lat"],
                "lon": data["lon"],
                "city": data.get("city"),
                "source": "ip-geo",
            }
    except Exception:
        log.debug("geo suggest falló para %s", ip)
    return {"lat": None, "lon": None, "source": None}
