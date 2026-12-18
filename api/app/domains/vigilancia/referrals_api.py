"""Referidos ciudadano (R44): código/link, invitaciones WhatsApp y
rewards — proxy M2M a referrals-service (Tectopia). Fail-soft: sin
servicio configurado responde `enabled:false`."""

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.auth import require_user
from app.core.ratelimit import allowed
from app.core.referrals_client import get_referrals_client

log = logging.getLogger(__name__)
router = APIRouter()

INVITE_DAILY_LIMIT = 10
INVITE_WINDOW_S = 86400


def _subject_ref(sub: str) -> str:
    """subject_ref del servicio: UUID directo o `ext:<ref>`."""
    try:
        uuid.UUID(str(sub))
        return str(sub)
    except (ValueError, AttributeError):
        return f"ext:{sub}"


@router.get("/me/referrals/")
async def my_referrals(
    claims: dict = Depends(require_user),
    client=Depends(get_referrals_client),
):
    if not client.enabled:
        return {"enabled": False}
    sub = str(claims["sub"])
    ref = _subject_ref(sub)
    try:
        code = await client.get_or_create_code(ref)
        stats = await client.subject_referrals(ref)
        rewards = await client.subject_rewards(ref)
    except Exception as e:
        log.debug("referrals-service no accesible: %s", e)
        return {"enabled": False}
    items = stats.get("items") if isinstance(stats, dict) else stats
    ritems = rewards.get("items") if isinstance(rewards, dict) else rewards
    code_str = (code or {}).get("code") if isinstance(code, dict) else None
    return {
        "enabled": True,
        "code": code_str,
        "link": f"https://amasuia.app/r/{code_str}" if code_str else None,
        "stats": {
            "invited": len(items or []),
            "rewards": len(ritems or []),
        },
    }


class InviteIn(BaseModel):
    channel: str = Field(default="whatsapp", pattern="^(whatsapp|sms|email)$")
    contacts: list[str] = Field(min_length=1, max_length=20)


@router.post("/me/referrals/invites/", status_code=201)
async def create_invites(
    body: InviteIn,
    request: Request,
    claims: dict = Depends(require_user),
    client=Depends(get_referrals_client),
):
    if not client.enabled:
        raise HTTPException(503, "referidos no disponible")
    sub = str(claims["sub"])
    # Rate limit propio además de los del servicio.
    ip = request.client.host if request.client else "unknown"
    if not await allowed(
        f"amasuia:rl:refinv:{sub}:{ip}",
        limit=INVITE_DAILY_LIMIT,
        window_s=INVITE_WINDOW_S,
    ):
        raise HTTPException(429, "límite diario de invitaciones alcanzado")
    contacts = [c.strip() for c in body.contacts if c.strip()]
    if not contacts:
        raise HTTPException(422, "contactos vacíos")
    try:
        result = await client.create_invites(
            _subject_ref(sub), body.channel, contacts
        )
    except Exception as e:
        log.debug("referrals invites falló: %s", e)
        raise HTTPException(502, "no se pudieron enviar las invitaciones") from e
    return {"status": "created", "result": result}


@router.get("/me/referrals/rewards/")
async def my_rewards(
    claims: dict = Depends(require_user),
    client=Depends(get_referrals_client),
):
    if not client.enabled:
        return {"enabled": False, "items": []}
    try:
        rewards = await client.subject_rewards(_subject_ref(str(claims["sub"])))
    except Exception as e:
        log.debug("referrals rewards falló: %s", e)
        return {"enabled": False, "items": []}
    items = rewards.get("items") if isinstance(rewards, dict) else rewards
    return {"enabled": True, "items": items or []}
