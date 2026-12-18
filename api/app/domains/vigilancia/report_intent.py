"""Respuestas verificables compartidas por el portal y WhatsApp."""

import re
import unicodedata
from datetime import timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from app.domains.vigilancia.models import Camera

PIN = "Comparte el pin del lugar en el chat. No hace falta escribir coordenadas."
PET = (
    "Podemos solicitar una búsqueda en cámaras participantes. "
    "Los resultados son posibles coincidencias, sin confirmar identidad."
)


def normalized(text):
    return "".join(
        c
        for c in unicodedata.normalize("NFD", text.casefold())
        if not unicodedata.combining(c)
    )


def pet_followup(text):
    return bool(
        re.search(
            r"\b(?:camaras?|buscar|anoche|ayer|calle|avenida|gat(?:it)?[oa]|"
            r"perr(?:it)?[oa]|ubicacion|pin)\b",
            normalized(text),
        )
    )


def missing_pet(text):
    s = normalized(text)
    if not re.search(
        r"\b(?:perdi|se (?:(?:me|nos) )?(?:perdio|extravio)"
        r"|desaparecio|no encuentro|extravie|perdid[oa]|extraviad[oa])\b",
        s,
    ):
        return None
    if re.search(r"\bgat(?:it)?[oa]s?\b", s):
        return "cat"
    if re.search(r"\b(?:perr(?:it)?|cachorr)[oa]s?\b", s):
        return "dog"
    return None


def proposed_window(text, now):
    s = normalized(text.strip().split("\n")[-1])
    m = re.search(
        r"\b(?:anoche|ayer)\b.{0,40}?"
        r"\b(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*"
        r"(?:([ap])\.?\s*m\b|de la (mañana|manana|tarde|noche)\b)",
        s,
    )
    if not m:
        return None
    hour = int(m[1]) % 12 + (12 if m[3] == "p" or m[4] in {"tarde", "noche"} else 0)
    at = (now.astimezone(ZoneInfo("America/Lima")) - timedelta(days=1)).replace(
        hour=hour, minute=int(m[2] or 0), second=0, microsecond=0
    )
    pad = timedelta(minutes=15)
    return f"{at - pad:%Y-%m-%d %H:%M} {at + pad:%Y-%m-%d %H:%M}"


async def information(db, text):
    s = normalized(text).strip(" ¿¡!?.")
    if re.fullmatch(
        r"(?:dime,? )?cuantas camaras (?:tienen|hay|tiene amasuia)"
        r"(?: (?:conectadas|activas|en (?:la red|amasuia)|en total))*",
        s,
    ):
        count = await db.scalar(
            select(func.count()).select_from(Camera).where(Camera.status == "active")
        )
        return (
            f"La red de AmasuIA registra {count} cámaras activas. "
            "Ese estado no verifica la señal en vivo ni la cobertura en tu zona."
        )
    if re.fullmatch(
        r"(?:dime,? )?(?:como funciona|que es) (?:el )?"
        r"(?:cifrado )?e2e(?: en amasuia)?",
        s,
    ):
        return (
            "La evidencia se cifra en origen. La nube guarda datos cifrados "
            "y solo los destinatarios con la clave correspondiente pueden abrirlos. "
            "Esto no cubre el texto del chat."
        )
    return None
