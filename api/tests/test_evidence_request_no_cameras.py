from datetime import UTC, datetime, timedelta

from app.domains.vigilancia import requests_api
from app.domains.vigilancia.models import EvidenceRequest
from tests.test_evidence_requests import LIMA, _as_user, _camera, _site_with_agent


def _search():
    now = datetime.now(UTC)
    return {
        **LIMA,
        "ts_from": (now - timedelta(hours=2)).isoformat(),
        "ts_to": (now - timedelta(hours=1)).isoformat(),
        "class_hint": "car",
    }


async def test_search_without_cameras_closes_and_can_be_retried(citizen, db):
    params = _search()
    response = await citizen.post("/vigilancia/evidence-requests/", json=params)
    assert response.status_code == 201
    first = response.json()["request"]
    assert first["status"] == "no_cameras"
    assert first["targets"] == []

    path = f"/vigilancia/evidence-requests/{first['id']}/"
    previous = await db.get(EvidenceRequest, first["id"])
    assert previous.status == "no_cameras"
    previous.status = "pending"
    await db.commit()
    listing = await citizen.get("/vigilancia/evidence-requests/")
    assert listing.json()[0]["status"] == "no_cameras"
    assert (await citizen.get(path)).json()["status"] == "no_cameras"
    with _as_user("unrelated-retro-user"):
        assert (await citizen.get(path)).status_code == 404

    site_id, _ = await _site_with_agent(citizen)
    await _camera(citizen, site_id)
    response = await citizen.post("/vigilancia/evidence-requests/", json=params)
    assert response.status_code == 201
    retried = response.json()["request"]
    assert retried["id"] != first["id"]
    assert retried["status"] == "pending"
    assert [row["status"] for row in retried["targets"]] == ["awaiting_consent"]


async def test_search_closes_if_all_cameras_reached_daily_cap(citizen, monkeypatch):
    monkeypatch.setattr(requests_api, "RETRO_CAMERA_DAILY_CAP", 1)
    site_id, _ = await _site_with_agent(citizen)
    await _camera(citizen, site_id)
    params = _search()
    first = await citizen.post("/vigilancia/evidence-requests/", json=params)
    assert first.status_code == 201
    assert first.json()["request"]["status"] == "pending"
    second = await citizen.post(
        "/vigilancia/evidence-requests/", json={**params, "note": "Otro caso"}
    )
    assert second.status_code == 201
    assert second.json()["request"]["status"] == "no_cameras"
    assert second.json()["request"]["targets"] == []
