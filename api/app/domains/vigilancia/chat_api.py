"""Asistente unificado web (spec ASISTENTE-UNIFICADO).

BFF del chat: sesiones por actor (JWT `user:<sub>` o anónimo
`dev:<device_id>`), turnos contra agent-runtime con router-agente
(`amasuia.router` → tecnico/install/policia/comercial/direct) y
persistencia del historial en Postgres.

Auth dual fail-closed:
- JWT válido → capacidades de cuenta (tools amasuia_* del runtime).
- `X-Device-Id` (uuid del widget, persistido en LocalStorage) → chat
  básico anónimo. Sin credencial → 401.
"""

import asyncio
import base64
import hashlib
import json
import logging
import re
import uuid
from datetime import UTC, datetime

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.auth import user_claims
from app.core.comms_client import get_media_client
from app.core.ratelimit import allowed
from app.core.storage import get_storage
from app.core.tenant_headers import tenant_headers
from app.database import get_db
from app.domains.geo import service as geo_service
from app.domains.vigilancia.models import ChatMessage, ChatSession

log = logging.getLogger(__name__)
router = APIRouter()

ROUTER_AGENT = "amasuia.router"
DEFAULT_AGENT = "amasuia.policia"
VALID_AGENTS = {
    "amasuia.tecnico",
    "amasuia.install",
    "amasuia.policia",
    "amasuia.comercial",
}
MSG_MAX = 4000
TURN_RATE = (30, 300)  # 30 turnos / 5 min por actor
MEDIA_TIMEOUT = 12.0  # presupuesto total de STT/visión por turno

# Adjuntos del chat (F3): imágenes, audio, PDF y docs ofimáticos.
# Se guardan en el storage de evidencia bajo prefijo `chat/` (NO son
# evidencia sellada — la custodia Ed25519 no aplica; son archivos de
# conversación cifrados en tránsito y con acceso por owner_key).
ATTACH_MAX_BYTES = 8 * 1024 * 1024
ATTACH_MAX_PER_MSG = 5
ATTACH_PREFIX = "chat"
ATTACH_MIMES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "audio/ogg",
    "audio/mpeg",
    "audio/mp4",
    "audio/webm",
    "audio/wav",
    "audio/x-wav",
    "application/pdf",
    "text/plain",
    "text/csv",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def _attach_seg(owner_key: str) -> str:
    """Segmento de owner dentro de la key — hash no reversible del
    owner_key para no filtrar `user:<sub>` en paths de storage."""
    return hashlib.sha256(owner_key.encode()).hexdigest()[:16]


class SessionIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class AttachmentRef(BaseModel):
    """Referencia a un adjunto ya subido vía POST /chat/attachments/."""

    key: str = Field(..., min_length=10, max_length=300)
    name: str = Field(default="adjunto", max_length=200)
    content_type: str = Field(default="application/octet-stream", max_length=120)


class LocationIn(BaseModel):
    lat: float = Field(..., ge=-90, le=90)
    lon: float = Field(..., ge=-180, le=180)
    label: str | None = Field(default=None, max_length=200)


class TurnIn(BaseModel):
    message: str = Field(..., min_length=1, max_length=MSG_MAX)
    report: bool = False
    reply_to_id: int | None = None
    attachments: list[AttachmentRef] = Field(
        default_factory=list, max_length=ATTACH_MAX_PER_MSG
    )
    location: LocationIn | None = None


_INCIDENT_START = re.compile(
    r"^(?:(?:hola|ayuda|urgente|auxilio)[\s!,:.]+)?"
    r"(?:(?:me|nos) (?:han |habían |acaban de |están )?"
    r"(?:robado|robando|robaron|robar|asaltado|asaltaron|asaltar|atracado|atracaron|"
    r"quitaron|arrebataron)|(?:han atracado|atracaron) (?:un |una )?(?:auto|vehículo)"
    r"|(?:quiero reportar|reporto|presencié|vi|hubo|hay) (?:un |una )?"
    r"(?:robo|asalto|atraco|secuestro|agresión))\b",
    re.IGNORECASE,
)


def asks_for_report(message: str) -> bool:
    return bool(
        re.search(
            r"\b(?:pdf|mi folio|mi reporte|el que acabas(?:te)? de crear|"
            r"el (?:reporte|borrador) anterior)\b",
            message,
            re.IGNORECASE,
        )
    )


