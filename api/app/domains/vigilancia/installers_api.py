"""Portal de instaladores certificados (T24).

Alta de técnicos → vínculo instalador↔sitio → comisiones residuales
por cuenta activa (COMERCIAL.md: S/3-5/cam/mes; config
`installer_commission_cents`).

- `nearby/` es la fuente de la escalación geográfica de T41: el
  asistente de instalación deriva a técnicos certificados cercanos.
- Las comisiones se materializan idempotente por período YYYY-MM al
  consultar `/me/commissions/` — no hay job mensual que pueda
  perderse; el residual corre mientras el sitio tenga ≥1 agente
  online/degraded.
"""

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from geoalchemy2 import Geography
from geoalchemy2.elements import WKTElement
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.auth import require_user
from app.database import get_db
from app.domains.vigilancia.helpers import _point
from app.domains.vigilancia.models import (
    Agent,
    CommissionEntry,
    InstallerProfile,
    InstallerSite,
    Site,
)

log = logging.getLogger(__name__)
router = APIRouter()

MAX_NEARBY_KM = 200


class InstallerRegisterIn(BaseModel):
    business_name: str = Field(min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=30)
    lat: float | None = None
    lon: float | None = None
    radius_km: int = Field(default=15, ge=1, le=MAX_NEARBY_KM)


class InstallationIn(BaseModel):
    site_id: int


def _profile_out(p: InstallerProfile, extra: dict | None = None) -> dict:
    out = {
        "id": p.id,
        "business_name": p.business_name,
        "phone": p.phone,
        "service_radius_km": p.service_radius_km,
        "status": p.status,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }
    if extra:
        out.update(extra)
    return out


async def _my_profile(db: AsyncSession, sub: str) -> InstallerProfile:
    row = (
        await db.execute(
            select(InstallerProfile).where(InstallerProfile.sub == sub)
        )
    ).scalar_one_or_none()
    if not row:
        raise HTTPException(404, "no eres instalador registrado")
    return row


