"""Tests medición WAN atribuible (track 1): heartbeat con net_bytes."""

import pytest

from tests.test_vigilancia import _site_and_camera  # noqa

pytestmark = pytest.mark.asyncio


async def test_heartbeat_persists_net_bytes(citizen, db):
    from sqlalchemy import select

    from app.domains.vigilancia.models import AgentNetSample

    _, agent_id, headers = await _site_and_camera(citizen)
    counters = {"events": 1024, "clips": 4096, "heartbeat": 128}
    r = await citizen.post(
        "/vigilancia/edge/heartbeat/", json={"net_bytes": counters}, headers=headers
    )
    assert r.status_code == 200, r.text

    rows = (
        (
            await db.execute(
                select(AgentNetSample).where(AgentNetSample.agent_id == agent_id)
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 1
    assert rows[0].counters == counters


async def test_heartbeat_sin_net_bytes_no_rompe(citizen, db):
    """Compatibilidad hacia atrás: edges viejos sin el campo siguen
    heartbeateando sin crear filas."""
    from sqlalchemy import select

    from app.domains.vigilancia.models import AgentNetSample

    _, agent_id, headers = await _site_and_camera(citizen)
    r = await citizen.post("/vigilancia/edge/heartbeat/", json={}, headers=headers)
    assert r.status_code == 200, r.text
    rows = (
        (await db.execute(select(AgentNetSample))).scalars().all()
    )
    assert rows == []


async def test_heartbeat_net_bytes_filtra_basura(citizen, db):
    from sqlalchemy import select

    from app.domains.vigilancia.models import AgentNetSample

    _, agent_id, headers = await _site_and_camera(citizen)
    r = await citizen.post(
        "/vigilancia/edge/heartbeat/",
        json={"net_bytes": {"events": 100, "malo": "no-es-numero", "negativo": -5}},
        headers=headers,
    )
    assert r.status_code == 200
    rows = (
        (
            await db.execute(
                select(AgentNetSample).where(AgentNetSample.agent_id == agent_id)
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 1
    assert rows[0].counters == {"events": 100}