def _report_for_session(sid):
    """Consulta del primer folio del chat, incluido el historial tras el login."""
    return (
        select(ChatMessage.meta["pre_report"])
        .where(
            ChatMessage.session_id == sid,
            ChatMessage.role == "user",
            ChatMessage.meta["pre_report"].is_not(None),
        )
        .order_by(ChatMessage.id)
        .limit(1)
        .scalar_subquery()
    )


class SyncIn(BaseModel):
    """Reclama sesiones anónimas del widget al hacer login."""

    device_id: str = Field(..., min_length=8, max_length=64)


def _actor(request: Request) -> tuple[str, str | None]:
    """(owner_key, sub|None). JWT gana; si no, X-Device-Id."""
    claims = user_claims(request)
    if claims and claims.get("sub"):
        return f"user:{claims['sub']}", str(claims["sub"])
    dev = (request.headers.get("X-Device-Id") or "").strip()
    if dev and re.fullmatch(r"[A-Za-z0-9_-]{8,64}", dev):
        return f"dev:{dev}", None
    raise HTTPException(401, "autenticación requerida (JWT o X-Device-Id)")


async def _owned_session(
    db: AsyncSession, session_id: str, owner_key: str
) -> ChatSession:
    sess = await db.get(ChatSession, session_id)
    if sess is None or sess.owner_key != owner_key:
        # 404 anti-oráculo: no revelar si la sesión existe ajena.
        raise HTTPException(404, "sesión no encontrada")
    return sess


class RuntimeReply(str):
    """Texto del runtime con traza sanitizada de ejecución."""

    def __new__(cls, value: str, runtime_meta: dict | None = None):
        obj = str.__new__(cls, value)
        obj.runtime_meta = runtime_meta
        return obj


_SAFE_RESULT_KEYS = {
    "ticket_id",
    "id",
    "status",
    "created",
    "incident_id",
    "request_id",
    "evidence_event_id",
    "agent_id",
    "camera_id",
    "search_mode",
    "fulfilled_count",
    "has_reporter_pubkey",
}


def _short(value, limit: int = 160):
    if not isinstance(value, str):
        return None
    return value[:limit]


def _tool_result_summary(raw) -> dict | None:
    """Resume salida JSON de tool sin copiar argumentos ni contenido sensible."""
    if not isinstance(raw, str) or not raw:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    out = {}
    for key in sorted(_SAFE_RESULT_KEYS):
        value = data.get(key)
        if value is None or not isinstance(value, str | int | bool):
            continue
        if isinstance(value, str):
            value = value[:160]
        out[key] = value
    return out or None


def _action_reply(reply: str, meta: dict | None, anonymous: bool) -> str:
    """Explica bloqueos del asistente sin atribuirlos al equipo del vecino."""
    if not meta:
        return reply
    evidence = "amasuia_create_evidence_request"
    support = "amasuia_escalate_to_human"
    labels = {evidence: "Solicitud de evidencia", support: "Derivación a soporte"}
    states = {
        "timeout": "venció la aprobación del asistente",
        "denied": "se rechazó la acción del asistente",
        "pending": "falta la aprobación del asistente",
    }
    messages = []
    for row in meta.get("approvals", []):
        label = labels.get(row.get("tool_name"))
        state = states.get(row.get("decision"))
        if label and state:
            messages.append(f"{label}: {state} para este intento.")
    blocked = bool(messages)
    receipts = []
    for call in meta.get("tool_calls", []):
        result = call.get("result") or {}
        if call.get("name") == support:
            ticket = result.get("ticket_id")
            if type(ticket) is int and ticket > 0 and result.get("status") == "new":
                messages.append(f"Ticket de soporte #{ticket} registrado.")
            elif not any(m.startswith(labels[support]) for m in messages):
                messages.append("No pude confirmar la creación del ticket de soporte.")
        elif call.get("name") == evidence:
            request_id = result.get("id")
            if type(request_id) is int and request_id > 0:
                receipts.append(f"Solicitud de evidencia #{request_id} registrada.")
            elif not any(m.startswith(labels[evidence]) for m in messages):
                messages.append("No pude confirmar la solicitud de evidencia.")
    if not messages:
        return reply
    messages.extend(receipts)
    if blocked:
        messages.append("Esta aprobación es distinta del permiso del dueño.")
    if anonymous:
        messages.append("Este chat anónimo no tiene un teléfono verificado.")
    messages.append("Si hay peligro inmediato, llama a emergencias sin esperar.")
    return "\n\n".join(messages)


