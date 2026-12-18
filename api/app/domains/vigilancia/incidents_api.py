"""Incidentes: cola staff (scope) y vista ciudadana /my.

Extraído de router.py (split por dominio).
"""

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from geoalchemy2 import Geography, WKTElement
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import (
    StaffScope,
    require_active_user,
    require_user,
    staff_scope,
)
from app.core.cache import get_redis
from app.database import get_db
from app.domains.geo.service import attach_district_names
from app.domains.vigilancia.helpers import (
    _apply_incident_filters,
    _geom_geojson,
    _incident_out,
    _incidents_out,
    _load_first,
)
from app.domains.vigilancia.models import (
    AccessGrant,
    Alert,
    AuditLog,
    Camera,
    Event,
    EvidenceDelivery,
    EvidenceRequest,
    ExternalInbound,
    Incident,
    IncidentEvent,
    MediaJob,
    Site,
    TrackingSession,
    TrackPoint,
)
from app.domains.vigilancia.realtime import publish_incident
from app.domains.vigilancia.schemas import (
    IncidentResolveIn,
)
from app.domains.vigilancia.scoping import (
    incident_in_scope,
    incident_where,
)

log = logging.getLogger(__name__)

router = APIRouter()


@router.get("/incidents/")
async def list_incidents(
    status: str | None = Query(None),
    severity: str | None = Query(None),
    kind: str | None = Query(None),
    district: str | None = Query(None),
    site_id: int | None = Query(None),
    since_hours: int | None = Query(None, ge=1, le=24 * 90),
    q: str | None = Query(None, max_length=80),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[dict]:
    stmt = select(Incident).order_by(Incident.opened_at.desc())
    stmt = (
        _apply_incident_filters(
            stmt,
            status,
            severity,
            kind,
            district,
            site_id,
            since_hours,
            q,
            scope=scope,
        )
        .limit(limit)
        .offset(offset)
    )
    return await _incidents_out(db, (await db.execute(stmt)).scalars().all())


@router.get("/incidents/active/")
async def active_incidents(
    severity: str | None = Query(None),
    kind: str | None = Query(None),
    district: str | None = Query(None),
    site_id: int | None = Query(None),
    since_hours: int | None = Query(None, ge=1, le=24 * 90),
    q: str | None = Query(None, max_length=80),
    sort: str = Query("priority", pattern="^(priority|opened_at)$"),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[dict]:
    # Cola priorizada: "qué atender primero" (score compuesto) — el
    # orden cronológico queda disponible con ?sort=opened_at.
    order = (
        (Incident.priority_score.desc().nulls_last(), Incident.opened_at.desc())
        if sort == "priority"
        else (Incident.opened_at.desc(),)
    )
    stmt = (
        select(Incident)
        .where(Incident.status.in_(["open", "tracking"]))
        .order_by(*order)
    )
    stmt = (
        _apply_incident_filters(
            stmt,
            None,
            severity,
            kind,
            district,
            site_id,
            since_hours,
            q,
            scope=scope,
        )
        .limit(limit)
        .offset(offset)
    )
    return await _incidents_out(db, (await db.execute(stmt)).scalars().all())


@router.get("/incidents/facets/")
async def incident_facets(
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    """Facetas para la navegación del panel policial: conteos por
    distrito, severidad y kind sobre incidentes activos; `statuses`
    cubre el ciclo de vida completo (chips de filtro por estado).

    Con 2k+ cámaras la UI filtra por faceta ANTES de listar — estos
    GROUP BY baratos alimentan selects y chips sin descargar filas."""
    sw = incident_where(scope)
    active = Incident.status.in_(["open", "tracking"])
    by_district = (
        await db.execute(
            select(Incident.district_code, func.count(Incident.id))
            .where(active, Incident.district_code.is_not(None), *sw)
            .group_by(Incident.district_code)
            .order_by(func.count(Incident.id).desc())
        )
    ).all()
    by_severity = (
        await db.execute(
            select(Incident.severity, func.count())
            .where(active, *sw)
            .group_by(Incident.severity)
            .order_by(func.count().desc())
        )
    ).all()
    by_kind = (
        await db.execute(
            select(Incident.kind, func.count())
            .where(active, *sw)
            .group_by(Incident.kind)
            .order_by(func.count().desc())
        )
    ).all()
    by_status = (
        await db.execute(
            select(Incident.status, func.count()).where(*sw).group_by(Incident.status)
        )
    ).all()
    return {
        "districts": await attach_district_names(
            db, [{"district_code": d, "count": n} for d, n in by_district]
        ),
        "severities": [{"severity": s, "count": n} for s, n in by_severity],
        "kinds": [{"kind": k, "count": n} for k, n in by_kind],
        "statuses": [{"status": s, "count": n} for s, n in by_status],
    }


@router.get("/incidents/nearby/")
async def nearby_incidents(
    lat: float = Query(...),
    lon: float = Query(...),
    radius: int = Query(2000, ge=100, le=50000),
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[dict]:
    """Incidentes dentro de un radio (mapa del operador). OJO: debe
    declararse antes de /incidents/{incident_id}/ — cuando estaba
    después, "nearby" se parseaba como int y el endpoint era 100%
    inalcanzable (422 permanente)."""
    from app.config import settings

    if not (
        settings.geo_min_lat <= lat <= settings.geo_max_lat
        and settings.geo_min_lon <= lon <= settings.geo_max_lon
    ):
        raise HTTPException(422, "coordenadas fuera de la geocerca del despliegue")
    point = WKTElement(f"POINT({lon} {lat})", srid=4326)
    q = (
        select(Incident)
        .where(func.ST_DWithin(Incident.geom.cast(Geography), point, radius))
        .where(*incident_where(scope))
        .order_by(Incident.opened_at.desc())
        .limit(200)
    )
    return await _incidents_out(db, (await db.execute(q)).scalars().all())


@router.get("/incidents/my/")
async def my_incidents(
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> list[dict]:
    """Incidentes del ciudadano en todos sus sitios (vista 'Mi Cuenta').

    Antes solo el primer sitio: con hogar + negocio los incidentes del
    segundo eran invisibles para el dueño."""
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
        select(Incident)
        .where(Incident.site_id.in_(site_ids))
        .order_by(Incident.opened_at.desc())
        .limit(limit)
    )
    return await _incidents_out(db, (await db.execute(q)).scalars().all())


class IncidentShareIn(BaseModel):
    ttl_s: int = Field(default=86400, ge=300, le=604800)


@router.post("/incidents/{incident_id}/share/")
async def share_incident(
    incident_id: int,
    body: IncidentShareIn,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Compartir evidencia del propio incidente (T47).

    El propietario genera enlaces firmados (media-gateway) a los
    snapshots/clips de su incidente — p.ej. para enviarlos a la PNP
    o a su seguro por WhatsApp. TTL por defecto 24h, máx 7 días;
    cada descarga queda contada y auditada como toda evidencia.
    """
    from urllib.parse import quote

    from app.domains.vigilancia.media import media_url_abs, new_delivery

    incident = await db.get(Incident, incident_id)
    if not incident:
        raise HTTPException(404, "incidente no encontrado")
    site = await db.get(Site, incident.site_id)
    if not site or site.owner_user_id != str(claims["sub"]):
        raise HTTPException(403, "el incidente no es de tu sitio")

    ev_ids = (
        (
            await db.execute(
                select(IncidentEvent.event_id).where(
                    IncidentEvent.incident_id == incident_id
                )
            )
        )
        .scalars()
        .all()
    )
    events = (
        (await db.execute(select(Event).where(Event.id.in_(ev_ids)))).scalars().all()
        if ev_ids
        else []
    )
    # T67: eventos con derivado redactado (job redact done) comparten
    # además la copia difuminada — el tercero recibe original firmado
    # (auditable) + versión apta para redistribuir sin exponer caras.
    redacted_ids = (
        set(
            (
                await db.execute(
                    select(MediaJob.event_id).where(
                        MediaJob.event_id.in_(ev_ids),
                        MediaJob.kind == "redact",
                        MediaJob.status == "done",
                    )
                )
            )
            .scalars()
            .all()
        )
        if ev_ids
        else set()
    )
    links = []
    expires = None
    for ev in events:
        for kind, key, mtype in (
            ("snapshot", ev.snapshot_key, "image/jpeg"),
            ("clip", ev.clip_key, "video/mp4"),
            *(
                [("redacted", f"redacted/ev{ev.id}.jpg", "image/jpeg")]
                if ev.id in redacted_ids
                else []
            ),
        ):
            if not key:
                continue
            delivery, token = await new_delivery(
                incident_id=incident_id,
                event_id=ev.id,
                kind=kind,
                storage_key=key,
                media_type=mtype,
                issued_by=str(claims["sub"]),
                ttl_s=body.ttl_s,
            )
            db.add(delivery)
            expires = delivery.expires_at
            links.append(
                {
                    "event_id": ev.id,
                    "kind": kind,
                    "url": media_url_abs(token),
                }
            )
    if not links:
        raise HTTPException(404, "el incidente no tiene evidencia descargable")
    actor = str(claims["sub"])
    db.add(
        AuditLog(
            actor_user_id=actor,
            action="share",
            resource="incident",
            resource_id=str(incident_id),
            detail={"links": len(links), "ttl_s": body.ttl_s},
        )
    )
    await db.commit()
    first = links[0]["url"]
    text = quote(
        f"[Amasuia] Evidencia del incidente #{incident_id} en "
        f"{site.name} ({len(links)} archivos, expira en "
        f"{body.ttl_s // 3600}h): {first}"
    )
    return {
        "incident_id": incident_id,
        "links": links,
        "expires_at": expires.isoformat() if expires else None,
        "whatsapp": f"https://wa.me/?text={text}",
    }


@router.get(
    "/incidents/my/{incident_id}/pdf/",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
async def incident_receipt(
    incident_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_active_user),
) -> Response:
    from app.domains.vigilancia.receipt import STATES, local_time, receipt

    incident = await db.scalar(
        select(Incident).join(Site, Site.id == Incident.site_id).where(
            Incident.id == incident_id,
            Incident.kind == "citizen_report",
            Site.owner_user_id == str(claims["sub"]),
        )
    )
    if not incident:
        raise HTTPException(404, "Incidencia no encontrada")
    rows = [
        ("Tipo", "Incidencia ciudadana del sitio"),
        ("Registro", local_time(incident.opened_at)),
        ("Estado", STATES.get(incident.status, "Consultar en Mis incidencias")),
    ]
    if incident.resolved_at:
        rows.append(("Cierre", local_time(incident.resolved_at)))
    return receipt(f"CASO-{incident.id}", rows)


@router.get("/incidents/my/{incident_id}/")
async def my_incident_detail(
    incident_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Detalle owner-scoped del incidente: timeline de eventos con
    flags de evidencia (nunca las storage keys crudas — el ciudadano
    descarga vía /events/{id}/media/)."""
    incident = await db.get(Incident, incident_id)
    if not incident:
        raise HTTPException(404, "incidente no encontrado")
    site = await db.get(Site, incident.site_id)
    if not site or site.owner_user_id != str(claims["sub"]):
        raise HTTPException(403, "el incidente no es de tu sitio")
    rows = (
        await db.execute(
            select(Event, Camera.name)
            .join(Camera, Event.camera_id == Camera.id)
            .join(IncidentEvent, IncidentEvent.event_id == Event.id)
            .where(IncidentEvent.incident_id == incident_id)
            .order_by(Event.ts)
        )
    ).all()
    events = [
        {
            "id": e.id,
            "camera_name": None if e.source == "citizen_whatsapp" else cam_name,
            "ts": e.ts.isoformat(),
            "source": e.source,
            "objects": [] if e.source == "citizen_whatsapp" else e.objects or [],
            "has_snapshot": bool(e.snapshot_key),
            "has_clip": bool(e.clip_key),
            "media_missing": bool(e.media_missing_at),
            "status": e.status,
            "enc_scheme": e.enc_scheme,
            "wrapped_keys": e.wrapped_keys,
        }
        for e, cam_name in rows
    ]
    ev, cam = await _load_first(db, incident)
    out = {**_incident_out(incident, ev, cam), "events": events}
    return (await attach_district_names(db, [out]))[0]


@router.get("/incidents/{incident_id}/")
async def incident_detail(
    incident_id: int,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    incident = await incident_in_scope(db, incident_id, scope)
    rows = (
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
    events = [
        {
            "id": e.id,
            "camera_id": e.camera_id,
            "ts": e.ts.isoformat(),
            "source": e.source,
            "objects": e.objects or [],
            "audio_hits": e.audio_hits,
            "snapshot_key": e.snapshot_key,
            "media_missing": bool(e.media_missing_at),
            "status": e.status,
            "enc_scheme": e.enc_scheme,
            "wrapped_keys": e.wrapped_keys,
        }
        for e in rows
    ]
    ev, cam = await _load_first(db, incident)
    out = {**_incident_out(incident, ev, cam), "events": events}
    return (await attach_district_names(db, [out]))[0]


@router.post("/incidents/{incident_id}/resolve/")
async def resolve_incident(
    incident_id: int,
    body: IncidentResolveIn,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    incident = await incident_in_scope(db, incident_id, scope)
    # Lock de fila + guard de estado terminal: sin esto, N resolves
    # concurrentes ganaban todos (last-write-wins sobre note/verified_by
    # y un audit-log por intento). FOR NO KEY UPDATE — no choca con los
    # KEY SHARE de inserts FK (IncidentEvent), a diferencia de FOR
    # UPDATE que deadlockearía igual que el caso del hash-chain.
    await db.execute(
        text("SELECT 1 FROM incidents WHERE id = :iid FOR NO KEY UPDATE"),
        {"iid": incident.id},
    )
    # El ORM ya tenía la fila cacheada de incident_in_scope — tras el
    # lock hay que re-leer el estado comprometido o el guard evalúa
    # una lectura stale y dos resolves pasan igual.
    await db.refresh(incident)
    if incident.status in ("resolved", "false_positive", "expired"):
        raise HTTPException(409, "el incidente ya está cerrado")
    actor = scope.actor
    incident.status = body.resolution
    incident.verified_by = actor
    incident.resolved_at = datetime.now(UTC)
    incident.resolution_note = body.note
    if body.resolution == "false_positive":
        # Feedback T66: los eventos del incidente quedan etiquetados
        # como negativos confirmados — dataset de evaluación gratis.
        await db.execute(
            update(IncidentEvent)
            .where(IncidentEvent.incident_id == incident.id)
            .values(is_fp=True)
        )
    db.add(
        AuditLog(
            actor_user_id=actor,
            action="incident_resolve",
            resource="incident",
            resource_id=str(incident.id),
            detail={"resolution": body.resolution, "note": body.note},
        )
    )
    await db.commit()
    await publish_incident(
        {
            "type": "incident.resolved",
            "incident_id": incident.id,
            "kind": incident.kind,
            "severity": incident.severity,
            "site_id": incident.site_id,
            "status": incident.status,
        }
    )
    return {"id": incident.id, "status": incident.status}


@router.post("/incidents/{incident_id}/assign/")
async def assign_incident(
    incident_id: int,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    """El operador toma el caso — con varios operadores municipales
    evita doble despacho y da responsable auditable."""
    incident = await incident_in_scope(db, incident_id, scope)
    actor = scope.actor
    incident.assigned_to = actor
    incident.assigned_at = datetime.now(UTC)
    db.add(
        AuditLog(
            actor_user_id=actor,
            action="incident_assign",
            resource="incident",
            resource_id=str(incident.id),
            detail={"assigned_to": actor},
        )
    )
    await db.commit()
    return {"id": incident.id, "assigned_to": actor}


@router.delete("/incidents/{incident_id}/assign/")
async def unassign_incident(
    incident_id: int,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    incident = await incident_in_scope(db, incident_id, scope)
    incident.assigned_to = None
    incident.assigned_at = None
    await db.commit()
    return {"id": incident.id, "assigned_to": None}


@router.get("/incidents/{incident_id}/tracking/")
async def incident_tracking(
    incident_id: int,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    """Sesiones de tracking de un incidente + puntos por cámara."""
    from app.config import settings

    await incident_in_scope(db, incident_id, scope)
    sessions = (
        (
            await db.execute(
                select(TrackingSession).where(
                    TrackingSession.incident_id == incident_id
                )
            )
        )
        .scalars()
        .all()
    )
    pts_by_session: dict[int, list] = {}
    if sessions:
        all_pts = (
            (
                await db.execute(
                    select(TrackPoint)
                    .where(TrackPoint.session_id.in_([s.id for s in sessions]))
                    .order_by(TrackPoint.ts)
                )
            )
            .scalars()
            .all()
        )
        for pt in all_pts:
            pts_by_session.setdefault(pt.session_id, []).append(pt)
    out = []
    for s in sessions:
        pts = pts_by_session.get(s.id, [])
        # Radio alcanzable actual: con la velocidad EMA y el tiempo
        # desde el último punto — el mapa pinta "dónde puede estar ya".
        reachable_m = None
        if s.status == "active" and s.last_point_ts:
            speed = max(s.speed_mps or 0, settings.tracking_min_speed_mps)
            dt = max((datetime.now(UTC) - s.last_point_ts).total_seconds(), 0.0)
            reachable_m = int(speed * dt + settings.tracking_margin_m)
        # Candidatos sub-umbral del matcher (Redis) — visibles para el
        # operador, no forman parte de la ruta confirmada.
        candidates = []
        if s.status == "active":
            from app.domains.vigilancia.tracking import CAND_KEY

            try:
                raw = await get_redis().lrange(CAND_KEY.format(id=s.id), 0, 19)
                import json as _json

                candidates = [_json.loads(x) for x in raw]
            except Exception:
                candidates = []
        out.append(
            {
                "id": s.id,
                "status": s.status,
                # Las claves `_internas` del matcher (bearing, etc.) no se
                # exponen — son estado del motor, no atributo del sujeto.
                "subject_attrs": {
                    k: v
                    for k, v in (s.subject_attrs or {}).items()
                    if not k.startswith("_")
                },
                "started_at": s.started_at.isoformat() if s.started_at else None,
                "ended_at": s.ended_at.isoformat() if s.ended_at else None,
                "escape_route": (s.subject_attrs or {}).get("escape_route"),
                # Estado derivado del matcher (T20): velocidad, modo,
                # handoff a próximas cámaras y radio de búsqueda vivo.
                "speed_mps": s.speed_mps,
                "mode": s.mode,
                "suggested_cams": s.suggested_cams or [],
                "reachable_radius_m": reachable_m,
                "last_seen_at": s.last_point_ts.isoformat()
                if s.last_point_ts
                else None,
                "last_seen": _geom_geojson(s.last_geom),
                "candidates": candidates,
                "points": [
                    {
                        "camera_id": p.camera_id,
                        "event_id": p.event_id,
                        "ts": p.ts.isoformat(),
                        "location": _geom_geojson(p.geom),
                        "confidence": p.confidence,
                        "auto": p.auto,
                    }
                    for p in pts
                ],
            }
        )
    return {"incident_id": incident_id, "sessions": out}


@router.get("/incidents/{incident_id}/tracking/{session_id}/escape-route/")
async def session_escape_route(
    incident_id: int,
    session_id: int,
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    """T28: rutas de escape heurísticas sobre grafo OSM para una
    sesión de tracking. Persiste el resultado en subject_attrs para
    que el mapa lo pinte sin re-consultar."""
    from app.domains.vigilancia.osm_routes import escape_routes

    await incident_in_scope(db, incident_id, scope)
    sess = await db.get(TrackingSession, session_id)
    if sess is None or sess.incident_id != incident_id:
        raise HTTPException(404, "sesión no encontrada")
    pt = _geom_geojson(sess.last_geom)
    if not pt:
        return {"available": False, "reason": "sin_posicion"}
    lon, lat = pt["coordinates"]
    attrs = dict(sess.subject_attrs or {})
    result = await escape_routes(
        lat,
        lon,
        attrs.get("_bearing"),
        sess.speed_mps,
    )
    if result.get("available"):
        # GeoJSON FeatureCollection — Map.jsx ya renderiza
        # session.escape_route.coordinates si viene como LineString;
        # guardamos la primera ruta como Feature para compatibilidad.
        attrs["escape_route"] = result["routes"][0]["geometry"]
        sess.subject_attrs = attrs
        await db.commit()
    return result


@router.delete("/incidents/{incident_id}/", status_code=204)
async def delete_incident(
    incident_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> None:
    """Borra el incidente propio (ciudadano).

    Quita la fila y sus enlaces a eventos — los eventos y la evidencia
    pertenecen a la cámara/sitio, no al incidente, y su purga va por
    retención/borrado explícito ya existente."""
    incident = await db.get(Incident, incident_id)
    if not incident:
        raise HTTPException(404, "incidente no encontrado")
    site = await db.get(Site, incident.site_id)
    if not site or site.owner_user_id != str(claims["sub"]):
        raise HTTPException(404, "incidente no encontrado")
    # Una sola victoria bajo concurrencia: sin el lock, N deletes en
    # vuelo leían la fila antes de cualquier commit y todos devolvían
    # 204. FOR NO KEY UPDATE serializa; quien espera al lock ve la fila
    # ya borrada → 404.
    gone = (
        await db.execute(
            text(
                "SELECT id FROM incidents WHERE id = :iid FOR NO KEY UPDATE"
            ),
            {"iid": incident_id},
        )
    ).scalar_one_or_none()
    if gone is None:
        raise HTTPException(404, "incidente no encontrado")
    # Hijos con FK no nulable → se borran; referencias de negocio
    # nulables → SET NULL (alertas, deliveries, requests, inbound
    # conservan su historia sin el incidente). Sin esto el DELETE
    # explotaba con IntegrityError 500 en cuanto existía una alerta
    # o grant (detectado por sim M6x en prod).
    await db.execute(
        TrackPoint.__table__.delete().where(
            TrackPoint.session_id.in_(
                select(TrackingSession.id).where(
                    TrackingSession.incident_id == incident_id
                )
            )
        )
    )
    await db.execute(
        TrackingSession.__table__.delete().where(
            TrackingSession.incident_id == incident_id
        )
    )
    await db.execute(
        AccessGrant.__table__.delete().where(AccessGrant.incident_id == incident_id)
    )
    await db.execute(
        IncidentEvent.__table__.delete().where(IncidentEvent.incident_id == incident_id)
    )
    for model in (Alert, EvidenceDelivery, EvidenceRequest, ExternalInbound):
        await db.execute(
            update(model)
            .where(model.incident_id == incident_id)
            .values(incident_id=None)
        )
    await db.delete(incident)
    db.add(
        AuditLog(
            actor_user_id=str(claims["sub"]),
            action="incident_delete",
            resource="incident",
            resource_id=str(incident_id),
        )
    )
    await db.commit()
