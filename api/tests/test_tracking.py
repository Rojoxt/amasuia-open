"""Tests del motor de tracking federado por atributos (T20).

La sesión manual ya existía; esto prueba que el matcher convierte
eventos entrantes en TrackPoints, que la zona alcanzable descarta lo
imposible, que la familia vehicular matchea, que el TTL cierra la
sesión y que el doble opt-in se mantiene (cámaras privadas jamás
aportan puntos)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.main import app

ADMIN = {"X-Admin-API-Key": "dev-admin-key-amasuia-local-32chars"}
INGEST = "dev-ingest-key-amasuia-local-32ch"


async def _rig(citizen, *, lat=-12.05, lon=-77.04, opt_in=True, district="150106"):
    """Sitio + agente + cámara en una posición dada."""
    r = await citizen.post(
        "/vigilancia/sites/",
        json={
            "name": "Sitio tracking",
            "lat": lat,
            "lon": lon,
            "district_code": district,
            "municipal_opt_in": opt_in,
        },
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    device_key = r.json()["device_key"]
    r = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={"name": "Cam", "brand": "dahua", "lat": lat, "lon": lon},
    )
    return (
        site_id,
        r.json()["id"],
        {"X-Ingest-Key": INGEST, "X-Device-Key": device_key},
    )


async def _ingest(client, edge, camera_id, *, ts=None, objects=None, source="ivs"):
    r = await client.post(
        "/vigilancia/ingest/events/",
        headers=edge,
        json={
            "events": [
                {
                    "camera_id": camera_id,
                    "ts": (ts or datetime.now(UTC)).isoformat(),
                    "source": source,
                    "objects": objects,
                }
            ]
        },
    )
    assert r.status_code == 200
    return r


async def _incident_of(db, camera_id):
    from app.domains.vigilancia.models import Event, Incident, IncidentEvent

    ev = (
        await db.execute(
            select(Event)
            .where(Event.camera_id == camera_id)
            .order_by(Event.id.desc())
            .limit(1)
        )
    ).scalar_one()
    inc_id = (
        await db.execute(
            select(IncidentEvent.incident_id).where(IncidentEvent.event_id == ev.id)
        )
    ).scalar_one()
    return await db.get(Incident, inc_id)


def _scope(actor="police-1", districts=frozenset({"150106", "150132"})):
    from app.core.auth import StaffScope, police_scope, staff_scope

    s = StaffScope(actor, districts)
    app.dependency_overrides[staff_scope] = lambda: s
    app.dependency_overrides[police_scope] = lambda: s


def _unscope():
    from app.core.auth import police_scope, staff_scope

    app.dependency_overrides.pop(staff_scope, None)
    app.dependency_overrides.pop(police_scope, None)


async def test_track_point_automatico_por_clase_y_zona(citizen, db):
    """Evento de clase coincidente dentro de la zona alcanzable →
    TrackPoint auto + estado derivado en la sesión."""
    from app.domains.vigilancia.models import TrackingSession, TrackPoint

    try:
        _scope()
        _, cam1, edge1 = await _rig(citizen, lat=-12.0500, lon=-77.0400)
        _, cam2, edge2 = await _rig(citizen, lat=-12.0520, lon=-77.0410)
        await _ingest(citizen, edge1, cam1, objects=[{"class": "person", "score": 0.9}])
        inc = await _incident_of(db, cam1)
        r = await citizen.post(
            f"/vigilancia/staff/incidents/{inc.id}/track/",
            json={"subject_attrs": {"class": "person", "last_cam_id": cam1}},
            headers=ADMIN,
        )
        assert r.status_code == 200
        sid = r.json()["session_id"]
        # ~150 m en ~60 s — alcanzable a pie (2 m/s → 120 m + 200 margen).
        await _ingest(
            citizen,
            edge2,
            cam2,
            ts=datetime.now(UTC) + timedelta(seconds=60),
            objects=[{"class": "person", "score": 0.8}],
        )
        pts = (
            (await db.execute(select(TrackPoint).where(TrackPoint.session_id == sid)))
            .scalars()
            .all()
        )
        assert len(pts) == 1 and pts[0].camera_id == cam2 and pts[0].auto
        s = await db.get(TrackingSession, sid)
        assert s.last_cam_id == cam2 and s.mode in ("foot", "moto", "auto")
        assert s.speed_mps and s.suggested_cams is not None
        # El serializer expone el estado vivo al operador.
        r = await citizen.get(
            f"/vigilancia/incidents/{inc.id}/tracking/", headers=ADMIN
        )
        ses = r.json()["sessions"][0]
        assert ses["reachable_radius_m"] > 0
        assert ses["points"][0]["event_id"] is not None
    finally:
        _unscope()


async def test_evento_fuera_de_zona_no_matchea(citizen, db):
    """A 30 km no se llega a pie en 60 s — no hay punto."""
    from app.domains.vigilancia.models import TrackPoint

    try:
        _scope()
        _, cam1, edge1 = await _rig(citizen, lat=-12.05, lon=-77.04)
        _, cam_far, edge_far = await _rig(
            citizen, lat=-12.50, lon=-76.80, district="150106"
        )
        await _ingest(citizen, edge1, cam1, objects=[{"class": "person", "score": 0.9}])
        inc = await _incident_of(db, cam1)
        r = await citizen.post(
            f"/vigilancia/staff/incidents/{inc.id}/track/",
            json={"subject_attrs": {"class": "person", "last_cam_id": cam1}},
            headers=ADMIN,
        )
        sid = r.json()["session_id"]
        await _ingest(
            citizen,
            edge_far,
            cam_far,
            ts=datetime.now(UTC) + timedelta(seconds=60),
            objects=[{"class": "person", "score": 0.8}],
        )
        pts = (
            (await db.execute(select(TrackPoint).where(TrackPoint.session_id == sid)))
            .scalars()
            .all()
        )
        assert pts == []
    finally:
        _unscope()


async def test_clase_distinta_y_familia_vehicular(citizen, db):
    """subject=person no matchea 'car'; subject=vehicle sí matchea
    'truck' (familia COCO)."""
    from app.domains.vigilancia.models import TrackPoint

    try:
        _scope()
        _, cam1, edge1 = await _rig(citizen, lat=-12.05, lon=-77.04)
        _, cam2, edge2 = await _rig(citizen, lat=-12.052, lon=-77.041)
        await _ingest(citizen, edge1, cam1, objects=[{"class": "person", "score": 0.9}])
        inc = await _incident_of(db, cam1)
        r = await citizen.post(
            f"/vigilancia/staff/incidents/{inc.id}/track/",
            json={"subject_attrs": {"class": "person", "last_cam_id": cam1}},
            headers=ADMIN,
        )
        sid = r.json()["session_id"]
        await _ingest(
            citizen,
            edge2,
            cam2,
            ts=datetime.now(UTC) + timedelta(seconds=30),
            objects=[{"class": "car", "score": 0.9}],
        )
        assert (
            await db.execute(select(TrackPoint).where(TrackPoint.session_id == sid))
        ).scalars().all() == []
        # Redefinir como vehículo → truck matchea.
        from app.domains.vigilancia.models import TrackingSession

        s = await db.get(TrackingSession, sid)
        s.subject_attrs = {**s.subject_attrs, "class": "vehicle"}
        await db.commit()
        from app.domains.vigilancia import tracking as tr

        await tr._cache_state(s)
        await _ingest(
            citizen,
            edge2,
            cam2,
            ts=datetime.now(UTC) + timedelta(seconds=60),
            objects=[{"class": "truck", "score": 0.9}],
        )
        pts = (
            (await db.execute(select(TrackPoint).where(TrackPoint.session_id == sid)))
            .scalars()
            .all()
        )
        assert len(pts) == 1
    finally:
        _unscope()


async def test_sweep_ttl_pierde_sesion_y_reabre_incidente(citizen, db, monkeypatch):
    """Sin punto nuevo en tracking_lost_ttl_s → 'lost' + incidente
    de vuelta a 'open'."""
    from app.config import settings
    from app.domains.vigilancia.models import TrackingSession
    from app.worker import sweep_tracking

    try:
        _scope()
        monkeypatch.setattr(settings, "tracking_lost_ttl_s", 60)
        _, cam1, edge1 = await _rig(citizen)
        await _ingest(citizen, edge1, cam1, objects=[{"class": "person", "score": 0.9}])
        inc = await _incident_of(db, cam1)
        r = await citizen.post(
            f"/vigilancia/staff/incidents/{inc.id}/track/",
            json={"subject_attrs": {"class": "person"}},
            headers=ADMIN,
        )
        sid = r.json()["session_id"]
        # Envejecer la sesión artificialmente.
        s = await db.get(TrackingSession, sid)
        s.last_point_ts = datetime.now(UTC) - timedelta(seconds=120)
        await db.commit()
        assert await sweep_tracking() == 1
        await db.refresh(s)
        await db.refresh(inc)
        assert s.status == "lost" and s.ended_at
        assert inc.status == "open"
    finally:
        _unscope()


async def test_camara_privada_no_aporta_puntos(citizen, db):
    """La cámara de un sitio sin municipal_opt_in no se matchea
    aunque esté en el radio — la federación no la expone."""
    from app.domains.vigilancia.models import TrackPoint

    try:
        _scope()
        _, cam1, edge1 = await _rig(citizen, lat=-12.05, lon=-77.04)
        _, cam_priv, edge_priv = await _rig(
            citizen, lat=-12.0505, lon=-77.0402, opt_in=False
        )
        await _ingest(citizen, edge1, cam1, objects=[{"class": "person", "score": 0.9}])
        inc = await _incident_of(db, cam1)
        r = await citizen.post(
            f"/vigilancia/staff/incidents/{inc.id}/track/",
            json={"subject_attrs": {"class": "person", "last_cam_id": cam1}},
            headers=ADMIN,
        )
        sid = r.json()["session_id"]
        await _ingest(
            citizen,
            edge_priv,
            cam_priv,
            ts=datetime.now(UTC) + timedelta(seconds=60),
            objects=[{"class": "person", "score": 0.95}],
        )
        assert (
            await db.execute(select(TrackPoint).where(TrackPoint.session_id == sid))
        ).scalars().all() == []
    finally:
        _unscope()


async def test_autoridad_fuera_de_distrito_no_trackea(citizen, db):
    """Un serenazgo de otro distrito no puede iniciar tracking del
    incidente (404 — ni siquiera se confirma que existe)."""
    try:
        _scope(districts=frozenset({"150108"}))  # Chorrillos, no El Agustino
        _, cam1, edge1 = await _rig(citizen, district="150106")
        await _ingest(citizen, edge1, cam1, objects=[{"class": "person", "score": 0.9}])
        inc = await _incident_of(db, cam1)
        r = await citizen.post(
            f"/vigilancia/staff/incidents/{inc.id}/track/",
            json={"subject_attrs": {"class": "person"}},
            headers=ADMIN,
        )
        assert r.status_code == 404
    finally:
        _unscope()


# ---------------- T79/T80: apariencia + multi-sujeto -------------------


def _jpeg(color: tuple[int, int, int]) -> bytes:
    """JPEG sólido generado en test — el color dominante es trivial."""
    import io as _io

    from PIL import Image

    buf = _io.BytesIO()
    Image.new("RGB", (40, 40), color).save(buf, "JPEG")
    return buf.getvalue()


async def test_dominant_color_palette():
    """T79: el color dominante del bbox cae en la paleta gruesa."""
    from app.core import imaging

    assert imaging.dominant_color(_jpeg((220, 30, 30))) == "rojo"
    assert imaging.dominant_color(_jpeg((30, 30, 30))) == "negro"
    assert imaging.dominant_color(_jpeg((50, 90, 200))) == "azul"
    # mitad roja / mitad azul → bbox de la mitad roja da rojo
    import io as _io

    from PIL import Image

    img = Image.new("RGB", (40, 20), (50, 90, 200))
    for x in range(20, 40):
        for y in range(20):
            img.putpixel((x, y), (220, 30, 30))
    buf = _io.BytesIO()
    img.save(buf, "JPEG")
    assert imaging.dominant_color(buf.getvalue(), [0.5, 0, 1, 1]) == "rojo"
    assert imaging.dominant_color(buf.getvalue(), [0, 0, 0.5, 1]) == "azul"


async def test_ingest_llena_appearance(citizen, db):
    """Evento con snapshot + bbox → appearance [{class,color}] en la fila."""
    import base64

    _, cam, edge = await _rig(citizen)
    r = await citizen.post(
        "/vigilancia/ingest/events/",
        headers=edge,
        json={
            "events": [
                {
                    "camera_id": cam,
                    "ts": datetime.now(UTC).isoformat(),
                    "source": "ivs",
                    "objects": [
                        {
                            "class": "person",
                            "score": 0.9,
                            "bbox": [0, 0, 1, 1],
                        }
                    ],
                    "snapshot_b64": base64.b64encode(
                        _jpeg((220, 30, 30))
                    ).decode(),
                }
            ]
        },
    )
    assert r.status_code == 200
    from app.domains.vigilancia.models import Event

    ev = (
        await db.execute(select(Event).order_by(Event.id.desc()).limit(1))
    ).scalar_one()
    assert ev.appearance == [{"class": "person", "color": "rojo"}]


async def test_color_boost_convierte_candidato_en_punto(citizen, db, monkeypatch):
    """T79: con umbral alto, un evento sin color no matchea y el mismo
    evento con color coincidente sí (el boost cruza el umbral)."""
    from app.config import settings
    from app.domains.vigilancia import tracking as tr
    from app.domains.vigilancia.models import (
        Camera,
        Event,
        TrackPoint,
    )

    monkeypatch.setattr(settings, "tracking_match_max", 0.9)
    try:
        _scope()
        _, cam1, edge1 = await _rig(citizen, lat=-12.0500, lon=-77.0400)
        _, cam2, edge2 = await _rig(citizen, lat=-12.0520, lon=-77.0410)
        await _ingest(citizen, edge1, cam1, objects=[{"class": "person", "score": 0.9}])
        inc = await _incident_of(db, cam1)
        r = await citizen.post(
            f"/vigilancia/staff/incidents/{inc.id}/track/",
            json={
                "subject_attrs": {
                    "class": "person",
                    "color": "rojo",
                    "last_cam_id": cam1,
                }
            },
            headers=ADMIN,
        )
        sid = r.json()["session_id"]
        # Evento cercano sin apariencia → score < 1.0 → sin punto.
        await _ingest(
            citizen,
            edge2,
            cam2,
            ts=datetime.now(UTC) + timedelta(seconds=60),
            objects=[{"class": "person", "score": 0.8}],
        )
        pts = (
            (await db.execute(select(TrackPoint).where(TrackPoint.session_id == sid)))
            .scalars()
            .all()
        )
        assert len(pts) == 0
        # Mismo evento pero con apariencia coincidente → +0.15 → punto.
        ev = (
            await db.execute(select(Event).order_by(Event.id.desc()).limit(1))
        ).scalar_one()
        ev.appearance = [{"class": "person", "color": "rojo"}]
        await db.commit()
        cam = await db.get(Camera, cam2)
        n = await tr.match_events(db, [(ev, cam)])
        assert n == 1
    finally:
        _unscope()


async def test_multi_sujeto_no_cierra_incidente(citizen, db):
    """T80: con 2 sesiones activas del mismo incidente, 'lost' de una
    mantiene el incidente en tracking; 'resolve' de la última lo cierra."""
    from app.domains.vigilancia.models import TrackingSession

    try:
        _scope()
        _, cam1, edge1 = await _rig(citizen)
        await _ingest(citizen, edge1, cam1, objects=[{"class": "person", "score": 0.9}])
        inc = await _incident_of(db, cam1)
        sids = []
        for color in ("rojo", "azul"):
            r = await citizen.post(
                f"/vigilancia/staff/incidents/{inc.id}/track/",
                json={"subject_attrs": {"class": "person", "color": color}},
                headers=ADMIN,
            )
            assert r.status_code == 200
            sids.append(r.json()["session_id"])
        # Pierdo el sujeto 1 — queda el 2 activo → incidente sigue tracking.
        r = await citizen.post(
            f"/vigilancia/staff/tracking/{sids[0]}/lost/", headers=ADMIN
        )
        assert r.status_code == 200
        await db.refresh(inc)
        assert inc.status == "tracking"
        # Resuelvo el sujeto 2 — era la última → incidente resolved.
        r = await citizen.post(
            f"/vigilancia/staff/tracking/{sids[1]}/resolve/", headers=ADMIN
        )
        assert r.status_code == 200
        await db.refresh(inc)
        assert inc.status == "resolved"
        s = await db.get(TrackingSession, sids[0])
        assert s.status == "lost"
    finally:
        _unscope()
