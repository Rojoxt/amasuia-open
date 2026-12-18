"""Endpoints staff-only: cola de verificación humana (R26), authorities,
municipal agreements/feed (R25), audit log (N7 spec)."""

import logging
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from geoalchemy2 import WKTElement
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import (
    StaffScope,
    police_scope,
    staff_scope,
)
from app.core.comms_client import get_media_client
from app.database import get_db
from app.domains.vigilancia.models import (
    AuditLog,
    Authority,
    Camera,
    Event,
    Incident,
    MediaJob,
    MunicipalAgreement,
    Site,
    StaffDistrict,
    UserProfile,
    UserVerification,
    VerifyQueue,
)
from app.domains.vigilancia.report_appeals import (
    QueuedReportAppeal,
    ReportAppealOut,
    incident_audit,
    latest_report_review,
    list_report_appeals,
    pending_report_appeals,
)
from app.domains.vigilancia.report_standing import (
    apply_report_suspension,
    get_report_standing,
    report_score,
)
from app.domains.vigilancia.scoping import (
    camera_in_scope,
    event_where,
    incident_in_scope,
    incident_where,
)
from app.domains.vigilancia.wan_usage import compute_wan_series

log = logging.getLogger(__name__)

router = APIRouter(prefix="/vigilancia/staff", tags=["staff"])


