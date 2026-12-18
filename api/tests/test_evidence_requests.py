"""Evidencia on-demand por reporte (R41/T98): solicitud ciudadana,
consentimiento por cámara (assist_reports), radio acotado, dedup,
rate limit, pull/respond del edge y custodia del evento resultante."""

import base64
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from app.domains.vigilancia.models import (
    Event,
    EvidenceRequest,
    EvidenceRequestTarget,
)

ADMIN = {"X-Admin-API-Key": "dev-admin-key-amasuia-local-32chars"}
INGEST = "dev-ingest-key-amasuia-local-32ch"

_CIPHERTEXT = b"\x8e" * 64
_CAPTURED_E2E = {
    "outcome": "captured",
    "snapshot_b64": base64.b64encode(_CIPHERTEXT).decode(),
    "enc_scheme": "e2e-v1",
    "wrapped_keys": {"citizen": "ab" * 80},
}

LIMA = {"latitude": -12.0464, "longitude": -77.0428}


async def _site_with_agent(citizen, lat=LIMA["latitude"], lon=LIMA["longitude"]):
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Casa", "type": "home", "lat": lat, "lon": lon},
    )
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    return site_id, {
        "X-Ingest-Key": INGEST,
        "X-Device-Key": r.json()["device_key"],
    }


async def _camera(citizen, site_id, name="cam"):
    # Sin lat/lon propios: la cámara hereda la geom del sitio —
    # el test de "lejos" usa otro sitio.
    r = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={"name": name, "brand": "onvif"},
    )
    return r.json()["id"]


async def _opt_in(citizen, cam_id):
    r = await citizen.patch(
        f"/vigilancia/cameras/{cam_id}/", json={"assist_reports": True}
    )
    assert r.status_code == 200
    assert r.json()["assist_reports"] is True


async def _opt_out(citizen, cam_id):
    # Desde el issue #206 assist_reports nace en True — el test que
    # verifica el filtrado por consentimiento necesita bajarlas
    # explícitamente (antes bastaba con no hacer opt-in).
    r = await citizen.patch(
        f"/vigilancia/cameras/{cam_id}/", json={"assist_reports": False}
    )
    assert r.status_code == 200
    assert r.json()["assist_reports"] is False


async def test_create_requires_auth(client):
    r = await client.post("/vigilancia/evidence-requests/", json=LIMA)
    assert r.status_code in (401, 403)


async def test_create_targets_only_assist_reports_in_radius(citizen, db):
    site_id, _ = await _site_with_agent(citizen)
    near = await _camera(citizen, site_id, "near")
    # ~1.5km al norte — fuera del radio default de 300m
    far_site, _ = await _site_with_agent(
        citizen, lat=LIMA["latitude"] + 0.014, lon=LIMA["longitude"]
    )
    far = await _camera(citizen, far_site, "far")
    # dos cámaras con opt-out junto a la primera
    no1 = await _camera(citizen, site_id, "no-opt-1")
    no2 = await _camera(citizen, site_id, "no-opt-2")
    await _opt_out(citizen, no1)
    await _opt_out(citizen, no2)
    await _opt_in(citizen, near)
    await _opt_in(citizen, far)  # opt-in pero fuera de radio

    r = await citizen.post("/vigilancia/evidence-requests/", json=LIMA)
    assert r.status_code == 201
    data = r.json()
    assert data["status"] == "created"
    targets = data["request"]["targets"]
    assert [t["camera_id"] for t in targets] == [near]


async def test_dedup_same_spot_returns_existing(citizen):
    site_id, _ = await _site_with_agent(citizen)
    cam = await _camera(citizen, site_id)
    await _opt_in(citizen, cam)

    r1 = await citizen.post("/vigilancia/evidence-requests/", json=LIMA)
    r2 = await citizen.post("/vigilancia/evidence-requests/", json=LIMA)
    assert r1.status_code == 201 and r2.status_code == 201
    assert r2.json()["status"] == "dup"
    assert r2.json()["request"]["id"] == r1.json()["request"]["id"]


async def test_radius_capped_at_1km(citizen):
    r = await citizen.post(
        "/vigilancia/evidence-requests/",
        json={**LIMA, "radius_m": 5000},
    )
    assert r.status_code == 422


async def test_edge_pull_and_respond_creates_evidence(citizen, db):
    site_id, edge = await _site_with_agent(citizen)
    cam = await _camera(citizen, site_id)
    await _opt_in(citizen, cam)

    r = await citizen.post("/vigilancia/evidence-requests/", json=LIMA)
    req_id = r.json()["request"]["id"]

    # El edge de OTRA site no ve la solicitud
    _, edge2 = await _site_with_agent(
        citizen, lat=LIMA["latitude"] + 0.02, lon=LIMA["longitude"]
    )
    r = await citizen.get(
        "/vigilancia/edge/evidence-requests/", headers=edge2
    )
    assert r.json()["requests"] == []

    r = await citizen.get(
        "/vigilancia/edge/evidence-requests/", headers=edge
    )
    pending = r.json()["requests"]
    assert len(pending) == 1
    target_id = pending[0]["target_id"]

    r = await citizen.post(
        f"/vigilancia/edge/evidence-requests/{target_id}/respond/",
        json=_CAPTURED_E2E,
        headers=edge,
    )
    assert r.status_code == 200
    assert r.json()["status"] == "uploaded"

    ev_id = r.json()["evidence_event_id"]
    ev = await db.get(Event, ev_id)
    assert ev.source == "ondemand_request"
    assert ev.camera_id == cam
    assert ev.snapshot_key and ev.snapshot_key.startswith("ondemand/req")
    assert ev.snapshot_key.endswith(".bin")
    assert ev.enc_scheme == "e2e-v1"
    assert ev.wrapped_keys == _CAPTURED_E2E["wrapped_keys"]
    assert ev.chain_hash  # entró a la cadena de custodia

    req = await db.get(EvidenceRequest, req_id)
    assert req.status == "fulfilled"
    assert req.fulfilled_count == 1

    # Idempotente: re-responder no duplica el evento
    r = await citizen.post(
        f"/vigilancia/edge/evidence-requests/{target_id}/respond/",
        json=_CAPTURED_E2E,
        headers=edge,
    )
    assert r.json()["evidence_event_id"] == ev_id


