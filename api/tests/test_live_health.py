"""Diagnóstico live por cámara (issue #207): la nube combina estado de
señal, llegada de frames y salud reportada por el edge para decirle al
usuario POR QUÉ una cámara no muestra video."""

from datetime import UTC, datetime, timedelta

from app.domains.vigilancia.models import Agent, Camera


async def _setup(citizen, stream_url=None):
    """sitio + agente + cámara; devuelve (site_id, agent_id, camera_id)."""
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Casa lh", "type": "home", "lat": -12.05, "lon": -77.04},
    )
    assert r.status_code == 200, r.text
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    assert r.status_code == 200, r.text
    agent_id = r.json()["agent_id"]
    body = {"name": "Cam ch5", "brand": "dahua"}
    if stream_url:
        body["stream_url"] = stream_url
    r = await citizen.post(f"/vigilancia/cameras/?site_id={site_id}", json=body)
    assert r.status_code == 200, r.text
    return site_id, agent_id, r.json()["id"]


async def _set_agent(citizen_db, agent_id, **fields):
    ag = await citizen_db.get(Agent, agent_id)
    for k, v in fields.items():
        setattr(ag, k, v)
    await citizen_db.commit()


async def _set_cam_caps(citizen_db, camera_id, caps):
    cam = await citizen_db.get(Camera, camera_id)
    cam.caps = {**(cam.caps or {}), **caps}
    await citizen_db.commit()


def _health_payload(**kw):
    """telemetría edge tal como la reporta loophealth.snapshot()."""
    return {
        "telemetry": {
            "edge_health": {
                "loops": {"ok": 10, "retrying": 0, "flapping": 0, "detail": []},
                "frames": {},
                **kw,
            }
        }
    }


async def test_live_health_requires_auth(client):
    r = await client.get("/vigilancia/cameras/live-health/")
    assert r.status_code in (401, 403)


async def test_live_health_ok_con_frame_fresco(citizen, db):
    _, agent_id, cam_id = await _setup(citizen)
    await _set_agent(db, agent_id, last_seen_at=datetime.now(UTC), status="online")
    await _set_cam_caps(db, cam_id, {"live_frame_at": datetime.now(UTC).isoformat()})
    r = await citizen.get("/vigilancia/cameras/live-health/")
    assert r.status_code == 200, r.text
    data = r.json()
    cam = next(c for c in data["cameras"] if c["id"] == cam_id)
    assert cam["diagnosis"] == "ok"
    assert cam["frame_age_s"] is not None and cam["frame_age_s"] < 30


async def test_live_health_edge_offline(citizen, db):
    _, agent_id, cam_id = await _setup(citizen)
    await _set_agent(
        db, agent_id,
        last_seen_at=datetime.now(UTC) - timedelta(minutes=30),
    )
    r = await citizen.get("/vigilancia/cameras/live-health/")
    cam = next(c for c in r.json()["cameras"] if c["id"] == cam_id)
    assert cam["diagnosis"] == "edge_offline"


async def test_live_health_camera_down(citizen, db):
    _, agent_id, cam_id = await _setup(citizen)
    await _set_agent(db, agent_id, last_seen_at=datetime.now(UTC), status="online")
    cam = await db.get(Camera, cam_id)
    cam.status = "offline"
    await db.commit()
    r = await citizen.get("/vigilancia/cameras/live-health/")
    row = next(c for c in r.json()["cameras"] if c["id"] == cam_id)
    assert row["diagnosis"] == "camera_down"


async def test_live_health_xvr_flapping(citizen, db):
    _, agent_id, cam_id = await _setup(
        citizen, stream_url="rtsp://u:p@192.168.18.32:554/cam/realmonitor?channel=5"
    )
    payload = _health_payload()
    payload["telemetry"]["edge_health"]["loops"] = {
        "ok": 3, "retrying": 0, "flapping": 1,
        "detail": [{
            "name": "DahuaAdapter:192.168.18.32",
            "state": "flapping", "fails": 12, "err": "read timeout",
        }],
    }
    ag = await db.get(Agent, agent_id)
    ag.last_seen_at = datetime.now(UTC)
    ag.caps = payload
    await db.commit()
    r = await citizen.get("/vigilancia/cameras/live-health/")
    row = next(c for c in r.json()["cameras"] if c["id"] == cam_id)
    assert row["diagnosis"] == "xvr_unstable"
    assert row["host"] == "192.168.18.32"


async def test_live_health_capture_failing(citizen, db):
    _, agent_id, cam_id = await _setup(citizen)
    payload = _health_payload()
    payload["telemetry"]["edge_health"]["frames"] = {
        str(cam_id): {"streak": 9, "err": "capture"}
    }
    ag = await db.get(Agent, agent_id)
    ag.last_seen_at = datetime.now(UTC)
    ag.caps = payload
    await db.commit()
    r = await citizen.get("/vigilancia/cameras/live-health/")
    row = next(c for c in r.json()["cameras"] if c["id"] == cam_id)
    assert row["diagnosis"] == "capture_failing"


async def test_live_health_no_frame_nunca_publicado(citizen, db):
    _, agent_id, cam_id = await _setup(citizen)
    await _set_agent(db, agent_id, last_seen_at=datetime.now(UTC), status="online")
    r = await citizen.get("/vigilancia/cameras/live-health/")
    row = next(c for c in r.json()["cameras"] if c["id"] == cam_id)
    assert row["diagnosis"] == "no_frame"


async def test_live_health_stale_frame_viejo(citizen, db):
    _, agent_id, cam_id = await _setup(citizen)
    await _set_agent(db, agent_id, last_seen_at=datetime.now(UTC), status="online")
    await _set_cam_caps(db, cam_id, {
        "live_frame_at": (datetime.now(UTC) - timedelta(seconds=300)).isoformat()
    })
    r = await citizen.get("/vigilancia/cameras/live-health/")
    row = next(c for c in r.json()["cameras"] if c["id"] == cam_id)
    assert row["diagnosis"] == "stale"
    assert row["frame_age_s"] >= 290


async def test_live_health_incluye_camara_y_agente_del_owner(citizen, db):
    # El endpoint lista solo las cámaras/agentes del sitio del owner —
    # el gate fail-closed sin token lo cubre test_live_health_requires_auth.
    _, agent_id, cam_id = await _setup(citizen)
    await _set_agent(db, agent_id, last_seen_at=datetime.now(UTC), status="online")
    mine = await citizen.get("/vigilancia/cameras/live-health/")
    ids = [c["id"] for c in mine.json()["cameras"]]
    assert cam_id in ids
    ags = mine.json()["agents"]
    assert any(a["id"] == agent_id for a in ags)
