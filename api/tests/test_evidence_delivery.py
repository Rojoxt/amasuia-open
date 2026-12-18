"""Tests T35/T36/T38: entrega controlada de evidencia + PDF denuncia.

- Enlaces firmados con TTL, conteo de descargas, revocación (N7)
- Emisión solo con rol de autoridad (require_police — admin key en tests)
- PDF de denuncia con folio sha256 recomputable
"""

import base64
from datetime import UTC, datetime

ADMIN = {"X-Admin-API-Key": "dev-admin-key-amasuia-local-32chars"}
INGEST = "dev-ingest-key-amasuia-local-32ch"

_SNAPSHOT_B64 = base64.b64encode(b"\xff\xd8\xff\xe0fake-jpeg").decode()


async def _incident_with_event(citizen) -> tuple[int, int]:
    """Sitio+agente+cámara+evento → devuelve (incident_id, event_id)."""
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Casa", "type": "home", "lat": -12.0, "lon": -77.0},
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    device_key = r.json()["device_key"]
    r = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}", json={"name": "Cam"}
    )
    camera_id = r.json()["id"]
    ev = {
        "camera_id": camera_id,
        "ts": datetime.now(UTC).isoformat(),
        "source": "ivs",
        "objects": [{"class": "person", "score": 0.9}],
        "snapshot_b64": _SNAPSHOT_B64,
        "signature_sha256": "d" * 64,
    }
    r = await citizen.post(
        "/vigilancia/ingest/events/",
        json={"events": [ev]},
        headers={"X-Ingest-Key": INGEST, "X-Device-Key": device_key},
    )
    assert r.json()["accepted"] == 1

    r = await citizen.get("/vigilancia/incidents/", headers=ADMIN)
    inc_id = r.json()[0]["id"]
    r = await citizen.get(f"/vigilancia/incidents/{inc_id}/", headers=ADMIN)
    return inc_id, r.json()["events"][0]["id"]


async def test_evidence_url_requires_auth(client):
    r = await client.post("/vigilancia/staff/events/1/evidence-url/", json={})
    assert r.status_code in (401, 403)


async def test_issue_snapshot_url_and_download(citizen, client):
    inc_id, ev_id = await _incident_with_event(citizen)
    r = await client.post(
        f"/vigilancia/staff/events/{ev_id}/evidence-url/",
        json={"kind": "snapshot"},
        headers=ADMIN,
    )
    assert r.status_code == 200, r.text
    url = r.json()["url"]

    r = await client.get(url)
    assert r.status_code == 200
    assert r.content == base64.b64decode(_SNAPSHOT_B64)

    # conteo de descargas auditado
    r = await client.get(
        f"/vigilancia/staff/evidence-deliveries/?incident_id={inc_id}",
        headers=ADMIN,
    )
    d = r.json()[0]
    assert d["downloads"] == 1 and d["kind"] == "snapshot"
    assert d["first_download_at"] is not None

    # segunda descarga también cuenta
    r = await client.get(url)
    assert r.status_code == 200
    r = await client.get(
        f"/vigilancia/staff/evidence-deliveries/?incident_id={inc_id}",
        headers=ADMIN,
    )
    assert r.json()[0]["downloads"] == 2


async def test_clip_url_404_when_no_clip(citizen, client):
    _, ev_id = await _incident_with_event(citizen)
    r = await client.post(
        f"/vigilancia/staff/events/{ev_id}/evidence-url/",
        json={"kind": "clip"},
        headers=ADMIN,
    )
    assert r.status_code == 404


async def test_revoked_url_stops_serving(citizen, client):
    _, ev_id = await _incident_with_event(citizen)
    r = await client.post(
        f"/vigilancia/staff/events/{ev_id}/evidence-url/",
        json={"kind": "snapshot"},
        headers=ADMIN,
    )
    delivery_id, url = r.json()["delivery_id"], r.json()["url"]

    r = await client.post(
        f"/vigilancia/staff/evidence-deliveries/{delivery_id}/revoke/",
        headers=ADMIN,
    )
    assert r.json()["revoked"] is True

    r = await client.get(url)
    assert r.status_code == 403


async def test_bad_token_404(client):
    r = await client.get("/vigilancia/media/token-inexistente")
    assert r.status_code == 404


async def test_complaint_pdf_with_folio(citizen, client):
    inc_id, _ = await _incident_with_event(citizen)
    r = await client.post(
        f"/vigilancia/staff/incidents/{inc_id}/complaint/", headers=ADMIN
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["folio"]) == 64

    r = await client.get(body["url"])
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.content[:5] == b"%PDF-"


async def test_evidence_package(citizen, client):
    inc_id, _ = await _incident_with_event(citizen)
    r = await client.post(
        f"/vigilancia/staff/incidents/{inc_id}/evidence-package/",
        headers=ADMIN,
    )
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert len(items) == 1  # snapshot sí, clip no
    assert items[0]["kind"] == "snapshot"
    r = await client.get(items[0]["url"])
    assert r.status_code == 200