@pytest.mark.parametrize(
    "payload",
    [
        {"snapshot_b64": base64.b64encode(b"\xff\xd8\xff\xe0" + b"J" * 60).decode()},
        {**_CAPTURED_E2E, "enc_scheme": "legacy"},
        {**_CAPTURED_E2E, "wrapped_keys": None},
        {**_CAPTURED_E2E, "wrapped_keys": {"staff": "ab" * 80}},
        {**_CAPTURED_E2E, "wrapped_keys": {"citizen": "gg" * 80}},
        {**_CAPTURED_E2E, "snapshot_b64": "!" + _CAPTURED_E2E["snapshot_b64"]},
        {**_CAPTURED_E2E, "snapshot_b64": base64.b64encode(b"short").decode()},
        {**_CAPTURED_E2E, "snapshot_b64": None, "clip_key": "clips/legacy.mp4"},
        {**_CAPTURED_E2E, "clip_key": "clips/legacy.mp4"},
    ],
    ids=[
        "legacy-plaintext",
        "unknown-scheme",
        "no-wrap",
        "wrong-role",
        "invalid-wrap",
        "invalid-base64",
        "short-blob",
        "clip-only",
        "mixed-media",
    ],
)
async def test_edge_respond_rejects_unverified_media(citizen, db, monkeypatch, payload):
    from app.core.storage import Storage

    put_at = AsyncMock(return_value="ondemand/req1/cam1.jpg")
    monkeypatch.setattr(Storage, "put_at", put_at)
    site_id, edge = await _site_with_agent(citizen)
    cam = await _camera(citizen, site_id)
    await _opt_in(citizen, cam)
    r = await citizen.post("/vigilancia/evidence-requests/", json=LIMA)
    target_id = r.json()["request"]["targets"][0]["id"]

    r = await citizen.post(
        f"/vigilancia/edge/evidence-requests/{target_id}/respond/",
        json=payload,
        headers=edge,
    )
    assert r.status_code == 400
    put_at.assert_not_awaited()
    assert (await db.execute(select(Event.id))).scalars().all() == []
    target = await db.get(EvidenceRequestTarget, target_id)
    assert target.status == "queued"
    assert target.evidence_event_id is None


async def test_edge_respond_wrong_site_404(citizen):
    site_id, edge = await _site_with_agent(citizen)
    cam = await _camera(citizen, site_id)
    await _opt_in(citizen, cam)
    await citizen.post("/vigilancia/evidence-requests/", json=LIMA)

    # Un agente de otro sitio no puede responder el target ajeno
    _, edge2 = await _site_with_agent(
        citizen, lat=LIMA["latitude"] + 0.02, lon=LIMA["longitude"]
    )
    r = await citizen.get(
        "/vigilancia/edge/evidence-requests/", headers=edge
    )
    target_id = r.json()["requests"][0]["target_id"]
    r = await citizen.post(
        f"/vigilancia/edge/evidence-requests/{target_id}/respond/",
        json=_CAPTURED_E2E,
        headers=edge2,
    )
    assert r.status_code == 404


async def test_edge_respond_skipped_marks_target(citizen, db):
    site_id, edge = await _site_with_agent(citizen)
    cam = await _camera(citizen, site_id)
    await _opt_in(citizen, cam)
    await citizen.post("/vigilancia/evidence-requests/", json=LIMA)

    r = await citizen.get("/vigilancia/edge/evidence-requests/", headers=edge)
    target_id = r.json()["requests"][0]["target_id"]
    r = await citizen.post(
        f"/vigilancia/edge/evidence-requests/{target_id}/respond/",
        json={"outcome": "skipped", "detail": {"reason": "sin snapshot"}},
        headers=edge,
    )
    assert r.status_code == 200
    assert r.json()["status"] == "skipped"
    target = (
        await db.execute(
            select(EvidenceRequestTarget).where(
                EvidenceRequestTarget.id == target_id
            )
        )
    ).scalar_one()
    assert target.status == "skipped"
    assert target.evidence_event_id is None


async def test_request_detail_visibility(citizen, db):
    site_id, _ = await _site_with_agent(citizen)
    cam = await _camera(citizen, site_id)
    await _opt_in(citizen, cam)
    r = await citizen.post("/vigilancia/evidence-requests/", json=LIMA)
    req_id = r.json()["request"]["id"]

    r = await citizen.get(f"/vigilancia/evidence-requests/{req_id}/")
    assert r.status_code == 200
    assert len(r.json()["targets"]) == 1

    # Otro ciudadano no ve la solicitud ajena (fail-closed 404)
    from app.core.auth import require_user
    from app.main import app

    app.dependency_overrides[require_user] = lambda: {
        "sub": "citizen-test-2",
        "products": ["amasuia"],
    }
    try:
        r = await citizen.get(f"/vigilancia/evidence-requests/{req_id}/")
        assert r.status_code == 404
    finally:
        app.dependency_overrides[require_user] = lambda: {
            "sub": "citizen-test-1",
            "products": ["amasuia"],
        }


