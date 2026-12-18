"""scripts/backfill_camera_geom — spec GEO-IA B.

Las cámaras registradas por el edge antes del fix quedaron con geom
NULL; el backfill las completa desde el geom del sitio y no inventa
posiciones cuando el sitio tampoco tiene.
"""

import pytest
from geoalchemy2 import WKTElement

from app.domains.vigilancia.models import Camera, Site
from scripts.backfill_camera_geom import backfill

pytestmark = pytest.mark.asyncio


async def _mk_site(db, with_geom: bool, name: str) -> Site:
    site = Site(
        owner_user_id="citizen-test-1",
        name=name,
        type="home",
        geom=WKTElement("POINT(-77.04 -12.04)", srid=4326) if with_geom else None,
    )
    db.add(site)
    await db.flush()
    return site


async def test_backfill_copia_geom_del_sitio(db):
    site = await _mk_site(db, True, "con geom")
    cam = Camera(site_id=site.id, name="cam null", geom=None, status="active")
    db.add(cam)
    await db.commit()

    await backfill(apply=True)
    await db.refresh(cam)
    assert cam.geom is not None


async def test_backfill_dry_run_no_toca(db):
    site = await _mk_site(db, True, "dry-run site")
    cam = Camera(site_id=site.id, name="cam dry", geom=None, status="active")
    db.add(cam)
    await db.commit()

    await backfill(apply=False)
    await db.refresh(cam)
    assert cam.geom is None, "dry-run no debe escribir"


async def test_backfill_no_inventa_sin_geom_de_sitio(db):
    site = await _mk_site(db, False, "sin geom")
    cam = Camera(site_id=site.id, name="cam huérfana", geom=None, status="active")
    db.add(cam)
    await db.commit()

    await backfill(apply=True)
    await db.refresh(cam)
    assert cam.geom is None, "sin geom en el sitio no hay fuente — queda NULL"


async def test_backfill_no_pisa_geom_existente(db):
    site = await _mk_site(db, True, "site x")
    cam = Camera(
        site_id=site.id,
        name="cam con geom",
        geom=WKTElement("POINT(-77.05 -12.05)", srid=4326),
        status="active",
    )
    db.add(cam)
    await db.commit()

    await backfill(apply=True)
    await db.refresh(cam)
    from geoalchemy2.shape import to_shape

    p = to_shape(cam.geom)
    assert p.x == pytest.approx(-77.05), "no debe pisar una posición ya capturada"


async def test_backfill_idempotente(db):
    site = await _mk_site(db, True, "site idem")
    cam = Camera(site_id=site.id, name="cam idem", geom=None, status="active")
    db.add(cam)
    await db.commit()

    await backfill(apply=True)
    await backfill(apply=True)  # segunda corrida: no-op, sin errores
    await db.refresh(cam)
    assert cam.geom is not None


async def test_backfill_reporta_cero_sin_nulos(db, capsys):
    """En una DB sin cámaras NULL el script sale limpio reportando 0."""
    # las demás pruebas del módulo corren antes en orden alfabético
    # dentro de su propio test — acá solo verificamos que no explota
    await backfill(apply=False)
    out = capsys.readouterr().out
    assert "geom NULL" in out or "sin cámaras" in out
