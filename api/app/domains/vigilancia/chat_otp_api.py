"""Verificación de contacto limitada al folio preliminar del chat web."""

import hashlib
import hmac
import json
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import get_redis
from app.core.comms_client import CommsClient, CommsGatewayError, get_comms_client
from app.core.ratelimit import allowed
from app.database import get_db
from app.domains.vigilancia.chat_api import _actor
from app.domains.vigilancia.chat_report_profile import pending_key, unique_contact_proof
from app.domains.vigilancia.models import ChatMessage, ChatSession

router = APIRouter(prefix="/chat/sessions/{sid}/reports/{folio}/phone")
TTL = 300


class SendCode(BaseModel):
    phone: str = Field(pattern=r"^(?:\+?51)?9[0-9]{8}$")
    channel: Literal["whatsapp", "sms"] = "whatsapp"


class CheckCode(BaseModel):
    code: str = Field(pattern=r"^[0-9]{6}$")


async def _target(db, request, sid, folio):
    owner, _ = _actor(request)
    session = await db.scalar(
        select(ChatSession)
        .where(ChatSession.id == sid, ChatSession.owner_key == owner)
        .with_for_update()
    )
    if not session:
        raise HTTPException(404, "Folio no encontrado")
    row = await db.scalar(
        select(ChatMessage)
        .where(
            ChatMessage.session_id == sid,
            ChatMessage.role == "user",
            ChatMessage.meta["pre_report"]["folio"].astext == folio,
        )
        .with_for_update()
    )
    if not row:
        raise HTTPException(404, "Folio no encontrado")
    if row.meta["pre_report"].get("phone_verified_at"):
        raise HTTPException(409, "El folio ya tiene teléfono verificado")
    token = hashlib.sha256(f"{sid}:{folio}:{owner}".encode()).hexdigest()
    return row, f"chat:otp:{token}"


async def _limit(key, count, seconds):
    if not await allowed(key, limit=count, window_s=seconds, strict=True):
        raise HTTPException(429, "Espera antes de volver a intentarlo")


@router.post("/request/", status_code=201)
async def send_code(
    sid: str,
    folio: str,
    body: SendCode,
    request: Request,
    db: AsyncSession = Depends(get_db),
    comms: CommsClient = Depends(get_comms_client),
):
    """El código saliente y la sesión de gateway nunca llegan al historial."""
    _, key = await _target(db, request, sid, folio)
    number = "51" + body.phone[-9:]
    peer = request.client.host if request.client else "unknown"
    for scope, count, seconds in (
        (key, 1, 60),
        (number, 3, 900),
        (peer, 20, 900),
        ("global", 100, 300),
    ):
        digest = hashlib.sha256(scope.encode()).hexdigest()
        await _limit(f"chat:send:{digest}", count, seconds)
    try:
        otp = await comms.generate_otp("+" + number, body.channel, outbound=True)
    except Exception as exc:
        raise HTTPException(502, "No se pudo enviar el código") from exc
    if (
        not isinstance(otp, dict)
        or otp.get("success") is not True
        or otp.get("sandbox") is not False
        or otp.get("mode") != "outbound"
        or otp.get("channel") != body.channel
        or otp.get("otp_code")
        or not isinstance(otp.get("session_id"), str)
        or not otp["session_id"]
    ):
        raise HTTPException(502, "El canal no confirmó un envío válido")
    challenge = {"phone": number, "session": otp["session_id"], "channel": body.channel}
    try:
        await get_redis().set(key, json.dumps(challenge), ex=TTL)
    except RedisError as exc:
        raise HTTPException(503, "Verificación no disponible") from exc
    return {"status": "pending", "expires_in": TTL, "last4": number[-4:]}


@router.post("/confirm/")
async def check_code(
    sid: str,
    folio: str,
    body: CheckCode,
    request: Request,
    db: AsyncSession = Depends(get_db),
    comms: CommsClient = Depends(get_comms_client),
):
    """La prueba es exclusiva del folio y no autoriza búsquedas ni cambia el perfil."""
    row, key = await _target(db, request, sid, folio)
    try:
        raw = await get_redis().get(key)
    except RedisError as exc:
        raise HTTPException(503, "Verificación no disponible") from exc
    if not raw:
        raise HTTPException(410, "Pide un código nuevo")
    challenge = json.loads(raw)
    await _limit(key + ":attempt", 5, TTL)
    try:
        result = await comms.verify_otp(challenge["session"], body.code)
    except CommsGatewayError as exc:
        raise HTTPException(400, "Código inválido o vencido") from exc
    except Exception as exc:
        raise HTTPException(502, "No se pudo validar el código") from exc
    if (
        not isinstance(result, dict)
        or result.get("verified") is not True
        or result.get("channel") != challenge["channel"]
        or not hmac.compare_digest(
            str(result.get("phone_number") or "").removeprefix("+").encode(),
            challenge["phone"].encode(),
        )
    ):
        raise HTTPException(400, "No se pudo confirmar el teléfono")
    report = {
        **row.meta["pre_report"],
        "phone_verified_at": datetime.now(UTC).isoformat(),
        "phone_last4": challenge["phone"][-4:],
        "phone_channel": challenge["channel"],
    }
    proof = await unique_contact_proof(db, challenge["phone"])
    _, sub = _actor(request)
    if proof and (sub is None or proof.user_sub == sub):
        row.report_verification_id = proof.id
    elif not proof:
        try:
            await get_redis().set(
                pending_key(sid, report, challenge["phone"]), "1", ex=1800
            )
        except RedisError as exc:
            raise HTTPException(503, "Vinculación no disponible") from exc
    row.meta = {**row.meta, "pre_report": report}
    await db.commit()
    try:
        await get_redis().delete(key)
    except RedisError:
        pass
    return report