async def test_second_target_not_expired_by_partial(citizen, db):
    """Regresión: tras la primera captura el request queda 'partial'
    — los targets restantes deben seguir aceptados (en prod una cámara
    respondía 'expired' porque el guard solo admitía 'pending')."""
    site_id, edge = await _site_with_agent(citizen)
    cam1 = await _camera(citizen, site_id, "c1")
    cam2 = await _camera(citizen, site_id, "c2")
    await _opt_in(citizen, cam1)
    await _opt_in(citizen, cam2)

    r = await citizen.post("/vigilancia/evidence-requests/", json=LIMA)
    req_id = r.json()["request"]["id"]
    targets = r.json()["request"]["targets"]
    assert len(targets) == 2

    for t in targets:
        r = await citizen.post(
            f"/vigilancia/edge/evidence-requests/{t['id']}/respond/",
            json=_CAPTURED_E2E,
            headers=edge,
        )
        assert r.status_code == 200
        assert r.json()["status"] == "uploaded"

    req = await db.get(EvidenceRequest, req_id)
    assert req.status == "fulfilled"
    assert req.fulfilled_count == 2


async def test_respond_signed_event_stores_signature(citizen, db):
    """El edge firma la captura on-demand igual que ingest: el evento
    guarda ts del edge + firma Ed25519 verificada contra la pubkey
    pinneada del agente → signature_valid True."""
    from datetime import UTC, datetime

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )

    from app.domains.vigilancia import evidence

    site_id, edge = await _site_with_agent(citizen)
    cam = await _camera(citizen, site_id)
    await _opt_in(citizen, cam)

    priv = Ed25519PrivateKey.generate()
    pub = (
        priv.public_key()
        .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        .hex()
    )
    r = await citizen.post(
        "/vigilancia/edge/heartbeat/",
        json={"caps": {"evidence_pubkey": pub}},
        headers=edge,
    )
    assert r.status_code == 200

    r = await citizen.post("/vigilancia/evidence-requests/", json=LIMA)
    req_id = r.json()["request"]["id"]
    target_id = r.json()["request"]["targets"][0]["id"]

    ts = datetime.now(UTC)
    snap = _CAPTURED_E2E["snapshot_b64"]
    objects = [{"class": "ondemand", "request_id": req_id}]
    snap_sha = evidence.snapshot_sha(snap)
    chash = evidence.content_hash(cam, ts, "ondemand_request", objects, snap_sha)
    sig = priv.sign(chash.encode()).hex()

    r = await citizen.post(
        f"/vigilancia/edge/evidence-requests/{target_id}/respond/",
        json={
            **_CAPTURED_E2E,
            "ts": ts.isoformat(),
            "signature_sha256": chash,
            "signature_ed25519": sig,
        },
        headers=edge,
    )
    assert r.status_code == 200
    assert r.json()["status"] == "uploaded"

    ev = await db.get(Event, r.json()["evidence_event_id"])
    assert ev.signature_valid is True
    assert ev.signature_sha256 == chash
    assert ev.signature_ed25519 == sig
    assert ev.snapshot_sha256 == snap_sha


async def test_respond_bad_signature_flagged(citizen, db):
    """Firma que no verifica → signature_valid False (no True, no
    silencio) — el evento persiste pero queda marcado."""
    from datetime import UTC, datetime

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )

    site_id, edge = await _site_with_agent(citizen)
    cam = await _camera(citizen, site_id)
    await _opt_in(citizen, cam)

    pub = (
        Ed25519PrivateKey.generate()
        .public_key()
        .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        .hex()
    )
    await citizen.post(
        "/vigilancia/edge/heartbeat/",
        json={"caps": {"evidence_pubkey": pub}},
        headers=edge,
    )
    r = await citizen.post("/vigilancia/evidence-requests/", json=LIMA)
    target_id = r.json()["request"]["targets"][0]["id"]

    r = await citizen.post(
        f"/vigilancia/edge/evidence-requests/{target_id}/respond/",
        json={
            **_CAPTURED_E2E,
            "ts": datetime.now(UTC).isoformat(),
            "signature_sha256": "0" * 64,
            "signature_ed25519": "0" * 128,
        },
        headers=edge,
    )
    assert r.status_code == 200
    ev = await db.get(Event, r.json()["evidence_event_id"])
    assert ev.signature_valid is False


async def test_expired_request_not_served(citizen, db):
    from datetime import UTC, datetime, timedelta

    site_id, edge = await _site_with_agent(citizen)
    cam = await _camera(citizen, site_id)
    await _opt_in(citizen, cam)
    await citizen.post("/vigilancia/evidence-requests/", json=LIMA)

    req = (
        await db.execute(select(EvidenceRequest))
    ).scalar_one()
    req.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await db.commit()

    r = await citizen.get("/vigilancia/edge/evidence-requests/", headers=edge)
    assert r.json()["requests"] == []
    await db.refresh(req)
    assert req.status == "expired"


def _as_user(sub: str):
    from contextlib import contextmanager

    from app.core.auth import require_active_user, require_user
    from app.main import app

    @contextmanager
    def _ctx():
        prev_u = app.dependency_overrides.get(require_user)
        prev_a = app.dependency_overrides.get(require_active_user)
        claims = {"sub": sub, "products": ["amasuia"]}
        app.dependency_overrides[require_user] = lambda: claims
        app.dependency_overrides[require_active_user] = lambda: claims
        try:
            yield
        finally:
            if prev_u is not None:
                app.dependency_overrides[require_user] = prev_u
            if prev_a is not None:
                app.dependency_overrides[require_active_user] = prev_a

    return _ctx()


