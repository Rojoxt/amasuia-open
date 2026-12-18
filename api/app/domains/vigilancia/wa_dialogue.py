"""Preguntas de seguimiento sin enviar datos personales al modelo."""

import asyncio
import re
from datetime import timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from app.config import settings

LIMA = ZoneInfo("America/Lima")


def relative_window(intent, now):
    """Distingue un instante aproximado de un intervalo completo."""
    for word, number in {
        "un": 1,
        "una": 1,
        "dos": 2,
        "tres": 3,
        "cuatro": 4,
        "cinco": 5,
        "diez": 10,
        "quince": 15,
        "veinte": 20,
        "treinta": 30,
    }.items():
        intent = re.sub(rf"\b{word}\b", str(number), intent)
    match = re.fullmatch(
        r"(?:(?:busca(?:r)?|buscalo|buscala|fue|paso|se perdio) )?"
        r"(hace|desde hace|los ultimos|en los ultimos) (\d{1,4}) *"
        r"(min(?:uto)?s?|h(?:ora)?s?)(?: por favor)?",
        intent,
    )
    if not match:
        match = re.fullmatch(
            r"(?:a las|a eso de las|como a las|cerca de las|tipo) "
            r"(\d{1,2})(?::([0-5]\d))?(?: *([ap])\.?m\.?)?",
            intent,
        )
        if match:
            hour = int(match[1]) % 24
            if match[3] == "p" and hour < 12:
                hour += 12
            elif match[3] == "a" and hour == 12:
                hour = 0
            now_l = now.astimezone(LIMA).replace(second=0, microsecond=0)
            point_t = now_l.replace(hour=hour, minute=int(match[2] or 0))
            pad = timedelta(minutes=15)
            start, end = point_t - pad, point_t + pad
            if end > now_l:
                start -= timedelta(days=1)
                end -= timedelta(days=1)
            return f"{start:%Y-%m-%d %H:%M} {end:%Y-%m-%d %H:%M}"
        return None
    minutes = int(match[2]) * (60 if match[3].startswith("h") else 1)
    point = match[1] == "hace"
    if not 0 < minutes <= (2865 if point else 360):
        return None
    end = now.astimezone(LIMA).replace(second=0, microsecond=0)
    start = end - timedelta(minutes=minutes)
    if point:
        end = min(end, start + timedelta(minutes=15))
        start -= timedelta(minutes=15)
    return f"{start:%Y-%m-%d %H:%M} {end:%Y-%m-%d %H:%M}"


def spoken_address(msg):
    from .report_intent import normalized

    line = re.split(
        r"\b(?:perdon|corrijo|quise decir|me equivoque)\b", normalized(msg)
    )[-1]
    line = re.sub(r"\bgiron\b", "jiron", line)
    return re.sub(
        r"(\d)\s+(?=(?:surco|miraflores|santiago de surco|"
        r"san juan de miraflores|san isidro|barranco)\b)",
        r"\1, ",
        line,
    )


async def guided_reply(detail, fallback):
    """El agente solo redacta la pregunta. La API conserva el estado y los permisos."""
    field = detail.get("ask_next")
    if not field or not settings.agent_runtime_url:
        return fallback
    from .comms_api import _agent_chat, _parse_router

    subject = {"cat": "su gato", "dog": "su perro", "car": "su vehículo"}.get(
        detail.get("subject"), "lo ocurrido"
    )
    task, pattern = {
        "time": (
            (
                f"a qué hora vio por última vez a {subject} "
                "si ya compartió la ubicación"
                if subject != "lo ocurrido"
                else "a qué hora ocurrió el hecho si ya compartió la ubicación"
            ),
            r"hora|cuando|minuto",
        ),
        "pin": (
            "dónde ocurrió y si puede compartir la ubicación en el mapa",
            r"ubicacion|pin|lugar|mapa",
        ),
        "object": (
            "qué quiere encontrar si ya indicó la hora y el lugar",
            r"busca|objeto|encontrar|localizar",
        ),
    }[field]
    prompt = (
        "Pregunta general de uso de AmasuIA para respuesta directa. "
        f"¿Cómo le preguntarías al vecino {task}? "
        "Responde solo con una pregunta natural en español, "
        "sin comandos, sin afirmar acciones ni dar ejemplos."
    )
    try:
        raw = await asyncio.wait_for(
            _agent_chat(
                prompt, "wa-guide-" + uuid4().hex, "", agent_id="amasuia.router"
            ),
            10,
        )
        route = _parse_router(raw) or {}
        question = str(route.get("reply") or "").strip()
        from .report_intent import normalized

        plain = normalized(question)
        if (
            route.get("target") == "direct"
            and re.fullmatch(r"¿[a-z ,]{8,180}\?", plain)
            and re.search(pattern, plain)
            and not re.search(
                r"clave|codigo|telefono|dni|enviamos|activad|confirmad|policia|"
                r"denuncia|coordenadas|contrase|pin|otp|numero|cuenta|verifica|contacto",
                plain,
            )
        ):
            return detail.get("guide_prefix", "") + question
    except (TimeoutError, ValueError, TypeError):
        pass
    return fallback
