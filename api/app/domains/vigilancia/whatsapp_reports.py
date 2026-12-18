"""Ingreso de reportes por WhatsApp, sin enviar el relato a las cámaras."""

import logging
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.vigilancia.chat_api import (
    _INCIDENT_START,
    _add_message,
    asks_for_report,
)
from app.domains.vigilancia.chat_evidence_api import (
    FolioSearch,
    LiveFolioSearch,
    submit_search,
)
from app.domains.vigilancia.chat_report_profile import unique_contact_proof
from app.domains.vigilancia.models import (
    ChatMessage,
    ChatSession,
    ExternalInbound,
    UserProfile,
)
from app.domains.vigilancia.report_standing import active_report_suspension
from app.domains.vigilancia.requests_api import resolve_reporter_pubkey

log = logging.getLogger(__name__)
LIMA = ZoneInfo("America/Lima")
CLASSES = {
    "gatito": "cat",
    "perrito": "dog",
    "gato": "cat",
    "perro": "dog",
    "persona": "person",
    "vehículo": "car",
    "auto": "car",
    "carro": "car",
}
HELP = (
    "Escribe BUSCAR con un intervalo ya transcurrido en hora de Lima, "
    "por ejemplo BUSCAR 14:00 14:30 gato. También puedes hacerlo en "
    "Mis incidencias. Escribe CERRAR para salir."
)
LINK = (
    "Abre https://amasuia.jairmanrique.com/perfil y pulsa Vincular WhatsApp. "
    "Envía el mensaje VINCULAR prellenado desde este número. No necesitas un código."
)


def search_window(command: str, hint: str | None, location_id: int) -> FolioSearch:
    """Admite las fechas explícitas del comando original y una ventana reciente."""
    parts = command.lower().split()[1:]
    if parts and parts[-1] in CLASSES:
        hint = CLASSES[parts.pop()]
    if len(parts) == 2:
        now = datetime.now(LIMA)
        start, end = [
            datetime.combine(now.date(), datetime.strptime(t, "%H:%M").time(), LIMA)
            for t in parts
        ]
        if end > now:
            raise ValueError
        if start > end:
            start -= timedelta(days=1)
    elif len(parts) == 4:
        start, end = [
            datetime.strptime(" ".join(parts[i : i + 2]), "%Y-%m-%d %H:%M").replace(
                tzinfo=LIMA
            )
            for i in (0, 2)
        ]
    else:
        raise ValueError
    return FolioSearch(
        location_message_id=location_id, ts_from=start, ts_to=end, class_hint=hint
    )


async def _search(db, sub, row, message, cmd, location_id, hint, site_id=None):
    try:
        window = search_window(cmd, hint, location_id)
        result = await submit_search(
            db,
            sub,
            message.meta["pre_report"]["folio"],
            window,
            "whatsapp",
            owned_site_id=site_id,
        )
    except ValueError:
        return HELP
    except HTTPException as exc:
        if exc.status_code >= 500:
            return (
                "Solicitud sin confirmar. Revisa Mis incidencias antes de reintentar."
            )
        if exc.status_code == 422:
            return "Revisa la franja. Máximo 6 horas dentro de las últimas 48. " + HELP
        if exc.status_code in (403, 409, 429):
            return str(exc.detail)
        return "No pude validar este folio. " + LINK
    row.detail = {**row.detail, "evidence_request_id": result["request_id"]}
    if result["status"] == "no_cameras":
        log.warning("wa_no_targets")
        return "No se asignaron cámaras a la búsqueda. No se enviaron avisos."
    return (
        f"Solicitud #{result['request_id']} registrada. Consulta Red vecinal. "
        "La revisión requiere permiso del propietario."
    )


def _human_window(window: str, now: datetime) -> str:
    """'2026-12-18 09:26 2026-12-18 09:51' → 'hoy de 09:26 a 09:51'."""
    try:
        start = datetime.strptime(window[:16], "%Y-%m-%d %H:%M")
        end = datetime.strptime(window[17:].strip(), "%Y-%m-%d %H:%M")
    except (ValueError, IndexError):
        return window
    today = now.astimezone(LIMA).date()
    if start.date() == today:
        when = "hoy"
    elif (today - start.date()).days == 1:
        when = "ayer"
    else:
        when = f"el {start:%d/%m}"
    if start.date() == end.date():
        return f"{when} de {start:%H:%M} a {end:%H:%M}"
    return f"del {start:%d/%m} {start:%H:%M} al {end:%d/%m} {end:%H:%M}"


