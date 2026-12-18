"""E2E multi-dispositivo (spec E2E-MULTIDISPOSITIVO, fase 1).

Cada navegador/equipo del ciudadano es un dispositivo con par X25519
propio. El servidor almacena solo pubkeys y metadatos — el zero-access
no cambia.

Invariante de seguridad: el ALTA de un dispositivo nuevo (cuando ya
existe uno activo) exige endoso criptográfico del ancla — prueba de
posesión por ECDH+HMAC con las primitivas X25519 que ya existen en
cliente y servidor, sin conversión de llaves ni esquemas de firma
nuevos. Una sesión comprometida no basta para registrar llaves: el
servidor no puede fabricar el secreto compartido. La revocación sí
puede ir por sesión porque solo retira acceso (un servidor malicioso
causa DoS visible, no compromiso de confidencialidad).

Nota de implementación: la spec bosquejó firma Ed25519 con llave
convertida; la conversión X25519→Ed25519 es unidireccional y no está
disponible para llaves X25519 nativas — ECDH proof-of-possession
cumple la misma invariante sin migrar las llaves existentes.
"""

import base64
import hmac as _hmac
import uuid as _uuid
from datetime import UTC, datetime
from hashlib import sha256
from typing import Annotated, Literal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.auth import require_user
from app.database import get_db
from app.domains.vigilancia.models import AuditLog, E2EDevice, Site

router = APIRouter()

_PublicKey = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class EvidencePolicyIn(BaseModel):
    authority: _PublicKey
    payload: str = Field(min_length=1, max_length=4096)
    signature: str = Field(pattern=r"^[0-9a-f]{128}$")


class _SignedDevice(BaseModel):
    id: _uuid.UUID
    pubkey: _PublicKey


class _SignedPolicy(BaseModel):
    type: Literal["amasuia-evidence-recipients-v1"]
    site_id: int = Field(strict=True, gt=0)
    revision: int = Field(strict=True, gt=0, le=2**53 - 1)
    citizen: _PublicKey
    devices: list[_SignedDevice] = Field(max_length=5)


def _require_policy_pilot(site_id: int) -> None:
    enabled_site = settings.e2e_policy_pilot_site_id
    if not enabled_site or site_id != enabled_site:
        raise HTTPException(404, "sitio no encontrado")


