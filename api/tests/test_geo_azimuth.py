"""Spec GEO-IA B — geo-referenciación con azimut.

B1: campos azimuth/fov/coverage/altitude en cameras (modelo + schemas)
B-fix: registro edge hereda geom del sitio (las 131 del piloto quedaron NULL)
B4: matcher de tracking usa el view-point (montaje + coverage/2 en azimut)
"""

import pytest
from sqlalchemy import select

from app.domains.vigilancia.models import Camera
from app.domains.vigilancia.tracking import _offset_m, _suggest_cameras

INGEST = "dev-ingest-key-amasuia-local-32ch"

pytestmark = pytest.mark.asyncio


async def _site_and_agent(citizen, **site_kw) -> tuple[int, str]:
    payload = {
        "name": "Casa Geo",
        "lat": -12.04,
        "lon": -77.04,
        "district_code": "150101",
        "municipal_opt_in": False,
    }
    payload.update(site_kw)
    r = await citizen.post("/vigilancia/sites/", json=payload)
    site_id = r.json()["id"]
    r = await citizen.post(
        f"/vigilancia/agents/register/?site_id={site_id}", json={"kind": "box"}
    )
    return site_id, r.json()["device_key"]


# ---------- B1: campos en alta y patch ----------


async def test_register_camera_con_azimuth(citizen):
    site_id, _ = await _site_and_agent(citizen)
    r = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={
            "name": "cam norte",
            "lat": -12.04,
            "lon": -77.04,
            "azimuth_deg": 90.0,
            "fov_deg": 75.0,
            "coverage_m": 40.0,
            "altitude_m": 5.0,
        },
    )
    assert r.status_code in (200, 201), r.text
    cam_id = r.json()["id"]
    d = await citizen.get(f"/vigilancia/cameras/{cam_id}/")
    body = d.json()
    assert body["azimuth_deg"] == 90.0
    assert body["fov_deg"] == 75.0
    assert body["coverage_m"] == 40.0
    assert body["altitude_m"] == 5.0


async def test_patch_camera_actualiza_azimuth(citizen):
    site_id, _ = await _site_and_agent(citizen)
    r = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={"name": "cam patch", "lat": -12.04, "lon": -77.04},
    )
    cam_id = r.json()["id"]
    p = await citizen.patch(
        f"/vigilancia/cameras/{cam_id}/",
        json={"azimuth_deg": 270.0, "coverage_m": 25.0},
    )
    assert p.status_code == 200, p.text
    assert p.json()["azimuth_deg"] == 270.0
    assert p.json()["coverage_m"] == 25.0


async def test_register_camera_azimuth_fuera_de_rango(citizen):
    site_id, _ = await _site_and_agent(citizen)
    r = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={"name": "cam bad", "azimuth_deg": 360.0},
    )
    assert r.status_code == 422


async def test_camera_sin_geo_serializa_null(citizen):
    site_id, _ = await _site_and_agent(citizen)
    r = await citizen.post(
        f"/vigilancia/cameras/?site_id={site_id}",
        json={"name": "cam legacy"},
    )
    cam_id = r.json()["id"]
    d = await citizen.get(f"/vigilancia/cameras/{cam_id}/")
    body = d.json()
    assert "azimuth_deg" in body  # la clave siempre sale
    assert body["azimuth_deg"] is None
    assert body["fov_deg"] is None


async def test_bulk_camera_con_azimuth(citizen):
    site_id, _ = await _site_and_agent(citizen)
    r = await citizen.post(
        f"/vigilancia/cameras/bulk/?site_id={site_id}",
        json={
            "items": [
                {
                    "name": "cam bulk 1",
                    "azimuth_deg": 45.0,
                    "coverage_m": 20.0,
                }
            ]
        },
    )
    assert r.status_code in (200, 201), r.text
    cams = r.json().get("created") or []
    assert cams, r.json()
    cam_id = cams[0]["id"]
    d = await citizen.get(f"/vigilancia/cameras/{cam_id}/")
    assert d.json()["azimuth_deg"] == 45.0


# ---------- B-fix: registro edge hereda geom del sitio ----------