def map_pin(message: str) -> dict | None:
    """Lee un pin explícito sin visitar el enlace ni seguir redirecciones."""
    try:
        url = urlsplit(message)
        if (
            url.scheme != "https"
            or url.netloc.lower()
            not in {"maps.google.com", "www.google.com", "google.com"}
            or url.path.rstrip("/") != "/maps"
        ):
            return None
        points = parse_qs(url.query, max_num_fields=20).get("q", [])
        if len(points) != 1 or not re.fullmatch(
            r"-?[0-9]{1,3}(?:\.[0-9]+)?,\s*-?[0-9]{1,3}(?:\.[0-9]+)?", points[0]
        ):
            return None
        lat, lon = map(float, points[0].split(","))
        return {"latitude": lat, "longitude": lon}
    except ValueError:
        return None


async def _history(db, row, digits, intent, prev):
    from sqlalchemy import String, cast

    from .draft_pdf import wants_pdf

    listing = intent in {
        "mis reportes",
        "ver mis reportes",
        "historial",
        "mis denuncias",
    }
    refs = re.findall(r"\bwa-[0-9a-f]{16}\b", intent)
    previous = intent in {
        "el reporte anterior",
        "el anterior",
        "pdf anterior",
        "pdf del reporte anterior",
    }
    latest = intent in {"mi ultimo reporte", "ultimo reporte", "pdf del ultimo reporte"}
    automatic = not prev and (
        wants_pdf(intent)
        or intent
        in {"mi reporte", "el que acabaste de crear", "el que acabas de crear"}
    )
    if not (listing or previous or latest or automatic or "wa-" in intent):
        return None
    row.status = "receipt"
    if "wa-" in intent and (len(refs) != 1 or intent.count("wa-") != 1):
        return "Indica un solo folio completo o escribe MIS REPORTES."
    proof = await unique_contact_proof(db, digits)
    if not proof:
        return None if automatic else LINK
    sub = proof.user_sub
    report = ChatMessage.meta["pre_report"]
    folio = report["folio"].astext
    source = (
        select(ExternalInbound.id)
        .where(
            ExternalInbound.channel == "whatsapp",
            ExternalInbound.provider == row.provider,
            ExternalInbound.profile_key == row.profile_key,
            ExternalInbound.sender_phone.in_((digits, "+" + digits)),
            ExternalInbound.status == "policia",
            (ExternalInbound.user_id == sub) | ExternalInbound.user_id.is_(None),
            ExternalInbound.detail["simulation"].astext == "false",
            ExternalInbound.detail["report_session"].astext == ChatSession.id,
            ExternalInbound.detail["first_message"].astext
            == cast(ChatMessage.id, String),
            ExternalInbound.detail["folio"].astext == folio,
        )
        .exists()
    )
    if refs and intent == "recuperar " + refs[0]:
        from app.config import settings

        if (
            row.provider != "meta_cloud"
            or row.profile_key != settings.comms_profile_key
            or row.detail.get("simulation")
        ):
            return "Usa el WhatsApp oficial de AmasuIA."
        profile = await db.scalar(
            select(UserProfile).where(UserProfile.sub == sub).with_for_update()
        )
        if (
            not profile
            or active_report_suspension(profile)
            or await unique_contact_proof(db, digits) != proof
        ):
            return "Revisa la verificación en tu perfil."
        found = (
            await db.execute(
                select(ChatMessage, ChatSession)
                .join(ChatSession, ChatSession.id == ChatMessage.session_id)
                .where(
                    ChatSession.owner_key == "wa:" + ChatSession.id,
                    ChatMessage.report_verification_id.is_(None),
                    report["phone_channel"].astext == "whatsapp",
                    folio == refs[0].upper(),
                    ChatMessage.created_at >= datetime.now(UTC) - timedelta(days=7),
                    source,
                )
                .with_for_update()
            )
        ).one_or_none()
        if found:
            first, session = found
            session.owner_key = f"user:{sub}"
            first.report_verification_id = proof.id
            row.user_id = sub
            row.detail = {**row.detail, "folio": refs[0].upper(), "claimed": first.id}
            return "Reporte vinculado a Mis incidencias. Escribe PDF " + refs[0].upper()
    query = (
        select(ChatMessage)
        .join(ChatSession, ChatSession.id == ChatMessage.session_id)
        .where(
            ChatSession.owner_key == f"user:{sub}",
            ChatMessage.report_verification_id == proof.id,
            report["phone_channel"].astext == "whatsapp",
            source,
        )
        .order_by(ChatMessage.id.desc())
    )
    if refs:
        query = query.where(folio == refs[0].upper())
    elif previous and prev:
        query = query.where(ChatMessage.id < prev.detail["first_message"])
    items = (await db.scalars(query.limit(5 if listing else 1))).all()
    if not items:
        if automatic:
            return None
        return (
            "No encontré ese reporte vinculado. Consulta Mis incidencias."
            if not listing
            else "No hay reportes de WhatsApp vinculados a esta cuenta."
        )
    if listing:
        lines = [
            f"{m.created_at.astimezone(LIMA):%d/%m/%Y %H:%M} · "
            f"{m.meta['pre_report']['folio']}"
            for m in items
        ]
        return (
            "Últimos reportes en hora de Lima\n"
            + "\n".join(lines)
            + "\nEscribe PDF seguido del folio para recibir el borrador."
        )
    item = items[0]
    ref = item.meta["pre_report"]["folio"]
    row.user_id = sub
    row.detail = {**row.detail, "folio": ref}
    if (
        wants_pdf(intent)
        or re.fullmatch(
            r"(?:(?:mandame|enviame|dame|generame|quiero) )?(?:el )?pdf"
            r"(?: del reporte| de)? (?:wa-[0-9a-f]{16}|anterior|ultimo reporte)",
            intent,
        )
        or intent in {"pdf del ultimo reporte", "pdf del reporte anterior"}
    ):
        row.detail = {**row.detail, "history_pdf": item.id}
    date = item.created_at.astimezone(LIMA)
    return (
        f"Reporte preliminar {ref} del {date:%d/%m/%Y %H:%M} (Lima). "
        f"Para recibir el borrador escribe PDF {ref}."
    )


