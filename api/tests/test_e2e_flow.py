"""E2E: el flujo completo del producto en un solo recorrido.

Onboarding ciudadano → registro de agente → pinning de pubkey →
ingesta firmada con snapshot → incidente → cadena de custodia →
verificación de evidencia → ancla firmada → consentimiento municipal
→ scope institucional → digest/stats. Si una pieza de la promesa
("zero-access", "evidencia verificable", "doble opt-in") se rompe,
este test lo grita."""

import base64
from datetime import UTC, datetime

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)
from sqlalchemy import select

from app.main import app

ADMIN = {"X-Admin-API-Key": "dev-admin-key-amasuia-local-32chars"}
INGEST = "dev-ingest-key-amasuia-local-32ch"
SNAP = b"\xff\xd8\xff\xe0jpeg-fake-e2e" * 20  # ~500B de "JPEG"


@pytest.mark.usefixtures("verified_report_phone")
async def test_e2e_full_journey(citizen, client, db, tmp_path, monkeypatch):
    from app.config import settings
    from app.domains.vigilancia import evidence
    from app.domains.vigilancia.models import (
        Agent,
        ChainAnchor,
        Event,
        Incident,
        IncidentEvent,
        Site,
    )

    monkeypatch.setattr(settings, "evidence_storage_dir", str(tmp_path))
    monkeypatch.setattr(settings, "s3_endpoint_url", "")
    anchor_priv = Ed25519PrivateKey.generate()
    monkeypatch.setattr(
        settings,
        "anchor_privkey",
        anchor_priv.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        ).hex(),
    )

    # --- 1. Onboarding: sitio federado + cámara + agente -------------
    r = await citizen.post(
        "/vigilancia/sites/",
        json={
            "name": "Casa E2E",
            "lat": -12.05,
            "lon": -77.04,
            "district_code": "150106",
            "municipal_opt_in": True,
            "contact_phone": "+51999111222",
        },
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    device_key = r.json()["device_key"]
    edge = {"X-Ingest-Key": INGEST, "X-Device-Key": device_key}
    r = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={"name": "Patio", "brand": "dahua", "lat": -12.05, "lon": -77.04},
    )
    cam_id = r.json()["id"]

    # --- 2. Heartbeat: pinning de la pubkey del edge ------------------
    edge_priv = Ed25519PrivateKey.generate()
    edge_pub = (
        edge_priv.public_key()
        .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        .hex()
    )
    r = await citizen.post(
        "/vigilancia/edge/heartbeat/",
        json={"caps": {"evidence_pubkey": edge_pub}},
        headers=edge,
    )
    assert r.status_code == 200
    agent = (
        await db.execute(select(Agent).where(Agent.site_id == site_id))
    ).scalar_one()
    assert agent.evidence_pubkey == edge_pub
    # Rotación rechazada: segunda pubkey no reemplaza la pinneada.
    other_pub = (
        Ed25519PrivateKey.generate()
        .public_key()
        .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        .hex()
    )
    await citizen.post(
        "/vigilancia/edge/heartbeat/",
        json={"caps": {"evidence_pubkey": other_pub}},
        headers=edge,
    )
    await db.refresh(agent)
    assert agent.evidence_pubkey == edge_pub

    # --- 3. Ingesta firmada con snapshot ------------------------------
    ts1 = datetime.now(UTC)
    objects = [{"class": "person", "score": 0.92}]
    snap_b64 = base64.b64encode(SNAP).decode()
    snap_sha = evidence.snapshot_sha(snap_b64)
    chash = evidence.content_hash(cam_id, ts1, "ivs", objects, snap_sha)
    sig = edge_priv.sign(chash.encode()).hex()
    r = await citizen.post(
        "/vigilancia/ingest/events/",
        headers=edge,
        json={
            "events": [
                {
                    "camera_id": cam_id,
                    "ts": ts1.isoformat(),
                    "source": "ivs",
                    "objects": objects,
                    "snapshot_b64": snap_b64,
                    "signature_sha256": chash,
                    "signature_ed25519": sig,
                    "severity_tentative": "high",
                }
            ]
        },
    )
    assert r.json()["statuses"] == ["accepted"]
    ev1 = (
        await db.execute(
            select(Event).where(Event.camera_id == cam_id).order_by(Event.id.desc())
        )
    ).scalar_one()
    assert ev1.signature_valid is True
    assert ev1.chain_hash
    # El binario quedó en storage bajo su key
    assert (tmp_path / ev1.snapshot_key).exists()

    # --- 4. Incidente + cadena enlazada --------------------------------
    inc_id = (
        await db.execute(
            select(IncidentEvent.incident_id).where(IncidentEvent.event_id == ev1.id)
        )
    ).scalar_one()
    incident = await db.get(Incident, inc_id)
    assert incident.kind == "intrusion"
    assert incident.district_code == "150106"

    ts2 = datetime.now(UTC)
    r = await citizen.post(
        "/vigilancia/ingest/events/",
        headers=edge,
        json={
            "events": [
                {
                    "camera_id": cam_id,
                    "ts": ts2.isoformat(),
                    "source": "ivs",
                    "objects": objects,
                }
            ]
        },
    )
    ev2 = (
        await db.execute(
            select(Event)
            .where(Event.camera_id == cam_id)
            .order_by(Event.id.desc())
            .limit(1)
        )
    ).scalar_one()
    assert ev2.prev_chain_hash == ev1.chain_hash  # eslabón real

    # --- 5. Verificación de evidencia (staff) --------------------------
    r = await client.get(f"/vigilancia/evidence/verify/{ev1.id}", headers=ADMIN)
    v = r.json()
    assert v["content_integrity"] is True
    assert v["signature_valid"] is True
    assert v["chain_ok"] is True

    # --- 6. Ancla de cadena + publicación externa -----------------------
    from app.worker import sweep_chain_anchors

    assert await sweep_chain_anchors() == 1
    anchor = (
        await db.execute(select(ChainAnchor).where(ChainAnchor.site_id == site_id))
    ).scalar_one()
    va = await evidence.verify_anchor(db, anchor)
    assert va["signature_valid"] is True and va["head_event_ok"] is True
    # Exportable vía API para el owner
    r = await citizen.get(f"/vigilancia/evidence/anchors/?site_id={site_id}")
    assert r.json()[0]["chain_head"] == anchor.chain_head
    r = await client.get("/vigilancia/evidence/anchor-pubkey/")
    assert r.json()["pubkey_ed25519"]

    # --- 7. Doble opt-in: staff ve solo sitios federados de su distrito -
    from app.core.auth import StaffScope, police_scope, staff_scope

    app.dependency_overrides[staff_scope] = lambda: StaffScope(
        "police-1", frozenset({"150106"})
    )
    app.dependency_overrides[police_scope] = app.dependency_overrides[staff_scope]
    r = await client.get("/vigilancia/incidents/active/")
    assert any(i["id"] == inc_id for i in r.json())
    # Fuera de distrito → invisible
    app.dependency_overrides[staff_scope] = lambda: StaffScope(
        "police-2", frozenset({"150101"})
    )
    app.dependency_overrides[police_scope] = app.dependency_overrides[staff_scope]
    r = await client.get("/vigilancia/incidents/active/")
    assert not any(i["id"] == inc_id for i in r.json())
    r = await client.get(f"/vigilancia/incidents/{inc_id}/")
    assert r.status_code == 404  # ni siquiera se revela que existe
    # Sin distritos en el JWT → fail closed
    app.dependency_overrides[staff_scope] = lambda: StaffScope("police-3", set())
    app.dependency_overrides[police_scope] = app.dependency_overrides[staff_scope]
    r = await client.get("/vigilancia/incidents/active/")
    assert r.json() == []
    app.dependency_overrides.pop(staff_scope, None)
    app.dependency_overrides.pop(police_scope, None)

    # --- 8. Revocación de consentimiento --------------------------------
    site = await db.get(Site, site_id)
    site.municipal_opt_in = False
    await db.commit()
    app.dependency_overrides[staff_scope] = lambda: StaffScope(
        "police-1", frozenset({"150106"})
    )
    app.dependency_overrides[police_scope] = app.dependency_overrides[staff_scope]
    r = await client.get("/vigilancia/incidents/active/")
    assert not any(i["id"] == inc_id for i in r.json())
    app.dependency_overrides.pop(staff_scope, None)
    app.dependency_overrides.pop(police_scope, None)

    # --- 9. Reporte ciudadano encadenado + stats -------------------------
    r = await citizen.post(
        "/vigilancia/incidents/report/",
        json={"description": "ruido raro", "camera_id": cam_id},
    )
    assert r.status_code == 200
    rep_ev = (
        await db.execute(select(Event).where(Event.source == "citizen_report"))
    ).scalar_one()
    assert rep_ev.chain_hash  # entra en el ledger, no lo rompe

    from app.worker import sweep_stats_hourly

    assert await sweep_stats_hourly() >= 1
    r = await client.get("/vigilancia/dashboard/trends/?hours=24", headers=ADMIN)
    assert r.status_code == 200


