"""Federated grouping cross-sitio (piloto urbanización): incidentes
de casas vecinas con municipal_opt_in comparten federated_group sin
fusionar custodia; sitios no consentidos quedan fuera."""

from datetime import UTC, datetime

from geoalchemy2 import WKTElement

from app.domains.vigilancia import service
from app.domains.vigilancia.models import Camera, Event, Site


async def _site_with_cam(db, owner, lat, lon, opt_in=True):
    site = Site(
        owner_user_id=owner,
        name=f"Casa {owner}",
        type="home",
        geom=WKTElement(f"POINT({lon} {lat})", srid=4326),
        district_code="210701",
        municipal_opt_in=opt_in,
        municipal_opt_in_at=datetime.now(UTC) if opt_in else None,
    )
    db.add(site)
    await db.flush()
    cam = Camera(
        site_id=site.id,
        name="cam-01",
        brand="onvif",
        geom=WKTElement(f"POINT({lon} {lat})", srid=4326),
        status="active",
    )
    db.add(cam)
    await db.flush()
    return site, cam


async def _person_incident(db, site, cam):
    ev = Event(
        camera_id=cam.id,
        site_id=site.id,
        ts=datetime.now(UTC),
        source="motion",
        objects=[{"class": "person", "score": 0.9}],
        severity_tentative="med",
    )
    db.add(ev)
    await db.flush()
    inc, created, _ = await service.create_or_correlate_incident(db, ev, cam)
    await db.commit()
    return inc


async def test_neighboring_opted_in_sites_share_federated_group(db):
    s1, c1 = await _site_with_cam(db, "fed-a", -15.5000, -70.2450)
    s2, c2 = await _site_with_cam(db, "fed-b", -15.5010, -70.2450)  # ~110m
    inc1 = await _person_incident(db, s1, c1)
    inc2 = await _person_incident(db, s2, c2)
    assert inc1.federated_group
    assert inc2.federated_group == inc1.federated_group


async def test_non_opted_in_site_stays_out_of_cluster(db):
    s1, c1 = await _site_with_cam(db, "fed-c", -15.5020, -70.2460)
    s2, c2 = await _site_with_cam(
        db, "fed-d", -15.5025, -70.2460, opt_in=False
    )  # ~55m pero sin consentimiento
    inc1 = await _person_incident(db, s1, c1)
    inc2 = await _person_incident(db, s2, c2)
    assert inc1.federated_group
    assert inc2.federated_group is None


async def test_distant_site_gets_own_group(db):
    s1, c1 = await _site_with_cam(db, "fed-e", -15.5000, -70.2450)
    # ~1.1 km al norte — fuera del radio de 500m
    s2, c2 = await _site_with_cam(db, "fed-f", -15.5100, -70.2450)
    inc1 = await _person_incident(db, s1, c1)
    inc2 = await _person_incident(db, s2, c2)
    assert inc1.federated_group != inc2.federated_group


async def test_infra_kind_never_federates(db):
    s1, c1 = await _site_with_cam(db, "fed-g", -15.5030, -70.2470)
    s2, c2 = await _site_with_cam(db, "fed-h", -15.5032, -70.2470)

    async def _signal_incident(site, cam):
        ev = Event(
            camera_id=cam.id,
            site_id=site.id,
            ts=datetime.now(UTC),
            source="signal_lost",
            severity_tentative="med",
        )
        db.add(ev)
        await db.flush()
        inc, _, _ = await service.create_or_correlate_incident(db, ev, cam)
        await db.commit()
        return inc

    inc1 = await _signal_incident(s1, c1)
    inc2 = await _signal_incident(s2, c2)
    assert inc1.federated_group is None
    assert inc2.federated_group is None
