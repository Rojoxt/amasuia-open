"""Borrador del ciudadano y transporte cifrado de un solo uso."""

import base64
import hashlib
import re
import secrets
from io import BytesIO

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, Response
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas
from sqlalchemy import select

from app.config import settings
from app.core.cache import get_redis
from app.domains.vigilancia.receipt import local_time

TTL = 300


def wants_pdf(text: str) -> bool:
    text = re.split(
        r"\s+y\s+(?=.*\b(?:audio|quechua)\b)", text, maxsplit=1, flags=re.I
    )[0]
    return bool(
        re.fullmatch(
            r"(?:por favor[ ,]+)?(?:(?:m[aá]ndame|env[ií]ame|p[aá]same"
            r"|quiero|dame|hazme|prep[aá]rame|gen[eé]rame)"
            r"\s+)?(?:(?:el|la|mi|un|una)\s+)?(?:(?:reporte|denuncia|borrador|informe)"
            r"\s+)?(?:en\s+)?pdf"
            r"(?: de(?:l| la) (?:reporte|denuncia|borrador|informe))?"
            r"(?:[ ,]+por favor)?[.!?]*",
            text.strip(),
            re.I,
        )
    )


async def build_draft(db, first):
    from app.domains.vigilancia.models import ChatMessage, ChatSession, EvidenceRequest

    texts = [first.content]
    followups = await db.scalars(
        select(ChatMessage)
        .where(
            ChatMessage.session_id == first.session_id,
            ChatMessage.role == "user",
            ChatMessage.id > first.id,
        )
        .order_by(ChatMessage.id)
        .limit(30)
    )
    for msg in followups:
        if (msg.meta or {}).get("pre_report"):
            break
        if re.match(
            r"(?i)^(?:me |nos |fue |ocurrió |pasó |vi |perdí |el hecho |relato:"
            r"|se llama |lleva |tenia |tenía |tiene |no tiene |nadie lo vio\b)",
            msg.content,
        ) and not re.search(
            r"(?i)\b(?:pdf|otp|contraseña|código|clave|folio|mi reporte)\b", msg.content
        ):
            texts.append(msg.content)
    if len(texts) > 1 and texts[0].lower() in {
        "nuevo reporte",
        "ubicación compartida",
        "adjunto de whatsapp",
    }:
        texts.pop(0)
    report = first.meta["pre_report"]
    ref = report["folio"]
    point_id = report.get("location_message_id") or report.get("pin_id")
    point = await db.get(ChatMessage, point_id) if point_id else None
    location = (
        (point.meta or {}).get("location", {})
        if point and point.session_id == first.session_id
        else {}
    )
    request_id = report.get("evidence_request_id")
    case_request = None
    if request_id:
        session = await db.get(ChatSession, first.session_id)
        if session and session.owner_key.startswith("user:"):
            case_request = await db.scalar(
                select(EvidenceRequest).where(
                    EvidenceRequest.id == request_id,
                    EvidenceRequest.reporter_sub == session.owner_key[5:],
                )
            )
    if not re.fullmatch(r"(WA|WEB)-[A-F0-9]{16}", ref):
        raise HTTPException(404)
    text = " ".join(" ".join(texts).split())[:3000]
    text = re.sub(r"https?://\S+|[-+]?\d+\.\d+,\s*-?\d+\.\d+|\d{6,}", "[omitido]", text)
    if text.lower() in {"nuevo reporte", "ubicación compartida", "adjunto de whatsapp"}:
        text = "Relato pendiente de completar."
    buf = BytesIO()
    c = Canvas(buf, pagesize=A4)
    c.setTitle("Borrador de denuncia ciudadana")
    c.setAuthor("AmasuIA")

    def line(y, value, size=11, bold=False, color="#162543"):
        c.setFillColor(color)
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.drawString(54, y, value)

    line(774, "AmasuIA     /     DOCUMENTO PRIVADO", 11, True, "#B43224")
    line(716, "Borrador de denuncia ciudadana", 24, True)
    line(680, ref, 15, True)
    line(646, "Registro en AmasuIA   ·   " + local_time(first.created_at) + "   (Lima)")
    line(590, "Extracto del relato del ciudadano", 14, True)
    clean = text.encode("cp1252", "ignore").decode("cp1252")
    for i, value in enumerate(simpleSplit(clean, "Helvetica", 11, 470)[:16]):
        line(555 - i * 18, value)
    line(218, "Hora y lugar del hecho   ______________________________________________")
    line(181, "Nombre y firma   ___________________________________________________")
    line(
        128,
        "Pendiente de revisión y presentación por el ciudadano",
        12,
        True,
        "#B43224",
    )
    line(
        101,
        "Este borrador no acredita una denuncia policial ni la custodia de archivos.",
        10,
    )
    c.showPage()
    line(773, "Datos de la búsqueda", 20, True)
    line(743, ref, 13, True)
    category = {
        "cat": "Gato",
        "dog": "Perro",
        "car": "Vehículo",
        "motorcycle": "Motocicleta",
        "person": "Persona",
    }.get(report.get("class_hint"), "Pendiente de precisar")
    fields = [
        ("Objetivo declarado", category),
        (
            "Lugar confirmado en el reporte",
            location.get("label")
            or ("Ubicación marcada en el mapa" if location else "Pendiente"),
        ),
        ("Franja propuesta (Lima)", report.get("window") or "Pendiente"),
    ]
    if case_request:
        states = {
            "pending": "Pendiente",
            "partial": "Respuesta parcial",
            "no_cameras": "Sin cámaras asignadas",
            "expired": "Vencida",
            "closed": "Cerrada",
            "fulfilled": "Con resultados registrados",
        }
        state = states.get(case_request.status, "Consultar en el portal")
        fields.append(
            (
                "Solicitud de cámaras",
                f"#{case_request.id} · {state}",
            )
        )
    else:
        fields.append(
            ("Solicitud de cámaras", "Sin solicitud registrada para este folio")
        )
    y = 700
    for label, value in fields:
        line(y, label, 12, True)
        safe_value = re.sub(
            r"https?://\S+|[-+]?\d+\.\d+,\s*-?\d+\.\d+", "[omitido]", str(value)
        )
        for paragraph in simpleSplit(safe_value[:260], "Helvetica", 11, 470):
            y -= 16
            line(y, paragraph)
        y -= 31
    line(y - 12, "La búsqueda y sus posibles coincidencias requieren revisión.")
    line(y - 31, "La evidencia disponible se consulta en el portal.")
    c.showPage()
    c.save()
    return Response(
        buf.getvalue(),
        media_type="application/pdf",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'attachment; filename="borrador-{ref}.pdf"',
        },
    )


