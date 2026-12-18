"""allowed(): fail-open por disponibilidad, fail-closed en modo strict."""

import pytest

from app.core import ratelimit
from app.core.ratelimit import allowed


@pytest.fixture
def redis_roto(monkeypatch):
    def _boom():
        raise ConnectionError("redis caído")

    monkeypatch.setattr(ratelimit, "get_redis", _boom)


async def test_failopen_permite_si_redis_cae(redis_roto):
    """Sin strict la disponibilidad manda: se permite y loguea."""
    assert await allowed("k:test:open", limit=3, window_s=60) is True


async def test_strict_bloquea_si_redis_cae(redis_roto):
    """strict=True es para salvaguardas éticas/legales (anti-acoso
    retro): si no se puede verificar el límite, no se permite."""
    assert await allowed("k:test:strict", limit=3, window_s=60, strict=True) is False
