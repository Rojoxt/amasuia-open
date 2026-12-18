"""Solicitud histórica del folio. El dueño conserva el consentimiento por cámara."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.domains.vigilancia.models import (
    Alert,
    EvidenceRequest,
    EvidenceRequestTarget,
    UserProfile,
)
from tests.test_chat_report_profile import BASE, DEV, MINE, _claim, _verify
from tests.test_evidence_requests import (
    LIMA,
    _as_user,
    _camera,
    _opt_out,
    _site_with_agent,
)


async def _ready(citizen, db, monkeypatch):
    folio = await _verify(citizen, monkeypatch)
    sid = (await citizen.get(BASE, headers=DEV)).json()["sessions"][0]["id"]
    location = await citizen.post(
        f"{BASE}{sid}/turns/",
        headers=DEV,
        json={
            "message": "Aquí",
            "location": {
                "lat": LIMA["latitude"],
                "lon": LIMA["longitude"],
                "label": "Ensayo",
            },
        },
    )
    assert location.status_code == 200
    assert folio in location.json()["assistant_message"]["content"]
    await _claim(citizen, monkeypatch)
    profile = await db.scalar(select(UserProfile))
    profile.pubkey = "ab" * 32
    await db.commit()
    now = datetime.now(UTC)
    return f"{MINE}{folio}/evidence/", {
        "location_message_id": location.json()["user_message"]["id"],
        "ts_from": (now - timedelta(hours=1)).isoformat(),
        "ts_to": now.isoformat(),
        "class_hint": "car",
    }


async def test_requires_auth(client):
    resp = await client.post(f"{MINE}WEB-X/evidence/", json={})
    assert resp.status_code in (401, 403)


async def test_concurrent_search_alerts_once_per_owner(
    citizen, db, verified_report_phone, monkeypatch
):
    url, body = await _ready(citizen, db, monkeypatch)
    with _as_user("camera-owner"):
        site, edge = await _site_with_agent(citizen)
        near = [await _camera(citizen, site, name) for name in ("uno", "dos")]
        await _opt_out(citizen, await _camera(citizen, site, "no"))
        far, _ = await _site_with_agent(citizen, lat=LIMA["latitude"] + 0.02)
        await _camera(citizen, far)
    with _as_user("other"):
        assert (await citizen.post(url, json=body)).status_code == 404
    results = await asyncio.gather(*(citizen.post(url, json=body) for _ in range(2)))
    assert all(r.status_code == 200 for r in results)
    assert results[0].json() == results[1].json()
    data = results[0].json()
    assert data["status"] == "pending"
    assert (await citizen.get(MINE)).json()["items"][0]["evidence_request_id"] == data[
        "request_id"
    ]
    assert (
        await citizen.post(url, json={**body, "class_hint": "dog"})
    ).status_code == 409
    assert await db.scalar(select(func.count()).select_from(EvidenceRequest)) == 1
    assert (
        await db.scalar(
            select(func.count())
            .select_from(Alert)
            .where(Alert.recipient == "camera-owner")
        )
        == 1
    )
    req = await db.get(EvidenceRequest, data["request_id"])
    assert req.reporter_pubkey == "ab" * 32
    assert req.note is None and req.reporter_phone is None
    with _as_user("camera-owner"):
        inbox = await citizen.get("/vigilancia/evidence-requests/pending-consent/")
        assert sorted(t["camera_id"] for t in inbox.json()) == sorted(near)
        assert "citizen-test-1" not in inbox.text and "Me robaron" not in inbox.text
    targets = (await db.scalars(select(EvidenceRequestTarget))).all()
    assert [t.status for t in targets] == ["awaiting_consent"] * 2
    queue = "/vigilancia/edge/evidence-requests/"
    assert (await citizen.get(queue, headers=edge)).json()["requests"] == []
    with _as_user("camera-owner"):
        decision = await citizen.post(
            f"/vigilancia/evidence-requests/{targets[0].id}/consent/",
            json={"approve": True},
        )
        assert decision.status_code == 200
    orders = (await citizen.get(queue, headers=edge)).json()["requests"]
    assert [job["target_id"] for job in orders] == [targets[0].id]
    assert orders[0]["reporter_pubkey"] == "ab" * 32


async def test_no_coverage_is_not_abuse(
    citizen, db, verified_report_phone, monkeypatch
):
    url, body = await _ready(citizen, db, monkeypatch)
    r = await citizen.post(url, json=body)
    assert r.json()["status"] == "no_cameras"
    assert (await citizen.post(url, json=body)).json() == r.json()
    listing = (await citizen.get(MINE)).json()
    assert listing["standing"]["points"] == 0
    assert listing["items"][0]["status"] == "preliminary"
    assert await db.scalar(select(func.count()).select_from(Alert)) == 0


@pytest.mark.parametrize(
    "reason,status",
    [
        ("wrong_phone", 404),
        ("missing_key", 409),
        ("suspended", 403),
        ("wrong_location", 404),
        ("different_chat", 404),
        ("naive_time", 422),
        ("old_time", 422),
        ("invalid_window", 422),
        ("injected_point", 422),
        ("quota", 429),
    ],
)
async def test_ineligible(
    citizen, db, verified_report_phone, monkeypatch, reason, status
):
    url, body = await _ready(citizen, db, monkeypatch)
    profile = await db.scalar(select(UserProfile))
    if reason == "wrong_phone":
        profile.phone = "+51911110001"
    if reason == "missing_key":
        profile.pubkey = None
    if reason == "suspended":
        profile.reports_suspended_until = datetime.now(UTC) + timedelta(hours=1)
    if reason == "wrong_location":
        body["location_message_id"] += 900
    if reason == "different_chat":
        sid = (await citizen.post(BASE, json={})).json()["id"]
        other = await citizen.post(
            f"{BASE}{sid}/turns/",
            json={
                "message": "Me robaron",
                "location": {"lat": -12.11, "lon": -77.02, "label": "Otro caso"},
            },
        )
        body["location_message_id"] = other.json()["user_message"]["id"]
    if reason == "naive_time":
        body["ts_from"] = "2026-12-16T09:00:00"
    if reason == "old_time":
        old = datetime.now(UTC) - timedelta(days=3)
        body.update(
            ts_from=old.isoformat(), ts_to=(old + timedelta(hours=1)).isoformat()
        )
    if reason == "invalid_window":
        body["ts_from"] = body["ts_to"]
    if reason == "injected_point":
        body["lat"] = 1
    if reason == "quota":
        from app.core.cache import get_redis

        await get_redis().set("amasuia:rl:retro:citizen-test-1", 3, ex=60)
    await db.commit()
    assert (await citizen.post(url, json=body)).status_code == status
    assert await db.scalar(select(func.count()).select_from(EvidenceRequest)) == 0
    assert await db.scalar(select(func.count()).select_from(Alert)) == 0
