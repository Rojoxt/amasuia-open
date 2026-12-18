"""T23: live-stream MJPEG — push edge→Redis + lectura citizen/staff."""

import base64

from app.core.cache import get_redis

ADMIN = {"X-Admin-API-Key": "dev-admin-key-amasuia-local-32chars"}
INGEST = "dev-ingest-key-amasuia-local-32ch"

_JPEG = bytes.fromhex("ffd8ffe000104a46494600") + b"\x00" * 512 + b"\xff\xd9"


async def _rig(citizen):
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Casa", "type": "home", "lat": -12.0, "lon": -77.0},
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    edge = {"X-Ingest-Key": INGEST, "X-Device-Key": r.json()["device_key"]}
    r = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={"name": "Sala", "brand": "ezviz"},
    )
    return r.json()["id"], edge


async def test_stream_frame_va_a_redis_no_storage(citizen):
    from app.domains.vigilancia.live_stream import live_key

    cam_id, edge = await _rig(citizen)
    r = await citizen.post(
        "/vigilancia/edge/live-frame/",
        json={
            "camera_id": cam_id,
            "frame_b64": base64.b64encode(_JPEG).decode(),
            "stream": True,
        },
        headers=edge,
    )
    assert r.status_code == 200
    assert r.json() == {"streamed": True}
    import base64 as _b64

    assert _b64.b64decode(await get_redis().get(live_key(cam_id))) == _JPEG


async def test_mjpeg_generator_emite_frames():
    from app.domains.vigilancia.live_stream import (
        mjpeg_stream,
        push_frame,
    )

    await push_frame(77, _JPEG)
    gen = mjpeg_stream(77)
    chunk = await gen.__anext__()
    assert b"--frame" in chunk
    assert b"image/jpeg" in chunk
    assert _JPEG in chunk
    await gen.aclose()


async def test_live_stream_endpoint_ciudadano(citizen, monkeypatch):
    """Owner → 200 multipart; el stream emite el frame en Redis."""
    from app.domains.vigilancia.live_stream import push_frame

    cam_id, edge = await _rig(citizen)
    await push_frame(cam_id, _JPEG)
    # ASGITransport acumula toda la respuesta antes de retornar el primer byte.
    monkeypatch.setattr("app.domains.vigilancia.live_stream.MAX_STREAM_S", 0.1)
    async with citizen.stream(
        "GET", f"/vigilancia/cameras/{cam_id}/live-stream/"
    ) as r:
        assert r.status_code == 200
        assert "multipart/x-mixed-replace" in r.headers["content-type"]
        data = b""
        async for chunk in r.aiter_bytes():
            data += chunk
            if _JPEG in data:
                break
        assert b"--frame" in data
        assert _JPEG in data


async def test_live_stream_no_owner_403(citizen, db):
    """Cámara de OTRO sitio → 403 aunque el JWT sea válido."""
    # citizen-test-1 es el owner del rig; creo otra cámara con otro
    # dueño directo en DB.

    from geoalchemy2 import WKTElement

    from app.domains.vigilancia.models import Camera, Site

    other = Site(
        owner_user_id="otro-usuario",
        name="Ajeno",
        type="home",
        geom=WKTElement("POINT(-77.0 -12.0)", srid=4326),
    )
    db.add(other)
    await db.flush()
    cam = Camera(site_id=other.id, name="Ajena", brand="ezviz")
    db.add(cam)
    await db.commit()
    cam_id = cam.id

    async with citizen.stream(
        "GET", f"/vigilancia/cameras/{cam_id}/live-stream/"
    ) as r:
        assert r.status_code == 403
