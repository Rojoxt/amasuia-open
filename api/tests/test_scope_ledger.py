"""Tests del batch de auditoría: scoping institucional (N6 real),
pinning de pubkey del edge, verificación de firma al ingerir,
anclas de cadena y los bugs B1-B4."""

import hashlib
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


async def _rig(citizen, *, opt_in=True, district="150106"):
    """Sitio + agente + cámara; devuelve (site_id, camera_id, edge_headers)."""
    r = await citizen.post(
        "/vigilancia/sites/",
        json={
            "name": "Casa",
            "lat": -12.05,
            "lon": -77.04,
            "district_code": district,
            "municipal_opt_in": opt_in,
            "contact_phone": "+51999111222",
        },
    )
    assert r.status_code in (200, 201)
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}",
        json={"kind": "box"},
    )
    device_key = r.json()["device_key"]
    r = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={"name": "Cam", "brand": "dahua"},
    )
    camera_id = r.json()["id"]
    headers = {"X-Ingest-Key": INGEST, "X-Device-Key": device_key}
    return site_id, camera_id, headers


async def _ingest(client, db, headers, camera_id, source="ivs", objects=None, **kw):
    from app.domains.vigilancia.models import Event

    ev = {
        "camera_id": camera_id,
        "ts": datetime.now(UTC).isoformat(),
        "source": source,
        "objects": objects,
        **kw,
    }
    r = await client.post(
        "/vigilancia/ingest/events/", json={"events": [ev]}, headers=headers
    )
    assert r.status_code == 200
    assert r.json()["accepted"] == 1
    return (
        await db.execute(
            select(Event)
            .where(Event.camera_id == camera_id)
            .order_by(Event.id.desc())
            .limit(1)
        )
    ).scalar_one()


async def _incident_for(db, event_id):
    """Incidente al que quedó ligado el evento (IncidentEvent link
    o first_event_id)."""
    from app.domains.vigilancia.models import Incident, IncidentEvent

    inc_id = (
        await db.execute(
            select(IncidentEvent.incident_id).where(IncidentEvent.event_id == event_id)
        )
    ).scalar_one_or_none()
    if inc_id:
        return await db.get(Incident, inc_id)
    return (
        await db.execute(select(Incident).where(Incident.first_event_id == event_id))
    ).scalar_one_or_none()


def _scope_override(actor="police-1", districts=frozenset({"150106"})):
    from app.core.auth import StaffScope, police_scope, staff_scope

    scope = StaffScope(actor, districts)
    app.dependency_overrides[staff_scope] = lambda: scope
    app.dependency_overrides[police_scope] = lambda: scope


def _clear_scope_overrides():
    from app.core.auth import police_scope, staff_scope

    app.dependency_overrides.pop(staff_scope, None)
    app.dependency_overrides.pop(police_scope, None)


# ---------------- B1: nearby alcanzable ---------------------------------


async def test_nearby_incidents_reachable(citizen):
    """Estaba declarado DESPUÉS de /incidents/{incident_id}/ — 'nearby'
    se parseaba como int → 422 permanente."""
    r = await citizen.get(
        "/vigilancia/incidents/nearby/?lat=-12.05&lon=-77.04&radius=5000",
        headers=ADMIN,
    )
    assert r.status_code == 200
    assert isinstance(r.json(), list)


# ---------------- B3/B4: kinds y correlación ----------------------------


async def test_vehicle_kind_from_coco_classes(citizen, db):
    """YOLO emite 'car', no 'vehicle' — el kind vehicle_zone era
    código muerto."""
    _, cam, edge = await _rig(citizen)
    ev = await _ingest(citizen, db, edge, cam, objects=[{"class": "car", "score": 0.9}])
    inc = await _incident_for(db, ev.id)
    assert inc.kind == "vehicle_zone"


async def test_signal_lost_does_not_swallow_intrusion(citizen, db):
    """Un signal_lost abierto ya no absorbe la intrusión real de los
    minutos siguientes — eran dos incidents distintos."""
    _, cam, edge = await _rig(citizen)
    ev1 = await _ingest(citizen, db, edge, cam, source="signal_lost")
    ev2 = await _ingest(
        citizen, db, edge, cam, objects=[{"class": "person", "score": 0.9}]
    )
    i1 = await _incident_for(db, ev1.id)
    i2 = await _incident_for(db, ev2.id)
    assert i1.id != i2.id
    assert i1.kind == "camera_signal_lost"
    assert i2.kind == "intrusion"


async def test_armed_intrusion_kind(citizen, db):
    _, cam, edge = await _rig(citizen)
    ev = await _ingest(
        citizen,
        db,
        edge,
        cam,
        objects=[{"class": "person", "score": 0.9}, {"class": "knife", "score": 0.7}],
    )
    inc = await _incident_for(db, ev.id)
    assert inc.kind == "armed_intrusion"
    assert inc.severity == "critical"


# ---------------- N6: scoping institucional -----------------------------