async def test_retro_requires_owner_consent_before_edge_sees_order(citizen, db):
    from datetime import UTC, datetime, timedelta

    with _as_user("owner-vecino"):
        site_id, edge = await _site_with_agent(citizen)
        cam = await _camera(citizen, site_id, "Puerta")
        await _opt_in(citizen, cam)

    now = datetime.now(UTC)
    with _as_user("requester-1"):
        r = await citizen.post(
            "/vigilancia/evidence-requests/",
            json={
                **LIMA,
                "radius_m": 400,
                "class_hint": "dog",
                "note": "se perdió mi perrita marrón",
                "ts_from": (now - timedelta(hours=5)).isoformat(),
                "ts_to": (now - timedelta(hours=3)).isoformat(),
            },
        )
    assert r.status_code == 201
    req_data = r.json()["request"]
    assert req_data["search_mode"] == "retro"
    assert req_data["class_hint"] == "dog"
    target_id = req_data["targets"][0]["id"]
    assert req_data["targets"][0]["status"] == "awaiting_consent"

    # Antes de consentir, el edge NO recibe la orden.
    r = await citizen.get("/vigilancia/edge/evidence-requests/", headers=edge)
    assert r.json()["requests"] == []

    # Un tercero NO ve la bandeja ni puede consentir (fail-closed 404).
    with _as_user("intruso-3"):
        r = await citizen.get("/vigilancia/evidence-requests/pending-consent/")
        assert r.json() == []
        r = await citizen.post(
            f"/vigilancia/evidence-requests/{target_id}/consent/",
            json={"approve": True},
        )
        assert r.status_code == 404

    # El dueño sí ve su bandeja — sin leak de reporter_sub/phone.
    with _as_user("owner-vecino"):
        r = await citizen.get("/vigilancia/evidence-requests/pending-consent/")
        assert r.status_code == 200
        inbox = r.json()
        assert len(inbox) == 1
        assert inbox[0]["camera_name"] == "Puerta"
        assert inbox[0]["class_hint"] == "dog"
        assert "reporter_sub" not in inbox[0]
        assert "reporter_phone" not in inbox[0]

        r = await citizen.post(
            f"/vigilancia/evidence-requests/{target_id}/consent/",
            json={"approve": True},
        )
        assert r.status_code == 200
        assert r.json()["status"] == "consented"

    # Ahora el edge SÍ recibe la orden retro con su ventana y class_hint.
    r = await citizen.get("/vigilancia/edge/evidence-requests/", headers=edge)
    reqs = r.json()["requests"]
    assert len(reqs) == 1
    assert reqs[0]["search_mode"] == "retro"
    assert reqs[0]["class_hint"] == "dog"
    assert reqs[0]["ts_from"] and reqs[0]["ts_to"]


async def test_retro_denied_never_served_and_blocks_respond(citizen, db):
    from datetime import UTC, datetime, timedelta

    with _as_user("owner-2"):
        site_id, edge = await _site_with_agent(citizen)
        cam = await _camera(citizen, site_id)
        await _opt_in(citizen, cam)

    now = datetime.now(UTC)
    with _as_user("requester-2"):
        r = await citizen.post(
            "/vigilancia/evidence-requests/",
            json={
                **LIMA,
                "ts_from": (now - timedelta(hours=2)).isoformat(),
                "ts_to": (now - timedelta(hours=1)).isoformat(),
            },
        )
    req_id = r.json()["request"]["id"]
    target_id = r.json()["request"]["targets"][0]["id"]

    with _as_user("owner-2"):
        r = await citizen.post(
            f"/vigilancia/evidence-requests/{target_id}/consent/",
            json={"approve": False},
        )
        assert r.status_code == 200
        assert r.json()["status"] == "denied"

    r = await citizen.get("/vigilancia/edge/evidence-requests/", headers=edge)
    assert r.json()["requests"] == []
    req = await db.get(EvidenceRequest, req_id)
    assert req.status == "denied"


async def test_retro_no_match_and_multi_match_custody(citizen, db):
    from datetime import UTC, datetime, timedelta

    with _as_user("owner-3"):
        site_id, edge = await _site_with_agent(citizen)
        cam1 = await _camera(citizen, site_id, "c1")
        cam2 = await _camera(citizen, site_id, "c2")
        await _opt_in(citizen, cam1)
        await _opt_in(citizen, cam2)

    now = datetime.now(UTC)
    with _as_user("requester-3"):
        r = await citizen.post(
            "/vigilancia/evidence-requests/",
            json={
                **LIMA,
                "class_hint": "dog",
                "ts_from": (now - timedelta(hours=4)).isoformat(),
                "ts_to": (now - timedelta(hours=1)).isoformat(),
            },
        )
    req_id = r.json()["request"]["id"]
    t1, t2 = [t["id"] for t in r.json()["request"]["targets"]]

    with _as_user("owner-3"):
        for tid in (t1, t2):
            await citizen.post(
                f"/vigilancia/evidence-requests/{tid}/consent/",
                json={"approve": True},
            )

    # cam1 no encontró nada -> no sube ningún frame, no crea Event.
    r = await citizen.post(
        f"/vigilancia/edge/evidence-requests/{t1}/respond/",
        json={"outcome": "no_match", "detail": {"gaps": 1}},
        headers=edge,
    )
    assert r.status_code == 200
    assert r.json()["status"] == "no_match"
    assert (await db.execute(select(Event))).scalars().all() == []

    # cam2 sube 2 coincidencias (final=False, luego final=True).
    r1 = await citizen.post(
        f"/vigilancia/edge/evidence-requests/{t2}/respond/",
        json={**_CAPTURED_E2E, "final": False},
        headers=edge,
    )
    assert r1.status_code == 200
    assert r1.json()["status"] == "searching"
    assert r1.json()["match_count"] == 1

    r2 = await citizen.post(
        f"/vigilancia/edge/evidence-requests/{t2}/respond/",
        json={**_CAPTURED_E2E, "final": True},
        headers=edge,
    )
    assert r2.status_code == 200
    assert r2.json()["status"] == "uploaded"
    assert r2.json()["match_count"] == 2
    assert r2.json()["request_status"] == "partial"

    events = (await db.execute(select(Event))).scalars().all()
    assert len(events) == 2
    assert all(ev.chain_hash and ev.objects[0]["class"] == "dog" for ev in events)

    with _as_user("owner-3"):
        helped = (await citizen.get("/vigilancia/evidence-requests/helped/")).json()
        assert len(helped) == 2

    req = await db.get(EvidenceRequest, req_id)
    assert req.fulfilled_count == 1


