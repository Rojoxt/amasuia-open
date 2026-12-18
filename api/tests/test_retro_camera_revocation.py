import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text

from app.database import SessionLocal
from app.domains.vigilancia.models import (
    AuditLog,
    Camera,
    EvidenceRequest,
    EvidenceRequestTarget,
)
from app.domains.vigilancia.requests_api import refresh_request_status
from tests.test_evidence_requests import (
    _CAPTURED_E2E,
    LIMA,
    _as_user,
    _camera,
    _site_with_agent,
)


@pytest.mark.parametrize(
    ("had_match", "legacy_disabled"), [(False, False), (True, False), (False, True)]
)
async def test_camera_opt_out_withdraws_retro(citizen, db, had_match, legacy_disabled):
    owner = "camera-revocation-owner"
    reporter = "camera-revocation-reporter"
    requests_path = "/vigilancia/evidence-requests/"
    pull_path = "/vigilancia/edge/evidence-requests/"
    with _as_user(owner):
        site_id, edge = await _site_with_agent(citizen)
        camera_id = await _camera(citizen, site_id)
    camera_path = f"/vigilancia/cameras/{camera_id}/"
    now = datetime.now(UTC)
    params = {
        **LIMA,
        "ts_from": (now - timedelta(hours=2)).isoformat(),
        "ts_to": (now - timedelta(hours=1)).isoformat(),
    }
    with _as_user(reporter):
        approved = await citizen.post(requests_path, json=params)
        pending = await citizen.post(
            requests_path, json={**params, "note": "Aún sin aprobación"}
        )
    assert approved.status_code == pending.status_code == 201
    approved_request = approved.json()["request"]
    pending_request = pending.json()["request"]
    target = approved_request["targets"][0]["id"]
    consent_path = f"{requests_path}{target}/consent/"
    respond_path = f"{pull_path}{target}/respond/"

    with _as_user(reporter):
        forbidden = await citizen.patch(camera_path, json={"assist_reports": False})
    assert forbidden.status_code == 404
    with _as_user(owner):
        consent = await citizen.post(consent_path, json={"approve": True})
    assert consent.status_code == 200
    order = await citizen.get(pull_path, headers=edge)
    assert [item["target_id"] for item in order.json()["requests"]] == [target]
    if had_match:
        first = await citizen.post(
            respond_path, json={**_CAPTURED_E2E, "final": False}, headers=edge
        )
        assert first.status_code == 200
        assert first.json()["status"] == "searching"

    if legacy_disabled:
        camera = await db.get(Camera, camera_id)
        camera.assist_reports = False
        await db.commit()
    else:
        with _as_user(owner):
            stopped = await citizen.patch(camera_path, json={"assist_reports": False})
        assert stopped.status_code == 200
        assert stopped.json()["assist_reports"] is False
    offline_return = await citizen.get(pull_path, headers=edge)
    assert offline_return.json()["requests"] == []
    with _as_user(owner):
        queue = await citizen.get(f"{requests_path}pending-consent/")
        enabled = await citizen.patch(camera_path, json={"assist_reports": True})
    assert queue.json() == []
    assert enabled.json()["assist_reports"] is True

    with _as_user(owner):
        stale = await citizen.post(consent_path, json={"approve": True})
    assert stale.status_code == 410
    cached = await citizen.post(respond_path, json=_CAPTURED_E2E, headers=edge)
    assert cached.status_code == 200
    assert cached.json()["status"] == ("uploaded" if had_match else "denied")
    assert (await citizen.get(pull_path, headers=edge)).json()["requests"] == []

    with _as_user(reporter):
        result = await citizen.get(f"{requests_path}{approved_request['id']}/evidence/")
        history = await citizen.get(requests_path)
        retry = await citizen.post(requests_path, json={**params, "note": "Nueva"})
    assert result.status_code == 200
    assert len(result.json()) == int(had_match)
    rows = {row["id"]: row for row in history.json()}
    assert rows[pending_request["id"]]["status"] == "denied"
    assert rows[approved_request["id"]]["fulfilled_count"] == int(had_match)
    assert retry.status_code == 201
    assert [t["status"] for t in retry.json()["request"]["targets"]] == [
        "awaiting_consent"
    ]

    audit = await db.scalar(
        select(AuditLog).where(
            AuditLog.action == "evidence_participation_revoked",
            AuditLog.resource_id == str(camera_id),
        )
    )
    assert audit.actor_user_id == owner
    assert audit.detail["targets"] == 2


async def test_concurrent_camera_results_close_one_request(citizen, db):
    site_id, _ = await _site_with_agent(citizen)
    first_id = await _camera(citizen, site_id, "Entrada")
    second_id = await _camera(citizen, site_id, "Salida")
    request = EvidenceRequest(
        reporter_sub="concurrent-camera-closure",
        lat=LIMA["latitude"],
        lon=LIMA["longitude"],
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        search_mode="retro",
    )
    db.add(request)
    await db.flush()
    withdrawn = EvidenceRequestTarget(
        request_id=request.id, camera_id=first_id, status="consented"
    )
    reviewed = EvidenceRequestTarget(
        request_id=request.id, camera_id=second_id, status="consented"
    )
    db.add_all([withdrawn, reviewed])
    await db.commit()

    async with SessionLocal() as first, SessionLocal() as second:
        first_request = await first.get(EvidenceRequest, request.id)
        first_target = await first.get(EvidenceRequestTarget, withdrawn.id)
        first_target.status = "denied"
        await refresh_request_status(first, first_request)

        second_request = await second.get(EvidenceRequest, request.id)
        second_target = await second.get(EvidenceRequestTarget, reviewed.id)
        second_target.status = "no_match"
        second_pid = await second.scalar(text("SELECT pg_backend_pid()"))
        finish = asyncio.create_task(refresh_request_status(second, second_request))
        try:
            async with asyncio.timeout(5):
                while not finish.done():
                    if await db.scalar(
                        text("SELECT cardinality(pg_blocking_pids(:pid)) > 0"),
                        {"pid": second_pid},
                    ):
                        break
                    await asyncio.sleep(0.01)
            await first.commit()
            await asyncio.wait_for(finish, timeout=5)
            await second.commit()
        finally:
            if not finish.done():
                finish.cancel()
                await asyncio.gather(finish, return_exceptions=True)

    await db.refresh(request)
    assert request.status == "no_match"