async def test_staff_scope_only_opted_in_district(citizen, db):
    """La autoridad de un distrito solo ve incidentes de sitios con
    municipal_opt_in de SUS distritos — no el país entero."""
    _, cam1, e1 = await _rig(citizen, opt_in=True, district="150106")
    ev_in = await _ingest(
        citizen, db, e1, cam1, objects=[{"class": "person", "score": 0.9}]
    )
    inc_in = await _incident_for(db, ev_in.id)
    _, cam2, e2 = await _rig(citizen, opt_in=False, district="150106")
    await _ingest(citizen, db, e2, cam2, objects=[{"class": "person", "score": 0.9}])
    _, cam3, e3 = await _rig(citizen, opt_in=True, district="150115")
    await _ingest(citizen, db, e3, cam3, objects=[{"class": "person", "score": 0.9}])

    try:
        _scope_override(districts=frozenset({"150106"}))
        r = await citizen.get("/vigilancia/incidents/", headers=None)
        ids = {i["id"] for i in r.json()}
        assert ids == {inc_in.id}

        # Facetas también quedan restringidas
        f = await citizen.get("/vigilancia/incidents/facets/")
        districts = {d["district_code"] for d in f.json()["districts"]}
        assert districts == {"150106"}

        # Fail closed: autoridad sin distritos declarados no ve nada
        _scope_override(districts=frozenset())
        r = await citizen.get("/vigilancia/incidents/")
        assert r.json() == []

        # Distrito ajeno declarado → tampoco
        _scope_override(districts=frozenset({"140101"}))
        r = await citizen.get("/vigilancia/incidents/")
        assert r.json() == []
    finally:
        _clear_scope_overrides()

    # Plataforma (admin-key) sigue viendo todo
    r = await citizen.get("/vigilancia/incidents/", headers=ADMIN)
    assert len(r.json()) == 3


async def test_staff_scope_blocks_incident_detail_and_snapshot(citizen, db):
    """Fuera del scope, el incidente/cámara ni siquiera 'existen'
    (404, no 403 — no se confirma su existencia)."""
    _, cam1, e1 = await _rig(citizen, opt_in=True, district="150106")
    ev_in = await _ingest(
        citizen, db, e1, cam1, objects=[{"class": "person", "score": 0.9}]
    )
    inc_in = await _incident_for(db, ev_in.id)
    try:
        _scope_override(districts=frozenset({"140101"}))
        r = await citizen.get(f"/vigilancia/incidents/{inc_in.id}/")
        assert r.status_code == 404
        r = await citizen.get(f"/vigilancia/staff/cameras/{cam1}/snapshot/")
        assert r.status_code == 404
        r = await citizen.post(f"/vigilancia/staff/cameras/{cam1}/live-view/")
        assert r.status_code == 404
    finally:
        _clear_scope_overrides()


# ---------------- Pinning de pubkey -------------------------------------


def _new_key() -> tuple[Ed25519PrivateKey, str]:
    priv = Ed25519PrivateKey.generate()
    pub = priv.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    return priv, pub.hex()


async def test_evidence_pubkey_pinned_on_first_heartbeat(citizen, db):
    """La primera pubkey anunciada queda fija; una rotación posterior
    por heartbeat se rechaza y audita — sin esto, quien tuviera la
    device_key podía re-firmar el historial."""
    from app.domains.vigilancia.models import Agent, AuditLog

    _, _, edge = await _rig(citizen)
    _, pub1 = _new_key()
    _, pub2 = _new_key()

    r = await citizen.post(
        "/vigilancia/edge/heartbeat/",
        json={"caps": {"evidence_pubkey": pub1}},
        headers=edge,
    )
    assert r.status_code == 200
    agent = (
        await db.execute(select(Agent).where(Agent.evidence_pubkey == pub1))
    ).scalar_one()

    r = await citizen.post(
        "/vigilancia/edge/heartbeat/",
        json={"caps": {"evidence_pubkey": pub2}},
        headers=edge,
    )
    assert r.status_code == 200
    await db.refresh(agent)
    assert agent.evidence_pubkey == pub1  # no rotó
    assert agent.caps["evidence_pubkey"] == pub1  # caps tampoco miente
    audit = (
        (
            await db.execute(
                select(AuditLog).where(AuditLog.action == "pubkey_change_rejected")
            )
        )
        .scalars()
        .all()
    )
    assert len(audit) == 1


# ---------------- Firma verificada al ingerir ---------------------------


async def test_signature_validated_at_ingest(citizen, db):
    from app.domains.vigilancia import evidence

    _, cam, edge = await _rig(citizen)
    priv, pub = _new_key()
    await citizen.post(
        "/vigilancia/edge/heartbeat/",
        json={"caps": {"evidence_pubkey": pub}},
        headers=edge,
    )

    ts_dt = datetime.now(UTC)
    objects = [{"class": "person", "score": 0.9}]
    snap_sha = evidence.snapshot_sha(None)
    chash = evidence.content_hash(cam, ts_dt, "ivs", objects, snap_sha)
    sig = priv.sign(chash.encode()).hex()

    ev = await _ingest(
        citizen,
        db,
        edge,
        cam,
        ts=ts_dt.isoformat(),
        objects=objects,
        signature_sha256=chash,
        signature_ed25519=sig,
    )
    assert ev.signature_valid is True

    # Firma válida pero contenido alterado → inválida
    bad_hash = hashlib.sha256(b"otro contenido").hexdigest()
    bad_sig = priv.sign(bad_hash.encode()).hex()
    ev2 = await _ingest(
        citizen,
        db,
        edge,
        cam,
        objects=[{"class": "person", "score": 0.7}],
        signature_sha256=bad_hash,
        signature_ed25519=bad_sig,
    )
    assert ev2.signature_valid is False