async def test_retro_validation_and_rate_limits(citizen):
    from datetime import UTC, datetime, timedelta

    now = datetime.now(UTC)
    # Ventana >6h -> 422
    r = await citizen.post(
        "/vigilancia/evidence-requests/",
        json={
            **LIMA,
            "ts_from": (now - timedelta(hours=10)).isoformat(),
            "ts_to": (now - timedelta(hours=1)).isoformat(),
        },
    )
    assert r.status_code == 422

    # Antigüedad >48h -> 422
    r = await citizen.post(
        "/vigilancia/evidence-requests/",
        json={
            **LIMA,
            "ts_from": (now - timedelta(hours=60)).isoformat(),
            "ts_to": (now - timedelta(hours=56)).isoformat(),
        },
    )
    assert r.status_code == 422

    # Radio >500m en retro -> 422
    r = await citizen.post(
        "/vigilancia/evidence-requests/",
        json={
            **LIMA,
            "radius_m": 800,
            "ts_from": (now - timedelta(hours=3)).isoformat(),
            "ts_to": (now - timedelta(hours=1)).isoformat(),
        },
    )
    assert r.status_code == 422

    # class_hint inválido -> 422
    r = await citizen.post(
        "/vigilancia/evidence-requests/",
        json={
            **LIMA,
            "class_hint": "spaceship",
            "ts_from": (now - timedelta(hours=3)).isoformat(),
            "ts_to": (now - timedelta(hours=1)).isoformat(),
        },
    )
    assert r.status_code == 422

    # Máx 3 búsquedas retro/día por reporter -> 4ta da 429
    for i in range(3):
        r = await citizen.post(
            "/vigilancia/evidence-requests/",
            json={
                "latitude": LIMA["latitude"] + i * 0.01,
                "longitude": LIMA["longitude"],
                "ts_from": (now - timedelta(hours=3)).isoformat(),
                "ts_to": (now - timedelta(hours=1)).isoformat(),
            },
        )
        assert r.status_code == 201
    r = await citizen.post(
        "/vigilancia/evidence-requests/",
        json={
            "latitude": LIMA["latitude"] + 0.05,
            "longitude": LIMA["longitude"],
            "ts_from": (now - timedelta(hours=3)).isoformat(),
            "ts_to": (now - timedelta(hours=1)).isoformat(),
        },
    )
    assert r.status_code == 429


async def test_retro_notifies_owner_once_per_site(citizen, db, monkeypatch):
    """Al crear la búsqueda retro cada dueño recibe UN aviso (push +
    alerta in-app) aunque tenga varias cámaras target — sin leak del
    reporter en el texto."""
    from datetime import UTC, datetime, timedelta

    from app.domains.vigilancia import requests_api
    from app.domains.vigilancia.models import Alert, DeviceToken

    pushes = []

    async def _fake_push(tokens, title, body, data=None):
        pushes.append({"tokens": tokens, "title": title, "body": body})
        return []

    monkeypatch.setattr(requests_api, "send_push", _fake_push)

    with _as_user("owner-notif"):
        site_id, edge = await _site_with_agent(citizen)
        cam1 = await _camera(citizen, site_id, "Puerta")
        cam2 = await _camera(citizen, site_id, "Patio")
        await _opt_in(citizen, cam1)
        await _opt_in(citizen, cam2)

    db.add(DeviceToken(user_id="owner-notif", token="ExponentPushToken[own]"))
    await db.commit()

    now = datetime.now(UTC)
    with _as_user("requester-notif"):
        r = await citizen.post(
            "/vigilancia/evidence-requests/",
            json={
                **LIMA,
                "class_hint": "dog",
                "ts_from": (now - timedelta(hours=4)).isoformat(),
                "ts_to": (now - timedelta(hours=1)).isoformat(),
            },
        )
    assert r.status_code == 201
    assert len(r.json()["request"]["targets"]) == 2

    # Dedup por dueño: 2 cámaras del mismo sitio -> UN solo push.
    assert len(pushes) == 1
    assert pushes[0]["tokens"] == ["ExponentPushToken[own]"]
    assert "requester" not in pushes[0]["body"]

    alerts = (
        (await db.execute(select(Alert).where(Alert.recipient == "owner-notif")))
        .scalars()
        .all()
    )
    assert len(alerts) == 1
    assert alerts[0].payload["type"] == "retro_consent"
    assert alerts[0].payload["user_id"] == "owner-notif"
    assert alerts[0].incident_id is None
    assert alerts[0].status == "sent"


async def test_retro_terminal_notifies_reporter(citizen, db, monkeypatch):
    """Al cerrarse la búsqueda el reporter recibe aviso: sin coincidencias
    cuando todo fue no_match, con resultados cuando hubo uploads."""
    from datetime import UTC, datetime, timedelta

    from app.domains.vigilancia import requests_api
    from app.domains.vigilancia.models import Alert

    async def _noop(*a, **k):
        return []

    monkeypatch.setattr(requests_api, "send_push", _noop)

    with _as_user("owner-term"):
        site_id, edge = await _site_with_agent(citizen)
        cam = await _camera(citizen, site_id)
        await _opt_in(citizen, cam)

    now = datetime.now(UTC)
    with _as_user("requester-term"):
        r = await citizen.post(
            "/vigilancia/evidence-requests/",
            json={
                **LIMA,
                "class_hint": "person",
                "ts_from": (now - timedelta(hours=3)).isoformat(),
                "ts_to": (now - timedelta(hours=1)).isoformat(),
            },
        )
    target_id = r.json()["request"]["targets"][0]["id"]

    # Sin respuestas aún: no hay aviso de resultado.
    assert (
        await db.execute(
            select(Alert).where(Alert.recipient == "requester-term")
        )
    ).scalars().all() == []

    with _as_user("owner-term"):
        await citizen.post(
            f"/vigilancia/evidence-requests/{target_id}/consent/",
            json={"approve": True},
        )

    r = await citizen.post(
        f"/vigilancia/edge/evidence-requests/{target_id}/respond/",
        json={"outcome": "no_match", "final": True},
        headers=edge,
    )
    assert r.status_code == 200

    alerts = (
        (await db.execute(select(Alert).where(Alert.recipient == "requester-term")))
        .scalars()
        .all()
    )
    assert len(alerts) == 1
    assert alerts[0].payload["type"] == "retro_result"
    assert alerts[0].payload["status"] == "no_match"
    assert "sin coincidencias" in alerts[0].payload["title"]