async def test_e2e_heartbeat_no_ping_for_offline(citizen, client, db):
    """B7: el heartbeat del agente no marca vivas las cámaras caídas;
    cameras_status explícito sí actualiza el estado real."""
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Casa HB", "lat": -12.05, "lon": -77.04},
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    edge = {"X-Ingest-Key": INGEST, "X-Device-Key": r.json()["device_key"]}
    r = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}", json={"name": "C1"}
    )
    cam_id = r.json()["id"]

    from app.domains.vigilancia.models import Camera

    cam = await db.get(Camera, cam_id)
    cam.status = "offline"  # signal_lost la marcó
    await db.commit()

    r = await citizen.post("/vigilancia/edge/heartbeat/", json={}, headers=edge)
    assert r.status_code == 200
    await db.refresh(cam)
    assert not (cam.caps or {}).get("last_ping")  # no "en línea" falsa

    # Reporte explícito por cámara: "ok" la reactiva y sí le da ping
    r = await citizen.post(
        "/vigilancia/edge/heartbeat/",
        json={"cameras_status": {str(cam_id): "ok"}},
        headers=edge,
    )
    await db.refresh(cam)
    assert cam.status == "active"
    assert cam.caps["last_ping"]


async def test_e2e_anchor_published_externally(citizen, db, tmp_path, monkeypatch):
    """El ancla se publica fuera de la DB: S3 (mockeado) y/o webhook."""
    import json as _json

    from app.config import settings
    from app.domains.vigilancia import evidence  # noqa: F401
    from app.domains.vigilancia.models import ChainAnchor, Event
    from app.worker import publish_anchor, sweep_chain_anchors

    anchor_priv = Ed25519PrivateKey.generate()
    monkeypatch.setattr(
        settings,
        "anchor_privkey",
        anchor_priv.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        ).hex(),
    )
    monkeypatch.setattr(settings, "anchor_publish_s3", True)
    monkeypatch.setattr(settings, "s3_endpoint_url", "https://s3.fake")

    published: dict = {}

    class _FakeS3:
        def put_object(self, Bucket, Key, Body, ContentType):
            published["key"] = Key
            published["body"] = _json.loads(Body)

    import boto3

    monkeypatch.setattr(boto3, "client", lambda *a, **k: _FakeS3())

    # sitio + evento encadenado
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Sitio", "lat": -12.0, "lon": -77.0},
    )
    assert r.status_code in (200, 201), r.text
    site_id = r.json()["id"]
    # evento encadenado — el anclaje solo cuenta eventos con chain_hash
    from app.domains.vigilancia import service
    from app.domains.vigilancia.models import Camera

    cam = Camera(site_id=site_id, name="c")
    db.add(cam)
    await db.flush()
    ev = Event(
        camera_id=cam.id,
        site_id=site_id,
        ts=datetime.now(UTC),
        source="push",
    )
    db.add(ev)
    await db.flush()
    await service.link_event_to_chain(db, ev)
    await db.commit()

    assert await sweep_chain_anchors() == 1
    assert "key" in published
    assert published["key"].startswith(f"public/anchors/site-{site_id}/")
    assert published["body"]["algo"] == "ed25519"
    assert published["body"]["signature"]
    anchor = (await db.execute(select(ChainAnchor))).scalar_one()
    assert published["body"]["chain_head"] == anchor.chain_head

    # publish_anchor es best-effort: fallo externo no revienta
    monkeypatch.setattr(
        boto3,
        "client",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("s3 caído")),
    )
    await publish_anchor(anchor)  # no debe levantar excepción


