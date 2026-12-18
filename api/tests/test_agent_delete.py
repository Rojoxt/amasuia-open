"""DELETE /vigilancia/agents/{id}/ — retiro de edges con regla de custodia.

Misma invariante que las cámaras: con evidencia el borrado es lógico
('removed' + decommission — la fila sobrevive por la cadena de custodia
pero la device_key muere); sin evidencia es físico (huérfano accidental).
"""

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


async def test_delete_orphan_agent_hard_deletes(citizen):
    """El caso real: edge registrado por error, nunca conectado."""
    _, agent = await _site_and_agent(citizen)
    aid = agent["agent_id"]

    # visible antes del borrado
    r = await citizen.get("/vigilancia/agents/my/")
    assert aid in [a["id"] for a in r.json()]

    r = await citizen.delete(f"/vigilancia/agents/{aid}/")
    assert r.status_code == 204

    # desaparece del inventario y no se puede volver a borrar (404)
    r = await citizen.get("/vigilancia/agents/my/")
    assert aid not in [a["id"] for a in r.json()]
    r = await citizen.delete(f"/vigilancia/agents/{aid}/")
    assert r.status_code == 404


async def test_delete_agent_with_evidence_soft_deletes(citizen, db):
    """Con evidencia firmada la fila sobrevive (custodia) pero queda
    retirada del inventario y su device_key muere al instante."""
    from sqlalchemy import select

    from app.domains.vigilancia.models import Agent

    site_id, agent = await _site_and_agent(citizen)
    aid = agent["agent_id"]
    key = agent["device_key"]

    # El edge conecta y genera un evento con evidencia.
    edge = {"X-Ingest-Key": INGEST, "X-Device-Key": key}
    r = await citizen.post("/vigilancia/edge/heartbeat/", json={}, headers=edge)
    assert r.status_code == 200
    r = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={"name": "cam1", "brand": "dahua"},
    )
    assert r.status_code in (200, 201)
    cam_id = r.json()["id"]
    r = await citizen.post(
        "/vigilancia/ingest/events/",
        json={
            "events": [{
                "camera_id": cam_id,
                "ts": "2026-12-04T03:00:00+00:00",
                "source": "motion",
                "objects": [{"class": "person", "score": 0.9, "bbox": [1, 2, 3, 4]}],
                "signature_sha256": "bb" * 32,
            }]
        },
        headers=edge,
    )
    assert r.status_code in (200, 201), r.text

    r = await citizen.delete(f"/vigilancia/agents/{aid}/")
    assert r.status_code == 204

    # La fila sobrevive: retirada + decommissioned.
    a = (await db.execute(select(Agent).where(Agent.id == aid))).scalar_one()
    assert a.status == "removed"
    assert a.decommissioned_at is not None

    # Fuera del inventario del owner.
    r = await citizen.get("/vigilancia/agents/my/")
    assert aid not in [x["id"] for x in r.json()]

    # La device_key muere al instante — un edge retirado no ingiere.
    r = await citizen.post("/vigilancia/edge/heartbeat/", json={}, headers=edge)
    assert r.status_code == 403

    # Idempotente: re-borrar un retirado no revienta.
    r = await citizen.delete(f"/vigilancia/agents/{aid}/")
    assert r.status_code == 204


async def test_delete_agent_with_historical_evidence_target_soft_deletes(citizen, db):
    """Retira el agente que recibió una solicitud antes del cambio de cámara."""
    from datetime import UTC, datetime, timedelta

    from app.domains.vigilancia.models import (
        Agent,
        Camera,
        EvidenceRequest,
        EvidenceRequestTarget,
    )

    site_id, agent = await _site_and_agent(citizen)
    aid = agent["agent_id"]
    edge = {"X-Ingest-Key": INGEST, "X-Device-Key": agent["device_key"]}
    r = await citizen.post("/vigilancia/edge/heartbeat/", json={}, headers=edge)
    assert r.status_code == 200

    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    assert r.status_code == 200
    replacement_id = r.json()["agent_id"]

    camera = Camera(site_id=site_id, agent_id=aid, name="cam1")
    request = EvidenceRequest(
        reporter_sub="vecino",
        lat=-12.0,
        lon=-77.0,
        status="expired",
        expires_at=datetime.now(UTC) - timedelta(minutes=1),
    )
    db.add_all([camera, request])
    await db.flush()
    target = EvidenceRequestTarget(
        request_id=request.id, camera_id=camera.id, agent_id=aid, status="expired"
    )
    db.add(target)
    await db.flush()
    camera.agent_id = replacement_id
    await db.commit()

    r = await citizen.delete(f"/vigilancia/agents/{aid}/")
    assert r.status_code == 204

    retired_agent = await db.get(Agent, aid)
    assert retired_agent.status == "removed"
    assert retired_agent.decommissioned_at is not None
    saved_target = await db.get(
        EvidenceRequestTarget, target.id, populate_existing=True
    )
    assert saved_target.agent_id == aid
    assert saved_target.camera_id == camera.id
    assert saved_target.request_id == request.id
    assert saved_target.status == "expired"

    r = await citizen.get("/vigilancia/agents/my/")
    assert [a["id"] for a in r.json()] == [replacement_id]
    r = await citizen.post("/vigilancia/edge/heartbeat/", json={}, headers=edge)
    assert r.status_code == 403


async def test_delete_forbidden_on_foreign_agent(citizen):
    _, agent = await _site_and_agent(citizen)
    from app.core.auth import require_user
    from app.main import app

    app.dependency_overrides[require_user] = lambda: {
        "sub": "otro-vecino",
        "products": ["amasuia"],
    }
    try:
        r = await citizen.delete(f"/vigilancia/agents/{agent['agent_id']}/")
        assert r.status_code == 403
    finally:
        app.dependency_overrides[require_user] = lambda: {
            "sub": "citizen-test-1",
            "products": ["amasuia"],
        }


async def test_delete_unknown_agent_404(citizen):
    r = await citizen.delete("/vigilancia/agents/99999/")
    assert r.status_code == 404
