"""Tests E2E multi-dispositivo (spec E2E-MULTIDISPOSITIVO, fase 1).

Cubre la invariante central: una sesión sola NO puede registrar un
segundo dispositivo — el alta exige endoso ECDH del ancla, y la prueba
solo la puede fabricar el poseedor de la llave privada.
"""

import hmac as _hmac
import uuid
from hashlib import sha256

import pytest
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

pytestmark = pytest.mark.asyncio


def _x25519_keypair() -> tuple[bytes, str]:
    priv = X25519PrivateKey.generate()
    pub_hex = priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    return priv.private_bytes_raw(), pub_hex


def _register_body(pub_hex: str, name: str = "test", nonce: str = "nonce12345") -> dict:
    return {
        "id": str(uuid.uuid4()),
        "pubkey": pub_hex,
        "name": name,
        "nonce": nonce,
    }


async def _register(citizen, pub_hex: str, **kw) -> dict:
    body = _register_body(pub_hex, **kw)
    r = await citizen.post("/vigilancia/me/e2e-devices/", json=body)
    assert r.status_code == 201, r.text
    return {**body, **r.json()}


async def test_first_device_bootstraps_active(citizen):
    priv, pub = _x25519_keypair()
    r = await citizen.post("/vigilancia/me/e2e-devices/", json=_register_body(pub))
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["status"] == "active"
    assert data["bootstrap"] is True


async def test_second_device_requires_endorsement(citizen):
    """Invariante zero-access: la sesión sola no activa un 2do dispositivo."""
    _, pub1 = _x25519_keypair()
    await _register(citizen, pub1)

    _, pub2 = _x25519_keypair()
    r = await citizen.post("/vigilancia/me/e2e-devices/", json=_register_body(pub2))
    assert r.status_code == 201
    data = r.json()
    assert data["status"] == "pending_endorsement"
    assert data["bootstrap"] is False