def cache_key(token):
    return "amasuia:draft:" + hashlib.sha256(token.encode()).hexdigest()


def cipher(token):
    return Fernet(base64.urlsafe_b64encode(bytes.fromhex(token)))


async def retrieve(token: str, head: bool, *, audio: bool = False):
    if not re.fullmatch("[a-f0-9]{64}", token):
        raise HTTPException(403)
    key = ("voice:" if audio else "") + cache_key(token)
    redis = get_redis()
    raw = await (redis.get(key) if head else redis.getdel(key))
    if not raw:
        raise HTTPException(403)
    try:
        pdf = cipher(token).decrypt(raw.encode(), ttl=TTL)
    except InvalidToken as exc:
        raise HTTPException(403) from exc
    return Response(
        b"" if head else pdf,
        media_type="audio/mpeg" if audio else "application/pdf",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Length": str(len(pdf)),
            "X-Content-Type-Options": "nosniff",
        },
    )


async def deliver(client, row, pdf):
    base = settings.public_api_url.rstrip("/")
    if not base.startswith("https://"):
        return "unavailable"
    token = secrets.token_hex(32)
    key = cache_key(token)
    await get_redis().set(key, cipher(token).encrypt(pdf).decode(), ex=TTL)
    result = await client.send_whatsapp_document(
        row.sender_phone,
        f"{base}/vigilancia/comms/draft.pdf?token={token}",
        row.detail["folio"],
    )
    if (
        result.get("success") is True
        and result.get("message_id")
        and result.get("channel") == "whatsapp"
        and result.get("profile_key") in (None, settings.comms_profile_key)
        and not str(result["message_id"]).startswith("sim-")
    ):
        return "accepted"
    await get_redis().delete(key)
    return "rejected"
