"""Builder canónico de headers tenant ADR-0004 (spec GEO-IA §D Fase A).

Antes de este módulo había 5 copias del mismo bloque (comms_client,
reniec_client, referrals_client, chat_api, comms_api) y X-User-ID solo
se emitía en 2 — el tenant context quedaba incompleto según por dónde
entrara la llamada. Una sola función garantiza:

- X-Organization-ID / X-Product-ID siempre desde settings
- X-Request-ID generado por request si el caller no trae uno propio
  (algunos flujos lo derivan del session_id para correlación end-to-end)
- X-User-ID opcional: el usuario final en cuyo nombre se opera
  (ciudadano autenticado, `wa:<phone>` en inbound WhatsApp, owner del
  edge…). En llamadas M2M puras sin usuario (OTP de signup) se omite.
"""

import uuid

from app.config import settings


def tenant_headers(
    *,
    api_key: str | None = None,
    user_id: str | None = None,
    request_id: str | None = None,
    extra: dict | None = None,
) -> dict:
    h = {
        "X-Organization-ID": settings.tectopia_org_id,
        "X-Product-ID": settings.tectopia_product_id,
        "X-Request-ID": request_id or str(uuid.uuid4()),
    }
    if user_id:
        h["X-User-ID"] = user_id
    if api_key:
        h["X-API-Key"] = api_key
    if extra:
        h.update(extra)
    return h
