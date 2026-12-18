"""Búsqueda histórica solicitada desde un folio de chat verificado."""

import re
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import require_active_user
from app.core.ratelimit import allowed
from app.database import get_db
from app.domains.vigilancia.chat_report_profile import unique_contact_proof
from app.domains.vigilancia.models import (
    ChatMessage,
    ChatSession,
    EvidenceRequest,
    UserProfile,
)
from app.domains.vigilancia.report_standing import active_report_suspension
from app.domains.vigilancia.requests_api import (
    RETRO_RL_LIMIT,
    RETRO_RL_WINDOW,
    _validate_retro_params,
    issue_evidence_request,
    resolve_reporter_pubkey,
)

router = APIRouter()


class FolioSearch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location_message_id: int = Field(gt=0, le=9223372036854775807)
    ts_from: AwareDatetime
    ts_to: AwareDatetime
    class_hint: Literal["car", "person", "dog", "cat"] | None = None


class LiveFolioSearch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location_message_id: int = Field(gt=0, le=9223372036854775807)
    class_hint: Literal["cat", "dog", "motorcycle"]
    color_hint: Literal["white"] | None = None


async def _verified_report(
    db: AsyncSession, sub: str, folio: str
) -> tuple[ChatMessage, UserProfile]:
    """Bloquea el perfil y el folio durante la comprobación y emisión."""
    missing = HTTPException(404, "Folio verificado no encontrado")
    profile = await db.scalar(
        select(UserProfile).where(UserProfile.sub == sub).with_for_update()
    )
    if not profile:
        raise missing
    proof = await unique_contact_proof(db, profile.phone or "")
    if not proof or proof.user_sub != sub:
        raise missing
    report = ChatMessage.meta["pre_report"]
    message = await db.scalar(
        select(ChatMessage)
        .join(ChatSession, ChatSession.id == ChatMessage.session_id)
        .where(
            ChatSession.owner_key == f"user:{sub}",
            ChatMessage.role == "user",
            ChatMessage.report_verification_id == proof.id,
            report["folio"].astext == folio,
            report["phone_verified_at"].astext.is_not(None),
        )
        .with_for_update(of=ChatMessage)
    )
    if not message:
        raise missing
    return message, profile


PDF = {200: {"content": {"application/pdf": {}}}}


@router.get("/me/chat-reports/{folio}/pdf/", response_class=Response, responses=PDF)
async def folio_receipt(
    folio: str,
    document: Literal["receipt", "draft"] = "receipt",
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_active_user),
) -> Response:
    from app.domains.vigilancia.receipt import CATEGORIES, SEARCH, local_time, receipt

    if not re.fullmatch(r"(WA|WEB)-[A-F0-9]{16}", folio):
        raise HTTPException(404, "Folio verificado no encontrado")
    sub = str(claims["sub"])
    message, _ = await _verified_report(db, sub, folio)
    if document == "draft":
        from app.domains.vigilancia.draft_pdf import build_draft

        return await build_draft(db, message)
    report = message.meta["pre_report"]
    rows = [
        ("Canal", "WhatsApp" if folio.startswith("WA-") else "Chat web"),
        ("Registro", local_time(message.created_at)),
        ("Tipo", "Reporte preliminar"),
    ]
    if request_id := report.get("evidence_request_id"):
        search = await db.get(EvidenceRequest, request_id)
        if not search or search.reporter_sub != sub:
            raise HTTPException(404, "Solicitud no encontrada")
        rows.extend(
            [
                ("Solicitud de búsqueda", f"#{search.id}"),
                ("Categoría", CATEGORIES.get(search.class_hint, "Sin filtro")),
                ("Desde", local_time(search.ts_from)),
                ("Hasta", local_time(search.ts_to)),
                (
                    "Estado de búsqueda",
                    SEARCH.get(search.status, "Consultar en Red vecinal"),
                ),
            ]
        )
    else:
        rows.append(("Búsqueda", "Sin solicitud vinculada"))
    return receipt(folio, rows)


