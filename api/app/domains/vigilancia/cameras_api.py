"""Ciclo de vida de cámaras: registro, bulk, live, rules, test.

Extraído de router.py (split por dominio).
"""

import asyncio
import ipaddress
import logging
import re
import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import (
    require_user,
)
from app.core.device_auth import hash_device_key
from app.core.storage import get_storage
from app.database import get_db
from app.domains.vigilancia.helpers import (
    _camera_out,
    _owned_camera,
    _point,
    _strip_url_credentials,
    caps_channel,
    live_capture_age,
)
from app.domains.vigilancia.models import (
    Agent,
    AuditLog,
    Camera,
    CameraRule,
    Event,
    Site,
    TrackPoint,
)
from app.domains.vigilancia.schemas import (
    CameraBulkIn,
    CameraPatchIn,
    CameraRegisterIn,
    MobileCameraRegisterIn,
)

log = logging.getLogger(__name__)

router = APIRouter()


@router.post("/cameras/")
async def register_camera(
    body: CameraRegisterIn,
    site_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Registra una cámara bajo un sitio del usuario (R3 spec)."""
    site = await db.get(Site, site_id)
    if not site or site.owner_user_id != str(claims["sub"]):
        raise HTTPException(404, "sitio no encontrado")
    # Las credenciales embebidas en stream_url no se persisten;
    # viven en el agente en sitio (R11 spec).
    cam = Camera(
        site_id=site.id,
        name=body.name,
        brand=body.brand,
        model=body.model,
        stream_main=_strip_url_credentials(body.stream_url),
        zone_hint=body.zone_hint,
        has_audio=body.has_audio,
        geom=_point(body.lon, body.lat) or site.geom,
        azimuth_deg=body.azimuth_deg,
        fov_deg=body.fov_deg,
        coverage_m=body.coverage_m,
        altitude_m=body.altitude_m,
    )
    db.add(cam)
    await db.commit()
    return {"id": cam.id, "name": cam.name, "status": cam.status}

@router.post("/cameras/bulk/")
async def register_cameras_bulk(
    body: CameraBulkIn,
    site_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Registra N cámaras de un sitio de una vez — el canal XVR
    activo que detecta el agente no debería costar N requests (T68)."""
    site = await db.get(Site, site_id)
    if not site or site.owner_user_id != str(claims["sub"]):
        raise HTTPException(404, "sitio no encontrado")
    # Dedup por IP+canal: el registro masivo de discovery puede correr
    # sobre dispositivos que ya son cámaras del sitio (misma IP y canal
    # en zone_hint o en el host del stream). Saltarlos evita filas
    # gemelas sin agente. 'removed' queda fuera: una cámara borrada
    # libera su IP+canal para volver a registrarla.
    existing = (
        await db.execute(
            select(Camera.zone_hint, Camera.stream_main, Camera.caps).where(
                Camera.site_id == site.id, Camera.status != "removed"
            )
        )
    ).all()
    # Dedup por IP+canal: un XVR de 16 canales registra 16 cámaras con
    # la misma IP — solo se salta el ítem cuyo canal ya existe.
    known: dict[str, set[int]] = {}
    for zh, sm, caps in existing:
        ch = caps_channel(caps)
        for src in (zh, sm):
            if src:
                for ip in re.findall(r"\d+\.\d+\.\d+\.\d+", src):
                    known.setdefault(ip, set()).add(ch)
    created, skipped = [], []
    for item in body.items:
        ip_src = f"{item.zone_hint or ''} {item.stream_url or ''}"
        ips = re.findall(r"\d+\.\d+\.\d+\.\d+", ip_src)
        ch = item.channel or 1
        # known se actualiza por ítem: dos cámaras con la misma IP y
        # canal en UN request creaban duplicados (el dedup solo miraba
        # la DB).
        if ips and all(ch in known.get(ip, ()) for ip in ips):
            skipped.append({"name": item.name, "reason": "ip+canal ya registrado"})
            continue
        for ip in ips:
            known.setdefault(ip, set()).add(ch)
        cam = Camera(
            site_id=site.id,
            name=item.name,
            brand=item.brand,
            model=item.model,
            stream_main=_strip_url_credentials(item.stream_url),
            zone_hint=item.zone_hint,
            has_audio=item.has_audio,
            caps={"channel": item.channel} if item.channel else None,
            geom=_point(item.lon, item.lat) or site.geom,
            azimuth_deg=item.azimuth_deg,
            fov_deg=item.fov_deg,
            coverage_m=item.coverage_m,
            altitude_m=item.altitude_m,
        )
        db.add(cam)
        created.append(cam)
    await db.commit()
    return {
        "created": [{"id": c.id, "name": c.name, "status": c.status} for c in created],
        "skipped": skipped,
    }

@router.get("/cameras/")
async def list_cameras(
    status: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> list[dict]:
    q = (
        select(Camera)
        .join(Site, Camera.site_id == Site.id)
        .where(Site.owner_user_id == str(claims["sub"]))
    )
    if status:
        q = q.where(Camera.status.in_(status.split(",")))
    else:
        # 'removed' = soft-delete con evidencia conservada — no vuelve
        # al inventario salvo que se pida explícita.
        q = q.where(Camera.status != "removed")
    rows = (await db.execute(q)).scalars().all()
    return [_camera_out(c) for c in rows]

@router.post("/cameras/{camera_id}/push-token/")
async def generate_push_token(
    camera_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Genera (o rota) el token push de una cámara propia — tier zero-edge.

    El token se devuelve UNA sola vez en claro; solo se persiste su hash.
    La cámara queda en modo config-only (sin agente) al usar este token.
    """
    cam = await db.get(Camera, camera_id)
    site = await db.get(Site, cam.site_id) if cam else None
    if not cam or not site or site.owner_user_id != str(claims["sub"]):
        raise HTTPException(404, "cámara no encontrada")
    token = secrets.token_urlsafe(32)
    cam.push_token_hash = hash_device_key(token)
    await db.commit()
    return {
        "camera_id": cam.id,
        "push_url": f"/vigilancia/ingest/push/?camera_id={cam.id}&token={token}",
        "note": "guarda esta URL — el token no se muestra de nuevo",
    }

@router.get("/cameras/{camera_id}/live/")
async def my_camera_live(
    camera_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> Response:
    """Live-frame de la propia cámara (ciudadano) — mismo binario que
    el endpoint staff, gated por propiedad del sitio. Audit-on-read
    igual que cualquier acceso a imagen (N7)."""
    cam = await db.get(Camera, camera_id)
    if not cam:
        raise HTTPException(404, "cámara no encontrada")
    site = await db.get(Site, cam.site_id)
    if not site or site.owner_user_id != str(claims["sub"]):
        raise HTTPException(403, "la cámara no es de tu sitio")
    from app.domains.vigilancia.live_stream import require_clear_live_allowed

    require_clear_live_allowed(site)
    actor = str(claims["sub"])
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
        headers={"Cache-Control": "no-store", "X-Frame-Age-S": str(age_s)},
    )


@router.get("/cameras/{camera_id}/live-stream/")
async def my_camera_live_stream(
    camera_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
):
    """T23: stream MJPEG continuo de la propia cámara (edge→Redis).
    Mismo gate de propiedad + audit-on-read que el live-frame."""
    from app.domains.vigilancia.live_stream import (
        require_clear_live_allowed,
        stream_response,
    )

    cam = await db.get(Camera, camera_id)
    if not cam:
        raise HTTPException(404, "cámara no encontrada")
    site = await db.get(Site, cam.site_id)
    if not site or site.owner_user_id != str(claims["sub"]):
        raise HTTPException(403, "la cámara no es de tu sitio")
    require_clear_live_allowed(site)
    db.add(
        AuditLog(
            actor_user_id=str(claims["sub"]),
            action="live_view_stream",
            resource="camera",
            resource_id=str(camera_id),
            detail={},
        )
    )
    await db.commit()
    return stream_response(cam.id)

@router.post("/cameras/test-connection/")
async def test_connection(
    body: dict | None = None,
    stream_url: str | None = Query(None, max_length=500),
    _=Depends(require_user),
) -> dict:
    """Valida la URL de stream. Para hosts públicos hace probe TCP al
    puerto; para hosts privados (RFC1918) devuelve `reachable: null` —
    esa verificación solo la puede ejecutar el agente en la LAN."""
    url = (body or {}).get("stream_url") or stream_url or ""
    if not url.startswith(("rtsp://", "onvif://", "http://", "https://")):
        return {"stream_url": url, "reachable": False, "error": "esquema inválido"}

    from urllib.parse import urlparse

    parsed = urlparse(url)
    host = parsed.hostname or ""
    port = parsed.port or (554 if parsed.scheme == "rtsp" else 80)
    out: dict = {"stream_url": url, "host": host, "port": port}

    try:
        ip = ipaddress.ip_address(host)
        is_private = ip.is_private or ip.is_loopback or ip.is_link_local
    except ValueError:
        # Hostname (no IP literal): puede resolver a privada — el edge decide.
        is_private = not host.endswith((".com", ".net", ".org", ".io", ".ddns.net"))

    if is_private:
        out["reachable"] = None
        out["note"] = "host privado — la prueba la ejecuta el agente en la LAN"
        return out

    try:
        _r, _w = await asyncio.wait_for(asyncio.open_connection(host, port), 3)
        _w.close()
        await _w.wait_closed()
        out["reachable"] = True
    except (TimeoutError, OSError) as e:
        out["reachable"] = False
        out["error"] = str(e)[:200]
    return out

@router.post("/cameras/register/")
async def register_camera_mobile(
    body: MobileCameraRegisterIn,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Registro desde la app móvil (wizard). Si el ciudadano no tiene sitio
    aún, se crea uno implícito con las coords de la cámara (R3, R20)."""
    sub = str(claims["sub"])
    site = (
        await db.execute(select(Site).where(Site.owner_user_id == sub).limit(1))
    ).scalar_one_or_none()
    lat, lon = body.latitude, body.longitude
    if not site:
        site = Site(
            owner_user_id=sub,
            name=body.site_name or "Mi propiedad",
            type="home",
            geom=_point(lon, lat),
            district_code=body.district_code,
        )
        db.add(site)
        await db.flush()
    meta = body.metadata or {}
    caps = dict(meta)
    if body.detection_sensitivity is not None:
        caps["detection_sensitivity"] = body.detection_sensitivity
    cam = Camera(
        site_id=site.id,
        name=body.name or "Cámara",
        brand=meta.get("marca") or body.brand,
        model=meta.get("modelo") or body.model,
        stream_main=_strip_url_credentials(body.stream_url),
        has_audio=bool(body.audio_enabled or body.has_audio),
        geom=_point(lon, lat) or site.geom,
        caps=caps or None,
    )
    db.add(cam)
    await db.commit()
    return _camera_out(cam)

_HOST_RE = re.compile(r"(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})")


def _camera_host(cam: Camera) -> str | None:
    """IP/host del dispositivo de la cámara: stream_main sin creds,
    zone_hint (el bulk del discovery guarda la IP ahí) o el nombre
    («generic_rtsp 192.168.18.30 ch5» del piloto)."""
    for raw in (cam.stream_main, cam.stream_sub):
        if raw:
            m = re.search(r"://(?:[^@/]+@)?(\d{1,3}(?:\.\d{1,3}){3})", raw)
            if m:
                return m.group(1)
    for raw in (cam.zone_hint, cam.name):
        if raw:
            m = _HOST_RE.search(raw)
            if m:
                return m.group(1)
    return None


def _frame_age_s(timestamp: str | None) -> int | None:
    """Edad del último frame en segundos — sin el cap de 30s de
    live_capture_age (aquí la edad ES el diagnóstico)."""
    if not timestamp:
        return None
    try:
        age = (datetime.now(UTC) - datetime.fromisoformat(timestamp)).total_seconds()
    except (TypeError, ValueError, OverflowError):
        return None
    return max(0, int(age))


# Frame más viejo que esto con edge vivo = gap de publicación. El edge
# escala su intervalo x6 con 131 cámaras (~18s) + backoff de captura —
# 90s es ~5 intervalos escalados, holgado para no acusar en falso.
_STALE_FRAME_S = 90
_AGENT_ONLINE_S = 300


@router.get("/cameras/live-health/")
async def live_health(
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Diagnóstico por cámara para /en-vivo (issue #207).

    Combina tres señales que ya existían pero nadie juntaba:
    - llegada real de frames (caps.live_frame_at por cámara)
    - estado de señal del watchdog (camera.status)
    - salud de loops reportada por el edge en el heartbeat
      (agent.caps.telemetry.edge_health — adapters flapping por XVR
      y rachas de fallo de frame con causa capture/upload)

    Así la UI distingue «cámara caída» de «grabador inestable» de
    «el edge no publica esta cámara» — antes todo era el mismo
    "sin frame" mudo.
    """
    sub = str(claims["sub"])
    sites = (
        (await db.execute(select(Site).where(Site.owner_user_id == sub)))
        .scalars().all()
    )
    protected_site_ids = {site.id for site in sites if site.evidence_pubkey}
    site_ids = [s.id for s in sites]
    if not site_ids:
        return {"agents": [], "cameras": []}
    agents = (
        (await db.execute(select(Agent).where(Agent.site_id.in_(site_ids))))
        .scalars().all()
    )
    cameras = (
        (await db.execute(
            select(Camera).where(
                Camera.site_id.in_(site_ids),
                Camera.status != "removed",
            )
        ))
        .scalars().all()
    )

    now = datetime.now(UTC)
    agents_out = []
    health_by_site: dict[int, dict] = {}
    online_by_site: dict[int, bool] = {}
    for ag in agents:
        online = bool(
            ag.last_seen_at
            and (now - ag.last_seen_at).total_seconds() < _AGENT_ONLINE_S
        )
        agents_out.append({
            "id": ag.id,
            "site_id": ag.site_id,
            "online": online,
            "last_seen_at": ag.last_seen_at.isoformat() if ag.last_seen_at else None,
        })
        online_by_site[ag.site_id] = online_by_site.get(ag.site_id, False) or online
        eh = ((ag.caps or {}).get("telemetry") or {}).get("edge_health") or {}
        # El reporte más reciente gana si hay varios agentes por sitio.
        if eh and ag.site_id not in health_by_site:
            health_by_site[ag.site_id] = eh

    out = []
    for cam in cameras:
        caps = cam.caps or {}
        age = _frame_age_s(caps.get("live_frame_at"))
        host = _camera_host(cam)
        eh = health_by_site.get(cam.site_id) or {}
        loops = (eh.get("loops") or {}).get("detail") or []
        host_state = "unknown"
        for entry in loops:
            # "DahuaAdapter:192.168.18.32" → la IP tras el ':'
            name = entry.get("name") or ""
            lip = name.rsplit(":", 1)[-1] if ":" in name else ""
            if host and lip == host:
                host_state = entry.get("state") or "unknown"
                break
        frame_fail = (eh.get("frames") or {}).get(str(cam.id)) or {}
        online = online_by_site.get(cam.site_id, False)

        if cam.site_id in protected_site_ids:
            diagnosis = "e2e_protected"
        elif not online:
            diagnosis = "edge_offline"
        elif cam.status == "offline":
            diagnosis = "camera_down"
        elif host_state == "flapping":
            diagnosis = "xvr_unstable"
        elif frame_fail.get("err") == "capture":
            diagnosis = "capture_failing"
        elif frame_fail.get("err") == "upload":
            diagnosis = "upload_failing"
        elif age is None and not caps.get("live_frame_at"):
            diagnosis = "no_frame"
        elif age is not None and age > _STALE_FRAME_S:
            diagnosis = "stale"
        elif age is None:
            diagnosis = "stale"  # frame_at existe pero no parsea — tratar como viejo
        else:
            diagnosis = "ok"

        out.append({
            "id": cam.id,
            "site_id": cam.site_id,
            "status": cam.status,
            "host": host,
            "host_state": host_state,
            "frame_age_s": age,
            "frame_streak": frame_fail.get("streak") or 0,
            "diagnosis": diagnosis,
        })

    return {"agents": agents_out, "cameras": out}


@router.get("/cameras/{camera_id}/")
async def camera_detail(
    camera_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    cam = await _owned_camera(db, camera_id, claims)
    return _camera_out(cam)

@router.patch("/cameras/{camera_id}/")
async def update_camera(
    camera_id: int,
    body: CameraPatchIn,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    cam = await _owned_camera(db, camera_id, claims)
    if body.assist_reports is not None:
        await db.refresh(cam, with_for_update={"key_share": True})
    was_participating = cam.assist_reports
    for field in (
        "name",
        "zone_hint",
        "is_public",
        "assist_reports",
        "azimuth_deg",
        "fov_deg",
        "coverage_m",
        "altitude_m",
    ):
        v = getattr(body, field)
        if v is not None:
            setattr(cam, field, v)
    if body.stream_main is not None:
        cam.stream_main = _strip_url_credentials(body.stream_main)
    if body.metadata is not None or body.detection_sensitivity is not None:
        caps = dict(cam.caps or {})
        if body.metadata:
            caps.update(body.metadata)
        if body.detection_sensitivity is not None:
            caps["detection_sensitivity"] = body.detection_sensitivity
        cam.caps = caps
    if body.latitude is not None and body.longitude is not None:
        cam.geom = _point(body.longitude, body.latitude)
    participation_disabled = body.assist_reports is False
    participation_enabled = body.assist_reports is True and not was_participating
    if participation_disabled or participation_enabled:
        from app.domains.vigilancia.requests_api import revoke_camera_retro_requests

        count = await revoke_camera_retro_requests(db, cam.id)
        if count or (participation_disabled and was_participating):
            db.add(
                AuditLog(
                    actor_user_id=str(claims["sub"])[:64],
                    action="evidence_participation_revoked",
                    resource="camera",
                    resource_id=str(cam.id),
                    detail={"targets": count},
                )
            )
    await db.commit()
    return _camera_out(cam)

@router.delete("/cameras/{camera_id}/", status_code=204)
async def delete_camera(
    camera_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> None:
    cam = await _owned_camera(db, camera_id, claims)
    # Los FK de events/track_points/incidents no tienen cascade: una
    # cámara con evidencia firmada es parte de la cadena de custodia.
    # Se retira del inventario ('removed') pero la evidencia sobrevive;
    # sin evidencia el borrado físico es seguro (reglas no son prueba).
    has_evidence = (
        await db.execute(
            select(Event.id).where(Event.camera_id == cam.id).limit(1)
        )
    ).first() or (
        await db.execute(
            select(TrackPoint.id).where(TrackPoint.camera_id == cam.id).limit(1)
        )
    ).first()
    if has_evidence:
        cam.status = "removed"
        caps = dict(cam.caps or {})
        caps["removed_at"] = datetime.now(UTC).isoformat()
        cam.caps = caps
    else:
        await db.execute(
            delete(CameraRule).where(CameraRule.camera_id == cam.id)
        )
        await db.delete(cam)
    await db.commit()

@router.post("/cameras/{camera_id}/activate/")
async def activate_camera(
    camera_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    cam = await _owned_camera(db, camera_id, claims)
    cam.status = "active"
    await db.commit()
    return {"id": cam.id, "status": cam.status}

@router.post("/cameras/{camera_id}/deactivate/")
async def deactivate_camera(
    camera_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    cam = await _owned_camera(db, camera_id, claims)
    cam.status = "inactive"
    await db.commit()
    return {"id": cam.id, "status": cam.status}

@router.get("/cameras/{camera_id}/rules/")
async def list_rules(
    camera_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> list[dict]:
    cam = await _owned_camera(db, camera_id, claims)
    rows = (
        (await db.execute(select(CameraRule).where(CameraRule.camera_id == cam.id)))
        .scalars()
        .all()
    )
    return [
        {"id": r.id, "kind": r.kind, "config": r.config, "enabled": r.enabled}
        for r in rows
    ]

@router.post("/cameras/{camera_id}/rules/")
async def create_rule(
    camera_id: int,
    body: dict,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Regla de detección por cámara (zone|line_cross|dwell|schedule|audio|classes)."""
    cam = await _owned_camera(db, camera_id, claims)
    kind = body.get("kind", "zone")
    allowed = {"zone", "line_cross", "dwell", "schedule", "audio", "classes"}
    if kind not in allowed:
        raise HTTPException(
            422, f"kind inválido: {kind!r} (permitidos: {sorted(allowed)})"
        )
    rule = CameraRule(
        camera_id=cam.id,
        kind=kind,
        config=body.get("config") or {},
        enabled=body.get("enabled", True),
    )
    db.add(rule)
    await db.commit()
    return {"id": rule.id, "kind": rule.kind, "enabled": rule.enabled}

@router.delete("/cameras/{camera_id}/rules/{rule_id}/", status_code=204)
async def delete_rule(
    camera_id: int,
    rule_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> None:
    cam = await _owned_camera(db, camera_id, claims)
    rule = await db.get(CameraRule, rule_id)
    if not rule or rule.camera_id != cam.id:
        raise HTTPException(404, "regla no encontrada")
    await db.delete(rule)
    await db.commit()
