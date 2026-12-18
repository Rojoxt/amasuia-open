"""Endpoints M2M para agent-runtime — PolicIA (T103, spec
POLICIA-AGENT-RUNTIME).

agent-runtime llama estas rutas con `X-Service-Token` (fail-closed,
constant-time) y transporta al actor real en `X-User-ID`:
- `wa:{phone}` — vecino por WhatsApp (el session router lo fija)
- `{sub}` — usuario web autenticado
- `anonymous` — sin identidad resoluble

Reglas de dominio:
- El actor solo ve SUS incidentes/reportes; `nearby` se limita a
  sitios con `municipal_opt_in` (privacidad federada).
- Nunca se expone ciphertext ni plaintext de evidencia — solo
  metadatos/folio/estado.
- Mutaciones reutilizan `issue_evidence_request` (dedup, radius,
  rate-limit y consentimiento `assist_reports` intactos).
"""

import hmac
import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.ratelimit import allowed
from app.database import get_db
from app.domains.vigilancia.helpers import _geom_geojson
from app.domains.vigilancia.helpers import digits as _digits
from app.domains.vigilancia.models import (
    Agent,
    AuditLog,
    Camera,
    ContactRequest,
    Event,
    EvidenceRequest,
    EvidenceRequestTarget,
    ExternalInbound,
    Incident,
    IncidentEvent,
    Site,
    UserProfile,
    UserVerification,
)
from app.domains.vigilancia.requests_api import (
    RETRO_RL_LIMIT,
    RETRO_RL_WINDOW,
    RL_LIMIT,
    RL_WINDOW,
    _incident_visible_to_reporter,
    _request_out,
    _target_out,
    _validate_retro_params,
    issue_evidence_request,
)

log = logging.getLogger(__name__)
router = APIRouter()

MAX_NEARBY_RADIUS = 5000


def _agent_actor(request: Request) -> str:
    """Valida el token M2M de agent-runtime y devuelve el actor
    (`X-User-ID`). Fail-closed: sin token configurado → 503."""
    expected = settings.agent_service_token
    if not expected:
        raise HTTPException(503, "agent endpoints no configurados")
    got = request.headers.get("X-Service-Token", "")
    if not hmac.compare_digest(got, expected):
        raise HTTPException(401, "service token inválido")
    return (request.headers.get("X-User-ID") or "anonymous")[:128]


async def _verified_whatsapp_profile(
    db: AsyncSession, actor: str
) -> UserProfile | None:
    if not actor.startswith("wa:"):
        return None
    phone = actor[3:].removeprefix("+")
    if not phone.isascii() or not phone.isdecimal() or not 7 <= len(phone) <= 15:
        return None
    proof = (
        select(UserVerification.id)
        .where(
            UserVerification.user_sub == UserProfile.sub,
            UserVerification.kind == "phone",
            UserVerification.status == "approved",
            UserVerification.payload["phone"].astext == UserProfile.phone,
        )
        .exists()
    )
    profiles = (
        await db.scalars(
            select(UserProfile)
            .where(
                func.regexp_replace(UserProfile.phone, r"\D", "", "g") == phone,
                UserProfile.phone_verified_at.isnot(None),
                proof,
            )
            .order_by(UserProfile.id)
            .limit(2)
            .with_for_update()
        )
    ).all()
    if len(profiles) != 1 or profiles[0].status != "active":
        return None
    return profiles[0]


async def _resolve_sub(db: AsyncSession, actor: str) -> str | None:
    """Traduce el actor a user_sub cuando es posible:
    `wa:{phone}` → UserProfile por sufijo de dígitos; otro string se
    asume sub directo (solo lectura de lo propio)."""
    if actor.startswith("wa:"):
        digits = _digits(actor[3:])
        if not digits:
            return None
        # Pre-filtro SQL: solo filas cuyos dígitos normalizados pueden
        # matchear por sufijo — antes se cargaba toda la tabla de
        # perfiles con teléfono (O(n) por request del agente).
        profile_digits = func.regexp_replace(UserProfile.phone, r"\D", "", "g")
        profiles = (
            (
                await db.execute(
                    select(UserProfile)
                    .where(UserProfile.phone.isnot(None))
                    .where(
                        or_(
                            profile_digits.like(f"%{digits}"),
                            literal(digits).like(
                                func.concat("%", profile_digits)
                            ),
                        )
                    )
                )
            )
            .scalars()
            .all()
        )
        for p in profiles:
            sp = _digits(p.phone)
            if sp and (sp.endswith(digits) or digits.endswith(sp)):
                return p.sub
        return None
    return actor if actor != "anonymous" else None


