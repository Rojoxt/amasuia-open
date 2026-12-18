import base64
from datetime import UTC, datetime

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import select

from app.domains.vigilancia import evidence
from app.domains.vigilancia.models import Agent, Event, PendingClip, Site
from tests.test_vigilancia import _site_and_camera


@pytest.fixture
async def e2e_site(citizen, db):
    camera_id, agent_id, headers = await _site_and_camera(citizen)
    agent = await db.get(Agent, agent_id)
    site = await db.get(Site, agent.site_id)
    site.evidence_pubkey = "12" * 32
    signer = Ed25519PrivateKey.generate()
    agent.evidence_pubkey = signer.public_key().public_bytes_raw().hex()
    await db.commit()
    return camera_id, headers, signer


async def test_ingest_e2e_site_keeps_signature_and_omits_legacy_media(
    citizen, db, e2e_site
):
    camera_id, headers, signer = e2e_site
    ts = datetime.now(UTC)
    snap = base64.b64encode(b"\xff\xd8\xff" + b"J" * 80).decode()
    snapshot_hash = evidence.snapshot_sha(snap)
    claimed = evidence.content_hash(camera_id, ts, "motion", [], snapshot_hash)
    db.add(PendingClip(camera_id=camera_id, ts=ts, clip_key="clips/legacy.mp4"))
    await db.commit()

    response = await citizen.post(
        "/vigilancia/ingest/events/",
        headers=headers,
        json={
            "events": [
                {
                    "camera_id": camera_id,
                    "ts": ts.isoformat(),
                    "source": "motion",
                    "objects": [],
                    "snapshot_b64": snap,
                    "signature_sha256": claimed,
                    "signature_ed25519": signer.sign(claimed.encode()).hex(),
                }
            ]
        },
    )
    assert response.status_code == 200
    assert response.json()["accepted"] == 1
    event = (await db.scalars(select(Event))).one()
    assert event.snapshot_key is None
    assert event.clip_key is None
    assert event.snapshot_sha256 == snapshot_hash
    assert event.signature_valid is True
    assert (await evidence.verify_event(db, event))["tamper_evident"] is True


@pytest.mark.parametrize("scheme", [None, "e2e-v1"])
async def test_e2e_clip_rejects_plain_mp4(citizen, db, e2e_site, scheme):
    camera_id, headers, _ = e2e_site
    response = await citizen.post(
        "/vigilancia/edge/clips/",
        headers=headers,
        json={
            "camera_id": camera_id,
            "ts": datetime.now(UTC).isoformat(),
            "clip_b64": base64.b64encode(b"\x00\x00\x00\x20ftyp" + b"M" * 80).decode(),
            "enc_scheme": scheme,
        },
    )
    assert response.status_code == 400
    assert (await db.scalars(select(PendingClip))).all() == []

async def test_ingest_e2e_site_keeps_encrypted_snapshot(citizen, db, e2e_site):
    camera_id, headers, _ = e2e_site
    response = await citizen.post(
        "/vigilancia/ingest/events/",
        headers=headers,
        json={
            "events": [
                {
                    "camera_id": camera_id,
                    "ts": datetime.now(UTC).isoformat(),
                    "source": "motion",
                    "snapshot_b64": base64.b64encode(b"\x88" * 100).decode(),
                    "enc_scheme": "e2e-v1",
                    "wrapped_keys": {"citizen": "ab" * 80},
                }
            ]
        },
    )
    assert response.status_code == 200
    assert response.json()["accepted"] == 1
    event = (await db.scalars(select(Event))).one()
    assert event.enc_scheme == "e2e-v1"
    assert event.snapshot_key.endswith(".bin")