async def test_edge_camera_hereda_geom_del_sitio(citizen, db):
    """Las 131 cámaras del piloto quedaron con geom NULL porque el
    registro edge nunca seteaba geom — el matcher las ignoraba."""
    site_id, device_key = await _site_and_agent(citizen)
    edge = {"X-Ingest-Key": INGEST, "X-Device-Key": device_key}
    r = await citizen.post(
        "/vigilancia/edge/cameras/",
        headers=edge,
        json={
            "name": "cam xvr 1",
            "brand": "dahua",
            "stream_url": "rtsp://10.0.0.5:554/ch1",
            "zone_hint": "xvr 10.0.0.5 canal 1",
            "caps": {"channel": 1},
        },
    )
    assert r.status_code in (200, 201), r.text
    cam = (
        await db.execute(select(Camera).where(Camera.id == r.json()["id"]))
    ).scalar_one()
    assert cam.geom is not None, "la cámara edge debe heredar geom del sitio"


# ---------- B4: matcher con view-point ----------


def test_offset_m_desplaza_en_direccion():
    """0°=N, 90°=E. 111320 m ≈ 1° de latitud."""
    lat, lon = _offset_m(-12.0, -77.0, 0.0, 100.0)
    assert lat == pytest.approx(-12.0 + 100.0 / 111320.0, abs=1e-6)
    assert lon == pytest.approx(-77.0, abs=1e-6)
    lat, lon = _offset_m(-12.0, -77.0, 90.0, 100.0)
    assert lat == pytest.approx(-12.0, abs=1e-6)
    assert lon > -77.0  # este = lon mayor
    lat, lon = _offset_m(-12.0, -77.0, 180.0, 100.0)
    assert lat < -12.0
    lat, lon = _offset_m(-12.0, -77.0, 270.0, 100.0)
    assert lon < -77.0


async def _mk_site_optin(citizen, db) -> int:
    r = await citizen.post(
        "/vigilancia/sites/",
        json={
            "name": "Sitio tracking",
            "lat": -12.04,
            "lon": -77.04,
            "district_code": "150101",
            "municipal_opt_in": True,
        },
    )
    return r.json()["id"]


async def test_matcher_no_sugiere_camara_que_mira_al_reves(citizen, db):
    """Cámara con azimut sur montada al sur del corredor: el sujeto
    huyendo hacia el norte pasa por su espalda — no entra al cono
    aunque el montaje esté dentro del radio legacy."""
    from geoalchemy2 import WKTElement

    site_id = await _mk_site_optin(citizen, db)
    cam = Camera(
        site_id=site_id,
        name="cam test azimut",
        geom=WKTElement("POINT(-77.04 -12.0410)", srid=4326),
        azimuth_deg=180.0,  # mira al sur — view point aún más al sur
        coverage_m=30.0,
        status="active",
    )
    db.add(cam)
    await db.commit()

    # sujeto en (-12.04, -77.04) huyendo al norte
    got = await _suggest_cameras(
        db,
        lat=-12.04,
        lon=-77.04,
        bearing=0.0,
        speed_mps=2.0,
        exclude_ids=set(),
    )
    assert cam.id not in got

    # misma cámara mirando al norte: el view point se acerca al
    # corredor → sí entra al cono del sujeto.
    cam.azimuth_deg = 0.0
    await db.commit()
    got = await _suggest_cameras(
        db,
        lat=-12.04,
        lon=-77.04,
        bearing=0.0,
        speed_mps=2.0,
        exclude_ids=set(),
    )
    assert cam.id in got


async def test_matcher_legacy_sin_azimut_inmutable(citizen, db):
    """Cámaras sin azimut conservan el comportamiento anterior:
    montaje como punto y cono del bearing del sujeto."""
    from geoalchemy2 import WKTElement

    site_id = await _mk_site_optin(citizen, db)
    cam = Camera(
        site_id=site_id,
        name="cam legacy test",
        geom=WKTElement("POINT(-77.0405 -12.0403)", srid=4326),
        status="active",
    )
    db.add(cam)
    await db.commit()

    got = await _suggest_cameras(
        db,
        lat=-12.04,
        lon=-77.04,
        bearing=None,
        speed_mps=2.0,
        exclude_ids=set(),
    )
    assert cam.id in got
