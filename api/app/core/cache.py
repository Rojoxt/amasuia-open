"""Redis: pub/sub realtime, dedup de eventos y cache ligero."""

import logging

import redis.asyncio as aioredis

from app.config import settings

log = logging.getLogger(__name__)
_pool: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    global _pool
    if _pool is None:
        _pool = aioredis.from_url(settings.redis_url, decode_responses=True)
    return _pool


async def cache_get(key: str) -> str | None:
    try:
        return await get_redis().get(key)
    except Exception:
        return None  # cache opcional: falla silenciosa


async def cache_set(key: str, value: str, ttl: int = 300) -> None:
    try:
        await get_redis().set(key, value, ex=ttl)
    except Exception as e:
        log.debug("cache_set: %s", e)


async def dedup_once(key: str, ttl: int = 60) -> bool:
    """True si la key era nueva (SET NX). False = duplicado."""
    try:
        return bool(await get_redis().set(key, "1", ex=ttl, nx=True))
    except Exception:
        return True  # fail-open: ante caída de redis no perder eventos


async def dedup_seen(key: str) -> bool:
    """True si la key ya fue marcada — solo lectura, no marca.

    En ingest la marca va post-commit: marcar antes de la transacción
    dejaba eventos perdidos cuando el savepoint fallaba — el reintento
    recibía `deduped` y el edge hacía ack de un evento jamás grabado."""
    try:
        return bool(await get_redis().exists(key))
    except Exception:
        return False  # fail-open igual que dedup_once


async def dedup_mark(key: str, ttl: int = 60) -> None:
    """Marca una key de dedup post-commit."""
    try:
        await get_redis().set(key, "1", ex=ttl)
    except Exception as e:
        log.debug("dedup_mark: %s", e)