async def _runtime_chat(
    message: str,
    agent_id: str,
    runtime_session_id: str,
    owner_key: str,
    timeout_s: float = 40.0,
    attachments: list[dict] | None = None,
) -> str | None:
    """Un turno contra agent-runtime `/orchestrator/chat` (SSE).
    Devuelve el texto final o None si el runtime no responde.

    El timeout va acotado por llamada: el turno completo puede hacer 2
    llamadas (router + especialista) y CloudFront corta el origin
    a los ~60 s — sin límite estricto el cliente veía `net::ERR`
    en vez de un 503 con headers CORS.

    `attachments` usa el modo `text` de ChatRequest (contenido ya
    extraído aquí) — así el runtime no reprocesa y la meta con
    transcript/vision queda persistida una sola vez, en el BFF."""
    if not settings.agent_runtime_url:
        return None
    url = f"{settings.agent_runtime_url.rstrip('/')}/api/v1/orchestrator/chat"
    payload = {
        "message": message,
        "agent_id": agent_id,
        "session_id": runtime_session_id,
    }
    if attachments:
        payload["attachments"] = attachments
    try:
        async with httpx.AsyncClient(timeout=timeout_s) as c:
            for attempt in range(2):
                async with c.stream(
                    "POST",
                    url,
                    json=payload,
                    headers=tenant_headers(
                        api_key=settings.agent_runtime_api_key,
                        user_id=owner_key,
                        request_id=f"web-{runtime_session_id}",
                    ),
                ) as resp:
                    if (
                        resp.status_code == 422
                        and attachments
                        and attempt == 0
                    ):
                        # Runtime previo a ChatRequest.attachments →
                        # degradar a líneas embebidas en el mensaje
                        # (modo legado; el agente igual ve el contenido).
                        log.warning("agent-runtime 422 con attachments — retry legado")
                        payload.pop("attachments")
                        lines = [
                            f"[Adjunto {a['name']}: {a['text']}]" if a.get("text")
                            else f"[Adjunto: {a['name']} ({a['content_type']})]"
                            for a in attachments
                        ]
                        payload["message"] = message + "\n" + "\n".join(lines)
                        continue
                    if resp.status_code != 200:
                        log.warning("agent-runtime chat → %s", resp.status_code)
                        return None
                    final_text, deltas, event = None, [], ""
                    run_id, run_status = None, None
                    tool_events = []
                    approvals = {}
                    completion = {}
                    async for line in resp.aiter_lines():
                        if line.startswith("event: "):
                            event = line[7:].strip()
                        elif line.startswith("data: "):
                            try:
                                data = json.loads(line[6:])
                            except json.JSONDecodeError:
                                continue
                            if event == "agent_started":
                                run_id = data.get("run_id") or run_id
                            elif event == "text_delta":
                                deltas.append(data.get("delta", ""))
                            elif event == "tool_call_result":
                                tool_events.append(
                                    {
                                        "name": data.get("tool_name"),
                                        "status": data.get("status"),
                                    }
                                )
                            elif event == "approval_required":
                                approval_id = data.get("approval_id")
                                if approval_id:
                                    approvals[str(approval_id)] = {
                                        "approval_id": approval_id,
                                        "tool_name": data.get("tool_name"),
                                        "decision": "pending",
                                        "reason": _short(data.get("reason"), 200),
                                        "timeout_seconds": data.get("timeout_seconds"),
                                    }
                            elif event == "approval_resolved":
                                approval_id = data.get("approval_id")
                                if approval_id:
                                    row = approvals.setdefault(
                                        str(approval_id), {"approval_id": approval_id}
                                    )
                                    if data.get("tool_name"):
                                        row["tool_name"] = data.get("tool_name")
                                    row["decision"] = data.get("decision")
                            elif event == "agent_completed":
                                final_text = data.get("final_text")
                                completion = data
                                run_id = data.get("run_id") or run_id
                                run_status = data.get("status") or run_status
                    text = final_text or ("".join(deltas) or None)
                    if text is None:
                        return None

                    details = completion.get("tool_calls_detail") or []
                    tool_calls = []
                    if isinstance(details, list):
                        for index, item in enumerate(details):
                            if not isinstance(item, dict):
                                continue
                            event_row = (
                                tool_events[index]
                                if index < len(tool_events)
                                else {}
                            )
                            name = item.get("name") or event_row.get("name")
                            if not name:
                                continue
                            row = {"name": name}
                            if event_row.get("status"):
                                row["status"] = event_row["status"]
                            result = _tool_result_summary(item.get("result"))
                            if result:
                                row["result"] = result
                            tool_calls.append(row)
                    if not tool_calls:
                        tool_calls = [row for row in tool_events if row.get("name")]

                    meta = {}
                    if run_id:
                        meta["run_id"] = run_id
                    if run_status:
                        meta["status"] = run_status
                    count = completion.get("tool_calls_count")
                    if isinstance(count, int):
                        meta["tool_calls_count"] = count
                    elif tool_calls:
                        meta["tool_calls_count"] = len(tool_calls)
                    if tool_calls:
                        meta["tool_calls"] = tool_calls
                    if approvals:
                        meta["approvals"] = [
                            {k: v for k, v in row.items() if v is not None}
                            for row in approvals.values()
                        ]
                    return RuntimeReply(text, meta or None)
            return None
    except Exception as e:
        log.warning("agent-runtime no accesible: %s", e)
        return None