# ---------------- Cadena íntegra (B2) -----------------------------------


@pytest.mark.usefixtures("verified_report_phone")
async def test_citizen_report_keeps_chain(citizen, db):
    """El reporte ciudadano entra en la cadena: el siguiente evento
    de edge lo toma como prev (antes la cadena se reiniciaba)."""
    from app.domains.vigilancia.models import Event

    _, cam, edge = await _rig(citizen)
    r = await citizen.post(
        "/vigilancia/incidents/report/",
        json={"description": "Ruido raro en la cochera"},
    )
    assert r.status_code in (200, 201)

    ev = await _ingest(
        citizen, db, edge, cam, objects=[{"class": "person", "score": 0.9}]
    )
    report_ev = (
        await db.execute(select(Event).where(Event.source == "citizen_report"))
    ).scalar_one()
    assert report_ev.chain_hash is not None
    assert ev.prev_chain_hash == report_ev.chain_hash


# ---------------- Anclas de cadena --------------------------------------


async def test_chain_anchor_signed_and_verified(citizen, db, monkeypatch):
    from app.config import settings
    from app.domains.vigilancia import evidence
    from app.domains.vigilancia.models import ChainAnchor
    from app.worker import sweep_chain_anchors

    _, cam, edge = await _rig(citizen)
    await _ingest(citizen, db, edge, cam, objects=[{"class": "person", "score": 0.9}])

    priv = Ed25519PrivateKey.generate()
    key_hex = priv.private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption(),
    ).hex()
    monkeypatch.setattr(settings, "anchor_privkey", key_hex)

    n = await sweep_chain_anchors()
    assert n == 1
    anchor = (await db.execute(select(ChainAnchor))).scalar_one()
    assert anchor.events_count == 1

    result = await evidence.verify_anchor(db, anchor)
    assert result["signature_valid"] is True
    assert result["head_event_ok"] is True

    # Segundo sweep sin eventos nuevos → no genera ancla duplicada
    n = await sweep_chain_anchors()
    assert n == 0


async def test_anchor_pubkey_endpoint(citizen, monkeypatch):
    from app.config import settings

    priv = Ed25519PrivateKey.generate()
    monkeypatch.setattr(
        settings,
        "anchor_privkey",
        priv.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        ).hex(),
    )
    r = await citizen.get("/vigilancia/evidence/anchor-pubkey/")
    assert r.status_code == 200
    expected = (
        priv.public_key()
        .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        .hex()
    )
    assert r.json()["pubkey_ed25519"] == expected


async def test_anchor_document_publico(citizen, client, db, monkeypatch):
    """El documento firmado del ancla es público (sin auth): cualquiera
    con su ID puede verificar la firma contra anchor-pubkey — vía de
    verificación externa sin bucket público ni sesión."""
    from app.config import settings
    from app.domains.vigilancia.models import ChainAnchor
    from app.worker import sweep_chain_anchors

    _, cam, edge = await _rig(citizen)
    await _ingest(citizen, db, edge, cam, objects=[{"class": "person", "score": 0.9}])
    priv = Ed25519PrivateKey.generate()
    monkeypatch.setattr(
        settings,
        "anchor_privkey",
        priv.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        ).hex(),
    )
    assert await sweep_chain_anchors() == 1
    anchor = (await db.execute(select(ChainAnchor))).scalar_one()

    # `client` no lleva credenciales — el documento debe servirse igual
    r = await client.get(f"/vigilancia/evidence/anchors/{anchor.id}/document/")
    assert r.status_code == 200
    doc = r.json()
    assert doc["chain_head"] == anchor.chain_head
    assert doc["signature"] == anchor.signature
    assert doc["events_count"] == 1

    r = await client.get("/vigilancia/evidence/anchors/99999/document/")
    assert r.status_code == 404


async def test_staff_cameras_distrito_fuera_scope_403(citizen):
    """Filtrar /staff/cameras/ por un distrito fuera de la jurisdicción
    declarada devuelve 403 explícito — no una lista vacía que se
    confunde con 'no hay cámaras'."""
    try:
        _scope_override(districts=frozenset({"150106"}))
        r = await citizen.get("/vigilancia/staff/cameras/?district_code=140101")
        assert r.status_code == 403
        r = await citizen.get("/vigilancia/staff/cameras/?district_code=150106")
        assert r.status_code == 200
    finally:
        _clear_scope_overrides()
