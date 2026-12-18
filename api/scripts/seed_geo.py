"""Siembra el catálogo geo (UBIGEO) desde el GeoJSON distrital.

Fuente: scripts/data/peru_distrital_simple.geojson
  repo: juaneladio/peru-geojson (MPL-2.0) — polígonos oficiales INEI.
  1.834 distritos con ubigeo + jerarquía dep/prov derivada de los ids.

Uso (Docker-first):
    docker compose exec api python -m scripts.seed_geo
    docker compose exec api python -m scripts.seed_geo --file /tmp/otro.geojson

Idempotente: upsert por PK — seguro correrlo tras actualizaciones INEI.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal  # noqa: E402

DATA = Path(__file__).resolve().parent / "data" / "peru_distrital_simple.geojson"


async def seed(db: AsyncSession, features: list[dict]) -> dict:
    deps: dict[str, str] = {}
    provs: dict[str, tuple[str, str]] = {}
    districts: list[tuple[str, str, str, str, str]] = []

    for f in features:
        p = f["properties"]
        dep_code = str(p["IDDPTO"]).zfill(2)
        prov_code = str(p["IDPROV"]).zfill(4)
        dist_code = str(p["IDDIST"]).zfill(6)
        deps[dep_code] = p["NOMBDEP"]
        provs[prov_code] = (p["NOMBPROV"], dep_code)
        districts.append(
            (
                dist_code,
                p["NOMBDIST"].title(),
                prov_code,
                p["NOM_CAP"].title() if p.get("NOM_CAP") else None,
                json.dumps(f["geometry"]) if f.get("geometry") else None,
            )
        )

    units = (
        [(c, n.title(), 1, None) for c, n in deps.items()]
        + [(c, n.title(), 2, par) for c, (n, par) in provs.items()]
        + [(c, n, 3, par) for c, n, par, _, _ in districts]
    )
    await db.execute(
        text("""
            INSERT INTO geo_units (code, name, level, parent_code)
            VALUES (:code, :name, :level, :parent)
            ON CONFLICT (code) DO UPDATE
            SET name = EXCLUDED.name, parent_code = EXCLUDED.parent_code
        """),
        [
            {"code": c, "name": n, "level": lv, "parent": par}
            for c, n, lv, par in units
        ],
    )
    # ST_Multi normaliza Polygon→MultiPolygon para la columna strict.
    # 8 distritos-insulares del dataset no traen geometría (Amantaní,
    # La Punta…): la unidad entra igual (nombres) pero sin polígono —
    # el reverse-geocode simplemente no matchea puntos ahí.
    geoms = [{"code": c, "gj": gj} for c, _, _, _, gj in districts if gj]
    await db.execute(
        text("""
            INSERT INTO geo_districts (code, geom)
            VALUES (:code, ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(:gj), 4326)))
            ON CONFLICT (code) DO UPDATE
            SET geom = EXCLUDED.geom
        """),
        geoms,
    )
    await db.commit()
    from app.domains.geo.service import invalidate_geo_cache

    invalidate_geo_cache()
    return {
        "units": len(units),
        "districts": len(districts),
        "polygons": len(geoms),
    }


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=str(DATA))
    args = ap.parse_args()

    features = json.loads(Path(args.file).read_text(encoding="utf-8"))["features"]
    async with SessionLocal() as db:
        stats = await seed(db, features)
    print(
        f"geo seed ok — {stats['units']} unidades, "
        f"{stats['polygons']}/{stats['districts']} distritos con polígono"
    )


if __name__ == "__main__":
    asyncio.run(main())