async def test_retro_terminal_reports_missing_history(citizen, db, monkeypatch):
    from datetime import UTC, datetime, timedelta

    from app.domains.vigilancia import requests_api
    from app.domains.vigilancia.models import Alert

    async def _noop(*a, **k):
        return []

    monkeypatch.setattr(requests_api, "send_push", _noop)

    with _as_user("owner-term"):
        site_id, edge = await _site_with_agent(citizen)
        cam = await _camera(citizen, site_id)
        await _opt_in(citizen, cam)

    now = datetime.now(UTC)
    with _as_user("requester-term"):
        r = await citizen.post(
            "/vigilancia/evidence-requests/",
            json={
                **LIMA,
                "class_hint": "person",
                "ts_from": (now - timedelta(hours=3)).isoformat(),
                "ts_to": (now - timedelta(hours=1)).isoformat(),
            },
        )
    target_id = r.json()["request"]["targets"][0]["id"]

    # Sin respuestas aún: no hay aviso de resultado.
    assert (
        await db.execute(
            select(Alert).where(Alert.recipient == "requester-term")
        )
    ).scalars().all() == []

    with _as_user("owner-term"):
        await citizen.post(
            f"/vigilancia/evidence-requests/{target_id}/consent/",
            json={"approve": True},
        )

    r = await citizen.post(
        f"/vigilancia/edge/evidence-requests/{target_id}/respond/",
        json={
            "outcome": "skipped",
            "detail": {"reason": "history_empty", "scanned": 0},
        },
        headers=edge,
    )
    assert r.status_code == 200

    alerts = (
        (await db.execute(select(Alert).where(Alert.recipient == "requester-term")))
        .scalars()
        .all()
    )
    assert len(alerts) == 1
    assert alerts[0].payload["type"] == "retro_result"
    assert "historial disponible" in alerts[0].payload["title"]
    with _as_user("requester-term"):
        mine = await citizen.get("/vigilancia/evidence-requests/")
    assert mine.status_code == 200
    assert mine.json()[0]["coverage"] == {
        "reviewed": 0, "without_history": 1, "incomplete": 0, "limited": 0
    }
    with _as_user("other-user"):
        other = await citizen.get("/vigilancia/evidence-requests/")
    assert other.json() == []


async def test_my_alerts_includes_user_scoped_without_site(citizen, db):
    """El reporter sin cámaras propias ve sus avisos en la campana:
    my-alerts resuelve por payload->>'user_id' además del sitio."""
    from app.domains.vigilancia.models import Alert

    db.add(
        Alert(
            incident_id=None,
            channel="push",
            recipient="vecino-sin-cams",
            payload={
                "user_id": "vecino-sin-cams",
                "type": "retro_result",
                "message": "tu búsqueda terminó",
            },
            status="sent",
        )
    )
    await db.commit()

    with _as_user("vecino-sin-cams"):
        r = await citizen.get("/vigilancia/alerts/my-alerts/")
        assert r.status_code == 200
        mine = [
            a
            for a in r.json()
            if (a["payload"] or {}).get("type") == "retro_result"
        ]
        assert len(mine) == 1
        assert mine[0]["message"] == "tu búsqueda terminó"

    # Otro usuario NO la ve (scoping fail-closed).
    with _as_user("otro-vecino"):
        r = await citizen.get("/vigilancia/alerts/my-alerts/")
        assert all(
            (a["payload"] or {}).get("user_id") != "vecino-sin-cams"
            for a in r.json()
        )


async def test_retro_expired_notifies_reporter_on_edge_pull(citizen, db, monkeypatch):
    """El lazy-expiry del edge pull es el que cierra las búsquedas sin
    respuesta del dueño — el reporter recibe el aviso de cierre ahí."""
    from datetime import UTC, datetime, timedelta

    from app.domains.vigilancia import requests_api
    from app.domains.vigilancia.models import Alert, EvidenceRequest

    async def _noop(*a, **k):
        return []

    monkeypatch.setattr(requests_api, "send_push", _noop)

    with _as_user("owner-exp"):
        site_id, edge = await _site_with_agent(citizen)
        cam = await _camera(citizen, site_id)
        await _opt_in(citizen, cam)

    now = datetime.now(UTC)
    with _as_user("requester-exp"):
        r = await citizen.post(
            "/vigilancia/evidence-requests/",
            json={
                **LIMA,
                "ts_from": (now - timedelta(hours=3)).isoformat(),
                "ts_to": (now - timedelta(hours=1)).isoformat(),
            },
        )
    req_id = r.json()["request"]["id"]

    # El dueño nunca responde y la solicitud expira (se fuerza el reloj).
    req = await db.get(EvidenceRequest, req_id)
    req.expires_at = now - timedelta(minutes=1)
    await db.commit()

    r = await citizen.get("/vigilancia/edge/evidence-requests/", headers=edge)
    assert r.status_code == 200

    alerts = (
        (await db.execute(select(Alert).where(Alert.recipient == "requester-exp")))
        .scalars()
        .all()
    )
    assert len(alerts) == 1
    assert alerts[0].payload["type"] == "retro_result"
    assert alerts[0].payload["status"] == "expired"

    # Un segundo pull NO duplica el aviso (la solicitud ya está expired).
    r = await citizen.get("/vigilancia/edge/evidence-requests/", headers=edge)
    assert r.status_code == 200
    alerts = (
        (await db.execute(select(Alert).where(Alert.recipient == "requester-exp")))
        .scalars()
        .all()
    )
    assert len(alerts) == 1


