"""Auth de edge agents: X-Ingest-Key + X-Device-Key por sitio.

El canal solo se abre con el INGEST_API_KEY global; el agente se autentica
con su device_key (hash guardado en `agents.device_key_hash`).
"""

import hashlib
import hmac
from datetime import UTC, datetime

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.domains.vigilancia.models import Agent


def hash_device_key(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


async def require_ingest(request: Request) -> None:
    key = request.headers.get("X-Ingest-Key", "")
    expected = settings.ingest_api_key
    if not expected or not hmac.compare_digest(key, expected):
        raise HTTPException(status_code=401, detail="ingest key inválida")


async def get_agent(request: Request, db: AsyncSession = Depends(get_db)) -> Agent:
    """Agente autenticado por device_key (X-Device-Key).

    Rotación con gracia: una key pendiente (pairing generado, pareo aún
    no completado) autentica igual que la activa; el primer uso exitoso
    de la nueva la promueve y retira la anterior. Mientras tanto la key
    vieja sigue viva — generar el código sin usarlo no desconecta al
    edge (M-fix UX)."""
    await require_ingest(request)
    raw = request.headers.get("X-Device-Key", "")
    if not raw:
        raise HTTPException(401, "X-Device-Key faltante")
    digest = hash_device_key(raw)
    row = await db.execute(select(Agent).where(Agent.device_key_hash == digest))
    agent = row.scalar_one_or_none()
    if agent is None:
        row = await db.execute(
            select(Agent).where(Agent.pending_device_key_hash == digest)
        )
        agent = row.scalar_one_or_none()
        if agent is not None:
            # Promoción: la nueva key se usó por primera vez — queda
            # activa y la anterior muere aquí mismo. La retirada se
            # preserva: es la huella para detectar edges con pairing
            # obsoleto (401-loop) desde el watchdog.
            agent.retired_device_key_hash = agent.device_key_hash
            agent.device_key_hash = digest
            agent.pending_device_key_hash = None
            await db.commit()
    if agent is None:
        # ¿La key presentada es la recién retirada de algún agente?
        # Entonces no es un atacante ni ruido — es un edge con
        # pairing.json obsoleto pidiendo re-pareo a gritos. Se marca
        # para el watchdog sin filtrar nada al cliente (401 uniforme).
        row = await db.execute(
            select(Agent).where(Agent.retired_device_key_hash == digest)
        )
        stale = row.scalar_one_or_none()
        if stale is not None:
            stale.stale_key_seen_at = datetime.now(UTC)
            await db.commit()
        raise HTTPException(401, "device key desconocida")
    # Decommission manda sobre el status — un edge dado de baja no
    # puede ingerir aunque su último estado no haya quedado 'offline'.
    if agent.decommissioned_at is not None:
        raise HTTPException(403, "agent dado de baja")
    return agent
