"""Motor de tracking federado por atributos (T20/R22, spec
TRACKING-FEDERADO.md).

Sin biometría: match por clase + dirección + zona alcanzable. El estado
vivo de cada sesión se cachea en Redis para que el ingest no toque la
DB por evento — con 0 sesiones activas el costo es UNA lectura de flag
por batch.

Un track point enlaza (session, camera, event) — cada avistamiento es
evidencia ya firmada en el ledger del sitio; la ruta del delito sale
verificable de regalo.
"""

import json
import logging
import math
from datetime import UTC, datetime

from geoalchemy2 import Geography, WKTElement
from geoalchemy2.shape import to_shape
from sqlalchemy import func, select

from app.config import settings
from app.core.cache import get_redis
from app.domains.vigilancia.helpers import haversine_m as _haversine_m
from app.domains.vigilancia.models import (
    Camera,
    Event,
    Incident,
    Site,
    TrackingSession,
    TrackPoint,
)

log = logging.getLogger(__name__)

ACTIVE_KEY = "amasuia:tracking:active"  # flag — short-circuit del ingest
SES_KEY = "amasuia:tracking:ses:{id}"  # estado JSON por sesión
CAND_KEY = "amasuia:tracking:cand:{id}"  # candidatos sub-umbral (UI)

_VEHICLE = {"vehicle", "car", "truck", "bus", "motorcycle", "bicycle"}

# Cono de coherencia direccional: el sujeto puede dar la vuelta —
# ±60° sobre el último vector conocido.
_CONE_HALF_DEG = 60.0


def _bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Rumbo inicial 0-360° entre dos puntos."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def _offset_m(lat: float, lon: float, bearing_deg: float, dist_m: float):
    """Punto desplazado `dist_m` desde (lat, lon) en dirección
    `bearing_deg` — aproximación plana suficiente a escala de cuadra."""
    rad = math.radians(bearing_deg)
    dlat = dist_m * math.cos(rad) / 111320.0
    dlon = dist_m * math.sin(rad) / (111320.0 * math.cos(math.radians(lat)))
    return lat + dlat, lon + dlon


