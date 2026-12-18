"""T24: portal de instaladores — alta, vínculo sitio, nearby geo
y comisiones residuales por cuenta activa."""

from datetime import UTC, datetime

from geoalchemy2 import WKTElement
from sqlalchemy import select

from app.config import settings
from app.domains.vigilancia.models import (
    Agent,
    CommissionEntry,
    InstallerProfile,
    InstallerSite,
    Site,
)

LIMA = {"latitude": -12.0464, "longitude": -77.0428}
AREQUIPA = {"latitude": -16.4090, "longitude": -71.5375}


async def _site(db, lat=LIMA["latitude"], lon=LIMA["longitude"]):
    site = Site(
        owner_user_id="vecino-owner",
        name="Casa vecino",
        type="home",
        geom=WKTElement(f"POINT({lon} {lat})", srid=4326),
    )
    db.add(site)
    await db.commit()
    return site


async def _agent(db, site, status="online"):
    ag = Agent(
        site_id=site.id,
        kind="box",
        device_key_hash=f"dk-t24-{site.id}-{status}",
        status=status,
        last_seen_at=datetime.now(UTC),
    )
    db.add(ag)
    await db.commit()
    return ag


async def _register(citizen, name="TecnoSeguridad SAC", lat=None, lon=None):
    body = {"business_name": name, "phone": "51999001122", "radius_km": 25}
    if lat is not None:
        body["lat"], body["lon"] = lat, lon
    return await citizen.post("/vigilancia/installers/register/", json=body)


async def test_register_y_me(citizen, db):
    r = await _register(citizen, lat=LIMA["latitude"], lon=LIMA["longitude"])
    assert r.status_code == 201

    r2 = await citizen.get("/vigilancia/installers/me/")
    assert r2.status_code == 200
    assert r2.json()["business_name"] == "TecnoSeguridad SAC"
    assert r2.json()["sites_installed"] == 0
    assert r2.json()["service_radius_km"] == 25


async def test_register_sin_auth(client):
    r = await client.post(
        "/vigilancia/installers/register/", json={"business_name": "X"}
    )
    assert r.status_code == 401


async def test_nearby_geo(citizen, db):
    await _register(citizen, lat=LIMA["latitude"], lon=LIMA["longitude"])
    # instalador en Arequipa no debe aparecer en búsqueda Lima
    other = {
        "sub": "installer-arequipa",
        "business_name": "SurTech",
        "service_geom": WKTElement(
            f"POINT({AREQUIPA['longitude']} {AREQUIPA['latitude']})", srid=4326
        ),
        "service_radius_km": 25,
    }
    db.add(InstallerProfile(**other))
    await db.commit()

    r = await citizen.get(
        "/vigilancia/installers/nearby/",
        params={"lat": LIMA["latitude"], "lon": LIMA["longitude"], "radius_km": 30},
    )
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 1
    assert items[0]["business_name"] == "TecnoSeguridad SAC"
    assert items[0]["covers_point"] is True
    assert items[0]["distance_m"] < 1000
    assert "sub" not in items[0] and "id" in items[0]


async def test_installation_link_y_dedup(citizen, db):
    await _register(citizen)
    site = await _site(db)
    r = await citizen.post(
        "/vigilancia/installers/installations/", json={"site_id": site.id}
    )
    assert r.status_code == 201
    # re-vincular el mismo sitio → idempotente
    r2 = await citizen.post(
        "/vigilancia/installers/installations/", json={"site_id": site.id}
    )
    assert r2.status_code == 201 and r2.json()["already"] is True

    # otro instalador no puede reclamar el mismo sitio (409)
    p2 = InstallerProfile(
        sub="installer-2",
        business_name="Otro Tec",
        service_geom=WKTElement(
            f"POINT({LIMA['longitude']} {LIMA['latitude']})", srid=4326
        ),
    )
    db.add(p2)
    await db.commit()

    from app.core.auth import require_user
    from app.main import app

    app.dependency_overrides[require_user] = lambda: {
        "sub": "installer-2",
        "products": ["amasuia"],
    }
    r3 = await citizen.post(
        "/vigilancia/installers/installations/", json={"site_id": site.id}
    )
    assert r3.status_code == 409
    app.dependency_overrides.pop(require_user, None)


async def test_commissions_solo_sitios_activos(citizen, db):
    await _register(citizen)
    active = await _site(db)
    await _agent(db, active, "online")
    inactive = await _site(db)
    await _agent(db, inactive, "offline")

    for s in (active, inactive):
        await citizen.post(
            "/vigilancia/installers/installations/", json={"site_id": s.id}
        )

    r = await citizen.get("/vigilancia/installers/me/commissions/")
    assert r.status_code == 200
    body = r.json()
    assert body["period"] == datetime.now(UTC).strftime("%Y-%m")
    assert body["commission_cents_per_site"] == settings.installer_commission_cents
    # solo el sitio activo genera comisión
    assert body["accrued_cents"] == settings.installer_commission_cents
    assert len(body["items"]) == 1
    assert body["items"][0]["site_id"] == active.id

    # segunda consulta no duplica (idempotente por período)
    r2 = await citizen.get("/vigilancia/installers/me/commissions/")
    assert len(r2.json()["items"]) == 1
    from sqlalchemy import func

    n = (
        await db.execute(
            select(func.count()).select_from(CommissionEntry)
        )
    ).scalar_one()
    assert n == 1


async def test_unlink_installation(citizen, db):
    await _register(citizen)
    site = await _site(db)
    link = (
        await citizen.post(
            "/vigilancia/installers/installations/", json={"site_id": site.id}
        )
    ).json()["id"]
    r = await citizen.delete(f"/vigilancia/installers/installations/{link}/")
    assert r.status_code == 204
    rows = (
        await db.execute(select(InstallerSite))
    ).scalars().all()
    assert rows == []


async def test_agent_m2m_nearby_installers(client, db):
    from app.config import settings as st

    st.agent_service_token = "tok-t24"
    p = InstallerProfile(
        sub="installer-m2m",
        business_name="TecM2M",
        phone="51999000000",
        service_geom=WKTElement(
            f"POINT({LIMA['longitude']} {LIMA['latitude']})", srid=4326
        ),
        service_radius_km=30,
    )
    db.add(p)
    await db.commit()

    ok = await client.get(
        "/vigilancia/agent/installers/nearby/",
        params={"lat": LIMA["latitude"], "lon": LIMA["longitude"]},
        headers={"X-Service-Token": "tok-t24", "X-User-ID": "wa:5199"},
    )
    assert ok.status_code == 200
    assert ok.json()["items"][0]["business_name"] == "TecM2M"

    bad = await client.get(
        "/vigilancia/agent/installers/nearby/",
        params={"lat": LIMA["latitude"], "lon": LIMA["longitude"]},
        headers={"X-Service-Token": "wrong", "X-User-ID": "wa:5199"},
    )
    assert bad.status_code == 401
