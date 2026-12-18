"""Serializadores y predicados compartidos por los routers.

Extraído de router.py (split por dominio).
"""

import hashlib
import logging
import math
import re
from datetime import UTC, datetime

from fastapi import HTTPException
from geoalchemy2 import WKTElement
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import (
    PLATFORM_ROLES,
    STAFF_ROLES,
    StaffScope,
    _claim_districts,
)
from app.domains.vigilancia.models import (
    Camera,
    Event,
    Incident,
    IncidentEvent,
    Site,
)
from app.domains.vigilancia.scoping import (
    incident_where,
)

log = logging.getLogger(__name__)

def _point(lon: float | None, lat: float | None):
    if lon is None or lat is None:
        return None
    return WKTElement(f"POINT({lon} {lat})", srid=4326)

def _strip_url_credentials(url: str | None) -> str | None:
    """Elimina `user:pass@` embebido en la URL antes de persistir.

    Las credenciales de cámara viven solo en el edge (cameras.yaml
    local) — la API central no debe guardarlas (ver ADR-0003)."""
    if not url or "@" not in url:
        return url
    from urllib.parse import urlsplit, urlunsplit

    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.port:
        host = f"{host}:{parts.port}"
    return urlunsplit((parts.scheme, host, parts.path, parts.query, parts.fragment))

def _geom_geojson(geom) -> dict | None:
    """WKBElement → GeoJSON Point dict (lo que espera amasuia-web)."""
    if geom is None:
        return None
    from geoalchemy2.shape import to_shape

    s = to_shape(geom)
    return {"type": "Point", "coordinates": [s.x, s.y]}

def _geom_geojson_public(geom, seed: int) -> dict | None:
    """GeoJSON con jitter determinístico (~±110 m) derivado del id de
    la cámara. La posición exacta de una vivienda federada no debe
    reconstruirse desde la API pública — el vecino comparte 'hay una
    cámara cerca', no su dirección. Determinístico: el punto no se
    mueve entre requests (un mapa tembloroso delataría la ofuscación)."""
    if geom is None:
        return None

    from geoalchemy2.shape import to_shape

    s = to_shape(geom)
    h = hashlib.sha256(f"pubjitter:{seed}".encode()).digest()
    # ±0.001° ≈ ±110 m en latitud; en longitud ~±100 m a la latitud de Lima.
    dx = (int.from_bytes(h[:4]) / 0xFFFFFFFF - 0.5) * 0.002
    dy = (int.from_bytes(h[4:8]) / 0xFFFFFFFF - 0.5) * 0.002
    return {"type": "Point", "coordinates": [s.x + dx, s.y + dy]}

def live_capture_age(timestamp: str | None) -> int | None:
    """Devuelve la edad en segundos de una captura aún vigente."""
    if not timestamp:
        return None
    try:
        published = datetime.fromisoformat(timestamp)
        age = (datetime.now(UTC) - published).total_seconds()
    except (TypeError, ValueError, OverflowError):
        return None
    return int(age) if 0 <= age < 30 else None


def caps_channel(caps: dict | None) -> int:
    """Canal XVR 1-based de una cámara. Default 1: una cámara
    registrada cuando el XVR se trataba como dispositivo único
    (sin channel en caps) matchea el ch1 al re-aprovisionar
    multi-canal — se enriquece en vez de crear un duplicado."""
    try:
        return int((caps or {}).get("channel") or 1)
    except (TypeError, ValueError):
        return 1


def _camera_out(c: Camera) -> dict:
    caps = c.caps or {}
    return {
        "id": c.id,
        "site_id": c.site_id,
        "name": c.name,
        "brand": c.brand,
        "model": c.model,
        "has_audio": c.has_audio,
        "has_analytics": c.has_analytics,
        "zone_hint": c.zone_hint,
        "is_public": c.is_public,
        "assist_reports": c.assist_reports,
        "status": c.status,
        "location": _geom_geojson(c.geom),
        "azimuth_deg": c.azimuth_deg,
        "fov_deg": c.fov_deg,
        "coverage_m": c.coverage_m,
        "altitude_m": c.altitude_m,
        "caps": caps,
        "detection_sensitivity": caps.get("detection_sensitivity"),
        "last_ping": caps.get("last_ping"),
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }

