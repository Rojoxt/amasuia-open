"""Rate limiting por clave Redis (ventana fija, fail-open).

Patrón fen-api: si Redis cae se permite el request — la disponibilidad
pesa más que el riesgo de spam transitorio; cada llamada queda logueada.
"""

import logging

from app.core.cache import get_redis

log = logging.getLogger(__name__)


async def allowed(key: str, limit: int, window_s: int, strict: bool = False) -> bool:
    """Registra un hit en `key`. True si está dentro del límite.

    Nombre `allowed` (no `hit`): la semántica "True = permitido" ya
    causó una inversión en call sites — el nombre lo deja explícito.

    strict=True → fail-closed si Redis cae: para límites que son
    salvaguarda ética/legal y no de performance (anti-acoso de la
    búsqueda vecinal retro). Lo demás sigue fail-open por
    disponibilidad — un Redis caído no debe tumbar la red."""
    try:
        r = get_redis()
        n = await r.incr(key)
        if n == 1:
            await r.expire(key, window_s)
        return n <= limit
    except Exception as e:
        if strict:
            log.error("rate_limit strict %s falló (bloqueando): %s", key, e)
            return False
        log.warning("rate_limit %s falló (permitiendo): %s", key, e)
        return True
