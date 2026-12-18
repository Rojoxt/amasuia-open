"""Regresiones de deduplicación de solicitudes de evidencia (R41/R51)."""

import asyncio
from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.domains.vigilancia.models import EvidenceRequest, Incident
from tests.test_evidence_requests import _camera, _site_with_agent

LIMA = {"latitude": -12.0464, "longitude": -77.0428}


@pytest.mark.parametrize(
    "field", ["ts_from", "ts_to", "class_hint", "radius_m", "note"]
)
async def test_dedup_keeps_distinct_searches_at_same_location(citizen, field):
    site_id, _ = await _site_with_agent(citizen)
    await _camera(citizen, site_id)
    now = datetime.now(UTC)
    search = {
        **LIMA,
        "ts_from": (now - timedelta(hours=3)).isoformat(),
        "ts_to": (now - timedelta(hours=1)).isoformat(),
        "class_hint": "car",
        "radius_m": 300,
        "note": "Auto extraviado",
    }
    changes = {
        "ts_from": (now - timedelta(hours=4)).isoformat(),
        "ts_to": (now - timedelta(hours=2)).isoformat(),
        "class_hint": "person",
        "radius_m": 500,
        "note": "Otro auto extraviado",
    }
    first = await citizen.post("/vigilancia/evidence-requests/", json=search)
    second = await citizen.post(
        "/vigilancia/evidence-requests/", json={**search, field: changes[field]}
    )
    assert first.status_code == second.status_code == 201
    assert first.json()["status"] == second.json()["status"] == "created"
    assert first.json()["request"]["id"] != second.json()["request"]["id"]


async def test_retro_dedup_distinguishes_nearby_disjoint_areas(citizen):
    first_site, _ = await _site_with_agent(citizen)
    first_camera = await _camera(citizen, first_site)
    other_latitude = LIMA["latitude"] + 0.0013
    second_site, _ = await _site_with_agent(citizen, lat=other_latitude)
    second_camera = await _camera(citizen, second_site)
    now = datetime.now(UTC)
    search = {
        **LIMA,
        "ts_from": (now - timedelta(hours=3)).isoformat(),
        "ts_to": (now - timedelta(hours=1)).isoformat(),
        "class_hint": "car",
        "radius_m": 50,
    }
    path = "/vigilancia/evidence-requests/"
    first = await citizen.post(path, json=search)
    second = await citizen.post(path, json={**search, "latitude": other_latitude})
    retry = await citizen.post(path, json=search)

    assert first.status_code == second.status_code == retry.status_code == 201
    assert first.json()["status"] == second.json()["status"] == "created"
    assert retry.json()["status"] == "dup"
    assert retry.json()["request"]["id"] == first.json()["request"]["id"]
    for response, expected in ((first, first_camera), (second, second_camera)):
        targets = response.json()["request"]["targets"]
        assert [target["camera_id"] for target in targets] == [expected]


async def test_dedup_reuses_same_window_in_different_time_zone(citizen):
    site_id, _ = await _site_with_agent(citizen)
    await _camera(citizen, site_id)
    now = datetime.now(UTC)
    start, end = now - timedelta(hours=3), now - timedelta(hours=1)
    peru = timezone(timedelta(hours=-5))
    search = {**LIMA, "class_hint": "car"}

    first = await citizen.post(
        "/vigilancia/evidence-requests/",
        json={**search, "ts_from": start.isoformat(), "ts_to": end.isoformat()},
    )
    second = await citizen.post(
        "/vigilancia/evidence-requests/",
        json={
            **search,
            "ts_from": start.astimezone(peru).isoformat(),
            "ts_to": end.astimezone(peru).isoformat(),
        },
    )
    assert first.status_code == second.status_code == 201
    assert second.json()["status"] == "dup"
    assert second.json()["request"]["id"] == first.json()["request"]["id"]


async def test_dedup_keeps_distinct_incidents(citizen, db):
    site = await citizen.post(
        "/vigilancia/sites/",
        json={
            "name": "Casa",
            "type": "home",
            "lat": LIMA["latitude"],
            "lon": LIMA["longitude"],
        },
    )
    assert site.status_code == 200
    site_id = site.json()["id"]
    incidents = [
        Incident(site_id=site_id, kind="citizen_report"),
        Incident(site_id=site_id, kind="citizen_report"),
    ]
    db.add_all(incidents)
    await db.commit()

    responses = [
        await citizen.post(
            "/vigilancia/evidence-requests/",
            json={**LIMA, "incident_id": incident.id},
        )
        for incident in incidents
    ]
    assert [r.status_code for r in responses] == [201, 201]
    assert [r.json()["status"] for r in responses] == ["created", "created"]
    assert [r.json()["request"]["incident_id"] for r in responses] == [
        inc.id for inc in incidents
    ]


async def test_dedup_reuses_concurrent_retry(citizen):
    first, second = await asyncio.gather(
        citizen.post("/vigilancia/evidence-requests/", json=LIMA),
        citizen.post("/vigilancia/evidence-requests/", json=LIMA),
    )

    assert first.status_code == second.status_code == 201
    assert {first.json()["status"], second.json()["status"]} == {"created", "dup"}
    assert first.json()["request"]["id"] == second.json()["request"]["id"]


async def test_dedup_is_scoped_to_reporter(citizen, monkeypatch):
    from app.core.auth import require_active_user
    from app.main import app

    first = await citizen.post("/vigilancia/evidence-requests/", json=LIMA)
    monkeypatch.setitem(
        app.dependency_overrides,
        require_active_user,
        lambda: {"sub": "citizen-test-2", "products": ["amasuia"]},
    )
    second = await citizen.post("/vigilancia/evidence-requests/", json=LIMA)
    assert first.status_code == second.status_code == 201
    assert first.json()["status"] == second.json()["status"] == "created"
    assert first.json()["request"]["id"] != second.json()["request"]["id"]


async def test_dedup_reuses_partial_but_not_expired(citizen, db):
    first = await citizen.post("/vigilancia/evidence-requests/", json=LIMA)
    assert first.status_code == 201
    req_id = first.json()["request"]["id"]
    req = await db.get(EvidenceRequest, req_id)
    req.status = "partial"
    await db.commit()

    retry = await citizen.post("/vigilancia/evidence-requests/", json=LIMA)
    assert retry.status_code == 201
    assert retry.json()["status"] == "dup"
    assert retry.json()["request"]["id"] == req_id

    req.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await db.commit()
    late = await citizen.post("/vigilancia/evidence-requests/", json=LIMA)
    assert late.status_code == 201
    assert late.json()["status"] == "created"
    assert late.json()["request"]["id"] != req_id