IMAGE_PROMPT = (
    "Describe brevemente qué muestra esta imagen (objetos, texto visible, "
    "escena, banderas/logos si aplica). Responde en español, máximo 3 frases."
)


async def _process_attachment(
    att: "AttachmentRef", storage, media
) -> tuple[str | None, dict | None]:
    """STT/visión por adjunto vía media-gateway.

    Devuelve (texto extraído para el campo `attachments[].text` del
    runtime, meta extra para persistir). El runtime lo renderiza como
    `[Adjunto {name}: {text}]` — por eso el texto lleva prefijo del tipo.
    Fail-soft: sin gateway o error → (None, None) y el runtime muestra
    la etiqueta genérica del adjunto.
    """
    if not media.configured:
        return None, None
    try:
        data = await storage.get(att.key)
        if not data:
            return None, None
        b64 = base64.b64encode(data).decode()
        ct = (att.content_type or "").lower()
        if ct.startswith("image/"):
            desc = await asyncio.wait_for(
                media.analyze_image(b64, IMAGE_PROMPT), timeout=MEDIA_TIMEOUT
            )
            return f"la imagen muestra: {desc}", {"vision": desc[:500]}
        if ct.startswith("audio/"):
            text = await asyncio.wait_for(
                media.transcribe_audio(b64, att.name), timeout=MEDIA_TIMEOUT
            )
            return (
                f"transcripción del audio: {text}",
                {"transcript": text[:1000]},
            )
        # Documentos de oficina/PDF/texto (spec D-A3): sin esto el chat
        # ACEPTABA el adjunto pero el asistente no podía leerlo — un
        # ciudadano que sube su parte policial en PDF o un docx recibía
        # solo la etiqueta genérica. extract_document cubre docx/xlsx/
        # txt/csv nativos y PDF vía OCR del gateway.
        if ct in {
            "application/pdf",
            "text/plain",
            "text/csv",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        }:
            text = await asyncio.wait_for(
                media.extract_document(b64, att.name), timeout=MEDIA_TIMEOUT
            )
            text = text.strip()
            if text:
                return (
                    f"contenido del documento: {text[:3000]}",
                    {"document_text": text[:4000]},
                )
    except Exception as e:  # noqa: BLE001
        log.warning("media proc falló para %s: %s", att.name, e)
    return None, None


def _parse_router(text: str | None) -> dict | None:
    """Extrae la directiva JSON del router: {"target","reason","reply"?}."""
    if not text:
        return None
    m = re.search(r"\{[^{}]*\"target\"[^{}]*\}", text, re.DOTALL)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(d, dict):
        return None
    return d


async def _add_message(
    db: AsyncSession,
    session_id: str,
    role: str,
    content: str,
    agent_id: str | None = None,
    reply_to_id: int | None = None,
    attachments: list | None = None,
    meta: dict | None = None,
) -> ChatMessage:
    msg = ChatMessage(
        session_id=session_id,
        role=role,
        content=content,
        agent_id=agent_id,
        reply_to_id=reply_to_id,
        attachments=attachments,
        meta=meta,
    )
    db.add(msg)
    await db.flush()
    return msg