async def collect_report(
    db: AsyncSession,
    row: ExternalInbound,
    digits: str,
    location: dict,
    *,
    link_text=None,
) -> str | None:
    """Una referencia nunca acredita un adjunto."""
    if not re.fullmatch(r"51[9][0-9]{8}", digits):
        return None
    row.sender_phone = "+" + digits
    msg = (link_text or row.text or "").strip()
    from .report_intent import PET, PIN, information, missing_pet, proposed_window

    command = msg.casefold()
    linked = False
    if row.content_type == "text" and command.startswith("vincular "):
        from app.config import settings

        from .verifications_api import link_whatsapp

        token = msg.split(maxsplit=1)[-1]
        row.text = "VINCULAR"
        row.status = "info"
        if (
            row.provider != "meta_cloud"
            or row.profile_key != settings.comms_profile_key
            or row.detail.get("simulation")
            or not re.fullmatch("[a-f0-9]{48}", token)
            or not await link_whatsapp(db, digits, token)
        ):
            return "El enlace venció o no coincide. Abre tu perfil y vuelve a vincular."
        linked = True
        msg = "VINCULAR"
        command = "vincular"
    if row.content_type == "text":
        answer = await information(db, msg)
        if answer:
            row.status = "info"
            return answer
    pet = missing_pet(msg)
    now = datetime.now(UTC)
    recent = (
        select(ExternalInbound)
        .where(
            ExternalInbound.channel == "whatsapp",
            ExternalInbound.profile_key == row.profile_key,
            ExternalInbound.provider == row.provider,
            ExternalInbound.sender_phone.in_((digits, "+" + digits)),
            ExternalInbound.created_at >= now - timedelta(minutes=30),
            ExternalInbound.id < row.id,
            ExternalInbound.status.notin_(("delivery_status", "simulation")),
        )
        .order_by(ExternalInbound.id.desc())
        .limit(1)
    )
    prev = await db.scalar(
        recent.where(ExternalInbound.detail["report_session"].astext.is_not(None))
    )
    if prev and prev.detail.get("closed"):
        prev = None
    from .report_intent import normalized

    intent = normalized(command).strip(" ¡!¿?.")
    from .wa_dialogue import relative_window, spoken_address

    combined = (
        row.content_type == "text"
        and ("audio" in intent and "quechua" in intent)
        and re.search(r"\bpdf\b", intent)
    )
    if combined:
        row.detail = {**row.detail, "requested_voice": "quz"}

    new_report = next(
        (
            prefix
            for prefix in (
                "nuevo reporte",
                "nuevo caso",
                "otro reporte",
                "quiero hacer otro reporte",
            )
            if intent == prefix or intent.startswith(prefix + " ")
        ),
        None,
    )
    if new_report:
        command = "nuevo reporte"
        intent = intent.removeprefix(new_report).strip(" ¡!¿?.,:;-")
    if row.content_type == "text":
        pdf_intent = (
            re.split(r"\s+y\s+(?=.*\baudio\b)", intent, maxsplit=1)[0]
            if combined
            else intent
        )
        history = await _history(db, row, digits, pdf_intent, prev)
        if history:
            return history
        if re.fullmatch(
            r"(?:(?:mandame|enviame|dame) )?(?:un )?audio"
            r"(?: con (?:las )?indicaciones)?"
            r"(?: en (?:quechua|espanol|castellano))?(?: por favor)?",
            intent,
        ):
            voice = (
                "quz"
                if "quechua" in intent
                else "es"
                if "espanol" in intent or "castellano" in intent
                else "auto"
            )
            row.detail = {**row.detail, "requested_voice": voice}
            if not prev:
                row.status = "info"
                return "Escribe MIS REPORTES para ver tus folios o NUEVO REPORTE."
    shared = map_pin(msg) if row.content_type == "text" else None
    wants_live = row.content_type == "text" and bool(
        re.search(r"\bbusc\w*\b.*\ben vivo\b", intent)
    )
    start = (
        bool(_INCIDENT_START.match(msg.lstrip("¡! ")))
        or pet is not None
        or command == "nuevo reporte"
        or shared is not None
        or wants_live
    )
    if not prev and not start and row.content_type == "location":
        last = await db.scalar(recent)
        start = bool(
            last
            and last.content_type == "text"
            and last.status == "router"
            and not last.detail.get("report_session")
            and last.created_at >= now - timedelta(minutes=5)
        )
    if linked and not prev:
        return "WhatsApp vinculado. Ya puedes iniciar un reporte."
    if not prev and command in ("vincular", "cerrar"):
        row.status = "policia"
        if command == "vincular":
            return "No hay un reporte activo. " + LINK
        return "No hay un reporte activo. Escribe NUEVO REPORTE para empezar."
    from .wa_interpreter import interpret

    dialogue = {}
    if (
        row.content_type in {"text", "audio", "location"}
        and not linked
        and not wants_live
        and not row.detail.get("requested_voice")
        and not asks_for_report(command)
        and (
            command not in {"nuevo reporte", "cerrar", "vincular"}
            or (command == "nuevo reporte" and bool(intent))
        )
        and not intent.startswith(("buscar solo en ", "confirmar ubicacion"))
        and not re.match(r"buscar [0-9]", intent)
        and not (
            prev
            and (prev.detail.get("confirm_window") or prev.detail.get("live_proposal"))
            and intent in {"si", "si por favor", "de acuerdo", "dale", "confirmo"}
        )
    ):
        identity = await unique_contact_proof(db, digits)
        if not identity or not active_report_suspension(
            await db.scalar(
                select(UserProfile).where(UserProfile.sub == identity.user_sub)
            )
        ):
            dialogue = await interpret(
                db,
                prev,
                identity,
                msg,
                bool(shared or row.content_type == "location"),
            )
        start = start or dialogue.get("case")
    if not prev and intent == "nuevo repite":
        return "¿Qué pasó? Cuéntame lo que buscas para abrir un reporte."
    if not prev and not start:
        return None
    if row.content_type == "audio" and command in {
        "vincular",
        "cerrar",
        "nuevo reporte",
    }:
        row.status = "info"
        return "Para confirmar esa acción, escribe el comando en el chat."
    if command == "nuevo reporte" or (
        prev
        and dialogue.get("new")
        and not shared
        and row.content_type in {"text", "audio"}
    ):
        prev = None
        dialogue.pop("answer", None)
    row.status = "policia"
    proof = await unique_contact_proof(db, digits)
    sub = proof.user_sub if proof else None
    if prev and prev.user_id and prev.user_id != sub:
        log.warning("wa_contact_changed")
        return "Cambió tu cuenta. Escribe NUEVO REPORTE."
    if sub:
        profile = await db.scalar(
            select(UserProfile).where(UserProfile.sub == sub).with_for_update()
        )
        if active_report_suspension(profile):
            return "Envío suspendido. Puedes apelar desde tu perfil."
    if prev:
        session = await db.get(
            ChatSession, prev.detail["report_session"], with_for_update=True
        )
        first = await db.get(
            ChatMessage, prev.detail["first_message"], with_for_update=True
        )
        if not session or not first or first.session_id != session.id:
            log.warning("wa_context_missing")
            return "No se encontró el reporte. Escribe NUEVO REPORTE para iniciar otro."
        report = first.meta["pre_report"]
        anonymous = (
            session.owner_key == f"wa:{session.id}"
            and first.report_verification_id is None
        )
        if not anonymous and not sub:
            return LINK
        if anonymous and not prev.user_id and sub and command != "vincular":
            sub = None
        if anonymous and sub and not prev.user_id:
            session.owner_key = f"user:{sub}"
            first.report_verification_id = proof.id
        if sub and (
            session.owner_key != f"user:{sub}"
            or first.report_verification_id != proof.id
        ):
            return "La verificación de tu perfil cambió. Escribe NUEVO REPORTE."
        if (
            pet
            and row.content_type in {"audio", "text"}
            and (
                report.get("class_hint") not in (None, pet)
                or report.get("evidence_request_id")
            )
        ):
            prev = None
    if not prev:
        sid = uuid4().hex
        session = ChatSession(
            id=sid,
            owner_key=f"user:{sub}" if sub else f"wa:{sid}",
            title="Reporte por WhatsApp",
        )
        db.add(session)
        await db.flush()
        report = {
            "folio": "WA-" + uuid4().hex[:16].upper(),
            "status": "preliminary",
            "phone_channel": "whatsapp",
            "phone_last4": digits[-4:],
            "phone_verified_at": now.isoformat(),
        }
    meta = {}
    reporter_key = await resolve_reporter_pubkey(db, sub) if sub else None
    proposal = None
    address_text = spoken_address(dialogue.get("direccion") or msg)
    if (
        not report.get("evidence_request_id")
        and re.search(r"\b(perdon|corrijo|quise decir|me equivoque)\b", intent)
        and re.search(r"\b(calle|avenida|jiron|pasaje)\b", address_text)
    ):
        report = {**report, "pin_id": None}
    if (
        row.content_type in {"text", "audio"}
        and not shared
        and not report.get("pin_id")
        and not report.get("evidence_request_id")
    ):
        from .address_lookup import STREET, address_fragment, resolve_address
        from .report_intent import normalized

        if row.content_type == "text" and intent in {
            "confirmar ubicacion",
            "esa es la direccion",
            "si esa es",
            "si, esa es",
            "es ahi",
        }:
            command = "confirmar ubicacion"
            report = {**report}
            shared = report.pop("proposed_address", None)
        elif STREET.search(address_text):
            report = {**report}
            report.pop("proposed_address", None)
            fragment = address_fragment(address_text)
            proposal = await resolve_address(fragment) if fragment else None
            if proposal:
                report["proposed_address"] = proposal
    if row.content_type == "location" or shared:
        report = {**report}
        report.pop("proposed_address", None)
    if shared:
        location = shared
        msg = "Ubicación compartida"
    if row.content_type == "location" or shared:
        if not isinstance(location, dict):
            return "Ubicación inválida. Vuelve a compartir el pin."
        lat, lon = location.get("latitude"), location.get("longitude")
        if (
            type(lat) not in (int, float)
            or type(lon) not in (int, float)
            or not (-90 <= lat <= 90 and -180 <= lon <= 180)
        ):
            return "Ubicación inválida. Vuelve a compartir el pin."
        meta["location"] = {
            "lat": lat,
            "lon": lon,
            "label": (shared or {}).get("label", "Ubicación compartida por WhatsApp"),
        }
    if row.content_type in ("video", "image", "document"):
        meta["media_status"] = "reference_only" if row.media_url else "not_saved"
        log.warning("wa_media_reference_only" if row.media_url else "wa_media_missing")
    message = await _add_message(
        db,
        session.id,
        "user",
        msg[:4000] or ("Ubicación compartida" if location else "Adjunto de WhatsApp"),
        meta=meta,
    )
    if not prev:
        first = message
        first.report_verification_id = proof.id if proof else None
    hint = (
        pet
        or dialogue.get("category")
        or next(
            (
                value
                for key, value in CLASSES.items()
                if re.search(rf"\b{key}s?\b", msg.casefold())
            ),
            report.get("class_hint"),
        )
    )
    if pet or report.get("lost_pet") or dialogue.get("category") in {"dog", "cat"}:
        report = {
            **report,
            "lost_pet": True,
            "window": proposed_window(msg, now) or report.get("window"),
        }
    relative = relative_window(intent, now) or relative_window(
        normalized(dialogue.get("hora", "")).strip(" .,!?"), now
    )
    if dialogue.get("hora") and not relative and not report.get("evidence_request_id"):
        parsed = proposed_window(dialogue["hora"], now)
        if parsed:
            report = {**report, "window": parsed}
    if relative and not report.get("evidence_request_id"):
        report = {**report, "window": relative}
    loc_id = message.id if "location" in meta else report.get("pin_id")
    report = {**report, "pin_id": loc_id, "class_hint": hint}
    first.meta = {**(first.meta or {}), "pre_report": report}
    session.updated_at = now
    row.user_id = sub
    row.detail = {
        **row.detail,
        "report_session": session.id,
        "first_message": first.id,
        "folio": report["folio"],
    }
    prefix = f"Reporte preliminar {report['folio']}. "
    if prev:
        prefix = ""
    if command == "vincular" and not sub:
        return LINK
    if linked and sub:
        return "WhatsApp vinculado. Guardé este reporte en Mis incidencias. " + (
            "Activa allí el cifrado para buscar."
            if not reporter_key
            else "Ya puedes solicitar la búsqueda."
        )

    def ask(field, intro=""):
        row.detail = {
            **row.detail,
            "ask_next": field,
            "subject": hint,
            "guide_prefix": prefix + intro,
        }

    def respond(answer):
        message.meta = {**(message.meta or {}), "bot": answer}
        return prefix + answer

    if intent == "nuevo repite" and prev and not dialogue.get("answer"):
        return prefix + "¿Quieres abrir otro reporte o seguir con el actual?"
    if command == "nuevo reporte":
        return prefix + "¿Qué pasó y qué te gustaría encontrar?"
    if proposal:
        return prefix + (
            f"Encontré {proposal['label']}. Si es correcto, escribe "
            "«sí, esa es» o CONFIRMAR UBICACIÓN. Si no, envía el pin."
        )
    if "media_status" in meta:
        prefix += (
            "El archivo no está guardado como evidencia cifrada. Conserva el original. "
        )
    if command == "cerrar":
        row.detail = {**row.detail, "closed": True}
        return prefix + "Conversación cerrada."
    await db.flush()
    if row.content_type == "text" and asks_for_report(command):
        reference = f"Folio {report['folio']}. " if prev else prefix
        return reference + (
            "Es un registro preliminar, sin denuncia formal. "
            + (
                "Descarga el borrador PDF en Mis incidencias con tu cuenta. "
                "https://amasuia.jairmanrique.com/mis-incidencias#reportes"
                if sub
                else "Para descargar el PDF, vincula tu cuenta. " + LINK
            )
        )
    if (
        intent in {"si", "si por favor", "de acuerdo", "dale", "confirmo"}
        and prev
        and prev.detail.get("confirm_window")
        and prev.detail["confirm_window"] == report.get("window")
        and row.content_type == "text"
    ):
        command = intent = "haz la busqueda"
    if (
        intent in {"confirmo", "dale", "si", "de acuerdo"}
        and report.get("lost_pet")
        and not report.get("evidence_request_id")
        and not (prev and prev.detail.get("live_proposal"))
    ):
        if not loc_id:
            if report.get("proposed_address"):
                return "¿La dirección propuesta es correcta? Responde «sí, esa es»."
            return (
                "Tu reporte está guardado. Comparte en el mapa dónde se perdió "
                "para poder preparar la búsqueda."
            )
        if not report.get("window"):
            return "Tengo el lugar. ¿A qué hora se perdió?"
    if (
        command in {"si", "sí"}
        and not report.get("evidence_request_id")
        and not report.get("lost_pet")
    ):
        return prefix + "Sin aprobación pendiente. Escribe PDF para el borrador."
    if report.get("evidence_request_id") and not row.detail.get("requested_voice"):
        if dialogue.get("answer") and not dialogue.get("case"):
            return respond(dialogue["answer"])
        return (
            prefix + f"Solicitud #{report['evidence_request_id']}. Revisa Red vecinal."
        )
    if row.detail.get("requested_voice"):
        return prefix + (
            (
                "En WhatsApp toca el clip o el signo más, elige Ubicación "
                "y marca el lugar del hecho. "
                if not loc_id
                else "Ya tengo el pin. "
            )
            + (LINK if not sub else "Confirma el horario en Mis incidencias.")
        )
    if row.content_type == "text" and intent in {
        "si",
        "confirmo",
        "dale",
        "de acuerdo",
    }:
        pending = prev.detail.get("live_proposal") if prev else None
        if pending and prev.created_at < now - timedelta(minutes=5):
            return "La propuesta venció. Vuelve a pedir la búsqueda en vivo."
        if pending and sub and loc_id == pending.get("location_message_id"):
            try:
                result = await submit_search(
                    db, sub, report["folio"], LiveFolioSearch(**pending), "whatsapp"
                )
            except HTTPException as exc:
                if exc.status_code in {403, 409, 429}:
                    return str(exc.detail)
                return "La solicitud en vivo no se pudo confirmar."
            row.detail = {**row.detail, "evidence_request_id": result["request_id"]}
            if result["status"] == "no_cameras":
                return "No se asignó ninguna cámara para la búsqueda en vivo."
            return (
                f"Solicitud #{result['request_id']} registrada. "
                "La cámara empezará solo si su dueño la aprueba antes del vencimiento."
            )
    if wants_live:
        if not loc_id:
            return "Para proponer la búsqueda en vivo, comparte el lugar en el mapa."
        if not sub:
            return LINK
        if not reporter_key:
            return "Activa el cifrado en Mis incidencias para recibir los resultados."
        category = (
            "motorcycle" if re.search(r"\b(moto|motocicleta)\b", intent) else hint
        )
        if category not in {"cat", "dog", "motorcycle"}:
            return "Indica si buscas un gato, un perro o una moto."
        white = bool(re.search(r"\bblanc[oa]\b", intent))
        row.detail = {
            **row.detail,
            "live_proposal": {
                "location_message_id": loc_id,
                "class_hint": category,
                "color_hint": "white" if white else None,
            },
        }
        label = {"cat": "un gato", "dog": "un perro", "motorcycle": "una motocicleta"}[
            category
        ]
        return (
            f"¿Solicito a una cámara cercana que busque {label} en vivo"
            f"{' de color blanco' if white else ''}? "
            "La solicitud vence en quince minutos. Responde «confirmo» para enviarla."
        )
    if relative and loc_id:
        day, start, last, end = relative.split()
        until = end if day == last else f"{last} a las {end}"
        summary = (
            f"Propongo revisar desde el {day} a las {start} hasta las {until} (Lima). "
        )
        if not hint:
            ask("object", summary)
            return prefix + summary + "¿Qué buscas en las grabaciones?"
        if not sub:
            return prefix + summary + LINK
        if not reporter_key:
            return (
                prefix
                + summary
                + "Antes de buscar, activa el cifrado en Mis incidencias."
            )
        row.detail = {**row.detail, "confirm_window": relative}
        return prefix + summary + "¿Busco en esa franja?"
    if intent in {"si, busca", "si busca", "buscalo", "buscala", "adelante, busca"}:
        intent = "haz la busqueda"
    if intent.startswith("buscar solo en "):
        from .models import Site

        if not sub:
            return (
                "Para buscar solo en tu instalación, vincula WhatsApp en "
                "https://amasuia.jairmanrique.com/perfil"
            )
        if not loc_id or not report.get("window") or row.content_type != "text":
            return prefix + "Confirma el lugar y la hora antes de buscar en tu sitio."
        sites = await db.scalars(select(Site).where(Site.owner_user_id == sub))
        ids = [
            s.id
            for s in sites
            if normalized(s.name) == intent.removeprefix("buscar solo en ").strip()
        ]
        if len(ids) != 1:
            return prefix + "No encontré una instalación propia única con ese nombre."
        return prefix + await _search(
            db, sub, row, first, "BUSCAR " + report["window"], loc_id, hint, ids[0]
        )
    if intent in {"haz la busqueda", "realiza la busqueda", "busca", "buscar"}:
        if report.get("proposed_address") and not loc_id:
            return (
                prefix + "Antes de buscar, escribe CONFIRMAR UBICACIÓN o envía el pin."
            )
        if loc_id and not sub:
            return (
                "La búsqueda aún no empezó. Vincula WhatsApp en "
                "https://amasuia.jairmanrique.com/perfil"
            )
        if not loc_id:
            return prefix + (
                "La búsqueda aún no empezó. En WhatsApp abre Adjuntar, "
                "elige Ubicación y marca el lugar del hecho. "
                "Conservo la franja propuesta."
                if report.get("window")
                else PIN
            )
        if sub and report.get("window") and row.content_type == "text":
            return prefix + await _search(
                db, sub, row, first, "BUSCAR " + report["window"], loc_id, hint
            )
    if (
        loc_id
        and report.get("window")
        and sub
        and reporter_key
        and hint
        and not report.get("evidence_request_id")
        and row.content_type in {"text", "location"}
        and "location" not in meta
        and not command.startswith("buscar ")
    ):
        row.detail = {**row.detail, "confirm_window": report["window"]}
        window = report["window"]
        return (
            f"Tengo el lugar y la franja {_human_window(window, now)} (Lima). "
            "¿Solicito la búsqueda?"
        )
    if (
        not loc_id
        and row.content_type == "text"
        and re.search(
            r"(?:maps\.app\.goo\.gl|goo\.gl/maps|google\.com/maps|maps\.google\.)",
            msg,
            re.I,
        )
    ):
        ask("pin")
        return prefix + (
            "Ese enlace no me da el punto exacto en el mapa. "
            "Toca Adjuntar → Ubicación en WhatsApp y envíame el pin del lugar."
        )
    if (
        dialogue.get("answer")
        and not report.get("proposed_address")
        and not command.startswith("buscar ")
        and not report.get("evidence_request_id")
        and not (loc_id and report.get("window") and "location" in meta)
        and command != "confirmar ubicacion"
    ):
        answer = dialogue["answer"]
        if not loc_id and prev and prev.detail.get("ask_next") == "pin":
            # El flujo espera el pin — el diálogo puede divagar (p. ej.
            # preguntar el distrito, que la máquina no consume), así que
            # la respuesta siempre recuerda el dato que falta.
            answer = answer.rstrip() + " " + PIN
        return respond(answer)
    if not loc_id and re.match(r"^(?:direccion\b|calle |avenida |jir[oó]n )", intent):
        return prefix + (
            "Guardé la dirección escrita. Para ubicar las cámaras "
            "necesito un punto en el mapa. Adjunta la ubicación del hecho en WhatsApp."
        )
    if report.get("proposed_address") and not loc_id:
        return (
            prefix + "Confirma la dirección con CONFIRMAR UBICACIÓN o comparte un pin."
        )
    if report.get("lost_pet") and not loc_id:
        ask("pin", PET + " ")
        when = (
            f" Franja propuesta: {_human_window(report['window'], now)}."
            if report.get("window")
            else " Indica también la hora aproximada."
        )
        return (
            prefix
            + PET
            + " "
            + PIN
            + " También sirve un enlace de Google Maps que incluya coordenadas."
            + when
        )
    if not loc_id:
        return (
            prefix + "Comparte la ubicación del hecho y la hora. "
            "Si hay peligro, contacta a emergencias sin esperar."
        )
    if not sub:
        log.warning("wa_profile_unlinked")
        if command.startswith("buscar "):
            return "Falta vincular tu cuenta. Envía VINCULAR desde tu perfil."
        if "location" in meta:
            return prefix + "Ubicación guardada. " + LINK
        return (
            prefix
            + "Tu reporte está guardado. Puedes pedir el PDF o vincular tu perfil."
        )
    if row.content_type == "text" and intent.startswith("buscar hace "):
        return "¿Hace cuántos minutos u horas ocurrió? Por ejemplo, hace 20 minutos."
    if row.content_type == "text" and command.split()[:1] == ["buscar"]:
        return prefix + await _search(db, sub, row, first, msg, loc_id, hint)
    if not report.get("window"):
        ask("time")
        if "location" not in meta:
            return prefix + "¿Hace cuánto ocurrió? Puedes decir «hace tres minutos»."
    if "location" not in meta and command not in (
        "confirmar ubicación",
        "confirmar ubicacion",
    ):
        if report.get("window"):
            return (
                prefix + "Escribe HAZ LA BÚSQUEDA para confirmar el horario propuesto."
            )
        return prefix + HELP
    if report.get("window"):
        return (
            prefix + "Ubicación recibida. Para confirmar en hora de Lima "
            f"escribe BUSCAR {report['window']}"
        )
    return prefix + "Ubicación recibida. " + HELP
