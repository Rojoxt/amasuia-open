"""Ledger de integridad de evidencia (T33/R31).

- El edge firma cada evento con Ed25519 sobre el content-hash
  canónico (agent/signer.py es la referencia — ambos lados deben
  producir el mismo string byte a byte).
- La API encadena los eventos por sitio: chain_hash[i] =
  sha256(chain_hash[i-1] | content_hash[i]). Modificar un evento
  antiguo rompe todos los enlaces posteriores.
- GET /evidence/verify/{id} recalcula todo desde los campos
  almacenados — la verificación no confía en los hashes guardados.
"""

import hashlib
import json
from datetime import UTC, datetime

from cryptography.hazmat.primitives import serialization

from app.config import settings

GENESIS_CHAIN = "0" * 64


def canonical_content(
    camera_id: int,
    ts_iso: str,
    source: str,
    objects: list[dict] | None,
    snapshot_sha: str,
) -> str:
    """Réplica exacta de agent/signer.canonical_content."""
    return f"{camera_id}|{ts_iso}|{source}|{objects_sha(objects)}|{snapshot_sha}"


def objects_sha(objects: list[dict] | None) -> str:
    canon = json.dumps(objects, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canon.encode()).hexdigest()


def snapshot_sha(snapshot_b64: str | None) -> str:
    return hashlib.sha256((snapshot_b64 or "").encode()).hexdigest()


def content_hash(
    camera_id: int,
    ts: datetime,
    source: str,
    objects: list[dict] | None,
    snap_sha: str,
) -> str:
    """sha256 del contenido canónico — es lo que el edge firma."""
    ts_iso = (
        ts.astimezone(UTC).isoformat()
        if ts.tzinfo
        else ts.replace(tzinfo=UTC).isoformat()
    )
    canon = canonical_content(camera_id, ts_iso, source, objects, snap_sha)
    return hashlib.sha256(canon.encode()).hexdigest()


def chain_link(prev_chain: str | None, event_content_hash: str) -> str:
    """Eslabón siguiente de la cadena por sitio."""
    prev = prev_chain or GENESIS_CHAIN
    return hashlib.sha256(f"{prev}|{event_content_hash}".encode()).hexdigest()


def verify_ed25519(pubkey_hex: str, signature_hex: str, message: bytes) -> bool:
    """True si la firma ed25519 es válida para `message` bajo `pubkey`."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PublicKey,
    )

    try:
        pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(pubkey_hex))
        pub.verify(bytes.fromhex(signature_hex), message)
        return True
    except (InvalidSignature, ValueError):
        return False


def anchor_message(
    site_id: int,
    head_event_id: int,
    chain_head: str,
    events_count: int,
    anchored_at: datetime,
) -> str:
    """Mensaje canónico firmado por la clave de anclaje del servidor."""
    return (
        f"{site_id}|{head_event_id}|{chain_head}|"
        f"{events_count}|{anchored_at.isoformat()}"
    )


def anchor_pubkey_hex() -> str | None:
    """Pubkey de anclaje del servidor (None si no está configurada)."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )

    if not settings.anchor_privkey:
        return None
    priv = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(settings.anchor_privkey))
    return (
        priv.public_key()
        .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        .hex()
    )


async def verify_anchor(db, anchor) -> dict:
    """Verificación de un ancla de cadena: firma del servidor sobre el
    mensaje canónico + el evento head existe y su chain_hash coincide
    con el ancla (replay completo de la cadena queda para export)."""
    from app.domains.vigilancia.models import Event

    pub = anchor_pubkey_hex()
    sig_ok = (
        verify_ed25519(
            pub,
            anchor.signature,
            anchor_message(
                anchor.site_id,
                anchor.head_event_id,
                anchor.chain_head,
                anchor.events_count,
                anchor.anchored_at,
            ).encode(),
        )
        if pub
        else None
    )
    head = await db.get(Event, anchor.head_event_id)
    head_ok = head is not None and head.chain_hash == anchor.chain_head
    return {
        "anchor_id": anchor.id,
        "site_id": anchor.site_id,
        "head_event_id": anchor.head_event_id,
        "chain_head": anchor.chain_head,
        "events_count": anchor.events_count,
        "anchored_at": anchor.anchored_at.isoformat(),
        "signature_valid": sig_ok,
        "head_event_ok": head_ok,
        "server_pubkey": pub,
    }


async def verify_event(db, ev) -> dict:
    """Verificación completa de un evento — usada por el endpoint
    público staff y por el PDF de denuncia (T36). Recalcula todo
    desde los campos almacenados."""
    from sqlalchemy import select

    from app.domains.vigilancia.models import Agent, Event

    snap_sha = ev.snapshot_sha256 or snapshot_sha(None)
    chash = content_hash(ev.camera_id, ev.ts, ev.source, ev.objects, snap_sha)

    signature_valid = None
    agent = await db.get(Agent, ev.agent_id) if ev.agent_id else None
    # Fuente de verdad: la pubkey PINNEADA (0018). caps queda como
    # fallback para agents registrados antes del pinning.
    pubkey = (
        (agent.evidence_pubkey or (agent.caps or {}).get("evidence_pubkey"))
        if agent
        else None
    )
    if ev.signature_ed25519 and pubkey and ev.signature_sha256:
        signature_valid = verify_ed25519(
            pubkey, ev.signature_ed25519, ev.signature_sha256.encode()
        )

    prev_chain = (
        await db.execute(
            select(Event.chain_hash)
            .where(Event.site_id == ev.site_id, Event.id < ev.id)
            .order_by(Event.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    expected_chain = chain_link(prev_chain, chash)
    chain_ok = ev.prev_chain_hash == prev_chain and ev.chain_hash == expected_chain

    next_link = (
        await db.execute(
            select(Event.prev_chain_hash)
            .where(Event.site_id == ev.site_id, Event.id > ev.id)
            .order_by(Event.id)
            .limit(1)
        )
    ).scalar_one_or_none()
    chain_forward_ok = next_link is None or next_link == ev.chain_hash

    return {
        "event_id": ev.id,
        "site_id": ev.site_id,
        "content_hash": chash,
        "edge_claimed_hash": ev.signature_sha256,
        "content_integrity": ev.signature_sha256 is None
        or ev.signature_sha256 == chash,
        "signature_ed25519": ev.signature_ed25519,
        "signature_valid": signature_valid,
        "agent_pubkey_known": pubkey is not None,
        "chain_hash": ev.chain_hash,
        "prev_chain_hash": ev.prev_chain_hash,
        "chain_ok": chain_ok,
        "chain_forward_ok": chain_forward_ok,
        "tamper_evident": bool(signature_valid and chain_ok and chain_forward_ok),
    }
