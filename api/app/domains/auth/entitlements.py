"""Grant del producto `amasuia` en identity-service (M2M).

Identity emite el claim `products` en el JWT; los usuarios creados
antes de que existiera el claim (o por flujos que no pasaron
product_slug) lo reciben vía POST /api/v1/products/grant, protegido
por `X-Admin-Key` (la misma ADMIN_API_KEY de sus /admin/*).

Best-effort: un fallo del grant nunca rompe el request del usuario —
el próximo login/session reintenta. El gate REQUIRE_PRODUCT_CLAIM
sí es fail-closed y solo se prende cuando esto ya cubrió la base.
"""

import logging

import httpx

from app.config import settings

log = logging.getLogger(__name__)

_TIMEOUT = 5.0


async def grant_amasuia_product(
    user_id: str | None = None, email: str | None = None
) -> bool:
    """Otorga el producto amasuia al usuario en identity-service.

    Devuelve True si el grant quedó (granted/already_granted); False
    si está deshabilitado o falló (log warning, nunca lanza).
    """
    if not settings.identity_admin_api_key:
        return False
    body: dict = {"product_slug": "amasuia"}
    if user_id:
        body["user_id"] = user_id
    elif email:
        body["email"] = email
    else:
        return False
    url = f"{settings.identity_service_url.rstrip('/')}/api/v1/products/grant"
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as c:
            resp = await c.post(
                url, json=body, headers={"X-Admin-Key": settings.identity_admin_api_key}
            )
    except httpx.HTTPError as e:
        log.warning("products/grant no disponible: %s", e)
        return False
    if resp.status_code in (200, 201):
        return True
    log.warning("products/grant HTTP %s: %s", resp.status_code, resp.text[:200])
    return False
