"""Cola de procesamiento de media (T60).

Redis Streams `amasuia:mediaq` como transporte; la tabla `media_jobs`
es la fuente de verdad del estado. El enqueue es idempotente por
(event_id, kind, model_version): un mismo clip+versión nunca se
procesa dos veces aunque el edge reintente la subida.
"""

import logging
import os

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import get_redis
from app.domains.vigilancia.models import MediaJob

log = logging.getLogger(__name__)

STREAM = "amasuia:mediaq"
GROUP = "media-workers"
MAX_ATTEMPTS = 3
# T67 backpressure: si la cola pendiente supera el umbral, se
# descartan jobs nuevos (contados en amasuia:mediaq:dropped) en
# lugar de crecer sin límite — el clip original no se pierde,
# solo se omite el procesamiento derivado.
MAX_PENDING = int(os.environ.get("MEDIAQ_MAX_PENDING", "500"))


async def enqueue(
    db: AsyncSession, event_id: int, kind: str, model_version: str = "-"
) -> int | None:
    """Crea el job si no existe y lo publica al stream. Devuelve job_id
    nuevo, o None si ya existía (idempotencia) o hay backpressure."""
    pending = await db.scalar(
        select(func.count(MediaJob.id)).where(
            MediaJob.status.in_(("queued", "running"))
        )
    )
    if (pending or 0) >= MAX_PENDING:
        log.warning(
            "mediaq backpressure: %s pendientes >= %s — "
            "job %s/%s descartado",
            pending, MAX_PENDING, event_id, kind,
        )
        try:
            await get_redis().incr("amasuia:mediaq:dropped")
        except Exception as e:
            log.debug("enqueue: %s", e)
        return None
    stmt = (
        pg_insert(MediaJob)
        .values(event_id=event_id, kind=kind, model_version=model_version)
        .on_conflict_do_nothing(constraint="uq_media_job")
        .returning(MediaJob.id)
    )
    job_id = (await db.execute(stmt)).scalar_one_or_none()
    if job_id is None:
        return None
    await db.commit()
    try:
        await get_redis().xadd(
            STREAM, {"job_id": str(job_id)}, maxlen=10000, approximate=True
        )
    except Exception as e:
        # El job queda en la tabla — un sweeper puede republicar; el
        # procesamiento no depende del stream para no perder trabajo.
        log.warning("mediaq xadd falló para job %s: %s", job_id, e)
    return job_id


async def ensure_group() -> None:
    try:
        await get_redis().xgroup_create(STREAM, GROUP, id="0", mkstream=True)
    except Exception as e:
        if "BUSYGROUP" not in str(e):
            raise
