"""Verificación de usuarios (T99/R42-R43): teléfono por OTP vía
comms-gateway y documento con revisión humana por plataforma.

Niveles: L1 cuenta registrada (email lo verifica identity-service),
L2 phone_verified_at, L3 documento aprobado. La suspensión de cuenta
vive en user_profiles.status y se aplica fail-closed en endpoints
sensibles vía require_active_user.

Spec: specs/amasuia-platform/VERIFICACION-USUARIOS.md
"""

import hashlib
import logging
import re
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.auth import require_active_user
from app.core.comms_client import CommsClient, get_comms_client
from app.core.reniec_client import ReniecGatewayError, get_reniec_client
from app.core.storage import get_storage
from app.database import get_db
from app.domains.vigilancia.models import AuditLog, UserProfile, UserVerification

log = logging.getLogger(__name__)
router = APIRouter()

OTP_TTL = timedelta(minutes=10)


async def phone_verification_matches(
    db: AsyncSession, profile: UserProfile | None
) -> bool:
    if profile is None or not profile.phone or profile.phone_verified_at is None:
        return False
    proof = await db.scalar(
        select(UserVerification.id)
        .where(
            UserVerification.user_sub == profile.sub,
            UserVerification.kind == "phone",
            UserVerification.status == "approved",
            UserVerification.payload["phone"].astext == profile.phone,
        )
        .limit(1)
    )
    return proof is not None


# Verificación documental vigente por este plazo — luego re-pedir.
DOC_TTL = timedelta(days=365)


class VerifyPhoneIn(BaseModel):
    channel: str = Field("sms", pattern="^(sms|whatsapp)$")


class VerifyPhoneConfirmIn(BaseModel):
    session_id: str = Field(..., max_length=64)
    code: str = Field(..., min_length=4, max_length=8)


class VerificationIn(BaseModel):
    kind: str = Field("document", pattern="^document$")
    doc_kind: str | None = Field(None, max_length=40)
    note: str | None = Field(None, max_length=500)
    # Número de DNI (8 dígitos) cuando doc_kind=dni — queda en payload
    # para que el revisor humano contraste la foto contra el padrón.
    doc_number: str | None = Field(None, pattern="^\\d{8}$")
    # Nombre según RENIEC que el ciudadano vio al autocompletar — se
    # guarda tal cual lo mostró la UI; el revisor decide si calza.
    reniec_nombre: str | None = Field(None, max_length=200)
    # Foto del documento (DNI/licencia) en base64 — se guarda en
    # storage bajo verifications/ y se referencia por document_key;
    # nunca se persiste el binario en la fila ni en claro en payload.
    document_b64: str | None = Field(None, max_length=8_000_000)
    doc_mime: str | None = Field(None, pattern="^image/")


def verification_level(
    profile: UserProfile | None, verifications: list[UserVerification]
) -> int:
    """0 sin perfil · 1 registrado · 2 teléfono OTP · 3 documento
    aprobado vigente. El email verificado lo confirma identity-service;
    aquí L1 es el piso de toda cuenta con perfil."""
    if profile is None:
        return 0
    now = datetime.now(UTC)
    if any(
        v.kind == "document"
        and v.status == "approved"
        and (v.expires_at is None or v.expires_at > now)
        for v in verifications
    ):
        return 3
    if profile.phone_verified_at is not None:
        return 2
    return 1


async def _my_verifications(db: AsyncSession, sub: str) -> list[UserVerification]:
    return list(
        (
            await db.execute(
                select(UserVerification)
                .where(UserVerification.user_sub == sub)
                .order_by(UserVerification.created_at.desc())
                .limit(50)
            )
        )
        .scalars()
        .all()
    )


def _verification_out(v: UserVerification) -> dict:
    return {
        "id": v.id,
        "kind": v.kind,
        "status": v.status,
        "payload": {k: v for k, v in (v.payload or {}).items() if k != "link_hash"},
        "requested_at": v.requested_at.isoformat() if v.requested_at else None,
        "reviewed_at": v.reviewed_at.isoformat() if v.reviewed_at else None,
        "review_note": v.review_note,
        "expires_at": v.expires_at.isoformat() if v.expires_at else None,
    }