@pytest.mark.parametrize("has_match", [False, True])
async def test_worker_expires_offline_retro(citizen, db, monkeypatch, has_match):
    import asyncio
    from datetime import UTC, datetime, timedelta

    from app import worker
    from app.domains.vigilancia.models import Alert

    with _as_user("owner-offline"):
        site_id, edge = await _site_with_agent(citizen)
        await _camera(citizen, site_id, "Entrada")
        await _camera(citizen, site_id, "Salida")

    now = datetime.now(UTC)
    search = {
        **LIMA,
        "ts_from": (now - timedelta(hours=3)).isoformat(),
        "ts_to": (now - timedelta(hours=1)).isoformat(),
    }
    with _as_user("requester-offline"):
        response = await citizen.post("/vigilancia/evidence-requests/", json=search)
        current = await citizen.post(
            "/vigilancia/evidence-requests/", json={**search, "note": "Vigente"}
        )
    assert response.status_code == current.status_code == 201

    request = response.json()["request"]
    first_id, second_id = [target["id"] for target in request["targets"]]
    with _as_user("owner-offline"):
        for target_id in (first_id, second_id):
            consent = await citizen.post(
                f"/vigilancia/evidence-requests/{target_id}/consent/",
                json={"approve": True},
            )
            assert consent.status_code == 200
    if has_match:
        upload = await citizen.post(
            f"/vigilancia/edge/evidence-requests/{first_id}/respond/",
            json={**_CAPTURED_E2E, "final": False},
            headers=edge,
        )
        assert upload.status_code == 200
        assert upload.json()["status"] == "searching"

    row = await db.get(EvidenceRequest, request["id"])
    row.expires_at = now - timedelta(minutes=1)
    await db.commit()

    redis = AsyncMock()
    redis.xreadgroup.side_effect = [None, asyncio.CancelledError()]
    monkeypatch.setattr(worker, "get_redis", lambda: redis)
    monkeypatch.setattr(worker, "sweep_queued", AsyncMock())
    monkeypatch.setattr(worker, "CONSISTENCY_INTERVAL_S", float("inf"))
    with pytest.raises(asyncio.CancelledError):
        await worker.run_forever()

    with _as_user("requester-offline"):
        listing = await citizen.get("/vigilancia/evidence-requests/")
        assert listing.status_code == 200
        matches = await citizen.get(f"/vigilancia/evidence-requests/{row.id}/evidence/")
        assert matches.status_code == 200
        assert len(matches.json()) == int(has_match)
        rows = {r["id"]: r for r in listing.json()}
    assert rows[row.id]["status"] == "expired"
    assert rows[row.id]["fulfilled_count"] == int(has_match)
    assert rows[current.json()["request"]["id"]]["status"] == "pending"
    first = await db.get(EvidenceRequestTarget, first_id)
    second = await db.get(EvidenceRequestTarget, second_id)
    assert first.status == second.status == "expired"

    with _as_user("owner-offline"):
        late = await citizen.post(
            f"/vigilancia/evidence-requests/{first_id}/consent/",
            json={"approve": False},
        )
        assert late.status_code == 410
    with _as_user("requester-offline"):
        after = await citizen.get(f"/vigilancia/evidence-requests/{row.id}/")
        assert after.json()["fulfilled_count"] == int(has_match)

    with _as_user("unrelated-requester"):
        detail = await citizen.get(f"/vigilancia/evidence-requests/{row.id}/")
        assert detail.status_code == 404

    # La reconexión no vuelve a servir la orden ni duplica su aviso.
    reconnected = await citizen.get("/vigilancia/edge/evidence-requests/", headers=edge)
    assert reconnected.status_code == 200
    assert reconnected.json()["requests"] == []
    alerts = (
        await db.scalars(select(Alert).where(Alert.recipient == "requester-offline"))
    ).all()
    assert len(alerts) == 1
    assert alerts[0].payload["type"] == "retro_result"
    assert alerts[0].payload["status"] == "expired"
    assert alerts[0].payload["request_id"] == row.id


@pytest.mark.parametrize("already_reported", [False, True])
async def test_concurrent_expiry_only_records_one_notice(db, already_reported):
    import asyncio
    from datetime import UTC, datetime, timedelta

    from app.domains.vigilancia.models import Alert
    from app.worker import sweep_evidence_expiry

    request = EvidenceRequest(
        reporter_sub="reporter-expiry-race",
        lat=LIMA["latitude"],
        lon=LIMA["longitude"],
        search_mode="retro",
        status="partial" if already_reported else "pending",
        expires_at=datetime.now(UTC) - timedelta(minutes=1),
    )
    db.add(request)
    if already_reported:
        await db.flush()
        db.add(
            Alert(
                channel="push",
                recipient=request.reporter_sub,
                payload={"type": "retro_result", "request_id": request.id},
                status="sent",
            )
        )
    await db.commit()

    counts = await asyncio.gather(sweep_evidence_expiry(), sweep_evidence_expiry())
    assert sorted(counts) == [0, 1]
    alerts = (
        await db.scalars(select(Alert).where(Alert.recipient == request.reporter_sub))
    ).all()
    assert len(alerts) == 1
    assert alerts[0].payload["request_id"] == request.id