def _incident_out(
    i: Incident,
    first_event: Event | None = None,
    camera: Camera | None = None,
    site: "Site | None" = None,
    evidence: list[dict] | None = None,
    event_count: int = 0,
) -> dict:
    whatsapp = first_event is not None and first_event.source == "citizen_whatsapp"
    if whatsapp:
        camera = None  # Relación técnica del mensaje, no una detección.
    objects = (first_event.objects or []) if first_event and not whatsapp else []
    confidence = max((o.get("score", 0) for o in objects), default=None)
    return {
        "id": i.id,
        "site_id": i.site_id,
        "site_name": site.name if site else None,
        "district_code": None
        if whatsapp
        else i.district_code or (site.district_code if site else None),
        "federated_group": i.federated_group,
        "kind": i.kind,
        "priority_score": i.priority_score,
        "assigned_to": i.assigned_to,
        "sla_due_at": i.sla_due_at.isoformat() if i.sla_due_at else None,
        "severity": i.severity,
        "status": i.status,
        "description": "Reporte por WhatsApp" if whatsapp else first_event
        and f"{i.kind} detectado en {camera.name if camera else 'cámara'}"
        or None,
        "opened_at": i.opened_at.isoformat() if i.opened_at else None,
        "detection_camera": camera.id if camera else None,
        "detection_camera_name": camera.name if camera else None,
        "confidence_score": confidence,
        "threat_objects": objects,
        "location": _geom_geojson(i.geom),
        "verified_by": i.verified_by,
        "resolved_at": i.resolved_at.isoformat() if i.resolved_at else None,
        "resolution_note": i.resolution_note,
        "evidence": evidence or [],
        "event_count": event_count,
    }

async def _load_first(db: AsyncSession, i: Incident):
    """Carga el evento inicial + su cámara para enriquecer _incident_out."""
    ev = await db.get(Event, i.first_event_id) if i.first_event_id else None
    cam = await db.get(Camera, ev.camera_id) if ev else None
    return ev, cam

async def _incidents_out(db: AsyncSession, incidents) -> list[dict]:
    """Serializa N incidentes con 2 queries extra en total (no 2 por
    incidente): batch de first_events y de sus cámaras."""
    incidents = list(incidents)
    ev_ids = [i.first_event_id for i in incidents if i.first_event_id]
    events: dict = {}
    if ev_ids:
        rows = (
            (await db.execute(select(Event).where(Event.id.in_(ev_ids))))
            .scalars()
            .all()
        )
        events = {e.id: e for e in rows}
    cam_ids = {e.camera_id for e in events.values()}
    cameras: dict = {}
    if cam_ids:
        rows = (
            (await db.execute(select(Camera).where(Camera.id.in_(cam_ids))))
            .scalars()
            .all()
        )
        cameras = {c.id: c for c in rows}
    site_ids = {i.site_id for i in incidents}
    sites: dict = {}
    if site_ids:
        rows = (
            (await db.execute(select(Site).where(Site.id.in_(site_ids))))
            .scalars()
            .all()
        )
        sites = {s.id: s for s in rows}
    # Evidencia por incidente: máx 4 thumbs por tarjeta — el detalle
    # completo va por /incidents/my/{id}/. El count y el top-4 se hacen
    # en SQL: materializar todos los eventos de una correlación grande
    # supera el máximo de bind params de asyncpg y degrada la API.
    evidence: dict[int, list] = {}
    counts: dict[int, int] = {}
    inc_ids = [i.id for i in incidents]
    if inc_ids:
        ranked_events = (
            select(
                IncidentEvent.incident_id.label("incident_id"),
                Event.id.label("event_id"),
                Event.camera_id.label("camera_id"),
                Event.source.label("source"),
                Event.ts.label("ts"),
                Event.snapshot_key.label("snapshot_key"),
                Event.clip_key.label("clip_key"),
                Event.enc_scheme.label("enc_scheme"),
                Event.wrapped_keys.label("wrapped_keys"),
                func.count()
                .over(partition_by=IncidentEvent.incident_id)
                .label("event_count"),
                func.row_number()
                .over(partition_by=IncidentEvent.incident_id, order_by=Event.ts)
                .label("evidence_rank"),
            )
            .join(Event, IncidentEvent.event_id == Event.id)
            .where(IncidentEvent.incident_id.in_(inc_ids))
            .subquery()
        )
        rows = (
            (
                await db.execute(
                    select(ranked_events)
                    .where(ranked_events.c.evidence_rank <= 4)
                    .order_by(
                        ranked_events.c.incident_id,
                        ranked_events.c.evidence_rank,
                    )
                )
            )
            .all()
        )
        extra_cam_ids = {row.camera_id for row in rows} - set(cameras)
        if extra_cam_ids:
            cam_rows = (
                (
                    await db.execute(
                        select(Camera).where(Camera.id.in_(extra_cam_ids))
                    )
                )
                .scalars()
                .all()
            )
            cameras.update({c.id: c for c in cam_rows})
        for row in rows:
            counts[row.incident_id] = row.event_count
            evidence.setdefault(row.incident_id, []).append(
                {
                    "id": row.event_id,
                    "camera_name": cameras[row.camera_id].name
                    if row.camera_id in cameras and row.source != "citizen_whatsapp"
                    else None,
                    "ts": row.ts.isoformat(),
                    "has_snapshot": bool(row.snapshot_key),
                    "has_clip": bool(row.clip_key),
                    # T34: sin enc_scheme/wrapped_keys la galería trataba
                    # el ciphertext como JPEG → miniatura rota. El
                    # detalle ya los exponía; la lista quedó sin ellos.
                    "enc_scheme": row.enc_scheme,
                    "wrapped_keys": row.wrapped_keys,
                }
            )
    out = [
        _incident_out(
            i,
            events.get(i.first_event_id),
            cameras.get(events[i.first_event_id].camera_id)
            if i.first_event_id in events
            else None,
            sites.get(i.site_id),
            evidence.get(i.id),
            counts.get(i.id, 0),
        )
        for i in incidents
    ]
    from app.domains.geo.service import attach_district_names

    return await attach_district_names(db, out)

