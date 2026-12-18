"""Dashboard staff: stats, trends, tracking, authorities, alerts.

Extraído de router.py (split por dominio).
"""

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from geoalchemy2 import Geography, WKTElement
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import (
    StaffScope,
    require_staff,
    staff_scope,
)
from app.database import get_db
from app.domains.geo.service import attach_district_names
from app.domains.vigilancia.models import (
    Agent,
    Alert,
    Authority,
    Camera,
    Incident,
    Site,
    TrackingSession,
)
from app.domains.vigilancia.scoping import (
    camera_where,
    incident_where,
)

log = logging.getLogger(__name__)

router = APIRouter()


@router.get("/dashboard/stats/")
async def dashboard_stats(
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    sw = incident_where(scope)
    active_incidents = await db.scalar(
        select(func.count(Incident.id)).where(
            Incident.status.in_(["open", "tracking"]), *sw
        )
    )
    active_cameras = await db.scalar(
        select(func.count(Camera.id)).where(
            Camera.status == "active", *camera_where(scope)
        )
    )
    tracking = await db.scalar(
        select(func.count(TrackingSession.id)).where(TrackingSession.status == "active")
    )
    online_agents = await db.scalar(
        select(func.count(Agent.id)).where(Agent.status == "online")
    )
    today = datetime.now(UTC).date()
    day_start = datetime(today.year, today.month, today.day, tzinfo=UTC)
    # T76/L31: una sola pasada con FILTER reemplaza 4 escaneos — era el
    # endpoint más lento de la sim 5k (449 ms idle). opened_at/resolved_at
    # ahora indexados (0021). La tabla materializada incident_stats_hourly
    # no sirve aquí: agrega por apertura, no por resolución, y llega
    # con el lag del sweep — inaceptable para "hoy" en una consola.
    today_incidents, resolved_today, fp_today, avg_resp = (
        await db.execute(
            select(
                func.count(Incident.id).filter(Incident.opened_at >= day_start),
                func.count(Incident.id).filter(
                    Incident.status == "resolved",
                    Incident.resolved_at >= day_start,
                ),
                func.count(Incident.id).filter(
                    Incident.status == "false_positive",
                    Incident.resolved_at >= day_start,
                ),
                func.avg(
                    func.extract("epoch", Incident.resolved_at - Incident.opened_at)
                ).filter(Incident.resolved_at >= day_start),
            ).where(*sw)
        )
    ).one()
    # Alertas en el scope del actor — sin el join una autoridad
    # restringida veía el contador global de toda la plataforma. Las
    # alertas de flota (watchdog, incident_id NULL) solo las ve la
    # plataforma sin restricción.
    if scope.districts is None:
        unread_alerts = await db.scalar(
            select(func.count(Alert.id)).where(
                Alert.status.in_(["queued", "sent"])
            )
        )
    else:
        unread_alerts = await db.scalar(
            select(func.count(Alert.id))
            .join(Incident, Alert.incident_id == Incident.id)
            .where(Alert.status.in_(["queued", "sent"]), *sw)
        )
    closed = (resolved_today or 0) + (fp_today or 0)
    total = today_incidents or 0
    if scope.districts is None:
        visible_sites = await db.scalar(select(func.count(Site.id)))
        visible_cameras = await db.scalar(
            select(func.count(Camera.id)).where(Camera.status != "removed")
        )
    else:
        visible_sites = await db.scalar(
            select(func.count(Site.id)).where(
                Site.municipal_opt_in.is_(True),
                Site.district_code.in_(scope.districts),
            )
        )
        visible_cameras = await db.scalar(
            select(func.count(Camera.id)).where(
                Camera.status != "removed", *camera_where(scope)
            )
        )
    return {
        "active_incidents": active_incidents or 0,
        "active_cameras": active_cameras or 0,
        "tracking_sessions": tracking or 0,
        "online_agents": online_agents or 0,
        "today_incidents": total,
        "resolved_today": resolved_today or 0,
        "resolution_rate": round((resolved_today or 0) / total * 100, 1)
        if total
        else None,
        "avg_response_time": round(avg_resp) if avg_resp is not None else None,
        "success_rate": round((resolved_today or 0) / closed * 100, 1)
        if closed
        else None,
        "unread_alerts": unread_alerts or 0,
        "scope": {
            "restricted": scope.districts is not None,
            "districts": sorted(scope.districts or []),
            "visible_sites": visible_sites or 0,
            "visible_cameras": visible_cameras or 0,
        },
    }

@router.get("/dashboard/trends/")
async def dashboard_trends(
    hours: int = Query(24, ge=1, le=24 * 30),
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> dict:
    """Tendencias municipales sobre la tabla agregada
    incident_stats_hourly (la puebla el worker cada intervalo):
    serie por hora, top distritos/kinds y cumplimiento de SLA."""
    from datetime import timedelta

    from app.domains.vigilancia.models import IncidentStatHourly

    since = datetime.now(UTC) - timedelta(hours=hours)
    # La serie global no identifica sitios — se sirve completa. Los
    # top por distrito quedan restringidos a los distritos del actor.
    district_f = (
        [IncidentStatHourly.district_code.in_(scope.districts)]
        if scope.districts is not None
        else []
    )
    series = (
        await db.execute(
            select(
                IncidentStatHourly.bucket_hour,
                func.sum(IncidentStatHourly.count),
            )
            .where(IncidentStatHourly.bucket_hour >= since, *district_f)
            .group_by(IncidentStatHourly.bucket_hour)
            .order_by(IncidentStatHourly.bucket_hour)
        )
    ).all()
    top_districts = (
        await db.execute(
            select(
                IncidentStatHourly.district_code,
                func.sum(IncidentStatHourly.count),
            )
            .where(
                IncidentStatHourly.bucket_hour >= since,
                IncidentStatHourly.district_code.is_not(None),
                *district_f,
            )
            .group_by(IncidentStatHourly.district_code)
            .order_by(func.sum(IncidentStatHourly.count).desc())
            .limit(10)
        )
    ).all()
    top_kinds = (
        await db.execute(
            select(
                IncidentStatHourly.kind,
                func.sum(IncidentStatHourly.count),
            )
            .where(IncidentStatHourly.bucket_hour >= since, *district_f)
            .group_by(IncidentStatHourly.kind)
            .order_by(func.sum(IncidentStatHourly.count).desc())
            .limit(10)
        )
    ).all()
    # SLA: activos vencidos + sin asignar — lo que el supervisor
    # necesita ver de un vistazo.
    now = datetime.now(UTC)
    sla_breached = await db.scalar(
        select(func.count(Incident.id)).where(
            Incident.status.in_(["open", "tracking"]),
            Incident.sla_due_at.is_not(None),
            Incident.sla_due_at < now,
            *incident_where(scope),
        )
    )
    unassigned = await db.scalar(
        select(func.count(Incident.id)).where(
            Incident.status.in_(["open", "tracking"]),
            Incident.assigned_to.is_(None),
            *incident_where(scope),
        )
    )
    return {
        "hours": hours,
        "series": [{"hour": b.isoformat(), "count": n} for b, n in series],
        "top_districts": await attach_district_names(
            db, [{"district_code": d, "count": n} for d, n in top_districts]
        ),
        "top_kinds": [{"kind": k, "count": n} for k, n in top_kinds],
        "sla_breached_active": sla_breached or 0,
        "unassigned_active": unassigned or 0,
    }

@router.get("/tracking/active/")
async def active_tracking(
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[dict]:
    q = (
        select(TrackingSession)
        .join(Incident, TrackingSession.incident_id == Incident.id)
        .where(TrackingSession.status == "active", *incident_where(scope))
    )
    rows = (await db.execute(q)).scalars().all()
    return [
        {
            "id": t.id,
            "incident_id": t.incident_id,
            "subject_attrs": {
                k: v
                for k, v in (t.subject_attrs or {}).items()
                if not k.startswith("_")
            },
            "started_at": t.started_at.isoformat() if t.started_at else None,
        }
        for t in rows
    ]

@router.get("/authorities/nearby/")
async def nearby_authorities(
    lat: float = Query(...),
    lon: float = Query(...),
    radius_m: int = Query(2000, ge=100, le=50000),
    db: AsyncSession = Depends(get_db),
    _: str = Depends(require_staff),
) -> list[dict]:
    from app.config import settings

    if not (
        settings.geo_min_lat <= lat <= settings.geo_max_lat
        and settings.geo_min_lon <= lon <= settings.geo_max_lon
    ):
        raise HTTPException(422, "coordenadas fuera de la geocerca del despliegue")
    point = WKTElement(f"POINT({lon} {lat})", srid=4326)
    # Cast a geography: sin él ST_DWithin/ST_Distance operan en grados
    # (SRID 4326), el radio de `radius_m` se ignoraría y `distance_m`
    # reportaría grados como si fueran metros.
    q = (
        select(
            Authority,
            func.ST_Distance(Authority.geom.cast(Geography), point).label("dist"),
        )
        .where(Authority.active.is_(True))
        .where(func.ST_DWithin(Authority.geom.cast(Geography), point, radius_m))
        .order_by("dist")
        .limit(10)
    )
    return [
        {"id": a.id, "kind": a.kind, "name": a.name, "distance_m": int(d)}
        for a, d in (await db.execute(q)).all()
    ]

@router.get("/alerts/")
async def list_alerts(
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    scope: StaffScope = Depends(staff_scope),
) -> list[dict]:
    # Alert.recipient es PII (teléfonos) — la autoridad solo ve las
    # alertas de incidentes dentro de su scope.
    q = (
        select(Alert)
        .join(Incident, Alert.incident_id == Incident.id)
        .where(*incident_where(scope))
        .order_by(Alert.created_at.desc())
        .limit(limit)
    )
    rows = (await db.execute(q)).scalars().all()
    return [
        {
            "id": a.id,
            "incident_id": a.incident_id,
            "channel": a.channel,
            "recipient": a.recipient,
            "status": a.status,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in rows
    ]