@router.post("/installers/register/", status_code=201)
async def register_installer(
    body: InstallerRegisterIn,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Alta/actualización del perfil de instalador (idempotente por sub)."""
    sub = str(claims["sub"])
    profile = (
        await db.execute(
            select(InstallerProfile).where(InstallerProfile.sub == sub)
        )
    ).scalar_one_or_none()
    geom = _point(body.lon, body.lat)
    if profile is None:
        profile = InstallerProfile(
            sub=sub,
            business_name=body.business_name,
            phone=body.phone,
            service_geom=geom,
            service_radius_km=body.radius_km,
        )
        db.add(profile)
    else:
        profile.business_name = body.business_name
        profile.phone = body.phone
        profile.service_geom = geom
        profile.service_radius_km = body.radius_km
    await db.commit()
    return _profile_out(profile)


@router.get("/installers/me/")
async def my_installer_profile(
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    profile = await _my_profile(db, str(claims["sub"]))
    sites_count = (
        await db.execute(
            select(func.count())
            .select_from(InstallerSite)
            .where(InstallerSite.installer_id == profile.id)
        )
    ).scalar_one()
    return _profile_out(
        profile,
        {"sites_installed": sites_count},
    )


@router.get("/installers/nearby/")
async def nearby_installers(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    radius_km: float = Query(default=25, ge=0.5, le=MAX_NEARBY_KM),
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Instaladores activos cuya zona de servicio cubre el punto —
    alimenta la escalación geográfica de T41 (derivación a humano)."""
    point = WKTElement(f"POINT({lon} {lat})", srid=4326)
    radius_m = radius_km * 1000
    rows = (
        await db.execute(
            select(
                InstallerProfile,
                func.ST_Distance(
                    InstallerProfile.service_geom.cast(Geography), point
                ).label("dist"),
            )
            .where(
                InstallerProfile.status == "active",
                InstallerProfile.service_geom.isnot(None),
                func.ST_DWithin(
                    InstallerProfile.service_geom.cast(Geography),
                    point,
                    radius_m,
                ),
            )
            .order_by("dist")
            .limit(20)
        )
    ).all()
    return {
        "items": [
            {
                **_profile_out(p),
                "distance_m": int(d),
                "covers_point": d <= p.service_radius_km * 1000,
            }
            for p, d in rows
        ],
        "center": {"lat": lat, "lon": lon},
        "radius_km": radius_km,
    }


async def _site_is_active(db: AsyncSession, site_id: int) -> bool:
    """Cuenta activa = sitio con ≥1 agente edge online/degraded."""
    row = (
        await db.execute(
            select(func.count())
            .select_from(Agent)
            .where(
                Agent.site_id == site_id,
                Agent.status.in_(["online", "degraded"]),
            )
        )
    ).scalar_one()
    return row > 0


async def _materialize_commissions(
    db: AsyncSession, installer_id: int, period: str
) -> None:
    """Crea las filas del período para sitios activos que aún no
    tengan entrada — idempotente por el unique (installer,site,period)."""
    links = (
        await db.execute(
            select(InstallerSite.site_id).where(
                InstallerSite.installer_id == installer_id
            )
        )
    ).scalars().all()
    amount = settings.installer_commission_cents
    from sqlalchemy.dialects.postgresql import insert as pg_insert

    for site_id in links:
        if not await _site_is_active(db, site_id):
            continue
        # ON CONFLICT DO NOTHING — atómico: dos requests concurrentes
        # no pueden duplicar la comisión ni romper con IntegrityError.
        await db.execute(
            pg_insert(CommissionEntry)
            .values(
                installer_id=installer_id,
                site_id=site_id,
                period=period,
                amount_cents=amount,
            )
            .on_conflict_do_nothing(
                index_elements=["installer_id", "site_id", "period"]
            )
        )


@router.post("/installers/installations/", status_code=201)
async def link_installation(
    body: InstallationIn,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Vincula un sitio al instalador autenticado. 409 si el sitio ya
    tiene titular — las comisiones no se reparten en v1."""
    profile = await _my_profile(db, str(claims["sub"]))
    if profile.status != "active":
        raise HTTPException(403, "perfil de instalador suspendido")
    site = await db.get(Site, body.site_id)
    if not site:
        raise HTTPException(404, "sitio no encontrado")
    existing = (
        await db.execute(
            select(InstallerSite).where(InstallerSite.site_id == body.site_id)
        )
    ).scalar_one_or_none()
    if existing:
        if existing.installer_id == profile.id:
            return {"id": existing.id, "site_id": site.id, "already": True}
        raise HTTPException(409, "el sitio ya tiene instalador titular")
    link = InstallerSite(installer_id=profile.id, site_id=site.id)
    db.add(link)
    await db.commit()
    return {"id": link.id, "site_id": site.id, "site_name": site.name}


@router.delete("/installers/installations/{link_id}/", status_code=204)
async def unlink_installation(
    link_id: int,
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> None:
    profile = await _my_profile(db, str(claims["sub"]))
    link = await db.get(InstallerSite, link_id)
    if not link or link.installer_id != profile.id:
        raise HTTPException(404, "instalación no encontrada")
    await db.delete(link)
    await db.commit()


@router.get("/installers/me/installations/")
async def my_installations(
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    profile = await _my_profile(db, str(claims["sub"]))
    rows = (
        await db.execute(
            select(InstallerSite, Site)
            .join(Site, InstallerSite.site_id == Site.id)
            .where(InstallerSite.installer_id == profile.id)
            .order_by(InstallerSite.created_at.desc())
        )
    ).all()
    return {
        "items": [
            {
                "id": link.id,
                "site_id": site.id,
                "site_name": site.name,
                "site_type": site.type,
                "active": await _site_is_active(db, site.id),
                "linked_at": link.created_at.isoformat(),
            }
            for link, site in rows
        ]
    }


@router.get("/installers/me/commissions/")
async def my_commissions(
    db: AsyncSession = Depends(get_db),
    claims: dict = Depends(require_user),
) -> dict:
    """Ledger del instalador. Materializa el período en curso antes
    de responder — un sitio que deja de estar activo no genera
    entrada nueva pero conserva las ya acumuladas."""
    profile = await _my_profile(db, str(claims["sub"]))
    period = datetime.now(UTC).strftime("%Y-%m")
    await _materialize_commissions(db, profile.id, period)
    await db.commit()
    rows = (
        await db.execute(
            select(CommissionEntry, Site)
            .join(Site, CommissionEntry.site_id == Site.id)
            .where(CommissionEntry.installer_id == profile.id)
            .order_by(CommissionEntry.period.desc(), CommissionEntry.id.desc())
        )
    ).all()
    total = sum(c.amount_cents for c, _ in rows if c.status == "accrued")
    return {
        "period": period,
        "commission_cents_per_site": settings.installer_commission_cents,
        "accrued_cents": total,
        "items": [
            {
                "id": c.id,
                "period": c.period,
                "site_id": site.id,
                "site_name": site.name,
                "amount_cents": c.amount_cents,
                "status": c.status,
            }
            for c, site in rows
        ],
    }
