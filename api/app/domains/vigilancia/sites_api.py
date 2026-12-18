"""Sitios y onboarding ciudadano.

Extraído de router.py (split por dominio).
"""

import logging
import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import (
    require_user,
)
from app.core.device_auth import hash_device_key
from app.database import get_db
from app.domains.geo.service import reverse_district
from app.domains.vigilancia.helpers import (
    _geom_geojson,
    _point,
)
from app.domains.vigilancia.models import (
    Agent,
    Site,
    UserProfile,
)
from app.domains.vigilancia.schemas import (
    OnboardingIn,
    SiteIn,
    SiteUpdateIn,
)

log = logging.getLogger(__name__)

router = APIRouter()


@router.post("/sites/")
async def register_site(
    body: SiteIn,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    # Regla de producto (T69): un sitio sin ubicación ni distrito produce
    # cámaras e incidentes invisibles en el mapa policial. Se exige geom
    # O district_code (sitios municipales pueden cubrir todo un distrito).
    if (body.lat is None or body.lon is None) and not body.district_code:
        raise HTTPException(
            400,
            "se requiere ubicación (lat/lon) o district_code — "
            "sin ella las cámaras e incidentes no aparecen en el mapa",
        )
    district = body.district_code
    if not district and body.lat is not None and body.lon is not None:
        # El usuario marca el punto, no el ubigeo — point-in-polygon
        # deriva la jurisdicción; sin esto el sitio quedaba invisible
        # para la autoridad aun con municipal_opt_in.
        district = await reverse_district(db, body.lat, body.lon)
    site = Site(
        owner_user_id=str(claims["sub"]),
        name=body.name,
        type=body.type,
        geom=_point(body.lon, body.lat),
        district_code=district,
        municipal_opt_in=body.municipal_opt_in,
        municipal_opt_in_at=datetime.now(UTC) if body.municipal_opt_in else None,
        contact_phone=body.contact_phone,
    )
    db.add(site)
    await db.commit()
    return {"id": site.id, "name": site.name, "district_code": district}


@router.post("/onboarding/", status_code=201)
async def onboarding(
    body: OnboardingIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Alta "cámara primero" (lazy signup): cuenta + sitio + agente edge
    en una sola llamada pública.

    La cuenta queda pending_verification en identity — el device_key no
    depende del JWT, así el edge queda instalado y reportando desde
    antes de verificar el correo. Un 409 de identity (email ya existe)
    se propaga tal cual: el frontend ofrece login.
    """
    from app.core.ratelimit import allowed

    # Validar ubicación ANTES de crear la cuenta — un sitio inválido no
    # debe dejar un usuario huérfano en identity (misma regla T69).
    if (body.lat is None or body.lon is None) and not body.district_code:
        raise HTTPException(
            400,
            "se requiere ubicación (lat/lon) o district_code — "
            "sin ella las cámaras e incidentes no aparecen en el mapa",
        )
    ip = request.client.host if request.client else "unknown"
    if not await allowed(f"amasuia:rl:register:{ip}", limit=5, window_s=3600):
        raise HTTPException(429, "demasiados registros — intenta más tarde")

    from app.domains.auth.router import _call as _identity

    payload = {
        "email": body.email,
        "password": body.password,
        "product_slug": "amasuia",
    }
    if body.phone:
        payload["phone"] = body.phone
    user = await _identity("/auth/register", payload, ok=(201,))
    sub = str(user.get("id") or "")
    if not sub:
        raise HTTPException(502, "identity no devolvió el id de usuario")

    district = body.district_code
    if not district and body.lat is not None and body.lon is not None:
        district = await reverse_district(db, body.lat, body.lon)
    site = Site(
        owner_user_id=sub,
        name=body.site_name,
        type=body.site_type,
        geom=_point(body.lon, body.lat),
        district_code=district,
        municipal_opt_in=body.municipal_opt_in,
        municipal_opt_in_at=datetime.now(UTC) if body.municipal_opt_in else None,
        contact_phone=body.phone,
    )
    db.add(site)
    await db.flush()
    device_key = secrets.token_urlsafe(32)
    agent = Agent(
        site_id=site.id,
        kind=body.agent_kind,
        device_key_hash=hash_device_key(device_key),
        status="provisioning",
    )
    db.add(agent)
    # Espejo best-effort igual que en login — el JWT no trae email y
    # Perfil lo necesita desde el primer acceso.
    db.add(UserProfile(sub=sub, email=body.email, phone=body.phone))
    await db.commit()
    return {
        "site_id": site.id,
        "agent_id": agent.id,
        "device_key": device_key,
        "district_code": district,
        "pending_verification": True,
    }


@router.get("/sites/")
async def list_sites(
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> list[dict]:
    q = select(Site).where(Site.owner_user_id == str(claims["sub"]))
    rows = (await db.execute(q)).scalars().all()
    from app.domains.geo.service import attach_district_names

    return await attach_district_names(
        db,
        [
            {
                "id": s.id,
                "name": s.name,
                "type": s.type,
                "district_code": s.district_code,
                "municipal_opt_in": s.municipal_opt_in,
                "municipal_opt_in_at": s.municipal_opt_in_at.isoformat()
                if s.municipal_opt_in_at
                else None,
                "evidence_pubkey": s.evidence_pubkey,
                "location": _geom_geojson(s.geom),
            }
            for s in rows
        ],
    )


@router.patch("/sites/{site_id}/")
async def update_site(
    site_id: int,
    body: SiteUpdateIn,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Rename del sitio (el 'Casa X' que ve el owner) + teléfono de
    contacto. La geom se edita por el flujo de ubicación, no aquí."""
    site = await db.get(Site, site_id)
    if not site or site.owner_user_id != str(claims["sub"]):
        raise HTTPException(404, "sitio no encontrado")
    if body.name is not None:
        site.name = body.name.strip()
    if body.contact_phone is not None:
        site.contact_phone = body.contact_phone.strip() or None
    if body.evidence_pubkey is not None:
        # T34: pubkey X25519 del ciudadano — al setearla el edge cifra
        # la evidencia nueva; la nube solo ve ciphertext desde entonces.
        site.evidence_pubkey = body.evidence_pubkey.lower()
    await db.commit()
    return {
        "id": site.id,
        "name": site.name,
        "contact_phone": site.contact_phone,
        "evidence_pubkey": site.evidence_pubkey,
    }


@router.post("/sites/{site_id}/municipal-consent/")
async def municipal_consent(
    site_id: int,
    body: dict | None = None,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Doble opt-in N6: el propietario confirma/revoca la federación
    municipal. El timestamp es la prueba del consentimiento explícito."""
    site = await db.get(Site, site_id)
    if not site or site.owner_user_id != str(claims["sub"]):
        raise HTTPException(404, "sitio no encontrado")
    consent = bool((body or {}).get("consent"))
    site.municipal_opt_in = consent
    site.municipal_opt_in_at = datetime.now(UTC) if consent else None
    await db.commit()
    return {
        "site_id": site.id,
        "municipal_opt_in": site.municipal_opt_in,
        "municipal_opt_in_at": site.municipal_opt_in_at.isoformat()
        if site.municipal_opt_in_at
        else None,
    }
