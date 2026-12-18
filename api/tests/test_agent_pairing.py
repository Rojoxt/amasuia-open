"""Pairing de edge (QR web → APK): rota device_key y devuelve payload."""

INGEST = "dev-ingest-key-amasuia-local-32ch"


async def _site_and_agent(citizen):
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Casa", "type": "home", "lat": -12.0, "lon": -77.0},
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    return site_id, r.json()


async def test_pairing_returns_payload_and_rotates_key(citizen):
    _, agent = await _site_and_agent(citizen)
    old_key = agent["device_key"]

    r = await citizen.post(f"/vigilancia/agents/{agent['agent_id']}/pairing/")
    assert r.status_code == 200
    body = r.json()
    assert body["v"] == 1
    assert body["agent_id"] == agent["agent_id"]
    assert body["api_base"].startswith("http")
    assert body["ingest_api_key"]
    new_key = body["device_key"]
    assert new_key and new_key != old_key

    # Rotación con gracia: la vieja sigue viva mientras la nueva no se
    # use — generar el código sin completar el pareo no brickea el box.
    old = {"X-Ingest-Key": INGEST, "X-Device-Key": old_key}
    r = await citizen.post("/vigilancia/edge/heartbeat/", json={}, headers=old)
    assert r.status_code == 200

    # El primer uso de la nueva la promueve: la vieja muere ahí mismo.
    edge = {"X-Ingest-Key": INGEST, "X-Device-Key": new_key}
    r = await citizen.post("/vigilancia/edge/heartbeat/", json={}, headers=edge)
    assert r.status_code == 200
    r = await citizen.post("/vigilancia/edge/heartbeat/", json={}, headers=old)
    assert r.status_code == 401


async def test_pairing_forbidden_on_foreign_agent(citizen):
    _, agent = await _site_and_agent(citizen)
    from app.core.auth import require_user
    from app.main import app

    app.dependency_overrides[require_user] = lambda: {
        "sub": "otro-vecino",
        "products": ["amasuia"],
    }
    try:
        r = await citizen.post(f"/vigilancia/agents/{agent['agent_id']}/pairing/")
        assert r.status_code == 403
    finally:
        app.dependency_overrides[require_user] = lambda: {
            "sub": "citizen-test-1",
            "products": ["amasuia"],
        }


async def test_pairing_unknown_agent_404(citizen):
    r = await citizen.post("/vigilancia/agents/99999/pairing/")
    assert r.status_code == 404


async def test_retired_key_marks_stale_key_seen(citizen, db):
    """401-loop detection: tras rotar, el edge con pairing obsoleto
    presenta la key retirada — el API la reconoce y marca al agente
    para que el watchdog lo diagnostique como desvinculado."""
    from sqlalchemy import select

    from app.core.device_auth import hash_device_key
    from app.domains.vigilancia.models import Agent

    _, agent = await _site_and_agent(citizen)
    old_key = agent["device_key"]
    r = await citizen.post(f"/vigilancia/agents/{agent['agent_id']}/pairing/")
    new_key = r.json()["device_key"]

    # Completar rotación: primer uso de la nueva → la vieja se retira.
    edge_new = {"X-Ingest-Key": INGEST, "X-Device-Key": new_key}
    r = await citizen.post("/vigilancia/edge/heartbeat/", json={}, headers=edge_new)
    assert r.status_code == 200

    a = (
        await db.execute(select(Agent).where(Agent.id == agent["agent_id"]))
    ).scalar_one()
    assert a.retired_device_key_hash == hash_device_key(old_key)
    assert a.stale_key_seen_at is None

    # El edge obsoleto insiste con la key retirada → 401, pero marcado.
    edge_old = {"X-Ingest-Key": INGEST, "X-Device-Key": old_key}
    r = await citizen.post("/vigilancia/edge/heartbeat/", json={}, headers=edge_old)
    assert r.status_code == 401
    await db.refresh(a)
    assert a.stale_key_seen_at is not None
    assert a.stale_key_seen_at >= a.last_seen_at


async def test_unknown_key_does_not_mark_anything(citizen, db):
    """Una key que nunca fue válida (ruido/ataque) no marca a nadie —
    solo las retiradas por rotación son diagnóstico de desvínculo."""
    from sqlalchemy import select

    from app.domains.vigilancia.models import Agent

    _, agent = await _site_and_agent(citizen)
    bad = {"X-Ingest-Key": INGEST, "X-Device-Key": "key-que-nunca-existio"}
    r = await citizen.post("/vigilancia/edge/heartbeat/", json={}, headers=bad)
    assert r.status_code == 401
    a = (
        await db.execute(select(Agent).where(Agent.id == agent["agent_id"]))
    ).scalar_one()
    assert a.stale_key_seen_at is None