async def test_retro_captures_reporter_pubkey_and_edge_receives_it(
    citizen, db, monkeypatch
):
    """La pubkey X25519 del reporter se captura del perfil al crear y
    viaja en el pull del edge — el sellado de matches es para ella."""
    from datetime import UTC, datetime, timedelta

    from app.domains.vigilancia import requests_api
    from app.domains.vigilancia.models import UserProfile

    async def _noop(*a, **k):
        return []

    monkeypatch.setattr(requests_api, "send_push", _noop)

    with _as_user("owner-pk"):
        site_id, edge = await _site_with_agent(citizen)
        cam = await _camera(citizen, site_id)
        await _opt_in(citizen, cam)

    db.add(UserProfile(sub="requester-pk", pubkey="ab" * 32))
    await db.commit()

    now = datetime.now(UTC)
    with _as_user("requester-pk"):
        r = await citizen.post(
            "/vigilancia/evidence-requests/",
            json={
                **LIMA,
                "ts_from": (now - timedelta(hours=3)).isoformat(),
                "ts_to": (now - timedelta(hours=1)).isoformat(),
            },
        )
    assert r.status_code == 201
    assert r.json()["request"]["has_reporter_pubkey"] is True
    target_id = r.json()["request"]["targets"][0]["id"]

    # Forward no captura pubkey (comportamiento R41 intacto).
    with _as_user("requester-pk"):
        r2 = await citizen.post(
            "/vigilancia/evidence-requests/",
            json={"latitude": LIMA["latitude"] + 0.02, "longitude": LIMA["longitude"]},
        )
    assert r2.json()["request"]["has_reporter_pubkey"] is False

    with _as_user("owner-pk"):
        await citizen.post(
            f"/vigilancia/evidence-requests/{target_id}/consent/",
            json={"approve": True},
        )

    r = await citizen.get("/vigilancia/edge/evidence-requests/", headers=edge)
    reqs = r.json()["requests"]
    retro = [x for x in reqs if x["search_mode"] == "retro"]
    assert len(retro) == 1
    assert retro[0]["reporter_pubkey"] == "ab" * 32


async def test_requester_without_pubkey_marks_flag(citizen, db, monkeypatch):
    """Sin clave publicada: la búsqueda se crea igual (la UI avisa) pero
    has_reporter_pubkey=False — el edge debe fail-closed con ella."""
    from datetime import UTC, datetime, timedelta

    from app.domains.vigilancia import requests_api

    async def _noop(*a, **k):
        return []

    monkeypatch.setattr(requests_api, "send_push", _noop)

    with _as_user("owner-nopk"):
        site_id, edge = await _site_with_agent(citizen)
        cam = await _camera(citizen, site_id)
        await _opt_in(citizen, cam)

    now = datetime.now(UTC)
    with _as_user("requester-sin-clave"):
        r = await citizen.post(
            "/vigilancia/evidence-requests/",
            json={
                **LIMA,
                "ts_from": (now - timedelta(hours=2)).isoformat(),
                "ts_to": (now - timedelta(hours=1)).isoformat(),
            },
        )
    assert r.status_code == 201
    assert r.json()["request"]["has_reporter_pubkey"] is False


async def test_evidence_list_and_media_for_reporter(citizen, db, monkeypatch):
    """El reporter lista sus matches sin identidad de cámara y descarga
    el blob — terceros y el dueño de la cámara reciben 404."""
    from datetime import UTC, datetime, timedelta

    from app.domains.vigilancia import requests_api

    async def _noop(*a, **k):
        return []

    monkeypatch.setattr(requests_api, "send_push", _noop)

    with _as_user("owner-ev"):
        site_id, edge = await _site_with_agent(citizen)
        cam = await _camera(citizen, site_id)
        await _opt_in(citizen, cam)

    now = datetime.now(UTC)
    with _as_user("requester-ev"):
        r = await citizen.post(
            "/vigilancia/evidence-requests/",
            json={
                **LIMA,
                "class_hint": "dog",
                "ts_from": (now - timedelta(hours=3)).isoformat(),
                "ts_to": (now - timedelta(hours=1)).isoformat(),
            },
        )
    req_id = r.json()["request"]["id"]
    target_id = r.json()["request"]["targets"][0]["id"]

    with _as_user("owner-ev"):
        await citizen.post(
            f"/vigilancia/evidence-requests/{target_id}/consent/",
            json={"approve": True},
        )

    r = await citizen.post(
        f"/vigilancia/edge/evidence-requests/{target_id}/respond/",
        json={**_CAPTURED_E2E, "final": True},
        headers=edge,
    )
    assert r.status_code == 200

    with _as_user("requester-ev"):
        r = await citizen.get(f"/vigilancia/evidence-requests/{req_id}/evidence/")
        assert r.status_code == 200
        items = r.json()
        assert len(items) == 1
        assert items[0]["seq"] == 1
        assert items[0]["class"] == "dog"
        assert items[0]["has_snapshot"] is True
        # Privacidad: nada que identifique la cámara o al vecino.
        assert "camera_id" not in items[0]
        assert "camera_name" not in items[0]
        ev_id = items[0]["event_id"]

        r = await citizen.get(
            f"/vigilancia/evidence-requests/{req_id}/media/{ev_id}/snapshot/"
        )
        assert r.status_code == 200
        assert r.content == _CIPHERTEXT

    # Tercero: 404 en lista y en media (no revela ni existencia).
    with _as_user("intruso-ev"):
        r = await citizen.get(f"/vigilancia/evidence-requests/{req_id}/evidence/")
        assert r.status_code == 404
        r = await citizen.get(
            f"/vigilancia/evidence-requests/{req_id}/media/{ev_id}/snapshot/"
        )
        assert r.status_code == 404

    # El DUEÑO de la cámara tampoco la ve por aquí (regla 13) — es del caso.
    with _as_user("owner-ev"):
        r = await citizen.get(f"/vigilancia/evidence-requests/{req_id}/evidence/")
        assert r.status_code == 404

    # Un evento ajeno a la solicitud no se puede colar por la media URL.
    with _as_user("requester-ev"):
        r = await citizen.get(
            f"/vigilancia/evidence-requests/{req_id}/media/999999/snapshot/"
        )
        assert r.status_code == 404
