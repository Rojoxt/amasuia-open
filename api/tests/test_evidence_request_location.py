from datetime import UTC, datetime, timedelta

import pytest

from app.domains.vigilancia.models import Camera
from tests.test_evidence_requests import LIMA, _as_user, _camera, _site_with_agent


async def _camera_at(citizen, site_id, name, lat):
    response = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={"name": name, "brand": "onvif", "lat": lat, "lon": LIMA["longitude"]},
    )
    assert response.status_code == 200
    return response.json()["id"]


@pytest.mark.parametrize("historical", [False, True])
async def test_request_uses_camera_location_before_site(citizen, db, historical):
    near_lat = LIMA["latitude"]
    far_lat = near_lat + 0.014
    with _as_user("camera-location-owner"):
        near_site, _ = await _site_with_agent(citizen)
        far_site, _ = await _site_with_agent(citizen, lat=far_lat)
        await _camera_at(citizen, near_site, "Cámara fuera del radio", far_lat)
        near_camera = await _camera_at(
            citizen, far_site, "Cámara dentro del radio", near_lat
        )
        inherited_camera = await _camera(citizen, near_site, "Coordenada heredada")
        legacy_camera = await _camera(citizen, near_site, "Sin coordenada propia")
        legacy_outside = await _camera(citizen, far_site, "Sitio fuera del radio")

    for camera_id in (legacy_camera, legacy_outside):
        camera = await db.get(Camera, camera_id)
        camera.geom = None
    await db.commit()

    params = {**LIMA, "radius_m": 300}
    if historical:
        now = datetime.now(UTC)
        params.update(
            class_hint="car",
            ts_from=(now - timedelta(hours=2)).isoformat(),
            ts_to=(now - timedelta(hours=1)).isoformat(),
        )
    with _as_user("camera-location-requester"):
        response = await citizen.post("/vigilancia/evidence-requests/", json=params)
    assert response.status_code == 201
    request = response.json()["request"]
    assert {t["camera_id"] for t in request["targets"]} == {
        near_camera,
        inherited_camera,
        legacy_camera,
    }
    expected_status = "awaiting_consent" if historical else "queued"
    assert {t["status"] for t in request["targets"]} == {expected_status}

    with _as_user("unrelated-camera-location-user"):
        detail = await citizen.get(f"/vigilancia/evidence-requests/{request['id']}/")
    assert detail.status_code == 404
