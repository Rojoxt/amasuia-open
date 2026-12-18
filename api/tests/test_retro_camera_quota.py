import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, text

from app.database import SessionLocal
from app.domains.vigilancia import requests_api
from app.domains.vigilancia.models import EvidenceRequestTarget
from tests.test_evidence_requests import LIMA, _as_user, _camera, _site_with_agent


async def test_camera_quota_serializes_distinct_reporters(citizen, db, monkeypatch):
    monkeypatch.setattr(requests_api, "RETRO_CAMERA_DAILY_CAP", 1)
    with _as_user("quota-camera-owner"):
        site_id, _ = await _site_with_agent(citizen)
        camera_id = await _camera(citizen, site_id)
    now = datetime.now(UTC)
    params = {
        **LIMA,
        "reporter_phone": None,
        "radius_m": 300,
        "note": None,
        "incident_id": None,
        "ts_from": now - timedelta(hours=2),
        "ts_to": now - timedelta(hours=1),
    }
    async with SessionLocal() as first, SessionLocal() as second:
        request, created, targets = await requests_api.issue_evidence_request(
            first, reporter_sub="quota-first", **params
        )
        assert created
        assert [target.camera_id for target in targets] == [camera_id]

        second_pid = await second.scalar(text("SELECT pg_backend_pid()"))
        contender = asyncio.create_task(
            requests_api.issue_evidence_request(
                second, reporter_sub="quota-second", **params
            )
        )
        try:
            async with asyncio.timeout(5):
                while not contender.done():
                    blocked = await db.scalar(
                        text("SELECT cardinality(pg_blocking_pids(:pid)) > 0"),
                        {"pid": second_pid},
                    )
                    if blocked:
                        break
                    await asyncio.sleep(0.01)
            await first.commit()
            _, second_created, second_targets = await asyncio.wait_for(
                contender, timeout=5
            )
            await second.commit()
        finally:
            if not contender.done():
                contender.cancel()
                await asyncio.gather(contender, return_exceptions=True)

    assert second_created
    assert not second_targets
    total = await db.scalar(
        select(func.count(EvidenceRequestTarget.id)).where(
            EvidenceRequestTarget.camera_id == camera_id
        )
    )
    assert total == 1
    with _as_user("quota-second"):
        detail = await citizen.get(f"/vigilancia/evidence-requests/{request.id}/")
    assert detail.status_code == 404
