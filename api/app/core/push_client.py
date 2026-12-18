"""Cliente Expo Push API — notificaciones push a dispositivos móviles.

Expo Push Service expone un endpoint HTTPS simple; no hace falta SDK.
Los receipts `DeviceNotRegistered` se devuelven para que el caller
desactive el token (dispositivo desinstaló la app).
"""

import logging

import httpx

log = logging.getLogger(__name__)

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"
_TIMEOUT = 8.0


async def send_push(
    tokens: list[str],
    title: str,
    body: str,
    data: dict | None = None,
) -> list[str]:
    """Envía una notificación a N tokens Expo. Devuelve los tokens
    que Expo reportó como `DeviceNotRegistered` para desactivarlos."""
    if not tokens:
        return []
    messages = [
        {
            "to": t,
            "title": title,
            "body": body,
            "sound": "default",
            "data": data or {},
        }
        for t in tokens
    ]
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as c:
            resp = await c.post(EXPO_PUSH_URL, json=messages)
            resp.raise_for_status()
            tickets = resp.json().get("data") or []
    except Exception as e:
        log.warning("expo push falló (%d tokens): %s", len(tokens), e)
        return []
    dead = []
    for ticket, token in zip(tickets, tokens, strict=False):
        details = (ticket.get("details") or {}).get("error")
        if ticket.get("status") == "error" and details == "DeviceNotRegistered":
            dead.append(token)
    return dead