def _incident_brief(i: Incident, site: Site | None) -> dict:
    """Serialización mínima para el agente — sin evidencia ni PII."""
    return {
        "id": i.id,
        "kind": i.kind,
        "severity": i.severity,
        "status": i.status,
        "district_code": i.district_code or (site.district_code if site else None),
        "site_name": site.name if site else None,
        "federated_group": i.federated_group,
        "opened_at": i.opened_at.isoformat() if i.opened_at else None,
        "resolved_at": i.resolved_at.isoformat() if i.resolved_at else None,
        "location": _geom_geojson(i.geom),
    }


@router.get("/agent/incidents/")
async def agent_my_incidents(
    request: Request,
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Incidentes de los sitios del actor (vecino/operador)."""
    actor = _agent_actor(request)
    sub = await _resolve_sub(db, actor)
    if sub is None:
        return {"items": [], "actor": actor, "verified": False}
    rows = (
        await db.execute(
            select(Incident, Site)
            .join(Site, Incident.site_id == Site.id)
            .where(Site.owner_user_id == sub)
            .order_by(Incident.opened_at.desc())
            .limit(limit)
        )
    ).all()
    return {
        "items": [_incident_brief(i, s) for i, s in rows],
        "actor": actor,
        "verified": True,
    }


@router.get("/agent/reports/{report_id}/")
async def agent_report_status(
    report_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Estado de un evidence_request — solo si el actor es el reporter
    (sub resuelto o identidad wa: original)."""
    actor = _agent_actor(request)
    req = (
        await db.execute(select(EvidenceRequest).where(EvidenceRequest.id == report_id))
    ).scalar_one_or_none()
    if req is None:
        raise HTTPException(404, "reporte no encontrado")
    if req.search_mode == "retro" and actor.startswith("wa:"):
        profile = await _verified_whatsapp_profile(db, actor)
        if profile is None or req.reporter_sub != profile.sub:
            raise HTTPException(404, "reporte no encontrado")
        return _request_out(req)
    sub = await _resolve_sub(db, actor)
    if req.reporter_sub not in {actor, sub}:
        raise HTTPException(404, "reporte no encontrado")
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
    out = _request_out(req, [_target_out(t) for t in targets])
    # Solo metadatos de evidencia: nunca URLs ni contenido.
    out["evidence_events"] = [
        {"event_id": t.evidence_event_id} for t in targets if t.evidence_event_id
    ]
    return out


@router.get("/agent/nearby/")
async def agent_nearby_activity(
    request: Request,
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    radius: int = Query(1000, ge=100, le=MAX_NEARBY_RADIUS),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Actividad federada cerca de un punto — solo sitios con
    `municipal_opt_in` (el que no consintió no aparece)."""
    _agent_actor(request)
    from geoalchemy2 import Geography
    from geoalchemy2.elements import WKTElement

    point = WKTElement(f"POINT({lon} {lat})", srid=4326)
    rows = (
        await db.execute(
            select(Incident, Site)
            .join(Site, Incident.site_id == Site.id)
            .where(
                Site.municipal_opt_in.is_(True),
                Incident.status == "open",
                func.ST_DWithin(Incident.geom.cast(Geography), point, radius),
            )
            .order_by(Incident.opened_at.desc())
            .limit(50)
        )
    ).all()
    return {
        "items": [_incident_brief(i, s) for i, s in rows],
        "radius_m": radius,
        "center": {"lat": lat, "lon": lon},
    }


@router.get("/agent/edges/")
async def agent_my_edges(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Diagnóstico de edges/cámaras de los sitios del actor (T93 —
    agente técnico). Reusa `assess_fleet` (watchdog) filtrado por los
    sitios del actor: status, last_seen, issues con remediation.
    Sin evidencia ni PII — solo salud operativa."""
    actor = _agent_actor(request)
    sub = await _resolve_sub(db, actor)
    if sub is None:
        return {"items": [], "actor": actor, "verified": False}

    sites = (
        (await db.execute(select(Site).where(Site.owner_user_id == sub)))
        .scalars()
        .all()
    )
    if not sites:
        return {"items": [], "actor": actor, "verified": True}
    site_ids = [s.id for s in sites]

    agents = (
        (
            await db.execute(
                select(Agent).where(
                    Agent.site_id.in_(site_ids),
                    Agent.decommissioned_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    cameras = (
        (
            await db.execute(
                select(Camera).where(
                    Camera.site_id.in_(site_ids),
                    Camera.status != "removed",
                )
            )
        )
        .scalars()
        .all()
    )

    from app.domains.vigilancia.watchdog import assess_fleet

    fleet_by_agent = {
        f["agent_id"]: f for f in await assess_fleet(db)
    }
    cams_by_site: dict[int, list[dict]] = {}
    for c in cameras:
        cams_by_site.setdefault(c.site_id, []).append(
            {
                "id": c.id,
                "name": c.name,
                "brand": c.brand,
                "model": c.model,
                "status": c.status,
            }
        )
    agents_by_site: dict[int, list[dict]] = {}
    for a in agents:
        f = fleet_by_agent.get(a.id, {})
        agents_by_site.setdefault(a.site_id, []).append(
            {
                "agent_id": a.id,
                "kind": a.kind,
                "status": a.status,
                "firmware_ver": a.firmware_ver,
                "model": a.model,
                "last_seen_at": a.last_seen_at.isoformat()
                if a.last_seen_at
                else None,
                "cameras": f.get("cameras", 0),
                "issues": f.get("issues", []),
                "healthy": f.get("healthy", a.status == "online"),
            }
        )

    return {
        "items": [
            {
                "site_id": s.id,
                "site_name": s.name,
                "district_code": s.district_code,
                "agents": agents_by_site.get(s.id, []),
                "cameras": cams_by_site.get(s.id, []),
            }
            for s in sites
        ],
        "actor": actor,
        "verified": True,
    }


class AgentEscalateIn(BaseModel):
    reason: str = Field(..., min_length=3, max_length=200)
    summary: str = Field(..., min_length=3, max_length=2000)


@router.post("/agent/escalate/", status_code=201)
async def agent_escalate(
    body: AgentEscalateIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Escalación a humano (T94): el agente crea un ticket de soporte
    con el resumen del caso. El actor wa:/sub resuelve perfil para
    contacto; anónimo queda con su teléfono como contacto."""
    actor = _agent_actor(request)
    if not await allowed(
        f"amasuia:rl:esc:{actor}", limit=3, window_s=86400
    ):
        raise HTTPException(429, "demasiadas escalaciones")
    sub = await _resolve_sub(db, actor)
    profile = None
    if sub:
        profile = await db.scalar(
            select(UserProfile).where(UserProfile.sub == sub)
        )
    phone = (profile.phone if profile else None) or (
        actor[3:] if actor.startswith("wa:") else None
    )
    email = (profile.email if profile else None) or (
        f"wa-{_digits(phone)}@whatsapp.invalid" if phone else "agente@amasuia.local"
    )
    nombre = (profile.display_name if profile else None) or "Vecino WhatsApp"
    ticket = ContactRequest(
        nombre=nombre[:120],
        email=email[:200],
        telefono=(phone or "")[:30] or None,
        organizacion="soporte:agente-ia",
        mensaje=(
            f"[{body.reason}] {body.summary.strip()}\n\n"
            f"actor: {actor}"
        )[:4000],
        status="new",
        user_sub=sub,
    )
    db.add(ticket)
    await db.flush()
    db.add(
        AuditLog(
            actor_user_id=actor[:64],
            action="agent_escalation",
            resource="contact_request",
            resource_id=str(ticket.id),
            ip="agent-runtime",
            detail={"reason": body.reason[:200]},
        )
    )
    await db.commit()
    return {"ticket_id": ticket.id, "status": "new"}


class AgentEvidenceRequestIn(BaseModel):
    lat: float = Field(..., ge=-90, le=90)
    lon: float = Field(..., ge=-180, le=180)
    radius_m: int = Field(300, ge=50, le=1000)
    note: str | None = Field(None, max_length=500)
    incident_id: int | None = None


@router.post("/agent/evidence-requests/", status_code=201)
async def agent_create_evidence_request(
    body: AgentEvidenceRequestIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Evidence request a nombre del actor — mismas reglas que el
    flujo ciudadano: dedup <200m/30min, rate-limit, solo cámaras
    `assist_reports`. El actor viaja como reporter_sub."""
    actor = _agent_actor(request)
    if not await allowed(
        f"amasuia:rl:evreq:{actor}", limit=RL_LIMIT, window_s=RL_WINDOW
    ):
        raise HTTPException(429, "demasiadas solicitudes de evidencia")
    req, created, _targets = await issue_evidence_request(
        db,
        reporter_sub=actor,
        reporter_phone=actor[3:] if actor.startswith("wa:") else None,
        latitude=body.lat,
        longitude=body.lon,
        radius_m=body.radius_m,
        note=body.note,
        incident_id=body.incident_id,
        ip="agent-runtime",
    )
    await db.commit()
    return {**_request_out(req), "created": created}


class AgentRetroEvidenceRequestIn(AgentEvidenceRequestIn):
    ts_from: datetime
    ts_to: datetime
    class_hint: str | None = Field(None, max_length=20)


@router.post("/agent/evidence-requests/retro/", status_code=201)
async def agent_create_whatsapp_retro_request(
    body: AgentRetroEvidenceRequestIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Crea una orden histórica para la cuenta vinculada al remitente."""
    actor = _agent_actor(request)
    profile = await _verified_whatsapp_profile(db, actor)
    if profile is None:
        raise HTTPException(403, "vincula tu número verificado a una cuenta")
    if not profile.pubkey:
        raise HTTPException(
            409, "publica tu clave de cifrado para buscar en el historial"
        )
    if body.incident_id is not None and not await _incident_visible_to_reporter(
        db, body.incident_id, profile.sub
    ):
        raise HTTPException(404, "incidente no encontrado")
    _validate_retro_params(
        now=datetime.now(UTC),
        radius_m=body.radius_m,
        ts_from=body.ts_from,
        ts_to=body.ts_to,
        class_hint=body.class_hint,
    )
    if not await allowed(
        f"amasuia:rl:retro:{profile.sub}",
        limit=RETRO_RL_LIMIT,
        window_s=RETRO_RL_WINDOW,
        strict=True,
    ):
        raise HTTPException(429, "límite diario de búsquedas históricas alcanzado")
    req, created, _ = await issue_evidence_request(
        db,
        reporter_sub=profile.sub,
        reporter_phone=_digits(actor[3:]),
        latitude=body.lat,
        longitude=body.lon,
        radius_m=body.radius_m,
        note=body.note,
        incident_id=body.incident_id,
        ts_from=body.ts_from,
        ts_to=body.ts_to,
        class_hint=body.class_hint,
        ip="agent-runtime",
    )
    await db.commit()
    return {**_request_out(req), "created": created}


class AgentComplaintDraftIn(BaseModel):
    summary: str = Field(..., min_length=10, max_length=2000)
    incident_id: int | None = None


@router.post("/agent/complaints/draft/", status_code=201)
async def agent_draft_complaint(
    body: AgentComplaintDraftIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Borrador de denuncia con folio de integridad de la evidencia
    vinculada. No persiste un caso formal — eso lo hace la derivación
    a autoridad (T104); aquí queda audit_log del draft."""
    actor = _agent_actor(request)
    sub = await _resolve_sub(db, actor)

    incident = None
    folio = None
    if body.incident_id is not None:
        incident = await db.get(Incident, body.incident_id)
        if incident is None:
            raise HTTPException(404, "incidente no encontrado")
        site = await db.get(Site, incident.site_id)
        # Visibilidad: sitio propio, o incidente reportado por el actor
        # vía inbound WhatsApp, o sitio opted-in (contexto público).
        owns = site and site.owner_user_id == sub
        reported = await db.scalar(
            select(IncidentEvent.event_id)
            .join(
                ExternalInbound,
                IncidentEvent.event_id == ExternalInbound.event_db_id,
            )
            .where(
                IncidentEvent.incident_id == incident.id,
                ExternalInbound.user_id == actor,
            )
            .limit(1)
        )
        if not (owns or reported or (site and site.municipal_opt_in)):
            raise HTTPException(404, "incidente no encontrado")
        # Folio: chain_hash del último evento vinculado — la denuncia
        # cita la evidencia por su hash, nunca por contenido.
        last_link = (
            await db.execute(
                select(IncidentEvent)
                .where(IncidentEvent.incident_id == incident.id)
                .order_by(IncidentEvent.added_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if last_link:
            ev = await db.get(Event, last_link.event_id)
            folio = ev.chain_hash if ev else None

    draft = (
        "DENUNCIA CIUDADANA — AmasuIA (borrador)\n\n"
        f"Narración del vecino:\n{body.summary.strip()}\n\n"
    )
    if incident is not None:
        draft += (
            f"Incidente vinculado: #{incident.id} "
            f"({incident.kind}, {incident.severity})\n"
        )
    if folio:
        draft += f"Folio de integridad de evidencia: {folio}\n"
    draft += (
        "\nGenerado por PolicIA (agent-runtime) — pendiente de revisión "
        "y derivación a la autoridad del distrito."
    )

    db.add(
        AuditLog(
            actor_user_id=actor[:64],
            action="complaint_draft",
            resource="incident" if incident else "complaint",
            resource_id=str(body.incident_id or "draft"),
            ip="agent-runtime",
            detail={"summary_len": len(body.summary), "folio": folio},
        )
    )
    await db.commit()
    return {
        "status": "draft",
        "draft": draft,
        "incident_id": body.incident_id,
        "folio": folio,
    }


@router.get("/agent/installers/nearby/")
async def agent_nearby_installers(
    request: Request,
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    radius_km: float = Query(default=25, ge=0.5, le=200),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """T24/T41: técnicos certificados cercanos para derivación humana
    del asistente de instalación. Solo devuelve datos de contacto
    público del negocio — nunca datos del instalador como usuario."""
    actor = _agent_actor(request)
    if not await allowed(f"amasuia:rl:agent-inst:{actor}", limit=30, window_s=3600):
        raise HTTPException(429, "rate limit excedido")
    from geoalchemy2 import Geography
    from geoalchemy2.elements import WKTElement

    from app.domains.vigilancia.models import InstallerProfile

    point = WKTElement(f"POINT({lon} {lat})", srid=4326)
    rows = (
        await db.execute(
            select(
                InstallerProfile,
                func.ST_Distance(
                    InstallerProfile.service_geom.cast(Geography), point
                ).label("dist"),
            )
            .where(
                InstallerProfile.status == "active",
                InstallerProfile.service_geom.isnot(None),
                func.ST_DWithin(
                    InstallerProfile.service_geom.cast(Geography),
                    point,
                    radius_km * 1000,
                ),
            )
            .order_by("dist")
            .limit(10)
        )
    ).all()
    return {
        "items": [
            {
                "business_name": p.business_name,
                "phone": p.phone,
                "distance_m": int(d),
                "covers_point": d <= p.service_radius_km * 1000,
            }
            for p, d in rows
        ],
        "center": {"lat": lat, "lon": lon},
        "radius_km": radius_km,
    }