@router.post("/me/verify-phone/request/", status_code=201)
async def verify_phone_request(
    body: VerifyPhoneIn,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_active_user),
    comms: CommsClient = Depends(get_comms_client),
) -> dict:
    """Pide un OTP al teléfono del perfil vía comms-gateway. Canal sms:
    el usuario teclea el código en la app; whatsapp: wa.me prellenado."""
    sub = str(claims["sub"])
    profile = await db.scalar(
        select(UserProfile).where(UserProfile.sub == sub).with_for_update()
    )
    if profile is None or not profile.phone:
        raise HTTPException(400, "registra tu teléfono en tu perfil primero")
    if await phone_verification_matches(db, profile):
        return {"status": "already_verified"}

    if body.channel == "whatsapp":
        digits = re.sub(r"[^0-9]", "", profile.phone)
        if not re.fullmatch(r"(?:51)?9[0-9]{8}", digits):
            raise HTTPException(400, "Guarda un celular peruano de nueve dígitos")
        token = secrets.token_hex(24)
        digest = hashlib.sha256(token.encode()).hexdigest()
        previous = await db.scalars(
            select(UserVerification).where(
                UserVerification.user_sub == sub,
                UserVerification.kind == "phone",
                UserVerification.status == "pending",
            )
        )
        for old in previous:
            old.status = "expired"
        v = UserVerification(
            user_sub=sub,
            kind="phone",
            status="pending",
            payload={
                "channel": "whatsapp",
                "phone": profile.phone,
                "link_hash": digest,
            },
            expires_at=datetime.now(UTC) + OTP_TTL,
        )
        db.add(v)
        await db.commit()
        return {
            "status": "link",
            "whatsapp_url": f"https://wa.me/{settings.whatsapp_link_number}?text=VINCULAR%20{token}",
        }

    # Una pendiente reciente del mismo usuario se reutiliza — el gateway
    # ya impone cooldown por teléfono.
    pending = (
        await db.execute(
            select(UserVerification).where(
                UserVerification.user_sub == sub,
                UserVerification.kind == "phone",
                UserVerification.status == "pending",
            )
        )
    ).scalar_one_or_none()
    if (
        pending
        and pending.payload.get("session_id")
        and pending.expires_at
        and pending.expires_at > datetime.now(UTC)
        and (pending.payload or {}).get("phone") == profile.phone
    ):
        return {"status": "pending", "verification": _verification_out(pending)}

    try:
        number = re.sub(r"[^0-9]", "", profile.phone)
        if re.fullmatch(r"(?:51)?9[0-9]{8}", number):
            number = "+51" + number[-9:]
        else:
            number = profile.phone
        otp = await comms.generate_otp(number, body.channel)
    except Exception as e:
        log.warning("otp generate falló: %s", type(e).__name__)
        raise HTTPException(502, "no se pudo enviar el código") from e
    session_id = otp.get("session_id")
    if not session_id:
        raise HTTPException(502, "respuesta OTP inválida del gateway")

    if pending:
        pending.status = "expired"
    v = UserVerification(
        user_sub=sub,
        kind="phone",
        status="pending",
        payload={
            "session_id": session_id,
            "channel": body.channel,
            "phone": profile.phone,
            "whatsapp_url": otp.get("whatsapp_url"),
        },
        expires_at=datetime.now(UTC) + OTP_TTL,
    )
    db.add(v)
    await db.commit()
    return {"status": "pending", "verification": _verification_out(v)}


@router.post("/me/verify-phone/confirm/", status_code=200)
async def verify_phone_confirm(
    body: VerifyPhoneConfirmIn,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_active_user),
    comms: CommsClient = Depends(get_comms_client),
) -> dict:
    """Valida el código contra comms-gateway; al aprobar fija
    phone_verified_at y cierra la verificación."""
    sub = str(claims["sub"])
    profile = await db.scalar(
        select(UserProfile).where(UserProfile.sub == sub).with_for_update()
    )
    v = (
        await db.execute(
            select(UserVerification).where(
                UserVerification.user_sub == sub,
                UserVerification.kind == "phone",
                UserVerification.status == "pending",
                UserVerification.payload["session_id"].astext == body.session_id,
            )
        )
    ).scalar_one_or_none()
    if (
        v is None
        or profile is None
        or not profile.phone
        or (v.payload or {}).get("phone") != profile.phone
        or (v.expires_at and v.expires_at <= datetime.now(UTC))
    ):
        raise HTTPException(404, "verificación no encontrada o expirada")

    try:
        res = await comms.verify_otp(body.session_id, body.code)
    except Exception as e:
        log.warning("otp verify falló: %s", e)
        raise HTTPException(502, "no se pudo validar el código") from e
    if res.get("verified") is False or not (res.get("success") or res.get("verified")):
        raise HTTPException(400, "código inválido")

    approve_phone(db, profile, v)
    await db.commit()
    return {"status": "verified", "level": 2}


def approve_phone(db, profile, v):
    sub = profile.sub
    v.status = "approved"
    v.reviewed_at = datetime.now(UTC)
    profile.phone_verified_at = v.reviewed_at
    db.add(
        AuditLog(
            actor_user_id=sub[:64],
            action="phone_verified",
            resource="user_profile",
            resource_id=sub[:64],
            ip="",
            detail={"verification_id": v.id},
        )
    )


