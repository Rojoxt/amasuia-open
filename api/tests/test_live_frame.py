"""Live-frame: push del edge + lectura police-only + link media-gateway."""

import base64

ADMIN = {"X-Admin-API-Key": "dev-admin-key-amasuia-local-32chars"}
INGEST = "dev-ingest-key-amasuia-local-32ch"

_JPEG = bytes.fromhex("ffd8ffe000104a46494600") + b"\x00" * 512 + b"\xff\xd9"


async def _rig(citizen):
    """site + agente + cámara; devuelve (camera_id, headers edge)."""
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


async def test_live_frame_push_and_read(citizen):
    cam_id, edge = await _rig(citizen)
    frame_b64 = base64.b64encode(_JPEG).decode()

    r = await citizen.post(
        "/vigilancia/edge/live-frame/",
        json={"camera_id": cam_id, "frame_b64": frame_b64},
        headers=edge,
    )
    assert r.status_code == 200
    assert r.json()["stored"] == f"live/cam{cam_id}.jpg"

    # police-only: sin rol → 401/403; con admin → 200 JPEG
    r = await citizen.get(f"/vigilancia/staff/cameras/{cam_id}/live/")
    assert r.status_code in (401, 403)
    r = await citizen.get(
        f"/vigilancia/staff/cameras/{cam_id}/live/", headers=ADMIN
    )
    assert r.status_code == 200
    assert r.content[:2] == b"\xff\xd8"
    assert r.headers["cache-control"] == "no-store"


async def test_live_frame_rejects_non_jpeg(citizen):
    cam_id, edge = await _rig(citizen)
    r = await citizen.post(
        "/vigilancia/edge/live-frame/",
        json={"camera_id": cam_id, "frame_b64": base64.b64encode(b"png?").decode()},
        headers=edge,
    )
    assert r.status_code == 400


async def test_live_link_via_media_gateway(citizen):
    cam_id, edge = await _rig(citizen)
    await citizen.post(
        "/vigilancia/edge/live-frame/",
        json={"camera_id": cam_id, "frame_b64": base64.b64encode(_JPEG).decode()},
        headers=edge,
    )
    r = await citizen.post(
        f"/vigilancia/staff/cameras/{cam_id}/live-link/", headers=ADMIN
    )
    assert r.status_code == 200
    url = r.json()["url"]
    r = await citizen.get(url)
    assert r.status_code == 200
    assert r.content[:2] == b"\xff\xd8"
    # segunda descarga también contada (download counting)
    r = await citizen.get(url)
    assert r.status_code == 200

async def test_e2e_site_blocks_plain_live_uploads_and_reads(citizen, db):
    from app.domains.vigilancia.models import Camera, Site

    cam_id, edge = await _rig(citizen)
    payload = {"camera_id": cam_id, "frame_b64": base64.b64encode(_JPEG).decode()}
    result = await citizen.post(
        "/vigilancia/edge/live-frame/", json=payload, headers=edge
    )
    assert result.status_code == 200
    issued = await citizen.post(
        f"/vigilancia/staff/cameras/{cam_id}/live-link/", headers=ADMIN
    )
    assert issued.status_code == 200

    camera = await db.get(Camera, cam_id)
    site = await db.get(Site, camera.site_id)
    site.evidence_pubkey = "11" * 32
    await db.commit()

    for stream in (False, True):
        response = await citizen.post(
            "/vigilancia/edge/live-frame/",
            headers=edge,
            json={**payload, "stream": stream},
        )
        assert response.status_code == 403

    for scope, headers in (("", {}), ("/staff", ADMIN)):
        for path in ("live", "live-stream"):
            response = await citizen.get(
                f"/vigilancia{scope}/cameras/{cam_id}/{path}/", headers=headers
            )
            assert response.status_code == 403
    new_link = await citizen.post(
        f"/vigilancia/staff/cameras/{cam_id}/live-link/", headers=ADMIN
    )
    assert new_link.status_code == 403
    assert (await citizen.get(issued.json()["url"])).status_code == 403
    health = await citizen.get("/vigilancia/cameras/live-health/")
    assert health.status_code == 200
    assert health.json()["cameras"][0]["diagnosis"] == "e2e_protected"
