"""Re-provisioning idempotente de agents (M-fix).

Antes: cada POST /agents/register/ creaba una fila nueva — re-correr
el wizard apilaba agents zombie en `provisioning` (en prod: 4 filas
en el mismo minuto en un sitio, y un duplicado compitiendo con el
agente real de otro). Ahora el register reutiliza el agente en
provisioning que jamás conectó, rotando su device_key.
"""

INGEST = "dev-ingest-key-amasuia-local-32ch"


async def _site(citizen) -> int:
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Casa", "type": "home", "lat": -12.0, "lon": -77.0},
    )
    return r.json()["id"]


async def test_register_reuse_provisioning_never_connected(citizen):
    site_id = await _site(citizen)
    r1 = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    assert r1.status_code in (200, 201)
    first = r1.json()

    # Re-run del setup (doble click / wizard reinstalado): mismo agente,
    # key rotada, sin fila duplicada.
    r2 = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    second = r2.json()
    assert second["agent_id"] == first["agent_id"]
    assert second.get("reused") is True
    assert second["device_key"] != first["device_key"]

    # La key vieja quedó invalidada; la nueva autentica.
    old = {"X-Ingest-Key": INGEST, "X-Device-Key": first["device_key"]}
    r = await citizen.post("/vigilancia/edge/heartbeat/", json={}, headers=old)
    assert r.status_code == 401
    new = {"X-Ingest-Key": INGEST, "X-Device-Key": second["device_key"]}
    r = await citizen.post("/vigilancia/edge/heartbeat/", json={}, headers=new)
    assert r.status_code == 200


async def test_register_creates_new_after_first_connected(citizen):
    """Un segundo box genuino no se ve afectado: si el primero ya hizo
    heartbeat (salió de provisioning), register crea fila nueva."""
    site_id = await _site(citizen)
    r1 = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    first = r1.json()

    edge = {"X-Ingest-Key": INGEST, "X-Device-Key": first["device_key"]}
    r = await citizen.post("/vigilancia/edge/heartbeat/", json={}, headers=edge)
    assert r.status_code == 200

    r2 = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    second = r2.json()
    assert second["agent_id"] != first["agent_id"]
    assert not second.get("reused")


async def test_register_foreign_site_404(citizen):
    r = await citizen.post(
        "/vigilancia/agents/register/?site_id=99999", json={"kind": "box"}
    )
    assert r.status_code == 404