def _msg_out(m: ChatMessage) -> dict:
    return {
        "id": m.id,
        "role": m.role,
        "content": m.content,
        "agent_id": m.agent_id,
        "reply_to_id": m.reply_to_id,
        "attachments": m.attachments,
        "meta": m.meta,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


@router.post("/chat/sessions/", status_code=201)
async def create_session(
    body: SessionIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    owner_key, _ = _actor(request)
    sid = uuid.uuid4().hex
    sess = ChatSession(
        id=sid,
        owner_key=owner_key,
        title=body.title,
        runtime_session_id=f"web-{sid}",
    )
    db.add(sess)
    await db.commit()
    return {"id": sess.id, "title": sess.title}


@router.get("/chat/sessions/")
async def list_sessions(request: Request, db: AsyncSession = Depends(get_db)):
    owner_key, _ = _actor(request)
    rows = (
        (
            await db.execute(
                select(ChatSession, _report_for_session(ChatSession.id))
                .where(ChatSession.owner_key == owner_key)
                .where(
                    select(ChatMessage.id)
                    .where(ChatMessage.session_id == ChatSession.id)
                    .exists()
                )
                .order_by(ChatSession.updated_at.desc())
                .limit(50)
            )
        )
        .all()
    )
    return {
        "sessions": [
            {
                "id": s.id,
                "title": s.title,
                "pre_report": report,
                "agent_target": s.agent_target,
                "updated_at": s.updated_at.isoformat() if s.updated_at else None,
            }
            for s, report in rows
        ]
    }


@router.get("/chat/sessions/{session_id}/")
async def get_session(
    session_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    owner_key, _ = _actor(request)
    sess = await _owned_session(db, session_id, owner_key)
    msgs = (
        (
            await db.execute(
                select(ChatMessage)
                .where(ChatMessage.session_id == sess.id)
                .order_by(ChatMessage.id.asc())
                .limit(500)
            )
        )
        .scalars()
        .all()
    )
    return {
        "id": sess.id,
        "title": sess.title,
        "agent_target": sess.agent_target,
        "pre_report": await db.scalar(select(_report_for_session(sess.id))),
        "messages": [_msg_out(m) for m in msgs],
    }


@router.post("/chat/sessions/{session_id}/turns/")
async def post_turn(
    session_id: str,
    body: TurnIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    owner_key, sub = _actor(request)
    if not await allowed(f"chat:{owner_key}", *TURN_RATE):
        raise HTTPException(429, "demasiados mensajes — intenta en unos minutos")
    sess = await _owned_session(db, session_id, owner_key)
    text = body.message.strip()
    if not text:
        raise HTTPException(422, "mensaje vacío")

    if body.reply_to_id is not None:
        ref = await db.get(ChatMessage, body.reply_to_id)
        if ref is None or ref.session_id != sess.id:
            raise HTTPException(422, "reply_to inválido")

    # Adjuntos: la key debe vivir bajo el segmento del owner — evita
    # que un actor referencie archivos subidos por otro (las keys son
    # uuid no adivinables, pero el check es barato y fail-closed).
    seg = _attach_seg(owner_key)
    for att in body.attachments:
        if not att.key.startswith(f"{ATTACH_PREFIX}/{seg}/"):
            raise HTTPException(422, "adjunto inválido")

    # Adjuntos reales al agente: antes solo llegaba "[Adjunto: foto.png]"
    # — el agente no podía ver la imagen ni oír el audio (reportado por
    # usuario). Cada uno pasa por media-gateway (STT/visión) en paralelo;
    # el texto extraído viaja en `ChatRequest.attachments[].text` (modo
    # canónico: el BFF extrae y persiste; el runtime no reprocesa) y la
    # meta con transcript/vision se guarda en el mensaje.
    media = get_media_client()
    storage = get_storage()
    rt_attachments: list[dict] = []
    attach_meta: list[dict] = []
    if body.attachments:
        results = await asyncio.gather(
            *(_process_attachment(a, storage, media) for a in body.attachments)
        )
        for a, (att_text, extra) in zip(body.attachments, results, strict=True):
            rt_att = {"name": a.name, "content_type": a.content_type}
            if att_text:
                rt_att["text"] = att_text
            rt_attachments.append(rt_att)
            meta = a.model_dump()
            if extra:
                meta.update(extra)
            attach_meta.append(meta)

    location = body.location
    if location:
        label = (location.label or "").strip()
        if not label:
            district = await geo_service.reverse_district(
                db, location.lat, location.lon
            )
            label = await geo_service.label_of(db, district)
        location = location.model_copy(update={"label": label or None})
    msg_meta = {"location": location.model_dump()} if location else None
    report = None
    from .report_intent import (
        PET,
        PIN,
        information,
        missing_pet,
        pet_followup,
        proposed_window,
    )

    pet = missing_pet(text)
    info = (
        await information(db, text)
        if not body.attachments and not location and not body.report
        else None
    )
    starts_report = body.report or pet or _INCIDENT_START.match(text.lstrip("¡! "))
    wants_receipt = not starts_report and not body.attachments and asks_for_report(text)
    if starts_report or location or wants_receipt:
        await db.refresh(sess, with_for_update=True)
        if sess.owner_key != owner_key:
            raise HTTPException(404, "sesión no encontrada")
        report = await db.scalar(select(_report_for_session(sess.id)))
        if starts_report and report is None:
            report = {
                "folio": "WEB-" + uuid.uuid4().hex[:16].upper(),
                "status": "preliminary",
            }
            if pet:
                report.update(lost_pet=True, class_hint=pet)
            msg_meta = {**(msg_meta or {}), "pre_report": report}
    elif not info and pet_followup(text):
        current = await db.scalar(select(_report_for_session(sess.id)))
        if current and current.get("lost_pet"):
            report = current

    user_msg = await _add_message(
        db,
        sess.id,
        "user",
        text,
        reply_to_id=body.reply_to_id,
        attachments=attach_meta,
        meta=msg_meta,
    )
    sess.updated_at = datetime.now(UTC)
    # Auto-título: el primer mensaje del usuario bautiza el chat —
    # el historial muestra el tema en vez de «Conversación».
    if not sess.title:
        sess.title = text[:80]

    rt_sid = sess.runtime_session_id or f"web-{sess.id}"
    sess.runtime_session_id = rt_sid
    if report:
        await db.commit()

    if (
        report
        and report.get("lost_pet")
        and not wants_receipt
        and not info
        and (pet or not starts_report)
    ):
        pin = location or await db.scalar(
            select(ChatMessage.id)
            .where(
                ChatMessage.session_id == sess.id,
                ChatMessage.role == "user",
                ChatMessage.id
                >= select(ChatMessage.id)
                .where(
                    ChatMessage.session_id == sess.id,
                    ChatMessage.meta["pre_report"]["folio"].astext == report["folio"],
                )
                .limit(1)
                .scalar_subquery(),
                ChatMessage.meta["location"].astext.is_not(None),
            )
            .limit(1)
        )
        window = proposed_window(text, datetime.now(UTC))
        step = "Ubicación recibida." if pin else PIN
        info = (
            f"Reporte preliminar {report['folio']}. {PET} {step} "
            "Verifica tu teléfono y confirma la franja en Mis incidencias."
        )
        if window:
            info += f" Franja sugerida en hora de Lima {window}."
    if info:
        bot_msg = await _add_message(
            db,
            sess.id,
            "assistant",
            info,
            agent_id=ROUTER_AGENT,
            reply_to_id=user_msg.id,
        )
        await db.commit()
        return {
            "user_message": _msg_out(user_msg),
            "assistant_message": _msg_out(bot_msg),
            "agent_id": ROUTER_AGENT,
        }

    if report and wants_receipt:
        instruction = (
            "Ingresa con la cuenta del mismo teléfono verificado. "
            "En Mis incidencias vincula el reporte y descarga el borrador PDF."
            if report.get("phone_verified_at")
            else "Verifica tu teléfono en el perfil y en este chat. "
            "Después podrás descargar el borrador PDF en Mis incidencias."
        )
        bot_msg = await _add_message(
            db, sess.id, "assistant",
            f"Reporte preliminar {report['folio']}. {instruction} "
            "El comprobante no equivale a una denuncia policial.",
            agent_id=ROUTER_AGENT, reply_to_id=user_msg.id,
        )
        await db.commit()
        return {
            "user_message": _msg_out(user_msg),
            "assistant_message": _msg_out(bot_msg),
            "agent_id": ROUTER_AGENT,
        }

    # Contexto para el agente: el texto limpio se persiste; al runtime
    # se le añade una línea estructurada por ubicación (los adjuntos ya
    # viajan en `ChatRequest.attachments` con su texto extraído).
    runtime_text = text
    if location:
        label = location.label or "Ubicación compartida"
        runtime_text += (
            f"\n[Ubicación compartida: {location.lat},{location.lon} — {label}. "
            "Para responder al vecino usa el nombre de la ubicación.]"
        )

    runtime_text += (
        "\n[Canal web. En reportes pide solo los datos faltantes del hecho, "
        "hora y ubicación. No preguntes si hay cámaras cercanas. El sistema "
        "selecciona las cámaras por ubicación al tramitar la solicitud. "
        "No afirmes cobertura, fallas de red, avisos al dueño ni derivaciones "
        "sin confirmación de la herramienta. No prometas llamadas ni plazos."
        + (" Sesión anónima sin teléfono verificado." if not sub else "")
        + "]"
    )

    # 1) Router: clasifica intención (o responde directo). 12 s —
    # es una clasificación corta; si tarda más algo va mal y el
    # fallback al target/default es mejor que quemar el presupuesto
    # de tiempo del request.
    route_text = await _runtime_chat(
        runtime_text,
        ROUTER_AGENT,
        rt_sid,
        owner_key,
        timeout_s=12.0,
        attachments=rt_attachments,
    )
    route = _parse_router(route_text)

    route_runtime_meta = getattr(route_text, "runtime_meta", None)
    runtime_meta = None
    if route and route.get("target") == "direct" and route.get("reply"):
        reply, agent_id = str(route["reply"])[:MSG_MAX], ROUTER_AGENT
        runtime_meta = route_runtime_meta
    elif route and route.get("target") in VALID_AGENTS:
        target = route["target"]
        reply = await _runtime_chat(
            runtime_text, target, rt_sid, owner_key, attachments=rt_attachments
        )
        runtime_meta = getattr(reply, "runtime_meta", None)
        agent_id = target
    else:
        # Router caído o salida no parseable → target previo o default.
        target = (
            sess.agent_target if sess.agent_target in VALID_AGENTS else DEFAULT_AGENT
        )
        reply = await _runtime_chat(
            runtime_text, target, rt_sid, owner_key, attachments=rt_attachments
        )
        runtime_meta = getattr(reply, "runtime_meta", None)
        agent_id = target

    if reply is None and report:
        log.warning("chat_web runtime_unavailable preliminary_saved")
        reply = (
            "El asistente no está disponible. Puedes continuar en este chat. "
            "Si hay peligro inmediato, llama a emergencias sin esperar."
        )
    if reply is None:
        await db.rollback()
        log.warning("chat_web runtime_unavailable", extra={"status": 503})
        raise HTTPException(503, "asistente no disponible — intenta en unos minutos")

    reply = _action_reply(reply, runtime_meta, not sub)
    if report:
        reply = (
            f"Reporte preliminar {report['folio']}. Este folio solo identifica "
            "tu relato en AmasuIA. No confirma una denuncia policial ni una "
            "búsqueda de cámaras.\n\n" + reply
        )
    sess.agent_target = agent_id if agent_id != ROUTER_AGENT else sess.agent_target
    bot_msg = await _add_message(
        db,
        sess.id,
        "assistant",
        reply[:MSG_MAX],
        agent_id=agent_id,
        reply_to_id=user_msg.id,
        meta={"runtime": runtime_meta} if runtime_meta else None,
    )
    await db.commit()
    for approval in (runtime_meta or {}).get("approvals", []):
        decision = approval.get("decision")
        if decision in ("timeout", "denied", "pending"):
            log.warning(
                "chat_web approval_%s message_id=%s",
                decision,
                bot_msg.id,
                extra={"status": 200},
            )
    return {
        "user_message": _msg_out(user_msg),
        "assistant_message": _msg_out(bot_msg),
        "agent_id": agent_id,
    }


@router.post("/chat/sessions/claim/", status_code=200)
async def claim_sessions(
    body: SyncIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Sync al login: pasa las sesiones anónimas del device al user."""
    claims = user_claims(request)
    if not claims or not claims.get("sub"):
        raise HTTPException(401, "se requiere sesión de usuario")
    from app.domains.vigilancia.chat_report_profile import claim_chats

    claimed = await claim_chats(
        db, body.device_id.strip(), str(claims["sub"]), reports_only=False
    )
    return {"claimed": claimed}


_MIME_EXT = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "audio/ogg": "ogg",
    "audio/mpeg": "mp3",
    "audio/mp4": "m4a",
    "audio/webm": "webm",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "application/pdf": "pdf",
    "text/plain": "txt",
    "text/csv": "csv",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
}


@router.post("/chat/attachments/")
async def upload_attachment(
    request: Request,
    file: UploadFile,
    db: AsyncSession = Depends(get_db),
):
    """Sube un adjunto del chat (imagen/audio/doc). La key queda bajo
    `chat/<seg-owner>/<uuid>.<ext>` — el segmento hashea el owner_key
    para que el path no filtre `user:<sub>` ni el device_id."""
    owner_key, _ = _actor(request)
    ctype = (file.content_type or "").split(";")[0].strip().lower()
    if ctype not in ATTACH_MIMES:
        raise HTTPException(
            415, f"tipo de archivo no soportado: {ctype or 'desconocido'}"
        )
    data = await file.read(ATTACH_MAX_BYTES + 1)
    if len(data) > ATTACH_MAX_BYTES:
        raise HTTPException(413, "archivo demasiado grande (máx 8 MB)")
    if not data:
        raise HTTPException(422, "archivo vacío")

    seg = _attach_seg(owner_key)
    key = f"{ATTACH_PREFIX}/{seg}/{uuid.uuid4().hex}.{_MIME_EXT[ctype]}"
    storage = get_storage()
    try:
        await storage.put_at(key, data, content_type=ctype)
    except Exception as e:
        log.warning("chat attachment upload falló: %s", e)
        raise HTTPException(503, "storage no disponible") from e

    return {
        "key": key,
        "name": file.filename or "adjunto",
        "content_type": ctype,
        "size": len(data),
    }


@router.get("/chat/attachments/{key:path}")
async def download_attachment(key: str, request: Request):
    """Descarga un adjunto propio. Anti-IDOR: la key debe contener el
    segmento hasheado del owner — otro actor obtiene 404."""
    owner_key, _ = _actor(request)
    seg = _attach_seg(owner_key)
    if not key.startswith(f"{ATTACH_PREFIX}/{seg}/") or ".." in key:
        raise HTTPException(404, "adjunto no encontrado")
    storage = get_storage()
    try:
        data = await storage.get(key)
    except ValueError:
        raise HTTPException(404, "adjunto no encontrado") from None
    if data is None:
        raise HTTPException(404, "adjunto no encontrado")

    ctype = "application/octet-stream"
    ext = key.rsplit(".", 1)[-1].lower() if "." in key else ""
    for mime, e in _MIME_EXT.items():
        if e == ext:
            ctype = mime
            break
    return Response(content=data, media_type=ctype)


class TtsIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)


@router.post("/chat/tts/")
async def chat_tts(body: TtsIn, request: Request):
    """TTS del asistente → comms-gateway /v1/voice/synthesize (Polly).
    Devuelve la URL del audio para reproducción en el widget."""
    _actor(request)
    if not settings.comms_gateway_url:
        raise HTTPException(503, "voz no configurada")

    try:
        async with httpx.AsyncClient(timeout=20.0) as c:
            resp = await c.post(
                f"{settings.comms_gateway_url.rstrip('/')}/v1/voice/synthesize",
                json={"text": body.text, "language": "es", "format": "mp3"},
                headers={"X-API-Key": settings.comms_gateway_api_key},
            )
        if resp.status_code >= 400:
            log.warning("comms tts → %s", resp.status_code)
            raise HTTPException(503, "síntesis de voz no disponible")
        d = resp.json()
        return {"media_url": d.get("media_url"), "format": d.get("format", "mp3")}
    except httpx.HTTPError as e:
        log.warning("comms tts inaccesible: %s", e)
        raise HTTPException(503, "síntesis de voz no disponible") from e