def _apply_incident_filters(
    q,
    status=None,
    severity=None,
    kind=None,
    district=None,
    site_id=None,
    since_hours=None,
    search=None,
    scope: StaffScope | None = None,
):
    """Filtros server-side del panel policial — con miles de cámaras
    la lista completa no cabe en memoria ni en la UI; se filtra en SQL.
    `scope` aplica el doble opt-in (N6): la autoridad solo ve sitios
    federados de sus distritos. `search` (nombre de sitio) necesita
    join a sites; `district` usa la columna denormalizada (0017)."""
    from datetime import timedelta

    def _csv(v):
        return [p for p in str(v).split(",") if p]

    if status:
        q = q.where(Incident.status.in_(_csv(status)))
    if severity:
        q = q.where(Incident.severity.in_(_csv(severity)))
    if kind:
        q = q.where(Incident.kind.in_(_csv(kind)))
    if site_id:
        q = q.where(Incident.site_id == site_id)
    if since_hours:
        q = q.where(
            Incident.opened_at >= datetime.now(UTC) - timedelta(hours=since_hours)
        )
    if district:
        q = q.where(Incident.district_code.in_(_csv(district)))
    if search:
        q = q.join(Site, Site.id == Incident.site_id).where(
            Site.name.ilike(f"%{search}%")
        )
    if scope is not None:
        q = q.where(*incident_where(scope))
    return q

async def _owned_camera(db: AsyncSession, camera_id: int, claims: dict) -> Camera:
    """Cámara solo si pertenece a un sitio del ciudadano (aislamiento)."""
    cam = await db.get(Camera, camera_id)
    if not cam:
        raise HTTPException(404, "cámara no encontrada")
    site = await db.get(Site, cam.site_id)
    if not site or site.owner_user_id != str(claims["sub"]):
        raise HTTPException(404, "cámara no encontrada")
    return cam

async def _site_visible_to(db, site: Site, claims: dict) -> bool:
    """Owner del sitio, o staff dentro de su scope institucional."""
    if site.owner_user_id == str(claims["sub"]):
        return True
    roles = {str(r).lower() for r in claims.get("roles", [])}
    if claims.get("role"):
        roles.add(str(claims["role"]).lower())
    if roles & PLATFORM_ROLES:
        return True
    if not roles & STAFF_ROLES:
        return False
    districts = _claim_districts(claims)
    return bool(site.municipal_opt_in) and site.district_code in districts


def digits(phone: str | None) -> str:
    """Solo dígitos de un teléfono — canónico para match de remitentes."""
    return re.sub(r"\D", "", phone or "")


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distancia en metros entre dos puntos (canónico — antes duplicado)."""
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))
