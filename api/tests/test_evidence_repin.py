"""Re-pin de evidence_pubkey autorizado por el owner (spec GEO-IA A0).

Sin autorización el heartbeat rechaza la rotación (anti-spoof); con
repin_requested el próximo heartbeat fija la clave nueva UNA vez.
"""

INGEST = "dev-ingest-key-amasuia-local-32ch"

KEY_A = "aa" * 32
KEY_B = "bb" * 32
KEY_C = "cc" * 32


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


def _hdr(key):
    return {"X-Ingest-Key": INGEST, "X-Device-Key": key}


async def test_heartbeat_rechaza_rotacion_sin_autorizacion(citizen):
    _, agent = await _site_and_agent(citizen)
    h = _hdr(agent["device_key"])
    # Pin inicial con KEY_A
    r = await citizen.post(
        "/vigilancia/edge/heartbeat/",
        json={"caps": {"evidence_pubkey": KEY_A}}, headers=h,
    )
    assert r.status_code == 200
    # El edge reinstalado anuncia KEY_B → rechazado, pin sigue en KEY_A
    r = await citizen.post(
        "/vigilancia/edge/heartbeat/",
        json={"caps": {"evidence_pubkey": KEY_B}}, headers=h,
    )
    assert r.status_code == 200
    rows = await citizen.get("/vigilancia/agents/my/")
    mine = [a for a in rows.json() if a["id"] == agent["agent_id"]][0]
    assert mine["caps"]["evidence_pubkey"] == KEY_A


async def test_repin_autorizado_rota_en_proximo_heartbeat(citizen, db):
    from sqlalchemy import select

    from app.domains.vigilancia.models import Agent

    _, agent = await _site_and_agent(citizen)
    h = _hdr(agent["device_key"])
    await citizen.post(
        "/vigilancia/edge/heartbeat/",
        json={"caps": {"evidence_pubkey": KEY_A}}, headers=h,
    )
    # Owner autoriza el re-pin
    r = await citizen.post(
        f"/vigilancia/agents/{agent['agent_id']}/evidence-key/repin/"
    )
    assert r.status_code == 200
    assert r.json()["status"] == "pending"
    # Segunda llamada es idempotente
    r = await citizen.post(
        f"/vigilancia/agents/{agent['agent_id']}/evidence-key/repin/"
    )
    assert r.json()["status"] == "already_pending"
    # El heartbeat con la clave nueva rota la pin y consume el flag
    r = await citizen.post(
        "/vigilancia/edge/heartbeat/",
        json={"caps": {"evidence_pubkey": KEY_B}}, headers=h,
    )
    assert r.status_code == 200
    ag = (
        await db.execute(select(Agent).where(Agent.id == agent["agent_id"]))
    ).scalar_one()
    assert ag.evidence_pubkey == KEY_B
    assert "repin_requested" not in (ag.caps or {})
    # La autorización era de UN uso: KEY_C vuelve a ser rechazada
    await citizen.post(
        "/vigilancia/edge/heartbeat/",
        json={"caps": {"evidence_pubkey": KEY_C}}, headers=h,
    )
    await db.refresh(ag)
    assert ag.evidence_pubkey == KEY_B


async def test_repin_forbidden_on_foreign_agent(citizen):
    _, agent = await _site_and_agent(citizen)
    from app.core.auth import require_user
    from app.main import app

    app.dependency_overrides[require_user] = lambda: {
        "sub": "otro-vecino",
        "products": ["amasuia"],
    }
    try:
        r = await citizen.post(
            f"/vigilancia/agents/{agent['agent_id']}/evidence-key/repin/"
        )
        assert r.status_code == 403
    finally:
        app.dependency_overrides[require_user] = lambda: {
            "sub": "citizen-test-1",
            "products": ["amasuia"],
        }


async def test_repin_unknown_agent_404(citizen):
    r = await citizen.post("/vigilancia/agents/99999/evidence-key/repin/")
    assert r.status_code == 404
