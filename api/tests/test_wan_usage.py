from datetime import UTC, datetime, timedelta

import pytest

from app.domains.vigilancia.models import AgentNetSample
from app.domains.vigilancia.wan_usage import compute_wan_series
from tests.test_scope_ledger import _clear_scope_overrides, _scope_override

BASE = datetime(2026, 12, 10, 12, 0, 0, tzinfo=UTC)


def _ts(minutes):
    return BASE + timedelta(minutes=minutes)


def test_compute_wan_series_deltas_from_cumulative_counters():
    samples = [
        (_ts(0), {"events": 1000, "heartbeat": 100}),
        (_ts(5), {"events": 3000, "heartbeat": 200}),
        (_ts(10), {"events": 6000, "heartbeat": 350}),
    ]
    out = compute_wan_series(samples, bucket_seconds=900)
    assert out["totals_per_op"]["events"] == 5000
    assert out["totals_per_op"]["heartbeat"] == 250
    assert out["total_bytes"] == 5250
    assert out["resets"] == 0
    assert out["samples"] == 3
    assert out["first_at"] == _ts(0).isoformat()
    assert out["last_at"] == _ts(10).isoformat()
    assert out["max_gap_seconds"] == 300


def test_compute_wan_series_reset_never_negative():
    # El edge reinicia sus contadores al arrancar: el delta jamás puede
    # ser negativo — los bytes post-reinicio cuentan desde cero.
    samples = [
        (_ts(0), {"events": 9000}),
        (_ts(5), {"events": 9500}),
        (_ts(10), {"events": 300}),  # reset: el edge rebotó
        (_ts(15), {"events": 800}),
    ]
    out = compute_wan_series(samples, bucket_seconds=900)
    assert out["resets"] == 1
    assert out["totals_per_op"]["events"] == 500 + 300 + 500
    for bucket in out["buckets"]:
        assert bucket["total_bytes"] >= 0


def test_compute_wan_series_buckets_aggregate_by_window():
    samples = [
        (_ts(1), {"events": 100}),
        (_ts(5), {"events": 200}),   # mismo bucket de 15 min
        (_ts(20), {"events": 500}),  # bucket siguiente
    ]
    out = compute_wan_series(samples, bucket_seconds=900)
    non_empty = [b for b in out["buckets"] if b["total_bytes"] > 0]
    assert len(non_empty) == 2
    assert non_empty[0]["bytes_per_op"]["events"] == 100
    assert non_empty[1]["bytes_per_op"]["events"] == 300


def test_compute_wan_series_empty_input():
    out = compute_wan_series([], bucket_seconds=900)
    assert out["buckets"] == []
    assert out["total_bytes"] == 0
    assert out["totals_per_op"] == {}


@pytest.mark.asyncio
async def test_staff_wan_usage_endpoint_returns_series(citizen, db):
    from app.domains.vigilancia.models import Agent, Site

    site = Site(owner_user_id="citizen-test-1", name="Casa", type="home")
    db.add(site)
    await db.flush()
    agent = Agent(
        site_id=site.id,
        kind="box",
        device_key_hash="dk-wan-test",
        status="online",
    )
    db.add(agent)
    await db.flush()
    agent_id = agent.id
    for minutes, events in [(0, 1000), (5, 4000), (10, 9000)]:
        db.add(
            AgentNetSample(
                agent_id=agent_id,
                counters={"events": events, "heartbeat": 50},
                ts=_ts(minutes),
            )
        )
    await db.commit()

    try:
        _scope_override(actor="platform-reviewer", districts=None)
        response = await citizen.get(
            f"/vigilancia/staff/agents/{agent_id}/wan-usage/",
            params={"hours": 24 * 365, "bucket_minutes": 15},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["agent_id"] == agent_id
        assert body["totals_per_op"]["events"] == 8000
        assert body["samples"] == 3
        assert body["resets"] == 0
        assert body["buckets"]
    finally:
        _clear_scope_overrides()


@pytest.mark.asyncio
async def test_wan_usage_fail_closed_for_citizen(citizen, db):
    _clear_scope_overrides()
    response = await citizen.get("/vigilancia/staff/agents/54/wan-usage/")
    assert response.status_code in (401, 403)


@pytest.mark.asyncio
async def test_staff_wan_usage_empty_agent_returns_zero_series(citizen, db):
    try:
        _scope_override(actor="platform-reviewer", districts=None)
        response = await citizen.get(
            "/vigilancia/staff/agents/99999/wan-usage/",
            params={"hours": 24},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["total_bytes"] == 0
        assert body["samples"] == 0
    finally:
        _clear_scope_overrides()
