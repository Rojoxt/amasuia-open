"""Relación privada entre folios de chat y perfiles verificados."""

import hashlib
import re

from fastapi import HTTPException
from redis.exceptions import RedisError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.cache import get_redis
from app.domains.vigilancia.models import (
    ChatMessage,
    ChatSession,
    EvidenceRequest,
    UserProfile,
    UserVerification,
)


async def unique_contact_proof(db: AsyncSession, phone: str) -> UserVerification | None:
    """Exige un solo perfil con prueba aprobada para el número peruano completo."""
    digits = re.sub(r"[^0-9]", "", phone)
    if not re.fullmatch(r"(?:51)?9[0-9]{8}", digits):
        return None
    mobile = digits[-9:]
    proof = UserVerification
    profiles = (
        await db.execute(
            select(UserProfile.sub, UserProfile.status, func.max(proof.id))
            .join(proof, proof.user_sub == UserProfile.sub)
            .where(
                func.regexp_replace(UserProfile.phone, "[^0-9]", "", "g").in_(
                    (mobile, "51" + mobile)
                ),
                UserProfile.phone_verified_at.is_not(None),
                proof.kind == "phone",
                proof.status == "approved",
                proof.payload["phone"].astext == UserProfile.phone,
            )
            .group_by(UserProfile.sub, UserProfile.status)
            .limit(2)
        )
    ).all()
    if len(profiles) != 1 or profiles[0].status != "active":
        return None
    return await db.get(UserVerification, profiles[0][2])


def pending_key(sid: str, report: dict, phone: str) -> str:
    mobile = re.sub(r"[^0-9]", "", phone)[-9:]
    value = f"{sid}:{report['folio']}:{report['phone_verified_at']}:{mobile}"
    return "chat:pending:" + hashlib.sha256(value.encode()).hexdigest()


async def claim_chats(db, device: str, sub: str, *, reports_only: bool) -> int:
    """No transferir chats verificados a otra cuenta al iniciar sesión."""
    profile = await db.scalar(
        select(UserProfile).where(UserProfile.sub == sub).with_for_update()
    )
    proof = await unique_contact_proof(db, profile.phone or "") if profile else None
    if not proof or proof.user_sub != sub:
        if reports_only:
            raise HTTPException(409, "Verifica tu teléfono en el perfil")
        proof = None
    user = f"user:{sub}"
    device_key = f"dev:{device}"
    owners = [device_key, user] if reports_only else [device_key]
    # El OTP también bloquea la sesión. Leer el folio en una sentencia
    # posterior evita usar una prueba anterior a la espera del bloqueo.
    sessions = (
        await db.scalars(
            select(ChatSession)
            .where(ChatSession.owner_key.in_(owners))
            .order_by(ChatSession.id)
            .with_for_update()
        )
    ).all()
    messages = await db.scalars(
        select(ChatMessage).where(
            ChatMessage.session_id.in_([s.id for s in sessions]),
            ChatMessage.role == "user",
            ChatMessage.meta["pre_report"]["phone_verified_at"].astext.is_not(None),
        )
    )
    by_session = {m.session_id: m for m in messages}
    claimed = 0
    for session in sessions:
        message = by_session.get(session.id)
        if reports_only and not message:
            continue
        if (
            session.owner_key == user
            and message
            and message.report_verification_id is not None
        ):
            continue
        if message is not None:
            if not proof:
                continue
            if message.report_verification_id is None:
                # Perfil creado después del OTP. Exigir una prueba temporal
                # del número completo y una acción explícita del usuario.
                if not reports_only:
                    continue
                key = pending_key(session.id, message.meta["pre_report"], profile.phone)
                try:
                    if not await get_redis().exists(key):
                        continue
                except RedisError as exc:
                    raise HTTPException(503, "Vinculación no disponible") from exc
                message.report_verification_id = proof.id
            elif message.report_verification_id != proof.id:
                continue
        session.owner_key = user
        claimed += 1
    await db.commit()
    return claimed


async def profile_folios(
    db: AsyncSession, sub: str, limit: int, before: int | None
) -> dict:
    """El OTP del folio y la sesión reclamada deben pertenecer al mismo perfil."""
    phone = await db.scalar(select(UserProfile.phone).where(UserProfile.sub == sub))
    proof = await unique_contact_proof(db, phone or "")
    if not proof or proof.user_sub != sub:
        return {"items": [], "next_before": None}
    report = ChatMessage.meta["pre_report"]
    pin = aliased(ChatMessage)
    latest_pin = (
        select(pin.id)
        .where(
            pin.session_id == ChatMessage.session_id,
            pin.id >= ChatMessage.id,
            pin.role == "user",
            pin.meta["location"]["lat"].astext.is_not(None),
            pin.meta["location"]["lon"].astext.is_not(None),
        )
        .order_by(pin.id.desc())
        .limit(1)
        .correlate(ChatMessage)
        .scalar_subquery()
    )
    query = (
        select(
            ChatMessage.id,
            ChatMessage.created_at,
            report.label("report"),
            latest_pin.label("pin_id"),
            EvidenceRequest.status.label("search_status"),
        )
        .outerjoin(
            EvidenceRequest,
            (
                (EvidenceRequest.id == report["evidence_request_id"].as_integer())
                & (EvidenceRequest.reporter_sub == sub)
            ),
        )
        .join(ChatSession, ChatSession.id == ChatMessage.session_id)
        .where(
            ChatSession.owner_key == f"user:{sub}",
            ChatMessage.role == "user",
            ChatMessage.report_verification_id == proof.id,
            report["phone_verified_at"].astext.is_not(None),
        )
        .order_by(ChatMessage.id.desc())
        .limit(limit + 1)
    )
    if before is not None:
        query = query.where(ChatMessage.id < before)
    rows = (await db.execute(query)).all()
    return {
        "items": [
            {
                "folio": row.report["folio"],
                "evidence_request_id": row.report.get("evidence_request_id"),
                "status": row.report["status"],
                "location_message_id": row.report.get("location_message_id")
                or row.pin_id,
                "class_hint": row.report.get("class_hint"),
                "search_status": row.search_status,
                "created_at": row.created_at,
                "phone_verified_at": row.report["phone_verified_at"],
                "phone_channel": row.report["phone_channel"],
            }
            for row in rows[:limit]
        ],
        "next_before": rows[limit - 1].id if len(rows) > limit else None,
    }