@router.post("/me/chat-reports/claim/")
async def claim_verified_folios(
    device: str = Header(alias="X-Device-Id", min_length=8, max_length=64),
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_active_user),
) -> dict:
    """Importa únicamente chats con OTP del teléfono verificado de esta cuenta."""
    from app.domains.vigilancia.chat_report_profile import claim_chats

    claimed = await claim_chats(db, device, str(claims["sub"]), reports_only=True)
    return {"claimed": claimed}


@router.post("/me/chat-reports/{folio}/evidence/")
async def request_folio_evidence(
    folio: str,
    body: FolioSearch,
    request: Request,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_active_user),
) -> dict:
    """Usa la ubicación compartida en el chat. Una sola solicitud por folio."""
    result = await submit_search(
        db,
        str(claims["sub"]),
        folio,
        body,
        request.client.host if request.client else "unknown",
    )
    await db.commit()
    return result


async def submit_search(
    db: AsyncSession,
    sub: str,
    folio: str,
    body: FolioSearch | LiveFolioSearch,
    ip: str,
    owned_site_id: int | None = None,
) -> dict:
    """Aplica las mismas garantías al perfil web y al remitente verificado."""
    message, profile = await _verified_report(db, sub, folio)
    report = message.meta["pre_report"]
    live = isinstance(body, LiveFolioSearch)
    existing = report.get("evidence_request_id")
    if existing is not None:
        prior = await db.get(EvidenceRequest, existing)
        if (
            prior is None
            or report.get("owned_site_id") != owned_site_id
            or prior.reporter_sub != sub
            or prior.search_mode != ("live" if live else "retro")
            or (
                live
                and prior.note != ("En vivo · blanco" if body.color_hint else "En vivo")
            )
            or (
                not live
                and (prior.ts_from != body.ts_from or prior.ts_to != body.ts_to)
            )
            or prior.class_hint != body.class_hint
            or report.get("location_message_id") != body.location_message_id
        ):
            raise HTTPException(409, "Este folio ya tiene otra solicitud")
        return {"request_id": prior.id, "status": prior.status}

    if active_report_suspension(profile):
        raise HTTPException(403, "Envío de reportes suspendido")
    reporter_key = await resolve_reporter_pubkey(db, sub)
    if (
        not re.fullmatch(r"[a-fA-F0-9]{64}", reporter_key or "")
        or reporter_key == "0" * 64
    ):
        raise HTTPException(409, "Publica la clave de cifrado de tu perfil")
    location = await db.scalar(
        select(ChatMessage.meta["location"]).where(
            ChatMessage.id == body.location_message_id,
            ChatMessage.session_id == message.session_id,
            ChatMessage.id >= message.id,
            ChatMessage.role == "user",
        )
    )
    if not location:
        raise HTTPException(404, "Ubicación del reporte no encontrada")

    search = {"radius_m": 300, **body.model_dump(exclude={"location_message_id"})}
    if not live:
        _validate_retro_params(now=datetime.now(UTC), **search)
    if not await allowed(
        f"amasuia:rl:retro:{sub}",
        limit=RETRO_RL_LIMIT,
        window_s=RETRO_RL_WINDOW,
        strict=True,
    ):
        raise HTTPException(429, "Límite diario de búsquedas históricas alcanzado")
    evidence, _, _ = await issue_evidence_request(
        db,
        reporter_sub=sub,
        reporter_phone=None,
        latitude=location["lat"],
        longitude=location["lon"],
        note=None,
        incident_id=None,
        ip=ip,
        owned_site_id=owned_site_id,
        live=live,
        **search,
    )
    message.meta = {
        **message.meta,
        "pre_report": {
            **report,
            "owned_site_id": owned_site_id,
            "evidence_request_id": evidence.id,
            "location_message_id": body.location_message_id,
        },
    }
    result = {"request_id": evidence.id, "status": evidence.status}
    await db.flush()
    return result
