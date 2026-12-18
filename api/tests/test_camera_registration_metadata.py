"""Metadata rica de provisión en el registro de cámaras por el edge.

El wizard fingerprintea el dispositivo (modelo, serial, firmware,
canales de XVR, canales con video verificado, puertos, onvif) — esa
metadata debe llegar íntegra a la nube vía `caps`, y re-correr el
wizard debe ENRIQUECER la fila existente en vez de descartarla."""

INGEST = "dev-ingest-key-amasuia-local-32ch"


async def _site_agent(citizen):
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Casa", "type": "home", "lat": -12.0, "lon": -77.0},
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    return r.json()["device_key"]


CAPS_XVR = {
    "device_type": "XVR5108HS-4KL-I3",
    "machine_name": "XVR-cochera",
    "serial": "8K0A1B2C3D",
    "firmware": "4.000.0000000.5.R",
    "is_xvr": True,
    "channels": 8,
    "verified_channels": [1, 2, 3],
    "ports": [80, 554, 37777],
    "onvif": True,
    "scheme": "http",
}


async def test_register_camera_stores_full_metadata(citizen, db):
    from sqlalchemy import select

    from app.domains.vigilancia.models import Camera

    key = await _site_agent(citizen)
    edge = {"X-Ingest-Key": INGEST, "X-Device-Key": key}
    r = await citizen.post(
        "/vigilancia/edge/cameras/",
        json={
            "name": "XVR cochera ch1",
            "brand": "dahua",
            "model": "XVR5108HS-4KL-I3",
            "zone_hint": "192.168.18.30",
            "caps": CAPS_XVR,
        },
        headers=edge,
    )
    assert r.status_code in (200, 201), r.text
    cam_id = r.json()["id"]
    cam = (
        await db.execute(select(Camera).where(Camera.id == cam_id))
    ).scalar_one()
    assert cam.caps["serial"] == "8K0A1B2C3D"
    assert cam.caps["is_xvr"] is True
    assert cam.caps["verified_channels"] == [1, 2, 3]
    assert cam.model == "XVR5108HS-4KL-I3"


async def test_reregister_dedup_enriches_existing(citizen, db):
    """Segunda pasada del wizard con más info: la fila deduplicada se
    enriquece (merge de caps) en vez de ignorar la metadata nueva."""
    from sqlalchemy import select

    from app.domains.vigilancia.models import Camera

    key = await _site_agent(citizen)
    edge = {"X-Ingest-Key": INGEST, "X-Device-Key": key}
    r = await citizen.post(
        "/vigilancia/edge/cameras/",
        json={"brand": "dahua", "zone_hint": "192.168.18.31"},
        headers=edge,
    )
    cam_id = r.json()["id"]

    r = await citizen.post(
        "/vigilancia/edge/cameras/",
        json={
            "brand": "dahua",
            "model": "XVR1B16-I",
            "zone_hint": "192.168.18.31",
            "caps": {"channels": 16, "is_xvr": True, "serial": "XYZ999"},
        },
        headers=edge,
    )
    body = r.json()
    assert body["deduped"] is True
    assert body["id"] == cam_id
    assert body.get("enriched") is True

    cam = (
        await db.execute(select(Camera).where(Camera.id == cam_id))
    ).scalar_one()
    assert cam.model == "XVR1B16-I"
    assert cam.caps["channels"] == 16
    assert cam.caps["serial"] == "XYZ999"


async def test_reregister_merge_preserves_live_state(citizen, db):
    """El merge de caps NO pisa claves operativas que no vienen en el
    payload (live_frame_at, detection_sensitivity las escribe el
    runtime, no el wizard)."""
    from sqlalchemy import select

    from app.domains.vigilancia.models import Camera

    key = await _site_agent(citizen)
    edge = {"X-Ingest-Key": INGEST, "X-Device-Key": key}
    r = await citizen.post(
        "/vigilancia/edge/cameras/",
        json={"brand": "dahua", "zone_hint": "192.168.18.32"},
        headers=edge,
    )
    cam_id = r.json()["id"]
    cam = (
        await db.execute(select(Camera).where(Camera.id == cam_id))
    ).scalar_one()
    cam.caps = {"live_frame_at": "2026-11-29T20:00:00Z"}
    await db.commit()

    r = await citizen.post(
        "/vigilancia/edge/cameras/",
        json={
            "brand": "dahua",
            "zone_hint": "192.168.18.32",
            "caps": {"serial": "ABC"},
        },
        headers=edge,
    )
    assert r.json()["deduped"] is True
    await db.refresh(cam)
    assert cam.caps["serial"] == "ABC"
    assert cam.caps["live_frame_at"] == "2026-11-29T20:00:00Z"
