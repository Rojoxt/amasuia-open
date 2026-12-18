"""Normaliza la voz sintetizada antes de enviarla a WhatsApp."""

import asyncio
import secrets
import subprocess
from urllib.parse import urlsplit

import httpx

from app.config import settings
from app.core.cache import get_redis
from app.domains.vigilancia.draft_pdf import TTL, cache_key, cipher


def encode(data):
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError("WAV inválido")
    return subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-protocol_whitelist",
            "pipe",
            "-f",
            "wav",
            "-i",
            "pipe:0",
            "-t",
            "120",
            "-ac",
            "1",
            "-ar",
            "24000",
            "-codec:a",
            "libmp3lame",
            "-b:a",
            "64k",
            "-f",
            "mp3",
            "pipe:1",
        ],
        input=data,
        capture_output=True,
        check=True,
        timeout=10,
    ).stdout


async def publish(data):
    base = settings.public_api_url.rstrip("/")
    if not base.startswith("https://"):
        raise ValueError("Falta URL pública segura")
    mp3 = await asyncio.to_thread(encode, data)
    if len(mp3) < 256:
        raise ValueError("Audio vacío")
    token = secrets.token_hex(32)
    await get_redis().set(
        "voice:" + cache_key(token), cipher(token).encrypt(mp3).decode(), ex=TTL
    )
    return f"{base}/vigilancia/comms/voice.mp3?token={token}"


async def whatsapp_mp3(url):
    parts = urlsplit(url)
    if parts.scheme != "https" or not (parts.hostname or "").endswith(".amazonaws.com"):
        raise ValueError("Origen de voz no permitido")
    async with httpx.AsyncClient(timeout=12) as client:
        async with client.stream("GET", url) as response:
            response.raise_for_status()
            data = bytearray()
            async for chunk in response.aiter_bytes():
                data.extend(chunk)
                if len(data) > 8000000:
                    raise ValueError("Audio demasiado grande")
    if data.startswith(b"ID3") or (
        len(data) > 2 and data[0] == 255 and data[1] & 224 == 224
    ):
        return url
    return await publish(bytes(data))
