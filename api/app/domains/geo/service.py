"""Servicio del catálogo geo: reverse-geocode y resolución de nombres.

El catálogo es estático (~2k filas INEI) — se cachea en proceso con TTL
para que adjuntar `district_name` a respuestas no cueste una query por
ítem ni fuerce joins en los serializadores existentes.
"""

import logging
import time

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.geo.models import GeoDistrict, GeoUnit

log = logging.getLogger(__name__)

# Cache {code: (name, level, parent_code)} — se recarga tras TTL o si
# llega vacío (permite que un seed posterior sea visible sin restart).
_CACHE_TTL_S = 3600
_names: dict[str, tuple[str, int, str | None]] = {}
_loaded_at = 0.0


async def _load_names(db: AsyncSession) -> dict:
    global _names, _loaded_at
    if _names and (time.monotonic() - _loaded_at) < _CACHE_TTL_S:
        return _names
    rows = (await db.execute(select(GeoUnit))).scalars().all()
    if rows:
        _names = {u.code: (u.name, u.level, u.parent_code) for u in rows}
        _loaded_at = time.monotonic()
    return _names


def invalidate_geo_cache() -> None:
    """Tras un seed/actualización del catálogo — el TTL de 1h también
    lo cubre, pero el seed debe verse al instante (tests y ops)."""
    global _loaded_at
    _loaded_at = 0.0


def _label_for(names: dict, code: str | None) -> str | None:
    """'Miraflores, Lima, Lima' — sube la jerarquía hasta nivel 1."""
    if not code or code not in names:
        return None
    parts = [names[code][0]]
    parent = names[code][2]
    seen = {code}
    while parent and parent in names and parent not in seen:
        seen.add(parent)
        parts.append(names[parent][0])
        parent = names[parent][2]
    return ", ".join(parts)


async def label_of(db: AsyncSession, code: str | None) -> str | None:
    """Nombre completo de un ubigeo: 'Miraflores, Lima, Lima'."""
    if not code:
        return None
    names = await _load_names(db)
    return _label_for(names, code)


async def attach_district_names(db: AsyncSession, items: list[dict]) -> list[dict]:
    """Agrega `district_name` a cada dict según su `district_code`.

    Una sola carga de catálogo (cacheada) — sin query por ítem. Se usa
    al final de los serializadores que ya devuelven district_code."""
    names = await _load_names(db)
    for it in items:
        it["district_name"] = _label_for(names, it.get("district_code"))
    return items


async def reverse_district(
    db: AsyncSession, lat: float, lon: float
) -> str | None:
    """Ubigeo del distrito que contiene el punto — point-in-polygon
    exacto. Devuelve None fuera del territorio (no adivina jurisdicción:
    un distrito equivocado asigna el incidente a la autoridad errada)."""
    pt = func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326)
    code = (
        await db.execute(
            select(GeoDistrict.code).where(func.ST_Contains(GeoDistrict.geom, pt))
        )
    ).scalar_one_or_none()
    return code


async def district_detail(db: AsyncSession, code: str) -> dict | None:
    """Ubigeo → estructura completa (distrito, provincia, departamento)."""
    names = await _load_names(db)
    if code not in names:
        return None
    unit = names[code]
    out = {
        "code": code,
        "name": unit[0],
        "level": unit[1],
        "label": _label_for(names, code),
    }
    prov = names.get(unit[2] or "")
    dep = names.get(prov[2] if prov else "")
    if unit[1] == 3:
        out["province"] = prov[0] if prov else None
        out["department"] = dep[0] if dep else None
    elif unit[1] == 2:
        out["department"] = prov[0] if prov else None
    return out