async def test_e2e_encrypted_event_signature_over_ciphertext(
    citizen, client, db, tmp_path, monkeypatch
):
    """Regresión do bug de integridade E2E: o edge passou a assinar o
    snapshot_b64 FINAL (ciphertext) — a API recomputa o content-hash
    do blob armazenado e deve dar signature_valid E content_integrity.

    Antes o edge assinava o plaintext: todo evento E2E reportava
    content_integrity=false em /evidence/verify/."""
    from app.config import settings
    from app.domains.vigilancia import evidence
    from app.domains.vigilancia.models import Event

    monkeypatch.setattr(settings, "evidence_storage_dir", str(tmp_path))
    monkeypatch.setattr(settings, "s3_endpoint_url", "")

    # Site + agente + câmera + heartbeat com pubkey pinada
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Casa E2E-enc", "lat": -12.05, "lon": -77.04},
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    device_key = r.json()["device_key"]
    edge = {"X-Ingest-Key": INGEST, "X-Device-Key": device_key}
    r = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={"name": "Patio", "brand": "dahua"},
    )
    cam_id = r.json()["id"]

    edge_priv = Ed25519PrivateKey.generate()
    edge_pub = (
        edge_priv.public_key()
        .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        .hex()
    )
    r = await citizen.post(
        "/vigilancia/edge/heartbeat/",
        json={"caps": {"evidence_pubkey": edge_pub}},
        headers=edge,
    )
    assert r.status_code == 200

    # Evento E2E: snapshot_b64 = ciphertext (o que o edge envia após
    # encrypt_for); assinatura sobre ESSE b64 — novo comportamento.
    ciphertext_b64 = base64.b64encode(b"\x9f\xe2ciphertext-blob" * 30).decode()
    snap_sha = evidence.snapshot_sha(ciphertext_b64)
    ts = datetime.now(UTC)
    objects = [{"class": "person", "score": 0.9}]
    chash = evidence.content_hash(cam_id, ts, "ivs", objects, snap_sha)
    sig = edge_priv.sign(chash.encode()).hex()

    r = await citizen.post(
        "/vigilancia/ingest/events/",
        headers=edge,
        json={
            "events": [
                {
                    "camera_id": cam_id,
                    "ts": ts.isoformat(),
                    "source": "ivs",
                    "objects": objects,
                    "snapshot_b64": ciphertext_b64,
                    "enc_scheme": "e2e-v1",
                    "wrapped_keys": {"citizen": "ab" * 48},
                    "signature_sha256": chash,
                    "signature_ed25519": sig,
                }
            ]
        },
    )
    assert r.json()["statuses"] == ["accepted"]

    ev = (
        await db.execute(
            select(Event).where(Event.camera_id == cam_id).order_by(Event.id.desc())
        )
    ).scalar_one()
    assert ev.signature_valid is True
    assert ev.enc_scheme == "e2e-v1"

    # A verificação pública deve dar as DUAS bandeiras verdes —
    # antes content_integrity era false porque o hash era do plaintext.
    r = await client.get(f"/vigilancia/evidence/verify/{ev.id}", headers=ADMIN)
    v = r.json()
    assert v["signature_valid"] is True
    assert v["content_integrity"] is True
    assert v["edge_claimed_hash"] == chash
    assert v["content_hash"] == chash
