"""Router /vigilancia/geo — catálogo UBIGEO y reverse-geocode.

Público: el wizard de onboarding (/conectar-camara) corre sin sesión
y necesita sugerir el distrito al marcar el punto en el mapa. El
catálogo no contiene PII — es el directorio INEI publicado.

Diseñado para migrarse a identity-service intacto (ver docstring del
paquete): los clientes consumen la misma shape en otra base URL.
"""

import logging
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.domains.geo import service
from app.domains.geo.models import GeoUnit

log = logging.getLogger(__name__)

router = APIRouter(prefix="/vigilancia/geo", tags=["geo"])

# Throttle barato por IP — el catálogo es público pero no infinito.
_rl: dict[str, list[float]] = {}
_RL_LIMIT, _RL_WIN = 120, 60.0


def _rate_limited(request: Request) -> None:
    ip = request.client.host if request.client else "?"
    now = time.monotonic()
    hits = [t for t in _rl.get(ip, []) if now - t < _RL_WIN]
    if len(hits) >= _RL_LIMIT:
        raise HTTPException(429, "demasiadas consultas geo")
    hits.append(now)
    _rl[ip] = hits


def _unit_out(u: GeoUnit, names: dict) -> dict:
    return {
        "code": u.code,
        "name": u.name,
        "level": u.level,
        "parent_code": u.parent_code,
        "label": service._label_for(names, u.code),
    }


@router.get("/units/")
async def list_units(
    request: Request,
    level: int | None = Query(None, ge=1, le=3),
    parent: str | None = Query(None, max_length=6),
    q: str | None = Query(None, max_length=80),
    limit: int = Query(50, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Catálogo por nivel/jerarquía o búsqueda por nombre — alimenta
    selects en cascada (dep→prov→dist) y autocompletado."""
    _rate_limited(request)
    stmt = select(GeoUnit)
    if level:
        stmt = stmt.where(GeoUnit.level == level)
    if parent:
        stmt = stmt.where(GeoUnit.parent_code == parent)
    if q:
        needle = q.strip()
        stmt = stmt.where(
            or_(
                GeoUnit.name.ilike(f"%{needle}%"),
                GeoUnit.code.startswith(needle),
            )
        )
    rows = (await db.execute(stmt.order_by(GeoUnit.name).limit(limit))).scalars().all()
    names = await service._load_names(db)
    return [_unit_out(u, names) for u in rows]


@router.get("/reverse/")
async def reverse_geocode(
    request: Request,
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Punto → ubigeo del distrito contenedor (point-in-polygon).

    La web lo usa para *sugerir* el distrito al marcar el sitio en el
    mapa y el backend lo aplica al crear sitios sin district_code —
    sin esto un sitio nuevo quedaba fuera de toda jurisdicción."""
    _rate_limited(request)
    code = await service.reverse_district(db, lat, lon)
    if not code:
        return {
            "district_code": None,
            "matched": False,
            "detail": "punto fuera de todo distrito del catálogo",
        }
    detail = await service.district_detail(db, code)
    return {"district_code": code, "matched": True, **(detail or {})}


@router.get("/units/{code}/")
async def unit_detail(code: str, db: AsyncSession = Depends(get_db)) -> dict:
    """Ficha completa de un ubigeo: '150137' → Miraflores, Lima, Lima."""
    detail = await service.district_detail(db, code)
    if not detail:
        raise HTTPException(404, "ubigeo no encontrado")
    return detail