async def link_whatsapp(db, digits, token):
    """Solo el remitente del webhook puede completar el desafío del perfil."""
    from sqlalchemy import func

    digest = hashlib.sha256(token.encode()).hexdigest()
    v = await db.scalar(
        select(UserVerification).where(
            UserVerification.kind == "phone",
            UserVerification.status == "pending",
            UserVerification.payload["link_hash"].astext == digest,
        )
    )
    if not v:
        return False
    profile = await db.scalar(
        select(UserProfile).where(UserProfile.sub == v.user_sub).with_for_update()
    )
    await db.refresh(v, with_for_update=True)
    if (
        not profile
        or profile.status != "active"
        or v.status != "pending"
        or not v.expires_at
        or v.expires_at <= datetime.now(UTC)
        or not secrets.compare_digest(v.payload.get("link_hash", ""), digest)
        or not profile.phone
        or profile.phone != v.payload.get("phone")
        or re.sub(r"[^0-9]", "", profile.phone) not in (digits, digits[2:])
    ):
        return False
    conflict = await db.scalar(
        select(UserProfile.sub)
        .where(
            UserProfile.sub != profile.sub,
            UserProfile.phone_verified_at.is_not(None),
            func.regexp_replace(UserProfile.phone, "[^0-9]", "", "g").in_(
                (digits, digits[2:])
            ),
        )
        .limit(1)
    )
    if conflict:
        return False
    v.payload = {"channel": "whatsapp", "phone": profile.phone, "method": "inbound"}
    approve_phone(db, profile, v)
    await db.flush()
    return True


@router.post("/me/verifications/", status_code=201)
async def request_document_verification(
    body: VerificationIn,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_active_user),
) -> dict:
    """Solicitud documental (DNI/licencia según rol) — queda pending
    hasta revisión humana de plataforma. El adjunto binario se sube por
    el flujo de evidencia y se referencia por document_key."""
    sub = str(claims["sub"])
    dup = (
        await db.execute(
            select(UserVerification).where(
                UserVerification.user_sub == sub,
                UserVerification.kind == "document",
                UserVerification.status == "pending",
            )
        )
    ).scalar_one_or_none()
    if dup:
        return {"status": "pending", "verification": _verification_out(dup)}

    document_key = None
    if body.document_b64:
        import base64

        try:
            blob = base64.b64decode(body.document_b64, validate=True)
        except Exception as e:
            raise HTTPException(400, "document_b64 inválido") from e
        if len(blob) > 5 * 1024 * 1024 or len(blob) < 100:
            raise HTTPException(400, "documento muy grande o muy pequeño")
        ext = "png" if blob[:8] == b"\x89PNG\r\n\x1a\n" else "jpg"
        document_key = (
            f"verifications/{sub}_{body.doc_kind or 'doc'}"
            f"_{int(datetime.now(UTC).timestamp())}.{ext}"
        )
        try:
            await get_storage().put_at(document_key, blob)
        except Exception as e:
            log.warning("verification doc store: %s", e)
            raise HTTPException(502, "no se pudo guardar el documento") from e

    v = UserVerification(
        user_sub=sub,
        kind=body.kind,
        status="pending",
        payload={
            "doc_kind": body.doc_kind,
            "note": body.note,
            "doc_number": body.doc_number,
            "reniec_nombre": body.reniec_nombre,
        },
        document_key=document_key,
        expires_at=datetime.now(UTC) + DOC_TTL,
    )
    db.add(v)
    await db.commit()
    return {"status": "pending", "verification": _verification_out(v)}


@router.get("/me/dni-lookup/{dni}")
async def dni_lookup(
    dni: str,
    claims: dict = Depends(require_active_user),
    reniec=Depends(get_reniec_client),
) -> dict:
    """Autocomplete de la verificación documental: nombres y apellidos
    del padrón RENIEC vía reniec-gateway (M2M, cache-aside). Sin clave
    configurada es 503 fail-closed — nunca se improvisa consulta sin
    credencial, y el navegador jamás ve la API key. No persiste nada:
    el DNI solo se guarda cuando el ciudadano envía la verificación."""
    if not dni.isdigit() or len(dni) != 8:
        raise HTTPException(422, "el DNI debe tener 8 dígitos")
    if not reniec.configured:
        raise HTTPException(503, "consulta RENIEC no disponible")
    try:
        data = await reniec.lookup_dni(dni, user_id=str(claims.get("sub") or ""))
    except ReniecGatewayError as e:
        log.warning("reniec lookup %s… falló: %s", dni[:2], e)
        raise HTTPException(502, "no se pudo consultar el padrón") from e
    if not data or not data.get("nombres"):
        raise HTTPException(404, "DNI no encontrado en el padrón")
    return data


@router.get("/me/verifications/")
async def my_verifications(
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_active_user),
) -> dict:
    """Estado de verificación del usuario: nivel calculado + historial."""
    sub = str(claims["sub"])
    profile = await db.scalar(select(UserProfile).where(UserProfile.sub == sub))
    vers = await _my_verifications(db, sub)
    phone_verified = await phone_verification_matches(db, profile)
    level = verification_level(profile, vers)
    return {
        "level": 1 if level == 2 and not phone_verified else level,
        "phone_verified": phone_verified,
        "account_status": profile.status if profile else "active",
        "verifications": [_verification_out(v) for v in vers],
    }