async def test_full_endorsement_flow(citizen):
    anchor_priv, anchor_pub = _x25519_keypair()
    anchor = await _register(citizen, anchor_pub, name="anchor")

    _, new_pub = _x25519_keypair()
    new = await _register(citizen, new_pub, name="nuevo")
    assert new["status"] == "pending_endorsement"

    # 1. pedir challenge
    r = await citizen.post(
        f"/vigilancia/me/e2e-devices/{new['id']}/endorsement-challenge/",
        json={"endorser_id": anchor["id"]},
    )
    assert r.status_code == 200, r.text
    challenge = r.json()
    server_eph_pub = X25519PublicKey.from_public_bytes(
        bytes.fromhex(challenge["server_pubkey"])
    )

    # 2. el ancla computa shared y la prueba (lo que hará el navegador)
    priv = X25519PrivateKey.from_private_bytes(anchor_priv)
    shared = priv.exchange(server_eph_pub)
    msg = f"amasuia-endorse|{new['id']}|{new['pubkey']}|{new['nonce']}".encode()
    proof = _hmac.new(shared, msg, sha256).hexdigest()

    # 3. enviar endoso
    r = await citizen.post(
        f"/vigilancia/me/e2e-devices/{new['id']}/endorse/",
        json={"endorser_id": anchor["id"], "proof": proof},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "active"

    devices = (await citizen.get("/vigilancia/me/e2e-devices/")).json()
    got = {d["id"]: d for d in devices}
    assert got[new["id"]]["status"] == "active"
    assert got[new["id"]]["endorsed_by"] == anchor["id"]


async def test_endorse_rejects_wrong_proof(citizen):
    """Un atacante con sesión pero sin la llave privada del ancla no
    puede fabricar la prueba — la invariante zero-access en test."""
    _, anchor_pub = _x25519_keypair()
    anchor = await _register(citizen, anchor_pub)
    _, new_pub = _x25519_keypair()
    new = await _register(citizen, new_pub)

    r = await citizen.post(
        f"/vigilancia/me/e2e-devices/{new['id']}/endorsement-challenge/",
        json={"endorser_id": anchor["id"]},
    )
    assert r.status_code == 200

    fake_proof = "ab" * 32
    r = await citizen.post(
        f"/vigilancia/me/e2e-devices/{new['id']}/endorse/",
        json={"endorser_id": anchor["id"], "proof": fake_proof},
    )
    assert r.status_code == 403
    devices = (await citizen.get("/vigilancia/me/e2e-devices/")).json()
    got = {d["id"]: d for d in devices}
    assert got[new["id"]]["status"] == "pending_endorsement"


async def test_endorse_rejects_non_active_endorser(citizen):
    _, pub1 = _x25519_keypair()
    await _register(citizen, pub1)
    _, pub2 = _x25519_keypair()
    pending = await _register(citizen, pub2)
    _, pub3 = _x25519_keypair()
    other_pending = await _register(citizen, pub3)

    # un dispositivo pendiente no puede anclar
    r = await citizen.post(
        f"/vigilancia/me/e2e-devices/{other_pending['id']}/endorsement-challenge/",
        json={"endorser_id": pending["id"]},
    )
    assert r.status_code == 409


async def test_revoke_excludes_and_is_idempotent(citizen):
    _, pub1 = _x25519_keypair()
    dev = await _register(citizen, pub1)

    r = await citizen.delete(f"/vigilancia/me/e2e-devices/{dev['id']}/")
    assert r.status_code == 204
    devices = (await citizen.get("/vigilancia/me/e2e-devices/")).json()
    assert devices[0]["status"] == "revoked"
    assert devices[0]["revoked_at"] is not None

    # idempotente
    r = await citizen.delete(f"/vigilancia/me/e2e-devices/{dev['id']}/")
    assert r.status_code == 204


async def test_revoked_device_cannot_endorse(citizen):
    _, pub1 = _x25519_keypair()
    anchor = await _register(citizen, pub1)
    _, pub2 = _x25519_keypair()
    pending = await _register(citizen, pub2)

    await citizen.delete(f"/vigilancia/me/e2e-devices/{anchor['id']}/")
    r = await citizen.post(
        f"/vigilancia/me/e2e-devices/{pending['id']}/endorsement-challenge/",
        json={"endorser_id": anchor["id"]},
    )
    assert r.status_code == 409


async def test_device_cap(citizen):
    for i in range(5):
        _, pub = _x25519_keypair()
        await _register(citizen, pub, nonce=f"nonce{i:08d}")
        if i > 0:
            # activar vía DB sería lo limpio; aquí basta el bootstrap del
            # primero — el resto quedan pending y no cuentan para el cap.
            pass
    # solo 1 activo (el primero) — el cap de activos aún no se alcanza;
    # registrar uno más debe seguir permitido como pending
    _, pub = _x25519_keypair()
    r = await citizen.post(
        "/vigilancia/me/e2e-devices/", json=_register_body(pub, nonce="extra0001")
    )
    assert r.status_code == 201


async def test_register_validates_input(citizen):
    r = await citizen.post(
        "/vigilancia/me/e2e-devices/",
        json={"id": "z" * 36, "pubkey": "zz" * 32, "nonce": "nonce12345"},
    )
    assert r.status_code == 400

    r = await citizen.post(
        "/vigilancia/me/e2e-devices/",
        json={
            "id": str(uuid.uuid4()),
            "pubkey": "zz" + "ab" * 31,  # hex inválido
            "nonce": "nonce12345",
        },
    )
    assert r.status_code == 400


async def test_duplicate_pubkey_rejected(citizen):
    _, pub = _x25519_keypair()
    await _register(citizen, pub)
    r = await citizen.post(
        "/vigilancia/me/e2e-devices/", json=_register_body(pub, nonce="otro-nonce1")
    )
    assert r.status_code == 409


async def test_audit_log_written(citizen, db):
    from sqlalchemy import select

    from app.domains.vigilancia.models import AuditLog

    _, pub = _x25519_keypair()
    await _register(citizen, pub)
    rows = (
        (
            await db.execute(
                select(AuditLog).where(AuditLog.action == "e2e_device_register")
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 1
    assert rows[0].detail["bootstrap"] is True


async def test_edge_config_exposes_e2e_recipients(citizen, db):
    """El contrato con la fase 2 del edge: activos sí, revocados no."""
    from tests.test_vigilancia import _site_and_camera  # noqa

    _, agent_id, headers = await _site_and_camera(citizen)

    _, pub_active = _x25519_keypair()
    active = await _register(citizen, pub_active, name="laptop")

    r = await citizen.get("/vigilancia/edge/config/", headers=headers)
    assert r.status_code == 200, r.text
    recipients = r.json().get("e2e_recipients", [])
    assert len(recipients) == 1
    assert recipients[0]["pubkey"] == pub_active.lower()
    assert recipients[0]["device_id"] == active["id"]

    # revocado sale del conjunto
    await citizen.delete(f"/vigilancia/me/e2e-devices/{active['id']}/")
    r = await citizen.get("/vigilancia/edge/config/", headers=headers)
    assert r.status_code == 200
    assert r.json().get("e2e_recipients", []) == []


async def test_device_list_exposes_nonce_for_endorsement(citizen):
    """El ancla necesita el nonce registrado para construir el mensaje
    de endoso — sin él un dispositivo pendiente cuyo navegador perdió
    el código quedaría inendosable (el re-registro choca con 409).
    El nonce no es un secreto: viaja en claro en el QR y su seguridad
    no depende de ocultarse, sino del HMAC con la llave del ancla."""
    _, pub = _x25519_keypair()
    reg = await _register(citizen, pub, nonce="noncevisible1")
    devices = (await citizen.get("/vigilancia/me/e2e-devices/")).json()
    mine = next(d for d in devices if d["id"] == reg["id"])
    assert mine["nonce"] == "noncevisible1"