@router.get("/sites/{site_id}/e2e-policy/")
async def get_signed_evidence_policy(
    site_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict | None:
    """Entrega el sobre firmado al titular del sitio."""
    _require_policy_pilot(site_id)
    site = await db.get(Site, site_id)
    if not site or site.owner_user_id != str(claims["sub"]):
        raise HTTPException(404, "sitio no encontrado")
    return site.signed_e2e_policy


@router.put("/sites/{site_id}/e2e-policy/")
async def set_signed_evidence_policy(
    site_id: int,
    body: EvidencePolicyIn,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Guarda una revisión firmada para que la valide el Edge con su propia ancla."""
    _require_policy_pilot(site_id)
    site = await db.scalar(
        select(Site)
        .where(Site.id == site_id, Site.owner_user_id == str(claims["sub"]))
        .with_for_update()
    )
    if site is None:
        raise HTTPException(404, "sitio no encontrado")
    try:
        raw = base64.b64decode(body.payload, validate=True)
        authority = Ed25519PublicKey.from_public_bytes(bytes.fromhex(body.authority))
        authority.verify(bytes.fromhex(body.signature), raw)
        manifest = _SignedPolicy.model_validate_json(raw)
    except (ValueError, InvalidSignature):
        raise HTTPException(400, "política firmada inválida") from None
    if manifest.site_id != site_id or manifest.citizen != site.evidence_pubkey:
        raise HTTPException(400, "la política no coincide con el sitio o su llave")
    if len({d.id for d in manifest.devices}) != len(manifest.devices):
        raise HTTPException(400, "destinatarios duplicados")

    candidate = {**body.model_dump(), "revision": manifest.revision}
    previous = site.signed_e2e_policy
    if previous == candidate:
        return candidate
    if previous and (
        body.authority != previous["authority"]
        or manifest.revision <= previous["revision"]
    ):
        raise HTTPException(409, "autoridad o revisión en conflicto")
    site.signed_e2e_policy = candidate
    await db.commit()
    return candidate


E2E_MAX_DEVICES = 5
E2E_ENDORSE_TTL_S = 600
_HEX64 = set("0123456789abcdef")


def _valid_pubkey_hex(pubkey: str) -> bool:
    return len(pubkey) == 64 and all(c in _HEX64 for c in pubkey.lower())


def _device_out(d: E2EDevice) -> dict:
    return {
        "id": d.id,
        "name": d.name,
        "pubkey": d.pubkey,
        # El nonce NO es un secreto: viaja en claro en el QR y forma parte
        # del mensaje de endoso que cualquier verificador puede recomputar.
        # Exponerlo es necesario para que el ancla construya el mensaje —
        # sin él un dispositivo pendiente cuyo navegador perdió el código
        # quedaría inendosable (el re-registro choca con 409).
        "nonce": d.nonce,
        "status": d.status,
        "endorsed_by": d.endorsed_by,
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "activated_at": d.activated_at.isoformat() if d.activated_at else None,
        "revoked_at": d.revoked_at.isoformat() if d.revoked_at else None,
        "last_used_at": d.last_used_at.isoformat() if d.last_used_at else None,
    }


class E2EDeviceRegisterIn(BaseModel):
    # id uuid generado en el cliente — el QR lo lleva antes del alta,
    # así el endoso cubre exactamente este dispositivo.
    id: str = Field(min_length=36, max_length=36)
    pubkey: str = Field(min_length=64, max_length=64)
    name: str = Field(default="", max_length=120)
    nonce: str = Field(min_length=8, max_length=64)


class E2EChallengeIn(BaseModel):
    endorser_id: str = Field(min_length=36, max_length=36)


class E2EEndorseIn(BaseModel):
    endorser_id: str = Field(min_length=36, max_length=36)
    proof: str = Field(min_length=64, max_length=64)


def _endorsement_message(device: E2EDevice) -> bytes:
    return f"amasuia-endorse|{device.id}|{device.pubkey}|{device.nonce}".encode()


@router.post("/me/e2e-devices/", status_code=201)
async def e2e_device_register(
    body: E2EDeviceRegisterIn,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Registra un dispositivo E2E nuevo.

    Bootstrap: si el usuario no tiene ningún dispositivo activo, el
    primero nace activo por sesión (equivalente al flujo evidence_pubkey
    actual — no peor que el status quo). Con al menos un dispositivo
    activo, el nuevo queda pending_endorsement hasta que un dispositivo
    activo lo endose criptográficamente: la sesión sola no basta.
    """
    sub = str(claims["sub"])
    try:
        _uuid.UUID(body.id)
    except ValueError:
        raise HTTPException(400, "id debe ser uuid") from None
    if not _valid_pubkey_hex(body.pubkey):
        raise HTTPException(400, "pubkey debe ser hex x25519 (64 chars)")

    if await db.get(E2EDevice, body.id):
        raise HTTPException(409, "device id ya registrado")
    dup = (
        await db.execute(
            select(E2EDevice).where(E2EDevice.pubkey == body.pubkey.lower())
        )
    ).scalar_one_or_none()
    if dup:
        raise HTTPException(409, "pubkey ya registrada")

    actives = (
        (
            await db.execute(
                select(E2EDevice).where(
                    E2EDevice.owner_user_id == sub,
                    E2EDevice.status == "active",
                )
            )
        )
        .scalars()
        .all()
    )
    if len(actives) >= E2E_MAX_DEVICES:
        raise HTTPException(409, "tope de dispositivos alcanzado")

    bootstrap = len(actives) == 0
    device = E2EDevice(
        id=body.id,
        owner_user_id=sub,
        pubkey=body.pubkey.lower(),
        name=body.name,
        nonce=body.nonce,
        status="active" if bootstrap else "pending_endorsement",
        activated_at=datetime.now(UTC) if bootstrap else None,
    )
    db.add(device)
    db.add(
        AuditLog(
            actor_user_id=sub,
            action="e2e_device_register",
            resource="e2e_device",
            resource_id=body.id,
            detail={"bootstrap": bootstrap, "name": body.name},
        )
    )
    await db.commit()
    return {"id": device.id, "status": device.status, "bootstrap": bootstrap}


@router.get("/me/e2e-devices/")
async def e2e_device_list(
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> list[dict]:
    """Dispositivos E2E propios (incluye pendientes y revocados)."""
    rows = (
        (
            await db.execute(
                select(E2EDevice)
                .where(E2EDevice.owner_user_id == str(claims["sub"]))
                .order_by(E2EDevice.created_at)
            )
        )
        .scalars()
        .all()
    )
    return [_device_out(d) for d in rows]


@router.post("/me/e2e-devices/{device_id}/endorsement-challenge/")
async def e2e_endorsement_challenge(
    device_id: str,
    body: E2EChallengeIn,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Emite un challenge ECDH para endosar `device_id`.

    El servidor genera un par X25519 efímero y devuelve la pubkey; el
    dispositivo ancla calcula shared=x25519(priv_ancla, server_eph_pub)
    y prueba posesión de su llave privada con HMAC. El efímero muere
    en 10 minutos."""
    sub = str(claims["sub"])
    target = await db.get(E2EDevice, device_id)
    endorser = await db.get(E2EDevice, body.endorser_id)
    if (
        not target
        or not endorser
        or target.owner_user_id != sub
        or endorser.owner_user_id != sub
    ):
        raise HTTPException(404, "dispositivo no encontrado")
    if target.status != "pending_endorsement":
        raise HTTPException(409, "el dispositivo no está pendiente de endoso")
    if endorser.status != "active":
        raise HTTPException(409, "el dispositivo ancla no está activo")

    priv = X25519PrivateKey.generate()
    pub_hex = priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    priv_hex = priv.private_bytes_raw().hex()
    target.endorsement_challenge = {
        "server_eph_priv": priv_hex,
        "endorser_id": endorser.id,
        "expires_at": datetime.now(UTC).timestamp() + E2E_ENDORSE_TTL_S,
    }
    await db.commit()
    return {
        "device_id": target.id,
        "server_pubkey": pub_hex,
        "expires_in": E2E_ENDORSE_TTL_S,
    }


@router.post("/me/e2e-devices/{device_id}/endorse/")
async def e2e_endorse(
    device_id: str,
    body: E2EEndorseIn,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Completa el endoso verificando HMAC(shared, mensaje) en constant-time.

    Solo el poseedor de la llave privada del ancla puede calcular el
    secreto compartido — el servidor no puede fabricar esta prueba,
    que es exactamente la propiedad que preserva el zero-access."""
    sub = str(claims["sub"])
    target = await db.get(E2EDevice, device_id)
    endorser = await db.get(E2EDevice, body.endorser_id)
    if (
        not target
        or not endorser
        or target.owner_user_id != sub
        or endorser.owner_user_id != sub
    ):
        raise HTTPException(404, "dispositivo no encontrado")
    ch = target.endorsement_challenge or {}
    if (
        target.status != "pending_endorsement"
        or endorser.status != "active"
        or ch.get("endorser_id") != endorser.id
        or not ch.get("server_eph_priv")
        or float(ch.get("expires_at", 0)) < datetime.now(UTC).timestamp()
    ):
        raise HTTPException(409, "challenge inválido o expirado")

    priv = X25519PrivateKey.from_private_bytes(bytes.fromhex(ch["server_eph_priv"]))
    pub = X25519PublicKey.from_public_bytes(bytes.fromhex(endorser.pubkey))
    try:
        shared = priv.exchange(pub)
    except ValueError:
        raise HTTPException(400, "llave de ancla inválida") from None
    expected = _hmac.new(shared, _endorsement_message(target), sha256).hexdigest()
    if not _hmac.compare_digest(expected, body.proof.lower()):
        raise HTTPException(403, "prueba de endoso inválida")

    target.status = "active"
    target.endorsed_by = endorser.id
    target.activated_at = datetime.now(UTC)
    target.endorsement_challenge = None
    endorser.last_used_at = datetime.now(UTC)
    db.add(
        AuditLog(
            actor_user_id=sub,
            action="e2e_device_endorse",
            resource="e2e_device",
            resource_id=target.id,
            detail={"endorser_id": endorser.id, "method": "ecdh-pop"},
        )
    )
    await db.commit()
    return {"id": target.id, "status": "active"}


@router.delete("/me/e2e-devices/{device_id}/", status_code=204)
async def e2e_device_revoke(
    device_id: str,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> None:
    """Revoca un dispositivo. Autorizado por sesión porque solo RETIRA
    acceso — el alta es la operación crítica y esa exige endoso.
    Efecto honesto: la evidencia cifrada mientras el equipo estuvo
    activo sigue abriéndose con su llave; la revocación corta el futuro."""
    sub = str(claims["sub"])
    device = await db.get(E2EDevice, device_id)
    if not device or device.owner_user_id != sub:
        raise HTTPException(404, "dispositivo no encontrado")
    if device.status == "revoked":
        return None
    device.status = "revoked"
    device.revoked_at = datetime.now(UTC)
    device.endorsement_challenge = None
    db.add(
        AuditLog(
            actor_user_id=sub,
            action="e2e_device_revoke",
            resource="e2e_device",
            resource_id=device.id,
            detail={"name": device.name},
        )
    )
    await db.commit()
    return None