# ----------------------------------------------------------------------
# Jurisdicción de autoridad (staff_districts): identity-service no
# emite `districts` — se asigna aquí por plataforma/admin-key.
# ----------------------------------------------------------------------
@router.get("/my-scope/")
async def my_scope(
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    """Distritos del actor con nombre — la autoridad no tiene otra
    forma de saber su jurisdicción (GET /scopes/ es solo plataforma)
    y la necesita para el feed municipal y el mapa."""
    districts = []
    if scope.districts is not None:
        from app.domains.geo.service import label_of

        districts = [
            {"code": c, "name": await label_of(db, c)} for c in sorted(scope.districts)
        ]
    return {
        "actor": scope.actor,
        "restricted": scope.districts is not None,
        "districts": districts,
    }


class ScopeGrantIn(BaseModel):
    user_sub: str = Field(min_length=3, max_length=64)
    district_code: str = Field(pattern=r"^\d{6}$")


def _platform_only(scope: StaffScope) -> None:
    if scope.districts is not None:
        raise HTTPException(403, "solo plataforma gestiona jurisdicciones")


@router.get("/scopes/")
async def list_scopes(
    user_sub: str | None = Query(None, max_length=64),
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[dict]:
    _platform_only(scope)
    q = select(StaffDistrict).order_by(StaffDistrict.user_sub)
    if user_sub:
        q = q.where(StaffDistrict.user_sub == user_sub)
    rows = (await db.execute(q)).scalars().all()
    from app.domains.geo.service import attach_district_names

    return await attach_district_names(
        db,
        [
            {
                "id": s.id,
                "user_sub": s.user_sub,
                "district_code": s.district_code,
                "granted_by": s.granted_by,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in rows
        ],
    )


@router.post("/scopes/", status_code=201)
async def grant_scope(
    body: ScopeGrantIn,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    _platform_only(scope)
    existing = (
        await db.execute(
            select(StaffDistrict).where(
                StaffDistrict.user_sub == body.user_sub,
                StaffDistrict.district_code == body.district_code,
            )
        )
    ).scalar_one_or_none()
    if existing:
        return {
            "id": existing.id,
            "user_sub": existing.user_sub,
            "district_code": existing.district_code,
        }
    row = StaffDistrict(
        user_sub=body.user_sub,
        district_code=body.district_code,
        granted_by=scope.actor,
    )
    db.add(row)
    db.add(
        AuditLog(
            actor_user_id=scope.actor,
            action="scope_grant",
            resource="staff_districts",
            resource_id=body.user_sub,
            detail={"district_code": body.district_code},
        )
    )
    await db.commit()
    await db.refresh(row)
    return {"id": row.id, "user_sub": row.user_sub, "district_code": row.district_code}


@router.delete("/scopes/{scope_id}/", status_code=204)
async def revoke_scope(
    scope_id: int,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> None:
    _platform_only(scope)
    row = await db.get(StaffDistrict, scope_id)
    if not row:
        raise HTTPException(404, "asignación no encontrada")
    db.add(
        AuditLog(
            actor_user_id=scope.actor,
            action="scope_revoke",
            resource="staff_districts",
            resource_id=row.user_sub,
            detail={"district_code": row.district_code},
        )
    )
    await db.delete(row)
    await db.commit()


# ----------------------------------------------------------------------
# Verify queue (verificación humana antes de escalar, R26)
# ----------------------------------------------------------------------
class VerifyDecisionIn(BaseModel):
    decision: str = Field(pattern="^(confirmed|rejected)$")
    note: str | None = Field(None, max_length=500)


@router.get("/verify-queue/")
async def verify_queue(
    status: str = Query("pending", pattern="^(pending|confirmed|rejected)$"),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[dict]:
    q = (
        select(VerifyQueue, Event)
        .join(Event, VerifyQueue.event_id == Event.id)
        .where(VerifyQueue.status == status, *event_where(scope))
        .order_by(VerifyQueue.priority.asc(), VerifyQueue.id)
        .limit(limit)
    )
    rows = (await db.execute(q)).all()
    return [
        {
            "id": v.id,
            "event_id": e.id,
            "camera_id": e.camera_id,
            "ts": e.ts.isoformat(),
            "source": e.source,
            "objects": e.objects or [],
            "audio_hits": e.audio_hits,
            "snapshot_key": e.snapshot_key,
            "severity": e.severity_tentative,
            "priority": v.priority,
        }
        for v, e in rows
    ]


@router.post("/verify-queue/{queue_id}/decision/")
async def verify_decision(
    queue_id: int,
    body: VerifyDecisionIn,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    actor = scope.actor
    v = await db.get(VerifyQueue, queue_id)
    if not v or v.status != "pending":
        raise HTTPException(404, "item no encontrado o ya decidido")
    ev_scope = await db.get(Event, v.event_id)
    if scope.districts is not None and ev_scope is not None:
        _site = await db.get(Site, ev_scope.site_id)
        if (
            not _site
            or not _site.municipal_opt_in
            or (_site.district_code not in scope.districts)
        ):
            raise HTTPException(404, "item no encontrado o ya decidido")
    v.status = body.decision
    v.assigned_to = actor
    v.decided_at = datetime.now(UTC)
    event = await db.get(Event, v.event_id)
    if event:
        event.status = "confirmed" if body.decision == "confirmed" else "discarded"
        if body.decision == "rejected":
            # Falso positivo → el incidente queda marcado si existe
            from app.domains.vigilancia.models import IncidentEvent

            inc_id = (
                await db.execute(
                    select(IncidentEvent.incident_id).where(
                        IncidentEvent.event_id == event.id
                    )
                )
            ).scalar_one_or_none()
            if inc_id:
                inc = await db.get(Incident, inc_id)
                if inc and inc.status in ("open", "tracking"):
                    inc.status = "false_positive"
                    inc.verified_by = actor
    await db.commit()
    return {"id": v.id, "status": v.status}


# ----------------------------------------------------------------------
# Authorities (PNP / serenazgo) — CRUD admin
# ----------------------------------------------------------------------
class AuthorityIn(BaseModel):
    kind: str = Field(pattern="^(pnp_comisaria|serenazgo|seguridad_ciudadana)$")
    name: str = Field(min_length=3, max_length=200)
    lat: float | None = None
    lon: float | None = None
    coverage_geojson: dict | None = None  # Polygon GeoJSON
    contact_channels: dict | None = None


@router.post("/authorities/")
async def create_authority(
    body: AuthorityIn,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    _platform_only(scope)
    geom = None
    if body.lon is not None and body.lat is not None:
        geom = WKTElement(f"POINT({body.lon} {body.lat})", srid=4326)
    coverage = None
    if body.coverage_geojson:
        coverage = func.ST_GeomFromGeoJSON(
            __import__("json").dumps(body.coverage_geojson)
        )
    auth = Authority(
        kind=body.kind,
        name=body.name,
        geom=geom,
        coverage=coverage,
        contact_channels=body.contact_channels,
    )
    db.add(auth)
    await db.commit()
    return {"id": auth.id, "name": auth.name}


@router.get("/authorities/")
async def list_authorities(
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[dict]:
    # Entidades institucionales (términos de coordinación) — mismo
    # criterio que agreements/scopes/audit-log: solo plataforma.
    _platform_only(scope)
    rows = (
        (await db.execute(select(Authority).where(Authority.active.is_(True))))
        .scalars()
        .all()
    )
    return [
        {
            "id": a.id,
            "kind": a.kind,
            "name": a.name,
            "contact_channels": a.contact_channels,
        }
        for a in rows
    ]


# ----------------------------------------------------------------------
# Municipal agreements + feed federado (R25)
# ----------------------------------------------------------------------
class AgreementIn(BaseModel):
    district_code: str = Field(pattern=r"^\d{6}$")
    municipality_name: str = Field(min_length=3, max_length=200)
    scope: dict | None = None
    legal_basis: str | None = Field(None, max_length=60)


@router.get("/agreements/")
async def list_agreements(
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[dict]:
    """Convenios municipales registrados — el admin UI los gestiona
    sin tocar SQL. Solo plataforma los ve (terms comerciales)."""
    _platform_only(scope)
    rows = (
        (await db.execute(select(MunicipalAgreement).order_by(MunicipalAgreement.id)))
        .scalars()
        .all()
    )
    from app.domains.geo.service import attach_district_names

    return await attach_district_names(
        db,
        [
            {
                "id": a.id,
                "district_code": a.district_code,
                "municipality_name": a.municipality_name,
                "scope": a.scope,
                "legal_basis": a.legal_basis,
                "status": a.status,
                "signed_at": a.signed_at.isoformat() if a.signed_at else None,
            }
            for a in rows
        ],
    )


@router.post("/agreements/")
async def create_agreement(
    body: AgreementIn,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    # staff_scope acepta admin-key (ops) y JWT de plataforma — antes
    # solo require_admin, así el admin UI no podía gestionar convenios.
    _platform_only(scope)
    # Idempotente por distrito: un segundo convenio activo duplicado
    # rompía el feed (scalar_one_or_none → MultipleResultsFound → 500).
    existing = (
        (
            await db.execute(
                select(MunicipalAgreement).where(
                    MunicipalAgreement.district_code == body.district_code,
                    MunicipalAgreement.status == "active",
                )
            )
        )
        .scalars()
        .first()
    )
    if existing:
        return {"id": existing.id, "status": existing.status, "already": True}
    ag = MunicipalAgreement(
        district_code=body.district_code,
        municipality_name=body.municipality_name,
        scope=body.scope or {"feeds": ["eventos_federados", "stats"]},
        legal_basis=body.legal_basis,
        status="active",
        signed_at=datetime.now(UTC),
    )
    db.add(ag)
    await db.commit()
    return {"id": ag.id, "status": ag.status}


@router.get("/municipal/feed/")
async def municipal_feed(
    district_code: str = Query(..., pattern=r"^\d{6}$"),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    """Feed federado por distrito: solo sitios con municipal_opt_in y
    solo si el distrito tiene convenio activo (R25)."""
    if scope.districts is not None and district_code not in scope.districts:
        raise HTTPException(403, "distrito fuera de tu jurisdicción")
    ag = (
        (
            await db.execute(
                select(MunicipalAgreement)
                .where(
                    MunicipalAgreement.district_code == district_code,
                    MunicipalAgreement.status == "active",
                )
                .order_by(MunicipalAgreement.id.desc())
                .limit(1)
            )
        )
        .scalars()
        .first()
    )
    if not ag:
        raise HTTPException(403, "sin convenio activo en el distrito")
    q = (
        select(Incident, Site.name.label("site_name"))
        .join(Site, Incident.site_id == Site.id)
        .where(
            Site.district_code == district_code,
            # N6 doble opt-in: flag + timestamp de consentimiento explícito.
            Site.municipal_opt_in.is_(True),
            Site.municipal_opt_in_at.is_not(None),
        )
        .order_by(Incident.opened_at.desc())
        .limit(limit)
    )
    rows = (await db.execute(q)).all()
    incidents = [r[0] for r in rows]
    site_names = {i.id: name for i, name in rows}
    out: dict = {
        "district_code": district_code,
        "agreement_id": ag.id,
        "incidents": [
            {
                "id": i.id,
                "kind": i.kind,
                "severity": i.severity,
                "status": i.status,
                "site_id": i.site_id,
                "site_name": site_names.get(i.id),
                "federated_group": i.federated_group,
                "opened_at": i.opened_at.isoformat() if i.opened_at else None,
            }
            for i in incidents
        ],
    }
    # Stats federadas solo si el convenio las incluye en su scope.
    if "stats" in (ag.scope or {}).get("feeds", []):
        counts: dict[str, int] = {}
        for i in incidents:
            counts[i.status] = counts.get(i.status, 0) + 1
        out["stats"] = {
            "total": len(incidents),
            "by_status": counts,
            "by_severity": {
                s: sum(1 for i in incidents if i.severity == s)
                for s in ("low", "med", "high", "critical")
            },
        }
    return out


# ----------------------------------------------------------------------
# Audit log (solo lectura admin, N7)
# ----------------------------------------------------------------------
@router.get("/audit-log/")
async def audit_log(
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[dict]:
    """Bitácora de acciones sensibles — admin-key o JWT de plataforma
    (el admin-key queda cubierto porque _resolve_scope le da scope
    sin restricción; un JWT de autoridad no la toca)."""
    _platform_only(scope)
    q = select(AuditLog).order_by(AuditLog.ts.desc()).limit(limit)
    rows = (await db.execute(q)).scalars().all()
    return [
        {
            "id": a.id,
            "actor": a.actor_user_id,
            "action": a.action,
            "resource": a.resource,
            "resource_id": a.resource_id,
            "ts": a.ts.isoformat() if a.ts else None,
        }
        for a in rows
    ]


# ----------------------------------------------------------------------
# Agents (edge health para dashboard, R30)
# ----------------------------------------------------------------------
@router.get("/agents/")
async def list_agents(
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[dict]:
    from app.domains.vigilancia.models import Agent

    # require_staff aceptaba cualquier JWT del producto (incl. ciudadano)
    # → fuga del inventario de edges. staff_scope + filtro por distrito:
    # plataforma ve todo, autoridad solo su jurisdicción, resto [].
    q = select(Agent).order_by(Agent.last_seen_at.desc().nullslast())
    if scope.districts is not None:
        q = q.join(Site, Agent.site_id == Site.id).where(
            Site.district_code.in_(scope.districts)
        )
    rows = (await db.execute(q)).scalars().all()
    return [
        {
            "id": a.id,
            "site_id": a.site_id,
            "kind": a.kind,
            "model": a.model,
            "firmware_ver": a.firmware_ver,
            "status": a.status,
            "caps": a.caps,
            "last_seen_at": a.last_seen_at.isoformat() if a.last_seen_at else None,
        }
        for a in rows
    ]


# ----------------------------------------------------------------------
# Cameras para staff (mapa del operador — el endpoint ciudadano filtra
# por owner_user_id, así un operador vería siempre una lista vacía)
# ----------------------------------------------------------------------
@router.get("/cameras/")
async def list_cameras_staff(
    status: str | None = Query(None),
    district_code: str | None = Query(None, pattern=r"^\d{6}$"),
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[dict]:
    from app.domains.vigilancia.models import Camera

    # Filtrar por un distrito fuera de la jurisdicción declarada es un
    # intento de acceso fuera de scope — 403 explícito, no lista vacía
    # silenciosa (que se confunde con "no hay cámaras").
    if (
        district_code
        and scope.districts is not None
        and district_code not in scope.districts
    ):
        raise HTTPException(403, "distrito fuera de tu jurisdicción")
    q = select(Camera, Site.district_code).join(Site, Camera.site_id == Site.id)
    if status:
        q = q.where(Camera.status.in_(status.split(",")))
    else:
        # 'removed' = retirada por el propietario con evidencia
        # conservada — fuera del inventario salvo filtro explícito.
        q = q.where(Camera.status != "removed")
    if district_code:
        q = q.where(Site.district_code == district_code)
    if scope.districts is not None:
        q = q.where(
            Site.municipal_opt_in.is_(True),
            Site.district_code.in_(scope.districts),
        )
    rows = (await db.execute(q)).all()
    from geoalchemy2.shape import to_shape

    from app.domains.geo.service import attach_district_names

    return await attach_district_names(
        db,
        [
            {
                "id": c.id,
                "site_id": c.site_id,
                "name": c.name,
                "brand": c.brand,
                "model": c.model,
                "status": c.status,
                "has_audio": c.has_audio,
                "last_ping": (c.caps or {}).get("last_ping"),
                "location": {
                    "type": "Point",
                    "coordinates": [to_shape(c.geom).x, to_shape(c.geom).y],
                }
                if c.geom is not None
                else None,
                "district_code": dc,
            }
            for c, dc in rows
        ],
    )


# ----------------------------------------------------------------------
# Tracking por atributos (R22, sin biometría) — T20
# ----------------------------------------------------------------------
class TrackStartIn(BaseModel):
    subject_attrs: dict  # {class: person|vehicle, color, direction, last_seen_cam}


@router.post("/incidents/{incident_id}/track/")
async def start_tracking(
    incident_id: int,
    body: TrackStartIn,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    """Inicia sesión de tracking por atributos (clase/color/dirección).

    Sin re-identificación facial — solo metadatos de apariencia."""
    actor = scope.actor
    incident = await incident_in_scope(db, incident_id, scope)
    if incident.status not in ("open", "tracking"):
        raise HTTPException(409, f"incidente en estado {incident.status}")
    from app.domains.vigilancia.models import TrackingSession

    incident.status = "tracking"
    session = TrackingSession(
        incident_id=incident.id,
        subject_attrs=body.subject_attrs,
    )
    db.add(session)
    db.add(
        AuditLog(
            actor_user_id=actor,
            action="config_change",
            resource="tracking_session",
            detail={"incident_id": incident_id, "attrs": body.subject_attrs},
        )
    )
    await db.flush()
    from app.domains.vigilancia import tracking as _tracking

    await _tracking.seed_session(db, session, incident)
    await db.commit()
    return {"session_id": session.id, "incident_id": incident_id, "status": "active"}


@router.post("/tracking/{session_id}/lost/")
async def tracking_lost(
    session_id: int,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    """Marca una sesión como 'lost' (sujeto perdido de vista)."""
    from app.domains.vigilancia.models import TrackingSession

    s = await db.get(TrackingSession, session_id)
    if not s or s.status != "active":
        raise HTTPException(404, "sesión no encontrada")
    await incident_in_scope(db, s.incident_id, scope)
    s.status = "lost"
    s.ended_at = datetime.now(UTC)
    # Sin sujeto a la vista el incidente deja de ser "tracking" — vuelve
    # a la cola abierta (el auto-cierre eventual lo expira si nadie
    # actúa). T80: solo cuando NO quedan otras sesiones activas del
    # mismo incidente — con N sujetos, perder uno no cierra el cerco.
    incident = await db.get(Incident, s.incident_id)
    if incident and incident.status == "tracking":
        others = await db.scalar(
            select(func.count(TrackingSession.id)).where(
                TrackingSession.incident_id == s.incident_id,
                TrackingSession.status == "active",
            )
        )
        if not others:
            incident.status = "open"
    await db.commit()
    from app.domains.vigilancia import tracking as _tracking

    await _tracking.drop_session(s.id)
    return {"session_id": s.id, "status": s.status}


@router.post("/tracking/{session_id}/resolve/")
async def tracking_resolve(
    session_id: int,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    """Cierre por captura: el sujeto fue detenido/identificado — la
    sesión termina en 'resolved' y el incidente se cierra con ella."""
    from app.domains.vigilancia.models import Incident, TrackingSession

    s = await db.get(TrackingSession, session_id)
    if not s or s.status != "active":
        raise HTTPException(404, "sesión no encontrada")
    await incident_in_scope(db, s.incident_id, scope)
    s.status = "resolved"
    s.ended_at = datetime.now(UTC)
    # T80: capturar UN sujeto no cierra el incidente si otras sesiones
    # siguen activas — el caso queda "tracking" hasta que todas
    # terminen (o el operador lo resuelva manualmente).
    incident = await db.get(Incident, s.incident_id)
    if incident and incident.status in ("open", "tracking"):
        others = await db.scalar(
            select(func.count(TrackingSession.id)).where(
                TrackingSession.incident_id == s.incident_id,
                TrackingSession.status == "active",
            )
        )
        if not others:
            incident.status = "resolved"
            incident.resolved_at = datetime.now(UTC)
    db.add(
        AuditLog(
            actor_user_id=scope.actor,
            action="config_change",
            resource="tracking_session",
            detail={"incident_id": s.incident_id, "result": "resolved"},
        )
    )
    await db.commit()
    from app.domains.vigilancia import tracking as _tracking

    await _tracking.drop_session(s.id)
    return {"session_id": s.id, "status": s.status}


# ----------------------------------------------------------------------
# Live-view relay autorizado + audit (R12, N7) — T23
# ----------------------------------------------------------------------
@router.post("/cameras/{camera_id}/live-view/")
async def request_live_view(
    camera_id: int,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(police_scope),
) -> dict:
    """Solicita live-view de una cámara (relay WebRTC vía edge).

    v1: solo registra el intento en audit_log y responde con el estado
    del agente — el relay WebRTC real llega con T23 completo."""
    from app.domains.vigilancia.models import Agent

    actor = scope.actor
    cam = await camera_in_scope(db, camera_id, scope)
    agent = await db.get(Agent, cam.agent_id) if cam.agent_id else None
    db.add(
        AuditLog(
            actor_user_id=actor,
            action="live_view",
            resource="camera",
            resource_id=str(camera_id),
            detail={"agent_id": cam.agent_id, "granted": agent is not None},
        )
    )
    await db.commit()
    if not agent:
        return {"granted": False, "reason": "cámara sin agente asignado"}
    if agent.status != "online":
        return {"granted": False, "reason": f"agent offline ({agent.status})"}
    return {
        "granted": True,
        "camera_id": camera_id,
        "agent_id": agent.id,
        # T23 WebRTC: requiere servicio de relay + tokens efímeros
        # (spec aparte — no hay infra en este repo). La respuesta es
        # honesta hasta entonces: relay null, flag en false.
        "relay": None,
        "relay_available": False,
        "expires_in": 60,
    }


@router.get("/cameras/{camera_id}/snapshot/")
async def camera_snapshot(
    camera_id: int,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(police_scope),
):
    """Live-preview por el último snapshot de evidencia (T23 parcial).

    Mientras llega el relay WebRTC real, el operador puede ver el último
    frame que el edge subió — cada acceso queda auditado (N7)."""
    from fastapi.responses import Response

    from app.core.storage import get_storage

    actor = scope.actor
    await camera_in_scope(db, camera_id, scope)
    ev = (
        await db.execute(
            select(Event)
            .where(Event.camera_id == camera_id, Event.snapshot_key.is_not(None))
            .order_by(Event.ts.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    db.add(
        AuditLog(
            actor_user_id=actor,
            action="live_view_snapshot",
            resource="camera",
            resource_id=str(camera_id),
            detail={"snapshot_key": ev.snapshot_key if ev else None},
        )
    )
    await db.commit()
    if not ev:
        raise HTTPException(404, "sin snapshot — la cámara aún no reporta")
    # storage.get() lee el backend activo con fallback al otro — antes
    # local_path() hacía el endpoint 404 permanente cuando el storage
    # era S3, aunque el objeto existiera.
    data = await get_storage().get(ev.snapshot_key)
    if data is None:
        raise HTTPException(404, "snapshot no disponible")
    return Response(content=data, media_type="image/jpeg")


# ----------------------------------------------------------------------
# Entrega controlada de evidencia (T35/T38) + PDF de denuncia (T36)
# ----------------------------------------------------------------------
_MEDIA_TYPES = {"snapshot": "image/jpeg", "clip": "video/mp4"}


class EvidenceUrlIn(BaseModel):
    kind: str = Field(pattern="^(snapshot|clip)$")
    ttl_s: int | None = Field(None, ge=30, le=86400)


def _media_url(token: str) -> str:
    """Alias local — el shape vive en media.py (media.MEDIA_PATH)."""
    from app.domains.vigilancia.media import media_url

    return media_url(token)


async def _incident_events(
    db: AsyncSession, incident_id: int
) -> tuple[Incident, list[Event]]:
    from app.domains.vigilancia.models import IncidentEvent

    inc = await db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "incidente no encontrado")
    evs = (
        (
            await db.execute(
                select(Event)
                .join(IncidentEvent, IncidentEvent.event_id == Event.id)
                .where(IncidentEvent.incident_id == incident_id)
                .order_by(Event.ts)
            )
        )
        .scalars()
        .all()
    )
    return inc, list(evs)


@router.post("/events/{event_id}/evidence-url/")
async def issue_evidence_url(
    event_id: int,
    body: EvidenceUrlIn,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(police_scope),
) -> dict:
    """Genera un enlace firmado a un snapshot/clip — solo autoridad.

    El evento debe pertenecer a un incidente (la entrega siempre se
    cuelga del caso, no del evento suelto)."""
    from app.domains.vigilancia.media import new_delivery
    from app.domains.vigilancia.models import IncidentEvent

    actor = scope.actor
    ev = await db.get(Event, event_id)
    if not ev:
        raise HTTPException(404, "evento no encontrado")
    key = ev.snapshot_key if body.kind == "snapshot" else ev.clip_key
    if not key:
        raise HTTPException(404, f"el evento no tiene {body.kind}")
    inc_id = (
        await db.execute(
            select(IncidentEvent.incident_id).where(IncidentEvent.event_id == event_id)
        )
    ).scalar_one_or_none()
    if not inc_id:
        raise HTTPException(409, "el evento no está en ningún incidente")
    await incident_in_scope(db, inc_id, scope)

    delivery, token = await new_delivery(
        incident_id=inc_id,
        event_id=event_id,
        kind=body.kind,
        storage_key=key,
        media_type=_MEDIA_TYPES[body.kind],
        issued_by=actor,
        ttl_s=body.ttl_s,
    )
    db.add(delivery)
    db.add(
        AuditLog(
            actor_user_id=actor,
            action="export",
            resource="evidence_delivery",
            detail={"event_id": event_id, "kind": body.kind},
        )
    )
    await db.commit()
    return {
        "delivery_id": delivery.id,
        "url": _media_url(token),
        "expires_at": delivery.expires_at.isoformat(),
    }


@router.post("/incidents/{incident_id}/complaint/")
async def complaint_pdf(
    incident_id: int,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(police_scope),
) -> dict:
    """Genera el PDF de denuncia (T36) y lo entrega por enlace firmado."""
    from app.config import settings
    from app.core.storage import get_storage
    from app.domains.vigilancia import evidence
    from app.domains.vigilancia.complaint import build_complaint_pdf
    from app.domains.vigilancia.media import new_delivery
    from app.domains.vigilancia.models import Camera

    actor = scope.actor
    await incident_in_scope(db, incident_id, scope)
    inc, events = await _incident_events(db, incident_id)
    site = await db.get(Site, inc.site_id)
    # Batch: un query para todas las cámaras del incidente — antes un
    # db.get por evento (N+1 sobre un PDF que ya hace 3 queries por
    # evento en verify_event).
    cam_ids = {ev.camera_id for ev in events}
    cameras = (
        {
            c.id: c
            for c in (
                await db.execute(select(Camera).where(Camera.id.in_(cam_ids)))
            ).scalars()
        }
        if cam_ids
        else {}
    )
    rows = []
    for ev in events:
        cam = cameras.get(ev.camera_id)
        rows.append(
            {
                "event": ev,
                "camera_name": cam.name if cam else f"#{ev.camera_id}",
                "verify": await evidence.verify_event(db, ev),
            }
        )
    pdf, folio = build_complaint_pdf(
        inc,
        site.name if site else f"#{inc.site_id}",
        rows,
        watermark=settings.evidence_pdf_watermark,
        generated_by=actor,
    )
    key = await get_storage().put("complaints", pdf, "pdf")
    delivery, token = await new_delivery(
        incident_id=incident_id,
        event_id=None,
        kind="complaint_pdf",
        storage_key=key,
        media_type="application/pdf",
        issued_by=actor,
        folio=folio,
    )
    db.add(delivery)
    db.add(
        AuditLog(
            actor_user_id=actor,
            action="export",
            resource="complaint_pdf",
            resource_id=str(incident_id),
            detail={"folio": folio},
        )
    )
    await db.commit()
    return {
        "delivery_id": delivery.id,
        "folio": folio,
        "url": _media_url(token),
        "expires_at": delivery.expires_at.isoformat(),
    }


@router.post("/incidents/{incident_id}/evidence-package/")
async def evidence_package(
    incident_id: int,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(police_scope),
) -> dict:
    """Paquete completo: enlaces a todos los snapshots/clips del
    incidente (T38). El PDF de denuncia se emite aparte vía
    /complaint/ para no regenerarlo en cada paquete."""
    from app.domains.vigilancia.media import new_delivery

    actor = scope.actor
    inc = await incident_in_scope(db, incident_id, scope)
    inc, events = await _incident_events(db, incident_id)
    items = []
    for ev in events:
        for kind in ("snapshot", "clip"):
            key = ev.snapshot_key if kind == "snapshot" else ev.clip_key
            if not key:
                continue
            delivery, token = await new_delivery(
                incident_id=inc.id,
                event_id=ev.id,
                kind=kind,
                storage_key=key,
                media_type=_MEDIA_TYPES[kind],
                issued_by=actor,
            )
            db.add(delivery)
            await db.flush()
            items.append(
                {
                    "delivery_id": delivery.id,
                    "event_id": ev.id,
                    "kind": kind,
                    "url": _media_url(token),
                    "expires_at": delivery.expires_at.isoformat(),
                }
            )
    db.add(
        AuditLog(
            actor_user_id=actor,
            action="export",
            resource="evidence_package",
            resource_id=str(incident_id),
            detail={"items": len(items)},
        )
    )
    await db.commit()
    return {"incident_id": incident_id, "items": items}


@router.get("/evidence-deliveries/")
async def list_deliveries(
    incident_id: int | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[dict]:
    """Traza de entregas — quién emitió, descargas, revocación."""
    from app.domains.vigilancia.models import EvidenceDelivery

    q = select(EvidenceDelivery).order_by(EvidenceDelivery.id.desc()).limit(limit)
    if incident_id:
        q = q.where(EvidenceDelivery.incident_id == incident_id)
    if scope.districts is not None:
        q = q.join(Incident, EvidenceDelivery.incident_id == Incident.id).where(
            *incident_where(scope)
        )
    rows = (await db.execute(q)).scalars().all()
    return [
        {
            "id": d.id,
            "incident_id": d.incident_id,
            "event_id": d.event_id,
            "kind": d.kind,
            "folio": d.folio,
            "issued_by": d.issued_by,
            "expires_at": d.expires_at.isoformat(),
            "downloads": d.downloads,
            "first_download_at": d.first_download_at.isoformat()
            if d.first_download_at
            else None,
            "revoked": d.revoked_at is not None,
        }
        for d in rows
    ]


@router.post("/evidence-deliveries/{delivery_id}/revoke/")
async def revoke_delivery(
    delivery_id: int,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(police_scope),
) -> dict:
    """Revoca un enlace antes de su TTL."""
    from app.domains.vigilancia.models import EvidenceDelivery

    actor = scope.actor
    d = await db.get(EvidenceDelivery, delivery_id)
    if not d or d.revoked_at is not None:
        raise HTTPException(404, "entrega no encontrada o ya revocada")
    await incident_in_scope(db, d.incident_id, scope)
    d.revoked_at = datetime.now(UTC)
    db.add(
        AuditLog(
            actor_user_id=actor,
            action="export",
            resource="evidence_delivery",
            resource_id=str(delivery_id),
            detail={"revoked": True},
        )
    )
    await db.commit()
    return {"id": d.id, "revoked": True}


@router.get("/fleet/")
async def fleet_health(
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[dict]:
    """Salud de la flota de edges (T42/R40): offline, cámara muda,
    disco lleno, load alto — con sugerencia de remediación por issue."""
    from app.domains.vigilancia.watchdog import assess_fleet

    return await assess_fleet(db, districts=scope.districts)


@router.get("/usage/")
async def fleet_usage(
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[dict]:
    """Uso medido por câmera (T48/N2): bytes/eventos hoje e acumulado,
    contados no ingest de eventos, snapshots, clips e live-frames."""
    from app.domains.vigilancia.models import Camera
    from app.domains.vigilancia.usage import usage_out

    q = (
        select(Camera)
        .where(Camera.status != "inactive")
        .order_by(Camera.site_id, Camera.id)
    )
    if scope.districts is not None:
        q = q.join(Site, Camera.site_id == Site.id).where(
            Site.district_code.in_(scope.districts)
        )
    cameras = (await db.execute(q)).scalars().all()
    return [usage_out(c) for c in cameras]


@router.get("/pipeline-metrics/")
async def pipeline_metrics(
    hours: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    # Métricas agregadas de plataforma (media queue, FP rate) — no
    # descomponibles por distrito; mismo criterio que agreements.
    _platform_only(scope)
    """T66: latencia del pipeline de media + calidad de verificación.

    - ``jobs``: por kind, duración queued→finished (avg/p95) y conteo
      por estado en la ventana.
    - ``mediaq_dropped``: jobs descartados por backpressure (Redis).
    - ``fp_rate``: rejected/(confirmed+rejected) del verify-queue en
      la ventana — proxy de falsos positivos del detector.
    """
    since = datetime.now(UTC) - timedelta(hours=hours)

    # Latencia por kind: extracciones en Python sobre las filas de la
    # ventana — el volumen es bajo (cientos/día) y evita funciones
    # percentile no-portables.
    rows = (
        (await db.execute(select(MediaJob).where(MediaJob.queued_at >= since)))
        .scalars()
        .all()
    )
    by_kind: dict[str, dict] = {}
    for j in rows:
        k = by_kind.setdefault(
            j.kind,
            {"total": 0, "statuses": {}, "durations_s": []},
        )
        k["total"] += 1
        k["statuses"][j.status] = k["statuses"].get(j.status, 0) + 1
        if j.finished_at and j.queued_at:
            k["durations_s"].append((j.finished_at - j.queued_at).total_seconds())
    jobs = {}
    for kind, k in by_kind.items():
        statuses = k.pop("statuses")
        durs = sorted(k.pop("durations_s"))
        jobs[kind] = {
            **statuses,
            "total": k["total"],
            "avg_s": round(sum(durs) / len(durs), 2) if durs else None,
            "p95_s": (
                round(durs[min(len(durs) - 1, int(len(durs) * 0.95))], 2)
                if durs
                else None
            ),
        }

    dropped = 0
    try:
        from app.core.cache import get_redis

        dropped = int(await get_redis().get("amasuia:mediaq:dropped") or 0)
    except Exception as e:
        log.debug("pipeline_metrics: %s", e)

    vq = (
        await db.execute(
            select(VerifyQueue.status, func.count())
            .where(VerifyQueue.decided_at >= since)
            .group_by(VerifyQueue.status)
        )
    ).all()
    decided = dict(vq)
    conf, rej = decided.get("confirmed", 0), decided.get("rejected", 0)
    total_decided = conf + rej

    return {
        "window_hours": hours,
        "jobs": jobs,
        "mediaq_dropped": dropped,
        "verify_decisions": decided,
        "fp_rate": round(rej / total_decided, 4) if total_decided else None,
    }


@router.get("/cameras/{camera_id}/live/")
async def camera_live_frame(
    camera_id: int,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(police_scope),
):
    """Frame vivo de la cámara (live-view-lite, T23 parcial).

    El edge sube un frame cada `live_frame_interval_s`; se sirve
    police-only con audit-on-read (N7). Si la captura vence se
    devuelve 404 hasta que el edge publique de nuevo."""
    from fastapi.responses import Response

    from app.core.storage import get_storage

    actor = scope.actor
    from app.domains.vigilancia.live_stream import require_clear_live_allowed

    cam = await camera_in_scope(db, camera_id, scope)
    require_clear_live_allowed(await db.get(Site, cam.site_id))
    from app.domains.vigilancia.helpers import live_capture_age

    age_s = live_capture_age((cam.caps or {}).get("live_frame_at"))
    db.add(
        AuditLog(
            actor_user_id=actor,
            action="live_view_frame",
            resource="camera",
            resource_id=str(camera_id),
            detail={"live_frame_age_s": age_s},
        )
    )
    await db.commit()
    if age_s is None:
        raise HTTPException(404, "sin captura reciente del edge")
    data = await get_storage().get(f"live/cam{cam.id}.jpg")
    if data is None:
        raise HTTPException(404, "sin live-frame — el edge no ha publicado")
    return Response(
        content=data,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "no-store",
            "X-Frame-Age-S": str(age_s),
        },
    )


@router.get("/cameras/{camera_id}/live-stream/")
async def camera_live_stream(
    camera_id: int,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(police_scope),
):
    """T23: stream MJPEG continuo police-only (edge→Redis). Mismo
    scope + audit que el live-frame estático."""
    from app.domains.vigilancia.live_stream import (
        require_clear_live_allowed,
        stream_response,
    )

    cam = await camera_in_scope(db, camera_id, scope)
    require_clear_live_allowed(await db.get(Site, cam.site_id))
    db.add(
        AuditLog(
            actor_user_id=scope.actor,
            action="live_view_stream",
            resource="camera",
            resource_id=str(camera_id),
            detail={},
        )
    )
    await db.commit()
    return stream_response(cam.id)


@router.post("/cameras/{camera_id}/live-link/")
async def live_frame_link(
    camera_id: int,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(police_scope),
) -> dict:
    """URL firmada de corta duración al live-frame actual (media-gateway).

    Permite compartir "qué ve la cámara ahora" con una autoridad sin
    exponer credenciales ni streams — descarga auditada y expira."""
    from app.domains.vigilancia.media import new_delivery

    actor = scope.actor
    from app.domains.vigilancia.live_stream import require_clear_live_allowed

    cam = await camera_in_scope(db, camera_id, scope)
    require_clear_live_allowed(await db.get(Site, cam.site_id))
    delivery, token = await new_delivery(
        incident_id=None,
        event_id=None,
        kind="live",
        storage_key=f"live/cam{cam.id}.jpg",
        media_type="image/jpeg",
        issued_by=actor,
        ttl_s=300,  # live view: TTL corto por defecto
    )
    db.add(delivery)
    await db.commit()
    return {
        "url": _media_url(token),
        "expires_at": delivery.expires_at.isoformat(),
        "camera_id": cam.id,
    }


# ----------------------------------------------------------------------
# Gestión de usuarios y verificaciones (T99/R42-R43) — solo plataforma.
# Roles/JWT los sigue emitiendo identity-service; aquí vive el estado
# de dominio (verificación, suspensión, distritos, actividad).
# ----------------------------------------------------------------------
class VerificationReviewIn(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    note: str | None = Field(None, max_length=500)


class UserStatusIn(BaseModel):
    status: str = Field(pattern="^(active|suspended)$")


def _verification_out(v: UserVerification) -> dict:
    return {
        "id": v.id,
        "user_sub": v.user_sub,
        "kind": v.kind,
        "status": v.status,
        "payload": v.payload,
        "requested_at": v.requested_at.isoformat() if v.requested_at else None,
        "reviewed_at": v.reviewed_at.isoformat() if v.reviewed_at else None,
        "reviewed_by": v.reviewed_by,
        "review_note": v.review_note,
        "expires_at": v.expires_at.isoformat() if v.expires_at else None,
    }


@router.get("/verifications/")
async def list_verifications(
    status: str = Query("pending", pattern="^(pending|approved|rejected|expired|all)$"),
    kind: str | None = Query(None, pattern="^(phone|document)$"),
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[dict]:
    """Cola de verificaciones de usuarios — solo plataforma."""
    _platform_only(scope)
    q = select(UserVerification).order_by(UserVerification.created_at.desc()).limit(200)
    if status != "all":
        q = q.where(UserVerification.status == status)
    if kind:
        q = q.where(UserVerification.kind == kind)
    rows = (await db.execute(q)).scalars().all()
    if not rows:
        return []
    subs = [v.user_sub for v in rows]
    profiles = {
        p.sub: p
        for p in (
            await db.execute(select(UserProfile).where(UserProfile.sub.in_(subs)))
        ).scalars()
    }
    from app.domains.vigilancia.identity_directory import fetch_user_orgs

    orgs = await fetch_user_orgs()
    out = []
    for v in rows:
        item = _verification_out(v)
        p = profiles.get(v.user_sub)
        item["user"] = {
            "email": p.email if p else None,
            "display_name": p.display_name if p else None,
            "phone": p.phone if p else None,
            "organizations": orgs.get(v.user_sub, []),
        }
        out.append(item)
    return out


@router.post("/verifications/{verification_id}/review/")
async def review_verification(
    verification_id: int,
    body: VerificationReviewIn,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    """Aprueba o rechaza una verificación documental. Reject exige
    nota (queda en audit_log y visible para el usuario)."""
    _platform_only(scope)
    if body.decision == "reject" and not (body.note or "").strip():
        raise HTTPException(400, "el rechazo requiere nota")
    v = await db.get(UserVerification, verification_id)
    if v is None:
        raise HTTPException(404, "verificación no encontrada")
    if v.status != "pending":
        raise HTTPException(409, "la verificación ya fue revisada")

    v.status = "approved" if body.decision == "approve" else "rejected"
    v.reviewed_at = datetime.now(UTC)
    v.reviewed_by = scope.actor
    v.review_note = body.note
    if v.status == "approved" and v.kind == "document":
        v.expires_at = datetime.now(UTC) + timedelta(days=365)
    db.add(
        AuditLog(
            actor_user_id=scope.actor[:64],
            action=f"verification_{v.status}",
            resource="user_verification",
            resource_id=str(v.id),
            ip="",
            detail={
                "user_sub": v.user_sub,
                "kind": v.kind,
                "note": body.note,
            },
        )
    )
    await db.commit()
    return _verification_out(v)


@router.get("/users/")
async def list_users(
    q: str | None = Query(None, max_length=120),
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[dict]:
    """Directorio de usuarios del dominio: perfil, nivel de
    verificación, estado, sitios/cámaras y distritos asignados.
    Los roles RBAC viven en identity-service — la consola los muestra
    solo si el JWT del actor los declara; aquí no se duplican."""
    _platform_only(scope)
    query = select(UserProfile).order_by(UserProfile.id.desc()).limit(500)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(
            or_(
                UserProfile.sub.ilike(like),
                UserProfile.email.ilike(like),
                UserProfile.phone.ilike(like),
                UserProfile.display_name.ilike(like),
            )
        )
    profiles = (await db.execute(query)).scalars().all()
    if not profiles:
        return []

    subs = [p.sub for p in profiles]
    site_counts = dict(
        (
            await db.execute(
                select(Site.owner_user_id, func.count(Site.id))
                .where(Site.owner_user_id.in_(subs))
                .group_by(Site.owner_user_id)
            )
        ).all()
    )
    cam_counts = dict(
        (
            await db.execute(
                select(Site.owner_user_id, func.count(Camera.id))
                .join(Camera, Camera.site_id == Site.id)
                .where(Site.owner_user_id.in_(subs))
                .group_by(Site.owner_user_id)
            )
        ).all()
    )
    districts = {}
    for sub, code in (
        await db.execute(
            select(StaffDistrict.user_sub, StaffDistrict.district_code).where(
                StaffDistrict.user_sub.in_(subs)
            )
        )
    ).all():
        districts.setdefault(sub, []).append(code)
    vers = {}
    for v in (
        (
            await db.execute(
                select(UserVerification).where(UserVerification.user_sub.in_(subs))
            )
        )
        .scalars()
        .all()
    ):
        vers.setdefault(v.user_sub, []).append(v)

    from app.domains.vigilancia.identity_directory import fetch_user_orgs
    from app.domains.vigilancia.verifications_api import verification_level

    orgs = await fetch_user_orgs()
    out = []
    for p in profiles:
        pvers = vers.get(p.sub, [])
        out.append(
            {
                "sub": p.sub,
                "email": p.email,
                "display_name": p.display_name,
                "phone": p.phone,
                "phone_verified": p.phone_verified_at is not None,
                "status": p.status,
                "verification_level": verification_level(p, pvers),
                "sites": site_counts.get(p.sub, 0),
                "cameras": cam_counts.get(p.sub, 0),
                "districts": sorted(districts.get(p.sub, [])),
                "pending_verification": any(v.status == "pending" for v in pvers),
                "organizations": orgs.get(p.sub, []),
            }
        )
    return out


@router.patch("/users/{user_sub}/status/")
async def set_user_status(
    user_sub: str,
    body: UserStatusIn,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    """Suspende/reactiva una cuenta a nivel dominio. La revocación de
    sesiones JWT sigue siendo de identity-service — esto corta el
    acceso a endpoints sensibles de amasuia (fail-closed)."""
    _platform_only(scope)
    profile = await db.scalar(select(UserProfile).where(UserProfile.sub == user_sub))
    if profile is None:
        raise HTTPException(404, "usuario no encontrado")
    if profile.sub == scope.actor:
        raise HTTPException(400, "no puedes suspender tu propia cuenta")
    profile.status = body.status
    db.add(
        AuditLog(
            actor_user_id=scope.actor[:64],
            action=f"user_{body.status}",
            resource="user_profile",
            resource_id=user_sub[:64],
            ip="",
            detail={"target_sub": user_sub},
        )
    )
    await db.commit()
    return {"sub": user_sub, "status": profile.status}


@router.get("/users/{user_sub}/report-standing/")
async def user_report_standing(
    user_sub: str,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    _platform_only(scope)
    exists = await db.scalar(select(UserProfile.id).where(UserProfile.sub == user_sub))
    if exists is None:
        raise HTTPException(404, "usuario no encontrado")
    return await get_report_standing(db, user_sub, include_details=True)


@router.get("/agents/{agent_id}/wan-usage/")
async def agent_wan_usage(
    agent_id: int,
    hours: int = Query(default=24, ge=1, le=24 * 365),
    bucket_minutes: int = Query(default=15, ge=1, le=24 * 60),
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    """Serie WAN atribuible al box: contadores acumulados por operación
    convertidos a deltas por ventana (track 2 de medición WAN). Los
    resets por reinicio del edge nunca producen bytes negativos."""
    _platform_only(scope)
    from app.domains.vigilancia.models import AgentNetSample

    since = datetime.now(UTC) - timedelta(hours=hours)
    rows = (
        await db.execute(
            select(AgentNetSample.ts, AgentNetSample.counters)
            .where(AgentNetSample.agent_id == agent_id, AgentNetSample.ts >= since)
            .order_by(AgentNetSample.ts)
        )
    ).all()
    series = compute_wan_series(
        [(ts, counters) for ts, counters in rows],
        bucket_seconds=bucket_minutes * 60,
    )
    return {
        "agent_id": agent_id,
        "hours": hours,
        "bucket_minutes": bucket_minutes,
        **series,
    }


class ReportReviewIn(BaseModel):
    verdict: Literal["pending", "corroborated", "confirmed_abuse"]
    reason: str = Field(min_length=1, max_length=500, pattern=r"\S")
    previous_review_id: int | None = Field(default=None, gt=0)
    appeal_id: int | None = Field(default=None, gt=0)


async def _report_review(
    db: AsyncSession, incident_id: int, *, lock: bool = False
) -> AuditLog | None:
    report = select(Incident.id).where(
        Incident.id == incident_id, Incident.kind == "citizen_report"
    )
    if await db.scalar(report.with_for_update() if lock else report) is None:
        raise HTTPException(404, "reporte no encontrado")
    return await latest_report_review(db, incident_id)


def _report_review_out(review: AuditLog | None) -> dict:
    if review is None:
        return {"verdict": "pending", "review_id": None}
    return {"review_id": review.id, **review.detail}


@router.get("/incidents/{incident_id}/report-review/")
async def get_report_review(
    incident_id: int,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    _platform_only(scope)
    return _report_review_out(await _report_review(db, incident_id))


@router.post("/incidents/{incident_id}/report-review/")
async def record_report_review(
    incident_id: int,
    body: ReportReviewIn,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    """Registra una evaluación humana con motivo y control de versión."""
    _platform_only(scope)
    current = await _report_review(db, incident_id, lock=True)
    review_detail = {
        **body.model_dump(exclude={"appeal_id"}),
        "reason": body.reason.strip(),
    }
    if body.appeal_id is not None:
        review_detail["appeal_id"] = body.appeal_id
    if current and current.detail == review_detail:
        return _report_review_out(current)
    if body.previous_review_id != (current.id if current else None):
        raise HTTPException(409, "la revisión cambió, vuelve a consultar el reporte")
    if body.appeal_id is not None:
        appeal = await db.scalar(
            incident_audit(incident_id, "report_appeal").where(
                AuditLog.id == body.appeal_id
            )
        )
        if (
            current is None
            or appeal is None
            or appeal.detail["review_id"] != current.id
        ):
            raise HTTPException(409, "la apelación no corresponde al veredicto vigente")
    incident = await db.get(Incident, incident_id)
    reporter_sub = incident.reporter_sub if incident else None
    if reporter_sub:
        await db.scalar(
            select(UserProfile.id)
            .where(UserProfile.sub == reporter_sub)
            .with_for_update()
        )
    before_points = await report_score(db, reporter_sub) if reporter_sub else 0
    entry = AuditLog(
        actor_user_id=scope.actor[:64],
        action="report_review",
        resource="incident",
        resource_id=str(incident_id),
        detail=review_detail,
    )
    db.add(entry)
    await db.flush()
    await apply_report_suspension(db, reporter_sub, before_points)
    result = _report_review_out(entry)
    await db.commit()
    return result


@router.get("/incidents/{incident_id}/report-appeals/")
async def get_report_appeals(
    incident_id: int,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[ReportAppealOut]:
    _platform_only(scope)
    await _report_review(db, incident_id)
    return await list_report_appeals(db, incident_id)


@router.get("/report-appeals/")
async def report_appeal_queue(
    limit: int = Query(50, ge=1, le=200),
    after_id: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[QueuedReportAppeal]:
    _platform_only(scope)
    return await pending_report_appeals(db, limit, after_id)


@router.post("/verifications/{verification_id}/extract/")
async def extract_verification_document(
    verification_id: int,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
    media=Depends(get_media_client),
) -> dict:
    """OCR del documento de una verificación vía media-gateway
    (analyze_image con prompt de documento de identidad). La
    extracción se guarda en payload.ocr_text para el reviewer —
    nunca se devuelve el binario, solo el texto extraído."""
    _platform_only(scope)
    v = await db.get(UserVerification, verification_id)
    if v is None:
        raise HTTPException(404, "verificación no encontrada")
    if not v.document_key:
        raise HTTPException(400, "la verificación no tiene documento adjunto")

    import base64

    from app.core.storage import get_storage

    blob = await get_storage().get(v.document_key)
    if not blob:
        raise HTTPException(404, "documento no encontrado en storage")
    if not media.configured:
        raise HTTPException(503, "media-gateway no configurado")
    try:
        text = await media.analyze_image(
            base64.b64encode(blob).decode(),
            "Extrae los datos de este documento de identidad peruano "
            "(DNI, licencia de conducir u otro documento oficial): "
            "nombres completos, número de documento, fecha de nacimiento, "
            "fecha de emisión y fecha de vencimiento. Responde solo con "
            "los campos encontrados, uno por línea.",
        )
    except Exception as e:
        log.warning("ocr verification %s: %s", v.id, e)
        raise HTTPException(502, "OCR del documento falló") from e

    payload = dict(v.payload or {})
    payload["ocr_text"] = text[:4000]
    payload["ocr_at"] = datetime.now(UTC).isoformat()
    payload["ocr_by"] = scope.actor
    v.payload = payload
    db.add(
        AuditLog(
            actor_user_id=scope.actor[:64],
            action="verification_ocr",
            resource="user_verification",
            resource_id=str(v.id),
            ip="",
            detail={"user_sub": v.user_sub, "chars": len(text)},
        )
    )
    await db.commit()
    return {"verification_id": v.id, "ocr_text": text[:4000]}
