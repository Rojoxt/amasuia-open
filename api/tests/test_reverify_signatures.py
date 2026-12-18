"""Re-verificación batch de `signature_valid` — histórico false-negativos.

El ingest antiguo comparaba el content-hash firmado contra el chain
hash → 738 eventos con firma válida quedaron marcados False. El script
scripts/reverify_signatures.py los corrige recomputando el hash
canónico y re-evaluando la Ed25519 con la pubkey pinneada del agente.
"""

import hashlib
from datetime import UTC, datetime

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


async def _seed(db):
    from app.domains.vigilancia.models import Agent, Camera, Site

    site = Site(owner_user_id="citizen-reverify", name="Casa", type="home")
    db.add(site)
    await db.flush()
    cam = Camera(site_id=site.id, name="Plaza", brand="ezviz")
    db.add(cam)
    await db.flush()
    priv = Ed25519PrivateKey.generate()
    pub_hex = priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    agent = Agent(
        site_id=site.id,
        kind="box",
        device_key_hash=hashlib.sha256(b"dk").hexdigest(),
        evidence_pubkey=pub_hex,
    )
    db.add(agent)
    await db.flush()
    return site, cam, agent, priv


def _signed_event(db, *, cam, agent, priv, ts, objects, snap_sha):
    from app.domains.vigilancia import evidence
    from app.domains.vigilancia.models import Event

    claimed = evidence.content_hash(cam.id, ts, "polling", objects, snap_sha)
    sig = priv.sign(claimed.encode()).hex()
    ev = Event(
        camera_id=cam.id,
        agent_id=agent.id,
        site_id=cam.site_id,
        ts=ts,
        source="polling",
        objects=objects,
        snapshot_sha256=snap_sha,
        signature_sha256=claimed,
        signature_ed25519=sig,
        signature_valid=False,  # bug histórico: grabado False aunque válida
    )
    db.add(ev)
    return ev


async def test_reverify_fixes_false_negatives(db):
    from scripts.reverify_signatures import reverify_batch

    site, cam, agent, priv = await _seed(db)
    ts = datetime(2026, 11, 1, 12, 0, 0, tzinfo=UTC)
    ok = _signed_event(
        db, cam=cam, agent=agent, priv=priv, ts=ts,
        objects=[{"class": "person", "conf": 0.9}],
        snap_sha=hashlib.sha256(b"jpeg").hexdigest(),
    )
    # Evento con firma genuinamente inválida (claimed ≠ contenido) —
    # ya estaba False y queda False (still_false).
    bad = _signed_event(
        db, cam=cam, agent=agent, priv=priv, ts=ts,
        objects=[{"class": "person", "conf": 0.9}],
        snap_sha=hashlib.sha256(b"jpeg").hexdigest(),
    )
    bad.signature_sha256 = "0" * 64  # claimed alterado → firma no calza
    # Evento grabado True con objects alterado post-firma — la firma
    # Ed25519 sigue siendo auténtica (cubre el claimed, no la fila):
    # queda True y se cuenta en sig_ok_hash_mismatch (deriva/tamper
    # indistinguible en histórico — se reporta, no se degrada).
    tampered = _signed_event(
        db, cam=cam, agent=agent, priv=priv, ts=ts,
        objects=[{"class": "person", "conf": 0.9}],
        snap_sha=hashlib.sha256(b"jpeg").hexdigest(),
    )
    tampered.signature_valid = True
    tampered.objects = [{"class": "car", "conf": 0.1}]  # alterado post-firma
    await db.commit()

    dry = await reverify_batch(db, apply=False, batch=100)
    assert dry["fixed_true"] == 1
    assert dry["still_false"] == 1
    assert dry["sig_ok_hash_mismatch"] == 1
    await db.refresh(ok)
    assert ok.signature_valid is False  # dry-run no escribe

    stats = await reverify_batch(db, apply=True, batch=100)
    assert stats["fixed_true"] == 1
    assert stats["still_false"] == 1
    assert stats["sig_ok_hash_mismatch"] == 1
    await db.refresh(ok)
    await db.refresh(bad)
    await db.refresh(tampered)
    assert ok.signature_valid is True
    assert bad.signature_valid is False
    assert tampered.signature_valid is True


async def test_reverify_marks_unsigned_as_not_evaluable(db):
    from scripts.reverify_signatures import reverify_batch

    site, cam, agent, priv = await _seed(db)
    from app.domains.vigilancia.models import Event

    ev = Event(
        camera_id=cam.id,
        agent_id=agent.id,
        site_id=site.id,
        ts=datetime(2026, 11, 1, 12, 0, 0, tzinfo=UTC),
        source="polling",
        objects=None,
        signature_valid=False,
    )
    db.add(ev)
    await db.commit()
    stats = await reverify_batch(db, apply=True, batch=100)
    assert stats["fixed_true"] == 0 and stats["newly_false"] == 0
    await db.refresh(ev)
    assert ev.signature_valid is False