def _angle_diff(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


def _class_match(subject_cls: str | None, objects: list | None) -> bool:
    if not subject_cls:
        return True  # sesión sin clase declarada — solo filtra espacio
    classes = {o.get("class") for o in (objects or [])}
    if subject_cls == "vehicle":
        return bool(classes & _VEHICLE)
    return subject_cls in classes


def _mode_of(speed: float) -> str:
    if speed < 2.2:
        return "foot"
    if speed < 11.0:
        return "moto"
    return "auto"


async def seed_session(db, session: TrackingSession, incident: Incident) -> None:
    """Siembra el caché al crear la sesión: última posición conocida =
    cámara declarada en subject_attrs.last_cam_id o el geom del
    incidente. Sin esto el primer evento no tendría ancla espacial."""

    last_cam = None
    if (session.subject_attrs or {}).get("last_cam_id"):
        last_cam = await db.get(Camera, int(session.subject_attrs["last_cam_id"]))
    if last_cam is not None and last_cam.geom is not None:
        geom = last_cam.geom
        session.last_cam_id = last_cam.id
    else:
        geom = incident.geom
    session.last_point_ts = datetime.now(UTC)
    session.last_geom = geom
    session.speed_mps = settings.tracking_min_speed_mps
    session.mode = "foot"
    await _cache_state(session)


async def _cache_state(session: TrackingSession) -> None:
    try:
        if session.last_geom is None:
            return
        p = to_shape(session.last_geom)
        state = {
            "id": session.id,
            "incident_id": session.incident_id,
            "subject_cls": (session.subject_attrs or {}).get("class"),
            "subject_color": (session.subject_attrs or {}).get("color"),
            "last_lat": p.y,
            "last_lon": p.x,
            "last_ts": (
                session.last_point_ts or session.started_at
            ).isoformat(),
            "speed_mps": session.speed_mps or settings.tracking_min_speed_mps,
            "bearing": (session.subject_attrs or {}).get("_bearing"),
        }
        r = get_redis()
        await r.set(ACTIVE_KEY, "1")
        await r.set(SES_KEY.format(id=session.id), json.dumps(state))
    except Exception as e:
        log.warning("cache de tracking %s falló: %s", session.id, e)


async def drop_session(session_id: int) -> None:
    """Limpia el caché al cerrar/perder la sesión."""
    try:
        r = get_redis()
        await r.delete(
            SES_KEY.format(id=session_id), CAND_KEY.format(id=session_id)
        )
        # El flag global se recalcula: si no quedan sesiones activas,
        # el ingest vuelve a costo cero.
        left = await r.keys(SES_KEY.format(id="*"))
        if not left:
            await r.delete(ACTIVE_KEY)
    except Exception as e:
        log.warning("drop de caché tracking %s falló: %s", session_id, e)


async def _active_states() -> list[dict]:
    try:
        r = get_redis()
        if not await r.get(ACTIVE_KEY):
            return []
        keys = await r.keys(SES_KEY.format(id="*"))
        if not keys:
            return []
        out = []
        for raw in await r.mget(keys):
            if raw:
                out.append(json.loads(raw))
        return out
    except Exception as e:
        log.warning("lectura de sesiones activas falló: %s", e)
        return []


async def _suggest_cameras(
    db,
    lat: float,
    lon: float,
    bearing: float | None,
    speed_mps: float,
    exclude_ids: set[int],
) -> list[int]:
    """Handoff: cámaras opt-in del corredor — dentro del anillo
    alcanzable a `horizon` segundos y en el sector de la dirección
    actual (si la hay). El operador ve 'mirar estas' en el panel."""
    radius = max(speed_mps, settings.tracking_min_speed_mps) * (
        settings.tracking_suggest_horizon_s
    ) + settings.tracking_margin_m
    point = WKTElement(f"POINT({lon} {lat})", srid=4326)
    rows = (
        (
            await db.execute(
                select(
                    Camera.id,
                    Camera.geom,
                    Camera.azimuth_deg,
                    Camera.fov_deg,
                    Camera.coverage_m,
                )
                .join(Site, Camera.site_id == Site.id)
                .where(
                    Site.municipal_opt_in.is_(True),
                    Camera.status == "active",
                    func.ST_DWithin(
                        Camera.geom.cast(Geography),
                        point,
                        radius,
                    ),
                )
                .limit(60)
            )
        )
        .all()
    )
    scored = []
    for cam_id, geom, azimuth, fov, coverage in rows:
        if cam_id in exclude_ids or geom is None:
            continue
        p = to_shape(geom)
        if azimuth is not None:
            # Spec B4 (FOV-aware): la cámara solo sirve para el handoff
            # si el sujeto está dentro de su cono de visión — bearing
            # montaje→sujeto dentro de azimuth ± fov/2. Reemplaza al
            # cono legacy del bearing del sujeto: la cámara declara qué
            # ve, más informativo que adivinar por la posición. El
            # scoring usa el view-point (montaje desplazado coverage/2
            # en dirección del azimut) — el centro de lo que observa.
            b_cam = _bearing(p.y, p.x, lat, lon)
            half_fov = (fov or 90.0) / 2
            if _angle_diff(b_cam, azimuth) > half_fov:
                continue
            cam_lat, cam_lon = _offset_m(
                p.y, p.x, azimuth, (coverage or 30.0) / 2
            )
        else:
            # Legacy: sin orientación capturada se usa el montaje y el
            # cono de la dirección de fuga del sujeto.
            cam_lat, cam_lon = p.y, p.x
            b = _bearing(lat, lon, cam_lat, cam_lon)
            if bearing is not None and _angle_diff(b, bearing) > _CONE_HALF_DEG:
                continue
        d = _haversine_m(lat, lon, cam_lat, cam_lon)
        scored.append((d, cam_id))
    scored.sort()
    return [cid for _, cid in scored[: settings.tracking_suggest_max]]


async def match_events(db, accepted: list[tuple[Event, Camera]]) -> int:
    """Compara los eventos aceptados contra las sesiones activas.

    Se llama post-commit del ingest: corre en su propia transacción,
    un fallo aquí no revierte eventos ya persistidos."""
    states = await _active_states()
    if not states:
        return 0
    # Redis es caché, la DB es verdad: una sesión stale (borrada,
    # perdida por otro worker) no debe recibir puntos — un TrackPoint
    # con session_id huérfano reventaría el commit por FK.
    live_ids = set(
        (
            await db.execute(
                select(TrackingSession.id).where(
                    TrackingSession.status == "active"
                )
            )
        ).scalars()
    )
    states = [st for st in states if st["id"] in live_ids]
    if not states:
        return 0
    added = 0
    for event, cam in accepted:
        if not event.objects or cam.geom is None:
            continue  # signal_lost/restored, audio-only — sin clase visible
        # Scope federado: solo sitios con municipal_opt_in aportan
        # puntos — una cámara privada jamás expone avistamientos al
        # panel municipal aunque esté en el radio de búsqueda.
        site = await db.get(Site, cam.site_id)
        if not site or not site.municipal_opt_in:
            continue
        try:
            cp = to_shape(cam.geom)
        except Exception:
            continue
        ev_ts = event.ts if event.ts.tzinfo else event.ts.replace(tzinfo=UTC)
        for st in states:
            if not _class_match(st.get("subject_cls"), event.objects):
                continue
            last_ts = datetime.fromisoformat(st["last_ts"])
            if last_ts.tzinfo is None:
                last_ts = last_ts.replace(tzinfo=UTC)
            dt = max((ev_ts - last_ts).total_seconds(), 0.1)
            dist = _haversine_m(
                st["last_lat"], st["last_lon"], cp.y, cp.x
            )
            speed = max(st["speed_mps"], settings.tracking_min_speed_mps)
            reachable = speed * dt + settings.tracking_margin_m
            if dist > reachable:
                continue
            bearing_prev = st.get("bearing")
            bearing_new = _bearing(
                st["last_lat"], st["last_lon"], cp.y, cp.x
            )
            dir_ok = (
                bearing_prev is None
                or dist < 50  # mismo sitio: el rumbo degenera
                or _angle_diff(bearing_new, bearing_prev) <= _CONE_HALF_DEG
            )
            score = (
                0.5
                + 0.3 * max(0.0, 1.0 - dist / reachable)
                + (0.2 if dir_ok else 0.0)
            )
            # T79: color dominante del bbox como boost débil — nunca
            # descarta solo por color (la ropa cambia de tono con la
            # luz y el bbox cubre más que la prenda), solo empuja o
            # frena el score dentro del espacio alcanzable.
            subj_color = st.get("subject_color")
            if subj_color and event.appearance:
                same_cls = [
                    a
                    for a in event.appearance
                    if not st.get("subject_cls")
                    or a.get("class") == st["subject_cls"]
                ]
                colors = {a.get("color") for a in same_cls if a.get("color")}
                if colors:
                    score += 0.15 if subj_color in colors else -0.10
            if score >= settings.tracking_match_max:
                db.add(
                    TrackPoint(
                        session_id=st["id"],
                        camera_id=cam.id,
                        event_id=event.id,
                        ts=event.ts,
                        geom=cam.geom,
                        confidence=int(score * 100),
                        auto=True,
                    )
                )
                # EMA de velocidad: el radio de búsqueda aprende si el
                # sujeto va a pie, en moto o en auto.
                inst = dist / dt
                st["speed_mps"] = round(0.6 * st["speed_mps"] + 0.4 * inst, 2)
                if dist >= 50:
                    st["bearing"] = bearing_new
                st["last_lat"], st["last_lon"], st["last_ts"] = (
                    cp.y,
                    cp.x,
                    ev_ts.isoformat(),
                )
                st["_new"] = True
                st["_last_cam_id"] = cam.id
                added += 1
            elif score >= settings.tracking_match_min:
                # Candidato sub-umbral: visible en la UI, no confirma ruta.
                try:
                    r = get_redis()
                    await r.lpush(
                        CAND_KEY.format(id=st["id"]),
                        json.dumps(
                            {
                                "camera_id": cam.id,
                                "event_id": event.id,
                                "ts": ev_ts.isoformat(),
                                "score": round(score, 2),
                            }
                        ),
                    )
                    await r.ltrim(CAND_KEY.format(id=st["id"]), 0, 19)
                except Exception as e:
                    log.debug("match_events: %s", e)
    # Persistir puntos + propagar estado derivado a la sesión en DB.
    changed = [st for st in states if st.pop("_new", False)]
    if not changed:
        return 0
    from app.domains.vigilancia.realtime import publish_incident

    for st in changed:
        session = await db.get(TrackingSession, st["id"])
        if session is None:
            continue
        last_cam_id = st.pop("_last_cam_id", None)
        cam = await db.get(Camera, last_cam_id) if last_cam_id else None
        session.last_cam_id = last_cam_id or session.last_cam_id
        session.last_point_ts = datetime.fromisoformat(st["last_ts"])
        session.last_geom = cam.geom if cam else session.last_geom
        session.speed_mps = st["speed_mps"]
        session.mode = _mode_of(st["speed_mps"])
        attrs = dict(session.subject_attrs or {})
        if st.get("bearing") is not None:
            attrs["_bearing"] = st["bearing"]
        session.subject_attrs = attrs
        # El corredor sugerido excluye las cámaras ya visitadas de la
        # sesión — sugerir la cámara que acaba de verlo no ayuda.
        seen_ids = set(
            (
                await db.execute(
                    select(TrackPoint.camera_id).where(
                        TrackPoint.session_id == session.id
                    )
                )
            ).scalars()
        )
        session.suggested_cams = await _suggest_cameras(
            db,
            st["last_lat"],
            st["last_lon"],
            st.get("bearing"),
            st["speed_mps"],
            seen_ids,
        )
        await _cache_state(session)
        await publish_incident(
            {
                "type": "tracking.point",
                "session_id": session.id,
                "incident_id": session.incident_id,
                "camera_id": session.last_cam_id,
                "mode": session.mode,
                "speed_mps": session.speed_mps,
                "suggested_cams": session.suggested_cams,
                "ts": session.last_point_ts.isoformat(),
            }
        )
    await db.commit()
    return added
