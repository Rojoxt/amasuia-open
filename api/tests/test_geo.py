"""Catálogo geo (UBIGEO): reverse-geocode, labels y derivación de
district_code al crear sitios — la regla que mantenía sitios nuevos
fuera de toda jurisdicción municipal."""

import pytest
from sqlalchemy import text


async def _seed_toy_district(db):
    """Distrito de juguete: cuadrado 0.1°×0.1° centrado en (-12.05,-77.05)."""
    await db.execute(
        text("""
            INSERT INTO geo_units (code, name, level, parent_code) VALUES
            ('99', 'DEP PRUEBA', 1, NULL),
            ('9901', 'PROV PRUEBA', 2, '99'),
            ('999999', 'DIST PRUEBA', 3, '9901')
            ON CONFLICT (code) DO NOTHING
        """)
    )
    await db.execute(
        text("""
            INSERT INTO geo_districts (code, geom) VALUES (
                '999999',
                ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(:gj), 4326))
            ) ON CONFLICT (code) DO UPDATE SET geom = EXCLUDED.geom
        """),
        {
            "gj": (
                '{"type":"Polygon","coordinates":[[[-77.10,-12.10],'
                '[-77.00,-12.10],[-77.00,-12.00],[-77.10,-12.00],'
                '[-77.10,-12.10]]]}'
            )
        },
    )
    await db.commit()
    from app.domains.geo.service import invalidate_geo_cache

    invalidate_geo_cache()


@pytest.mark.asyncio
async def test_reverse_district_inside_and_out(db):
    from app.domains.geo.service import reverse_district

    await _seed_toy_district(db)
    assert await reverse_district(db, -12.05, -77.05) == "999999"
    assert await reverse_district(db, -12.50, -77.50) is None


@pytest.mark.asyncio
async def test_reverse_endpoint_and_units(client, db):
    await _seed_toy_district(db)
    r = await client.get(
        "/vigilancia/geo/reverse/", params={"lat": -12.05, "lon": -77.05}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["district_code"] == "999999"
    assert body["label"] == "DIST PRUEBA, PROV PRUEBA, DEP PRUEBA"

    r = await client.get("/vigilancia/geo/reverse/", params={"lat": -0.5, "lon": -75.5})
    assert r.json()["matched"] is False

    r = await client.get("/vigilancia/geo/units/", params={"q": "PRUEBA"})
    names = {u["code"] for u in r.json()}
    assert "999999" in names


@pytest.mark.asyncio
async def test_site_derives_district_from_location(citizen, db):
    """T69 + geo: un sitio con lat/lon y SIN district_code queda
    jurisdiccionado por point-in-polygon — antes quedaba NULL e
    invisible para la autoridad aun con municipal_opt_in."""
    await _seed_toy_district(db)
    r = await citizen.post(
        "/vigilancia/sites/",
        json={"name": "Casa Geo", "type": "home", "lat": -12.05, "lon": -77.05},
    )
    assert r.status_code == 200
    assert r.json()["district_code"] == "999999"

    r = await citizen.get("/vigilancia/sites/")
    site = next(s for s in r.json() if s["name"] == "Casa Geo")
    assert site["district_name"] == "DIST PRUEBA, PROV PRUEBA, DEP PRUEBA"


@pytest.mark.asyncio
async def test_site_outside_catalog_keeps_null(citizen, db):
    """Fuera de todo polígono (mar/otro país): district_code queda NULL
    — el código explícito del body sigue siendo el override válido."""
    await _seed_toy_district(db)
    r = await citizen.post(
        "/vigilancia/sites/",
        json={
            "name": "Mar",
            "type": "home",
            "lat": -12.50,
            "lon": -79.50,
        },
    )
    assert r.status_code == 200
    assert r.json()["district_code"] is None

    # district_code explícito siempre gana sobre el punto.
    r = await citizen.post(
        "/vigilancia/sites/",
        json={
            "name": "Explícito",
            "type": "municipal",
            "lat": -12.05,
            "lon": -77.05,
            "district_code": "150101",
        },
    )
    assert r.json()["district_code"] == "150101"
