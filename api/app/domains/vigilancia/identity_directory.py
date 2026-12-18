"""Directorio RBAC best-effort contra identity-service.

Roles y membresías de organización viven en identity — aquí solo se
consultan para enriquecer las consolas staff (cola de verificaciones,
directorio de usuarios). Si identity no responde o falta la admin key,
devolvemos {} y la UI muestra el usuario sin rol — nunca bloquea.
"""

import logging
import time

import httpx

from app.config import settings

log = logging.getLogger(__name__)

_TIMEOUT = 5.0
_TTL = 120.0
_MAX_PAGES = 10

_cache: tuple[float, dict[str, list[dict]]] | None = None


async def fetch_user_orgs() -> dict[str, list[dict]]:
    """Mapa identity_user_id → [{org, role, products}].

    Pagina `GET /admin/users/overview` (max 100/página) hasta agotar
    resultados o el tope de páginas. Cache en memoria de 120s — las
    consolas recargan por filtro y no hace falta golpear identity
    en cada refresh.
    """
    global _cache
    if _cache and time.monotonic() - _cache[0] < _TTL:
        return _cache[1]
    if not settings.identity_admin_api_key:
        return {}

    base = f"{settings.identity_service_url.rstrip('/')}/api/v1/admin/users/overview"
    headers = {"X-Admin-Key": settings.identity_admin_api_key}
    out: dict[str, list[dict]] = {}
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as c:
            for page in range(1, _MAX_PAGES + 1):
                resp = await c.get(
                    base, params={"page": page, "limit": 100}, headers=headers
                )
                if resp.status_code != 200:
                    log.warning(
                        "admin/users/overview HTTP %s: %s",
                        resp.status_code,
                        resp.text[:200],
                    )
                    break
                items = resp.json().get("data") or []
                for it in items:
                    uid = it.get("id")
                    if not uid:
                        continue
                    out[uid] = [
                        {
                            "org": o.get("name"),
                            "role": o.get("role"),
                            "products": o.get("allowed_products") or [],
                        }
                        for o in it.get("organizations") or []
                    ]
                if len(items) < 100:
                    break
    except (httpx.HTTPError, ValueError) as e:
        log.warning("admin/users/overview no disponible: %s", e)
        return _cache[1] if _cache else {}

    _cache = (time.monotonic(), out)
    return out
